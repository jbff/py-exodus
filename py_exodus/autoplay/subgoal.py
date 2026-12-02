"""What Full Autoplay is doing right now, in words for the party panel.

The planner's goal says what the party works toward (dig the Exotics); the
subgoal says what this step is for (CAPTURE FRIGATE first, because there is
no ship). :func:`describe` names it once per autoplay step from:

* the controller functions that chose the step's key (``chain``, innermost
  first, the same call stack the trace's ``why`` samples),
* the key and the keys it queued (``BRIBE``, ``DIG``, ``INSERT`` ...),
* the committed trip plan (destination, legs) and a few controller flags,
* the screen as it was before the key (``Before``).

It only reads: no random numbers, no controller or game state changes, so a
batch plays the same game with or without it. A step it can't name (queued
keys of a command already under way, a prompt being answered, a meal or
gold handed over) keeps the previous subgoal, so the panel doesn't flicker.
"""
from __future__ import annotations

from dataclasses import dataclass
from string import capwords
from typing import Any

import pygame

from py_exodus.assets import MAP_ID_TO_LABEL
from py_exodus.autoplay.planner import (
    DEATH_GULCH_GOLD_CAP,
    Goal,
    evaluate_goal,
    raid_gold_target,
)
from py_exodus.constants import Status, Transport
from py_exodus.world.map import DungeonTile


@dataclass(frozen=True)
class Subgoal:
    """``label``: what the step is for, short C64-style capitals.
    ``detail``: an optional second line (who, where, how much).
    ``route``: a planned trip's steps, e.g. ("CAPTURE", "SAIL", "WALK",
    "DIG"), with ``leg`` the index of the current one (or -1)."""

    label: str
    detail: str | None = None
    route: tuple[str, ...] = ()
    leg: int = -1

    def trace_text(self) -> str:
        return f"{self.label} ({self.detail})" if self.detail else self.label


@dataclass
class Before:
    """The screen as the step found it: a key can leave it (a town's gate,
    a moongate), so the step is named from this one."""

    obj: Any = None
    screen: str = ""
    map_id: Any = None
    pos: tuple[int, int] | None = None
    z: int | None = None
    tile: Any = None
    prompt: str = ""


# Short place names (MAP_ID_TO_LABEL's, upper-cased, unless listed).
_PLACE = {
    1: "CASTLE BRITISH",
    17: "FIRES OF HELL",
    19: "SNAKE DUNGEON",
}

_MARK_NAMES = ("KINGS", "FIRE", "SNAKE", "FORCE")
_MARK_TILES = {
    DungeonTile.MARK_KINGS: 0,
    DungeonTile.MARK_FIRE: 1,
    DungeonTile.MARK_SNAKE: 2,
    DungeonTile.MARK_FORCE: 3,
}
_FOUNTAINS = (DungeonTile.FOUNTAIN_HEAL, DungeonTile.FOUNTAIN_CURE)

# Trip destinations by Destination.label prefix: (place for "WALK TO",
# route's last step, detail).
_DEST = {
    "rest": (None, "REST", "to rest and heal"),
    "paid_heal": (None, "HEALER", "for a Healer's Heal"),
    "food": (None, "FOOD", "to buy food"),
    "healer": (None, "HEALER", "for the Healer"),
    "guild": (None, "GUILD", "for keys and torches"),
    "shop": (None, "SHOP", "for weapons and armour"),
    "lord_british": (None, "LEVEL UP", "for level-ups"),
    "death_gulch": (None, "RAID", "to raid its chests"),
    "dungeon_kings": (None, "MARK", "for the Mark of Kings"),
    "dungeon_snake": (None, "MARK", "for the Mark of the Snake"),
    "dungeon_fire_force": (None, "MARKS", "for the Marks of Fire and Force"),
    "exodus": (None, "EXODUS", "for the final battle"),
    "dig": ("DIG SITE", "DIG", "for the Exotics"),
    "whirlpool": ("WHIRLPOOL", "WHIRLPOOL", "to Ambrosia"),
    "exit_ambrosia": ("THE WAY OUT", "EXIT", "back to Sosaria"),
    "cards": ("A CARD", "SEARCH", "for the Cards"),
    "shrine": ("A SHRINE", "SHRINE", "for stat offerings"),
    "snake": ("THE SERPENT", "EVOCARE", "past the Serpent"),
    "mainland": ("THE MAINLAND", "HUNT", "to hunt monsters"),
    "whirl_reboard": ("THE SHIP", "BOARD", None),
    "chest": ("A CHEST", "CHEST", None),
}

