"""What a trip may cost the party (``View.trips``), and how long its way
below ground is (``View.below``): for the planner, from the map and the
levels in the head and the hands' own way over them. The planner weighs
it; the hands walk as they did.

Every trip that starts on Sosaria first walks there, or to its way in: the
shots on the hands' way, for the living as they are (fire.toll, by the
risk rule). Each square of the way is judged as fire.py says, by the
shooters in sight and, past them, by the map's water behind a forest. The
walk is priced only when some square in sight is under fire, of either
kind: with none, it costs nothing, wherever it goes. A walk from a town is
not priced until the party is out.

Below ground, a trip is the walk to a spot inside a dungeon (a rod, a fountain), or a
visit through a dungeon's door on Sosaria to all that its job walks to (a
raid: the chests down to the way's depth, by ways that keep to it). It starts where the party
stands, if that is in the dungeon, and else where it comes in: at the foot
of the ladder out, with the dungeon as a new visit finds it. Its toll is
the risk rule's (entities/risk.py), for the traps and gremlins on the
cheapest way to each of its goals, as the route counts it (hands/below.py).

A trip none of whose goals the party knows a way to costs no end of gold:
it is no way there. A visit the party is in the middle of, with nothing
left to walk to, is the walk out: it costs what lies on the hands' way
out from where the party stands, as ``leave`` would. A trip into a dungeon
whose way in is not known yet costs nothing: nothing is known against it;
but a raid goes to chests the party knows, and there it knows none: no way.

A visit to explore a dungeon packs a gem for each of its levels whose plan
is not known (``unmapped``), and the food that the gremlins it knows on its
way will take (``robbed``).

A trip to look a region of Sosaria over (the Book's ``unseen`` and
``unseen_sea``) goes to its frontier (hands/look_round.py), on foot or by
ship: no way there when it has none, or the hands know no way to any.

A trip to a moongate's site, to see where it leads, is no way there either
when the hands know none, or none of its gates can be told in time from
one to a site the party knows (hands/gates.news).

Nor is it a way there when the hands know none over Sosaria to the door
of the town or dungeon: by land, with a ship the party knows of, or by the moongates
(hands/gates.way). To a place it would go to by gate, the walk over Sosaria
is as long as that way takes, the waits for the gates with it (``over``), in
the place of the distance and the table's charge for the sea. It begins at
the gate of the town or dungeon the party is in: the moons stand still there.

The length below ground is what that same way counts for on the hands' route, one way:
a turn a key, and what a strange wind adds; not what its traps and
gremlins add, which have their toll. The fights it may expect come to it:
the game's odds of one for each turn on an empty square of that level, times
the hit points such a fight takes (the cost table's), at the steps a hit
point counts for on every route. So a rod near the top beats one in the
depths as many keys away. It is the planner's walk below
ground, in the place of a guess by the level.

A raid is as long as the hands' walk through the dungeon it goes to: from its
door to each chest the party knows a way to, down to the raid's depth, the
nearest next, and out (``haul``).
"""

from __future__ import annotations

import math
from functools import partial
from itertools import pairwise
from typing import NamedTuple

from py_exodus.entities import risk
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.entities.upkeep import rations_eaten
from py_exodus.hands import below, castle_jobs, gates, look_round, route, sea
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.dungeon_jobs import VISITS
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import toll, under_fire
from py_exodus.hands.levels import DANGERS, Levels
from py_exodus.hands.order import Order
from py_exodus.hands.route import Route
from py_exodus.player.orders import word
from py_exodus.quest import costs
from py_exodus.quest.book import GROUND, UNSTEPPED, Book
from py_exodus.quest.tree import Tree, Way
from py_exodus.quest.view import AMBROSIA, Spot
from py_exodus.world import moons
from py_exodus.world.dungeon import ENTRY_FACING, ENTRY_SQUARE, GREMLINS_TAKE, fight_odds
from py_exodus.world.map import DungeonTile
from py_exodus.world.shrine import SHRINE_STATS, shrine_stat

