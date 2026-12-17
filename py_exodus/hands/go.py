"""Going somewhere: the next key on the way, until the party is there or
can't get there. It only reads the picture and the map in the head.
"""
from __future__ import annotations

from collections.abc import Iterable, Set
from dataclasses import dataclass

from py_exodus.hands.chart import SIZE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.route import find

NO_HEADWAY = 30  # turns without getting closer, and it has failed
PATIENCE = 8  # turns to wait for someone in the way

_KEYS = {(0, -1): "up", (-1, 0): "left", (1, 0): "right", (0, 1): "down"}
_REACH = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
#: Out on the surface the game lets a party onto these.
_MOUNTS = frozenset({"horse", "frigate"})


@dataclass(frozen=True)
class Press:
    key: str


@dataclass(frozen=True)
class Done:
    pass


@dataclass(frozen=True)
class Failed:
    why: str  # "no way", "no headway"


Answer = Press | Done | Failed


class Go:
    """One trip on foot or mounted, to the nearest of ``goals``. A goal just
    off a town's map is the way out of the town. It is to be asked only on a
    map, while ``waiting`` is "command"; it does not check either.

    It keeps to its route while the route is open. It would rather wait than
    go where it saw someone stand until it is nearer than that, so people who
    move about can't send it to and fro. It also waits before a long way
    around someone, since people move."""

    def __init__(self, goals: Iterable[Square], map_id: int) -> None:
        self._goals = tuple(goals)
        self._map_id = map_id
        self._route: tuple[Square, ...] = ()  # the squares still to walk
        #: Where people stood when a route was chosen, and the steps left from there.
        self._met: dict[Square, int] = {}
        self._waiting: int | None = None  # the turn the wait for someone began
        self._rounded: set[Square] = set()  # where someone was in the way and it went around
        # Headway. The count starts again on a way around, which is longer.
        self._fewest: int | None = None  # steps left, since the count began
        self._nearest: int | None = None  # steps left, on the whole trip
        self._since = 0  # the turn of the last headway

    def step(self, sight: Sight, chart: Chart) -> Answer:
        """The next key."""
        here = chart.on_map(self._map_id, sight.x, sight.y)
        if self._taken_away(sight, chart, here):
            return Done()
        if sight.map_id != self._map_id:
            return Failed("no way")
        if here in {chart.on_map(self._map_id, *goal) for goal in self._goals}:
            return Done()

        people = _in_the_way(sight)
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
            self._take(way, here, people)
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
        if not way or long or not self._met.keys().isdisjoint(way):
            if self._waiting is None:
                self._waiting = sight.turn
            if sight.turn - self._waiting < PATIENCE:
                return Press("space")
            # Those seen before may have gone, where that can be seen.
            unseen = self._met.keys() - sight.seen.keys()
            way = self._way(sight, chart, here, people | unseen)
            if not way:
                return Failed("no way")
        if at not in self._rounded:
            self._rounded.add(at)
            self._fewest = None
        self._take(way, here, people)
        self._waiting = None
        return None

    def _take(self, way: tuple[Square, ...], here: Square, people: Set[Square]) -> None:
        self._route = way
        for at in people:
            self._met.setdefault(at, len(way) - _apart(here, at))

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
        if self._nearest is None or left < self._nearest:
            self._nearest = left
            self._met = {at: steps for at, steps in self._met.items() if steps <= left}
        return turn - self._since < NO_HEADWAY

    def _taken_away(self, sight: Sight, chart: Chart, here: Square) -> bool:
        """The last step was onto a goal that takes the party elsewhere, and did."""
        if len(self._route) != 1 or not chart.takes_away(self._map_id, *self._route[0]):
            return False
        return sight.map_id != self._map_id or not self._key(chart, here)

    def _key(self, chart: Chart, here: Square) -> str:
        """The key onto the route's next square; empty if it isn't beside the party."""
        for (dx, dy), key in _KEYS.items():
            if self._route and chart.on_map(self._map_id, here[0] + dx, here[1] + dy) == self._route[0]:
                return key
        return ""


def _much_longer(way: tuple[Square, ...], other: tuple[Square, ...]) -> bool:
    """So much that it is better to wait first."""
    return len(way) > len(other) + PATIENCE


def _apart(one: Square, other: Square) -> int:
    """Steps between two squares in sight of each other, over Sosaria's edge too."""
    return sum(min(abs(a - b), SIZE - abs(a - b)) for a, b in zip(one, other))


def _in_the_way(sight: Sight) -> frozenset[Square]:
    return frozenset(
        (f.x, f.y) for f in sight.figures
        if not (sight.place == "surface" and f.name in _MOUNTS)
    )
