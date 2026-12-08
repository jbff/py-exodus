"""2D overworld/town and 3D dungeon BFS pathfinders for Full Autoplay."""
from __future__ import annotations

from collections import deque
import heapq
from typing import TYPE_CHECKING

import pygame

from py_exodus.constants import Direction, TileAttrib, Transport
from py_exodus.entities.party import headwind, objects_on
from py_exodus.screens.overworld import can_move_to
from py_exodus.world import tile_effects
from py_exodus.world.dungeon import turn_left_dir, turn_right_dir
from py_exodus.world.map import DungeonMap as _DungeonMap, DungeonTile, GameMap

_DUNGEON_GET_TILE = _DungeonMap.get_tile

if TYPE_CHECKING:
    from py_exodus.entities.party import Party
    from py_exodus.world.map import DungeonMap

_SNAKE = int(TileAttrib.SNAKE)
_CREATUREUNWALKABLE = int(TileAttrib.CREATUREUNWALKABLE)
_CARDINALS = (Direction.NORTH, Direction.EAST, Direction.SOUTH, Direction.WEST)
#: The same four with their offsets, for the searches' inner loops.
_CARDINAL_STEPS = tuple((d, d.dx, d.dy) for d in _CARDINALS)
_BLOCKED_DUNGEON_TILES = frozenset({DungeonTile.WALL, DungeonTile.FIELD_ENERGY})
_LADDER_DOWN_TILES = frozenset({DungeonTile.LADDER_DOWN, DungeonTile.LADDER_UP_DOWN})
_LADDER_UP_TILES = frozenset({DungeonTile.LADDER_UP, DungeonTile.LADDER_UP_DOWN})
# No turning on a door or secret door (LairWare Right/Left, UltimaDngn.c:386,
# 400): there the route may only step on, or back out with DOWN.
_DOORWAY_TILES = frozenset({DungeonTile.DOOR, DungeonTile.SECRET_DOOR, DungeonTile.LOCKED_DOOR})
# Stepping onto a strange wind puts the light out (LairWare UltimaDngn.c:
# 280-283), and the next move off it lights another torch: a route takes
# a detour up to this many turns long to stay clear of one (user
# 2026-12-01). Charged once per stretch of wind, never a wall.
WIND_STEP_COST = 8


def locked_door_passable(game_map, x: int, y: int, transport: Transport, party=None) -> bool:
    """Can ``transport`` pass the locked door at (x, y) once it is unlocked?

    On the surface (Sosaria 0, Ambrosia 13) LairWare turns an unlocked door
    into the tile WEST of it (UltimaMain.c:2428-2433; the overworld U command
    mirrors it), so the door is as passable as that tile: Ambrosia's door in
    the water channel (39, 61) opens for a ship, not for walkers. Towns do
    the same, and their doors open onto floor or grass: walkable.
    """
    if getattr(game_map, "id", None) in (0, 13):
        wx = (x - 1) % game_map.width
        west = game_map.get_tile(wx, y)
        if west is None or str(getattr(west, "name", "")).lower() == "locked_door":
            return False
        if getattr(west, "index", 99) > 8:
            return transport == Transport.FOOT  # opens to grass
        return can_move_to(game_map, wx, y, transport=transport, party=party)
    return transport == Transport.FOOT


def _reference_passable(game_map, x, y, transport, party, allow_locked_doors, has_fire, has_force) -> bool:
    """The path search's rule for entering (x, y), spelled out with
    can_move_to. ``passable_fn`` gives the same answers faster; the tests
    hold the two together."""
    t = game_map.get_tile(x, y)
    tname = str(getattr(t, "name", "")).lower() if t else ""
    if tname in ("lava", "fire") and not has_fire:
        return False
    if tname in ("energy_field", "force_field") and not has_force:
        return False
    # The castle gate tiles are walkable (LairWare ValidDir) but send the
    # party to a random grass tile (HandleMoonStep): never path over one.
    if tname == "moongate":
        return False
    if can_move_to(game_map, x, y, transport=transport, party=party):
        return True
    if allow_locked_doors and t is not None and tname == "locked_door":
        return locked_door_passable(game_map, x, y, transport, party)
    return False


