"""The way below ground, over the levels in the head. A place there is a
square, its level and the way the party faces; a step is one key and one
turn: forward, backward, a turn left or right, K up a ladder, D down one.

Only a wall is shut. A door is walked through, and no turn is made on one.
What may hurt costs, and is never a wall: a trap and gremlins by what the
party may expect to lose (levels.step_cost), a strange wind ``WIND``. The
dark is nobody's business here.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterator

from py_exodus.constants import Direction
from py_exodus.hands.eyes import Member
from py_exodus.hands.levels import LADDER_KEYS, STEP_KEYS, Levels
from py_exodus.hands.route import Route
from py_exodus.world.dungeon import turn_left_dir, turn_right_dir
from py_exodus.world.map import DungeonMap

Goal = tuple[int, int, int]  # x, y, level from 0: a goal
Place = tuple[int, int, int, str]  # x, y, level, facing as the eyes name it
ABOVE = -1  # the level K leaves the top level for: Sosaria
#: Turns a way may be longer to stay clear of a strange wind, which puts the
#: light out; counted once for each stretch of wind entered (user, 2026-12-01).
WIND = 8
_TURNS = {"left": turn_left_dir, "right": turn_right_dir}


def way_out(levels: Levels, map_id: int) -> tuple[Goal, ...]:
    """The goals that leave the dungeon: up from each ladder of the top level."""
    return tuple((x, y, ABOVE) for x, y in levels.way_out(map_id))


def steps(levels: Levels, map_id: int, at: Place, depth: int = DungeonMap.levels) -> Iterator[tuple[str, Place]]:
    """Each key the game takes at ``at``, as far as is known, and where it
    leads; none down a ladder out of the top ``depth`` levels."""
    x, y, z, facing = at
    if z == ABOVE:
        return
    way = Direction[facing.upper()]
    for key, by in STEP_KEYS.items():
        to = (x + by * way.dx) % DungeonMap.width, (y + by * way.dy) % DungeonMap.height
        if levels.may_step(map_id, z, *to):
            yield key, (*to, z, facing)
    if not levels.is_door(map_id, z, x, y):
        for key, turn in _TURNS.items():
            yield key, (x, y, z, turn(way).name.lower())
    for key, rung in LADDER_KEYS.items():
        to = z + (1 if rung == "down" else -1)
        if rung in levels.ladder(map_id, z, x, y) and to < depth:
            yield key, (x, y, to, facing)


def key(levels: Levels, map_id: int, at: Place, to: Place | None, depth: int = DungeonMap.levels) -> str:
    """The key that takes the party from ``at`` to ``to``; empty: none does."""
    return next((key for key, place in steps(levels, map_id, at, depth) if place == to), "")


def find(
    levels: Levels, map_id: int, start: Place, goals: Collection[Goal], members: tuple[Member, ...],
    depth: int = DungeonMap.levels,
) -> Route | None:  # fmt: skip
    """The cheapest way from ``start`` to the nearest of ``goals``, whichever
    way the party faces there, or None; a way that keeps to the top
    ``depth`` levels. Its cost is in turns. Of ways as good as each other,
    the same one is always chosen: in a discovery by its lots (lots.py)."""
    there: list[Place] = []  # the goals as near as each other
    for cost, at, came in spread(levels, map_id, start, members, depth):
        if there and cost > least:
            break
        if at[:3] in goals:
            there, least, ways = [*there, at], cost, came
            if not levels.lots:
                break
    return Route(_back(ways, levels.lots.mixed(there, lambda at: at[:2])[0]), least) if there else None


def spread(
    levels: Levels, map_id: int, start: Place, members: tuple[Member, ...], depth: int = DungeonMap.levels
) -> Iterator[tuple[int, Place, dict[Place, Place]]]:  # fmt: skip
    """Each place that has a way from ``start`` within the top ``depth``
    levels, the nearest first: what
    the cheapest way to it costs, the place, and where each place so far
    was come to from."""
    led, lines, facings = _led(levels, map_id, depth, members), levels.lots.lines, levels.lots.facings
    order = lines and (lambda at: (lines[at[:2]], at[2], facings[at[3]]))
    came: dict[Place, Place] = {}
    best = {start: 0}
    queue = defaultdict(list, {0: [start]})  # by cost: no key counts for nothing, so none is added to those in hand
    while queue:
        cost = min(queue)
        for at in sorted(queue.pop(cost), key=order):
            if cost > best[at]:
                continue
            yield cost, at, came
            if (nexts := led.get(at)) is None:
                to_all = (to for _, to in steps(levels, map_id, at, depth))
                nexts = led[at] = tuple((to, _toll(levels, map_id, at, to, members)) for to in to_all)
            for to, toll in nexts:
                total, known = cost + toll, best.get(to)
                if known is None or total < known:
                    best[to], came[to] = total, at
                    queue[total].append(to)


def _led(levels: Levels, map_id: int, depth: int, members: tuple[Member, ...]) -> dict[Place, tuple[tuple[Place, int], ...]]:
    """What each place leads to, and what the key counts for: filled in as
    the ways come by, and kept while the levels are as they are (levels.Tables)
    for all that ``step_cost`` asks of the party, for one party at a time."""
    asked = map_id, depth, sum(m.alive for m in members), len(members), members[0].disarm if members else 0
    if asked not in levels.tables.led:
        for other in [a for a in levels.tables.led if a[:2] == asked[:2]]:
            del levels.tables.led[other]
        levels.tables.led[asked] = {}
    return levels.tables.led[asked]


def _toll(levels: Levels, map_id: int, at: Place, to: Place, members: tuple[Member, ...]) -> int:
    """What the key from ``at`` to ``to`` counts for: a turn, and for a step
    onto another square of the level what that square may take."""
    if to[:2] == at[:2]:  # a turn, a ladder
        return 1
    x, y, z, _ = to
    into_wind = levels.windy(map_id, z, x, y) and not levels.windy(map_id, z, *at[:2])
    return levels.step_cost(map_id, z, x, y, members) + WIND * into_wind


def _back(came: dict[Place, Place], at: Place) -> tuple[Place, ...]:
    places = []
    while at in came:
        places.append(at)
        at = came[at]
    return tuple(reversed(places))
