"""The pen (py_exodus/player/pen.py): it writes the Book from the picture, the
map in the head and a job's notes, and writes nothing a full Book has."""
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.autoplay import services
from py_exodus.constants import SOSARIA, ArmorType, WeaponType
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Figure, letter, look
from py_exodus.hands.order import Order
from py_exodus.hands.sea import lands
from py_exodus.player.pen import Pen
from py_exodus.player.player import Player
from py_exodus.quest import fill, tree
from py_exodus.quest.book import DIG_SITES, Book
from py_exodus.quest.view import AMBROSIA, Spot
from py_exodus.special_commands import PRAY_SQUARE
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile
from tests.quest_helpers import GULCH_GROCER
from tests.test_hands_go import assets, full, play  # noqa: F401 (fixtures)
from tests.test_player import opening
from tests.test_player import play as played

BRITISH, MOON, GULCH, DAWN, EXODUS, FIRE = (MAP_NAME_TO_ID[n] for n in ("BRITISH", "MOON", "DEATH", "DAWN", "EXODUS", "FIRE"))
CASTLE, BRITAIN = Spot(SOSARIA, 45, 18), Spot(SOSARIA, 46, 19)
DOOR = (33, 32)  # Death Gulch's, before its grocer


def pen(book, chart):
    return Pen(book, chart, tree.load())


@pytest.fixture(scope="module")
def full_book():
    return fill.everything()


def at(sight, map_id, place="town", **kw):
    """The look, somewhere else: nothing in sight but ``seen``."""
    return replace(sight, map_id=map_id, place=place, seen=kw.pop("seen", {}), figures=kw.pop("figures", ()), **kw)


def castle_known(assets):
    """A book and a chart that know Lord British's castle, a town."""
    book, chart = fill.new(), Chart.blank(assets)
    chart._put(SOSARIA, CASTLE.x, CASTLE.y, "castle")
    book.add("town", CASTLE)
    return book, chart


def test_a_town_in_sight_is_written_with_its_open_kind(assets, play):
    book, chart = fill.new(), Chart.blank(assets)
    sight = look(play.sm)  # beside Lord British's castle; Britain's tile is in sight
    chart.note(sight)
    pen(book, chart).write(sight)
    assert BRITAIN in book.spots("town") and BRITAIN in book.spots("untalked")
    assert book.spots("town")[0] == CASTLE and not book.spots("castle")  # his castle is a town
    assert book.seen_at("town", BRITAIN) == sight.turn


def test_the_other_castle_is_the_castle(assets, play):
    book, chart = castle_known(assets)
    pen(book, chart).write(at(look(play.sm), SOSARIA, "surface", seen={(10, 53): "castle"}))
    assert book.spots("castle") == (Spot(SOSARIA, 10, 53),) and Spot(SOSARIA, 10, 53) not in book.spots("untalked")


def test_a_dungeon_in_sight_has_both_open_kinds(assets, play):
    book = fill.new()
    pen(book, Chart.blank(assets)).write(at(look(play.sm), SOSARIA, "surface", seen={(56, 6): "dungeon"}))
    spot = Spot(SOSARIA, 56, 6)
    assert book.spots("dungeon") == book.spots("unexplored") == book.spots("undelved") == (spot,)


def test_a_clue_is_learned_with_its_line_place_and_turn(assets, play):
    book = fill.new()
    pen(book, Chart.blank(assets)).write(at(look(play.sm), MOON, x=20, y=21, said=("<BRIBE> GUARDS",), turn=77))
    assert book.knows("bribe") and book.heard["bribe"] == ("<BRIBE> GUARDS", Spot(MOON, 20, 21), 77)


def test_a_clue_is_read_under_a_screen_that_is_no_map(assets, play):
    book = fill.new()
    pen(book, Chart.blank(assets)).write(at(look(play.sm), MOON, "other", said=("THE ONE WAY IS LOVE, SOL,", "MOONS & DEATH")))
    assert book.knows("card_order")