# What a kind of tile answers for one search (see passable_fn).
_NEVER, _ALWAYS, _UNLESS_NPC, _ONLY_ON_FRIGATE = range(4)


def passable_fn(game_map, transport, party, allow_locked_doors: bool = False):
    """``passable(x, y)`` for one path search: may the party enter the
    in-bounds tile (x, y)? The rule is ``_reference_passable``'s.

    A search asks this a thousand times, so what depends only on the kind
    of tile, the transport and the party's Marks is worked out once per
    kind; the people and parked frigates on the map are read once per
    search (profile 2026-12-07: this question was over half of a headless
    game)."""
    if isinstance(transport, str) and not isinstance(transport, Transport):
        t_str = transport.strip().lower()
        transport = (
            Transport.SHIP if t_str == "ship"
            else Transport.HORSE if t_str == "horse"
            else Transport.FOOT
        )
    ship = transport == Transport.SHIP
    horse = transport == Transport.HORSE
    has_fire = tile_effects.lava_is_safe(party)
    # Mark of Force is marks[3]; energy fields pass only when EVERY
    # member carries it (world/tile_effects.py).
    has_force = tile_effects.all_members_mark_of_force(party)
    any_force = tile_effects.party_has_mark_of_force(party)
    frigates = {
        (obj.get("x"), obj.get("y"))
        for obj in objects_on(party, game_map)
        if str(obj.get("tile", "")).lower() == "frigate"
    }
    get_tile = game_map.get_tile
    tiles = getattr(game_map, "tiles", None)
    if isinstance(tiles, list) and getattr(type(game_map), "get_tile", None) is GameMap.get_tile:
        width, height = game_map.width, game_map.height
    else:  # a stand-in, or a map with its own get_tile: every cell asks it
        width = height = 0
    # id(tile) -> (tile, answer, a locked door the search may open). The
    # tile is kept so its id can't be given to another object meanwhile.
    kinds: dict[int, tuple[object, int, bool]] = {}
    npcs: set[tuple[int, int]] | None = None

    def _kind(t) -> tuple[object, int, bool]:
        tname = str(getattr(t, "name", "")).lower()
        door = allow_locked_doors and tname == "locked_door"
        if (
            (tname in ("lava", "fire") and not has_fire)
            or (tname in ("energy_field", "force_field") and not has_force)
            or tname == "moongate"
        ):
            return (t, _NEVER, False)
        if ship:
            ok = t.sailable and not int(t.attribs) & _SNAKE
            return (t, _UNLESS_NPC if ok else _NEVER, door)
        if horse:
            ok = t.walkable and not int(t.attribs) & _CREATUREUNWALKABLE
            return (t, _UNLESS_NPC if ok else _NEVER, door)
        if t.dispelable:
            ok = has_force if t.rule == "energy" else any_force
            return (t, _ALWAYS if ok else _NEVER, door)
        return (t, _UNLESS_NPC if t.walkable else _ONLY_ON_FRIGATE, door)

    def passable(x: int, y: int) -> bool:
        nonlocal npcs
        # An in-bounds cell is read straight from the map's list (what
        # get_tile does for one); anything else is left to get_tile.
        if 0 <= x < width and 0 <= y < height:
            try:
                t = tiles[y * width + x]
            except IndexError:
                return False
        else:
            t = get_tile(x, y)
        if t is None:
            return False
        kind = kinds.get(id(t))
        if kind is None:
            kind = kinds[id(t)] = _kind(t)
        _t, answer, door = kind
        if answer == _UNLESS_NPC:
            if npcs is None:
                npcs = {(n.x, n.y) for n in game_map.npcs}
            # A ship never sails onto a parked frigate (LairWare ValidDir).
            if (x, y) not in npcs and not (ship and (x, y) in frigates):
                return True
        elif answer == _ALWAYS:
            return True
        elif answer == _ONLY_ON_FRIGATE:
            if (x, y) in frigates:
                return True
        if door:
            return locked_door_passable(game_map, x, y, transport, party)
        return False

    return passable


