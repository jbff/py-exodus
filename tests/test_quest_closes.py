"""Knowledge closes on the quest tree (the clue survey's 10.10): a party that
knows nothing can come to know all the quest asks for, by the ways to learn
that the tree opens to it, in some order. Nothing here is played: the tree,
the Book, the pen and the map in the head are the real ones, and only the
walking is on paper. What a way teaches is what its job comes to: whoever it
talks to, by the game's own maps, says their own line."""
import ast
from collections import defaultdict
from functools import cache, cached_property
from itertools import product
from pathlib import Path

import pytest

import py_exodus.hands
from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import MARK_LEVEL, SIZE, SOSARIA, Transport
from py_exodus.entities.party import Party
from py_exodus.hands import below, gates, talk_jobs
from py_exodus.hands.chart import AROUND, BESIDE, Chart
from py_exodus.hands.eyes import MONSTERS, Figure, Sight
from py_exodus.hands.order import Order
from py_exodus.hands.town_jobs import GUARD
from py_exodus.player.pen import Pen
from py_exodus.quest import clues, fill, tree
from py_exodus.quest.book import DIG_SITES, SPOT_KINDS
from py_exodus.quest.clues import FACTS
from py_exodus.quest.planner import LEARN
from py_exodus.quest.tree import Ask, Way
from py_exodus.quest.view import AMBROSIA, Spot
from py_exodus.screens.town import _LB_REFUSALS
from py_exodus.special_commands import VISION
from py_exodus.world.dungeon import TIME_LORD_VISION
from py_exodus.world.field_of_view import compute_fov
from py_exodus.world.grounds import WHIRLPOOL_LOOP
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile
from tests.quest_helpers import ENTRY
from tests.test_hands_go import assets  # noqa: F401 (a fixture)


BEGINS = (Party().x, Party().y)
#: The tables of the game that would tell the hands what only looking may.
TABLES = {"CARD_SQUARES", "CARD_PANELS", "PRAY_SQUARE", "DIGS"}


@cache
def in_sight(at: tuple[int, int]) -> frozenset:
    """The squares of Sosaria in sight from there, by the game's own rule."""
    return frozenset((x % SIZE, y % SIZE) for x, y in compute_fov(load_map(SOSARIA, AssetManager()), *at))