def test_dawn_is_worked_out_from_the_line_and_the_castle(assets, play):
    book, chart = castle_known(assets)
    pen(book, chart).write(at(look(play.sm), BRITISH, said=("GO WEST-8, SOUTH-35, AND AWAIT DAWN",)))
    assert book.spots("dawn") == (Spot(SOSARIA, 37, 53),) and book.knows("dawn_where", "dawn")


@pytest.mark.parametrize("dungeon, facts, sought", [
    ("TIME", ("time_lord",), "time_lord"),
    ("SNAKE", ("marks_dungeons", "mark_snake"), "rod:snake"), ("SNAKE", ("marks_dungeons", "mark_names"), "rod:snake"),
    ("FIRE", ("fire_dungeon",), "rod:fire"), ("FIRE", ("marks_dungeons", "mark_names"), "rod:fire"),
])  # fmt: skip
def test_the_clues_send_the_party_to_a_dungeon_known_by_name(assets, play, full_book, dungeon, facts, sought):
    """The user, 2026-12-28: the name in the notebook and the clue, both; and
    no more once what it seeks is known, wherever that is."""
    book, chart, here = fill.new(), Chart.blank(assets), at(look(play.sm), MOON)
    writer = pen(book, chart)
    doors = {chart.leads_to(s.x, s.y): s for s in full_book.spots("dungeon")}
    door = doors.pop(MAP_NAME_TO_ID[dungeon])
    for fact in facts:
        book.learn(fact)
    for other in doors.values():
        book.add("dungeon", other)
    writer.write(here)
    assert door not in book.spots("told")  # not seen yet
    book.add("dungeon", door)
    writer.write(here)
    assert door in book.spots("told")
    book.add(sought, Spot(MAP_NAME_TO_ID["PERINIAN"], 5, 5, 7))
    writer.write(here)
    assert door not in book.spots("told")


def test_half_a_clue_sends_nobody(assets, play, full_book):
    book, writer = fill.new(), None
    for door in full_book.spots("dungeon"):
        book.add("dungeon", door)
    writer = pen(book, Chart.blank(assets))
    for fact in ("marks_dungeons", "time_dungeon", "mark_kings"):
        book.learn(fact)
        writer.write(at(look(play.sm), MOON))
    assert not book.spots("told")


def test_the_castle_is_where_the_jester_is_till_he_is_heard(assets, play):
    """Told of, he is to be found there; once heard there is nobody to seek,
    nor is there if he was heard first (user, 2026-12-28)."""
    book, chart = castle_known(assets)
    writer, here = pen(book, chart), look(play.sm)
    writer.write(at(here, BRITISH))
    assert not book.spots("told")
    writer.write(at(here, BRITISH, said=("SEEK THE JESTER IN CASTLE FIRE!",)))
    assert book.spots("told") == (CASTLE,)
    writer.write(at(here, BRITISH, said=("WEST-8, SOUTH-35, AND AWAIT DAWN!",)))
    assert not book.spots("told")
    first, chart = castle_known(assets)
    for line in ("WEST-8, SOUTH-35, AND AWAIT DAWN!", "SEEK THE JESTER IN CASTLE FIRE!"):
        pen(first, chart).write(at(here, BRITISH, said=(line,)))
    assert first.knows("jester") and not first.spots("told")


def test_the_mark_of_kings_heard_crosses_lord_british_off(assets, play, full_book):
    book, chart = castle_known(assets)
    lb = full_book.spots("lord_british")[0]
    book.add("unasked", lb)
    writer = pen(book, chart)
    writer.write(at(look(play.sm), BRITISH))
    assert lb in book.spots("unasked")
    writer.write(at(look(play.sm), BRITISH, said=("SEEK YE, THE MARK OF KINGS!",)))
    assert lb not in book.spots("unasked") and lb in book.crossed("unasked")


TOWNS = sorted(mid for mid in services.GATES if mid not in (DAWN, EXODUS))