def find_2d_step_and_cost(
    game_map: GameMap,
    start: tuple[int, int],
    goals: set[tuple[int, int]] | tuple[int, int],
    transport: Transport = Transport.FOOT,
    party: Party | None = None,
    avoid_tiles: set[tuple[int, int]] | None = None,
    wind_direction: Direction | None = None,
    prefer_paths: bool = False,
    allow_locked_doors: bool = False,
    ignore_wind: bool = False,
) -> tuple[Direction | None, int | None]:
    """Return ``(first_direction, path_cost)`` toward the nearest reachable goal."""
    goal_set: set[tuple[int, int]] = (
        {goals} if isinstance(goals, tuple) and len(goals) == 2 and isinstance(goals[0], int) else set(goals)
    )
    if not goal_set or start in goal_set:
        return (None, None)

    if transport == Transport.SHIP and wind_direction is None and not ignore_wind:
        return (None, None)

    # LairWare ValidTrans: the wind's own name is the blocked heading (Q25).
    blocked_dir = (
        headwind(wind_direction)
        if transport == Transport.SHIP and wind_direction is not None and not ignore_wind
        else None
    )

    wraps = getattr(game_map, "border_behavior", "exit") == "wrap"
    width = game_map.width
    height = game_map.height
    avoid = avoid_tiles or set()

    portal_coords = {(p.x, p.y) for p in getattr(game_map, "portals", [])}
    frigate_coords = (
        {
            (obj.get("x"), obj.get("y"))
            for obj in objects_on(party, game_map)
            if str(obj.get("tile", "")).lower() == "frigate"
        }
        if party is not None
        else set()
    )

    # A frigate goal is boarded from land; a ship can't sail onto one.
    boardable = set() if transport == Transport.SHIP else frigate_coords

    # id(tile) -> (tile, cost): worked out once per kind of tile (the tile
    # is kept so its id can't pass to another object meanwhile).
    tile_costs: dict[int, tuple[object, int]] = {}
    map_get_tile = game_map.get_tile

    def _tile_cost(tx: int, ty: int) -> int:
        t = map_get_tile(tx, ty)
        cost_of = tile_costs.get(id(t))
        if cost_of is None:
            tname = str(getattr(t, "name", "")).lower() if t else ""
            cost_of = tile_costs[id(t)] = (t, 1 if tname in ("floor", "bridge", "path") else 4)
        return cost_of[1]

    _passable = passable_fn(game_map, transport, party, allow_locked_doors)

    # A cell's answer stands for the whole search, and its neighbours each
    # ask: keep it.
    known: dict[tuple[int, int], bool] = {}

    if prefer_paths:
        pq: list[tuple[int, int, tuple[int, int], Direction | None]] = [(0, 0, start, None)]
        best_cost: dict[tuple[int, int], int] = {start: 0}
        tie = 0
        inf = float("inf")
        while pq:
            cost, _, cur, first_dir = heapq.heappop(pq)
            if cost > best_cost.get(cur, inf):
                continue
            if cur in goal_set and first_dir is not None:
                return (first_dir, cost)
            cx, cy = cur
            for d, ddx, ddy in _CARDINAL_STEPS:
                if blocked_dir is not None and d == blocked_dir:
                    continue
                nx, ny = cx + ddx, cy + ddy
                if wraps:
                    nx %= width
                    ny %= height
                elif not (0 <= nx < width and 0 <= ny < height):
                    continue
                nxt = (nx, ny)
                step_dir = first_dir if first_dir is not None else d
                ok = known.get(nxt)
                if nxt in goal_set:
                    if nxt in avoid and nxt not in portal_coords and nxt not in frigate_coords:
                        continue
                    tile = game_map.get_tile(nx, ny)
                    tile_name = str(getattr(tile, "name", "")).lower() if tile else ""
                    is_special = nxt in portal_coords or nxt in boardable or tile_name == "whirlpool"
                    if not is_special:
                        if ok is None:
                            ok = known[nxt] = _passable(nx, ny)
                        if not ok:
                            continue
                else:
                    if nxt in avoid:
                        continue
                    if ok is None:
                        ok = known[nxt] = _passable(nx, ny)
                    if not ok:
                        continue
                ncost = cost + _tile_cost(nx, ny)
                if ncost < best_cost.get(nxt, 10**9):
                    best_cost[nxt] = ncost
                    tie += 1
                    heapq.heappush(pq, (ncost, tie, nxt, step_dir))
        return (None, None)

    queue: deque[tuple[tuple[int, int], Direction | None, int]] = deque([(start, None, 0)])
    visited: set[tuple[int, int]] = {start}

    while queue:
        (cx, cy), first_dir, dist = queue.popleft()
        for d, ddx, ddy in _CARDINAL_STEPS:
            if blocked_dir is not None and d == blocked_dir:
                continue
            nx, ny = cx + ddx, cy + ddy
            if wraps:
                nx %= width
                ny %= height
            elif not (0 <= nx < width and 0 <= ny < height):
                continue

            nxt = (nx, ny)
            if nxt in visited:
                continue

            step_dir = first_dir if first_dir is not None else d

            if nxt in goal_set:
                if nxt in avoid and nxt not in portal_coords and nxt not in frigate_coords:
                    continue
                tile = game_map.get_tile(nx, ny)
                tile_name = str(getattr(tile, "name", "")).lower() if tile else ""
                is_special_goal = (
                    nxt in portal_coords
                    or nxt in boardable
                    or tile_name == "whirlpool"
                )
                if is_special_goal or _passable(nx, ny):
                    return (step_dir, dist + 1)
                continue

            if nxt in avoid:
                continue
            ok = known.get(nxt)
            if ok is None:
                ok = known[nxt] = _passable(nx, ny)
            if not ok:
                continue

            visited.add(nxt)
            queue.append((nxt, step_dir, dist + 1))

    return (None, None)


