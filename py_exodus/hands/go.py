"""Going somewhere: the next key on the way, until the party is there or
can't get there. It only reads the picture and the map in the head.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping, Set
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands import below, gates, sea
from py_exodus.hands.answers import Answer, Do, Done, Failed, Press
from py_exodus.hands.chart import AROUND, BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.fire import under_fire, unseen_reach
from py_exodus.hands.levels import Levels
from py_exodus.hands.route import CHANGES, DOOR, Route, Step, find, price, yells
from py_exodus.world import moons
from py_exodus.world.map import DungeonMap
from py_exodus.world.shots import CANNON_RANGE

NO_HEADWAY = 30  # turns without getting closer, and it has failed

KEYS = dict(zip(BESIDE, ("up", "left", "right", "down")))
#: The key that sails in a heading, as ``Sight.wind`` names it.
_SAILS = {"north": "up", "west": "left", "east": "right", "south": "down"}
_YELL = "y"


@dataclass
class Stood:
    """Who stands on the squares a walk is kept ``off``, as last seen. It is
    the errand's, on one map: it outlives a change of walk, or two walks could
    take turns for ever, each sent back to where the other had seen him."""

    there: set[Square] = field(default_factory=set)  # someone stands there: a wall, in sight or not
    gone_to_see: set[Square] = field(default_factory=set)  # with no other way, whether they still do: once
    #: By a town's person, the squares they stood on when that shut the way.
    #: One who has shut two follows the party, and is on either again as soon
    #: as it turns to it: both are walls, whether they stand there now or not.
    shut: dict[int, set[Square]] = field(default_factory=dict)

    def look(self, sight: Sight, off: Set[Square]) -> None:
        """A square is forgotten once it has been in sight without anybody."""
        people = in_the_way(sight)
        empty = sight.seen.keys() - people
        self.there = self.there - empty | off & people
        self.gone_to_see -= empty

    def shuts(self, sight: Sight, at: Square) -> None:
        """Whoever stands on ``at`` has turned the party back."""
        for figure in sight.figures:
            if (figure.x, figure.y) == at and figure.who >= 0:
                self.shut.setdefault(figure.who, set()).add(at)

    def walls(self, sight: Sight) -> set[Square]:
        """Those that are walls now. Of one in sight who doesn't follow ``off`` says it."""
        return self.there - sight.seen.keys() | self._followed()

    def unsure(self, sight: Sight) -> set[Square]:
        """Of the walls, those it may go to see."""
        return self.there - sight.seen.keys() - self.gone_to_see - self._followed()

    def _followed(self) -> set[Square]:
        return set().union(*(at for at in self.shut.values() if len(at) > 1))


