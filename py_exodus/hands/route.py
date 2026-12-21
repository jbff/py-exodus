"""The way from one square to another over the map in the head."""
from __future__ import annotations

import math
from collections.abc import Iterable, Set
from dataclasses import dataclass
from heapq import heappop, heappush

from py_exodus.constants import Transport
from py_exodus.hands.chart import BESIDE, SIZE, Chart, Square
from py_exodus.hands.fire import SHOT_COST

_WARY = 10  # steps that a square to keep off counts for
DOOR = 10_000  # and a locked door: more than any way around it


@dataclass(frozen=True)
class Route:
    squares: tuple[Square, ...]  # from the next square to the last
    steps: int  # its cost


def find(
    chart: Chart,
    map_id: int,
    start: Square,
    goals: Iterable[Square],
    *,
    craft: str = "foot",
    blocked: Set[Square] = frozenset(),
    wary: Set[Square] = frozenset(),
    fire: Set[Square] = frozenset(),
    keys: int = 0,
) -> Route | None:
    """The cheapest way from ``start`` to the nearest of ``goals``, or None.

    A square not known is a wall, and so is a ``blocked`` one. Lava counts as
    ``wary``. A square in ``fire`` costs a step and the shots
    (fire.SHOT_COST). A square that takes the party elsewhere is only ever a
    goal; so is the one past a town's edge, which leaves it. A locked door
    takes one of the ``keys`` and is stepped onto from the west or the east,
    but any way with fewer doors is better. Of ways as good as each other, the same one is
    always chosen.
    """
    transport = Transport(craft)
    start = chart.on_map(map_id, *start)
    ends = {chart.on_map(map_id, *goal) for goal in goals}
    came: dict[Square, Square] = {}
    best = {start: 0}
    queue = [(0, start)]
    while queue:
        steps, at = heappop(queue)
        if at in ends:
            # No other way has fewer doors.
            return Route(_back(came, at), steps) if steps // DOOR <= keys else None
        if steps > best[at]:
            continue
        for dx, dy in BESIDE:
            to = chart.on_map(map_id, at[0] + dx, at[1] + dy)
            if to in blocked or (to in best and best[to] <= steps + 1):
                continue
            door = bool(keys and dx and chart.locked(map_id, *to))
            toll = _toll(chart, map_id, to, transport, to in ends, wary, fire, door)
            if toll is None:
                continue
            total = steps + toll
            if to not in best or total < best[to]:
                best[to], came[to] = total, at
                heappush(queue, (total, to))
    return None


def price(
    chart: Chart, map_id: int, squares: tuple[Square, ...], *, craft: str = "foot", wary: Set[Square] = frozenset(),
    fire: Set[Square] = frozenset(),
) -> float:  # fmt: skip
    """What a way already chosen costs by ``find``'s prices, as things are
    now; no end of it if it is no way any more."""
    tolls = [
        _toll(chart, map_id, to, Transport(craft), to == squares[-1], wary, fire, chart.locked(map_id, *to))
        for to in squares
    ]
    return math.inf if None in tolls else sum(tolls)


def _toll(
    chart: Chart, map_id: int, to: Square, craft: Transport, goal: bool, wary: Set[Square], fire: Set[Square],
    door: bool,
) -> int | None:  # fmt: skip
    """What a step onto the square counts for, with what may be shot at it
    or stand beside it; None: no way."""
    toll = DOOR if door else _ground(chart, map_id, to, craft, goal)
    if toll is None:
        return None
    return (max(toll, _WARY) if to in wary else toll) + (SHOT_COST if to in fire else 0)


def _ground(chart: Chart, map_id: int, to: Square, craft: Transport, goal: bool) -> int | None:
    """The same, of the ground alone."""
    if chart.takes_away(map_id, *to):
        if not goal:
            return None
        if not (0 <= to[0] < SIZE and 0 <= to[1] < SIZE):
            return 1  # out of the town
    if not chart.open_to(map_id, *to, craft):
        return None
    return _WARY if chart.ground(map_id, *to).burns else 1


def _back(came: dict[Square, Square], at: Square) -> tuple[Square, ...]:
    squares = []
    while at in came:
        squares.append(at)
        at = came[at]
    return tuple(reversed(squares))