def reachable_2d(
    game_map: GameMap,
    start: tuple[int, int],
    transport: Transport = Transport.FOOT,
    party: Party | None = None,
    avoid_tiles: set[tuple[int, int]] | None = None,
    allow_locked_doors: bool = False,
) -> set[tuple[int, int]]:
    """Every tile reachable from ``start`` under find_2d_step's rules.

    Tiles that are not passable themselves but may be a step's goal (a
    chest under a counter, say) are not included; callers test goals
    against the neighbours of this set when they need that."""
    wraps = getattr(game_map, "border_behavior", "exit") == "wrap"
    w, h = game_map.width, game_map.height
    avoid = avoid_tiles or set()
    _passable = passable_fn(game_map, transport, party, allow_locked_doors)

    seen = {start}
    queue: deque[tuple[int, int]] = deque([start])
    while queue:
        cx, cy = queue.popleft()
        for d in _CARDINALS:
            nx, ny = cx + d.dx, cy + d.dy
            if wraps:
                nx %= w
                ny %= h
            elif not (0 <= nx < w and 0 <= ny < h):
                continue
            n = (nx, ny)
            if n in seen or n in avoid or not _passable(nx, ny):
                continue
            seen.add(n)
            queue.append(n)
    return seen


def find_2d_step(
    game_map: GameMap,
    start: tuple[int, int],
    goals: set[tuple[int, int]] | tuple[int, int],
    transport: Transport = Transport.FOOT,
    party: Party | None = None,
    avoid_tiles: set[tuple[int, int]] | None = None,
    wind_direction: Direction | None = None,
    prefer_paths: bool = False,
    allow_locked_doors: bool = False,
    ignore_wind: bool = False,
) -> Direction | None:
    """Return the first cardinal Direction toward the nearest reachable goal on a 2D map."""
    return find_2d_step_and_cost(
        game_map=game_map,
        start=start,
        goals=goals,
        transport=transport,
        party=party,
        avoid_tiles=avoid_tiles,
        wind_direction=wind_direction,
        prefer_paths=prefer_paths,
        allow_locked_doors=allow_locked_doors,
        ignore_wind=ignore_wind,
    )[0]


