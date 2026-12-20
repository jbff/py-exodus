"""Tiered dungeon raids, Full Autoplay's way to gold and experience.

Keeps the dungeon-raid tier selection, safe BFS pathing and in-dungeon raid
decisions apart from the controller. (Until 2026-12-09 there was a second
raid mode, raiding Death Gulch's chests; the user removed it: it won less,
took longer and could strand the party.)
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

import pygame

from py_exodus.autoplay.nav import (
    _BLOCKED_DUNGEON_TILES,
    _LADDER_DOWN_TILES,
    _LADDER_UP_TILES,
    _dungeon_turns,
    dungeon_rows,
    find_dungeon_step,
)
from py_exodus.autoplay.equipment import all_own_exotics
from py_exodus.autoplay.planner import (
    RAID_GOLD_CAP,
    Goal,
    ambrosia_trip_due,
    gold_has_a_use,
    needs_heal,
    raid_gold_target,
    wants_torches,
)
from py_exodus.autoplay.policy import POLICY, hold_all_cards
from py_exodus.constants import Direction, Spell, Status
from py_exodus.world.map import DungeonTile

if TYPE_CHECKING:
    from py_exodus.entities.party import Party
    from py_exodus.world.map import DungeonMap


#: Dungeon tiles strictly avoided during a raid (pits, winds, gremlins,
#: harmful fountains, and damaging fields).
#: The four neighbours' offsets, in the flood's order (N, E, S, W).
_FLOOD_STEPS = tuple(
    (d.dx, d.dy) for d in (Direction.NORTH, Direction.EAST, Direction.SOUTH, Direction.WEST)
)

RAID_HAZARD_TILES: frozenset[DungeonTile] = frozenset({
    DungeonTile.PIT_TRAP,
    DungeonTile.WIND_TRAP,
    DungeonTile.GREMLINS,
    DungeonTile.FOUNTAIN_POISON,
    DungeonTile.FOUNTAIN_ACID,
})

#: Dungeon map IDs and their Sosaria overworld portal coordinates.
DARDIN_MAP_ID = 15
DARDIN_PORTAL = (46, 7)
MINES_MAP_ID = 16
MINES_PORTAL = (9, 28)

#: Leave a dungeon raid if any living member's food drops below this.
RAID_ABORT_FOOD = 25
#: Leave a dungeon raid once total party gold reaches this ceiling (well
#: below 4 x 9,999, the purses' limit) unless a member still needs levels:
#: then the raid goes on for the fights.
RAID_GOLD_CEILING = 30_000
#: Overworld turns to wait before re-entering a dungeon after an early abort.
RAID_ABORT_COOLDOWN = 40
#: HP thresholds (%) for raid retreat and resume.
RAID_RETREAT_MEMBER_PCT = 40
RAID_RETREAT_TOTAL_PCT = 50
RAID_RESUME_MEMBER_PCT = 70
RAID_FOUNTAIN_HEAL_PCT = 70


@dataclass(frozen=True)
class RaidTier:
    """Parameters for one progression tier of dungeon raiding."""

    name: str
    dungeon_id: int
    portal: tuple[int, int]
    max_z: int
    torch_stock: int
    min_torches: int
    min_food: int


TIER_SHALLOW = RaidTier(
    name="shallow",
    dungeon_id=DARDIN_MAP_ID,
    portal=DARDIN_PORTAL,
    max_z=2,
    torch_stock=10,
    min_torches=3,
    min_food=75,
)

TIER_MID = RaidTier(
    name="mid",
    dungeon_id=DARDIN_MAP_ID,
    portal=DARDIN_PORTAL,
    max_z=6,
    torch_stock=20,
    min_torches=6,
    min_food=90,
)

TIER_LATE = RaidTier(
    name="late",
    dungeon_id=MINES_MAP_ID,
    portal=MINES_PORTAL,
    max_z=7,
    torch_stock=15,
    min_torches=5,
    min_food=85,
)


def select_raid_tier(party: Party) -> RaidTier | None:
    """Choose the appropriate dungeon raid tier for ``party``'s progression.

    - Pre-first-Ambrosia (level < 9, or no ALCORT and missing cards):
      Dardin's Pit ``z <= 2`` (24 chests, Heal fountain on z2).
    - Late-game (level >= 15 and gold mostly satisfied, still levelling):
      Mines of Morinia ``z <= 7`` (fast shaft, high XP/step + 24 chests).
    - Mid-game (level >= 9 with ALCORT or cards, building gold/XP):
      Dardin's Pit ``z <= 6`` (88 safe chests, Heal & Cure fountains).
    """
    living = [m for m in party.members if not m.is_disabled()]
    if not living or len(living) < len(party.members):
        return None
    if not all(m.marks[0] > 0 for m in party.members):
        return None
    if not all_own_exotics(party.members):
        return None
    tier = _tier_for(party, living)
    from py_exodus.autoplay.dungeon_knowledge import raids_allowed

    # Discovery mode: known ground only (dungeon_knowledge.raids_allowed);
    # a tier not gone through yet gives way to a shallower one that is.
    for t in dict.fromkeys((tier, TIER_MID, TIER_SHALLOW) if tier is not TIER_SHALLOW else (tier,)):
        if raids_allowed(party, t.dungeon_id, t.max_z):
            return t
    return None


def _tier_for(party: Party, living: list) -> RaidTier:
    min_lv = min(m.level for m in living)
    has_all_cards = hold_all_cards(living)
    has_alcort = POLICY.party_has_alcort(party)

    if min_lv < 9 or (not has_all_cards and not has_alcort):
        return TIER_SHALLOW

    wants_gold = gold_has_a_use(party)
    gold_short = (
        max(0, raid_gold_target(party, RAID_GOLD_CAP) - party.gold)
        if wants_gold
        else 0
    )
    if min_lv >= 15 and (not wants_gold or gold_short <= 1500):
        return TIER_LATE

    return TIER_MID


def raid_needs_gold_or_xp(party: Party) -> bool:
    """True if a dungeon raid would advance gold or level targets."""
    living = [m for m in party.members if not m.is_disabled()]
    if not living:
        return False
    if gold_has_a_use(party) and party.gold < raid_gold_target(
        party, RAID_GOLD_CAP
    ):
        return True
    return min(m.level for m in living) < 25


def raid_torch_goal(party: Party, cur_map_id: int) -> bool:
    """Return True when the planner should emit ``Goal.BUY_TORCHES`` for an
    upcoming dungeon raid."""
    if cur_map_id in (2, 13, 14, 15, 16, 17, 18, 19, 20):
        return False
    tier = select_raid_tier(party)
    if tier is None or not raid_needs_gold_or_xp(party):
        return False
    return wants_torches(party, tier.torch_stock)


def wants_dungeon_raid(
    party: Party,
    living: list,
    cur_map_id: int,
    goal: Goal,
    *,
    can_level_fn: Callable | None = None,
    ow_turn: int = 0,
    cooldown_until: int = 0,
) -> RaidTier | None:
    """Return the ``RaidTier`` to raid from Sosaria, or ``None`` if not ready."""
    if cur_map_id != 0 or goal != Goal.GRIND_AND_LEVEL:
        return None
    if ow_turn < cooldown_until:
        return None
    if not living or len(living) < len(party.members):
        return None
    if can_level_fn is not None and any(can_level_fn(m) for m in living):
        return None
    if any(m.status == Status.POISONED for m in living):
        return None
    if needs_heal(party, below_pct=75):
        return None
    if not raid_needs_gold_or_xp(party):
        return None

    tier = select_raid_tier(party)
    if tier is None:
        return None

    # Fall back to shallow if food is above the global BUY_FOOD bar (75)
    # but below a deeper tier's food floor, avoiding a dead zone.
    min_member_food = min(m.food for m in living)
    if min_member_food < tier.min_food:
        # (Discovery: only where the notebook allows a raid, as
        # select_raid_tier checks for the tier it picks; unchecked, the
        # party stepped into Dardin's Pit, was refused and stepped out
        # again with no turn passing.)
        from py_exodus.autoplay.dungeon_knowledge import raids_allowed

        if min_member_food >= TIER_SHALLOW.min_food and raids_allowed(
            party, TIER_SHALLOW.dungeon_id, TIER_SHALLOW.max_z
        ):
            tier = TIER_SHALLOW
        else:
            return None

    torches = sum(m.torches for m in living)
    if torches < tier.min_torches:
        # Allow a raid if a light caster is available and we have at least 1 torch,
        # otherwise wait for BUY_TORCHES (or earn gold for torches on the surface).
        if not (torches >= 1 and POLICY.dungeon_light_caster(party) is not None):
            return None

    return tier


def find_safe_raid_tiles(
    dmap: DungeonMap,
    start: tuple[int, int, int],
    target_tile_types: set[DungeonTile],
    max_z: int,
) -> set[tuple[int, int, int]]:
    """Return all tiles matching ``target_tile_types`` with ``z <= max_z``
    reachable from ``start`` without stepping on walls, energy fields, or
    ``RAID_HAZARD_TILES``."""
    blocked = _BLOCKED_DUNGEON_TILES | RAID_HAZARD_TILES
    sx, sy, sz = start
    if sz > max_z:
        return set()
    visited: set[tuple[int, int, int]] = {start}
    queue: deque[tuple[int, int, int]] = deque([start])
    found: set[tuple[int, int, int]] = set()
    w, h, levels = dmap.width, dmap.height, dmap.levels
    z_cap = min(max_z, levels - 1)
    # The cells are read straight from the rows: every x and y below is
    # wrapped onto the map and every z is inside 0..z_cap.
    rows = dungeon_rows(dmap)
    if not (0 <= sx < w and 0 <= sy < h and 0 <= sz < levels):
        # A start off the map reads as a wall (get_tile): no ladder there,
        # and its neighbours are the wrapped cells of its level.
        queue.clear()
        if DungeonTile.WALL in target_tile_types:
            found.add(start)
        if 0 <= sz < levels:
            for ddx, ddy in _FLOOD_STEPS:
                nxt = ((sx + ddx) % w, (sy + ddy) % h, sz)
                if nxt not in visited and rows[sz][nxt[1]][nxt[0]] not in blocked:
                    visited.add(nxt)
                    queue.append(nxt)

    while queue:
        cx, cy, cz = queue.popleft()
        level = rows[cz]
        tile = level[cy][cx]
        if tile in target_tile_types:
            found.add((cx, cy, cz))

        for ddx, ddy in _FLOOD_STEPS:
            nx, ny = (cx + ddx) % w, (cy + ddy) % h
            nxt = (nx, ny, cz)
            if nxt in visited:
                continue
            if level[ny][nx] in blocked:
                continue
            visited.add(nxt)
            queue.append(nxt)

        if tile in _LADDER_DOWN_TILES and cz + 1 <= z_cap:
            nxt = (cx, cy, cz + 1)
            if nxt not in visited and rows[cz + 1][cy][cx] not in blocked:
                visited.add(nxt)
                queue.append(nxt)

        if tile in _LADDER_UP_TILES and cz > 0:
            nxt = (cx, cy, cz - 1)
            if nxt not in visited and rows[cz - 1][cy][cx] not in blocked:
                visited.add(nxt)
                queue.append(nxt)

    return found



def find_raid_step(
    dmap: DungeonMap,
    x: int,
    y: int,
    z: int,
    facing: Direction,
    goals: set[tuple[int, int, int]],
    max_z: int,
) -> int | None:
    """Hazard-avoiding 3D BFS returning the next ``pygame.K_*`` key toward
    the nearest goal in ``goals``, staying within ``0 <= z <= max_z`` and
    never stepping onto ``RAID_HAZARD_TILES``."""
    if not goals or (x, y, z) in goals:
        return None
    blocked = _BLOCKED_DUNGEON_TILES | RAID_HAZARD_TILES
    z_cap = min(max_z, dmap.levels - 1)
    start_state = (x, y, z, facing)
    queue: deque[tuple[int, int, int, Direction, int | None]] = deque(
        [(x, y, z, facing, None)]
    )
    visited: set[tuple[int, int, int, Direction]] = {start_state}
    w, h, levels = dmap.width, dmap.height, dmap.levels
    if not (0 <= x < w and 0 <= y < h and 0 <= z < levels):
        rows = None  # a start off the map: every read goes through get_tile
    else:
        # Read straight from the rows: every x and y below is wrapped onto
        # the map, and every z is one the search was allowed to reach.
        rows = dungeon_rows(dmap)
    get_tile = dmap.get_tile
    k_up, k_d, k_k = pygame.K_UP, pygame.K_d, pygame.K_k

    while queue:
        cx, cy, cz, cfacing, first_key = queue.popleft()
        on_rows = rows is not None and 0 <= cz < levels
        cur_tile = rows[cz][cy][cx] if on_rows else get_tile(cx, cy, cz)
        candidates: list[tuple[int, int, int, Direction, int]] = []

        # 1. Forward step
        fx = (cx + cfacing.dx) % w
        fy = (cy + cfacing.dy) % h
        if (rows[cz][fy][fx] if on_rows else get_tile(fx, fy, cz)) not in blocked:
            candidates.append((fx, fy, cz, cfacing, k_up))

        # 2. Turns (or backward step in a doorway, matching nav._dungeon_turns)
        for tx, ty, tz, tfacing, tkey in _dungeon_turns(dmap, cx, cy, cz, cfacing, cur_tile):
            if (tx, ty, tz) == (cx, cy, cz) or get_tile(tx, ty, tz) not in blocked:
                candidates.append((tx, ty, tz, tfacing, tkey))

        # 3. Ladder down (within max_z)
        if cur_tile in _LADDER_DOWN_TILES and cz + 1 <= z_cap:
            if get_tile(cx, cy, cz + 1) not in blocked:
                candidates.append((cx, cy, cz + 1, cfacing, k_d))

        # 4. Ladder up
        if cur_tile in _LADDER_UP_TILES and cz > 0:
            if get_tile(cx, cy, cz - 1) not in blocked:
                candidates.append((cx, cy, cz - 1, cfacing, k_k))

        for nx, ny, nz, nfacing, action_key in candidates:
            step_key = first_key if first_key is not None else action_key
            if (nx, ny, nz) in goals:
                return step_key
            st = (nx, ny, nz, nfacing)
            if st not in visited:
                visited.add(st)
                queue.append((nx, ny, nz, nfacing, step_key))

    return None


def _raid_max_z_for_visit(ctrl, screen, party: Party, map_id: int) -> int | None:
    """Lock the raid ``max_z`` for the duration of a single dungeon visit."""
    if getattr(ctrl, "_raid_visit_state", None) is screen.state:
        return getattr(ctrl, "_raid_visit_max_z", None)
    ctrl._raid_visit_state = screen.state
    ctrl._raid_retreating = False
    ctrl._raid_saw_chest = False
    from py_exodus.autoplay.dungeon_knowledge import raids_allowed

    tier = select_raid_tier(party)
    if map_id == DARDIN_MAP_ID:
        max_z = tier.max_z if (tier is not None and tier.dungeon_id == DARDIN_MAP_ID) else TIER_SHALLOW.max_z
    elif map_id == MINES_MAP_ID:
        max_z = TIER_LATE.max_z
    else:
        max_z = None
    if not raids_allowed(party, map_id, max_z):
        ctrl._raid_visit_max_z = None  # discovery: known ground only
        return None
    ctrl._raid_visit_max_z = max_z
    return max_z


def _should_retreat(ctrl, party: Party, living: list) -> bool:
    """Update and return the raid HP retreat latch."""
    if not living:
        return True
    total_hp = sum(m.hp for m in living)
    total_max = sum(m.max_hp for m in living)
    low_member = any(m.max_hp > 0 and m.hp * 100 < m.max_hp * RAID_RETREAT_MEMBER_PCT for m in living)
    low_total = total_max > 0 and total_hp * 100 < total_max * RAID_RETREAT_TOTAL_PCT
    if low_member or low_total:
        ctrl._raid_retreating = True
    elif getattr(ctrl, "_raid_retreating", False):
        if all(m.max_hp <= 0 or m.hp * 100 >= m.max_hp * RAID_RESUME_MEMBER_PCT for m in living):
            ctrl._raid_retreating = False
    return bool(getattr(ctrl, "_raid_retreating", False))


def _raid_exit_step(ctrl, state_machine, screen, dmap: DungeonMap, party: Party, cur_tile, max_z: int) -> int:
    """Route safely back to ``(1, 1, 0)`` and climb out with ``K``."""
    here = (screen.state.x, screen.state.y, screen.state.z)
    if here == (1, 1, 0):
        return ctrl._emit_key(state_machine, pygame.K_k)
    key = find_raid_step(
        dmap, screen.state.x, screen.state.y, screen.state.z, screen.state.dir,
        {(1, 1, 0)}, max(max_z, screen.state.z),
    )
    if key is None:
        key = find_dungeon_step(
            dmap, screen.state.x, screen.state.y, screen.state.z, screen.state.dir,
            {(1, 1, 0)},
            penalty_tiles=ctrl._find_dungeon_tiles(dmap, {DungeonTile.GREMLINS}),
        )
    if key is not None:
        return ctrl._move_lit(state_machine, screen, party, cur_tile, key)
    return ctrl._emit_key(state_machine, pygame.K_k)


def step_dungeon_raid(ctrl, state_machine, screen, dmap: DungeonMap, party: Party, cur_tile) -> int | None:
    """Execute one dungeon-raid tick when no mark is wanted in this dungeon.

    Returns a ``pygame.K_*`` key handled by the raid, or ``None`` if this
    dungeon is not a raid dungeon (letting ``_step_dungeon`` run its normal
    exit path).
    """
    from py_exodus.autoplay.discovery import notebook, sail_allowed

    map_id = ctrl._screen_map_id(screen, party)
    max_z = _raid_max_z_for_visit(ctrl, screen, party, map_id)
    if max_z is None:
        return None

    living = [m for m in party.members if not m.is_disabled()]
    here = (screen.state.x, screen.state.y, screen.state.z)

    # Hard abort conditions: death, starvation, or no light source left.
    any_dead = any(m.is_disabled() for m in party.members)
    low_food = any(m.food < RAID_ABORT_FOOD for m in living)
    no_light = (
        not getattr(screen.state, "is_torch_on", False)
        and sum(m.torches for m in living) == 0
        and POLICY.dungeon_light_caster(party) is None
    )
    # The gold ceiling ends a raid only when nobody needs levels. With a
    # member under 25 the surface sends the party straight back in
    # (raid_needs_gold_or_xp), so leaving for the gold alone walked it in
    # and out of the dungeon for good (six of 50 seeds at the C64's
    # encounter rates, 2026-12-07: over 30,000 gold, Cleric at 19-24).
    xp_wanted = any(m.level < 25 for m in living)
    # Nor for an Ambrosia trip a discovery party can't make yet: outside it
    # wanted more gold and walked straight back in (seed 53562, 883,000 steps).
    gold_done = (ambrosia_trip_due(party) and sail_allowed(party, notebook(party))) or (
        party.gold >= RAID_GOLD_CEILING and not xp_wanted
    )

    if any_dead or low_food or no_light or ctrl._gave_up_state is screen.state:
        ctrl._raid_cooldown_until = ctrl._ow_turn + RAID_ABORT_COOLDOWN
        return _raid_exit_step(ctrl, state_machine, screen, dmap, party, cur_tile, max_z)

    if gold_done:
        return _raid_exit_step(ctrl, state_machine, screen, dmap, party, cur_tile, max_z)

    # Open a chest underfoot using raid opener rules (e.g. Thief G or APPAR UNEM).
    if cur_tile == DungeonTile.CHEST:
        opener = ctrl._chest_opener(party, raid=True)
        if opener is not None:
            return ctrl._open_chest(state_machine, party, raid=True)
        # Caster temporarily below 5 MP for APPAR UNEM: pass a turn on the chest.
        if POLICY.mana_chest_caster(party) is not None:
            return ctrl._emit_key(state_machine, pygame.K_SPACE)

    # Poison handling: ALCORT on the spot, else safe Cure fountain, else leave.
    poisoned = next(
        (i + 1 for i, m in enumerate(party.members) if not m.is_disabled() and m.status == Status.POISONED),
        None,
    )
    if poisoned is not None:
        alcort = POLICY.find_spell_caster(party, Spell.ALCORT, min_mp=35)
        if alcort is not None:
            ctrl._queue_text(ctrl._cast_text(party, alcort[0], Spell.ALCORT, f"h{poisoned}"), enter=False)
            return ctrl._emit_key(state_machine, pygame.K_c)
        cure_fountains = find_safe_raid_tiles(dmap, here, {DungeonTile.FOUNTAIN_CURE}, max_z)
        if here in cure_fountains:
            return ctrl._emit_key(state_machine, pygame.K_SPACE)
        if cure_fountains:
            key = find_raid_step(dmap, here[0], here[1], here[2], screen.state.dir, cure_fountains, max_z)
            if key is not None:
                return ctrl._move_lit(state_machine, screen, party, cur_tile, key)
        ctrl._raid_cooldown_until = ctrl._ow_turn + RAID_ABORT_COOLDOWN
        return _raid_exit_step(ctrl, state_machine, screen, dmap, party, cur_tile, max_z)

    # HP check: drink at a safe Heal fountain when hurt, or retreat if low.
    retreating = _should_retreat(ctrl, party, living)
    wants_fountain = retreating or any(
        m.max_hp > 0 and m.hp * 100 < m.max_hp * RAID_FOUNTAIN_HEAL_PCT for m in living
    )
    if wants_fountain:
        heal_fountains = find_safe_raid_tiles(dmap, here, {DungeonTile.FOUNTAIN_HEAL}, max_z)
        if here in heal_fountains and ctrl._fountain_drinker(party, cur_tile) is not None:
            return ctrl._emit_key(state_machine, pygame.K_SPACE)
        heal_fountains.discard(here)
        if heal_fountains:
            key = find_raid_step(dmap, here[0], here[1], here[2], screen.state.dir, heal_fountains, max_z)
            if key is not None:
                return ctrl._move_lit(state_machine, screen, party, cur_tile, key)
        if retreating:
            cast = ctrl._dungeon_heal_cast(party, max_z)
            if cast is not None:
                ctrl._queue_text(cast, enter=False)
                return ctrl._emit_key(state_machine, pygame.K_c)
            ctrl._raid_cooldown_until = ctrl._ow_turn + RAID_ABORT_COOLDOWN
            return _raid_exit_step(ctrl, state_machine, screen, dmap, party, cur_tile, max_z)

    # Route to the nearest safe reachable chest within max_z.
    chests = find_safe_raid_tiles(dmap, here, {DungeonTile.CHEST}, max_z)
    chests.discard(here)
    if chests or cur_tile == DungeonTile.CHEST:
        ctrl._raid_saw_chest = True
    if chests:
        key = find_raid_step(dmap, here[0], here[1], here[2], screen.state.dir, chests, max_z)
        if key == pygame.K_d and ctrl._descend_mp_short(party) and ctrl._gave_up_state is not screen.state:
            return ctrl._ladder_wait(state_machine, screen)
        if key is not None:
            return ctrl._move_lit(state_machine, screen, party, cur_tile, key)

    # All safe chests within max_z exhausted: head out cleanly.
    nb = notebook(party)
    if nb is not None and here == (1, 1, 0) and not ctrl._raid_saw_chest:
        from py_exodus.autoplay.dungeon_knowledge import note_raid_dry

        note_raid_dry(nb, map_id)
    return _raid_exit_step(ctrl, state_machine, screen, dmap, party, cur_tile, max_z)