NO_WAY = math.inf
RAID = "raid"  # the visit that is for the chests (hands/dungeon_jobs.VISITS)
#: By level, from the top: the hit points a turn on an empty square takes in fights, on the average.
_FIGHTS = tuple(fight_odds(z) * hp for z, hp in enumerate(costs.load().fight_hp))


class Passage(NamedTuple):
    turns: int  # each a key, and what the route counts for the winds on it
    hurt: float  # the hit points its fights take from the party, on the average
    dangers: frozenset[below.Goal]  # the squares of traps and gremlins on it


class Crossed:
    """For each square with a way from ``start`` within the top ``depth``
    levels, what the cheapest way to it takes: its turns, its fights, and the
    squares of traps and gremlins on it. Looked for only as far as the squares
    asked for so far lie, and gone on with from there (as route.Ways)."""

    def __init__(self, levels: Levels, dungeon: int, start: below.Place, members: tuple[Member, ...], depth: int) -> None:
        self._levels, self._dungeon = levels, dungeon
        self._first: dict[below.Goal, below.Place] = {}  # each square as it is first come to
        self._cost: dict[below.Place, int] = {}  # with what a danger counts for on the route
        self._came: dict[below.Place, below.Place] = {}
        self._ways = {start: Passage(0, 0, frozenset())}  # by place: what the way to it takes, as far as it is asked for
        self._more = below.spread(levels, dungeon, start, members, depth)

    def get(self, square: below.Goal) -> Passage | None:
        """None: there is no way to it."""
        if square not in self._first:
            for cost, at, came in self._more:
                self._cost[at], self._came = cost, came
                if self._first.setdefault(at[:3], at) == at and at[:3] == square:
                    break
        at = self._first.get(square)
        return None if at is None else self._passage(at)

    def _passage(self, at: below.Place) -> Passage:
        """The way there, from its start: the places come to for good keep where they were come to from."""
        places = [at]
        while places[-1] not in self._ways:
            places.append(self._came[places[-1]])
        for one, to in pairwise(reversed(places)):
            turns, hurt, dangers = self._ways[one]
            x, y, z, _ = to
            tile = self._levels.tile(self._dungeon, z, x, y)
            new = tile in DANGERS and to[:3] != one[:3]
            turns += 1 if new else self._cost[to] - self._cost[one]
            # The fights a turn there brings; none on a square with something on it.
            hurt += _FIGHTS[z] * (tile == DungeonTile.NOTHING)
            self._ways[to] = Passage(turns, hurt, dangers | {to[:3]} if new else dangers)
        return self._ways[at]