@pytest.mark.parametrize("town", TOWNS)
def test_the_shops_of_a_town_entered_are_where_the_full_book_has_them(assets, play, full_book, town):
    book, chart = fill.new(), Chart.blank(assets)
    book.add("town", Spot(SOSARIA, *services.GATES[town]))
    chart.enter(town)
    pen(book, chart).write(at(look(play.sm), town))
    portal = next(p for p in load_map(SOSARIA, assets).portals if p.dest_map_id == town)
    free = fill.towns()[0].walks(town, {(portal.start_x, portal.start_y)})  # with no key
    for kind in fill.SHOPS:
        mine = {s for s in book.spots(kind) if s.map_id == town}
        assert mine <= set(full_book.spots(kind)), kind
        assert all((s.x, s.y) in free for s in mine), kind


def test_a_shop_behind_a_door_is_written_once_the_door_is_seen_open(assets, play, full):
    book, chart = fill.new(), Chart.blank(assets)
    book.add("town", Spot(SOSARIA, *services.GATES[GULCH]))
    chart.enter(GULCH)
    writer, sight = pen(book, chart), at(look(play.sm), GULCH)
    writer.write(sight)
    assert GULCH_GROCER not in book.spots("grocer")
    for x, y in ((x, y) for x in range(64) for y in range(64) if full.tile(GULCH, x, y)):  # the rest seen, the door shut
        chart._put(GULCH, x, y, full.tile(GULCH, x, y))
    writer.write(sight)
    assert GULCH_GROCER not in book.spots("grocer")
    chart._put(GULCH, *DOOR, "floor")  # seen open
    writer.write(sight)
    assert GULCH_GROCER in book.spots("grocer")


def test_dawns_shops_are_not_written(assets, play, full_book):
    book, chart = fill.new(), Chart.blank(assets)
    book.add("dawn", full_book.spots("dawn")[0])
    chart.enter(DAWN)
    pen(book, chart).write(at(look(play.sm), DAWN))
    assert not [s for kind in fill.SHOPS for s in book.spots(kind)]


def test_lord_british_greeted_is_on_the_full_books_square(assets, play, full, full_book):
    """In sight he is a stranger on a throne (the user, 2027-01-01)."""
    book = fill.new()
    book.add("town", CASTLE)
    lb = next(n for n in load_map(BRITISH, assets).npcs if n.tile_name == "lord_british")
    sight = at(look(play.sm), BRITISH, figures=(Figure("lord_british", lb.x, lb.y, lord_british=True, who=lb.number),))
    writer = pen(book, full)
    writer.write(sight)
    assert not book.spots("lord_british") and not book.spots("unasked")
    writer.write(sight, Order("talk", "learn", CASTLE, shop="untalked", memory={"tries": {f"talk {lb.number}": 1}}))
    assert book.spots("lord_british") == full_book.spots("lord_british") == book.spots("unasked")


def test_a_rod_touched_is_written_with_its_mark(assets, play):
    book, chart = fill.new(), Chart.blank(assets)
    chart.levels._learn((FIRE, 2, 5, 6), DungeonTile.MARK)  # seen, not touched
    writer = pen(book, chart)
    writer.write(at(look(play.sm), FIRE, "dungeon"))
    assert not any(book.spots(k) for k in fill.BY_TILE.values())
    chart.levels._learn((FIRE, 2, 5, 6), DungeonTile.MARK_KINGS)
    writer.write(at(look(play.sm), FIRE, "dungeon"))
    assert book.spots("rod:kings") == (Spot(FIRE, 5, 6, 2),)


def test_a_shrine_seen_is_a_shrine_until_it_is_known_which(assets, play):
    book = fill.new()
    sight = at(look(play.sm), AMBROSIA, "surface", seen={(6, 6): "shrine", (4, 36): "shrine"})
    book.add("shrine:love", Spot(AMBROSIA, 4, 36))
    pen(book, Chart.blank(assets)).write(sight)
    assert book.spots("shrine") == (Spot(AMBROSIA, 6, 6),)