class Go:
    """One trip, by land or by ship, to the nearest of ``goals``. A goal just
    off a town's map is the way out of the town. It is to be asked only on a
    map, while ``waiting`` is "command"; it does not check either.

    It keeps the one route it chose, and takes a new one only when it is
    pushed off it, when the way is blocked (a locked door, or someone on the
    next square), or when a shooter in sight can now reach it; what the map
    says of unseen ones was known when it chose. Under fire it prices the
    ways again, by the rule it chose the route by, and changes only to one
    cheaper than what is left of its own: so it does not swing between two as
    good as each other. That is a new walk, with its own headway. A way back
    over a square where it changed so before is none: the shooter follows, and
    would make each of two ways the dearer in turn, for ever.

    It takes any way around the people in sight, however long, and a way
    through them only when there is none: then it walks up to them, as they
    may move, and waits a turn with someone on the next square. Its headway
    is the one end to waiting. In a shot's reach it never waits: with no way
    around it attacks a monster there, on Sosaria by land, and else fails "in the way". A moongate is a wall: it would throw the
    party far away.

    It unlocks a door only when no way without one is known, and the party
    has a key for each on its way. People in the way are no reason to spend
    one.

    It goes by land if any way by land is known. Only with none does it take
    the moongates of ``sites`` (gates.py) or a ship, whichever is cheaper, the
    waits for the gates counted. Of a site known only by its number it learns
    the square as it lands there, and takes the way anew from it. It waits on
    the gate's site, or beside it while a wrong moon may open there; the moons
    end that wait, so its turns do not count against its headway. It waits
    out of every shot's reach if there is time to go there and back: a step
    away from the reach, or before it, till the gate is due. Else it waits
    where it is: the gate is the one way there, and to give up would only
    bring it back.

    The ship is one of ``ships``, or the one it is aboard; then it lands where
    the whole way left is cheapest. Its route says where to go aboard and
    where to leave the ship; it takes a new one when the ship it goes to is
    gone. A voyage is priced again too when its next square is one by the whirlpool.
    That drifts about, so where it is now says nothing of the squares further
    on; the ship sails round it where it can, unless it is the goal. When the wind is against its next step it
    takes another way as short, or in a shot's reach any other but by a
    pirate; with none, or in a calm, it waits for the wind, which always turns: those turns do not
    count against its headway. In a calm nothing else can be done with the
    turn, so it fires at a monster its cannon can reach; and so it does
    aboard when someone stands on its next square and there is no way round. Past the Great Earth
    Serpent a yell takes the ship, wind or none, while someone living has the
    Mark of the Snake, and once the ``word`` has been heard (route.yells).

    With no way at all but over water it has no ship for, it wins one from a
    pirate of ``pirates`` (sea.by_pirate): it walks up to it as to any prey,
    attacks it, and goes aboard what is left. It takes the way anew as the
    pirate moves. When the one it went to is gone, the next is a new walk.

    ``goals`` may be changed on the way, for one that moves. With the way to
    one blocked, the way to another that was a goal all along is a new walk;
    but one back to a goal it has gone to before gives no headway (``_take``). With ``meet``
    (in a town) it waits at the goal for someone, as long as it may go
    without headway, and whoever asks sees them come. A shot's reach is a
    cost on the way, not a wall (fire.py). Whoever sends it may keep it
    ``off`` some squares (someone who stood on one is taken to stand there,
    out of sight, till the square is seen without them; with no other way
    it goes to see once, ``Stood``), and make it ``wary`` of others; and name the
    ``prey`` it goes up to, whose shots are no cost on the way: no way goes
    round them.

    In a dungeon a goal is a square and a level (below.Goal), and the way
    out is a goal one level above the top. There the route is of places
    (square, level and facing), a key each; nobody stands in the way, so it
    never waits; and a fight takes nothing from its headway: no turn counts
    in one. It never lights a torch: it walks as well in the
    dark. A goal there that is another than the route led to is a new walk."""

    def __init__(self, goals: Collection[Square], map_id: int, *, meet: bool = False) -> None:
        self.goals = goals
        self.meet = meet
        self.off: Set[Square] = frozenset()  # squares never to step on
        self.wary: Set[Square] = frozenset()  # squares a step counts route._WARY on
        self.prey: Set[Square] = frozenset()  # where the monsters it goes up to stand
        self.stood = Stood()  # who stood on squares of ``off``; the errand's
        self.ships: Set[Square] = frozenset()  # where an empty ship lies, as far as is known
        self.pirates: Set[Square] = frozenset()  # where one is that a ship may be won from
        self.sites: gates.Sites = {}  # the moongates' sites it knows of
        self.word = ""  # what is yelled past the serpent, once heard
        self.depth = DungeonMap.levels  # in a dungeon: the levels it keeps to, from the top
        self._map_id = map_id
        self._yells: Mapping[Square, Square] = {}  # where a yell carries the party, if one of the living can
        self._route: tuple[Step, ...] = ()  # the squares still to go, and where to press B and X
        self._were: Set[Square] = frozenset()  # the goals when it last took a way
        #: The ways it has taken: each its end, its quarry, and the last square that shut one.
        self._ways: list[tuple[Step, Set[Square], Step | None]] = []
        self._turned: set[Square] = set()  # where it left its way for a cheaper one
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
        if not {gates.unseen(n) for n in self.sites}.isdisjoint(self._route):  # its square is known by now
            self._route, self._fewest = (), None
        if self._taken_away(sight, chart, here):
            return Done()
        if sight.map_id != self._map_id:
            return Failed("elsewhere")
        if here in goals:
            return self._meet(sight.turn) if self.meet else Done()

        people = in_the_way(sight)
        self.stood.look(sight, self.off)
        if here in self._route:
            self._route = self._route[self._route.index(here) + 1 :]
        if self._route and self._route[0] in CHANGES.values() and self._route[0] != CHANGES.get(sight.craft):
            self._route = self._route[1:]  # it is in the other craft now
        aboard = sight.craft == Transport.SHIP
        quarry = self._quarry()
        fire, dear = under_fire(sight, chart, self.prey | quarry), whirlpool(sight, chart, goals) if aboard else frozenset()
        terms = {"craft": sight.craft, "wary": self._wary(sight, chart), "fire": fire, "dear": dear, "ships": self.ships,
                 "marks": sight.marks}  # fmt: skip
        self._yells = yells(chart, self._map_id, sight.marks, self.word)
        phase = moons.celestial(*sight.moons)
        opened = moongates(sight, goals)
        way = partial(self._way, sight, chart, here, opened, people, terms)

        def cost(squares: tuple[Step, ...]) -> float:
            toll = price(chart, self._map_id, squares, **terms, pirates=self.pirates)
            return toll + gates.wait(self.sites, (here, *squares), phase)

        shots = fire - unseen_reach(chart, sight.map_id)  # a shooter's in sight: the map's own were priced when the way was chosen
        # The route chosen is kept. A new one only with no route yet, when
        # pushed off it, or blocked: a locked door (is there still no other
        # way, and a key?), someone on the next square, a moongate that has
        # opened there, or the ship it goes to gone; or, with a shot's reach
        # on it or the whirlpool at the next square, for one that is cheaper now.
        if self._route and self._route[0] in self.off & people:
            self.stood.shuts(sight, self._route[0])
        off = not self._key(chart, here) or self._locked(chart) or self._ship_gone(here)
        if off or self._route[0] in people or self._route[0] in opened and not self._hop(here):
            found = way()
            if not found:
                return Failed("no way")
            next_ = self._route[0] if self._route else None
            shut = next_ if next_ in people | opened or next_ and self._locked(chart) else None
            self._take(found, quarry, goals, shut=shut)
        elif self._route[0] in dear or not shots.isdisjoint(self._route):
            found = way()
            back = self._route[0] not in dear and not self._turned.isdisjoint(found.squares if found else ())
            if found and not back and found.steps < cost(self._route):
                self._turned.add(here)
                self._take(found, quarry, goals, cheaper=True)
        early = partial(gates.early, self.sites, (here, *self._route), phase)
        out = self._out(sight, chart, here, fire, people) if here in fire and early() else ()
        if out and early(len(out)):  # there is time to go there and back
            self._since += 1
            self._route = (*out, *self._route)
            return Press(self._key(chart, here))
        if here not in fire and self._route[0] in fire and early():
            self._since += 1
            return Press("space")
        hop = self._hop(here)
        stand = hop and gates.may_stand(self.sites, hop, phase)
        if hop and (hop[0] == here or not stand):  # on the gate's site; or beside it, and not to step on yet
            self._since += 1  # the moons' turns are not the party's
            return Press("space" if stand or hop[0] != here else self._aside(chart, here, people | self.off | self.stood.walls(sight)))
        if self._windbound(sight, chart, here) and sight.wind:
            found = way(shut={self._route[0]})
            if found and (found.steps <= cost(self._route) or here in fire):
                self._route = found.squares
        prey = self._quarry()
        if here in fire and self._map_id == SOSARIA and not aboard:  # a monster in the only lane, where it can't wait
            prey |= {(f.x, f.y) for f in sight.figures if f.hostile}
        if self._route[0] in prey and self._route[0] in people:
            return Do("a", (("attack:direction", self._key(chart, here)),))
        if self._route[0] in people and here in fire:  # never a wait in a shot's reach
            return Failed("in the way")
        if self._windbound(sight, chart, here):  # the wind's turns are not the party's
            self._since += 1
            shot = "" if sight.wind else in_line(sight)
            return Do("f", (("fire:direction", shot),)) if shot else Press("space")
        if not self._headway(sight.turn):
            return Failed("no headway")
        if self._route[0] in people:  # no way around at all: aboard, a monster in reach is fired at
            shot = in_line(sight) if aboard else ""
            return Do("f", (("fire:direction", shot),)) if shot else Press("space")
        key = self._key(chart, here)
        if self._locked(chart):
            owner = next(i for i, m in enumerate(sight.members, 1) if m.keys)
            return Do("u", (("unlock:member", str(owner)), ("unlock:direction", key)))
        if key == _YELL:
            bearer = next(i for i, m in sight.living.items() if "snake" in m.marks)
            return Do(key, (("yell:member", str(bearer)), ("yell:word", self.word)))
        return Press(key)

    def _descend(self, sight: Sight, levels: Levels) -> Answer:
        """The next key below ground. The route is kept while the party is
        on it, or has not moved (a fight): it is taken anew when its next
        key is not one the game would take, by what is known now. A route
        that ends on no goal was to another: this is a new walk, with its
        own headway. So whoever sends it must hold a goal steady until the
        party stands on it, as every job below ground does: goals that
        changed at every step would never run out of headway."""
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
        if not below.key(levels, self._map_id, here, self._route[0] if self._route else None, self.depth):
            found = below.find(levels, self._map_id, here, self.goals, sight.members, self.depth)
            if not found:
                return Failed("no way")
            self._route = found.squares
        if not self._headway(sight.turn):
            return Failed("no headway")
        return Press(below.key(levels, self._map_id, here, self._route[0], self.depth))

    def _meet(self, turn: int) -> Press | Failed:
        self._route = ()
        return Press("space") if self._headway(turn) else Failed("not there")

    def _way(
        self, sight: Sight, chart: Chart, here: Square, blocked: Set[Square], people: Set[Square],
        terms: dict[str, Any], shut: Set[Square] = frozenset(), to_see: Set[Square] = frozenset(),
    ) -> Route | None:  # fmt: skip
        """The cheapest way by land, if there is any; else, and from aboard,
        the cheapest by ship or gate (gates.way); else by a pirate's ship.
        Any goes around ``people`` if it can; else through them, to wait for them. A square beside a monster
        or ``wary`` counts ``route._WARY`` steps, one in a shot's reach what the shots
        there may take (fire.py). People are no reason for a door more. No
        way is over a ``blocked`` square, unless it is to it, nor over ``off``.
        ``shut``: round a head wind, not by those squares, nor by a pirate.
        ``to_see``: by those where someone stood, to see whether they still do."""
        keys = sum(m.keys for m in sight.members)
        look_for = partial(find, chart, self._map_id, keys=keys, word=self.word)

        stood = self.stood.walls(sight) - to_see

        def look(
            start: Square, goals: Set[Square], off: Set[Square], ships: Set[Square] | None, craft: str = sight.craft
        ) -> Route | None:
            walls, how = blocked - goals | self.off | stood | shut | off, {**terms, "ships": ships, "craft": craft}
            through = look_for(start, goals, blocked=walls, **how)
            around = look_for(start, goals, blocked=walls | people, **how) if through and people else through
            if around and around.steps // DOOR > through.steps // DOOR:
                around = None
            return around or through

        goals = frozenset(chart.on_map(self._map_id, *goal) for goal in self.goals)
        found = gates.way(
            chart, look, here, goals, aboard=sight.craft == Transport.SHIP, ships=self.ships,
            table=self.sites, phase=moons.celestial(*sight.moons),
        )  # fmt: skip
        if found or shut:  # a way round a head wind is never by a pirate: the wind turns long before
            return found
        found = sea.by_pirate(chart, self._map_id, look, here, goals, ships=self.ships, pirates=self.pirates, keys=keys)
        unsure = self.stood.unsure(sight) - to_see
        if not found and unsure:
            found = self._way(sight, chart, here, blocked, people, terms, to_see=unsure)
            if found:
                passed = unsure.intersection(found.squares)
                self.stood.there -= passed
                self.stood.gone_to_see |= passed
        return found

    def _wary(self, sight: Sight, chart: Chart) -> Set[Square]:
        """``wary``, and every square beside a monster."""
        return self.wary | {
            chart.on_map(self._map_id, f.x + dx, f.y + dy)
            for f in sight.figures if f.hostile
            for dx, dy in AROUND
        }

    def _take(self, found: Route, quarry: Set[Square], goals: Set[Square], *, cheaper: bool = False, shut: Step | None = None) -> None:
        """The route from now on. It is a new walk, with its own headway, when
        it is a cheaper one, goes to another that was a goal all along, to
        another pirate than ``quarry``, or round the square that ``shut`` the
        way: but not when it goes back to a way it had left (the same end,
        pirate and shut square), or two ways could take turns for ever."""
        self._route = found.squares
        round_ = shut is not None and shut not in self._route  # else it waits for them
        shut = shut if round_ else self._ways[-1][2] if self._ways else None
        end, prey, _ = way = self._route[-1], self._quarry(), shut
        another = end in self._were and all(end != was for was, *_ in self._ways)
        back = way in self._ways[:-1] and way != self._ways[-1]
        if not back and (cheaper or another or round_ and way not in self._ways or not _a_step_apart(quarry, prey)):
            self._fewest = None
        if not self._ways or way != self._ways[-1]:
            self._ways.append(way)
        self._were = goals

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

    def _locked(self, chart: Chart) -> bool:
        """A locked door is next."""
        return not isinstance(self._route[0], str) and chart.locked(self._map_id, *self._route[0])

    def _ship_gone(self, here: Square) -> bool:
        """No ship lies any more, nor a pirate, where the route goes aboard one."""
        return any(key == "b" and at not in self.ships | self.pirates for at, key in zip((here, *self._route), self._route))

    def _quarry(self) -> Set[Square]:
        """Where the pirate is, or was, that the route goes up to, if to any."""
        boards = {at for at, key in zip(self._route, self._route[1:]) if key == "b"} if self.pirates else set()
        return boards - self.ships

    def _windbound(self, sight: Sight, chart: Chart, here: Square) -> bool:
        """The wind does not let the party sail the next step: in a calm, none."""
        key = self._key(chart, here)
        if sight.craft != Transport.SHIP or key not in KEYS.values():
            return False
        return sight.wind is None or _SAILS[sight.wind] == key

    def _out(
        self, sight: Sight, chart: Chart, here: Square, fire: Set[Square], people: Set[Square]
    ) -> tuple[Step, ...]:
        """The way to the nearest square in sight that no shot reaches, to
        wait there for a gate; empty: there is none."""
        shut = people | self.off | self.stood.walls(sight) | set(self.sites.values())
        safe = {at for at in sight.seen if at not in fire | shut and chart.open_to(self._map_id, *at, Transport.FOOT)}
        found = find(chart, self._map_id, here, safe, craft=sight.craft, blocked=shut, fire=fire) if safe else None
        return found.squares if found else ()

    def _hop(self, here: Square) -> gates.Hop | None:
        """The gate the route takes, if the party is on its site or next to it."""
        return gates.taken(self.sites, (here, *self._route[:2]))

    def _aside(self, chart: Chart, here: Square, shut: Set[Square]) -> str:
        """The key off the gate's site; or with nowhere to step, the wait."""
        for (dx, dy), key in KEYS.items():
            to = chart.on_map(self._map_id, here[0] + dx, here[1] + dy)
            if to not in shut and chart.open_to(self._map_id, *to, Transport.FOOT):
                self._route = (to, here, *self._route)
                return key
        return "space"

    def _key(self, chart: Chart, here: Square) -> str:
        """The next key of the route: onto its next square, or B or X where
        that is due, or the yell, or the wait on a gate's site; empty if the square isn't
        beside the party."""
        if gates.taken(self.sites, (here, *self._route[:1])):
            return "space"
        if self._route and self._route[0] in CHANGES.values():
            return self._route[0]
        if self._route and self._yells.get(here) == self._route[0]:
            return _YELL
        for (dx, dy), key in KEYS.items():
            if self._route and chart.on_map(self._map_id, here[0] + dx, here[1] + dy) == self._route[0]:
                return key
        return ""