class Trips:
    def __init__(self, chart: Chart, tree: Tree, book: Book | None = None) -> None:
        self._chart, self._tree = chart, tree
        self._book = book or Book()  # for the ships it knows of
        #: By dungeon and depth, from where the party comes in: what it was
        #: worked out for (the levels as known, and who walks), and what it gave.
        self._kept: dict[tuple[int, int], tuple[tuple, Crossed]] = {}
        #: By dungeon and depth, what a raid there was counted for, and its walk and chests.
        self._hauls: dict[tuple[int, int], tuple[tuple, tuple[int, int]]] = {}
        #: What the walks over Sosaria were found by, each by the squares
        #: walked to, and all those ways, as far as they are found.
        self._found_by: tuple = ()
        self._walks: dict[tuple, Route | None] = {}
        #: The searches those walks have begun, and what all of them hang on
        #: but where they start. The party moves on; the moongates stay.
        self._begun: gates.Begun = {}
        self._begun_round: gates.Begun = {}  # and those that go round the shunned squares
        self._begun_by: tuple = ()
        # Good for one look: the tolls asked for, and the ways from where
        # the party stands in a dungeon.
        self._sight: Sight | None = None
        self._tolls: dict[tuple[str, Spot | None], float] = {}
        self._here: dict[int, Crossed] = {}  # by depth
        self._shot: dict[tuple, int] = {}  # what the shots on each may cost
        self._lands: dict[Square, Square] | None = None  # Sosaria's (sea.lands)
        self._fire: frozenset | None = None  # the squares in sight a shot can reach
        self._fed: bool | None = None  # food for a step through a moongate
        self._out: tuple[Passage | None] | None = None  # the way out of Ambrosia, if there is one
        #: The frontier of Sosaria (look_round.py), by craft, and of each
        #: region by craft and spot: for the chart's changes it was worked out at.
        self._frontiers: tuple[int, dict] = (-1, {})
        self.closed: frozenset[Square] = frozenset()  # squares the hands take no way over (Hands.closed)
        self.shunned: frozenset[Square] = frozenset()  # and those they go round where there is a way (Hands.shunned)
        self._cut: tuple[tuple, bool] = ((), False)  # whether it is cut off from the hunting grounds (``on_isle``): what for, and the answer
        self._plan: tuple[tuple, bool] = ((), False)  # the Castle's: what it was asked for, and whether it is known

    def toll(self, sight: Sight, way: str, spot: Spot | None) -> float:
        """What ``way``'s trip to ``spot`` may cost the party in ``sight``."""
        self._look_from(sight)
        if (way, spot) not in self._tolls:
            self._tolls[way, spot] = self._toll(sight, self._tree.ways[way], spot)
        return self._tolls[way, spot]

    def _toll(self, sight: Sight, way: Way, spot: Spot | None) -> float:
        if spot is None:
            return 0
        if way.spot in look_round.CRAFTS:  # a region: its frontier is where the walk goes
            goals = self._goals(spot, way.spot)
            return NO_WAY if not goals or self._no_way(sight, goals) else self._shots(sight, goals)
        if way.does == "step_through":
            goals = ((spot.x, spot.y),)
            return NO_WAY if self._no_way(sight, goals) or not self._news(sight, goals[0], 0) else self._shots(sight, goals)
        if spot.map_id not in (SOSARIA, sight.map_id) and self._no_way(sight, self._chart.ways_in(spot.map_id)):
            return NO_WAY
        return self._shots(sight, self._goals(spot)) + self._below(sight, way, spot)

    def _shots(self, sight: Sight, goals: tuple[Square, ...]) -> int:
        """The walk over Sosaria to the nearest of ``goals``."""
        if sight.place != "surface" or sight.map_id != SOSARIA:
            return 0
        if goals not in self._shot:
            walk = self._walk(sight, goals) if self._under_fire(sight) else None
            none = NO_WAY if self.closed else 0
            self._shot[goals] = toll(sight, walk.turns(self._start(sight)), self._chart) if walk else none
        return self._shot[goals]

    def _under_fire(self, sight: Sight) -> frozenset[Square]:
        if self._fire is None:
            self._fire = under_fire(sight, self._chart)
        return self._fire

    def _goals(self, spot: Spot, kind: str | None = None) -> tuple[Square, ...]:
        """The spot's square of Sosaria, or its way in. For a region (one of
        the Book's two ``kind``s), its frontier in that kind's craft: worked
        out once for the chart as it is."""
        if spot.map_id != SOSARIA:
            return self._chart.ways_in(spot.map_id)
        if kind not in look_round.CRAFTS:
            return ((spot.x, spot.y),)
        if self._frontiers[0] != self._chart.changes:
            self._frontiers = self._chart.changes, {}
        kept, craft = self._frontiers[1], look_round.CRAFTS[kind]
        if craft not in kept:
            kept[craft] = look_round.frontier(self._chart, SOSARIA, craft)
        if (craft, spot) not in kept:
            within = look_round.region(spot, self._tree.region)
            kept[craft, spot] = tuple(sorted(look_round.of(kept[craft], self._chart, SOSARIA, within)))
        return kept[craft, spot]

    def _start(self, sight: Sight) -> Square | None:
        """Where a walk over Sosaria begins; None: not known."""
        at = (sight.x, sight.y) if sight.map_id == SOSARIA else next(iter(self._chart.ways_in(sight.map_id)), None)
        return at if at and self._chart.tile(SOSARIA, *at) else None

    def _walk(self, sight: Sight, goals: tuple[Square, ...]) -> Route | None:
        """The hands' way over Sosaria. It is looked for once while all it is
        found by is the same: for the whole of a visit to a town or a dungeon."""
        ships, sites = sea.ships(self._book, SOSARIA), gates.sites(self._book, SOSARIA)
        start, fire, said = self._start(sight), self._under_fire(sight), word(self._book)
        begun_by = said, sight.marks, fire, ships, self._chart.land(SOSARIA), self.closed, self.shunned
        found_by = start, sight.craft, sight.moons, sites, begun_by
        if found_by != self._found_by:
            from_gates = set(sites.values()) if begun_by == self._begun_by else ()
            self._begun, self._begun_round = (
                {terms: ways for terms, ways in begun.items() if terms[0] in from_gates} for begun in (self._begun, self._begun_round)
            )
            self._found_by, self._begun_by, self._walks = found_by, begun_by, {}
        if goals not in self._walks:
            over = partial(gates.way_over, sight, self._chart, start, set(goals), fire, ships, sites)
            round_ = over(self._begun_round, said, self.closed | self.shunned) if start and goals and self.shunned else None
            self._walks[goals] = round_ or (over(self._begun, said, self.closed) if start and goals else None)
        return self._walks[goals]

    def _by_land(self, start: Square, goals: tuple[Square, ...]) -> bool:
        if self._lands is None:
            self._lands = sea.lands(self._chart, SOSARIA)
        return start in self._lands and self._lands[start] in map(self._lands.get, goals)

    def _no_way(self, sight: Sight, goals: tuple[Square, ...]) -> bool:
        """The hands would find none over Sosaria. False: nothing is known of
        where the walk begins, or where to."""
        start = self._start(sight)
        return bool(start and goals) and (bool(self.closed) or not self._by_land(start, goals)) and self._walk(sight, goals) is None

    def on_isle(self, sight: Sight) -> bool:
        """No way by land or by the moongates to the hunting grounds, from
        where the party stands or the gate of the place it is in, but one by
        ship. A ship may be lost; a gate can't be. The first half hangs on the
        chart, the Book's spots and that place alone."""
        self._look_from(sight)
        asked = self._start(sight), self._chart.changes, self._book.changes
        if self._cut[0] != asked:
            start, sites = asked[0], gates.sites(self._book, SOSARIA)
            self._cut = asked, bool(start) and gates.cut_off(self._chart, sites, start, self._book.grounds())
        return self._cut[1] and self._walk(sight, tuple((s.x, s.y) for s in self._book.spots(GROUND))) is not None

    def known(self, sight: Sight) -> frozenset[str]:
        """What the party has done that only the map in the head tells, for
        the view's ``done``: ``castle_plan``, the machine and a way to each
        of its panels that is left (hands/castle_jobs.plan_known), worked
        out once for the chart as it is; ``shrines``, when the Book has
        which of Ambrosia's is which, and so what each does; and
        ``cure_shrine``, when it has those the cure is to come by."""
        asked = self._chart.changes, sight.marks, sight.keys
        if self._plan[0] != asked:
            self._plan = asked, castle_jobs.plan_known(self._chart, sight.marks, asked[2])
        sold = {shrine_stat(spot.x) for card in CARD_SLOTS for spot in self._book.spots(f"shrine:{card}")}
        cure = {stat for m in sight.living.values() for stat in m.cure}
        so = {"castle_plan": self._plan[1], "shrines": sold == set(SHRINE_STATS), "cure_shrine": cure <= sold}
        return frozenset(name for name, done in so.items() if done)

    def fed_for_gate(self, sight: Sight) -> bool:
        """Food for a step through a moongate and the way home after it
        (``_gate_turns``): every living member holds what its turns eat over
        the tree's starving line. Worked out when asked for, once a look."""
        self._look_from(sight)
        if self._fed is None:
            turns = self._gate_turns(sight)
            self._fed = turns is not None and all(
                m.food >= self._tree.starving + rations_eaten(turns) for m in sight.living.values()
            )
        return self._fed

    def _gate_turns(self, sight: Sight) -> int | None:
        """The turns till the party is home again if it steps through the
        gate in sight to somewhere new; with no such gate, through one of
        those the Book has as not stepped through (``unstepped``): the most
        of any it may set out for, the walk there and the wait too. Home is
        a site on a land where the Book has a grocer; with none known, the
        one stepped from (gates.turns_home). None: there is no such gate."""
        self._look_from(sight)
        sites = gates.sites(self._book, SOSARIA)
        if seen := gates.in_sight(sight, self._chart, sites, sea.ships(self._book, SOSARIA), word(self._book)):
            legs = [(sight.moons[0], seen)]
        else:
            number = {at: n for n, at in sites.items()}
            spots = [(s.x, s.y) for s in self._book.spots(UNSTEPPED)]
            walks = [(at, self._length(sight, (at,))) for at in spots]
            legs = [(number[at], self._news(sight, at, walk)) for at, walk in walks if walk is not None]
        grocers = {at for s in self._book.spots("grocer") for at in self._chart.ways_in(s.map_id)} if legs else set()
        homes = gates.home(self._chart, sites, grocers)
        return max(
            (turn + gates.turns_home(moons.phases(then)[1], homes or frozenset({site}), then)
             for site, news in legs for turn, then in news),
            default=None,
        )  # fmt: skip

    def _news(self, sight: Sight, site: Square, walk: int) -> frozenset[tuple[int, int]]:
        """``gates.news`` of a site the Book has, for a party ``walk`` turns away."""
        sites = gates.sites(self._book, SOSARIA)
        number = next(n for n, at in sites.items() if at == site)
        return gates.news(sites, number, sight.phase, walk)

    def _length(self, sight: Sight, goals: tuple[Square, ...]) -> int | None:
        """The turns of the hands' way over Sosaria (``_walk``), its waits
        for gates too. None: no way is known."""
        walk, sites = self._walk(sight, goals), gates.sites(self._book, SOSARIA)
        return gates.length(sites, self._start(sight), walk, sight.phase) if walk else None

    def over(self, sight: Sight, spot: Spot | None, kind: str | None = None) -> int | None:
        """The turns of the walk over Sosaria to ``spot`` (one of that
        ``kind``) or its way in, if the hands would take a moongate there;
        None: they would not."""
        self._look_from(sight)
        if spot is None or spot.map_id == sight.map_id != SOSARIA:
            return None
        start, goals = self._start(sight), self._goals(spot, kind)
        if not (start and goals) or self._by_land(start, goals):
            return None
        walk, sites = self._walk(sight, goals), gates.sites(self._book, SOSARIA)
        way = (start, *walk.squares) if walk else ()
        return self._length(sight, goals) if gates.taken(sites, way) else None

    def _below(self, sight: Sight, way: Way, spot: Spot) -> float:
        levels = self._chart.levels
        door = spot.map_id == SOSARIA and way.does in VISITS
        dungeon = self._chart.leads_to(spot.x, spot.y) if door else spot.map_id
        if dungeon is None or not levels.holds(dungeon):
            return 0
        if not self._inside(sight, dungeon) and self._no_way(sight, self._chart.ways_in(dungeon)):
            return NO_WAY
        depth = way.depth or Order.depth if door else Order.depth  # a visit keeps to its levels
        does, goals = (way.does, []) if door else (None, [(spot.x, spot.y, spot.z)])
        tiles = self._dangers(sight, dungeon, depth, does, goals)
        if tiles is None:
            return NO_WAY
        traps = [z for tile, z in tiles if tile == DungeonTile.PIT_TRAP]
        hps = [m.hp for m in sight.living.values()]
        return risk.crossing(hps, sight.members[0].disarm, traps, len(tiles) - len(traps), len(sight.members))

    @staticmethod
    def _inside(sight: Sight, dungeon: int) -> bool:
        return sight.place == "dungeon" and sight.map_id == dungeon

    def _dangers(
        self, sight: Sight, dungeon: int, depth: int, does: str | None, goals: list[below.Goal]
    ) -> list[tuple[DungeonTile, int]] | None:
        """The traps and gremlins, each with its level, on the hands' ways to
        all the goals of a visit that ``does`` that, or to ``goals``. None:
        no way to any is known; empty too where the way in is not known, but
        for a raid, which goes to chests the party has seen."""
        levels, inside = self._chart.levels, self._inside(sight, dungeon)
        levels = levels if inside else levels.anew()
        crossed = self._from_here if inside else self._from_the_door
        crossed = crossed(sight, levels, dungeon, depth)
        if crossed is None:
            return None if does == RAID else []
        goals = VISITS[does](levels, dungeon, depth, sight.members) if does else goals
        met = [way.dangers for way in map(crossed.get, goals) if way]
        if not met and does and inside:  # nothing left of the visit but the walk out, as the hands walk it
            out = below.find(levels, dungeon, self._place(sight), below.way_out(levels, dungeon), sight.members)
            met = [frozenset(at[:3] for at in out.squares)] if out else []
        if not met:
            return None
        tiles = [(levels.tile(dungeon, z, x, y), z) for x, y, z in frozenset().union(*met)]
        return [(tile, z) for tile, z in tiles if tile in DANGERS]

    def robbed(self, sight: Sight, does: str, spot: Spot | None, depth: int | None) -> int:
        """The food each of the living packs for the gremlins known on the
        ways of a visit that ``does`` that through the door ``spot``, a raid
        or an exploration; none for any other trip. They rob one member
        at a time, never of more than ``GREMLINS_TAKE``, and what is left is
        shared out, so what counts is what all the living carry."""
        dungeon = self._chart.leads_to(spot.x, spot.y) if spot and spot.map_id == SOSARIA else None
        if does not in VISITS or dungeon is None or not self._chart.levels.holds(dungeon) or not sight.living:
            return 0
        self._look_from(sight)
        tiles = self._dangers(sight, dungeon, depth or Order.depth, does, []) or []
        met = sum(tile == DungeonTile.GREMLINS for tile, _ in tiles)
        return math.ceil(met * GREMLINS_TAKE / len(sight.living))

    def unmapped(self, sight: Sight, spot: Spot | None, depth: int | None) -> int:
        """The gems a visit through the door ``spot`` on Sosaria wants: one
        for each level of its top ``depth`` (None: every level) whose plan
        the levels do not know. None for a spot that is no dungeon's door."""
        dungeon = self._chart.leads_to(spot.x, spot.y) if spot and spot.map_id == SOSARIA else None
        levels = self._chart.levels
        if dungeon is None or not levels.holds(dungeon):
            return 0
        return sum(not levels.plan_known(dungeon, z) for z in range(min(depth or Order.depth, Order.depth)))

    def haul(self, sight: Sight, does: str, spot: Spot | None, depth: int | None) -> tuple[int, int] | None:
        """The steps of a raid through the door ``spot`` on Sosaria, as the
        hands walk it (hands/dungeon_jobs) with the dungeon as a new visit
        finds it, and the chests it comes to. None: the job ``does`` is no
        raid, or the way in is not known."""
        if does != RAID:
            return None
        dungeon = self._chart.leads_to(spot.x, spot.y) if spot and spot.map_id == SOSARIA else None
        levels, depth = self._chart.levels, depth or Order.depth
        if dungeon is None or not levels.holds(dungeon) or not levels.way_out(dungeon) or not sight.members:
            return None
        counted = levels.changes_in[dungeon], self._walkers(sight)
        if self._hauls.get((dungeon, depth), (None,))[0] != counted:
            self._hauls[dungeon, depth] = counted, self._raid(sight, levels.anew(), dungeon, depth)
        return self._hauls[dungeon, depth][1]

    @staticmethod
    def _raid(sight: Sight, levels: Levels, dungeon: int, depth: int) -> tuple[int, int]:
        at: below.Place = (*ENTRY_SQUARE, 0, ENTRY_FACING.name.lower())
        left = set(VISITS[RAID](levels, dungeon, depth, sight.members))
        steps, known = 0, len(left)
        while way := below.find(levels, dungeon, at, left, sight.members, depth) if left else None:
            at, steps = way.squares[-1], steps + len(way.squares)
            left -= {square[:3] for square in way.squares}  # each it stands on
        out = below.find(levels, dungeon, at, below.way_out(levels, dungeon), sight.members)
        return steps + (len(out.squares) if out else 0), known - len(left)

    def below(self, sight: Sight, spot: Spot | None) -> int | None:
        """What ``way_below`` counts for, in steps: its turns and its fights."""
        way = self.way_below(sight, spot)
        return None if way is None else round(way[0] + way[1] * risk.STEPS_A_HIT_POINT)

    def way_below(self, sight: Sight, spot: Spot | None) -> tuple[int, float] | None:
        """The turns of the way to ``spot`` that are spent below ground, and
        the hit points its fights take, on the average: out
        of the dungeon the party is in, and into the spot's; or from the one
        to the other in one dungeon. From inside Ambrosia to a spot off it,
        the sail to its way out, in the place of the way out of a dungeon.
        None: neither is in a dungeon or on Ambrosia, or no such way is known."""
        if spot is None:
            return None
        self._look_from(sight)
        levels, inside = self._chart.levels, sight.place == "dungeon"
        into = levels.holds(spot.map_id)
        goal, ways = (spot.x, spot.y, spot.z), []
        if inside:
            here = spot.map_id == sight.map_id
            found = self._from_here(sight, levels, sight.map_id, Order.depth)
            goals = (goal,) if here else below.way_out(levels, sight.map_id)
            ways.append(min(filter(None, map(found.get, goals)), key=lambda p: p.turns + p.hurt, default=None))
            into = into and not here
        elif sight.map_id == AMBROSIA != spot.map_id:
            ways.append(self._sail(sight))
        if into:
            found = self._from_the_door(sight, levels.anew(), spot.map_id, Order.depth)
            ways.append(found.get(goal) if found else None)
        return None if not ways or None in ways else (sum(p.turns for p in ways), sum(p.hurt for p in ways))

    def _sail(self, sight: Sight) -> Passage | None:
        """The hands' way from where the party is on Ambrosia to its way out: found once a look."""
        if self._out is None:
            ships, exits = sea.ships(self._book, AMBROSIA), self._chart.exits(AMBROSIA)
            way = route.find(self._chart, AMBROSIA, (sight.x, sight.y), exits, craft=sight.craft, ships=ships)
            self._out = (Passage(way.steps, 0, frozenset()) if way else None,)
        return self._out[0]

    def _look_from(self, sight: Sight) -> None:
        if sight is not self._sight:
            self._sight, self._tolls, self._here, self._fire = sight, {}, {}, None
            self._shot, self._lands, self._fed, self._out = {}, None, None, None

    def _from_here(self, sight: Sight, levels: Levels, dungeon: int, depth: int) -> Crossed:
        if depth not in self._here:
            self._here[depth] = Crossed(levels, dungeon, self._place(sight), sight.members, depth)
        return self._here[depth]

    @staticmethod
    def _place(sight: Sight) -> below.Place:
        return sight.x, sight.y, sight.level, sight.facing

    @staticmethod
    def _walkers(sight: Sight) -> tuple[int, int, int]:
        """All a step's cost asks of the party (levels.step_cost)."""
        return sum(m.alive for m in sight.members), len(sight.members), sight.members[0].disarm

    def _from_the_door(self, sight: Sight, levels: Levels, dungeon: int, depth: int) -> Crossed | None:
        """None: the way in is not known."""
        if not levels.way_out(dungeon) or not sight.members:
            return None
        walkers = self._walkers(sight)
        if self._kept.get((dungeon, depth), (None,))[0] != (levels.changes, walkers):
            start = (*ENTRY_SQUARE, 0, ENTRY_FACING.name.lower())
            crossed = Crossed(levels, dungeon, start, sight.members, depth)
            self._kept[dungeon, depth] = (levels.changes, walkers), crossed
        return self._kept[dungeon, depth][1]