def test_a_shrine_named_is_a_shrine_no_more(assets, play):
    book = fill.new()
    sight = at(look(play.sm), AMBROSIA, "surface", seen={(6, 6): "shrine"})
    writer = pen(book, Chart.blank(assets))
    writer.write(sight)
    order = Order("ambrosia", "stats", None, memory={"found": [["shrine:sol", AMBROSIA, 6, 6, 0]]})
    writer.write(sight, order)
    assert book.spots("shrine:sol") == (Spot(AMBROSIA, 6, 6),) and book.spots("shrine") == ()


def test_a_site_with_a_gate_to_a_number_not_known_is_unstepped(assets, play, full_book):
    book, sites = fill.new(), full_book.gates()
    book.add_gate(0, sites[0])
    writer, sight = pen(book, Chart.blank(assets)), at(look(play.sm), SOSARIA, "surface")
    writer.write(sight)
    assert book.spots("unstepped") == (sites[0],)
    for n in (1, 2):  # by the moons' rule, site 0's gates lead to 1 and 2
        book.add_gate(n, sites[n])
    writer.write(sight)
    assert sites[0] not in book.spots("unstepped") and sites[0] in book.crossed("unstepped")
    assert set(book.spots("unstepped")) == {sites[1], sites[2]}  # each leads to numbers not known


def test_a_region_seen_whole_is_crossed_off(assets, play, full):
    region = [(x, y) for y in range(16) for x in range(16)]
    middle = Spot(SOSARIA, 8, 8)
    for short in (1, 0):
        book, chart = fill.new(), Chart.blank(assets)
        for x, y in region[short:]:
            chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))
        pen(book, chart).write(at(look(play.sm), SOSARIA, "surface"))
        for kind in ("unseen", "unseen_sea"):
            assert (middle in book.spots(kind)) == bool(short), (kind, short)
        assert len(book.spots("unseen")) == 15 + short


def test_isles_are_written_only_with_the_clue_and_a_dig_still_to_find(assets, play, full):
    sight = at(look(play.sm), SOSARIA, "surface")
    dig = DIG_SITES["dig:weapon"]
    land = lands(full, SOSARIA)
    isle = {at_ for at_, one in land.items() if one == land[dig]}
    book = fill.new()
    pen(book, full).write(sight)
    assert not book.spots("isle")
    book.learn("dig_isles")
    pen(book, full).write(sight)
    assert {(s.x, s.y) for s in book.spots("isle")} >= isle
    assert Spot(SOSARIA, 45, 19) not in book.spots("isle")  # the mainland has towns
    book = fill.new()
    book.learn("dig_isles")
    for kind, square in DIG_SITES.items():
        book.add(kind, Spot(SOSARIA, *square))
    pen(book, full).write(sight)
    assert not book.spots("isle")


def test_the_isles_are_done_with_once_there_is_nothing_more_to_dig_for(assets, play, full):
    """Else a square is dug on for ever: with both Exotics on everybody the
    dig on an isle is done before it is begun."""
    sight, isle = at(look(play.sm), SOSARIA, "surface"), Spot(SOSARIA, 50, 17)

    def left(*sites, who=4):
        """The isles left in a Book that had one, with these sites known, and ``who`` of the four with both."""
        book = fill.new()
        book.learn("dig_isles")
        book.add("isle", isle)
        for kind in sites:
            book.add(kind, Spot(SOSARIA, *DIG_SITES[kind]))
        weapon, armour = letter(WeaponType, WeaponType.EXOTIC), letter(ArmorType, ArmorType.EXOTIC)
        have = tuple(replace(m, weapon=weapon, armours=armour) if i < who else m for i, m in enumerate(sight.members))
        pen(book, full).write(replace(sight, members=have))
        return isle in book.spots("isle")

    assert left(who=0) and left("dig:weapon", who=0) and left(who=3)
    assert not left("dig:weapon", "dig:armour", who=0)
    assert not left(who=4)