def dungeon_rows(dmap) -> list:
    """``rows[z][y][x]`` for every cell of ``dmap``, for a flood's inner
    loop: the map's own lists when it is a whole DungeonMap, else a copy
    read through get_tile (a short map, a test's stand-in)."""
    levels, height, width = dmap.levels, dmap.height, dmap.width
    tiles = getattr(dmap, "tiles", None)
    if (
        type(dmap).get_tile is _DUNGEON_GET_TILE
        and isinstance(tiles, list)
        and len(tiles) >= levels
        and all(
            len(level) >= height and all(len(row) >= width for row in level[:height])
            for level in tiles[:levels]
        )
    ):
        return tiles
    get_tile = dmap.get_tile
    return [
        [[get_tile(x, y, z) for x in range(width)] for y in range(height)]
        for z in range(levels)
    ]


def _dungeon_turns(dmap, cx, cy, cz, cfacing, cur_tile) -> list:
    """Turn candidates, or in a doorway (no turning there) the backward step."""
    if cur_tile in _DOORWAY_TILES:
        bx = (cx - cfacing.dx) % dmap.width
        by = (cy - cfacing.dy) % dmap.height
        if dmap.get_tile(bx, by, cz) in _BLOCKED_DUNGEON_TILES:
            return []
        return [(bx, by, cz, cfacing, pygame.K_DOWN)]
    return [
        (cx, cy, cz, turn_left_dir(cfacing), pygame.K_LEFT),
        (cx, cy, cz, turn_right_dir(cfacing), pygame.K_RIGHT),
    ]


def find_dungeon_step(
    dmap: DungeonMap,
    x: int,
    y: int,
    z: int,
    facing: Direction,
    goals: set[tuple[int, int, int]],
    penalty_tiles: set[tuple[int, int, int]] | None = None,
) -> int | None:
    """Return the pygame.K_* key for the next step toward the nearest 3D dungeon goal.

    With ``penalty_tiles`` (gremlins, say), the route crosses as few of
    them as it can, then is the shortest; on a map with strange winds,
    stepping onto one costs ``WIND_STEP_COST`` more turns; else plain BFS."""
    if not goals or (x, y, z) in goals:
        return None
    if penalty_tiles or _has_winds(dmap):
        return _find_dungeon_step_weighted(dmap, x, y, z, facing, goals, penalty_tiles or set())

    start_state = (x, y, z, facing)
    queue: deque[tuple[int, int, int, Direction, int | None]] = deque(
        [(x, y, z, facing, None)]
    )
    visited: set[tuple[int, int, int, Direction]] = {start_state}

    while queue:
        cx, cy, cz, cfacing, first_key = queue.popleft()
        cur_tile = dmap.get_tile(cx, cy, cz)

        candidates: list[tuple[int, int, int, Direction, int]] = []

        # 1. Forward step
        fx = (cx + cfacing.dx) % dmap.width
        fy = (cy + cfacing.dy) % dmap.height
        if dmap.get_tile(fx, fy, cz) not in _BLOCKED_DUNGEON_TILES:
            candidates.append((fx, fy, cz, cfacing, pygame.K_UP))

        # 2. Ladder down
        if cur_tile in _LADDER_DOWN_TILES and cz + 1 < dmap.levels:
            candidates.append((cx, cy, cz + 1, cfacing, pygame.K_d))

        # 3. Ladder up
        if cur_tile in _LADDER_UP_TILES and cz - 1 >= 0:
            candidates.append((cx, cy, cz - 1, cfacing, pygame.K_k))

        # 4. Turn left / right (never in a doorway: step back out instead)
        candidates.extend(_dungeon_turns(dmap, cx, cy, cz, cfacing, cur_tile))

        for nx, ny, nz, nfacing, key in candidates:
            step_key = first_key if first_key is not None else key
            if (nx, ny, nz) in goals:
                return step_key
            state = (nx, ny, nz, nfacing)
            if state not in visited:
                visited.add(state)
                queue.append((nx, ny, nz, nfacing, step_key))

    return None


