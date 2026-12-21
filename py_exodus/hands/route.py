"""The way from one square to another over the map in the head, on foot, or by
ship where there is one: by land to a ship, over the sea, and by land again."""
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
PIRATE = 1_000_000  # a pirate to be beaten for its ship (sea.by_pirate): more than any way without
_WHIRL = 1_000  # a square beside a whirlpool, to a ship: more than any way around it, and less than a door
#: The key that changes the craft, by the craft it is pressed in: B goes aboard
#: and X leaves the ship. A route has it between the squares, where it is due.
CHANGES = {Transport.FOOT: "b", Transport.SHIP: "x"}
_OTHER = {Transport.FOOT: Transport.SHIP, Transport.SHIP: Transport.FOOT}

Step = Square | str  # the next square, or the key that changes the craft
_Node = tuple[int, int, Transport]  # a square, and the craft the party is there in


@dataclass(frozen=True)
class Route:
    squares: tuple[Step, ...]  # from the next square to the last, with the keys of CHANGES between them
    steps: int  # its cost

    def turns(self, start: Square) -> tuple[Square, ...]:
        """The square the party is on at the end of each turn of it: it
        changes its craft where it stands."""
        stood = [start]
        for step in self.squares:
            stood.append(stood[-1] if step in CHANGES.values() else step)
        return tuple(stood[1:])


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
    dear: Set[Square] = frozenset(),
    ships: Set[Square] | None = None,
    keys: int = 0,
    marks: Set[str] = frozenset(),
) -> Route | None:
    """The cheapest way from ``start`` to the nearest of ``goals``, or None.

    A square not known is a wall, and so is a ``blocked`` one. Lava counts as
    ``wary``, and a force field is a wall, but for the ``marks`` (Sight.marks). A square in ``fire`` costs a step and the shots
    (fire.SHOT_COST). A square that takes the party elsewhere is only ever a
    goal; so is the one past a town's edge, which leaves it. A locked door
    takes one of the ``keys`` and is stepped onto from the west or the east,
    but any way with fewer doors is better. Of ways as good as each other, the same one is
    always chosen.

    With ``ships``, the squares where a ship lies, the party may change its
    craft on the way: go aboard on one of them, and leave the ship on any
    water. A ship sails round the others, and the squares near a whirlpool
    are ``dear`` to it. With the Mark of the Snake it passes the Great Earth
    Serpent: from the square beside it the next is the one a yell carries it
    to. Without, it keeps to the craft it is in.
    """
    start = (*chart.on_map(map_id, *start), Transport(craft))
    ends = {chart.on_map(map_id, *goal) for goal in goals}
    came: dict[_Node, _Node] = {}
    best = {start: 0}
    queue = [(0, start)]
    yells = chart.yells(map_id) if ships is not None and "snake" in marks else {}
    while queue:
        steps, at = heappop(queue)
        x, y, craft = at
        if (x, y) in ends:
            # No other way has fewer doors.
            return Route(_back(came, at), steps) if steps // DOOR <= keys else None
        if steps > best[at]:
            continue
        if ships is not None and (craft == Transport.SHIP or (x, y) in ships):
            to = (x, y, _OTHER[craft])
            if to not in best or steps + 1 < best[to]:
                best[to], came[to] = steps + 1, at
                heappush(queue, (steps + 1, to))
        nexts = [(chart.on_map(map_id, x + dx, y + dy), dx) for dx, dy in BESIDE]
        if craft == Transport.SHIP and (x, y) in yells:
            nexts.append((yells[x, y], 0))
        for square, dx in nexts:
            to = (*square, craft)
            if square in blocked or (to in best and best[to] <= steps + 1):
                continue
            door = bool(keys and dx and chart.locked(map_id, *square))
            toll = _toll(chart, map_id, square, craft, square in ends, wary, fire, dear, ships or (), door, marks)
            if toll is None:
                continue
            total = steps + toll
            if to not in best or total < best[to]:
                best[to], came[to] = total, at
                heappush(queue, (total, to))
    return None


def price(
    chart: Chart, map_id: int, squares: tuple[Step, ...], *, craft: str = "foot", wary: Set[Square] = frozenset(),
    fire: Set[Square] = frozenset(), dear: Set[Square] = frozenset(), ships: Set[Square] = frozenset(),
    marks: Set[str] = frozenset(), pirates: Set[Square] = frozenset(),
) -> float:  # fmt: skip
    """What a way already chosen costs by ``find``'s prices, as things are
    now; no end of it if it is no way any more."""
    craft, total = Transport(craft), 0
    for to in squares:
        if to in CHANGES.values():
            craft, toll = _OTHER[craft], 1
        elif to in pirates and craft == Transport.FOOT:
            toll = PIRATE
        else:
            door = chart.locked(map_id, *to)
            toll = _toll(chart, map_id, to, craft, to == squares[-1], wary, fire, dear, ships, door, marks)
        if toll is None:
            return math.inf
        total += toll
    return total


def _toll(
    chart: Chart, map_id: int, to: Square, craft: Transport, goal: bool, wary: Set[Square], fire: Set[Square],
    dear: Set[Square], ships: Set[Square], door: bool, marks: Set[str],
) -> int | None:  # fmt: skip
    """What a step onto the square counts for, with what may be shot at it
    or stand beside it; None: no way. Where a ship lies one steps aboard it
    on foot, and no other ship sails."""
    if to in ships:
        toll = 1 if craft == Transport.FOOT else None
    else:
        toll = DOOR if door else _ground(chart, map_id, to, craft, goal, marks)
    if toll is None:
        return None
    whirl = _WHIRL if craft == Transport.SHIP and to in dear else 0
    return (max(toll, _WARY) if to in wary else toll) + (SHOT_COST if to in fire else 0) + whirl


def _ground(chart: Chart, map_id: int, to: Square, craft: Transport, goal: bool, marks: Set[str]) -> int | None:
    """The same, of the ground alone."""
    if chart.takes_away(map_id, *to):
        if not goal:
            return None
        if not (0 <= to[0] < SIZE and 0 <= to[1] < SIZE) or to in chart.exits(map_id):
            return 1  # out of the town, or by the way the game's data names
    if not chart.open_to(map_id, *to, craft, marks):
        return None
    return _WARY if chart.ground(map_id, *to).burns and "fire" not in marks else 1


def _back(came: dict[_Node, _Node], at: _Node) -> tuple[Step, ...]:
    steps: list[Step] = []
    while at in came:
        before = came[at]
        steps.append(at[:2] if at[:2] != before[:2] else CHANGES[before[2]])
        at = before
    return tuple(reversed(steps))