class Learner:
    """A party on paper that takes every open way to learn, over and over."""

    def __init__(self, assets) -> None:
        self.assets, self.tree = assets, tree.load()
        self.full = Chart.full(assets)  # what is true
        self.book, self.chart = fill.new(), Chart.blank(assets)  # what it knows
        self.pen = Pen(self.book, self.chart, self.tree)
        self.told: dict[str, set[int]] = defaultdict(set)  # each fact, and the maps it was told on
        self.met: set[str] = set()  # the needs it can meet
        self.landed = {BEGINS}  # a square of each land of Sosaria it has been on

    def learn_all(self) -> None:
        """From the first look on: the party begins beside two towns."""
        self.look(SOSARIA, place="surface", at=BEGINS, seen={at: self.full.tile(SOSARIA, *at) for at in in_sight(BEGINS)})
        known = None
        while known != (known := (self.book.changes, self.chart.changes, len(self.met), len(self.landed))):
            for way in self.tree.ways.values():
                if self.is_open(way):
                    self.met.update(way.yields)
            for way in map(self.tree.ways.__getitem__, self.tree.needs[LEARN.need].ways):
                for spot in self.book.spots(way.spot) if self.is_open(way) else ():
                    if self.gets_to(spot, way):
                        getattr(self, f"_{way.does}")(way, spot)
                        self.look(SOSARIA, place="surface")  # and on its way again

    # --- what is open to it ----------------------------------------------------

    def is_open(self, way: Way) -> bool:
        """It knows what the way asks for, a place for it, and can meet each need."""
        spots = way.spot is None or any(self.gets_to(s, way) for s in self.book.spots(way.spot))
        return spots and self.book.knows(*way.knows) and all(map(self._meets, (*way.needs, *way.pack)))

    def _meets(self, ask: Ask) -> bool:
        """A need without a way is a state the party comes to by itself, but
        for the ship at hand. Nobody rises past the level Lord British stops
        at without the Mark of Kings."""
        need = self.tree.needs[ask.need]
        if ask.need == "level" and (ask.at_least or need.test.at_least) > MARK_LEVEL and "mark:kings" not in self.met:
            return False
        return "ship" in self.met if ask.need == "ship_at_hand" else not need.ways or ask.need in self.met

    def gets_to(self, spot: Spot, way: Way) -> bool:
        """Its square of Sosaria, or its way in, is where the party can stand.
        A part of Sosaria is no square: what can be seen of it is."""
        if way.does == "explore":
            return True
        squares = self.full.ways_in(spot.map_id) if spot.map_id != SOSARIA else ((spot.x, spot.y),)
        return not self.stands("ship" in self.met).isdisjoint(squares)

    def stands(self, sails: bool) -> set:
        """Every square of Sosaria it can come to: on foot from each land it
        has been on, and with a ship on the sea and every shore of it."""
        feet = self.full.walks(SOSARIA, self.landed)
        if not sails:
            return feet
        sea = set(self.sea)
        if self.book.knows("evocare") and "mark:snake" in self.met:  # past the serpent, from its square
            past = {self.full.yells(SOSARIA)[s.x, s.y] for s in self.book.spots("serpent") if (s.x, s.y) in sea}
            sea |= self.full.walks(SOSARIA, past, Transport.SHIP)
        shores = {
            at for at in (self.full.on_map(SOSARIA, x + dx, y + dy) for x, y in sea for dx, dy in BESIDE)
            if self.full.open_to(SOSARIA, *at, Transport.FOOT)
        }  # fmt: skip
        assert feet & shores  # it can board
        self.landed |= shores
        return sea | self.full.walks(SOSARIA, self.landed)

    @cached_property
    def sea(self) -> set:
        return self.full.walks(SOSARIA, {WHIRLPOOL_LOOP.start}, Transport.SHIP)

    # --- the pen, with a look made up ---------------------------------------------

    def look(self, map_id: int, order: Order | None = None, place: str = "town", at=(0, 0), **what) -> Sight:
        sight = Sight(
            place, map_id, *at, level=0, facing=None, waiting="", question=None, typed=None,
            figures=what.pop("figures", ()), seen=what.pop("seen", {}), craft="foot", members=(), turn=1, over=False, **what,
        )  # fmt: skip
        self.chart.note(sight)
        self.pen.write(sight, order)
        for _, facts in clues.read(" ".join(sight.said)):
            for fact in facts:
                self.told[fact].add(map_id)
        return sight

    # --- the ways to learn, by what does them ----------------------------------------

    def _explore(self, way: Way, spot: Spot) -> None:
        """What is in sight from every square it can stand on there; and a
        gate, in its time, on every site among them."""
        half = self.tree.region // 2 + 1
        near = {
            self.full.on_map(SOSARIA, spot.x + dx, spot.y + dy) for dx, dy in product(range(-half, half + 1), repeat=2)
        }  # fmt: skip
        stands = self.stands(way.spot == self.book.UNSEEN_SEA) & near
        seen = set().union(*map(in_sight, stands))
        self.look(SOSARIA, place="surface", seen={at: self.full.tile(SOSARIA, *at) for at in seen})
        for site in load_map(SOSARIA, self.assets).moongates:
            if (site.x, site.y) in seen:
                sight = self.look(SOSARIA, place="surface", seen={(site.x, site.y): "moongate"}, moons=(site.phase, site.phase))
                gates.note(sight, self.book)

    def _step_through(self, way: Way, spot: Spot) -> None:
        """Each gate of the site in turn; the party lands on what is there."""
        number = next(n for n, at in self.book.gates().items() if at == spot)
        sites = {site.phase: (site.x, site.y) for site in load_map(SOSARIA, self.assets).moongates}
        for to in gates.web()[number]:
            moons = number, to
            was = self.look(SOSARIA, place="surface", at=(spot.x, spot.y), moons=moons)
            gates.note(self.look(SOSARIA, place="surface", at=sites[to], moons=moons), self.book, was)
            self.landed.add(sites[to])

    def _talk(self, way: Way, spot: Spot) -> None:
        """Whoever it can stand beside says their line, but guards, keepers
        and monsters. In the streets a guard is a wall; behind the locked
        doors he is bribed, and a door with a monster behind it stays shut."""
        town, locked = self.full.leads_to(spot.x, spot.y), way.spot == talk_jobs.LOCKED
        people = load_map(town, self.assets).npcs
        here = self.full.doors(town)[0]
        off = {(n.x, n.y) for n in people if n.tile_name == GUARD}
        lanes = talk_jobs.streets(self.full, town, here)  # whoever guards them, the doors are seen
        if locked:
            pens = (self.full.walks(town, {(n.x, n.y)}) for n in people if n.tile_name in MONSTERS)
            off = set().union(*(talk_jobs._doors(self.full, town, pen) for pen in pens if here not in pen))
        street = talk_jobs.streets(self.full, town, here, locked, off)
        self.chart.enter(town)
        order = Order("talk", LEARN.need, spot, shop=way.spot, memory={"found": []})
        for n in people:
            if n.tile_name in (GUARD, *MONSTERS) or n.vendor or street.isdisjoint((n.x + dx, n.y + dy) for dx, dy in BESIDE):
                continue
            if n.tile_name == "lord_british":
                self.look(town, figures=(Figure(n.tile_name, n.x, n.y, lord_british=True),))
                continue
            order.memory["to"] = [n.x, n.y]
            talk_jobs._hear_the_circle(order, self.look(town, said=(n.conversation or "",)))
        if locked:  # what is behind the doors, each of them open
            seen = {(x + dx, y + dy) for x, y in street for dx, dy in AROUND}
            seen |= {(n.x, n.y) for n in people if n.vendor and not street.isdisjoint(self.full.stands(town, (n.x, n.y)))}
            seen = {at: self.full.tile(town, *at) for at in seen if self.full.tile(town, *at)}
            self.look(town, seen={at: "floor" if name == "locked_door" and at in street else name for at, name in seen.items()})
        elif talk_jobs._behind(self.chart, town, lanes):
            order.memory["found"].append([talk_jobs.LOCKED, *spot])
        order.memory["no_more"] = True
        self.look(town, order)

    def _lines(self, way: Way, spot: Spot, kind: str) -> None:
        for item in self.assets.vendor_classes[kind].vendors[0].items:
            self.look(spot.map_id, said=(item.description or "",))
        self.look(spot.map_id, Order(way.does, LEARN.need, spot, shop=way.spot, memory={"no_more": True}))

    def _pub_line(self, way: Way, spot: Spot) -> None:
        self._lines(way, spot, "TAVERNINFO")

    def _oracle_line(self, way: Way, spot: Spot) -> None:
        self._lines(way, spot, "ORACLEINFO")

    def _see_lord_british(self, way: Way, spot: Spot) -> None:
        self.look(spot.map_id, said=(_LB_REFUSALS["mark"],))

    def _pray(self, way: Way, spot: Spot) -> None:
        self.look(spot.map_id, said=(VISION,))

    def _explore_dungeon(self, way: Way, spot: Spot) -> None:
        """Every square with a way from the door, within the visit's levels:
        what is written there is read, and a rod or a fountain tried."""
        dungeon, order = self.full.leads_to(spot.x, spot.y), Order(way.does, LEARN.need, spot, shop=way.spot, memory={"no_more": True})
        texts, depth = load_map(dungeon, self.assets).level_texts, way.depth or Order.depth
        for x, y, z in {at[:3] for _, at, _ in below.spread(self.full.levels, dungeon, ENTRY, (), depth)}:
            tile = self.full.levels.tile(dungeon, z, x, y)
            self.chart.levels._learn((dungeon, z, x, y), tile)
            said = {DungeonTile.MISTY_WRITINGS: texts[z], DungeonTile.TIME_LORD: TIME_LORD_VISION}.get(tile)
            if said:
                self.look(dungeon, place="other", said=(said,))
        self.look(SOSARIA, order, place="other")

    def _dawn_wizard(self, way: Way, spot: Spot) -> None:
        """The job talks to one wizard, and is Done with his line (hands/dawn_jobs.py)."""
        self.look(self.full.leads_to(spot.x, spot.y), said=(self.book.ISLES_SAID,))
        self.look(SOSARIA, Order(way.does, LEARN.need, spot, shop=way.spot, memory={"no_more": True}), place="other")

    def _dig_isle(self, way: Way, spot: Spot) -> None:
        found = [[kind, *spot] for kind, square in DIG_SITES.items() if square == (spot.x, spot.y)]
        order = Order(way.does, LEARN.need, spot, shop=way.spot, memory={"no_more": True, "found": found})
        self.look(SOSARIA, order, place="surface")