def in_the_way(sight: Sight) -> Set[Square]:
    """The people in sight. Out on the surface the game lets a party onto a
    horse, an empty ship and a whirlpool."""
    open_to_it = ("horse", "frigate", "whirlpool") if sight.place == "surface" else ()
    return {(f.x, f.y) for f in sight.figures if f.name not in open_to_it}


def in_line(sight: Sight) -> str:
    """The key of the heading in which a cannon's shot would meet the nearest
    monster; empty if in none."""
    at = {(f.x - sight.x, f.y - sight.y) for f in sight.figures if f.hostile}
    return next((KEYS[dx, dy] for n in range(1, CANNON_RANGE + 1) for dx, dy in KEYS if (dx * n, dy * n) in at), "")


def moongates(sight: Sight, goals: Set[Square]) -> Set[Square]:
    """The moongates in sight that are not goals: they would throw the party far away."""
    return {at for at, name in sight.seen.items() if name == "moongate"} - goals


def whirlpool(sight: Sight, chart: Chart, goals: Set[Square]) -> Set[Square]:
    """The whirlpool in sight and the squares round it, which it may drift
    onto; none when it is a goal itself."""
    at = {(f.x, f.y) for f in sight.figures if f.name == "whirlpool"} - goals
    return {chart.on_map(sight.map_id, x + dx, y + dy) for x, y in at for dx, dy in AROUND}


def _a_step_apart(one: Set[Square], other: Set[Square]) -> bool:
    """Whether both are the same pirate, a turn later; or no pirate at all."""
    pairs = [(a, b) for a in one for b in other]
    return not one | other or any(max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 1 for a, b in pairs)