# A moongate is named after a town, castle or dungeon this close to where
# it leads (Sosaria's gates are 1 to 7 steps from one, but the one at
# (31, 31), 13 from Devil Guard).
_GATE_NEAR = 8

_MOVE_KEYS = frozenset((pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT))
# A step spent on these keeps the subgoal it interrupts.
_STICKY_FUNCS = frozenset(("_maybe_feed", "_maybe_spread_gold", "_maybe_manage_gear",
                           "_handle_town_prompt", "_step_shrine"))


def place_name(map_id) -> str:
    try:
        mid = int(map_id)
    except (TypeError, ValueError):
        return str(map_id).upper()
    return _PLACE.get(mid) or (MAP_ID_TO_LABEL.get(mid) or f"MAP {mid}").upper()


def _words(place: str) -> str:
    """A place name for a detail line: "Castle British", "Dardin's Pit"."""
    return capwords(place.lower())


def frame_chain(frame, filename: str) -> tuple[str, ...]:
    """The controller functions (defined in ``filename``) on the stack from
    ``frame`` out to ``step``/``_step``, innermost first."""
    names: list[str] = []
    while frame is not None:
        name = frame.f_code.co_name
        if name in ("step", "_step"):
            break
        if frame.f_code.co_filename == filename:
            names.append(name)
        frame = frame.f_back
    return tuple(names)


def snapshot(state_machine) -> Before:
    screen = getattr(state_machine, "current_screen", None)
    if screen is None:
        return Before()
    name = type(screen).__name__
    text_log = getattr(screen, "text_log", None)
    prompt = ""
    if text_log is not None and getattr(text_log, "is_waiting_for_input", False):
        prompt = str(getattr(text_log, "current_prompt", "") or "")
    party = getattr(screen, "party", None)
    map_id = getattr(getattr(screen, "game_map", None), "id", None)
    if map_id is None:
        map_id = getattr(screen, "map_id", getattr(party, "map_id", None))
    if isinstance(map_id, str) and map_id.lower() == "ambrosia":
        map_id = 13
    if name == "DungeonScreen":
        st = getattr(screen, "state", None)
        return Before(screen, name, map_id, (getattr(st, "x", 0), getattr(st, "y", 0)),
                      getattr(st, "z", 0), getattr(st, "current_tile", None), prompt)
    if hasattr(screen, "avatar_x"):
        pos = (screen.avatar_x, screen.avatar_y)
    elif party is not None:
        pos = (party.x, party.y)
    else:
        pos = None
    return Before(screen, name, map_id, pos, None, None, prompt)


def _queued_text(ctrl) -> str:
    out = []
    for k in getattr(ctrl, "_key_queue", ()):
        if isinstance(k, str):
            out.append(k.upper())
        elif isinstance(k, int) and 0 <= k < 0x110000 and chr(k).isprintable():
            out.append(chr(k).upper())
    return "".join(out)


def _party_casts(party) -> str:
    """The label for a spell cast on the surface between fights: the
    controller casts raise, cure and heal in that order of need."""
    members = list(getattr(party, "members", ()) or ())
    if any(m.status in (Status.DEAD, Status.ASH) for m in members):
        return "RAISING THE DEAD"
    if any(m.status == Status.POISONED for m in members):
        return "CURING POISON"
    return "HEALING"


