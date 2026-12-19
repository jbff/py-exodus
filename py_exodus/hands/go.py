"""Going somewhere: the next key on the way, until the party is there or
can't get there. It only reads the picture and the map in the head.
"""
from __future__ import annotations

from collections.abc import Collection, Set
from functools import partial

from py_exodus.hands.answers import Answer, Do, Done, Failed, Press
from py_exodus.hands.chart import AROUND, BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.fire import under_fire
from py_exodus.hands.route import DOOR, find

NO_HEADWAY = 30  # turns without getting closer, and it has failed
PATIENCE = 8  # turns to wait for someone in the way

KEYS = dict(zip(BESIDE, ("up", "left", "right", "down")))


class Go:
    """One trip on foot or mounted, to the nearest of ``goals``. A goal just
    off a town's map is the way out of the town. It is to be asked only on a
    map, while ``waiting`` is "command"; it does not check either.

    It keeps the one route it chose, and takes a new one only when it is
    pushed off it or the way is blocked: a locked door, or someone on the
    next square. When someone is in the way it would rather wait than go
    where it saw someone stand before, so people who move about can't send
    it to and fro. It also waits before a long way around someone, since
    people move.

    It unlocks a door only when no way without one is known, and the party
    has a key for each on its way. People in the way are no reason to spend one.

    ``goals`` may be changed on the way, for one that moves. That gives it no
    new patience. With ``meet`` it waits at the goal for someone, as long as
    it may go without headway; whoever asks sees them come. A shot's reach
    is a cost on the way, not a wall (fire.py). Whoever sends it may keep it
    ``off`` some squares, and make it ``wary`` of others."""

    def __init__(self, goals: Collection[Square], map_id: int, *, meet: bool = False) -> None:
        self.goals = goals
        self.meet = meet
        self.off: Set[Square] = frozenset()  # squares never to step on
        self.wary: Set[Square] = frozenset()  # squares a step counts ten on
        self._map_id = map_id
        self._route: tuple[Square, ...] = ()  # the squares still to walk
        self._met: set[Square] = set()  # where people stood when a route was chosen
        #: The square someone is waited for at, and the turn that began.
        self._waiting: tuple[Square, int] | None = None
        self._rounded: set[Square] = set()  # where someone was in the way and it went around
        # Headway. The count starts again on a way around, which is longer.
        self._fewest: int | None = None  # steps left, since the count began
        self._since = 0  # the turn of the last headway

    def step(self, sight: Sight, chart: Chart) -> Answer | Do:
        """The next key, or the command that unlocks a door."""
        here = chart.on_map(self._map_id, sight.x, sight.y)
        goals = {chart.on_map(self._map_id, *goal) for goal in self.goals}
        if self._route and self._route[-1] not in goals:
            self._route = ()
        if self._taken_away(sight, chart, here):
            return Done()
        if sight.map_id != self._map_id:
            return Failed("elsewhere")
        if here in goals:
            return self._meet(sight.turn) if self.meet else Done()

        people = in_the_way(sight, goals)
        if here in self._route:
            self._route = self._route[self._route.index(here) + 1 :]
        fire = under_fire(sight, chart)
        # The route chosen is kept. A new one only with no route yet, when
        # pushed off it, or blocked by a door: is there still no other way,
        # and a key? (Someone on the next square: _around.)
        if not self._key(chart, here) or chart.locked(self._map_id, *self._route[0]):
            way = self._way(sight, chart, here, people, fire)
            # With no way past the people, or only a long one, go up to them:
            # they may move by then. Not to those it has gone around.
            past = self._way(sight, chart, here, people & self._rounded, fire) or self._way(
                sight, chart, here, frozenset(), fire
            )
            if not past:
                return Failed("no way")
            if not way or _much_longer(way, past):
                way = past
            self._take(way, people)
        wait = None
        if self._route[0] in people:
            wait = self._around(sight, chart, here, people, fire)
        else:
            self._waiting = None
        if isinstance(wait, Failed):
            return wait
        if not self._headway(sight.turn):
            return Failed("no headway")
        if wait:
            return wait
        key = self._key(chart, here)
        if chart.locked(self._map_id, *self._route[0]):
            owner = next(i for i, m in enumerate(sight.members, 1) if m.keys)
            return Do("u", (("unlock:member", str(owner)), ("unlock:direction", key)))
        return Press(key)

    def _meet(self, turn: int) -> Press | Failed:
        self._route = ()
        return Press("space") if self._headway(turn) else Failed("not there")

    def _around(
        self, sight: Sight, chart: Chart, here: Square, people: Set[Square], fire: Set[Square]
    ) -> Press | Failed | None:
        """Someone is on the next square. None: there is a way around, now the
        route. Otherwise wait for them, but not for ever, and never in a
        shot's reach: there any way around is taken."""
        at = self._route[0]
        way = self._way(sight, chart, here, people, fire)
        long = at not in self._rounded and _much_longer(way, self._route)
        if here in fire and not way:
            return Failed("in the way")
        if here not in fire and (not way or long or not self._met.isdisjoint(way)):
            if self._waiting is None or self._waiting[0] != at:
                self._waiting = at, sight.turn
            if sight.turn - self._waiting[1] < PATIENCE:
                return Press("space")
            # Those seen before may have gone, where that can be seen.
            unseen = self._met - sight.seen.keys()
            way = self._way(sight, chart, here, people | unseen, fire)
            if not way:
                return Failed("in the way")
        if at not in self._rounded:
            self._rounded.add(at)
            self._fewest = None
        self._take(way, people)
        self._waiting = None
        return None

    def _take(self, way: tuple[Square, ...], people: Set[Square]) -> None:
        self._route = way
        self._met |= people

    def _way(
        self, sight: Sight, chart: Chart, here: Square, blocked: Set[Square], fire: Set[Square] = frozenset()
    ) -> tuple[Square, ...]:
        """The cheapest way: a square beside a monster or ``wary`` counts ten
        steps, and one in a shot's reach what the shots there may take
        (fire.py)."""
        wary = self.wary | {
            chart.on_map(self._map_id, f.x + dx, f.y + dy)
            for f in sight.figures if f.hostile
            for dx, dy in AROUND
        }
        keys = sum(m.keys for m in sight.members)
        look_for = partial(find, chart, self._map_id, here, self.goals, craft=sight.craft, wary=wary, fire=fire,
                           keys=keys)
        route = look_for(blocked=blocked | self.off)
        doors = route.steps // DOOR if route else 0
        # No door more only because of the people.
        if doors and doors > look_for(blocked=self.off).steps // DOOR:
            return ()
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


def in_the_way(sight: Sight, goals: Set[Square]) -> Set[Square]:
    """The people in sight, and a moongate, which would throw the party far
    away. Out on the surface the game lets a party onto a horse."""
    people = {(f.x, f.y) for f in sight.figures if not (sight.place == "surface" and f.name == "horse")}
    gates = {at for at, name in sight.seen.items() if name == "moongate"}
    return people | (gates - goals)