def test_a_jobs_notes_are_written(assets, play):
    book = fill.new()
    book.add("untalked", BRITAIN)
    order = Order("talk", "learn", BRITAIN, shop="untalked", memory={"no_more": True, "found": [["circle", 4, 48, 48, 0]]})
    pen(book, Chart.blank(assets)).write(at(look(play.sm), SOSARIA, "surface"), order)
    assert BRITAIN not in book.spots("untalked") and book.spots("circle") == (Spot(4, 48, 48),)


def test_the_circle_is_the_middle_of_the_four_who_stand_round_it(assets, play):
    """Each is noted in the look that shows what they say, though the talk is
    broken off right then: hunger took over from the fourth, and the word was
    never prayed for (discovery seed 808)."""
    book, yew = fill.new(), at(look(play.sm), MAP_NAME_TO_ID["YEW"])
    for x, y in ((45, 51), (51, 51), (51, 45), (45, 45)):
        assert not book.spots("circle")
        order = Order("talk", "learn", BRITAIN, shop="untalked", memory={"to": [x, y]})
        pen(book, Chart.blank(assets)).answered(replace(yew, said=(Book.CIRCLE_SAID,)), order)
    assert book.spots("circle") == (Spot(yew.map_id, *PRAY_SQUARE),)


def test_who_was_talked_to_is_written_down_by_town(assets, play):
    book, town = fill.new(), Chart.blank(assets).leads_to(BRITAIN.x, BRITAIN.y)
    memory = {"tries": {"talk 9": 1, "talk 30": 1, "enter": 1, "bribe at 3,4": 1}, "passed": ["talk 12"]}
    pen(book, Chart.blank(assets)).write(at(look(play.sm), SOSARIA, "surface"), Order("talk", "learn", BRITAIN, memory=memory))
    assert book.heard_in(town) == {9, 30} and not book.heard_in(town + 1) and not book.foes(town)
    again = Book.from_dict(book.to_dict())
    assert again.heard_in(town) == {9, 30} and Book.from_dict({}).heard_in(town) == frozenset()


def test_who_came_at_the_party_is_written_down_in_a_town_of_the_book(assets, play):
    """Dawn is none, and there the party began the fight."""
    book, chart = fill.new(), Chart.blank(assets)
    book.add("town", BRITAIN)
    town = chart.leads_to(BRITAIN.x, BRITAIN.y)
    fight = at(look(play.sm), town, "fight")
    for map_id, foe in ((town, None), (town, 7), (DAWN, 3)):
        pen(book, chart).write(replace(fight, map_id=map_id, foe=foe))
    assert book.foes(town) == {7} and not book.foes(DAWN)


def test_the_last_pub_line_closes_every_pub(assets, play, full_book):
    book, chart = fill.new(), Chart.blank(assets)
    two = full_book.spots("pub")[:2]
    for spot in two:
        book.add("pub", spot)
    writer = pen(book, chart)
    writer.write(at(look(play.sm), SOSARIA, "surface"), Order("pub_line", "learn", two[0], shop="pub", memory={"no_more": True}))
    assert not book.spots("pub")
    town = next(s.map_id for s in full_book.spots("pub") if s.map_id not in (BRITISH, *(t.map_id for t in two)))
    book.add("town", Spot(SOSARIA, *services.GATES[town]))
    chart.enter(town)
    writer.write(at(look(play.sm), town))
    assert not book.spots("pub") and any(book.spots(k) for k in fill.SHOPS)  # the town's other shops are


#: What the hands write themselves, as it is in sight.
SEEN = "ships", "pirates", "looked", "met"


def test_the_pen_writes_nothing_into_a_full_book(assets):
    sm, _ = opening(assets, 3)
    player = Player.new(assets)
    before = player.book.to_dict()
    played(sm, player, 1500)
    after = player.book.to_dict()
    assert {k: v for k, v in after.items() if k not in SEEN} == {
        k: v for k, v in before.items() if k not in SEEN
    }


def test_the_pen_holds_nothing_that_is_saved():
    """It holds nothing that is saved."""
    assert set(vars(Pen(Book(), Chart(), tree.load()))) == {"_book", "_chart", "_tree", "_mapped", "_below", "_sent"}
