import json
from types import SimpleNamespace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.autoplay import discovery, services
from py_exodus.quest import clues, fill, tree
from py_exodus.quest.book import OPEN_KINDS, SPOT_KINDS, Book
from py_exodus.quest.view import Spot
from py_exodus.world.grounds import WHIRLPOOL_LOOP
from py_exodus.special_commands import DIGS, do_search
from py_exodus.world.dungeon import DungeonState
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile

@pytest.fixture(scope="module")
def full() -> Book:
    return fill.everything()


@pytest.fixture(scope="module")
def assets() -> AssetManager:
    a = AssetManager()
    a.load_definitions()
    return a


def test_a_poison_fountain_stays_crossed_off():
    b, s = Book(), Spot(15, 3, 4, 2)
    b.add("fountain:heal", s)
    n = b.changes
    b.cross_off("fountain:heal", s)
    assert b.spots("fountain:heal") == () and b.changes == n + 1
    assert b.add("fountain:heal", s) is False and b.spots("fountain:heal") == ()


def test_changes_count_only_what_is_new():
    b, s = Book(), Spot(3, 1, 2)
    assert b.learn("dawn") is True and b.learn("dawn") is False and b.knows("dawn")
    assert b.changes == 1
    assert b.add("town", s) is True and b.add("town", s) is False
    assert b.changes == 2
    b.cross_off("town", s)
    b.cross_off("town", s)
    assert b.changes == 3
    assert not b.knows("dawn", "bribe") and b.spots("pub") == ()


def test_spots_keep_the_order_they_were_added_in():
    b = Book()
    for x in (5, 1, 3):
        b.add("pub", Spot(3, x, 0))
    assert [s.x for s in b.spots("pub")] == [5, 1, 3]


def test_the_walkthrough_knows_everything(full):
    b = full
    assert b.knows(*clues.FACTS)
    assert {s.map_id for s in b.spots("healer")} == set(services.HEALERS) - {discovery.DAWN_MAP}
    assert {s.map_id for s in b.spots("grocer")} == set(services.GROCERS) - {discovery.DAWN_MAP}
    assert {s.map_id for s in b.spots("rod:snake")} == {19}
    assert 17 in {s.map_id for s in b.spots("rod:fire")}
    assert b.spots("untalked") == ()


def test_a_book_survives_a_save(full):
    d = json.loads(json.dumps(full.to_dict()))
    assert Book.from_dict(d).to_dict() == full.to_dict()
    assert Book.from_dict(d).spots("pub") == full.spots("pub")


def test_a_crossing_off_survives_a_save():
    b, s = Book(), Spot(15, 3, 4, 2)
    b.add("fountain:poison", s)
    b.cross_off("fountain:poison", s)
    c = Book.from_dict(json.loads(json.dumps(b.to_dict())))
    assert c.add("fountain:poison", s) is False and c.changes == b.changes


def test_every_kind_is_filled_but_those_for_finding_out(full):
    assert OPEN_KINDS == (
        "untalked", "locked", "walled_in", "unasked", "unseen", "unseen_sea", "unexplored", "undelved", "isle", "unstepped",
    )
    for kind in SPOT_KINDS:  # a shrine of the walkthrough is known which, and the circle where
        assert bool(full.spots(kind)) == (kind not in (*OPEN_KINDS, "shrine", "in_circle", "told")), kind