class HearsAllOfDawn(Learner):
    """And talks to the two wizards at Dawn who wall the third one in."""

    def _dawn_wizard(self, way: Way, spot: Spot) -> None:
        dawn = self.full.leads_to(spot.x, spot.y)
        behind, = (n for n in load_map(dawn, self.assets).npcs if n.conversation == self.book.ISLES_SAID)
        for n in load_map(dawn, self.assets).npcs:
            if (n.x - behind.x, n.y - behind.y) in BESIDE:
                self.look(dawn, said=(n.conversation,))
        super()._dawn_wizard(way, spot)


@pytest.fixture(scope="module")
def learnt(assets):  # noqa: F811
    party = Learner(assets)
    party.learn_all()
    return party


@pytest.fixture(scope="module")
def heard_all_of_dawn(assets):  # noqa: F811
    party = HearsAllOfDawn(assets)
    party.learn_all()
    return party


def closes(party: Learner) -> None:
    asked = {fact for way in party.tree.ways.values() for fact in way.knows}
    assert sorted({*FACTS, *asked} - set(party.book.facts)) == []
    kinds = {way.spot for way in party.tree.ways.values() if way.spot}
    assert sorted(k for k in kinds if not (party.book.spots(k) or party.book.crossed(k))) == []
    assert "win" in party.met


