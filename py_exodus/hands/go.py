"""Going somewhere: the next key on the way, until the party is there or
can't get there. It only reads the picture and the map in the head.
"""
from __future__ import annotations

from collections.abc import Iterable, Set
from dataclasses import dataclass

from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.route import find

NO_HEADWAY = 30  # turns without getting closer, and it has failed
PATIENCE = 8  # turns to wait for someone in the way

KEYS = {(0, -1): "up", (-1, 0): "left", (1, 0): "right", (0, 1): "down"}
_REACH = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


@dataclass(frozen=True)
class Press:
    key: str


@dataclass(frozen=True)
class Wait:
    """Press nothing now, and look again: the game is busy."""


@dataclass(frozen=True)
class Done:
    pass


@dataclass(frozen=True)
class Failed:
    #: "no way", "no headway", "interrupted", "unexpected: <question>"; of a
    #: job also "refused", "shut", "no question", "not there" and "over" (the game is).
    why: str


Answer = Press | Wait | Done | Failed


class Go:
    """One trip on foot or mounted, to the nearest of ``goals``. A goal just
    off a town's map is the way out of the town. It is to be asked only on a
    map, while ``waiting`` is "command"; it does not check either.

    It keeps to its route while the route is open. When someone is
    in the way it would rather wait than go where it saw someone stand before,
    so people who move about can't send it to and fro. It also waits before a
    long way around someone, since people move."""

    def __init__(self, goals: Iterable[Square], map_id: int) -> None:
        self._goals = tuple(goals)
        self._map_id = map_id
        self._route: tuple[Square, ...] = ()  # the squares still to walk
        self._met: set[Square] = set()  # where people stood when a route was chosen
        #: The square someone is waited for at, and the turn that began.
        self._waiting: tuple[Square, int] | None = None
        self._rounded: set[Square] = set()  # where someone was in the way and it went around
        # Headway. The count starts again on a way around, which is longer.
        self._fewest: int | None = None  # steps left, since the count began
        self._since = 0  # the turn of the last headway

    def step(self, sight: Sight, chart: Chart) -> Answer:
        """The next key."""
        here = chart.on_map(self._map_id, sight.x, sight.y)
        if self._taken_away(sight, chart, here):
            return Done()
        if sight.map_id != self._map_id:
            return Failed("no way")
        goals = {chart.on_map(self._map_id, *goal) for goal in self._goals}
        if here in goals:
            return Done()

        people = _in_the_way(sight, goals)
        if here in self._route:
            self._route = self._route[self._route.index(here) + 1 :]
        if not self._key(chart, here):  # no route yet, or off it
            way = self._way(sight, chart, here, people)
            # With no way past the people, or only a long one, go up to them:
            # they may move by then. Not to those it has gone around.
            past = self._way(sight, chart, here, people & self._rounded) or self._way(sight, chart, here, frozenset())
            if not past:
                return Failed("no way")
            if not way or _much_longer(way, past):
                way = past
            self._take(way, people)
        wait = None
        if self._route[0] in people:
            wait = self._around(sight, chart, here, people)
        else:
            self._waiting = None
        if isinstance(wait, Failed):
            return wait
        if not self._headway(sight.turn):
            return Failed("no headway")
        return wait or Press(self._key(chart, here))

    def _around(self, sight: Sight, chart: Chart, here: Square, people: Set[Square]) -> Press | Failed | None:
        """Someone is on the next square. None: there is a way around, now the
        route. Otherwise wait for them, but not for ever."""
        at = self._route[0]
        way = self._way(sight, chart, here, people)
        long = at not in self._rounded and _much_longer(way, self._route)
        if not way or long or not self._met.isdisjoint(way):
            if self._waiting is None or self._waiting[0] != at:
                self._waiting = at, sight.turn
            if sight.turn - self._waiting[1] < PATIENCE:
                return Press("space")
            # Those seen before may have gone, where that can be seen.
            unseen = self._met - sight.seen.keys()
            way = self._way(sight, chart, here, people | unseen)
            if not way:
                return Failed("no way")
        if at not in self._rounded:
            self._rounded.add(at)
            self._fewest = None
        self._take(way, people)
        self._waiting = None
        return None

    def _take(self, way: tuple[Square, ...], people: Set[Square]) -> None:
        self._route = way
        self._met |= people

    def _way(self, sight: Sight, chart: Chart, here: Square, blocked: Set[Square]) -> tuple[Square, ...]:
        wary = {
            chart.on_map(self._map_id, f.x + dx, f.y + dy)
            for f in sight.figures if f.hostile
            for dx, dy in _REACH
        }
        route = find(chart, self._map_id, here, self._goals, craft=sight.craft, blocked=blocked, wary=wary)
        return route.squares if route else ()

    def _headway(self, turn: int) -> bool:
        """Whether the party got closer, along its route, not too long ago."""
        left = len(self._route)
        if self._fewest is None or left < self._fewest:
            self._fewest, self._since = left, turn
        return turn - self._since < NO_HEADWAY

    def _taken_away(self, sight: Sight, chart: Chart, here: Square) -> bool:
        """The last step was onto a goal that takes the party elsewhere, and did."""
        if len(self._route) != 1 or not chart.takes_away(self._map_id, *self._route[0]):
            return False
        if sight.map_id != self._map_id:
            return True
        # A castle's gate may throw it to another square of the same castle.
        ground = chart.ground(self._map_id, *self._route[0])
        return ground is not None and ground.throws and not self._key(chart, here)

    def _key(self, chart: Chart, here: Square) -> str:
        """The key onto the route's next square; empty if it isn't beside the party."""
        for (dx, dy), key in KEYS.items():
            if self._route and chart.on_map(self._map_id, here[0] + dx, here[1] + dy) == self._route[0]:
                return key
        return ""


def _much_longer(way: tuple[Square, ...], other: tuple[Square, ...]) -> bool:
    """So much that it is better to wait first."""
    return len(way) > len(other) + PATIENCE


def _in_the_way(sight: Sight, goals: Set[Square]) -> Set[Square]:
    """The people in sight, and a moongate, which would throw the party far
    away. Out on the surface the game lets a party onto a horse."""
    people = {(f.x, f.y) for f in sight.figures if not (sight.place == "surface" and f.name == "horse")}
    gates = {at for at, name in sight.seen.items() if name == "moongate"}
    return people | (gates - goals)