def test_a_new_book_has_the_circuits_the_regions_and_the_whirlpools_loop():
    book, size = fill.new(), tree.load().region
    middles = [Spot(0, x, y) for x in range(size // 2, 64, size) for y in range(size // 2, 64, size)]
    assert len(middles) == 16 and book.spots("unseen") == book.spots("unseen_sea") == tuple(middles)
    assert {k for k in SPOT_KINDS if book.spots(k)} == {"coast", "ground", "unseen", "unseen_sea", "whirlpool"} and not book.facts


def test_the_walkthrough_has_no_region(full):
    assert not full.spots("unseen") and not full.spots("unseen_sea")
    assert full.spots("ground") == fill.new().spots("ground")


def test_what_was_heard_and_when_survives_a_save():
    book, at = Book(), Spot(5, 20, 21)
    assert book.learn("bribe", "<BRIBE> GUARDS", at, 77) and not book.learn("bribe", "<BRIBE> ME TO ENTER", at, 90)
    n = book.changes
    assert book.add("town", Spot(0, 6, 13), 12) and book.add("pub", Spot(5, 3, 4))
    assert book.changes == n + 2  # the turns are not changes of their own
    loaded = Book.from_dict(json.loads(json.dumps(book.to_dict())))
    assert loaded.heard == {"bribe": ("<BRIBE> GUARDS", at, 77)} == book.heard
    assert loaded.seen_at("town", Spot(0, 6, 13)) == 12 and loaded.seen_at("pub", Spot(5, 3, 4)) is None
    old = {k: v for k, v in book.to_dict().items() if k not in ("heard", "seen")}
    assert Book.from_dict(old).heard == {}  # a book from before loads


def test_the_walkthrough_is_the_same_every_time(full):
    assert fill.everything().to_dict() == full.to_dict()
    assert list(full.to_dict()["spots"]) == sorted(full.to_dict()["spots"])


def test_shops_are_where_the_services_stand(full):
    """All but Dawn's: that town is only there at dawn."""
    for kind, table in (
        ("guild", services.GUILDS), ("weapons", services.WEAPON_SHOPS),
        ("armour", services.ARMOUR_SHOPS), ("pub", services.PUBS),
        ("oracle", services.ORACLES),
    ):
        assert {(s.map_id, s.x, s.y, s.z) for s in full.spots(kind)} == {
            (m, x, y, 0) for m, (x, y) in table.items() if m != discovery.DAWN_MAP
        }, kind


def test_towns_and_dungeons_are_the_gates_on_sosaria(full, assets):
    gates = {p.dest_map_id: (p.x, p.y) for p in load_map(0, assets).portals}
    assert Spot(0, *gates[4]) in full.spots("town")  # Yew, read from the map
    assert {s.x for s in full.spots("town") if s.map_id == 0} >= {45, 46}
    assert {s for s in full.spots("dungeon")} == {Spot(0, *gates[m]) for m in range(14, 21)}
    assert full.spots("castle") == (Spot(0, *gates[MAP_NAME_TO_ID["EXODUS"]]),)
    assert Spot(0, 10, 53) in full.spots("castle")


def test_the_castle_is_not_a_town(full):
    assert Spot(0, 10, 53) not in full.spots("town")


def test_lord_british_is_in_his_castle_beside_his_square(full, assets):
    (s,) = full.spots("lord_british")
    gmap = load_map(1, assets)
    lb = next(n for n in gmap.npcs if n.tile_name == "lord_british")
    assert s.map_id == 1 and abs(s.x - lb.x) + abs(s.y - lb.y) == 1


def _marks_a_party_gets(tile):
    member = SimpleNamespace(marks=[0, 0, 0, 0], is_disabled=lambda: False,
                             apply_damage=lambda n: None)
    fake = SimpleNamespace(current_tile=tile, x=0, y=0, z=0,
                           party=SimpleNamespace(get_member=lambda i: member))
    DungeonState.touch_mark(fake, 0)
    return member.marks


@pytest.mark.parametrize("name,slot", [("kings", 0), ("fire", 1), ("snake", 2), ("force", 3)])
def test_each_rod_gives_the_mark_of_its_name(full, assets, name, slot):
    # The game stores the marks as Kings, Fire, Snake, Force; the game's own
    # touch_mark says which slot each rod tile fills.
    tile = getattr(DungeonTile, f"MARK_{name.upper()}")
    marks = _marks_a_party_gets(tile)
    assert marks[slot] == 1 and sum(marks) == 1
    spots = full.spots(f"rod:{name}")
    assert spots
    for s in spots:
        assert 14 <= s.map_id <= 20
        assert load_map(s.map_id, assets).get_tile(s.x, s.y, s.z) is tile


def test_known_rods_by_the_game_data(full):
    assert Spot(19, 6, 15, 7) in full.spots("rod:snake")
    assert Spot(17, 5, 14, 7) in full.spots("rod:fire")
    assert Spot(17, 4, 10, 7) in full.spots("rod:force")
    assert Spot(14, 15, 11, 0) in full.spots("rod:kings")


@pytest.mark.parametrize("name,tile", [
    ("heal", DungeonTile.FOUNTAIN_HEAL), ("cure", DungeonTile.FOUNTAIN_CURE),
    ("poison", DungeonTile.FOUNTAIN_POISON), ("acid", DungeonTile.FOUNTAIN_ACID),
])
def test_every_fountain_is_one_of_its_kind(full, assets, name, tile):
    spots = full.spots(f"fountain:{name}")
    assert spots
    for s in spots:
        assert load_map(s.map_id, assets).get_tile(s.x, s.y, s.z) is tile


def test_known_fountains_by_the_game_data(full):
    assert Spot(15, 6, 4, 1) in full.spots("fountain:acid")
    assert Spot(14, 1, 1, 1) in full.spots("fountain:heal")
    assert Spot(14, 12, 8, 0) in full.spots("fountain:poison")
    assert Spot(14, 15, 15, 0) in full.spots("fountain:cure")


@pytest.mark.parametrize("card,slot", [("death", 0), ("sol", 1), ("moons", 2), ("love", 3)])
def test_a_card_shrine_is_where_that_card_is_searched_for(full, assets, card, slot):
    (s,) = full.spots(f"shrine:{card}")
    assert s.map_id == MAP_NAME_TO_ID["AMBROSIA"]
    assert load_map(s.map_id, assets).get_tile(s.x, s.y).name == "shrine"
    me = SimpleNamespace(cards=[0, 0, 0, 0])
    do_search(me, s.x, s.y, s.map_id)
    assert me.cards[slot] == 1 and sum(me.cards) == 1


def test_digs_are_where_the_game_digs_up_exotics(full):
    assert full.spots("dig:weapon") == (Spot(0, 33, 3),) and full.spots("dig:armour") == (Spot(0, 19, 44),)


def test_a_book_with_both_digs_under_one_kind_still_opens():
    """As they were saved before 2026-12-21, held or crossed off."""
    weapon, armour = (Spot(0, *square) for square in DIGS)
    book = Book.from_dict({"spots": {"dig": [[*weapon], [*armour]]}})
    assert (book.spots("dig:weapon"), book.spots("dig:armour"), book.spots("dig")) == ((weapon,), (armour,), ())
    book = Book.from_dict({"spots": {"dig": [[*armour]]}, "crossed": {"dig": [[*weapon]]}})
    assert book.spots("dig:armour") == (armour,) and not book.add("dig:weapon", weapon)
    assert Book.from_dict(book.to_dict()).to_dict() == book.to_dict()


def test_the_serpent_is_crossed_beside_its_two_snake_tiles(full, assets):
    sosaria = load_map(0, assets)
    spots = full.spots("serpent")
    assert {(s.map_id, s.x) for s in spots} == {(0, 10)}
    assert {s.y for s in spots} == {56, 59}
    assert sosaria.get_tile(10, 57).name == "snake1" and sosaria.get_tile(10, 58).name == "snake2"


def test_the_time_lord_stands_in_the_dungeon_of_time(full, assets):
    (s,) = full.spots("time_lord")
    assert s.map_id == discovery.TIME_DUNGEON
    assert load_map(s.map_id, assets).get_tile(s.x, s.y, s.z) is DungeonTile.TIME_LORD


def test_dawn_is_met_at_its_gate(full, assets):
    gates = {p.dest_map_id: (p.x, p.y) for p in load_map(0, assets).portals}
    assert full.spots("dawn") == (Spot(0, *gates[discovery.DAWN_MAP]),)


def test_the_whirlpools_spot_is_the_loops_first_waypoint(full):
    """In both books: the loop along the sea's rim is known (ruling 1), the
    whirlpool itself only in sight."""
    assert full.spots("whirlpool") == fill.new().spots("whirlpool") == (Spot(0, *WHIRLPOOL_LOOP.start),)


def test_a_book_from_another_version_still_opens():
    """What it does not say is empty."""
    book = Book.from_dict({"facts": ["dawn"]})
    assert book.knows("dawn") and book.changes == 0 and not book.spots("town")
    assert Book.from_dict({}).to_dict() == Book().to_dict()


def test_the_walkthrough_knows_from_the_start_who_attacks_in_a_town():
    """From the map's own data; discovery learns it by the fight."""
    grey, thief = MAP_NAME_TO_ID["GREY"], 13
    assert thief in fill.everything().foes(grey) and not fill.new().foes(grey)


def test_a_town_is_looked_over_once_and_who_waits_there_is_kept():
    """Over visits and saves: where each who is still to be talked to was first seen."""
    book = Book()
    book.note_look(6, {(1, 1), (2, 1)}, {3: (2, 1), 4: (1, 1)})
    book.note_look(6, {(5, 5)}, {9: (5, 5)})
    book.note_heard(6, [4])
    book.note_foe(6, 9)
    again = Book.from_dict(json.loads(json.dumps(book.to_dict())))
    for kept in (book, again):
        assert kept.looked(6) == {(1, 1), (2, 1), (5, 5)} and kept.unheard(6) == {3: ((2, 1), True)}
        assert not kept.looked(7) and not kept.unheard(7)


def test_nobody_met_and_not_heard_is_forgotten():
    """Where one was first seen is kept, wherever they are seen later (where
    they are now is the hands' to know, known.py); and what was looked over
    on this visit begins anew at the next, and after a save."""
    book, first, last = Book(), (2, 1), (7, 7)
    book.note_look(6, {first}, {3: first})
    book.note_look(6, {last}, {3: last})
    book.note_look(6, {last, (9, 9)}, {})
    assert book.unheard(6) == {3: (first, True)} and book.looked_now(6) == {first, last, (9, 9)}
    again = Book.from_dict(json.loads(json.dumps(book.to_dict())))
    book.leave_all_but(0)
    for kept in (book, again):
        assert kept.unheard(6) == {3: (first, True)} and kept.looked(6) == {first, last, (9, 9)} and not kept.looked_now(6)
        kept.note_look(6, {(4, 4)}, {3: (4, 4)})
        assert kept.unheard(6) == {3: (first, True)} and kept.looked_now(6) == {(4, 4)}
        kept.note_look(6, {first}, {})  # of whom no more is known: the first square, seen without them, is not looked at again
        assert kept.unheard(6) == {3: (first, False)}
        kept.note_look(6, {first}, {3: (8, 8)})
        assert kept.unheard(6) == {3: (first, True)}
