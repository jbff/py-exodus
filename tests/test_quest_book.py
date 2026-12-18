import json
from types import SimpleNamespace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.autoplay import discovery, services
from py_exodus.quest import fill
from py_exodus.quest.book import OPEN_KINDS, SPOT_KINDS, Book
from py_exodus.quest.view import Spot
from py_exodus.world.whirlpool import Whirlpool
from py_exodus.world import grounds
from py_exodus.hands.chart import Chart
from py_exodus.constants import Transport
from py_exodus.special_commands import do_search
from py_exodus.world.dungeon import DungeonState
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile

KINDS = (
    "town ground dungeon grocer healer guild weapons armour pub oracle lord_british "
    "fountain:heal fountain:cure fountain:poison fountain:acid "
    "rod:kings rod:fire rod:force rod:snake "
    "shrine:love shrine:sol shrine:moons shrine:death "
    "dig whirlpool serpent castle time_lord dawn circle "
    "untalked locked unasked unseen unseen_sea unsearched undelved"
).split()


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
    assert b.knows(*discovery.FACT_NOTES)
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
    assert set(KINDS) == set(SPOT_KINDS)
    assert OPEN_KINDS == ("untalked", "locked", "unasked", "unseen", "unseen_sea", "unsearched", "undelved")
    for kind in KINDS:
        assert bool(full.spots(kind)) == (kind not in OPEN_KINDS), kind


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


def test_towns_that_share_a_hunting_ground_have_one(full, assets):
    """Lord British's castle, Britain and Yew have one ground, Montor East and
    West one; Death Gulch, all coast, has none. Each is at the gate of the
    first of its towns."""
    names = {(p.x, p.y): p.dest_map_id for p in load_map(0, assets).portals}
    held = [names[s.x, s.y] for s in full.spots("ground")]
    towns = [names[s.x, s.y] for s in full.spots("town")]
    by = MAP_NAME_TO_ID
    assert len(held) == len(set(held)) and set(held) <= set(towns)
    assert sum(m in held for m in (by["BRITISH"], by["LCB"], by["YEW"])) == 1
    assert sum(m in held for m in (by["MONTOR_E"], by["MONTOR_W"])) == 1
    assert by["DEATH"] not in held and by["DEVIL"] in held
    assert held == [m for m in towns if m in held]  # in the towns' order


def test_the_cloth_map_is_the_hands_chart_of_sosaria(assets):
    land, chart = grounds.Sosaria(assets), Chart.full(assets)
    for y in range(64):
        for x in range(64):
            assert land.tile(0, x, y) == chart.tile(0, x, y)
            assert land.open_to(0, x, y, Transport.FOOT) == chart.open_to(0, x, y, Transport.FOOT)
            assert land.takes_away(0, x, y) == chart.takes_away(0, x, y)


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
    assert set(full.spots("dig")) == {Spot(0, 33, 3), Spot(0, 19, 44)}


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


def test_dawn_is_met_at_its_gate_and_the_whirlpool_where_it_starts(full, assets):
    gates = {p.dest_map_id: (p.x, p.y) for p in load_map(0, assets).portals}
    assert full.spots("dawn") == (Spot(0, *gates[discovery.DAWN_MAP]),)
    assert full.spots("whirlpool") == (Spot(0, *Whirlpool().pos),)


def test_a_book_from_another_version_still_opens():
    """What it does not say is empty."""
    book = Book.from_dict({"facts": ["dawn"]})
    assert book.knows("dawn") and book.changes == 0 and not book.spots("town")
    assert Book.from_dict({}).to_dict() == Book().to_dict()
