"""The way from one square to another over the map in the head, on foot, or by
ship where there is one: by land to a ship, over the sea, and by land again."""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Set
from dataclasses import dataclass
from functools import cache, lru_cache
from typing import Any, NamedTuple

from py_exodus.constants import Transport
from py_exodus.hands.chart import BESIDE, SIZE, Chart, Square, nexts
from py_exodus.hands.fire import SHOT_COST
from py_exodus.lots import Lots

_WARY = 10  # steps that a square to keep off counts for
DOOR = 10_000  # and a locked door: more than any way around it
PIRATE = 1_000_000  # a pirate to be beaten for its ship (sea.by_pirate): more than any way without
_WHIRL = 1_000  # a square beside a whirlpool, to a ship: more than any way around it, and less than a door
#: The key that changes the craft, by the craft it is pressed in: B goes aboard
#: and X leaves the ship. A route has it between the squares, where it is due.
CHANGES = {Transport.FOOT: "b", Transport.SHIP: "x"}
_OTHER = {Transport.FOOT: Transport.SHIP, Transport.SHIP: Transport.FOOT}

#: The next square, or the key that changes the craft, or a moongate's
#: landing whose square is not known (gates.unseen).
Step = Square | str
_Node = tuple[int, int, Transport]  # a square, and the craft the party is there in


@dataclass(frozen=True)
class Route:
    squares: tuple[Step, ...]  # from the next square to the last, with what is no square between them
    steps: int  # its cost

    def turns(self, start: Square) -> tuple[Square, ...]:
        """The square the party is on at the end of each turn of it: it
        changes its craft where it stands, and of a landing not known
        nothing can be said."""
        stood = [start]
        for step in self.squares:
            stood.append(stood[-1] if isinstance(step, str) else step)
        return tuple(stood[1:])