@pytest.mark.xfail(strict=True, reason="nobody the hands talk to says <DIG>: only Dawn's two other wizards do")
def test_knowledge_closes_on_the_tree(learnt):
    """Every fact, every kind of place a way goes to, and the quest itself."""
    closes(learnt)


def test_the_command_to_dig_is_all_that_is_never_told(learnt, heard_all_of_dawn):
    """The one hole in it, and what would close it. "<DIG> UP EXOTICS" and
    "<DIG> CAREFULLY!" are said by the two who wall Dawn's wizard in and by
    nobody else; the job talks to him alone, and is not sent there again."""
    assert [f for f in FACTS if f not in learnt.book.facts] == ["dig"]
    assert not {"exotic:weapon", "exotic:armour", "win"} & learnt.met
    closes(heard_all_of_dawn)
    assert heard_all_of_dawn.told["dig"] == {MAP_NAME_TO_ID["DAWN"]}


def test_the_search_is_told_twice(learnt):
    """By Montor West's prisoners, behind locked doors, and by a writing."""
    assert learnt.told["search"] == {MAP_NAME_TO_ID["MONTOR_W"], MAP_NAME_TO_ID["SNAKE"]}


def test_a_place_is_asked_for_only_once_its_way_in_is_seen(heard_all_of_dawn):
    """``Chart.ways_in`` and ``leads_to`` read Sosaria's portals, so they may
    be asked only of what the party knows: a new Chart knows no way in, and
    of each spot in the Book inside a place, the way in is on the Chart."""
    party = heard_all_of_dawn
    inside = {spot.map_id for kind in SPOT_KINDS for spot in party.book.spots(kind)} - {SOSARIA, AMBROSIA}
    assert len(inside) > 10 and all(map(party.chart.ways_in, inside))
    assert not any(map(Chart.blank(party.assets).ways_in, inside))


def _names(source: str) -> set[str]:
    """Every name a module imports or reads."""
    nodes = list(ast.walk(ast.parse(source)))
    imported = {a.name for n in nodes if isinstance(n, ast.Import | ast.ImportFrom) for a in n.names}
    return imported | {n.attr for n in nodes if isinstance(n, ast.Attribute)}


@pytest.mark.parametrize("path", sorted(Path(py_exodus.hands.__file__).parent.glob("*.py")), ids=lambda p: p.name)
def test_the_hands_read_no_table_discovery_may_not(path):
    assert not _names(path.read_text(encoding="utf-8")) & TABLES


@pytest.mark.parametrize("line", ["from py_exodus.special_commands import DIGS", "special_commands.CARD_SQUARES[0]"])
def test_the_check_sees_a_table_however_it_is_read(line):
    assert _names(line) & TABLES