def _has_winds(dmap: DungeonMap) -> bool:
    return any(DungeonTile.WIND_TRAP in row for level in (dmap.tiles or ()) for row in level)


def _find_dungeon_step_weighted(
    dmap: DungeonMap,
    x: int,
    y: int,
    z: int,
    facing: Direction,
    goals: set[tuple[int, int, int]],
    penalty_tiles: set[tuple[int, int, int]],
) -> int | None:
    """Dijkstra twin of ``find_dungeon_step``: entering a penalty tile costs
    far more than any number of plain moves, and stepping onto a strange
    wind from off one ``WIND_STEP_COST`` more."""

    big = 10_000
    start = (x, y, z, facing)
    best: dict[tuple[int, int, int, Direction], int] = {start: 0}
    order = 0
    heap: list[tuple[int, int, int, int, int, Direction, int | None]] = [(0, order, x, y, z, facing, None)]
    while heap:
        cost, _o, cx, cy, cz, cfacing, first_key = heapq.heappop(heap)
        if (cx, cy, cz) in goals:
            return first_key
        if cost > best.get((cx, cy, cz, cfacing), cost):
            continue
        cur_tile = dmap.get_tile(cx, cy, cz)
        candidates: list[tuple[int, int, int, Direction, int]] = []
        fx = (cx + cfacing.dx) % dmap.width
        fy = (cy + cfacing.dy) % dmap.height
        if dmap.get_tile(fx, fy, cz) not in _BLOCKED_DUNGEON_TILES:
            candidates.append((fx, fy, cz, cfacing, pygame.K_UP))
        if cur_tile in _LADDER_DOWN_TILES and cz + 1 < dmap.levels:
            candidates.append((cx, cy, cz + 1, cfacing, pygame.K_d))
        if cur_tile in _LADDER_UP_TILES and cz - 1 >= 0:
            candidates.append((cx, cy, cz - 1, cfacing, pygame.K_k))
        candidates.extend(_dungeon_turns(dmap, cx, cy, cz, cfacing, cur_tile))
        for nx, ny, nz, nfacing, key in candidates:
            moved = (nx, ny, nz) != (cx, cy, cz)
            ncost = cost + 1 + (big if moved and (nx, ny, nz) in penalty_tiles else 0)
            if (
                moved
                and cur_tile != DungeonTile.WIND_TRAP
                and dmap.get_tile(nx, ny, nz) == DungeonTile.WIND_TRAP
            ):
                ncost += WIND_STEP_COST
            state = (nx, ny, nz, nfacing)
            if ncost < best.get(state, ncost + 1):
                best[state] = ncost
                order += 1
                heapq.heappush(heap, (ncost, order, nx, ny, nz, nfacing, first_key if first_key is not None else key))
    return None


def dungeon_tiles_within(dmap: DungeonMap, x: int, y: int, z: int, steps: int) -> set[tuple[int, int, int]]:
    """Tiles on level z that ``steps`` or fewer moves reach from (x, y),
    walls respected, no ladders (a detour budget, not a route)."""
    seen = {(x, y)}
    frontier = [(x, y)]
    for _ in range(steps):
        nxt = []
        for cx, cy in frontier:
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                n = ((cx + dx) % dmap.width, (cy + dy) % dmap.height)
                if n in seen or dmap.get_tile(n[0], n[1], z) in _BLOCKED_DUNGEON_TILES:
                    continue
                seen.add(n)
                nxt.append(n)
        frontier = nxt
    return {(tx, ty, z) for tx, ty in seen}
