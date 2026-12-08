    def _step_overworld(self, state_machine: StateMachine, screen, party, px: int, py: int, goal: Goal) -> int | None:
        gmap = screen.game_map
        cur_map_id = self._screen_map_id(screen, party)
        living = [m for m in party.members if not m.is_dead()]

        # The whirlpool next to the ship the party left: board it again
        # before it sinks (batch 67c0de5 b5 seed 44 starved on a two-tile
        # island after it sank the ship parked two steps away).
        key = self._whirl_reboard(state_machine, screen, gmap, party, (px, py), cur_map_id)
        if key is not None:
            return key

        # A chest dropped ashore by a fight fought from the ship (user rule
        # 2026-11-23): leave the ship, step over, open it, board again, a few
        # turns for gold and maybe gear, unless sea monsters are about or a
        # badly hurt party is in no state to spend them. The trip owns the
        # X and the B; the chest code below opens it once underfoot.
        if (
            cur_map_id in _PIRATE_SEA_MAPS
            and party.transport == Transport.SHIP
            and not self._chest_too_risky(party)
            and not party_has_low_hp(party)
            and not (
                goal == Goal.CURE_POISON
                and any(m.status == Status.POISONED and m.hp <= 25 for m in living)
            )
            and not any(
                "x" in c and "y" in c and creature_name(c) in SEA_MONSTERS
                and manhattan(gmap.width, gmap.height, (px, py), (c["x"], c["y"])) <= _SHIP_CHEST_CLEAR
                for c in getattr(screen, "creatures", ()) or ()
            )
        ):
            ashore = {
                (obj.get("x"), obj.get("y"))
                for obj in objects_on(party, gmap)
                if str(obj.get("tile", "")).lower() == "chest"
                and manhattan(gmap.width, gmap.height, (px, py), (obj.get("x"), obj.get("y"))) <= 2
            }
            # Same limits as on foot, or it lands for a chest the foot code
            # then won't fetch, boards, and lands again.
            lanes = self._threats.hard_avoid() if self._threats is not None else set()
            ashore -= lanes | set(self._active_blocks())
            ashore = {c for c in ashore if not self._chest_shunned(cur_map_id, c, party.moves)}
            if ashore:
                key = self._trip_drive(
                    state_machine, screen, gmap, party, px, py, cur_map_id,
                    Destination(frozenset(ashore), Transport.FOOT, "chest"),
                )
                if key is not None and key is not _ARRIVED:
                    return key

        # Loot dropped chests on foot on Sosaria or Ambrosia (prefer APPAR_UNEM, else G with member 1)
        if (
            cur_map_id in _PIRATE_SEA_MAPS
            and party.transport == Transport.FOOT
            and not self._chest_too_risky(party)
        ):
            chests = {
                (obj.get("x"), obj.get("y"))
                for obj in objects_on(party, gmap)
                if str(obj.get("tile", "")).lower() == "chest"
            }
            # User rule 2026-11-23: a dropped chest is two moves; pick it up
            # unless spending them courts catastrophe. Errands (food,
            # resurrection, a cure) take it too; the exceptions are a
            # poisoned member a few HP from death on the way to the cure,
            # and a badly hurt party with monsters closing in (the flee
            # below gets the turn). Chests in a firing lane are already
            # unreachable (the walk avoids lanes), and a weak party with no
            # safe opener leaves them (_chest_too_risky, above).
            emergency = (
                goal == Goal.CURE_POISON
                and any(m.status == Status.POISONED and m.hp <= 25 for m in living)
            ) or (
                party_has_low_hp(party)
                and any(
                    "x" in c and "y" in c
                    and creature_name(c) not in SEA_MONSTERS and creature_name(c) != "whirlpool"
                    and manhattan(gmap.width, gmap.height, (px, py), (c["x"], c["y"])) <= _CHASE_RADIUS
                    for c in getattr(screen, "creatures", ()) or ()
                )
            )
            if (px, py) in chests and not emergency:
                return self._open_chest(state_machine, party)
            if chests and not emergency:
                # Hurt, only the chests a few steps off (a fight's own drop):
                # chests anywhere on the map came before resting, and a
                # level 9-16 party walked from one to the next, fighting
                # on the way, from full HP down to a wipe in ~5,000 steps
                # with 1,500 gold (user run 2026-11-23).
                max_chest_dist = (
                    None
                    if goal in (Goal.GRIND_AND_LEVEL, Goal.OUTFIT_BRITAIN, Goal.AMBROSIA_CARDS_SHRINES)
                    and not needs_heal(party)
                    else 4
                )
                # The detour limit is a WALK, not a straight line: a chest 4
                # tiles off but 10 to walk led away from the trip's next leg,
                # one step past 4 the trip led back, and so on (batch 8d3aef0
                # seed 111: ~11,000 steps between (15, 11) and (16, 11)).
                # Reachable means by the walk the move will take, with the
                # same avoid tiles: a chest inside a firing lane passed a
                # plain path check, the move couldn't route to it and fell
                # back east, from one tile west it could, and the party
                # paced (44..48, 20) for ~10,000 steps without a fight and
                # starved (batch 493f49a seed 164).
                avoid = self._monster_avoid(screen, party, px, py, goal, living)

                def _walk(pos):
                    if pos in avoid:
                        return None
                    _d, cost = find_2d_step_and_cost(
                        gmap, start=(px, py), goals={pos}, transport=Transport.FOOT, party=party,
                        avoid_tiles=avoid or None,
                    )
                    return cost

                reachable_chests = {
                    pos for pos in chests
                    if (
                        _walk(pos) is not None
                        if max_chest_dist is None
                        else abs(pos[0] - px) + abs(pos[1] - py) <= max_chest_dist
                        and (_walk(pos) or 10_000) <= max_chest_dist
                    )
                    and not self._chest_shunned(cur_map_id, pos, party.moves)
                }
                if reachable_chests:
                    # Head for ONE chest until it's taken or out of reach:
                    # aiming at the set, two chests ~30 tiles off either way
                    # traded "nearest" with every step and the party paced
                    # between them for ~10,000 steps, unfed, until it starved
                    # (batch 493f49a seed 164; seed 142 ~3,000 steps).
                    target = self._chest_target
                    if target not in reachable_chests:
                        costs = {c: _walk(c) for c in reachable_chests}
                        target = min(reachable_chests, key=lambda c: (costs[c] is None, costs[c] or 0, c))
                        self._chest_target = target
                    # No closer in _CHEST_STALL_MOVES (a lane escape undoing
                    # each step): leave it for now, the turn falls through.
                    if not self._chest_stalled(cur_map_id, target, _walk(target), party.moves):
                        self._overworld_avoid = avoid
                        return self._move_toward(state_machine, gmap, party, (px, py), {target})

        gear_key = self._maybe_manage_gear(
            state_machine, party, prefer_ranged=prefer_ranged_weapons(party)
        )
        if gear_key is not None:
            return gear_key

        self._overworld_avoid = self._monster_avoid(screen, party, px, py, goal, living)

        # Ship broadsides at sea monsters in line (pirates are handled by the
        # lane rule: escape at 2-3, attack at 1). Squids are cannon targets
        # until the party can cure their poison (ALCORT).
        if cur_map_id in _PIRATE_SEA_MAPS and party.transport == Transport.SHIP:
            # LairWare Fire: any of the four directions, three tiles, wrapping.
            w, h = gmap.width, gmap.height
            for c in getattr(screen, "creatures", []):
                tname = creature_name(c)
                if tname not in _CANNON_TARGETS or "x" not in c or "y" not in c:
                    continue
                dx = (c["x"] - px + w // 2) % w - w // 2
                dy = (c["y"] - py + h // 2) % h - h // 2
                if getattr(self, "_last_cannon_state", None) == (px, py, party.moves):
                    break
                if dy == 0 and 1 <= abs(dx) <= 3:
                    self._last_cannon_state = (px, py, party.moves)
                    self._key_queue.append(pygame.K_RIGHT if dx > 0 else pygame.K_LEFT)
                    return self._emit_key(state_machine, pygame.K_f)
                if dx == 0 and 1 <= abs(dy) <= 3:
                    self._last_cannon_state = (px, py, party.moves)
                    self._key_queue.append(pygame.K_DOWN if dy > 0 else pygame.K_UP)
                    return self._emit_key(state_machine, pygame.K_f)

        # Broke (< 30 gold) and starving: earn food money from land monsters
        # before any trip (no food can be bought until then).
        if party.transport != Transport.SHIP and self._broke_and_starving(screen, gmap, party, px, py, living):
            prey = {
                (c["x"], c["y"])
                for c in getattr(screen, "creatures", ())
                if "x" in c and "y" in c
                and creature_name(c) not in SEA_MONSTERS and creature_name(c) != "whirlpool"
                and manhattan(gmap.width, gmap.height, (px, py), (c["x"], c["y"])) <= 12
            }
            if prey:
                d = find_2d_step(gmap, (px, py), prey, Transport.FOOT, party=party, avoid_tiles=self._overworld_avoid)
                if d is not None:
                    return self._emit_key(state_machine, _DIR_TO_KEY[d])

        self._fleeing = False
        if cur_map_id == _MAP_SOSARIA and party.transport != Transport.SHIP:
            flee_key = self._flee_plan(state_machine, screen, gmap, party, px, py, living, cur_map_id)
            if flee_key is not None:
                return flee_key

        if self._paid_heal_idx is not None and self._paid_heal_portals:
            dest, on_arrive = self._portal_dest(state_machine, screen, self._paid_heal_portals, "paid_heal")
            key = self._trip_drive(state_machine, screen, gmap, party, px, py, cur_map_id, dest)
            if key is _ARRIVED:
                return on_arrive()
            if key is not None:
                return key
            if goal == Goal.CONQUER_EXODUS:
                # No way to a healer: the round before the Castle of Death is over.
                self._pre_exodus_heal_done = obj_serial(party)
                self._paid_heal_idx = None

        if cur_map_id == _MAP_SOSARIA and needs_heal(party):
            rest_key = self._evade_or_rest(state_machine, screen, gmap, party, px, py, goal, living, cur_map_id)
            if rest_key is _REST_INDOORS:
                dest, on_arrive = self._rest_destination(state_machine, screen, gmap)
                if dest is not None:
                    key = self._trip_drive(state_machine, screen, gmap, party, px, py, cur_map_id, dest)
                    if key is _ARRIVED:
                        return on_arrive()
                    if key is not None:
                        return key
            elif rest_key is not None:
                return rest_key

        # Dawn opportunistically (user rule 2026-11-21): open right now, the
        # party is a few steps from it on foot, and it sells an upgrade we
        # can afford -> pop in. Never wait for it.
        if (
            cur_map_id == _MAP_SOSARIA
            and party.transport != Transport.SHIP
            and self._dawn_open(screen)
            and manhattan(gmap.width, gmap.height, (px, py), _DAWN_PORTAL) <= 3
            and goal not in (Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON)
        ):
            up = best_shop_upgrade(party, include_dawn=True)
            if up is not None and up.dawn_only:
                if (px, py) == _DAWN_PORTAL:
                    return self._emit_key(state_machine, pygame.K_e)
                return self._move_toward(state_machine, gmap, party, (px, py), {_DAWN_PORTAL})

        # Item 5: never walk into a mark dungeon under the bar for its
        # first level down (it would turn straight back): rest indoors
        # first when that heals the party.
        if (
            cur_map_id == _MAP_SOSARIA
            and goal in (Goal.GET_MARK_KINGS, Goal.GET_REMAINING_MARKS)
            and any(m.hp < dungeon_hp_need(m, 1) for m in living)
            and self._can_rest_indoors(party, goal)
        ):
            dest, on_arrive = self._rest_destination(state_machine, screen, gmap)
            if dest is not None:
                key = self._trip_drive(state_machine, screen, gmap, party, px, py, cur_map_id, dest)
                if key is _ARRIVED:
                    return on_arrive()
                if key is not None:
                    return key

        dest, on_arrive = self._destination_for(state_machine, screen, gmap, party, px, py, goal, living, cur_map_id)
        if dest is not None:
            key = self._trip_drive(state_machine, screen, gmap, party, px, py, cur_map_id, dest)
            if key is _ARRIVED:
                if on_arrive is not None:
                    return on_arrive()
            elif key is not None:
                return key
            elif dest.label == "monster_hunt":
                # No trip reaches a land monster: grind as before a while.
                self._hunt_retry_at = self._ow_turn + self._HUNT_RETRY_TURNS

        return self._grind_local(state_machine, screen, gmap, party, px, py, living)

    def _evade_or_rest(self, state_machine, screen, gmap, party, px, py, goal, living, cur_map_id) -> int | None:
        # Emergency step away only when a monster is within 1 tile (radius 2-3 is routed around via _overworld_avoid)
        # On foot a step away from an adjacent monster only delays the fight
        # (user rule: outrun it to a town, or fight it); ships still sheer off.
        evade_rad = 3 if party.transport == Transport.SHIP else -1
        # A ship sheers off only from what can follow it on the water: land
        # monsters ashore can't, and dodging them sent a level-25 party back
        # and forth off the coast for ~4,600 steps, food running out
        # (batch db59b20 seed 145, starved with 5,781 gold).
        on_ship = party.transport == Transport.SHIP
        nearby = [
            (c["x"], c["y"])
            for c in getattr(screen, "creatures", [])
            if "x" in c and "y" in c
            and creature_name(c) != "whirlpool"
            and (not on_ship or creature_name(c) in SEA_MONSTERS)
            and manhattan(gmap.width, gmap.height, (c["x"], c["y"]), (px, py)) <= evade_rad
        ]
        if nearby:
            wind = getattr(party, "wind_direction", None)
            if party.transport == Transport.SHIP and wind is None:
                return self._emit_key(state_machine, pygame.K_SPACE)
            blocked_dir = headwind(wind) if party.transport == Transport.SHIP else None
            best_dir = None
            best_dist = -1
            for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                if d == blocked_dir:
                    continue
                nx, ny = (px + d.dx) % gmap.width, (py + d.dy) % gmap.height
                if not can_move_to(gmap, nx, ny, transport=party.transport, party=party):
                    continue
                if self._threats is not None and self._threats.unsafe_end((nx, ny)):
                    continue
                min_d = min(manhattan(gmap.width, gmap.height, (nx, ny), c) for c in nearby)
                if min_d > best_dist:
                    best_dist = min_d
                    best_dir = d
            if best_dir is not None:
                return self._emit_key(state_machine, _DIR_TO_KEY[best_dir])
        threat_near = any(
            "x" in c and "y" in c and creature_name(c) != "whirlpool" and max(
                abs(wrap_delta(px, c["x"], gmap.width)),
                abs(wrap_delta(py, c["y"], gmap.height)),
            ) <= 7
            for c in getattr(screen, "creatures", [])
        )
        cur_hp_sum = sum(m.hp for m in living)
        prev_ow = getattr(self, "_prev_ow_hp_state", None)
        took_hit_here = (
            prev_ow is not None
            and prev_ow[0] == cur_map_id
            and prev_ow[1] == px
            and prev_ow[2] == py
            and cur_hp_sum < prev_ow[3]
        )
        self._prev_ow_hp_state = (cur_map_id, px, py, cur_hp_sum)
        # Rest-guard stack (precedence):
        # 1. Evade nearby creatures before resting (above); lanes are escaped in _step_2d.
        # 2. Never pass turns when threat_near (<=7) or after taking damage on this tile.
        # 3. Never pass turns while starving (food == 0 / <100) or in town/urgent goals, or above 70% HP.
        if (
            not threat_near
            and not took_hit_here
            and party.food >= 100
            and not any(m.food == 0 for m in living)
            and any(not m.is_dead() and m.max_hp > 0 and m.hp * 10 < m.max_hp * 7 for m in living)
            and goal not in (Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON)
            and self._can_rest_indoors(party, goal)
        ):
            # User rule (2026-11-21): pass time only inside a town or castle
            # (_step_town rests there under the same conditions).
            return _REST_INDOORS
        return None

    _town_heal_visit: int | None = None

    _paid_heal_idx: int | None = None
    _paid_heal_portals: frozenset[tuple[int, int]] = frozenset()
    _paid_heal_visit: tuple[int, int] | None = None
    _paid_heal_talks = 0
    _paid_heal_off = False
    # The party (obj_serial) whose one Heal round before the Castle of Death is over.
    _pre_exodus_heal_done: int | None = None

    def _pre_exodus_patient(self, screen, party, px: int, py: int) -> int | None:
        """Under CONQUER_EXODUS: the member a Heal is bought for before
        sailing for the Castle of Death (planner.pre_exodus_heal_patient: all the
        gold, most hurt first), or None.

        One round per party: it ends for good the first time there is no
        patient (healed, under 200 gold, food short), the healer can't be
        reached, or a talk with him buys nothing, so a member hurt again
        on the way is the castle gate's Sanctu/rest top-off, never a walk
        back for this round (the ordinary paid-Heal rule, with its 500
        reserve and short walk, still stands after it). Only on Sosaria's surface short of the castle's enclosure, or
        in a healer town; dungeons, other towns and Castle of Death are left
        alone (and inside the Castle of Death the round is over).

        Any healer town on the way may be used, not only one within
        ``_PAID_HEAL_WALK``: this is a single stop before the last voyage,
        not a side trip repeated through the game, and the gold buys
        nothing else. The trip planner takes the nearest one it can reach.
        Dawn is left out: it can close before the party gets there."""
        serial = obj_serial(party)
        if self._pre_exodus_heal_done == serial:
            return None
        name = type(screen).__name__
        gmap = getattr(screen, "game_map", None)
        if gmap is None:
            return None
        if name == "TownScreen":
            map_id = getattr(gmap, "id", getattr(screen, "map_id", party.map_id))
            if map_id == 2:
                self._pre_exodus_heal_done = serial
                return None
            if map_id not in _HEALER_TOWNS or map_id == 11:
                return None
            patient = pre_exodus_heal_patient(party)
            if patient is None:
                self._pre_exodus_heal_done = serial
                return None
            visit = (obj_serial(screen), patient)
            if self._paid_heal_visit != visit:
                self._paid_heal_visit, self._paid_heal_talks = visit, 0
            if self._paid_heal_talks >= _PAID_HEAL_TALKS_PER_VISIT:
                self._pre_exodus_heal_done = serial
                return None
            return patient
        if name != "OverworldScreen" or self._screen_map_id(screen, party) != _MAP_SOSARIA:
            return None
        if 7 <= px <= 13 and 51 <= py <= 56:  # past the serpent
            self._pre_exodus_heal_done = serial
            return None
        patient = pre_exodus_heal_patient(party)
        if patient is None:
            self._pre_exodus_heal_done = serial
            return None
        self._paid_heal_portals = frozenset(
            (i[0], i[1]) for mid, i in sorted(_HEALER_TOWNS.items()) if mid != 11
        )
        return patient

    def _paid_heal_patient(self, screen, party, goal: Goal, px: int, py: int) -> int | None:
        """The member a town Healer's Heal is bought for this step, or None.

        All must hold: a living member misses ``PAID_HEAL_MIN_LOSS``+ HP and
        the party is hurt enough to heal anyway (``needs_heal``); no errand
        comes first; 500 gold stays after paying (``paid_heal_affordable``); and the
        healer is at hand: inside a healer town, or on foot on Sosaria
        within ``_PAID_HEAL_WALK`` steps of one's gate (kept in
        ``_paid_heal_portals``). Dungeons and every other place are left
        alone. A visit that could not buy it ends paid Heals until no
        member has a big wound, so the party never walks in and out."""
        self._paid_heal_portals = frozenset()
        if goal == Goal.CONQUER_EXODUS:
            # The round before the Castle of Death first; once it is over the rule
            # below stands as under any goal (a Card holder raised at a
            # healer is still Healed there for its big wound).
            patient = self._pre_exodus_patient(screen, party, px, py)
            if patient is not None:
                return patient
        patient = big_wound_patient(party)
        if patient is None:
            self._paid_heal_off = False
            return None
        if (
            self._paid_heal_off
            or goal in _PAID_HEAL_SKIP_GOALS
            or not needs_heal(party)
            or not paid_heal_affordable(party)
        ):
            return None
        name = type(screen).__name__
        gmap = getattr(screen, "game_map", None)
        if gmap is None:
            return None
        if name == "TownScreen":
            map_id = getattr(gmap, "id", getattr(screen, "map_id", party.map_id))
            if map_id not in _HEALER_TOWNS:
                return None
            # Counted per patient: each member's Heal is a talk of its own.
            visit = (obj_serial(screen), patient)
            if self._paid_heal_visit != visit:
                self._paid_heal_visit, self._paid_heal_talks = visit, 0
            if self._paid_heal_talks >= _PAID_HEAL_TALKS_PER_VISIT:
                self._paid_heal_off = True
                return None
            return patient
        if (
            name != "OverworldScreen"
            or self._screen_map_id(screen, party) != _MAP_SOSARIA
            or party.transport == Transport.SHIP
        ):
            return None
        dawn = self._dawn_open(screen)
        portals = {
            (i[0], i[1]) for mid, i in sorted(_HEALER_TOWNS.items()) if mid != 11 or dawn
        }
        if (px, py) in portals:
            self._paid_heal_portals = frozenset({(px, py)})
            return patient
        near = set()
        for portal in sorted(portals):
            # A path is never shorter than the Manhattan distance.
            if manhattan(gmap.width, gmap.height, (px, py), portal) > _PAID_HEAL_WALK:
                continue
            _, cost = find_2d_step_and_cost(gmap, (px, py), portal, Transport.FOOT, party=party)
            if cost is not None and cost <= _PAID_HEAL_WALK:
                near.add(portal)
        if not near:
            return None
        self._paid_heal_portals = frozenset(near)
        return patient

    def _town_heal_due(self, screen, party) -> bool:
        """Rest or heal in a town or castle (user ruling 2026-11-25): start
        when a living member is under 70% of max HP (``TOWN_REST_BELOW_PCT``,
        the surface rest line), then go on until all are at 85% again
        (``needs_heal``), for the rest of this visit. Lord British adds 100
        max HP a level and heals nothing (LairWare Transact), so at 85% a
        level-up alone kept the party passing or casting beside him for up
        to ~550 turns a visit (trace_20261125-184644). Poison still counts
        (``needs_heal``'s poison clause)."""
        visit = obj_serial(screen)
        if needs_heal(party, TOWN_REST_BELOW_PCT):
            self._town_heal_visit = visit
            return True
        if self._town_heal_visit == visit and needs_heal(party):
            return True
        self._town_heal_visit = None
        return False

    def _can_rest_indoors(self, party, goal: Goal) -> bool:
        """Would a town or castle actually heal the party? The same test the
        town handler uses to rest there: fed, not on an urgent errand, no
        member about to die of poison, and a healer who can cast."""
        living = [m for m in party.members if not m.is_dead()]
        return (
            party.food >= 100
            and not any(m.food == 0 for m in living)
            and goal not in (Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON)
            and not any(m.status == Status.POISONED and m.hp <= 25 for m in living)
            and bool(POLICY.rod_healers(party))
            and (
                not any(m.status == Status.POISONED for m in living)
                or POLICY.party_has_alcort(party)
            )
        )

    def _flee_plan(self, state_machine, screen, gmap, party, px, py, living, cur_map_id) -> int | None:
        """Being chased (user rule 2026-11-21).

        If the fight looks deadly and the party can outrun its chasers to a
        town or castle (our route there is shorter than any chaser's distance
        to it), go there and heal; the chasers are fought on the way out.
        Otherwise return None: the party meets them (no dodging)."""
        w, h = gmap.width, gmap.height
        chasers = [
            (c["x"], c["y"], creature_name(c))
            for c in getattr(screen, "creatures", ()) or ()
            if "x" in c and "y" in c
            and creature_name(c) not in SEA_MONSTERS and creature_name(c) != "whirlpool"
            and manhattan(w, h, (px, py), (c["x"], c["y"])) <= _CHASE_RADIUS
        ]
        if chasers:
            # Only monsters on the party's own land chase it: an orc across
            # the channel can't (statplan-2b214d9 seed 20: one 8 tiles off
            # on the mainland sent a hurt party on Death Gulch's strip on
            # its flee trip, one step out of range ended it, and the goal's
            # trip stepped back: ~1,000 steps of ping-pong, starved). A
            # dragon still counts: its breath crosses water (LairWare
            # moveshoot; pirates are sea monsters, left out above).
            reach = self._foot_reachable(gmap, party, (px, py))
            chasers = [
                (cx, cy, kind) for cx, cy, kind in chasers
                if kind == "dragon"
                or (cx, cy) in reach
                or any(((cx + dx) % w, (cy + dy) % h) in reach for dx, dy in _NEIGHBOURS4)
            ]
        if not chasers or not living:
            return None
        hp = sum(m.hp for m in living)
        max_hp = sum(m.max_hp for m in living) or 1
        # Deadly = already badly hurt. (No "dragons are scary" clause: a
        # healthy party fights them; user ruling 2026-11-21.)
        deadly = hp * 2 < max_hp or any(m.hp * 10 < m.max_hp * 3 for m in living)
        if not deadly:
            return None
        # A town only helps if the party can rest there; otherwise running in
        # and straight back out is the worst of both (user report 2026-11-21).
        # (A healthy party chased by dragons gains nothing indoors either:
        # they wait outside. User report: in and out of Yew, dragons outside.)
        goal = self._eval_goal(party, cur_map_id)
        if not needs_heal(party) or not self._can_rest_indoors(party, goal):
            return None
        dest, on_arrive = self._rest_destination(state_machine, screen, gmap)
        if dest is None:
            return None
        if self._trip is None or self._trip.dest.label != "rest":
            self._replan(gmap, party, screen, cur_map_id, (px, py), party.transport, dest)
        plan = self._trip
        if plan is None or not plan.path:
            return None
        if any(leg.action == "CAPTURE" for leg in plan.legs):
            # A pirate to wait for is no outrunning anyone.
            self._trip = None
            return None
        portal = (plan.path[-1][0], plan.path[-1][1])
        # Rest there only if the party will still want to once inside: the
        # goal can differ by map (batch 1c7525f seed 38: near the Exotic dig
        # site the food check waits, inside town 12 it fires, BUY_FOOD walks
        # out, and in and out for 3,600 steps until the party starved).
        dest_map = next(
            (p.dest_map_id for p in getattr(gmap, "portals", ()) if (p.x, p.y) == portal), None
        )
        if dest_map is not None and not self._can_rest_indoors(party, self._eval_goal(party, dest_map)):
            self._trip = None
            return None
        ours = len(plan.path) - 1
        if any(manhattan(w, h, (cx, cy), portal) <= ours for cx, cy, _ in chasers):
            self._trip = None
            return None  # cannot outrun them: fight
        self._fleeing = True
        self._overworld_avoid = self._monster_avoid(screen, party, px, py, Goal.GRIND_AND_LEVEL, living)
        key = self._trip_drive(state_machine, screen, gmap, party, px, py, cur_map_id, dest)
        if key is _ARRIVED:
            return on_arrive()
        return key

    def _rest_destination(self, state_machine, screen, gmap):
        """The towns and castles of this map that are safe to rest in.

        On Death Gulch's strip on foot, Death Gulch (user 2026-12-02: a
        refuge, rested in just inside, _dg_rest_spot): any other town is a
        voyage, or a wait for a pirate when the ship is gone (batch
        statplan-2b214d9 seed 20: a hurt party paced the strip on that
        capture trip and back, and starved)."""
        party = getattr(screen, "party", None)
        if (
            party is not None
            and getattr(gmap, "id", 0) == _MAP_SOSARIA
            and self._on_death_gulch_strip(gmap, party, (party.x, party.y))
        ):
            return self._portal_dest(state_machine, screen, {_DEATH_GULCH_PORTAL}, "rest")
        portals = {
            (p.x, p.y)
            for p in getattr(gmap, "portals", ())
            if 1 <= p.dest_map_id <= 12
            and p.dest_map_id not in _UNSAFE_REST_TOWN_MAPS
            and p.dest_map_id != 11  # Dawn: rarely open
        }
        if not portals:
            return None, None
        return self._portal_dest(state_machine, screen, portals, "rest")

    # -- destinations ---------------------------------------------------

    def _wants_death_gulch(self, party, living, cur_map_id: int, goal: Goal) -> bool:
        if self.raid_strategy != "death-gulch":
            return False
        return (
            cur_map_id == 0
            and goal == Goal.GRIND_AND_LEVEL
            and not any(self._can_level_at_british(m) for m in living)
            and all(
                (m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
                and (m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) > 0)
                for m in party.members
            )
            and death_gulch_marks_held(party)
            and len(living) == len(party.members)
            # Raid until the Ambrosia trip is paid for and beyond: stopping
            # at 4500 left parties short of 4500 + food + keys, grinding
            # slowly (user ruling 2026-11-22: amass more gold first). The
            # DEATH_GULCH_BRIBE_GOLD floor is the guards' bribes (user
            # 2026-11-22): a raid needs keys AND gold.
            and DEATH_GULCH_BRIBE_GOLD <= party.gold < raid_gold_target(party, _DEATH_GULCH_GOLD_CAP)
            # Never raid for gold nothing will spend (user ruling 2026-11-22).
            and gold_has_a_use(party)
            and sum(m.keys for m in living) >= DEATH_GULCH_KEYS
        )

    def _portal_dest(self, state_machine, screen, portals, label: str):
        """A portal Destination; arriving enters it (waiting for Dawn's double new moon)."""

        def _enter() -> int:
            party = screen.party
            if (party.x, party.y) == _DAWN_PORTAL and not self._dawn_open(screen):
                return self._emit_key(state_machine, pygame.K_SPACE)
            if label == "death_gulch":
                # Fill the APPAR UNEM caster at the gate: MP comes back +1 a
                # turn out here, +1 every 4 inside, where a raid otherwise
                # waits for it (user 2026-11-22: the standing still on
                # raids is MP; entering with 1-8 MP was common). Re-entry
                # costs bribes and keys, so this is the free refill point.
                caster = self._mana_caster(party)
                if (
                    caster is not None and caster.mp < caster.max_mp
                    and not self._skip_gate_mana_wait(screen, party)
                ):
                    return self._emit_key(state_machine, pygame.K_SPACE)
            if label == "exodus":
                key = self._ready_for_exodus(state_machine, party)
                if key is not None:
                    return key
                if self.stop_before_exodus and not self._stopped_before_exodus:
                    return self._stop_before_exodus(state_machine, screen)
            return self._emit_key(state_machine, pygame.K_e)

        return Destination(frozenset(portals), Transport.FOOT, label), _enter

    def _skip_gate_mana_wait(self, screen, party) -> bool:
        """Go into Death Gulch now rather than pass this turn at its gate for
        the caster's MP (it comes back inside too, four times slower: the
        gate stays the refill point while nothing below holds).

        - The whirlpool is within _WHIRL_GATE_CLEAR of the ship the party
          left (``_ship_whirl_exposed``; re-read every turn of the wait).
          Batch base-70e134b seed 7: ship at (54, 34), the whirlpool sank
          it at step 42,724 while the party stood on the gate for MP
          between raids; the strip has no other way off (no pirate ever
          came), and the party starved with 21,548 gold.
        - The party is under the town rest's line (TOWN_REST_BELOW_PCT):
          the rest just inside heals it (_dg_rest_spot).
        - A dragon or pirate is within _SHOOT_VIEW: their shots cross the
          channel (seed 75 of that batch: a dragon three tiles off breathed
          on the party waiting there; the Cleric's heals spent the MP it
          waited for, ~3,700 steps until the food ran out). Other monsters
          across the water can't touch the party, and one on the strip is
          met as anywhere (going in for every orc in view made the raids
          ~14% longer, batch dgstrip-a12540f)."""
        gmap = getattr(screen, "game_map", None)
        if gmap is None:
            return False
        if needs_heal(party, TOWN_REST_BELOW_PCT):
            return True
        w, h = gmap.width, gmap.height
        pos = (party.x, party.y)
        for c in getattr(screen, "creatures", ()) or ():
            if "x" not in c or "y" not in c or creature_name(c) not in _GATE_SHOOTERS:
                continue
            if _cheb(w, h, pos, (c["x"], c["y"])) <= _SHOOT_VIEW:
                return True
        return self._ship_whirl_exposed(screen, gmap, party)

    def _ship_whirl_exposed(self, screen, gmap, party) -> bool:
        """The whirlpool is within _WHIRL_GATE_CLEAR (Chebyshev) of the
        frigate the party left (its last X): a move or two from sinking it."""
        lt = self._last_transition
        if lt is None or lt.kind != "X" or lt.pos not in self._frigate_costs(party, screen):
            return False
        w, h = gmap.width, gmap.height
        return any(_cheb(w, h, lt.pos, t) <= _WHIRL_GATE_CLEAR for t in self._whirl_tiles(screen))

    def _stop_before_exodus(self, state_machine, screen) -> None:
        """--stop-before-exodus: at the gate, healed and full of MP, turn
        autoplay off so the player goes in, fights and sees the ending."""
        self._stopped_before_exodus = True
        self.enabled = False
        self.one_goal_mode, self.one_goal = False, None  # the Exodus rule wins over F8
        self._key_queue.clear()
        self._timer = 0.0
        state_machine.autoplay_enabled = False
        log = getattr(screen, "text_log", None)
        if log is not None:
            log.add_message("Autoplay stops at the Castle of Death.")
            log.add_message("Enter when ready (F9 resumes).")
        return None

    def _ready_for_exodus(self, state_machine, party) -> int | None:
        """At Castle Exodus's gate: cure poison first (saving the ALCORT
        caster's MP instead of burning it on Sanctu), then everyone to full
        HP, then pass turns until every caster's MP is full, then go in
        (user 2026-11-23). Nothing rests inside the castle, so this is the
        last refill before the final fight."""
        living = [(i + 1, m) for i, m in enumerate(party.members) if not m.is_dead()]
        poisoned = [i for i, m in living if m.status == Status.POISONED]
        if poisoned and POLICY.party_has_alcort(party):
            alcort = POLICY.find_spell_caster(party, Spell.ALCORT, min_mp=35)
            if alcort is not None:
                self._queue_text(
                    self._cast_text(party, alcort[0], Spell.ALCORT, f"h{poisoned[0]}"),
                    enter=False,
                )
                return self._emit_key(state_machine, pygame.K_c)
            saving_for_alcort = all(m.hp > 25 for _, m in living)
        else:
            saving_for_alcort = False
        hurt = [(i, m) for i, m in living if m.hp < m.max_hp]
        if hurt:
            healer_hit = POLICY.find_spell_caster(
                party, Spell.SANCTU, min_mp=10, exclude_alcort_savers=saving_for_alcort
            )
            if healer_hit is not None:
                patient = min(hurt, key=lambda im: im[1].hp / max(1, im[1].max_hp))[0]
                self._queue_text(self._cast_text(party, healer_hit[0], Spell.SANCTU, f"c{patient}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)
            return self._emit_key(state_machine, pygame.K_SPACE)
        if any(m.mp < m.max_mp for _, m in living):
            return self._emit_key(state_machine, pygame.K_SPACE)
        return None

    @staticmethod
    def _dawn_open(screen) -> bool:
        return getattr(screen, "trammel_phase", 0) == 0 and getattr(screen, "felucca_phase", 0) == 0

    def _mainland(self, gmap, party) -> frozenset[tuple[int, int]]:
        terr = terrain_for(gmap, party, 0)
        cache = getattr(self, "_mainland_cache", None)
        if cache is not None and cache[0] is terr:
            return cache[1]
        seen = {_BRITAIN_PORTAL}
        q = deque([_BRITAIN_PORTAL])
        while q:
            cx, cy = q.popleft()
            for n in terr.neighbours(cx, cy):
                if n not in seen and n in terr.foot:
                    seen.add(n)
                    q.append(n)
        result = frozenset(seen)
        self._mainland_cache = (terr, result)
        return result

    def _destination_for(self, state_machine, screen, gmap, party, px, py, goal, living, cur_map_id):
        """Name where the goal wants the party (and what to do on arrival)."""
        sm = state_machine

        if goal == Goal.DIG_EXOTICS:
            target = self._dig_target(gmap, party, px, py)
            if target is None:
                return None, None
            tx, ty, m_idx = target

            def _dig() -> int:
                self._queue_text("DIG", enter=True)
                self._queue_text(str(m_idx), enter=False)
                return self._emit_key(sm, pygame.K_o)

            return Destination(frozenset({(tx, ty)}), Transport.FOOT, f"dig{tx},{ty}"), _dig

        if goal == Goal.CONQUER_EXODUS:
            snake_tile = gmap.get_tile(10, 58)
            snake_active = snake_tile is not None and str(getattr(snake_tile, "name", "")).startswith("snake")
            # LairWare's EVOCARE carries the party three rows past the serpent,
            # which stays (UltimaMain.c:2569-2590): once inside Exodus's
            # enclosure (x 7-13, y 51-56) head for the castle.
            past_snake = 7 <= px <= 13 and 51 <= py <= 56
            if snake_active and cur_map_id == 0 and not past_snake:
                def _evocare() -> int:
                    snake_idx = next(
                        (i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.marks[2] > 0),
                        1,
                    )
                    self._queue_text(str(snake_idx), enter=False)
                    self._queue_text("EVOCARE", enter=True)
                    return self._emit_key(sm, pygame.K_y)

                return Destination(frozenset({(10, 59)}), Transport.SHIP, "snake"), _evocare
            return self._portal_dest(sm, screen, {(10, 53)}, "exodus")

        if goal == Goal.AMBROSIA_CARDS_SHRINES:
            return self._ambrosia_destination(sm, party, px, py, living)

        if goal == Goal.EXIT_AMBROSIA:
            here = self._card_search_here(sm, party, px, py)
            if here is not None:
                return here
            return (
                Destination(frozenset({_AMBROSIA_EXIT}), Transport.SHIP, "exit_ambrosia"),
                lambda: self._emit_key(sm, pygame.K_SPACE),
            )

        if goal == Goal.SAIL_WHIRLPOOL:
            whirlpools = frozenset(
                (c["x"], c["y"])
                for c in getattr(screen, "creatures", ())
                if creature_name(c) == "whirlpool" and "x" in c and "y" in c
            )
            if whirlpools:
                self._whirl_missing = False
                return (
                    Destination(whirlpools, Transport.SHIP, "whirlpool", moving=True),
                    lambda: self._emit_key(sm, pygame.K_SPACE),
                )
            # LairWare's whirlpool can't be removed (WhirlX/WhirlY sit outside
            # Monsters[]), and the creature list is read afresh every tick.
            # Should it be missing anyway, say so once and try the guessed
            # spots in turn, moving on from each one reached: never pass on
            # a guess (trace_20261125-184644 sat at (17, 48) for
            # ~11,000 steps).
            if not getattr(self, "_whirl_missing", False):
                self._whirl_missing = True
                _log.warning("autoplay: no whirlpool on Sosaria; trying guessed spots")
            guess = _WHIRLPOOL_GUESSES[self._whirl_guess % len(_WHIRLPOOL_GUESSES)]

            def _next_guess() -> int:
                self._whirl_guess += 1
                return self._emit_key(sm, pygame.K_SPACE)

            return (
                Destination(frozenset({guess}), Transport.SHIP, f"whirlpool?{guess[0]},{guess[1]}"),
                _next_guess,
            )

        if goal == Goal.GET_MARK_KINGS:
            return self._portal_dest(sm, screen, {(46, 7)}, "dungeon_kings")

        if goal == Goal.GET_REMAINING_MARKS:
            # User ruling 2026-11-25: Fire and Force together in the Fires
            # of Hell, then Snake (planner.next_mark_dungeon).
            if next_mark_dungeon(party) == 19:
                return self._portal_dest(sm, screen, {(58, 44)}, "dungeon_snake")
            return self._portal_dest(sm, screen, {(49, 34)}, "dungeon_fire_force")

        if goal == Goal.BUY_FOOD:
            dawn = self._dawn_open(screen)
            portals = {
                (i[0], i[1]) for mid, i in _FOOD_TOWNS.items()
                if (mid != 11 or dawn) and mid != _MAP_DEATH_GULCH
            }
            if (
                cur_map_id == 0
                and self._can_shop_death_gulch(party)
                and self._on_death_gulch_strip(gmap, party, (px, py))
            ):
                portals = {_DEATH_GULCH_PORTAL}
            return self._portal_dest(sm, screen, portals, "food" + ("+dawn" if dawn else ""))

        if goal in (Goal.RESURRECT_DEAD, Goal.CURE_POISON):
            dawn = self._dawn_open(screen)
            portals = {(i[0], i[1]) for mid, i in _HEALER_TOWNS.items() if mid != 11 or dawn}
            return self._portal_dest(sm, screen, portals, "healer" + ("+dawn" if dawn else ""))

        if goal in (Goal.BUY_KEYS, Goal.BUY_TORCHES):
            dawn = self._dawn_open(screen)
            return self._portal_dest(
                sm, screen, {(i[0], i[1]) for mid, i in _GUILD_TOWNS.items() if mid != 11 or dawn}, "guild"
            )

        if goal == Goal.OUTFIT_BRITAIN:
            return self._portal_dest(
                sm, screen, {(i[0], i[1]) for mid, i in _SHOP_TOWNS.items() if mid != 11}, "shop"
            )

        # GRIND_AND_LEVEL (and any legacy goal): level up, Death Gulch, or the mainland.
        if cur_map_id != 0:
            return None, None
        if any(self._can_level_at_british(m) for m in living):
            return self._portal_dest(sm, screen, {_CASTLE_BRITISH}, "lord_british")
        if self._wants_death_gulch(party, living, cur_map_id, goal):
            return self._portal_dest(sm, screen, {(56, 31)}, "death_gulch")
        if self.raid_strategy == "dungeon":
            from py_exodus.autoplay.dungeon_raid import wants_dungeon_raid

            tier = wants_dungeon_raid(
                party,
                living,
                cur_map_id,
                goal,
                can_level_fn=self._can_level_at_british,
                ow_turn=self._ow_turn,
                cooldown_until=self._raid_cooldown_until,
            )
            if tier is not None:
                return self._portal_dest(sm, screen, {tier.portal}, f"dungeon_raid_{tier.name}")
        hunt = self._monster_hunt_dest(sm, screen, gmap, party, living)
        if hunt is not None:
            return hunt
        return Destination(self._mainland(gmap, party), Transport.FOOT, "mainland"), None

    # Grind turns with no land monster the grind can walk to, before the
    # party goes after one anywhere (_monster_hunt_dest).
    _GRIND_IDLE_HUNT = 500
    _grind_idle = 0
    # Turns to wait after a hunt found no trip, before trying again.
    _HUNT_RETRY_TURNS = 300
    _hunt_retry_at = 0
    # The hunt is for a strong party (it may sail or gate to daemons and
    # dragons in walled-in valleys and on islands).
    _HUNT_MIN_LEVEL = 15

    def _monster_hunt_dest(self, sm, screen, gmap, party, living):
        """A trip to a land monster anywhere on Sosaria, by foot, frigate or
        moongate, once the grind has gone ``_GRIND_IDLE_HUNT`` turns with no
        land monster it could walk to (or None).

        LairWare never removes a surface monster and spawns into a free slot
        only (SpawnMonster, UltimaMisc.c:1141-1189: 32 slots). Monsters
        spawned in the walled-in valleys (the one west of Lord British's
        castle, reached by the moongate at (31, 31)) or on islands can never
        reach the mainland, so once they fill the slots nothing spawns
        there again, pirates included. Batch dgbribes-5cf120f seed 51: the
        last fight was at step 75,469; then 20,000 steps of patrol with 32
        such monsters in the table and six frigates parked about, the
        Fighter and Cleric stuck at levels 24 and 23, food runs taking the
        gold from 7,001 to 0, and the party starved. Each one killed frees a
        slot for a new monster, on the mainland as likely as not."""
        if self._grind_idle < self._GRIND_IDLE_HUNT or not living:
            return None
        if min(m.level for m in living) < self._HUNT_MIN_LEVEL or self._ow_turn < self._hunt_retry_at:
            return None
        terr = terrain_for(gmap, party, 0)
        prey: set[tuple[int, int]] = set()
        tiles: set[tuple[int, int]] = set()
        for c in getattr(screen, "creatures", ()) or ():
            if "x" not in c or "y" not in c:
                continue
            name = creature_name(c)
            if name == "whirlpool" or name in SEA_MONSTERS:
                continue
            prey.add((c["x"], c["y"]))
            tiles.update(n for n in terr.neighbours(c["x"], c["y"]) if n in terr.foot)
        if not tiles:
            return None

        def _strike() -> int:
            pos = (party.x, party.y)
            near = {p for p in prey if p in set(terr.neighbours(*pos))}
            if near:
                d = find_2d_step(gmap, pos, near, Transport.FOOT, party=party)
                if d is not None:
                    return self._emit_key(sm, _DIR_TO_KEY[d])
            return self._emit_key(sm, pygame.K_SPACE)

        return Destination(frozenset(tiles), Transport.FOOT, "monster_hunt", moving=True), _strike

    def _dig_target(self, gmap, party, px, py) -> tuple[int, int, int] | None:
        need_wpn_idx = next(
            (
                i + 1
                for i, m in enumerate(party.members)
                if not m.is_dead() and m.weapon != WeaponType.EXOTIC and m.weapons.get(WeaponType.EXOTIC, 0) == 0
            ),
            None,
        )
        need_arm_idx = next(
            (
                i + 1
                for i, m in enumerate(party.members)
                if not m.is_dead() and m.armor != ArmorType.EXOTIC and m.armors.get(ArmorType.EXOTIC, 0) == 0
            ),
            None,
        )
        if need_wpn_idx is not None and need_arm_idx is not None:
            arm_d = manhattan(gmap.width, gmap.height, (px, py), _EXOTIC_ARMOR_SITE)
            wpn_d = manhattan(gmap.width, gmap.height, (px, py), _EXOTIC_WEAPON_SITE)
            if arm_d <= wpn_d:
                return (*_EXOTIC_ARMOR_SITE, need_arm_idx)
            return (*_EXOTIC_WEAPON_SITE, need_wpn_idx)
        if need_arm_idx is not None:
            return (*_EXOTIC_ARMOR_SITE, need_arm_idx)
        if need_wpn_idx is not None:
            return (*_EXOTIC_WEAPON_SITE, need_wpn_idx)
        return None

    def _ambrosia_destination(self, sm, party, px, py, living):
        """ALCORT wisdom first (it is why the trip is cheap to start), then
        the cards, then planner.SHRINE_PLAN in order with whatever gold is
        left above the reserve."""
        goal = self._next_shrine(party)
        can_pay = party.gold >= SHRINE_RESERVE + 100
        if (
            goal is not None
            and can_pay
            and goal[1] in ("wisdom", "intelligence")
            and alcort_wisdom_gap(party)
        ):
            return self._shrine_dest(sm, party, goal)
        here = self._card_search_here(sm, party, px, py)
        if here is not None:
            return here
        uncollected = [
            (tx, ty, card_idx)
            for tx, ty, card_idx in _AMBROSIA_CARD_SITES
            if not any(m.cards[card_idx] > 0 for m in living)
        ]
        if uncollected:
            # On arrival _card_search_here (above) does the searching; a
            # site reached with no able member to search it waits.
            return (
                Destination(frozenset((tx, ty) for tx, ty, _ in uncollected), Transport.FOOT, "cards"),
                lambda: self._emit_key(sm, pygame.K_SPACE),
            )

        if goal is None or not can_pay:
            return (
                Destination(frozenset({_AMBROSIA_EXIT}), Transport.SHIP, "exit_ambrosia"),
                lambda: self._emit_key(sm, pygame.K_SPACE),
            )
        return self._shrine_dest(sm, party, goal)

    def _card_search_here(self, sm, party, px, py):
        """At an Ambrosia card site, the first able member still without
        its Card searches. LairWare's card search is the Other word SEARCH
        (UltimaMisc.c:2445-2453; S is Steal, ledger C-23) and credits only
        the searcher (``Player[rosNum][14] |= bits[xpos & 3]``), so each
        member searches in turn. Every living member takes every Card
        while the party is there anyway (user 2026-12-01: insurance against
        the one holder dying, in Castle Exodus say); it adds no trip and no
        site to one. None when there is nothing to search here."""
        card_idx = next((c for tx, ty, c in _AMBROSIA_CARD_SITES if (tx, ty) == (px, py)), None)
        if card_idx is None:
            return None
        who = next((i for i, m in _able(party) if m.cards[card_idx] <= 0), None)
        if who is None:
            return None

        def _search() -> int:
            self._queue_text("SEARCH", enter=True)
            self._queue_text(str(who), enter=False)
            return self._emit_key(sm, pygame.K_o)

        return Destination(frozenset({(px, py)}), Transport.FOOT, "cards"), _search

    _SHRINE_SITES = {
        "wisdom": (55, 27),
        "intelligence": (6, 6),
        "strength": (4, 36),
        "dexterity": (45, 52),
    }

    def _shrine_dest(self, sm, party, goal):
        """Walk to the shrine for ``goal``; on arrival pool gold on the
        member (J) when they cannot pay a point, then enter (E)."""
        m_idx = goal[0] + 1
        sx, sy = self._SHRINE_SITES[goal[1]]

        def _shrine() -> int:
            # Gold is spread over the members (gold_hand_off), so pool it
            # on the member (J) whenever their purse is short of a full
            # offering (9 points) that the step and the party can pay. J
            # fills them to the cap or empties every other purse, so it
            # never repeats.
            member = party.members[m_idx - 1]
            gap = goal[3] - getattr(member, goal[1], 0)
            want = 100 * min(9, max(1, gap), max(1, (party.gold - SHRINE_RESERVE) // 100))
            if member.gold < want and party.gold > member.gold and member.gold < 9999:
                self._join_gold_member_idx = m_idx
                return self._emit_key(sm, pygame.K_j)
            return self._emit_key(sm, pygame.K_e)

        return Destination(frozenset({(sx, sy)}), Transport.FOOT, f"shrine{sx},{sy}"), _shrine

    # -- trip follower: the ONLY place that emits B or X -----------------

    def _frigate_costs(self, party, screen) -> dict[tuple[int, int], float]:
        return {
            (obj.get("x"), obj.get("y")): 0.0
            for obj in objects_on(party, getattr(screen, "game_map", None))
            if str(obj.get("tile", "")).lower() == "frigate"
        }

    def _replan(self, gmap, party, screen, map_id, pos, mode, dest) -> TripPlan | None:
        frig = self._frigate_costs(party, screen)
        danger: dict[tuple[int, int], float] = {}
        th = self._threats
        if th is not None:
            for t in th.squid_coast:
                danger[t] = _DANGER_SQUID_COAST
            for t in th.lanes:
                danger[t] = _DANGER_HARD
            for t in th.squid_engage:
                danger[t] = _DANGER_HARD
        for t in self._active_blocks():
            danger[t] = float("inf")
        plan = plan_trip(
            gmap,
            party,
            map_id,
            pos,
            mode,
            dest,
            frig,
            pirates=frozenset(th.pirates) if th is not None else frozenset(),
            pirates_spawn=(map_id == 0),
            last_transition=self._last_transition,
            turn=self._ow_turn,
            danger=danger,
        )
        self._trip = plan
        self._trip_frigates = frozenset(frig)
        self._trip_planned_at = self._ow_turn
        self._trip_stuck = 0
        if self.tracer is not None:
            self.tracer.note(
                "trip",
                {"dest": dest.label, "found": False} if plan is None else {
                    "dest": dest.label,
                    "cost": round(plan.cost, 1),
                    "legs": [(leg.mode.name, leg.end, leg.action) for leg in plan.legs],
                },
            )
        return plan

    @staticmethod
    def _next_path_tile(plan, pos) -> tuple[int, int] | None:
        """The tile after ``pos`` on the plan's path, else the first leg's end."""
        path = [(x, y) for x, y, _m in (plan.path or ())]
        for i, t in enumerate(path[:-1]):
            if t == pos:
                for n in path[i + 1:]:
                    if n != pos:
                        return n
        end = plan.legs[0].end
        return end if end != pos else None

    def _trip_drive(self, state_machine, screen, gmap, party, px, py, map_id, dest):
        """Advance the committed trip toward ``dest``. Returns a key, _ARRIVED or None (no route)."""
        self._ow_turn += 1
        pos = (px, py)
        mode = Transport.SHIP if party.transport == Transport.SHIP else Transport.FOOT
        if pos == self._trip_last_pos:
            self._trip_stuck += 1
            self._trip_still += 1
        else:
            self._trip_stuck = 0
            self._trip_still = 0
        self._trip_last_pos = pos

        plan = self._trip
        # A finished gate hop: we stand on the destination site.
        if plan is not None and plan.legs and plan.legs[0].action == "GATE":
            gates = getattr(gmap, "moongates", ()) or ()
            gd = plan.legs[0].gate_dest
            if gd is not None and gd < len(gates) and pos == (gates[gd].x, gates[gd].y):
                plan.legs.pop(0)
                self._trip_stuck = 0
                self._gate_wait = None
        frig_sig = frozenset(self._frigate_costs(party, screen))
        waiting = plan is not None and plan.legs and plan.legs[0].action in ("GATE", "CAPTURE") and pos == plan.legs[0].end
        # A gate leg never stands on its site (4b7046c): it waits beside it
        # or roams within _GATE_ROAM_RADIUS, and its own bound is
        # _GATE_LEG_MAX_TURNS. Barring tiles there after _TRIP_STILL_TURNS
        # barred the site itself every 60 turns (review of 4458b6f: the
        # 3-tile east strip by Castle Exodus, phase 18 reached food 0).
        if (
            not waiting and plan is not None and plan.legs and plan.legs[0].action == "GATE"
            and plan.legs[0].gate_src is not None
        ):
            gates = getattr(gmap, "moongates", ()) or ()
            src = plan.legs[0].gate_src
            if src < len(gates):
                waiting = manhattan(
                    gmap.width, gmap.height, pos, (gates[src].x, gates[src].y)
                ) <= _GATE_ROAM_RADIUS
        # No-progress guard. _trip_stuck drives the replan at
        # _TRIP_STUCK_TURNS and is reset by every replan; _trip_still only
        # by a change of tile. A replan that gives the same plan again means
        # a step the plan relies on is refused (a parked frigate on the
        # landing tile, live trace 2026-11-25, trace_20261125-180541,
        # ~3,200 turns). At _TRIP_STILL_TURNS on one tile the next tile of
        # the planned path is barred for _BLOCK_TURNS and the trip replans
        # around it. A destination tile is never barred (that would leave
        # the goal unreachable): the trip only replans, and the blocked
        # tile's neighbours stay open as other ways in.
        if (
            plan is not None
            and plan.legs
            and not waiting
            and self._trip_still >= _TRIP_STILL_TURNS
        ):
            nxt = self._next_path_tile(plan, pos)
            if nxt is not None and nxt not in dest.tiles:
                self._blocked_tiles[nxt] = self._ow_turn + _BLOCK_TURNS
            self._trip_still = 0
            plan = self._trip = None
        if (
            plan is None
            or plan.map_id != map_id
            or not plan.legs
            or plan.dest.label != dest.label
            or plan.dest.need != dest.need
            or (not dest.moving and plan.dest.tiles != dest.tiles)
            or plan.legs[0].mode != mode
            or frig_sig != self._trip_frigates
            or self._ow_turn - self._trip_planned_at > _TRIP_REPLAN_TURNS
            or (self._trip_stuck >= _TRIP_STUCK_TURNS and not waiting)
            or self._off_route(plan, pos, gmap)
        ):
            plan = self._replan(gmap, party, screen, map_id, pos, mode, dest)
        if plan is None or not plan.legs:
            return None

        leg = plan.legs[0]
        if leg.action != "GATE":
            self._gate_wait = None
        if leg.action == "ARRIVE":
            if pos in dest.tiles and (dest.need is None or dest.need == mode):
                self._wind_commit = None  # a headwind commitment ends on arrival
                return _ARRIVED
            # Head for the tile the plan chose; only drifting targets
            # (whirlpools) are re-read every tick.
            target = set(dest.tiles) if dest.moving else {leg.end}
            near = self._last_steps_into_town(gmap, party, pos, target)
            if near:
                saved = self._overworld_avoid
                self._overworld_avoid = set(saved or ()) - near
                try:
                    return self._move_toward(state_machine, gmap, party, pos, target)
                finally:
                    self._overworld_avoid = saved
            return self._move_toward(state_machine, gmap, party, pos, target)

        if leg.action == "GATE":
            return self._drive_gate(state_machine, screen, gmap, party, pos, leg)

        # A capture leg is a hunt/patrol along that water's coast: once the
        # planned coast tile is reachable on foot, the capture driver steers.
        # (Pulling the party back to leg.end first undid every patrol step,
        # pacing two tiles forever; rules-c84c7c6 batch, 2026-11-22.)
        if leg.action == "CAPTURE" and leg.end in self._foot_reachable(gmap, party, pos):
            return self._drive_capture(state_machine, screen, gmap, party, pos, leg, map_id)

        if leg.action == "X" and map_id == 0:
            key = self._whirl_landing_wait(state_machine, screen, gmap, party, pos, leg.end)
            if key is not None:
                return key

        if pos != leg.end:
            return self._move_toward(state_machine, gmap, party, pos, {leg.end})

        if leg.action == "B":
            if pos in frig_sig:
                plan.legs.pop(0)
                self._last_transition = Transition("B", pos, self._ow_turn)
                self._trip_frigates = frig_sig - {pos}
                return self._emit_key(state_machine, pygame.K_b)
            self._trip = None
            return self._emit_key(state_machine, pygame.K_SPACE)
        if leg.action == "X":
            plan.legs.pop(0)
            self._last_transition = Transition("X", pos, self._ow_turn)
            self._trip_frigates = frig_sig | {pos}
            return self._emit_key(state_machine, pygame.K_x)
        if leg.action == "CAPTURE":
            return self._drive_capture(state_machine, screen, gmap, party, pos, leg, map_id)
        return None

    @staticmethod
    def _whirl_tiles(screen) -> list[tuple[int, int]]:
        return [
            (c["x"], c["y"])
            for c in getattr(screen, "creatures", ())
            if creature_name(c) == "whirlpool" and "x" in c and "y" in c
        ]

    def _whirl_landing_wait(self, state_machine, screen, gmap, party, pos, landing) -> int | None:
        """A key that keeps the ship off the landing while the whirlpool is
        within _WHIRL_LANDING_CLEAR of it, or None to land as planned.

        Only near the landing (3 tiles): farther out the ship sails on.
        Waiting, the ship passes turns, or stands off a tile when the
        whirlpool is next to it."""
        w, h = gmap.width, gmap.height
        whirls = self._whirl_tiles(screen)
        if not whirls or manhattan(w, h, pos, landing) > 3:
            return None
        near = min(_cheb(w, h, landing, t) for t in whirls) <= _WHIRL_LANDING_CLEAR
        if not self._whirl_hold_step(near):
            return None

        def room(t: tuple[int, int]) -> tuple[int, int]:
            return (
                min(_cheb(w, h, t, x) for x in whirls),
                min(manhattan(w, h, t, x) for x in whirls),
            )

        here = room(pos)
        if here[0] <= 1:
            # Stand off: the sea step that puts the most water between ship
            # and whirlpool, by Chebyshev then Manhattan distance, so a step
            # that stays alongside but opens the gap still counts.
            blocked = headwind(getattr(party, "wind_direction", None))
            frig = set(self._frigate_costs(party, screen))
            taken = {(c.get("x"), c.get("y")) for c in getattr(screen, "creatures", ())}
            best = None
            for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                if d == blocked or getattr(party, "wind_direction", None) is None:
                    continue
                n = ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h)
                if n in frig or n in taken or not can_move_to(gmap, n[0], n[1], Transport.SHIP, party=party):
                    continue
                r = room(n)
                if r > here and (best is None or r > best[0]):
                    best = (r, d)
            if best is not None:
                return self._emit_key(state_machine, _DIR_TO_KEY[best[1]])
        return self._emit_key(state_machine, pygame.K_SPACE)

    def _whirl_reboard(self, state_machine, screen, gmap, party, pos, map_id) -> int | None:
        """Ashore with the whirlpool next to the ship the party left (its
        next move may sink it): walk back and board, when the ship is at
        most _WHIRL_REBOARD_STEPS away. None otherwise."""
        lt = self._last_transition
        if map_id != 0 or party.transport == Transport.SHIP or lt is None or lt.kind != "X":
            return None
        ship = lt.pos
        w, h = gmap.width, gmap.height
        if ship not in self._frigate_costs(party, screen):
            return None
        if not any(_cheb(w, h, ship, t) <= 1 for t in self._whirl_tiles(screen)):
            return None
        if manhattan(w, h, pos, ship) > _WHIRL_REBOARD_STEPS:
            return None
        trip = self._trip
        reboarding = trip is not None and trip.dest.label == "whirl_reboard"
        if not reboarding:
            if self._ow_turn < self._whirl_reboard_until:
                return None
            self._whirl_reboard_until = self._ow_turn + _WHIRL_REBOARD_COOLDOWN
        key = self._trip_drive(
            state_machine, screen, gmap, party, pos[0], pos[1], map_id,
            Destination(frozenset({ship}), Transport.SHIP, "whirl_reboard"),
        )
        if key is None or key is _ARRIVED:
            # No way back this turn: pass it rather than fall through to the
            # goal's trip, which would drive the trip a second time in one
            # step (89c1bf4 review). Bounded: the reboard trip is dropped,
            # and the cooldown keeps the next turn from starting another.
            self._trip = None
            return self._emit_key(state_machine, pygame.K_SPACE)
        return key

    def _whirl_hold_step(self, near: bool) -> bool:
        """One turn of the landing hold: True holds the ship (pass a turn).

        Bounded: a hold lasts _WHIRL_HOLD_TURNS at most, then the party goes
        ashore and accepts the risk, and no hold starts again for
        _WHIRL_HOLD_COOLDOWN turns, so landings can't hold-and-replan in a
        loop. The whirlpool moving out of reach lets the ship land at once,
        but doesn't end the hold's window: a whirlpool drifting in and out
        of reach gets the _WHIRL_HOLD_TURNS once, not afresh each time
        (89c1bf4 review), and the cooldown runs from the window's end."""
        turn = self._ow_turn
        start = self._whirl_hold_from
        if start is not None and turn - start >= _WHIRL_HOLD_TURNS:
            self._whirl_hold_from = None
            self._whirl_hold_until = start + _WHIRL_HOLD_TURNS + _WHIRL_HOLD_COOLDOWN
            start = None
            # A window that ran out long ago (the hold drifted out and no
            # landing came until now) is no reason to land beside the
            # whirlpool: past the cooldown a new hold may start (review of
            # 4ecd649). Inside it the ship lands, as before.
            if turn < self._whirl_hold_until:
                return False
        if not near:
            return False
        if start is None:
            if turn < self._whirl_hold_until:
                return False
            self._whirl_hold_from = turn
        return True

    @staticmethod
    def _off_route(plan: TripPlan, pos: tuple[int, int], gmap) -> bool:
        """Far (> 3 tiles) from every tile of the planned path: teleported or lost."""
        if not plan.path:
            return False
        w, h = gmap.width, gmap.height
        return all(manhattan(w, h, pos, (x, y)) > 3 for x, y, _ in plan.path)

    def _open_gate_step(self, screen, gmap, party, pos) -> int | None:
        """Key for the step onto the trip's moongate when it is open now
        (trammel == src, felucca == dst) and orthogonally adjacent; else None."""
        plan = self._trip
        if plan is None or not plan.legs or plan.legs[0].action != "GATE":
            return None
        leg = plan.legs[0]
        gates = getattr(gmap, "moongates", ()) or ()
        src, dst = leg.gate_src, leg.gate_dest
        if src is None or dst is None or src >= len(gates):
            return None
        if getattr(screen, "trammel_phase", -1) != src or getattr(screen, "felucca_phase", -1) != dst:
            return None
        site = (gates[src].x, gates[src].y)
        w, h = gmap.width, gmap.height
        for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
            if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) == site:
                return _DIR_TO_KEY[d]
        return None

    def _drive_gate(self, state_machine, screen, gmap, party, pos, leg: Leg) -> int:
        """Within a few steps of the moongate, firing lanes don't block the
        way in: through it, the threat is gone (batch 0442fe7 seed 125: a
        pirate's lanes covered the gate at (57, 46) and its one open
        neighbour; the party waited two tiles off for ~2,500 steps and
        starved with 974 gold)."""
        gates = getattr(gmap, "moongates", ()) or ()
        src = leg.gate_src
        th = self._threats
        if (
            th is not None
            and party.transport == Transport.FOOT
            and src is not None
            and src < len(gates)
            and manhattan(gmap.width, gmap.height, pos, (gates[src].x, gates[src].y)) <= _TOWN_DASH_STEPS
        ):
            saved = self._overworld_avoid
            self._overworld_avoid = set(saved or ()) - th.hard_avoid()
            try:
                return self._drive_gate_inner(state_machine, screen, gmap, party, pos, leg)
            finally:
                self._overworld_avoid = saved
        return self._drive_gate_inner(state_machine, screen, gmap, party, pos, leg)

    def _drive_gate_inner(self, state_machine, screen, gmap, party, pos, leg: Leg) -> int:
        """Take moongate ``src`` to ``dst`` without standing around.

        User rule (2026-11-21): watch the phases, roam the area fighting what
        comes until the gate is about to open, and be next to it in time.
        The phase steps every 4 surface turns; an open gate stays one phase.

        No step but the one through lands on a gate site, and the party never
        stands on one: the moon can turn on that very step, and whatever
        gate opens under the party then takes it (live check seed 2 at
        bdbd73a: the roam crossed (12, 55) as gate 5 opened to felucca 7,
        every 96 turns, until the party starved with 6,223 gold).
        Past ``_GATE_LEG_MAX_TURNS`` near the gate the leg gives up: the
        site is barred for ``_BLOCK_TURNS`` and the trip replans.
        """
        gates = getattr(gmap, "moongates", ()) or ()
        src, dst = leg.gate_src, leg.gate_dest
        if src is None or dst is None or src >= len(gates):
            self._trip = None
            return self._emit_key(state_machine, pygame.K_SPACE)
        site = (gates[src].x, gates[src].y)
        sites = frozenset((g.x, g.y) for g in gates)
        w, h = gmap.width, gmap.height
        self._trip_stuck = 0
        k = self._phases_until_gate(party, src, dst)
        turns_left = 4 * k
        dist = manhattan(w, h, pos, site)
        if dist <= _GATE_ROAM_RADIUS:
            if self._gate_wait is None or self._gate_wait[0] != (src, dst):
                self._gate_wait = [(src, dst), 0]
            self._gate_wait[1] += 1
            if self._gate_wait[1] > _GATE_LEG_MAX_TURNS:
                self._gate_wait = None
                self._blocked_tiles[site] = self._ow_turn + _BLOCK_TURNS
                self._trip = None
                return self._emit_key(state_machine, pygame.K_SPACE)
        adjacent = {
            ((site[0] + dx) % w, (site[1] + dy) % h)
            for dx, dy in _NEIGHBOURS4
        } - sites
        if pos in sites:
            off = {((pos[0] + dx) % w, (pos[1] + dy) % h) for dx, dy in _NEIGHBOURS4} - sites
            return self._move_toward(state_machine, gmap, party, pos, (adjacent & off) or off, never=sites)
        if dist == 1:
            if k == 0 and getattr(screen, "trammel_phase", -1) == src and getattr(screen, "felucca_phase", -1) == dst:
                d = next(
                    d for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST)
                    if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) == site
                )
                return self._emit_key(state_machine, _DIR_TO_KEY[d])
            if turns_left <= _GATE_WAIT_TURNS:
                return self._emit_key(state_machine, pygame.K_SPACE)  # opens in moments
        if turns_left <= dist + _GATE_WAIT_TURNS:
            if pos in adjacent:
                return self._emit_key(state_machine, pygame.K_SPACE)
            return self._move_toward(state_machine, gmap, party, pos, adjacent, never=sites)
        # Roam near the gate: fight what is around, else wander a little.
        prey = {
            (c["x"], c["y"])
            for c in getattr(screen, "creatures", ()) or ()
            if "x" in c and "y" in c
            and creature_name(c) not in SEA_MONSTERS and creature_name(c) != "whirlpool"
            and manhattan(w, h, site, (c["x"], c["y"])) <= _GATE_ROAM_RADIUS + 3
        }
        if prey:
            return self._move_toward(state_machine, gmap, party, pos, prey, never=sites)
        reach = self._foot_reachable(gmap, party, pos, barred=sites)
        if self._patrol_target is None or pos == self._patrol_target or self._patrol_target not in reach \
                or manhattan(w, h, self._patrol_target, site) > _GATE_ROAM_RADIUS:
            near = [t for t in reach if 1 <= manhattan(w, h, t, site) <= _GATE_ROAM_RADIUS and t != pos]
            self._patrol_target = random.choice(near) if near else None
        if self._patrol_target is None:
            if pos in adjacent:
                return self._emit_key(state_machine, pygame.K_SPACE)
            return self._move_toward(state_machine, gmap, party, pos, adjacent, never=sites)
        return self._move_toward(state_machine, gmap, party, pos, {self._patrol_target}, never=sites)

    @staticmethod
    def _phases_until_gate(party, src: int, dst: int) -> int:
        """Phase steps until trammel == src and felucca == dst (0: open now)."""
        p0 = getattr(party, "moon_phase", 0)
        for k in range(24):
            p = (p0 + k) % 24
            if min(7, p // 3) == src and p % 8 == dst:
                return k
        return 24

    def _drive_capture(self, state_machine, screen, gmap, party, pos, leg: Leg, map_id: int) -> int:
        """Hunt a pirate from land, or patrol the coast until one appears.

        User rule (2026-11-21, "no dicking around"): never sit on one shore
        waiting. With a pirate in the planned body of water: attack it when
        orthogonally adjacent, else walk to a free tile next to it (outside
        firing lanes), else close in to the reachable coast nearest to it (it
        homes in on the party). With none there (Sosaria only; pirates spawn
        there): walk the coast to a far tile of that water, then another,
        meeting and fighting whatever comes.
        """
        self._trip_stuck = 0
        w, h = gmap.width, gmap.height
        terr = terrain_for(gmap, party, map_id)
        comps = {
            terr.sea_comp[n] for n in terr.neighbours(*leg.end) if n in terr.sea_comp
        }
        th = self._threats
        pirates = [p for p in (th.pirates if th is not None else []) if terr.sea_comp.get(p) in comps]
        if self._ow_turn < self._capture_shun_until:
            pirates = []  # a stalled hunt with no dash: patrol for a while
        for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
            if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) in pirates:
                self._dash = None
                return self._attack(state_machine, d)
        reach = self._foot_reachable(gmap, party, pos)
        if pirates and self._capture_stalled(w, h, pos, pirates):
            if self._can_take_broadsides(party):
                self._dash = (
                    frozenset(comps),
                    map_id,
                    self._trip.dest.label if self._trip is not None else None,
                    self._eval_goal(party, map_id),
                )
                key = self._capture_dash(state_machine, state_machine.current_screen, gmap, party, pos, th)
                if key is not None:
                    return key
                # No foot route reaches a tile beside it: a pirate snagged
                # on the coast (LairWare MoveMonsters steps only toward the
                # party, UltimaMisc.c:1191-1236) never comes. Leave it alone
                # and patrol, as a weak party does (seed 8 at bdbd73a passed
                # ~3,000 turns at (58, 40) for one at (58, 48), starved).
                self._dash = None
            self._capture_shun_until = self._ow_turn + _CAPTURE_SHUN_TURNS
            self._cap_best = None
            self._patrol_target = None
            pirates = []
        if pirates:
            engage = {
                ((p[0] + dx) % w, (p[1] + dy) % h)
                for p in pirates
                for dx, dy in _NEIGHBOURS4
            }
            engage = {t for t in engage if t in reach and not (th is not None and th.unsafe_end(t))}
            if engage:
                tgt = self._hunt_target_for(gmap, pos, reach, engage, pirates, th)
                return self._move_toward_off_lanes(state_machine, gmap, party, pos, {tgt}, th)
            coast = [
                t for t in reach
                if any(terr.sea_comp.get(n) in comps for n in terr.neighbours(*t))
                and not (th is not None and th.unsafe_end(t))
            ]
            if coast:
                best = min(min(manhattan(w, h, t, p) for p in pirates) for t in coast)
                closest = {t for t in coast if min(manhattan(w, h, t, p) for p in pirates) == best}
                if pos not in closest:
                    tgt = self._hunt_target_for(gmap, pos, reach, closest, pirates, th)
                    return self._move_toward_off_lanes(state_machine, gmap, party, pos, {tgt}, th)
            # As close as land allows: it is coming (pirates home in).
            return self._emit_key(state_machine, pygame.K_SPACE)
        # Patrol: a far reachable coast tile of this water, re-picked on arrival.
        if self._patrol_target is None or pos == self._patrol_target or self._patrol_target not in reach:
            coast = [
                t for t in reach
                if any(terr.sea_comp.get(n) in comps for n in terr.neighbours(*t))
            ]
            far = [t for t in coast if manhattan(w, h, t, pos) >= 12] or coast
            self._patrol_target = random.choice(far) if far else None
        if self._patrol_target is None:
            return self._emit_key(state_machine, pygame.K_SPACE)
        return self._move_toward(state_machine, gmap, party, pos, {self._patrol_target})

    _TOWN_WAIT_LIMIT = 40

    def _town_step_patient(self, sm, gmap, party, px, py, goal_xy, npc_tiles) -> int | None:
        """Step toward ``goal_xy`` in a town, waiting out the crowd.

        Town people move now (LW MoveMonsters), so a lane full of wanderers
        clears in a turn or two. If no route is open this turn but one is
        once people are ignored, walk it and pass a turn when a non-FIXED
        person stands on the next tile (user 2026-11-22: Grey's pub is
        crowded, but patience reaches the guild; autoplay used to give up
        and walk straight back out). Gives up after _TOWN_WAIT_LIMIT waits
        in a row; FIXED people stay walls."""
        has_key = any(not m.is_dead() and m.keys > 0 for m in party.members)
        d = find_2d_step(
            gmap, (px, py), goal_xy, Transport.FOOT, party=party,
            avoid_tiles=npc_tiles, prefer_paths=True, allow_locked_doors=has_key,
        )
        if d is not None:
            self._town_waits = 0
            return self._step_or_unlock(sm, gmap, party, px, py, d)
        saved = gmap.npcs
        fixed = [n for n in saved if getattr(n, "movement", "FIXED") == "FIXED"]
        gmap.npcs = fixed  # people who never move stay walls
        try:
            d = find_2d_step(
                gmap, (px, py), goal_xy, Transport.FOOT, party=party,
                avoid_tiles={(n.x, n.y) for n in fixed}
                | (getattr(self, "_town_danger_tiles", set()) - {(px, py)}),
                prefer_paths=True,
                allow_locked_doors=has_key,
            )
        finally:
            gmap.npcs = saved
        if d is None:
            return None
        nxt = (px + d.dx, py + d.dy)
        blocker = next((n for n in saved if (n.x, n.y) == nxt), None)
        if blocker is None:
            self._town_waits = 0
            return self._step_or_unlock(sm, gmap, party, px, py, d)
        self._town_waits = getattr(self, "_town_waits", 0) + 1
        if self._town_waits > self._TOWN_WAIT_LIMIT:
            return None
        return self._emit_key(sm, pygame.K_SPACE)

    _HUNT_KEEP_RADIUS = 3

    def _hunt_target_for(self, gmap, pos, reach, candidates, pirates, th) -> tuple[int, int]:
        """Commit to one land tile while hunting a pirate.

        A pirate shadows the party along the coast, so the set of tiles next
        to it shifts every turn; re-aiming at the nearest each turn flipped
        between routes on either side of a ridge and paced in place forever
        (batch bbceab3 seeds 79/85: 33k steps on Ambrosia, then starved).
        Keep the chosen tile while it stays reachable, safe and within a few
        tiles of a pirate; re-pick (shortest walk) on arrival or when it
        goes bad."""
        w, h = gmap.width, gmap.height
        t = self._hunt_target
        if (
            t is not None
            and t != pos
            and t in reach
            and not (th is not None and th.unsafe_end(t))
            and any(manhattan(w, h, t, p) <= self._HUNT_KEEP_RADIUS for p in pirates)
        ):
            return t
        dist = {pos: 0}
        frontier = [pos]
        best = None
        while frontier and best is None:
            nxt = []
            for cx, cy in frontier:
                for dx, dy in _NEIGHBOURS4:
                    n = ((cx + dx) % w, (cy + dy) % h)
                    if n in dist or n not in reach:
                        continue
                    dist[n] = dist[(cx, cy)] + 1
                    nxt.append(n)
            hits = sorted(n for n in nxt if n in candidates)
            if hits:
                best = hits[0]
            frontier = nxt
        self._hunt_target = best if best is not None else min(candidates)
        return self._hunt_target

    @staticmethod
    def _can_shop_death_gulch(party) -> bool:
        """A key for Death Gulch's inner door on an able member, and a pack
        of rations a member in gold. Short of either the way in stops at a
        door, the party walks out and comes straight back, the town reset
        each time (review of 0bf9623: 745 entries in 1,500 steps with 0
        keys); then the strip waits for a pirate as before."""
        able = _able(party)
        return (
            sum(m.keys for _, m in able) >= _DG_FOOD_KEYS
            and party.gold >= _DG_FOOD_GOLD_A_MEMBER * len(able)
        )

    def _on_death_gulch_strip(self, gmap, party, pos) -> bool:
        """``pos`` is on foot reach of Death Gulch's gate on Sosaria (the
        strip a party can't leave but by ship)."""
        if getattr(party, "transport", Transport.FOOT) != Transport.FOOT:
            return False
        w, h = gmap.width, gmap.height
        reach = self._foot_reachable(gmap, party, pos)
        gx, gy = _DEATH_GULCH_PORTAL
        return _DEATH_GULCH_PORTAL in reach or any(
            ((gx + dx) % w, (gy + dy) % h) in reach for dx, dy in _NEIGHBOURS4
        )

    def _foot_reachable(self, gmap, party, pos, barred=frozenset()) -> frozenset[tuple[int, int]]:
        """Land tiles reachable on foot from ``pos`` without entering a
        ``barred`` tile (cached per map/turn)."""
        key = (obj_serial(gmap), pos, self._ow_turn, frozenset(barred))
        if self._reach_cache is not None and self._reach_cache[0] == key:
            return self._reach_cache[1]
        terr = terrain_for(gmap, party, getattr(gmap, "id", 0))
        seen = {pos}
        stack = [pos]
        while stack:
            cur = stack.pop()
            for n in terr.neighbours(*cur):
                if n not in seen and n in terr.foot and n not in barred:
                    seen.add(n)
                    stack.append(n)
        out = frozenset(seen)
        self._reach_cache = (key, out)
        return out

    # -- local grinding on the mainland ----------------------------------

    @staticmethod
    def _broke_and_starving(screen, gmap, party, px, py, living) -> bool:
        """< 30 gold, someone at 0 food, everyone >= 30% HP, no sea monster within 7."""
        naval_threat_near = any(
            creature_name(c) in SEA_MONSTERS
            and "x" in c and "y" in c
            and max(abs(wrap_delta(px, c["x"], gmap.width)), abs(wrap_delta(py, c["y"], gmap.height))) <= 7
            for c in getattr(screen, "creatures", [])
        )
        return (
            not naval_threat_near
            and party.gold < 30
            and any(m.food == 0 for m in living)
            and all(m.hp * 10 >= m.max_hp * 3 for m in living)
        )

    # Patrol moves with no land monster within 12 tiles before the early
    # Britain loop gives way to the wide Sosaria patrol.
    _GRIND_QUIET_LIMIT = 150
    _grind_quiet = 0
    # Grind turns with no fight and no land monster within _GRIND_SIGHT
    # (batch 67c0de5 b7 seed 61: a level-25 party paced (40, 41)-(40, 42)
    # for ~3,400 turns at a time, the chase walking north toward a monster
    # 12 tiles off behind the water at (29-32, 41-44), the patrol walking
    # back south once it was 13 off; each chase step reset the quiet count,
    # so the wide patrol never started, and food runs spent 5,379 gold).
    # LairWare never despawns and every monster steps toward the party each
    # turn, so a spot nothing reaches has Sosaria's 32 slots full of
    # monsters snagged on terrain: none spawn, none come. At
    # _GRIND_DEAD_LIMIT the grind stops chasing monsters it can't see and
    # takes the wide patrol until a fight or a monster in sight. 150, the
    # quiet limit: with a free slot SpawnMonster adds one every ~19 turns
    # (7 in 135), and they come on a tile a turn.
    _GRIND_DEAD_LIMIT = 150
    _GRIND_SIGHT = 8
    _grind_dead = 0

    def _grind_local(self, state_machine, screen, gmap, party, px, py, living) -> int:
        # Actively chase nearby reachable land creatures (skip if hurt,
        # unless broke & starving with no naval threat nearby so we can earn 30g for food!)
        transport = Transport.FOOT if party.transport != Transport.SHIP else Transport.SHIP
        broke_and_starving = self._broke_and_starving(screen, gmap, party, px, py, living)
        if transport == Transport.FOOT and (not needs_heal(party) or broke_and_starving):
            land_targets: set[tuple[int, int]] = set()
            # Not dragons while anyone is below level 8 (user OK 2026-11-22;
            # batch 1c7525f: about 15 of 49 wipes were level 1-5 parties
            # walking up to dragons). Fleeing is unchanged: chased, a
            # healthy party still fights them (user ruling 2026-11-21).
            green = any(m.level < _DRAGON_CHASE_LEVEL for m in living)
            in_sight = any(
                "x" in c and "y" in c
                and creature_name(c) != "whirlpool" and creature_name(c) not in SEA_MONSTERS
                and manhattan(gmap.width, gmap.height, (px, py), (c["x"], c["y"])) <= self._GRIND_SIGHT
                for c in getattr(screen, "creatures", [])
            )
            self._grind_dead = 0 if in_sight else self._grind_dead + 1
            reach = self._GRIND_SIGHT if self._grind_dead >= self._GRIND_DEAD_LIMIT else 12
            for c in getattr(screen, "creatures", []):
                tname = creature_name(c)
                if tname == "whirlpool" or tname in SEA_MONSTERS:
                    continue
                if green and tname == "dragon":
                    continue
                cx, cy = c.get("x"), c.get("y")
                if cx is None or cy is None:
                    continue
                if manhattan(gmap.width, gmap.height, (px, py), (cx, cy)) <= reach:
                    land_targets.add((cx, cy))
            if land_targets:
                d = find_2d_step(gmap, (px, py), land_targets, Transport.FOOT, party=party, avoid_tiles=self._overworld_avoid)
                if d is not None:
                    self._grind_quiet = 0  # a monster it can walk to
                    self._grind_idle = 0
                    return self._emit_key(state_machine, _DIR_TO_KEY[d])
            self._grind_idle += 1  # nothing it can walk to (_monster_hunt_dest)

        if transport == Transport.FOOT:
            # Every patrol move counts as quiet (user live trace
            # 2026-11-22, trace_20261122-145915: the count lived inside the
            # chase block, which is skipped while anyone needs healing, so
            # with a hurt level-2 Cleric it never grew; 4,000 steps on the
            # Britain loop, no fight, starved).
            self._grind_quiet += 1
            early_patrol = ((42, 18), (38, 17), (35, 17), (40, 22), (45, 22), (46, 20))
            # User 2026-11-22: circling Britain forever starves the party when
            # nothing turns up (batch 775884a seeds 35, 50, 60...: ~1,900
            # patrol steps, no fight, no gold, food to 0). Loop near Britain
            # for a while, then widen to the whole continent until a monster
            # shows up again.
            near_ok = self._grind_quiet < self._GRIND_QUIET_LIMIT
            patrol = (
                early_patrol
                if (near_ok and living and min(m.level for m in living) < 3)
                else _SOSARIA_PATROL
            )
            for _ in range(len(patrol)):
                target = patrol[self._patrol_idx % len(patrol)]
                if (px, py) == target:
                    self._patrol_idx += 1
                    continue
                d = find_2d_step(gmap, (px, py), {target}, Transport.FOOT, party=party, avoid_tiles=self._overworld_avoid)
                if d is not None:
                    return self._emit_key(state_machine, _DIR_TO_KEY[d])
                self._patrol_idx += 1
        return self._emit_key(state_machine, pygame.K_SPACE)

    def _maybe_feed(self, state_machine: StateMachine, party) -> int | None:
        """``H`` food from the fullest member to one under ``FEED_BELOW``
        (equipment.food_hand_off; LairWare HandEquip 'F',
        UltimaMain.c:1791-1814): from, to, F, the amount and Return."""
        feed = food_hand_off(party)
        if feed is None:
            return None
        giver, taker, amount = feed
        self._queue_text(f"{giver}{taker}f{amount}", enter=True)
        return self._emit_key(state_machine, pygame.K_h)

    def _maybe_spread_gold(self, state_machine: StateMachine, party) -> int | None:
        """``H`` gold from a member near the 9,999 cap to the poorest
        (equipment.gold_hand_off; LairWare HandEquip 'G',
        UltimaMain.c:1818-1840): from, to, G, the amount and Return. Return
        trips raid past what one purse holds, and a chest's gold over the
        cap is lost."""
        spread = gold_hand_off(party)
        if spread is None:
            return None
        giver, taker, amount = spread
        self._queue_text(f"{giver}{taker}g{amount}", enter=True)
        return self._emit_key(state_machine, pygame.K_h)

    def _maybe_ready_bare_kit(self, state_machine: StateMachine, party) -> int | None:
        """R or W for a living member with nothing readied (or worn) who
        owns something better, through the normal gear choice. Only the
        bare case: the full ``_maybe_manage_gear`` keeps its place."""
        for i, m in enumerate(party.members):
            if m.is_dead() or m.weapon != WeaponType.NONE:
                continue
            better_w = best_owned_weapon(m, prefer_ranged=prefer_ranged_weapons(party))
            if better_w is not None:
                self._ready_member_idx = i + 1
                self._ready_item_letter = chr(ord("a") + list(WeaponType).index(better_w))
                return self._emit_key(state_machine, pygame.K_r)
        for i, m in enumerate(party.members):
            if m.is_dead() or m.armor != ArmorType.NONE:
                continue
            better_a = best_owned_armor(m)
            if better_a is not None:
                self._wear_member_idx = i + 1
                self._wear_item_letter = chr(ord("a") + list(ArmorType).index(better_a))
                return self._emit_key(state_machine, pygame.K_w)
        return None

    def _maybe_manage_gear(
        self,
        state_machine: StateMachine,
        party,
        prefer_ranged: bool = True,
    ) -> int | None:
        """Equip best owned weapon/armor or hand off chest loot to a better-fit member."""
        for i, m in enumerate(party.members):
            if m.is_dead():
                continue
            better_w = best_owned_weapon(m, prefer_ranged=prefer_ranged)
            if better_w is not None:
                self._ready_member_idx = i + 1
                self._ready_item_letter = chr(ord("a") + list(WeaponType).index(better_w))
                return self._emit_key(state_machine, pygame.K_r)

        for i, m in enumerate(party.members):
            if m.is_dead():
                continue
            better_a = best_owned_armor(m)
            if better_a is not None:
                self._wear_member_idx = i + 1
                self._wear_item_letter = chr(ord("a") + list(ArmorType).index(better_a))
                return self._emit_key(state_machine, pygame.K_w)

        offer = hand_offer(party, prefer_ranged)
        if offer is not None:
            self._hand_from_idx, self._hand_to_idx, self._hand_item = offer
            return self._emit_key(state_machine, pygame.K_h)

        return None

    def _handle_town_prompt(self, state_machine: StateMachine, screen) -> int | None:
        tag = getattr(screen.text_log, "prompt_tag", None) or ""
        if tag.startswith("shop:"):
            return self._answer_shop(state_machine, tag[5:])
        prompt = (getattr(screen.text_log, "current_prompt", "") or "").lower()
        if "join gold" in prompt:
            return self._emit_key(state_machine, pygame.K_0 + self._join_gold_member_idx)
        if "from plr" in prompt:
            return self._emit_key(state_machine, pygame.K_0 + self._hand_from_idx)
        if "to plr" in prompt:
            return self._emit_key(state_machine, pygame.K_0 + self._hand_to_idx)
        if "f,g,e,w,a" in prompt:
            return self._emit_key(state_machine, _char_to_key(self._hand_item[0]))
        if "which weapon:" in prompt or "which armour:" in prompt:
            return self._emit_key(state_machine, _char_to_key(self._hand_item[1]))
        if "ready" in prompt and ("member" in prompt or "#" in prompt):  # C64 "Ready for # - "
            return self._emit_key(state_machine, pygame.K_0 + self._ready_member_idx)
        if "ready" in prompt or "weapon?" in prompt or prompt == "weapon-":
            return self._emit_key(state_machine, _char_to_key(self._ready_item_letter) or pygame.K_b)
        if "wear" in prompt and ("member" in prompt or "#" in prompt):  # C64 "Wear for # - "
            return self._emit_key(state_machine, pygame.K_0 + self._wear_member_idx)
        if "wear" in prompt or "armor?" in prompt or prompt == "armour-":
            return self._emit_key(state_machine, _char_to_key(self._wear_item_letter) or pygame.K_b)
        if "talk" in prompt or "which" in prompt or "who" in prompt:
            return self._emit_key(state_machine, pygame.K_0 + self._shop_member_idx)
        if "direct" in prompt:  # C64 DIRECT-
            return self._emit_key(state_machine, self._talk_dir_key)
        if "how many" in prompt:  # Hand's HOW MANY-
            self._queue_text("1", enter=True)
            return self._emit_key(state_machine, self._key_queue.popleft())
        return self._emit_key(state_machine, pygame.K_ESCAPE)

    def _answer_shop(self, state_machine: StateMachine, tag: str) -> int | None:
        """Answer a shop's question by what it asks (the dialog's prompt tag,
        screens/vendor_dialog.py), never by its words."""
        if self._sell_plan is not None:
            _idx, letter, count = self._sell_plan
            if tag == "buy_sell":
                if self._sell_asked:  # back at the question: refused, leave
                    self._sell_plan = None
                    return self._emit_key(state_machine, pygame.K_ESCAPE)
                self._sell_asked = True
                return self._emit_key(state_machine, pygame.K_s)
            if tag == "sell_item":
                return self._emit_key(state_machine, _char_to_key(letter) or pygame.K_ESCAPE)
            if tag == "sell_count":
                self._queue_text(str(count), enter=True)
                return self._emit_key(state_machine, self._key_queue.popleft())
        if tag == "buy_sell":
            return self._emit_key(state_machine, pygame.K_b)
        if tag == "item":
            return self._emit_key(state_machine, _char_to_key(self._shop_item_letter) or pygame.K_b)
        if tag == "who":
            return self._emit_key(state_machine, pygame.K_0 + self._heal_patient_idx)
        # The guild's "Anything else?" after a sale: answering y bought again
        # until the buyer's gold ran out (live trace 2026-11-22: 44 keys for
        # 2,200 gold at Grey). One per talk; the goal brings the party back
        # if it still needs more.
        if tag == "more":
            return self._emit_key(state_machine, pygame.K_n)
        if tag == "confirm":
            return self._emit_key(state_machine, pygame.K_y)
        if tag == "rations":
            self._queue_text(str(self._food_packs), enter=True)
            return self._emit_key(state_machine, self._key_queue.popleft())
        if tag == "count":
            self._queue_text("1", enter=True)
            return self._emit_key(state_machine, self._key_queue.popleft())
        # "full": a stack at 99 (LairWare message 260) re-asks the item
        # question; walk away rather than pick the same item forever. The
        # pub, the oracle's offering, an unsold ware: walk away too.
        return self._emit_key(state_machine, pygame.K_ESCAPE)

    def _last_steps_into_town(self, gmap, party, pos, target) -> set[tuple[int, int]]:
        """On foot within a few steps of a town gate: the firing lanes to drop
        from the avoid set. Inside, the threat is gone; one broadside costs
        less than dancing outside. (Batch ccd5f52 seed 103: a pirate bobbing
        between (5, 43) and (5, 44) lane-blocked each route to the gate at
        (7, 44) in turn; the party swapped routes ~1,900 times, three tiles
        from food, and starved.)"""
        th = self._threats
        if party.transport != Transport.FOOT or th is None or len(target) != 1:
            return set()
        gate = next(iter(target))
        if not any((p.x, p.y) == gate for p in getattr(gmap, "portals", ())):
            return set()
        if abs(gate[0] - pos[0]) + abs(gate[1] - pos[1]) > _TOWN_DASH_STEPS:
            return set()
        lanes = th.hard_avoid()
        _d, cost = find_2d_step_and_cost(gmap, start=pos, goals=target, transport=Transport.FOOT, party=party)
        if cost is None or cost > _TOWN_DASH_STEPS:
            return set()
        return lanes

    _chest_target: tuple[int, int] | None = None

    def _chest_shunned(self, map_id, pos, now) -> bool:
        """A chest given up by _chest_stalled less than _CHEST_SHUN_MOVES ago."""
        since = self._chest_shun.get((map_id, pos))
        return since is not None and 0 <= now - since < _CHEST_SHUN_MOVES

    def _chest_stalled(self, map_id, target, dist, now) -> bool:
        """Track the shortest walk to the chest being fetched; True (and the
        chest given up for _CHEST_SHUN_MOVES) once _CHEST_STALL_MOVES pass
        without it getting shorter."""
        key = (map_id, target)
        dist = 10_000 if dist is None else dist
        tr = self._chest_track
        if tr is None or tr[0] != key or not 0 <= now - tr[3] <= _CHEST_GAP_MOVES or dist < tr[1]:
            self._chest_track = [key, dist, now, now]
            return False
        tr[3] = now
        if now - tr[2] < _CHEST_STALL_MOVES:
            return False
        self._chest_shun[key] = now
        self._chest_track = None
        self._chest_target = None
        return True

    # Stalled-capture tracking (_capture_stalled / _capture_dash).
    _cap_best: int | None = None
    _cap_stall = 0
    _cap_seen_turn = -10
    _capture_shun_until = -1
    # (sea components, map id, trip label, goal) of a dash under way, or None.
    _dash: tuple | None = None

    def _capture_stalled(self, w, h, pos, pirates) -> bool:
        """Count capture turns in a row in which the nearest pirate came no
        closer than the closest it has been; stalled at _CAPTURE_STALL_TURNS."""
        d = min(manhattan(w, h, pos, p) for p in pirates)
        if self._cap_best is None or self._ow_turn - self._cap_seen_turn > 3 or d < self._cap_best:
            self._cap_best = d
            self._cap_stall = 0
        else:
            self._cap_stall += 1
        self._cap_seen_turn = self._ow_turn
        if self._cap_stall >= _CAPTURE_STALL_TURNS:
            self._cap_best = None
            self._cap_stall = 0
            return True
        return False

    def _board_dash(self, state_machine, screen, gmap, party, pos, th) -> int | None:
        """Walk through the firing lanes to a frigate within
        _BOARD_DASH_STEPS and board it, when the trip's next leg needs a
        ship (B or a capture) and every member can take a worst-case hit
        on each lane turn of the walk. Emitted unguarded: the lane guard
        and the lane escape would undo it.

        Batch 89c1bf4 b9 seed 90: the party left its frigate at (31, 2) for
        Fawn (30, 2), on a three-tile strip (27-29, 2). A pirate came to
        (32, 2) behind the empty frigate; LairWare's MoveMonsters steps it
        only west, onto the frigate's 0x2C, which ValidMonsterDir refuses
        (UltimaMisc.c:263-272, 1191-1236), so it stays there for good,
        its row shot reaching (29, 2) and (30, 2). The trip stepped onto
        (29, 2), the escape stepped back, and the party paced (28, 2)-(29, 2)
        for ~3,700 steps until it starved with 4,665 gold. Aboard at
        (31, 2) the pirate is orthogonally next to the ship: the usual
        rules fight it or sail away."""
        if party.transport != Transport.FOOT or th is None or not th.pirates:
            return None
        plan = self._trip
        if plan is None or not plan.legs or plan.legs[0].action not in ("B", "CAPTURE"):
            return None
        frigates = set(self._frigate_costs(party, screen))
        leg = plan.legs[0]
        terr = terrain_for(gmap, party, getattr(gmap, "id", 0))
        if leg.action == "B":
            # The trip's own frigate only: walking to another one fought the
            # trip's walk to its own (seed 90 live at 3f89e86: a frigate on
            # a pond at (43, 38), the trip's at (6, 42), ~12,000 steps).
            frigates &= {leg.end}
        else:
            # A capture's water: a frigate on another body of water is no
            # way on.
            comps = {terr.sea_comp[n] for n in terr.neighbours(*leg.end) if n in terr.sea_comp}
            frigates = {f for f in frigates if terr.sea_comp.get(f) in comps}
        if not frigates:
            return None
        if pos in frigates:
            # On it: the trip, the one owner of B, boards (a capture plan is
            # dropped so the replan from here is the B leg).
            if plan.legs[0].action == "CAPTURE":
                self._trip = None
            return _YIELD_TO_TRIP
        # The 40% bar is for starting a dash only: one hit on the lane can
        # take a member under it (the Fighter from 700 to 573 of 1,650 on
        # (29, 2)), and giving up there handed the party back to the
        # escape, to heal and dash again (4ecd649..9c73e92 review). Once
        # in a lane, the hit bar below decides alone.
        if pos not in th.lanes and party_has_low_hp(party):
            return None
        occupied = {
            (c["x"], c["y"]) for c in getattr(screen, "creatures", ()) or ()
            if "x" in c and "y" in c
        }
        # Shortest foot walk (BFS) to a frigate tile: land on the way, the
        # frigate's water tile only as the last step.
        prev: dict[tuple[int, int], tuple[int, int] | None] = {pos: None}
        frontier = [pos]
        found = None
        for _ in range(_BOARD_DASH_STEPS):
            nxt_front = []
            for cur in frontier:
                for n in terr.neighbours(*cur):
                    if n in prev or n in occupied:
                        continue
                    if n in frigates:
                        prev[n] = cur
                        found = n
                        break
                    if n in terr.foot and can_move_to(gmap, n[0], n[1], Transport.FOOT, party=party):
                        prev[n] = cur
                        nxt_front.append(n)
                if found is not None:
                    break
            if found is not None:
                break
            frontier = nxt_front
        if found is None:
            return None
        path = [found]
        while prev[path[-1]] != pos:
            path.append(prev[path[-1]])
        path.reverse()
        # Each turn ending in a lane is a possible hit; boarding on a lane
        # tile is one more turn there.
        # The hit bar is a pirate broadside's (_BROADSIDE_MAX): a route
        # through a dragon's lane (on while the party isn't strong) is left
        # to the usual rules (4ecd649..9c73e92 review).
        pirate_lanes = set().union(*th.pirate_lanes.values()) if th.pirate_lanes else set()
        if any(t in th.lanes and t not in pirate_lanes for t in path):
            return None
        hits = sum(1 for t in path if t in pirate_lanes) + (1 if found in pirate_lanes else 0)
        if hits == 0:
            return None  # no lane on the way: the trip walks it as usual
        if any(not m.is_dead() and m.hp <= hits * _BROADSIDE_MAX for m in party.members):
            return None
        step = path[0]
        w, h = gmap.width, gmap.height
        d = next(
            d for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST)
            if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) == step
        )
        return self._emit_key(state_machine, _DIR_TO_KEY[d], guarded=False)

    @staticmethod
    def _can_take_broadsides(party) -> bool:
        """Every living member survives two worst-case LairWare broadsides."""
        living = [m for m in party.members if not m.is_dead()]
        return bool(living) and all(m.hp > 2 * _BROADSIDE_MAX for m in living)

    def _capture_dash(self, state_machine, screen, gmap, party, pos, th) -> int | None:
        """Walk a stalled capture through the firing lanes: the shortest foot
        route to a tile next to the pirate, attacking once orthogonally
        adjacent. Live trace 2026-11-25 (trace_20261125-163401): a pirate
        shadowing the party along Sosaria's coast turned every off-lane
        sidestep into its new lane, so the hunt paced (45,35)-(46,35) for
        ~9,000 steps. Emitted unguarded: the lane guard, the lane escape and
        the no-ending-in-a-lane rule don't undo it. Ends on the attack, when
        the pirate is gone, the goal or capture leg changes, or a member can
        no longer take two broadsides."""
        dash = self._dash
        if dash is None:
            return None
        comps, map_id, label, goal = dash
        plan = self._trip
        terr = terrain_for(gmap, party, map_id)
        pirates = [p for p in th.pirates if terr.sea_comp.get(p) in comps]
        if (
            party.transport != Transport.FOOT
            or self._screen_map_id(screen, party) != map_id
            or plan is None
            or not plan.legs
            or plan.legs[0].action != "CAPTURE"
            or plan.dest.label != label
            or not pirates
            or not self._can_take_broadsides(party)
            or self._eval_goal(party, map_id) != goal
        ):
            self._dash = None
            return None
        w, h = gmap.width, gmap.height
        for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
            if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) in pirates:
                self._dash = None
                return self._attack(state_machine, d)
        step = self._pirate_hunt_step(gmap, party, pos, th, pirates=pirates, limit=w * h)
        if step is None:
            self._dash = None
            return None
        # The foot route may pass a locked door (keys count as passable):
        # unlock it, don't walk into it. Batch seed 1 (round 1 report):
        # the dash pressed West into Ambrosia's door at (50, 6) from (51, 6)
        # for ~7,000 steps, keys in hand, until the food ran low.
        nx, ny = (pos[0] + step.dx) % w, (pos[1] + step.dy) % h
        if self._is_locked_door(gmap, nx, ny):
            key_idx = next(
                (i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.keys > 0),
                None,
            )
            if key_idx is None:
                self._dash = None
                return None
            self._queue_text(f"{key_idx}{step.name[0].lower()}", enter=False)
            return self._emit_key(state_machine, pygame.K_u, guarded=False)
        return self._emit_key(state_machine, _DIR_TO_KEY[step], guarded=False)

    _capture_goal: tuple[int, int] | None = None
    _capture_turn = -10

    def _capture_escape_rank(self, gmap, party, th):
        """While a pirate capture is under way (it acted this turn or last),
        rank lane-escape steps by their lane-free walk on to its target;
        with none, by the plain walk (lanes crossed), after every lane-free
        one.

        Live trace 2026-11-24 (Ambrosia's north bay): two pirates at the
        bay's tip can't step toward the party over land (LairWare
        MoveMonsters/ValidMonsterDir), so they never close in, and every
        tile next to them is ringed by their lanes. With no lane-free walk
        anywhere every step ranked the same, the escape took the one
        farthest from them, back where the capture had just stepped from,
        and the two undid each other for 7,000 steps under fire."""
        goal = self._capture_goal
        if goal is None or self._ow_turn - self._capture_turn > 1:
            return None
        avoid = th.hard_avoid() - {goal}

        def rank(tile):
            if tile == goal:
                return 0
            _d, cost = find_2d_step_and_cost(
                gmap, start=tile, goals={goal}, transport=Transport.FOOT, party=party, avoid_tiles=avoid
            )
            if cost is not None:
                return cost
            _d, cost = find_2d_step_and_cost(
                gmap, start=tile, goals={goal}, transport=Transport.FOOT, party=party
            )
            return 1_000 + cost if cost is not None else 10_000

        return rank

    def _move_toward_off_lanes(self, state_machine, gmap, party, pos, goals, th) -> int:
        """``_move_toward`` around pirate firing lanes when a lane-free route
        exists. Batch 1c7525f seed 2: the capture walked up a pirate's
        column into its lane, the lane escape stepped back out, and in and
        out it went, a broadside each time, until the party died."""
        self._capture_goal = next(iter(goals)) if len(goals) == 1 else None
        self._capture_turn = self._ow_turn
        lanes = th.hard_avoid() if th is not None else set()
        if lanes:
            base = getattr(self, "_overworld_avoid", None) or set()
            avoid = set(base) | (lanes - goals)
            if find_2d_step(gmap, pos, goals, party.transport, party=party, avoid_tiles=avoid) is not None:
                saved = self._overworld_avoid
                self._overworld_avoid = avoid
                try:
                    return self._move_toward(state_machine, gmap, party, pos, goals)
                finally:
                    self._overworld_avoid = saved
        return self._move_toward(state_machine, gmap, party, pos, goals)

    def _move_toward(
        self,
        state_machine: StateMachine,
        game_map,
        party,
        start: tuple[int, int],
        goals: set[tuple[int, int]],
        never: set[tuple[int, int]] | frozenset[tuple[int, int]] | None = None,
    ) -> int:
        """Step toward ``goals``. ``never`` tiles stay out of every route,
        the fallbacks' too (the soft avoid set is dropped when it walls the
        party in; these are not)."""
        has_key = any(not m.is_dead() and m.keys > 0 for m in party.members)
        never = set(never or ())
        starving_buy_food = (
            any(not m.is_dead() and m.food == 0 for m in party.members)
            and self._eval_goal(party, getattr(game_map, "id", getattr(party, "map_id", 0))) == Goal.BUY_FOOD
        )
        avoid = (set(getattr(self, "_overworld_avoid", None) or ()) | never) or None
        wind = getattr(party, "wind_direction", None)
        d, wind_cost = find_2d_step_and_cost(
            game_map,
            start=start,
            goals=goals,
            transport=party.transport,
            party=party,
            wind_direction=wind,
            avoid_tiles=avoid,
            allow_locked_doors=has_key,
        )
        if (
            starving_buy_food
            and avoid
            and (d is None or (wind_cost is not None and wind_cost > _STARVING_AVOID_MAX_STEPS))
        ):
            avoid = (set(self._threats.hard_avoid() if self._threats is not None else ()) | never) or None
            d, wind_cost = find_2d_step_and_cost(
                game_map,
                start=start,
                goals=goals,
                transport=party.transport,
                party=party,
                wind_direction=wind,
                avoid_tiles=avoid,
                allow_locked_doors=has_key,
            )
        # A hold given up under this wind for these goals: keep to the
        # wind-legal route while the wind holds. Letting the wind-free
        # heading back in walked the ship out and back for good (review of
        # 35aa3cd: hold 20, out, back, repeat).
        # The same destination is the same map and goals within
        # _WIND_GOAL_DRIFT tiles of the committed ones: the whirlpool drifts
        # a tile about every 4 steps, and keying on the exact tiles cleared
        # the commitment at each drift (final review of 8e3b26c).
        map_key = getattr(game_map, "id", None)
        goal_key = frozenset(goals)
        if self._wind_commit is not None:
            c_wind, c_map, c_goals = self._wind_commit
            gw, gh = game_map.width, game_map.height
            same_dest = c_map == map_key and any(
                manhattan(gw, gh, a, b) <= _WIND_GOAL_DRIFT for a in goal_key for b in c_goals
            )
            if c_wind != wind or not same_dest:
                self._wind_commit = None
            else:
                self._wind_commit = (c_wind, c_map, goal_key)  # follow the drift
            self._wind_hold_n = 0
        committed = self._wind_commit is not None and d is not None
        held = False
        if (
            party.transport == Transport.SHIP
            and wind is not None
            and party.food >= 100
            and start not in (avoid or ())
            and not getattr(self, "_ship_threat_near", False)
            and not committed
        ):
            free_d, free_cost = find_2d_step_and_cost(
                game_map,
                start=start,
                goals=goals,
                transport=party.transport,
                party=party,
                avoid_tiles=avoid,
                ignore_wind=True,
                # As the wind-legal search: without it a route through a
                # locked water door (Ambrosia's at (39, 61)) was no route,
                # and the ship passed until a wind allowed every heading the
                # route takes (trace_20261125-184644, ~2,260 steps).
                allow_locked_doors=has_key,
            )
            if free_d is not None and free_cost is not None and (
                d is None or (wind_cost is not None and wind_cost * 2 > free_cost * 3)
            ):
                if free_d != headwind(wind):
                    # Advance along the wind-free shortest route while its next
                    # heading is allowed.
                    d = free_d
                else:
                    prog = self._wind_progress_step(
                        game_map, start, goals, party, wind, avoid, has_key, free_cost
                    )
                    extra = (wind_cost - free_cost) if wind_cost is not None else None
                    if self._wind_hold_wind != wind:
                        self._wind_hold_wind, self._wind_hold_n = wind, 0
                    if prog is not None:
                        d = prog
                    elif (
                        d is None
                        or extra is None
                        or extra > _WIND_DETOUR_MAX
                        or self._wind_hold_n < min(_WIND_HOLD_MAX, extra)
                    ):
                        # Headwind on the short route and no allowed step
                        # gains on it: wait for the wind (see _WIND_HOLD_MAX).
                        held = True
                    else:
                        # Held long enough: sail the wind-legal route (d)
                        # from here on while this wind holds.
                        self._wind_commit = (wind, map_key, goal_key)
        if held:
            self._wind_hold_n += 1
            return self._emit_key(state_machine, pygame.K_SPACE)
        if self._wind_commit is None:
            self._wind_hold_n = 0  # a hold counts only turns held in a row
        if d is None and avoid:
            # Drop the soft avoidance but keep the hard threats (pirate lanes,
            # squid reach): the lane guard would refuse those steps anyway.
            hard = set(self._threats.hard_avoid() if self._threats is not None else ()) | never
            d = find_2d_step(
                game_map,
                start=start,
                goals=goals,
                transport=party.transport,
                party=party,
                wind_direction=wind,
                avoid_tiles=hard or None,
                allow_locked_doors=has_key,
            )
            if d is None and hard - never:
                # Walled in by threats: take the plain route; _lane_guard lets a
                # healthy party advance on the threat and bars the tile otherwise.
                d = find_2d_step(
                    game_map,
                    start=start,
                    goals=goals,
                    transport=party.transport,
                    party=party,
                    wind_direction=wind,
                    avoid_tiles=never or None,
                    allow_locked_doors=has_key,
                )
        if d is not None:
            nx = start[0] + d.dx
            ny = start[1] + d.dy
            if getattr(game_map, "border_behavior", "exit") == "wrap":
                nx %= game_map.width
                ny %= game_map.height
            nxt_tile = game_map.get_tile(nx, ny) if 0 <= nx < game_map.width and 0 <= ny < game_map.height else None
            if nxt_tile is not None and str(getattr(nxt_tile, "name", "")).lower() == "locked_door":
                key_idx = next(
                    (i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.keys > 0),
                    None,
                )
                if key_idx is not None:
                    self._queue_text(f"{key_idx}{d.name[0].lower()}", enter=False)
                    return self._emit_key(state_machine, pygame.K_u)
            return self._emit_key(state_machine, _DIR_TO_KEY[d])
        return self._emit_key(state_machine, pygame.K_SPACE)

    @staticmethod
    def _wind_progress_step(game_map, start, goals, party, wind, avoid, has_key, free_cost):
        """A heading the wind allows whose next tile is nearer the goal by the
        wind-free route than ``start`` (cost below ``free_cost``), nearest
        first; None when every allowed step loses ground."""
        blocked = headwind(wind)
        w, h = game_map.width, game_map.height
        wraps = getattr(game_map, "border_behavior", "exit") == "wrap"
        best = None
        for dd in (Direction.NORTH, Direction.SOUTH, Direction.EAST, Direction.WEST):
            if dd == blocked:
                continue
            nx, ny = start[0] + dd.dx, start[1] + dd.dy
            if wraps:
                nx, ny = nx % w, ny % h
            elif not (0 <= nx < w and 0 <= ny < h):
                continue
            nxt = (nx, ny)
            if nxt in goals:
                return dd
            if avoid and nxt in avoid:
                continue
            if not can_move_to(game_map, nx, ny, transport=party.transport, party=party):
                continue
            _d, cost = find_2d_step_and_cost(
                game_map, start=nxt, goals=goals, transport=party.transport, party=party,
                avoid_tiles=avoid, ignore_wind=True, allow_locked_doors=has_key,
            )
            if cost is not None and cost < free_cost and (best is None or cost < best[0]):
                best = (cost, dd)
        return best[1] if best is not None else None

    @staticmethod
    def _shop_spot(game_map, pos: tuple[int, int], stand: tuple[int, int]) -> tuple[int, int]:
        """The spot to Transact from: ``stand`` when a merchant is across its
        counter, else the nearest spot along the same counter that faces one.

        Merchants wander along the row behind their counter, and Talk only
        reaches the tile right behind the sign (TownScreen._talk_to_direction).
        Montor East's shops have two merchants each, and autoplay Transacted
        across the fixed stand to nobody (user 2026-11-23). Stands with no
        counter (adjacent keepers) are returned as they are."""
        npcs = list(getattr(game_map, "npcs", ()))
        merchants = {
            (n.x, n.y) for n in npcs
            if str(getattr(n, "tile_name", "")).lower() == "merchant"
        }
        anyone = {(n.x, n.y) for n in npcs}

        def is_sign(x: int, y: int) -> bool:
            t = game_map.get_tile(x, y)
            return t is not None and getattr(t, "rule", "") == "signs"

        sx, sy = stand
        counter = next(
            ((dx, dy) for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)) if is_sign(sx + dx, sy + dy)),
            None,
        )
        if counter is None:
            return stand
        dx, dy = counter
        if (sx + 2 * dx, sy + 2 * dy) in anyone:
            return stand  # a keeper (merchant, healer, ...) is across already
        ux, uy = dy, dx  # along the counter
        best: tuple[int, int] | None = None
        for sign in (1, -1):
            for k in range(1, 8):
                x, y = sx + sign * k * ux, sy + sign * k * uy
                if not is_sign(x + dx, y + dy):
                    break  # end of this counter
                if (x + 2 * dx, y + 2 * dy) in merchants:
                    if (x, y) in anyone and (x, y) != tuple(pos):
                        # Someone stands on this spot (Moon's fixed cleric
                        # at (48,50)): no route reaches it, and autoplay
                        # left town and came back forever (trace 2026-11-25).
                        break
                    if best is None or (
                        abs(x - pos[0]) + abs(y - pos[1]) < abs(best[0] - pos[0]) + abs(best[1] - pos[1])
                    ):
                        best = (x, y)
                    break
        return best if best is not None else stand

    @staticmethod
    def _direction_to_npc(game_map, px: int, py: int) -> int:
        """Return the pygame key pointing toward the shopkeeper within 1-2
        tiles of (px, py). Every shop stand's keeper is a merchant, and town
        people move now: a guard who wandered up north of De Grocer won the
        old first-found scan and autoplay Transacted with him forever
        ("Funny, no response!", user 2026-11-22). Merchants first, then
        anyone."""
        npcs = list(getattr(game_map, "npcs", ()))
        merchants = {
            (n.x, n.y) for n in npcs
            if str(getattr(n, "tile_name", "")).lower() == "merchant"
        }
        anyone = {(n.x, n.y) for n in npcs}
        for coords in (merchants, anyone):
            for key, (dx, dy) in (
                (pygame.K_UP, (0, -1)),
                (pygame.K_DOWN, (0, 1)),
                (pygame.K_RIGHT, (1, 0)),
                (pygame.K_LEFT, (-1, 0)),
            ):
                for dist in (1, 2):
                    if (px + dx * dist, py + dy * dist) in coords:
                        return key
        return pygame.K_UP

    @staticmethod
    def _can_level_at_british(member) -> bool:
        """Return True iff ``member.meet_lord_british()`` would advance them
        (LairWare: one level per visit, experience hundreds >= the max-HP
        hundreds, the Mark of Kings past level 5, 25 while Exodus stands)."""
        if member.is_dead():
            return False
        hp_level = int(member.level)
        if hp_level >= 25 or member.exp // 100 < hp_level:
            return False
        return hp_level <= 4 or bool(member.marks and member.marks[0])

    def _chest_opener(self, party, raid: bool = False) -> tuple[str, int] | None:
        return POLICY.chest_opener(party, raid=raid)

    _CHEST_RISK_LEVEL = 8
    _RAID_MANA_TARGET = 15
    _mana_waiting = False

    def _mana_caster(self, party):
        return POLICY.mana_chest_caster(party)

    def _chest_too_risky(self, party) -> bool:
        """Leave dropped chests alone when nobody can open one safely and
        the party is weak (someone dead, or any living member below level
        8). Live trace 2026-11-22: the Cleric lay dead for 5,900 steps, a
        DEX-25 G set off the trap, the poisoned level-5 party met dragons
        on the way to a cure and wiped."""
        if self._chest_opener(party) is not None:
            return False
        if any(m.is_dead() for m in party.members):
            return True
        return any(m.level < self._CHEST_RISK_LEVEL for m in party.members)

    def _open_chest(self, state_machine, party, guarded: bool = True, raid: bool = False) -> int:
        """Open the chest underfoot the safest way available (G with the
        highest-dex member when nobody is safe)."""
        opener = self._chest_opener(party, raid=raid)
        if opener is not None and opener[0] == "cast":
            self._queue_text(self._cast_text(party, opener[1], Spell.APPAR_UNEM, "b"), enter=False)
            return self._emit_key(state_machine, pygame.K_c, guarded=guarded)
        if opener is not None:
            idx = opener[1]
        else:
            idx = max(
                (i + 1 for i, m in enumerate(party.members) if not m.is_dead()),
                key=lambda i: party.members[i - 1].dex,
                default=1,
            )
        self._queue_text(str(idx), enter=False)
        return self._emit_key(state_machine, pygame.K_g, guarded=guarded)

    def _cast_text(self, party, idx: int, spell: Spell, rest: str) -> str:
        """Keys after C for casting ``spell`` by member ``idx`` (1-based): a
        two-discipline caster (Druid, Ranger) is first asked "Wizard or
        Cleric?" and answers with the spell's book (LairWare
        UltimaSpellCombat.c:73-76 EitherChoose, 125-136; user ruling Q56)."""
        prof = party.members[idx - 1].profession
        book = POLICY.cast_prefix(prof, spell)
        return f"{idx}{book}{rest}"

    _ROD_BURN = ROD_BURN


    def _rod_plan(self, party, mark_idx: int) -> tuple[str, Any] | None:
        """planner.rod_plan, with the keys for a heal: ``("heal", keys)``
        after C (Sanctu Mani K or Sanctu C on the needer)."""
        plan = rod_plan(party, mark_idx)
        if plan is None:
            return None
        if plan[0] == "heal":
            _kind, n, caster, letter = plan
            spell = Spell.SANCTU_MANI if letter == "k" else Spell.SANCTU
            return ("heal", self._cast_text(party, caster, spell, f"{letter}{n}"))
        return (plan[0], plan[1] if plan[0] == "touch" else None)


    # Fountains this many levels up or down count as near (item 1).
    _FOUNTAIN_LEVELS = 1

    # A cure fountain this many moves away (same level) is used for poison
    # that isn't dire yet: at most 4 out and 4 back, under a dozen turns
    # with the turns, no MP and no ladder; any further and the poison is
    # carried (user ruling 2026-11-25).
    _CURE_DETOUR = 4

    @staticmethod
    def _poison_dire(party, z: int) -> bool:
        """A poisoned living member is under item 5's bar for this level
        (dungeon_hp_need): only then is poison worth a cure trip or an
        ALCORT (user ruling 2026-11-25: a poisoned party walked back to a
        cure fountain every time and was poisoned again, many round trips
        in the Fires of Hell)."""
        return any(
            not m.is_dead() and m.status == Status.POISONED and m.hp < dungeon_hp_need(m, z)
            for m in party.members
        )

    @staticmethod
    def _fountain_drinker(party, tile) -> int | None:
        """Who drinks (1-based) from the fountain ``tile``, or None.

        Heal fountain (full HP): the living member with the lowest share of
        max HP still below max. Cure fountain: the first poisoned living
        member. Acid, poison and plain fountains: nobody, ever."""
        living = [(i + 1, m) for i, m in enumerate(party.members) if not m.is_dead()]
        if tile == DungeonTile.FOUNTAIN_HEAL:
            hurt = [(n, m) for n, m in living if m.hp < m.max_hp]
            if hurt:
                return min(hurt, key=lambda nm: (nm[1].hp / max(1, nm[1].max_hp), nm[0]))[0]
        elif tile == DungeonTile.FOUNTAIN_CURE:
            return next((n for n, m in living if m.status == Status.POISONED), None)
        return None

    def _wants_heal_fountain(self, party, z: int) -> bool:
        """A real HP need: a living member under item 5's bar for this
        level (dungeon_hp_need), a member who lacks a wanted mark is not
        safe for its rod (item 2), or turning back (item 5)."""
        return (
            self._rod_heal_wanted
            or self._retreating
            or any(not m.is_dead() and m.hp < dungeon_hp_need(m, z) for m in party.members)
        )

    def _dungeon_heal_cast(self, party, mark_z: int) -> str | None:
        """Keys after C to heal the living member furthest under the mark
        level's resume bar: Sanctu Mani (Cleric, Druid, 50 MP) for a gap
        over Sanctu's 30, else Sanctu (Cleric, Druid, Paladin, 10 MP)."""
        short = [
            (min(m.max_hp, dungeon_hp_need(m, mark_z) + m.max_hp // 20) - m.hp, i + 1)
            for i, m in enumerate(party.members) if not m.is_dead()
        ]
        gap, n = max(short, default=(0, 0))
        if gap <= 0:
            return None
        mani = POLICY.find_spell_caster(party, Spell.SANCTU_MANI, min_mp=50)
        if gap > 30 and mani is not None:
            return self._cast_text(party, mani[0], Spell.SANCTU_MANI, f"k{n}")
        sanctu = POLICY.find_spell_caster(party, Spell.SANCTU, min_mp=10)
        if sanctu is not None:
            return self._cast_text(party, sanctu[0], Spell.SANCTU, f"c{n}")
        return None

    def _fountain_goals(
        self, party, dmap, z: int, xy: tuple[int, int] | None = None
    ) -> set[tuple[int, int, int]]:
        """Fountains worth walking to (the loader types each by x & 3, so
        autoplay knows them all).

        A HEAL fountain on this level or the next one up or down, for a real
        HP need only (_wants_heal_fountain); when HP is the need it comes
        first, before any cure. Drinking fills HP far over that bar, so the
        fountain and the mark never take turns.

        Poison wants a CURE fountain: a heal fountain never cures (live
        trace 2026-11-25, trace_20261125-173226: a poisoned party at 97%
        walked to and from a heal fountain for ~5,000 steps). Poison is
        carried until dire (_poison_dire, latched as _cure_mode until cured
        or out of the dungeon): before that only a cure fountain
        within _CURE_DETOUR moves on this level counts. Once dire the route
        search takes the nearest by steps, ladders counted, on any level,
        except while turning back or under the bar for the next level down
        (item 5): then only cure fountains on this level or above, so a
        cure never takes a weak party deeper (review 2026-11-25)."""
        living = [m for m in party.members if not m.is_dead()]
        if self._wants_heal_fountain(party, z):
            heal = {
                (x, y, fz)
                for x, y, fz in self._find_dungeon_tiles(dmap, {DungeonTile.FOUNTAIN_HEAL})
                if abs(fz - z) <= self._FOUNTAIN_LEVELS
            }
            if heal:
                return heal
        if not any(m.status == Status.POISONED for m in living):
            return set()
        cure = self._find_dungeon_tiles(dmap, {DungeonTile.FOUNTAIN_CURE})
        if not self._cure_mode:
            # Poison is carried until dire (user ruling 2026-11-25): only a
            # cure fountain a few steps away, nearly free, is worth it.
            if xy is None:
                return set()
            return cure & dungeon_tiles_within(dmap, xy[0], xy[1], z, self._CURE_DETOUR)
        weak = self._retreating or any(
            not m.is_dead() and m.hp < dungeon_hp_need(m, z + 1) for m in party.members
        )
        if weak:
            cure = {(x, y, fz) for x, y, fz in cure if fz <= z}
        return cure

    @staticmethod
    def _find_dungeon_tiles(dmap, tiles: set[DungeonTile]) -> set[tuple[int, int, int]]:
        found: set[tuple[int, int, int]] = set()
        for z in range(dmap.levels):
            for y in range(dmap.height):
                for x in range(dmap.width):
                    if dmap.get_tile(x, y, z) in tiles:
                        found.add((x, y, z))
        return found