class Ways:
    """Every way from ``start`` on the same terms, the nearest squares first:
    looked for only as far as the goals asked for so far lie, and gone on
    with from there for one that lies further.

    A square not known is a wall, and so is a ``blocked`` one. Lava counts as
    ``wary``, and a force field is a wall, but for the ``marks`` (Sight.marks). A square in ``fire`` costs a step and the shots
    (fire.SHOT_COST). A square that takes the party elsewhere is only ever a
    goal; so is the one past a town's edge, which leaves it, and each of the ``last``. A locked door
    takes one of the ``keys`` and is stepped onto from the west or the east,
    but any way with fewer doors is better. Of ways as good as each other, the same one is
    always chosen: in a discovery by its lots (lots.py).

    With ``ships``, the squares where a ship lies, the party may change its
    craft on the way: go aboard on one of them, and leave the ship on any
    water. A ship sails round the others, and the squares near a whirlpool
    are ``dear`` to it. It passes the Great Earth Serpent where the party may
    yell (``yells``, with the ``word`` it has heard): from the square beside it
    the next is the one a yell carries it to. Without ``ships`` it keeps to
    the craft it is in.
    """

    def __init__(
        self, chart: Chart, map_id: int, start: Square, *, craft: str = "foot", blocked: Set[Square] = frozenset(),
        wary: Set[Square] = frozenset(), fire: Set[Square] = frozenset(), dear: Set[Square] = frozenset(),
        ships: Set[Square] | None = None, keys: int = 0, marks: Set[str] = frozenset(), word: str = "",
        last: Set[Square] = frozenset(),
    ) -> None:  # fmt: skip
        self._chart, self._map_id, self._keys = chart, map_id, keys
        self._last = last
        self._blocked, self._changes, self._terms = blocked, ships is not None, (wary, fire, dear, ships or frozenset())
        crafts = Transport if self._changes else (Transport(craft),)
        self._grounds = {c: _ground(chart, map_id, c, marks) for c in crafts}
        self._yells = yells(chart, map_id, marks, word) if self._changes else {}
        self._start = (*chart.on_map(map_id, *start), Transport(craft))
        self._came: dict[_Node, _Node] = {}
        self._best = {self._start: 0}
        #: What is to be looked at next, by its cost, and those of the cost in
        #: hand. No step costs nothing, so none is added to the ones in hand:
        #: in order, they come as they would from a heap, for less.
        self._queue: defaultdict[int, list[_Node]] = defaultdict(list)
        self._steps, self._in_hand = 0, iter([self._start])
        self._reached: dict[Square, tuple[int, _Node]] = {}  # the squares done with, and the cheapest way there
        self._order = _order(chart.lots)  # of those of the same cost

    def to(self, goals: Iterable[Square]) -> Route | None:
        """The cheapest way to the nearest of ``goals``, or None."""
        ends = {self._chart.on_map(self._map_id, *goal) for goal in goals}
        found = self._nearest(self._reached[at] for at in ends if at in self._reached) or self._go_on(ends)
        # No other way has fewer doors.
        return Route(_back(self._came, found[1]), found[0]) if found and found[0] // DOOR <= self._keys else None

    def _nearest(self, found: Iterable[tuple[int, _Node]]) -> tuple[int, _Node] | None:
        rank = self._chart.lots.rank
        return min(found, key=lambda way: (way[0], rank(way[1][:2]), way[1]), default=None)

    def _go_on(self, ends: Set[Square]) -> tuple[int, _Node] | None:
        """Further out, to the first of ``ends``; None: there is no way to any."""
        best, came, queue, ships, keys = self._best, self._came, self._queue, self._terms[-1], self._keys
        terms, blocked, last, start, yells = self._terms, self._blocked, self._last, self._start, self._yells
        reached, changes, ship = self._reached, self._changes, Transport.SHIP
        dearer = frozenset().union(*terms)  # where it is not the ground alone that counts
        goes_round = self._chart.wraps(self._map_id)
        # By craft: the ground, its three tables, and what each square leads to (read once: this is the inner loop).
        lay = {craft: (g, g.steps, g.away, g.doors, _beside(goes_round, craft)) for craft, g in self._grounds.items()}
        there: list[tuple[int, _Node]] = []  # the ends as near as each other
        in_hand, steps = self._in_hand, self._steps
        while True:
            at = next(in_hand, None)
            if at is None:
                if there or not queue:
                    return self._nearest(there)
                steps = self._steps = min(queue)
                in_hand = self._in_hand = iter(sorted(queue.pop(steps), key=self._order))
                continue
            if steps > best[at]:
                continue
            x, y, craft = at
            square = (x, y)
            ground, ground_steps, away, doors, beside = lay[craft]
            if square not in reached:
                reached[square] = (steps, at)
            on = (square not in away or square in ships) and square not in last or at == start
            leads = beside[square] if on else ()
            if craft == ship and square in yells:
                leads = (*leads, (yells[square], (*yells[square], craft), 0))
            for next_, to, dx in leads:
                known = best.get(to)
                if next_ in blocked or (known is not None and known <= steps + 1):
                    continue
                door = bool(keys and dx and next_ in doors)
                toll = _toll(ground, next_, craft, *terms, door) if door or next_ in dearer else ground_steps.get(next_)
                if toll is not None and (known is None or steps + toll < known):
                    best[to], came[to] = steps + toll, at
                    queue[steps + toll].append(to)
            if changes and (craft == ship or square in ships):
                to = (x, y, _OTHER[craft])
                if to not in best or steps + 1 < best[to]:
                    best[to], came[to] = steps + 1, at
                    queue[steps + 1].append(to)
            if square in ends:
                if not self._chart.lots:
                    return steps, at
                there.append((steps, at))


@lru_cache(maxsize=1)
def _order(lots: Lots) -> Callable[[_Node], int] | None:
    """The place of a node among those of the same cost, by its square and then its craft; None: as they are."""
    crafts = list(enumerate(sorted(Transport)))
    return lots.lines and {(*at, craft): i * len(crafts) + j for at, i in lots.lines.items() for j, craft in crafts}.__getitem__