class SubgoalTracker:
    """Keeps the last subgoal and the trip plan's full route (the
    controller drops legs as they are done)."""

    def __init__(self) -> None:
        self.current: Subgoal | None = None
        self._plan_id: int | None = None
        self._route: tuple[tuple[Transport, str], ...] = ()

    # -- trips ----------------------------------------------------------

    def _trip_place(self, plan, gmap) -> str:
        label = plan.dest.label
        key = next((k for k in _DEST if label.startswith(k)), None)
        if key is not None and _DEST[key][0] is not None:
            return _DEST[key][0]
        end = plan.legs[-1].end if plan.legs else None
        for p in getattr(gmap, "portals", ()) or ():
            if end is not None and (p.x, p.y) == end:
                return place_name(p.dest_map_id)
        return "DESTINATION"

    @staticmethod
    def _gate_place(gmap, leg) -> str:
        gates = getattr(gmap, "moongates", ()) or ()
        gd = leg.gate_dest
        if gd is None or gd >= len(gates):
            return "MOONGATE"
        gx, gy = gates[gd].x, gates[gd].y
        best = None
        for p in getattr(gmap, "portals", ()) or ():
            if not 1 <= getattr(p, "dest_map_id", 0) <= 20:
                continue
            d = abs(p.x - gx) + abs(p.y - gy)
            if d <= _GATE_NEAR and (best is None or d < best[0]):
                best = (d, p.dest_map_id)
        return f"MOONGATE TO {place_name(best[1])}" if best else "MOONGATE"

    def _route_of(self, plan) -> tuple[tuple[str, ...], int]:
        if id(plan) != self._plan_id:
            self._plan_id = id(plan)
            self._route = tuple((leg.mode, leg.action) for leg in plan.legs)
        steps = []
        for mode, action in self._route:
            if action == "B":
                steps.append("BOARD")
            elif action == "CAPTURE":
                steps.append("CAPTURE")
            elif action == "GATE":
                steps.append("GATE")
            else:  # X, ARRIVE
                steps.append("SAIL" if mode == Transport.SHIP else "WALK")
        done = max(0, len(self._route) - len(plan.legs))
        key = next((k for k in _DEST if plan.dest.label.startswith(k)), None)
        steps.append(_DEST[key][1] if key else "ARRIVE")
        if len(self._route) < 2:
            return (), -1
        return tuple(steps), min(done, len(steps) - 1)

    def trip(self, ctrl, gmap, purpose: str | None = None) -> Subgoal | None:
        plan = getattr(ctrl, "_trip", None)
        if plan is None or not plan.legs:
            return None
        route, leg_i = self._route_of(plan)
        leg = plan.legs[0]
        place = self._trip_place(plan, gmap)
        label_key = next((k for k in _DEST if plan.dest.label.startswith(k)), None)
        detail = purpose or (_DEST[label_key][2] if label_key else None)
        if leg.action == "CAPTURE":
            label = "CAPTURE FRIGATE"
        elif leg.action == "B":
            label = "BOARD SHIP"
        elif leg.action == "GATE":
            label = self._gate_place(gmap, leg)
        elif leg.mode == Transport.SHIP:
            label = f"SAIL TO {place}"
        else:
            label = f"WALK TO {place}"
        if label_key == "chest":
            label, detail = "GRAB CHEST", None
        elif label_key == "whirl_reboard":
            label, detail = "REBOARD SHIP", "before the whirlpool sinks it"
        if purpose == "flee":
            label, detail = f"FLEEING TO {place}", "too hurt to fight"
        return Subgoal(label, detail, route, leg_i)

    # -- the step ---------------------------------------------------------

    def update(self, ctrl, state_machine, before: Before, key, chain: tuple[str, ...]) -> Subgoal | None:
        try:
            sub = self._describe(ctrl, state_machine, before, key, chain)
        except Exception:  # a label must never stop a run
            sub = None
        if sub is not None:
            self.current = sub
        return self.current

    def _describe(self, ctrl, sm, before: Before, key, chain) -> Subgoal | None:
        screen = before.obj
        kind = before.screen
        if kind == "CombatScreen":
            return self._combat(screen)
        if kind in ("StartScreen", "RosterScreen"):
            return Subgoal("FORMING THE PARTY")
        if not chain:
            return None  # queued keys, a wait with no key
        if any(f in _STICKY_FUNCS for f in chain):
            return None
        if kind == "DungeonScreen":
            return self._dungeon(ctrl, screen, before, key, chain)
        if kind == "TownScreen":
            return self._town(ctrl, screen, before, key, chain)
        if kind == "OverworldScreen":
            return self._overworld(ctrl, screen, before, key, chain)
        return None

    @staticmethod
    def _combat(screen) -> Subgoal:
        arena = getattr(screen, "arena", None)
        mons = [m for m in (getattr(arena, "monsters", ()) or ()) if getattr(m, "hp", 1) > 0]
        if not mons:
            return Subgoal("IN COMBAT")
        names: dict[str, int] = {}
        for m in mons:
            n = str(getattr(m, "name", "") or "monster")
            names[n] = names.get(n, 0) + 1
        top, count = max(names.items(), key=lambda kv: kv[1])
        rest = len(mons) - count
        detail = f"{top.title()} ×{count}" + (f" and {rest} more" if rest else "")
        return Subgoal("IN COMBAT", detail)

    # -- overworld --------------------------------------------------------

    def _overworld(self, ctrl, screen, before: Before, key, chain) -> Subgoal | None:
        party = screen.party
        gmap = getattr(screen, "game_map", None)
        inner = chain[0]
        queued = _queued_text(ctrl)
        if "_step_2d" == inner and key == pygame.K_c:
            return Subgoal(_party_casts(party))
        if "_whirl_reboard" in chain:
            return Subgoal("REBOARD SHIP", "before the whirlpool sinks it")
        if "_ready_for_exodus" in chain:
            return Subgoal("READYING FOR EXODUS", "healed and full of MP")
        if "_flee_plan" in chain:
            return self.trip(ctrl, gmap, "flee") or Subgoal("FLEEING TO TOWN")
        if "_threat_escape" in chain:
            return self._threat(ctrl, screen, party, gmap, key, chain)
        if "_dig" in chain:
            return Subgoal("DIGGING", "for the Exotics")
        if "_evocare" in chain:
            return Subgoal("CASTING EVOCARE", "past the Great Earth Serpent")
        if "_search" in chain:
            return Subgoal("SEARCHING FOR A CARD")
        if "_shrine" in chain:
            return Subgoal("OFFERING AT SHRINE")
        if "_next_guess" in chain:
            return Subgoal("LOOKING FOR WHIRLPOOL")
        if "_enter" in chain:
            here = next(
                (p.dest_map_id for p in getattr(gmap, "portals", ()) or ()
                 if before.pos == (p.x, p.y)),
                None,
            )
            name = place_name(here) if here is not None else "TOWN"
            if key == pygame.K_SPACE:
                if here == 11:
                    return Subgoal("WAITING FOR DAWN", "it opens at the double new moon")
                return Subgoal("WAITING FOR MP", f"outside {_words(name)}")
            return Subgoal(f"ENTERING {name}")
        if "<lambda>" in chain and getattr(ctrl, "_trip", None) is not None:
            label = ctrl._trip.dest.label
            if label.startswith("whirlpool"):
                return Subgoal("INTO THE WHIRLPOOL", "to Ambrosia")
            if label == "exit_ambrosia":
                return Subgoal("LEAVING AMBROSIA", "back to Sosaria")
        if "_trip_drive" in chain:
            sub = self.trip(ctrl, gmap)
            if sub is not None:
                if "_whirl_landing_wait" in chain:
                    return Subgoal("WAITING TO LAND", "the whirlpool is near the landing",
                                   sub.route, sub.leg)
                return sub
        if "_evade_or_rest" in chain:
            return Subgoal("EVADING MONSTERS")
        if "_open_chest" in chain:
            return Subgoal("OPENING CHEST")
        if "_grind_local" in chain:
            if key == pygame.K_SPACE:
                return Subgoal("WAITING")
            if getattr(ctrl, "_grind_quiet", 1) == 0:
                return Subgoal("HUNTING MONSTERS", "for experience and gold")
            return Subgoal("PATROLLING", "looking for monsters")
        if inner == "_move_toward" and "_step_overworld" in chain:
            if before.pos is not None and abs(before.pos[0] - 37) + abs(before.pos[1] - 53) <= 3:
                return Subgoal("VISITING DAWN", "for an upgrade")
            return Subgoal("GRAB CHEST")
        if inner == "_step_overworld":
            if key == pygame.K_f:
                return Subgoal("FIRING CANNONS")
            if key == pygame.K_e:
                return Subgoal("ENTERING DAWN", "for an upgrade")
            if key in _MOVE_KEYS:
                return Subgoal("HUNTING FOR GOLD", "broke and hungry")
        if queued.startswith("DIG"):
            return Subgoal("DIGGING", "for the Exotics")
        return None

    def _threat(self, ctrl, screen, party, gmap, key, chain) -> Subgoal:
        if "_board_dash" in chain:
            return Subgoal("BOARD SHIP", "through the firing lanes")
        if "_capture_dash" in chain:
            sub = self.trip(ctrl, gmap)
            return Subgoal("CAPTURE FRIGATE", "dashing to the pirate",
                           sub.route if sub else (), sub.leg if sub else -1)
        if "_outrun_or_engage" in chain:
            if "_attack" in chain:
                return Subgoal("FIGHTING DRAGON")
            if key == pygame.K_e:
                return Subgoal("TAKING REFUGE", "from a dragon")
            return Subgoal("ESCAPING DRAGON", "to a town gate")
        if "_open_chest" in chain:
            return Subgoal("OPENING CHEST")
        if "_attack" in chain:
            return Subgoal("ATTACKING PIRATE")
        if key == pygame.K_f:
            return Subgoal("FIRING CANNONS")
        plan = getattr(ctrl, "_trip", None)
        if plan is not None and plan.legs and plan.legs[0].action == "GATE":
            sub = self.trip(ctrl, gmap)
            if sub is not None:
                return sub
        th = getattr(ctrl, "_threats", None)
        if (
            party.transport != Transport.SHIP
            and th is not None and getattr(th, "pirates", None)
            and ctrl._strong_vs_pirates(party)
        ):
            return Subgoal("HUNTING PIRATES")
        return Subgoal("DODGING FIRE", "out of the firing lanes")

    # -- towns ------------------------------------------------------------

    def _town(self, ctrl, screen, before: Before, key, chain) -> Subgoal | None:
        party = screen.party
        map_id = before.map_id
        name = place_name(map_id)
        goal = evaluate_goal(party, map_id=map_id)
        queued = _queued_text(ctrl)
        inner = chain[0]
        if inner == "_step_2d" and key == pygame.K_c:
            return Subgoal(_party_casts(party))
        if "_flee_town" in chain:
            return Subgoal("FLEEING THE GUARDS", f"out of {_words(name)}")
        if key == pygame.K_o and queued.startswith("BRIBE"):
            return Subgoal("BRIBING GUARD", "100 gold")
        if key == pygame.K_o and queued.startswith("INSERT"):
            return Subgoal("INSERTING CARDS")
        if map_id == 2:
            return Subgoal("TO THE PANELS", "the four Cards")
        if "_sell_spare_gear" in chain:
            return Subgoal("SELLING GEAR", "spare weapons and armour")
        if "_buy_upgrade" in chain:
            return Subgoal("BUYING GEAR")
        if "_walk_out_of_town" in chain:
            return Subgoal(f"LEAVING {name}")
        if "_death_gulch_way" in chain:
            return Subgoal("BUYING FOOD", "past the locked doors")
        if map_id == 10 and goal in (Goal.GRIND_AND_LEVEL, Goal.BUY_KEYS, Goal.CURE_POISON):
            target = raid_gold_target(party, DEATH_GULCH_GOLD_CAP)
            purse = f"gold {party.gold:,} of {target:,}"
            if key == pygame.K_SPACE and getattr(ctrl, "_mana_waiting", False):
                return Subgoal("WAITING FOR MP", "to open chests by spell")
            if "_open_chest" in chain:
                return Subgoal("RAIDING CHESTS", purse)
            if inner == "_step_or_unlock" and chain[1:2] == ("_step_town",):
                return Subgoal("BRIBING GUARD", "one blocks the way")
            if "_town_step_patient" in chain or key == pygame.K_j:
                return Subgoal("RAIDING CHESTS", purse)
        if "_open_chest" in chain:
            return Subgoal("OPENING CHEST")
        if key == pygame.K_SPACE:
            if ctrl._town_heal_due(screen, party):
                return Subgoal("RESTING", f"in {_words(name)}")
            return Subgoal("WAITING")
        if map_id == 1 and any(ctrl._can_level_at_british(m) for m in party.members):
            return Subgoal("SEEING LORD BRITISH", "level-ups")
        if goal == Goal.BUY_KEYS:
            return Subgoal("BUYING KEYS")
        if goal == Goal.BUY_TORCHES:
            return Subgoal("BUYING TORCHES")
        if goal == Goal.RESURRECT_DEAD:
            return Subgoal("RAISING THE DEAD", "at the Healer")
        if goal == Goal.CURE_POISON:
            return Subgoal("CURING POISON", "at the Healer")
        if getattr(ctrl, "_paid_heal_idx", None) is not None:
            return Subgoal("PAYING THE HEALER", "a Heal")
        if getattr(ctrl, "_food_shop_target", None) is not None:
            return Subgoal("BUYING FOOD", f"up to {ctrl._food_shop_target} each")
        return Subgoal(f"IN {name}")

    # -- dungeons ---------------------------------------------------------

    def _dungeon(self, ctrl, screen, before: Before, key, chain) -> Subgoal | None:
        party = screen.party
        st = screen.state
        prompt = before.prompt.lower()
        if "touch" in prompt:
            return Subgoal("TOUCHING THE MARK")
        if "drink" in prompt:
            return Subgoal("DRINKING", "at a fountain")
        if "_ladder_wait" in chain:
            return Subgoal("WAITING FOR MP", "on the ladder, for the healer")
        if "_open_chest" in chain:
            return Subgoal("OPENING CHEST")
        inner = chain[0]
        if inner == "_move_lit" and key not in _MOVE_KEYS and key != pygame.K_d:
            return None  # lighting the way: keep the trip's label
        if inner == "_step_dungeon":
            if key == pygame.K_c:
                if getattr(ctrl, "_cure_mode", False):
                    return Subgoal("CURING POISON")
                return Subgoal("HEALING")
            if key == pygame.K_k:
                return Subgoal("LEAVING DUNGEON")
            if key == pygame.K_SPACE:
                if before.tile in _MARK_TILES:
                    return Subgoal("AT THE MARK", f"of {_MARK_NAMES[_MARK_TILES[before.tile]].title()}")
                if before.tile in _FOUNTAINS:
                    return Subgoal("DRINKING", "at a fountain")
                return Subgoal("WAITING")
            if key == pygame.K_r:
                return None
        # A move: where to?
        dmap = getattr(st, "dmap", None) or getattr(screen, "dungeon_map", None)
        starving = any(not m.is_dead() and m.food <= 0 for m in party.members)
        if starving:
            return Subgoal("LEAVING DUNGEON", "out of food")
        if getattr(ctrl, "_gave_up_state", None) is st:
            return Subgoal("LEAVING DUNGEON", "the MP wait ran too long")
        if getattr(ctrl, "_retreating", False):
            return Subgoal("TURNING BACK", "too hurt to go deeper")
        if dmap is not None:
            fountains = ctrl._fountain_goals(party, dmap, st.z, (st.x, st.y))
            if fountains:
                heal = any(dmap.get_tile(x, y, z) == DungeonTile.FOUNTAIN_HEAL for x, y, z in fountains)
                return Subgoal("TO A FOUNTAIN", "to heal" if heal else "to cure poison")
        goal = evaluate_goal(party, map_id=before.map_id)
        wanted = (
            (0,) if goal == Goal.GET_MARK_KINGS
            else (1, 2, 3) if goal == Goal.GET_REMAINING_MARKS
            else ()
        )
        living = [m for m in party.members if not m.is_dead()]
        wanted = tuple(i for i in wanted if any(m.marks[i] <= 0 for m in living))
        marks = []
        if dmap is not None and wanted:
            want_tiles = {t for t, i in _MARK_TILES.items() if i in wanted}
            marks = sorted(
                (z, _MARK_TILES[dmap.get_tile(x, y, z)])
                for x, y, z in ctrl._find_dungeon_tiles(dmap, want_tiles)
            )
        if not marks:
            return Subgoal("LEAVING DUNGEON")
        mz, mi = marks[0]
        what = f"for the Mark of {_MARK_NAMES[mi].title()}"
        if mz > st.z:
            return Subgoal(f"DESCENDING TO LEVEL {mz + 1}", what)
        if mz < st.z:
            return Subgoal(f"CLIMBING TO LEVEL {mz + 1}", what)
        return Subgoal(f"TO THE MARK OF {_MARK_NAMES[mi]}", f"on level {mz + 1}")
