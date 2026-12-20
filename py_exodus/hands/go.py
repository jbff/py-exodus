"""Going somewhere: the next key on the way, until the party is there or
can't get there. It only reads the picture and the map in the head.
"""
from __future__ import annotations

from collections.abc import Collection, Set
from functools import partial
from typing import Any

from py_exodus.hands import below
from py_exodus.hands.answers import Answer, Do, Done, Failed, Press
from py_exodus.hands.chart import AROUND, BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.fire import under_fire
from py_exodus.hands.levels import Levels
from py_exodus.hands.route import DOOR, find

NO_HEADWAY = 30  # turns without getting closer, and it has failed

KEYS = dict(zip(BESIDE, ("up", "left", "right", "down")))


class Go:
    """One trip on foot or mounted, to the nearest of ``goals``. A goal just
    off a town's map is the way out of the town. It is to be asked only on a
    map, while ``waiting`` is "command"; it does not check either.

    It keeps the one route it chose, and takes a new one only when it is
    pushed off it or the way is blocked: a locked door, or someone on the
    next square. It takes any way around the people in sight, however long,
    and a way through them only when there is none: then it walks up to
    them, as they may move, and waits a turn with someone on the next
    square. Its headway is the one end to
    waiting. In a shot's reach it never waits: with no way around it fails
    "in the way". A moongate is a wall: it would throw the party far away.

    It unlocks a door only when no way without one is known, and the party
    has a key for each on its way. People in the way are no reason to spend
    one.

    ``goals`` may be changed on the way, for one that moves. With ``meet``
    (in a town) it waits at the goal for someone, as long as it may go
    without headway, and whoever asks sees them come. A shot's reach is a
    cost on the way, not a wall (fire.py). Whoever sends it may keep it
    ``off`` some squares, and make it ``wary`` of others; and name the
    ``prey`` it goes up to, whose shots are no cost on the way: no way goes
    round them.

    In a dungeon a goal is a square and a level (below.Goal), and the way
    out is a goal one level above the top. There the route is of places
    (square, level and facing), a key each; nobody stands in the way, so it
    never waits; and its headway is read on the dungeon's clock, which a
    fight does not move. It never lights a torch: it walks as well in the
    dark. A goal there that is another than the route led to is a new walk.
    A walk left for another order can be taken up where it was (``kept``,
    ``take_up``)."""

    def __init__(self, goals: Collection[Square], map_id: int, *, meet: bool = False) -> None:
        self.goals = goals
        self.meet = meet
        self.off: Set[Square] = frozenset()  # squares never to step on
        self.wary: Set[Square] = frozenset()  # squares a step counts ten on
        self.prey: Set[Square] = frozenset()  # where the monsters it goes up to stand
        self._map_id = map_id
        self._route: tuple[Square, ...] = ()  # the squares still to walk
        self._fewest: int | None = None  # steps left, the fewest so far
        self._since = 0  # the turn of the last headway

    def step(self, sight: Sight, chart: Chart) -> Answer | Do:
        """The next key, or the command that unlocks a door."""
        if chart.levels.holds(self._map_id):
            return self._descend(sight, chart.levels)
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

        people = in_the_way(sight)
        gates = moongates(sight, goals)
        if here in self._route:
            self._route = self._route[self._route.index(here) + 1 :]
        fire = under_fire(sight, chart, self.prey)
        # The route chosen is kept. A new one only with no route yet, when
        # pushed off it, or blocked: a locked door (is there still no other
        # way, and a key?) or someone on the next square.
        off_or_locked = not self._key(chart, here) or chart.locked(self._map_id, *self._route[0])
        if off_or_locked or self._route[0] in people:
            self._route = self._way(sight, chart, here, gates, people, fire)
            if not self._route:
                return Failed("no way")
        if self._route[0] in people and here in fire:  # never a wait in a shot's reach
            return Failed("in the way")
        if not self._headway(sight.turn):
            return Failed("no headway")
        if self._route[0] in people:  # no way around at all
            return Press("space")
        key = self._key(chart, here)
        if chart.locked(self._map_id, *self._route[0]):
            owner = next(i for i, m in enumerate(sight.members, 1) if m.keys)
            return Do("u", (("unlock:member", str(owner)), ("unlock:direction", key)))
        return Press(key)

    def _descend(self, sight: Sight, levels: Levels) -> Answer:
        """The next key below ground. The route is kept while the party is
        on it, or has not moved (a fight): it is taken anew when its next
        key is not one the game would take, by what is known now. A route
        that ends on no goal was to another: this is a new walk, with its
        own headway."""
        if sight.map_id != self._map_id:
            # The last key was K on the way out, and it took the party out.
            out = len(self._route) == 1 and self._route[0][2] == below.ABOVE
            return Done() if out else Failed("elsewhere")
        here = sight.x, sight.y, sight.level, sight.facing
        if here[:3] in self.goals:
            return Done()
        if self._route and self._route[-1][:3] not in self.goals:
            self._route, self._fewest = (), None
        if here in self._route:
            self._route = self._route[self._route.index(here) + 1 :]
        if not below.key(levels, self._map_id, here, self._route[0] if self._route else None):
            found = below.find(levels, self._map_id, here, self.goals, sight.members)
            if not found:
                return Failed("no way")
            self._route = found.squares
        if not self._headway(sight.clock):
            return Failed("no headway")
        return Press(below.key(levels, self._map_id, here, self._route[0]))

    def kept(self, clock: int) -> dict[str, Any]:
        """The walk below ground as plain data: its route, and its headway
        as the turns since it last got closer, the key it presses now
        counted: a key is a turn there."""
        waited = clock - self._since + 1
        return {"route": [list(to) for to in self._route], "fewest": self._fewest, "waited": waited}

    def take_up(self, kept: dict[str, Any], sight: Sight, levels: Levels) -> None:
        """Go on with a walk that was left (``kept``), if the party stands
        on its route still, or before its next key."""
        route = tuple((x, y, z, facing) for x, y, z, facing in kept["route"])
        here = sight.x, sight.y, sight.level, sight.facing
        if route and (here in route or below.key(levels, self._map_id, here, route[0])):
            self._route, self._fewest, self._since = route, kept["fewest"], sight.clock - kept["waited"]

    def _meet(self, turn: int) -> Press | Failed:
        self._route = ()
        return Press("space") if self._headway(turn) else Failed("not there")

    def _way(
        self, sight: Sight, chart: Chart, here: Square, blocked: Set[Square], people: Set[Square],
        fire: Set[Square],
    ) -> tuple[Square, ...]:
        """The cheapest way around ``people``, if there is any; else the
        cheapest through them, to wait for them. A square beside a monster
        or ``wary`` counts ten steps, one in a shot's reach what the shots
        there may take (fire.py). People are no reason for a door more."""
        wary = self.wary | {
            chart.on_map(self._map_id, f.x + dx, f.y + dy)
            for f in sight.figures if f.hostile
            for dx, dy in AROUND
        }
        keys = sum(m.keys for m in sight.members)
        look_for = partial(
            find, chart, self._map_id, here, self.goals, craft=sight.craft, wary=wary, fire=fire, keys=keys
        )
        through = look_for(blocked=blocked | self.off)
        around = look_for(blocked=blocked | people | self.off)
        if around and through and around.steps // DOOR > through.steps // DOOR:
            around = None
        route = around or through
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


def in_the_way(sight: Sight) -> Set[Square]:
    """The people in sight. Out on the surface the game lets a party onto a
    horse."""
    return {(f.x, f.y) for f in sight.figures if not (sight.place == "surface" and f.name == "horse")}


def moongates(sight: Sight, goals: Set[Square]) -> Set[Square]:
    """The moongates in sight that are not goals: they would throw the party far away."""
    return {at for at, name in sight.seen.items() if name == "moongate"} - goals