def yells(chart: Chart, map_id: int, marks: Set[str], word: str) -> dict[Square, Square]:
    """By each square where this party may yell, where that carries it: only
    with the Mark of the Snake (Sight.marks) and the ``word``, once heard."""
    return chart.yells(map_id) if word and "snake" in marks else {}


def find(chart: Chart, map_id: int, start: Square, goals: Iterable[Square], **terms: Any) -> Route | None:
    """The cheapest way from ``start`` to the nearest of ``goals``, or None,
    on the ``terms`` of ``Ways``."""
    return Ways(chart, map_id, start, **terms).to(goals)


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
        elif isinstance(to, str):
            toll = 1
        elif to in pirates and craft == Transport.FOOT:
            toll = PIRATE
        else:
            ground = _ground(chart, map_id, craft, marks)
            only_a_goal = to in ground.away and to not in ships and to != squares[-1]
            toll = None if only_a_goal else _toll(ground, to, craft, wary, fire, dear, ships, to in ground.doors)
        if toll is None:
            return math.inf
        total += toll
    return total


def _toll(
    ground: _Ground, to: Square, craft: Transport, wary: Set[Square], fire: Set[Square], dear: Set[Square],
    ships: Set[Square], door: bool,
) -> int | None:  # fmt: skip
    """What a step onto the square counts for, with what may be shot at it
    or stand beside it; None: no way. Where a ship lies one steps aboard it
    on foot, and no other ship sails."""
    if to in ships:
        toll = 1 if craft == Transport.FOOT else None
    else:
        toll = DOOR if door else ground.steps.get(to)
    if toll is None:
        return None
    whirl = _WHIRL if craft == Transport.SHIP and to in dear else 0
    return (max(toll, _WARY) if to in wary else toll) + (SHOT_COST if to in fire else 0) + whirl


class _Ground(NamedTuple):
    steps: Mapping[Square, int]  # what a step onto each square counts for, of the ground alone; none: no way
    away: Collection[Square]  # those that take the party elsewhere
    doors: Collection[Square]  # the locked ones


def _ground(chart: Chart, map_id: int, craft: Transport, marks: Set[str]) -> _Ground:
    """As the map is known now: the tables are the Chart's (``Chart.table``)."""
    marks = frozenset(marks)

    def toll(at: Square) -> int | None:
        if chart.takes_away(map_id, *at) and (at not in on_map or at in chart.exits(map_id)):
            return 1  # out of the town, or by the way the game's data names
        if not chart.open_to(map_id, *at, craft, marks):
            return None
        return _WARY if chart.ground(map_id, *at).burns and "fire" not in marks else 1

    on_map = nexts(False)
    return _Ground(chart.table(map_id, ("toll", craft, marks), toll), chart.away_squares(map_id), chart.locked_squares(map_id))


@cache
def _beside(goes_round: bool, craft: Transport) -> dict[Square, tuple[tuple[Square, _Node, int], ...]]:
    """By each square of a map, the four that a step leads to, each as the
    party is there in ``craft`` too, and how far east that is. A map that
    does not go round has those just past its edge too."""
    span = range(SIZE) if goes_round else range(-1, SIZE + 1)

    def step(x: int, y: int, dx: int) -> tuple[Square, _Node, int]:
        x, y = (x % SIZE, y % SIZE) if goes_round else (x, y)
        return (x, y), (x, y, craft), dx

    return {(x, y): tuple(step(x + dx, y + dy, dx) for dx, dy in BESIDE) for x in span for y in span}


def _back(came: dict[_Node, _Node], at: _Node) -> tuple[Step, ...]:
    steps: list[Step] = []
    while at in came:
        before = came[at]
        steps.append(at[:2] if at[:2] != before[:2] else CHANGES[before[2]])
        at = before
    return tuple(reversed(steps))
