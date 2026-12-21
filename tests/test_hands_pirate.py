"""A pirate as a door that opens by a fight (hands/sea.py, hands/go.py), and
the pirates the notebook holds, in the real game."""
import json
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Direction, Status, Transport
from py_exodus.hands import sea
from py_exodus.hands.answers import Do, Done, Failed, Press
from py_exodus.hands.chart import BESIDE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.fire import under_fire
from py_exodus.hands.go import Go
from py_exodus.hands.keyboard import press
from py_exodus.hands.route import DOOR, PIRATE, price
from py_exodus.quest.book import Book
from py_exodus.quest.fill import everything
from py_exodus.quest.view import Spot
from py_exodus.screens.overworld import AMBROSIA_LANDING
from tests.quest_helpers import gate
from tests.test_hands_go import assets, full, let_run, monsters, play, walk  # noqa: F401

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
SOUTH, WEST, NORTH = (43, 60), (18, 56), (35, 10)
POND = (32, 57)  # beside the way out
STRENGTH, INTELLIGENCE, DEXTERITY = (4, 36), (6, 6), (45, 52)  # shrines
WEST_SHORE = (17, 56)  # beside the west pirate's square
FAWN = gate("FAWN")  # on an isle of Sosaria


@pytest.fixture
def ambrosia(play):  # noqa: F811
    """The party as the whirlpool leaves it, with the game's own monsters."""
    play.screen.map_id = AMBROSIA
    play.screen._load_world_map()
    play.screen.random_encounters_enabled = True  # they move only with it; none is ever new here
    play.party.x, play.party.y = AMBROSIA_LANDING
    for m in play.party.members:
        m.max_hp = m.hp = 1000
    return play


def put(play, at, *them):  # noqa: F811
    """The party there, and these monsters alone."""
    play.party.x, play.party.y = at
    monsters(play, *them)


def go_on(play, goal, book, limit=400):  # noqa: F811
    """Walk there as the hands do: they note what is in sight at each look.
    The wind turns, as by the game's own clock, which stands still here."""
    chart = Chart.full(play.asset_mgr)  # its own: a door is opened on it
    way, winds, last = Go([goal], look(play.sm).map_id), tuple(Direction), None

    def note(turn):
        nonlocal last
        play.party.wind_direction = winds[turn // 3 % len(winds)]
        if look(play.sm).waiting != "question":
            let_run(play)
        sight = look(play.sm)
        chart.note(sight)
        sea.note(sight, book)
        sea.note_pirates(sight, book, chart, last)
        last = sight
        way.ships, way.pirates = sea.ships(book, sight.map_id), sea.pirates(book, sight.map_id)

    return walk(play, way, chart, note, limit)


def held(book, map_id=AMBROSIA):
    return {s[1:3] for s in book.pirates(map_id)}


# --- the notebook ----------------------------------------------------------------


def test_the_walkthrough_has_the_pirates_the_game_puts_there(ambrosia):
    game = {(c["x"], c["y"]) for c in ambrosia.screen.creatures if c["tile_name"] == "pirate"}
    assert held(everything()) == game == {SOUTH, WEST, NORTH}
    assert held(everything(), SOSARIA) == set()


def test_a_pirate_is_held_until_its_square_is_known_to_be_empty():
    book = everything()
    book.note_pirates(AMBROSIA, {SOUTH}, {(20, 55)})
    assert held(book) == {WEST, NORTH, (20, 55)}
    changes = book.changes
    book.note_pirates(AMBROSIA, held(book), ())
    assert held(book) == set() and book.changes == changes


def test_the_pirates_are_saved_and_a_book_without_them_loads():
    book = everything()
    book.note_pirates(AMBROSIA, {SOUTH, WEST, NORTH}, ())
    saved = json.loads(json.dumps(book.to_dict()))
    assert held(Book.from_dict(saved)) == set()  # all struck out, and so they stay
    del saved["pirates"]
    assert held(Book.from_dict(saved)) == {SOUTH, WEST, NORTH}


def test_a_visit_ends_on_sosaria_and_the_next_finds_all_as_new(play):  # noqa: F811
    book = everything()
    book.note_pirates(AMBROSIA, {WEST}, ())
    book.note_ships(AMBROSIA, (), {WEST})
    book.note_ships(SOSARIA, (), {(5, 60)})
    sea.note(look(play.sm), book)
    assert held(book) == {SOUTH, WEST, NORTH} and book.ships(AMBROSIA) == ()
    assert book.ships(SOSARIA) == (Spot(SOSARIA, 5, 60),)


def test_nothing_is_kept_of_sosarias_pirates(play, full):  # noqa: F811
    put(play, (45, 18), ("pirate", 45, 16))
    sight, book = look(play.sm), Book()
    assert any(f.name == "pirate" for f in sight.figures)
    sea.note_pirates(sight, book, full)
    assert held(book, SOSARIA) == set()


def test_a_pirate_that_moved_is_one_pirate(ambrosia, full):  # noqa: F811
    """It never leaves its water, so one in sight there is the one held."""
    put(ambrosia, (16, 58), ("pirate", 18, 58))
    book = everything()
    sea.note_pirates(look(ambrosia.sm), book, full)
    assert held(book) == {SOUTH, NORTH, (18, 58)}


@pytest.mark.parametrize("stands, pirate", [
    ((15, 58), WEST),
    (WEST_SHORE, WEST),  # as near as its land gets: it may be stuck behind land
    ((23, 12), NORTH),  # and here its square is not even in sight
])  # fmt: skip
def test_one_out_of_sight_is_still_there(ambrosia, full, stands, pirate):  # noqa: F811
    book = everything()
    put(ambrosia, stands)
    before = look(ambrosia.sm)
    for was in (None, before):
        sea.note_pirates(before, book, full, was)
        assert pirate in held(book)


def aboard(play, at, *them):  # noqa: F811
    put(play, at, *them)
    play.party.transport, play.party.wind_direction = Transport.SHIP, None


def test_one_sunk_in_sight_is_struck_out(ambrosia, full, monkeypatch):  # noqa: F811
    """By the party's own cannon: it is on none of the squares it could have got to."""
    aboard(ambrosia, (18, 58), ("pirate", 18, 60))
    book, was = everything(), look(ambrosia.sm)
    sea.note_pirates(was, book, full)
    assert held(book) == {SOUTH, NORTH, (18, 60)}
    monkeypatch.setattr("random.randint", lambda low, high: high)
    for key in ("f", "down"):
        press(ambrosia.sm, key)
    let_run(ambrosia)
    now = look(ambrosia.sm)
    assert not [f for f in now.figures if f.name == "pirate"]
    sea.note_pirates(now, book, full, was)
    assert held(book) == {SOUTH, NORTH}


def test_one_that_may_have_moved_out_of_sight_is_not_struck_out(ambrosia, full):  # noqa: F811
    """It was in sight, but not every square a step from it is; or some turns
    have gone by since."""
    book = everything()
    put(ambrosia, (15, 58), ("pirate", *WEST))
    was = look(ambrosia.sm)
    monsters(ambrosia)
    now = look(ambrosia.sm)
    sea.note_pirates(replace(now, seen={at: n for at, n in now.seen.items() if at != (18, 57)}), book, full, was)
    sea.note_pirates(replace(now, turn=was.turn + 2), book, full, was)
    assert WEST in held(book)
    sea.note_pirates(now, book, full, was)
    assert WEST not in held(book)


# --- the walk ---------------------------------------------------------------------


@pytest.mark.parametrize("goal", [POND, DEXTERITY, INTELLIGENCE])
def test_with_no_other_way_a_ship_is_won_and_sailed(ambrosia, goal):  # noqa: F811
    ambrosia.party.members[0].keys = 8
    end, keys, squares = go_on(ambrosia, goal, everything())
    assert end == Done() and squares[-1] == goal and keys.count("b") == 1
    assert "space" not in keys[: keys.index("b")]  # never a turn passed on the way to it


def test_with_someone_dead_the_party_wins_its_ship_home(ambrosia):  # noqa: F811
    dead = ambrosia.party.members[3]
    dead.character.status, dead.character.hp = Status.DEAD, 0
    # let_run would heal the dead's HP, but not raise them.
    end, _, squares = go_on(ambrosia, POND, everything())
    assert end == Done() and squares[-1] == POND and dead.is_disabled()


def test_a_shrine_on_foot_needs_no_pirate(ambrosia, full):  # noqa: F811
    way = Go([STRENGTH], AMBROSIA)
    way.pirates = {SOUTH, WEST, NORTH}
    way.step(look(ambrosia.sm), full)
    assert way._route[-1] == STRENGTH and "b" not in way._route


def test_a_known_ship_comes_before_any_pirate(ambrosia, full):  # noqa: F811
    """However far it lies, and at the price of a door."""
    ambrosia.party.members[0].keys = 1
    way = Go([POND], AMBROSIA)
    way.pirates, way.ships = {WEST}, {(46, 58)}
    way.step(look(ambrosia.sm), full)
    assert way._route[way._route.index("b") - 1] == (46, 58)


def test_beside_the_pirate_it_attacks(ambrosia, full):  # noqa: F811
    put(ambrosia, WEST_SHORE, ("pirate", *WEST))
    way = Go([POND], AMBROSIA)
    way.pirates = {WEST}
    assert way.step(look(ambrosia.sm), full) == Do("a", (("attack:direction", "right"),))
    press(ambrosia.sm, "a")
    press(ambrosia.sm, "right")
    let_run(ambrosia)
    assert [f.name for f in look(ambrosia.sm).figures if (f.x, f.y) == WEST] == ["frigate"]


def test_a_pirate_in_sight_is_gone_up_to_where_it_is(ambrosia, full):  # noqa: F811
    put(ambrosia, (15, 58), ("pirate", 18, 58))
    book, way = everything(), Go([POND], AMBROSIA)
    way.pirates = sea.pirates(book, AMBROSIA)
    way.step(look(ambrosia.sm), full)
    assert WEST in way._route
    sea.note_pirates(look(ambrosia.sm), book, full)
    way.pirates = sea.pirates(book, AMBROSIA)
    way.step(look(ambrosia.sm), full)
    assert (18, 58) in way._route and WEST not in way._route


def test_when_one_is_gone_the_next_is_tried(ambrosia):  # noqa: F811
    """The west's was sunk: from its shore the party goes all the way to the south's."""
    ambrosia.party.members[0].keys = 1
    put(ambrosia, WEST_SHORE, ("pirate", *SOUTH))
    book = everything()
    book.note_pirates(AMBROSIA, {WEST}, ())
    end, _, squares = go_on(ambrosia, POND, book)
    assert end == Done() and squares[-1] == POND


def test_with_none_left_there_is_no_way(ambrosia):  # noqa: F811
    ambrosia.party.members[0].keys = 1
    put(ambrosia, (15, 58))
    book = everything()
    book.note_pirates(AMBROSIA, {WEST, SOUTH}, ())  # and the north's is behind two doors
    assert go_on(ambrosia, POND, book)[:2] == (Failed("no way"), [])


def test_a_head_wind_is_no_reason_to_go_by_a_pirate(ambrosia, full):  # noqa: F811
    """Aboard before the water door, with the way out a few squares on, the
    wind against it and the pirate beyond the door in reach: it waits for the
    wind. To land, walk to the pirate's shore and win its ship is no way round."""
    pirate, ship = (38, 61), (41, 61)
    put(ambrosia, ship, ("pirate", *pirate))
    ambrosia.party.transport, ambrosia.party.wind_direction = Transport.SHIP, Direction.WEST
    ambrosia.party.members[0].keys = 1
    way = Go([POND], AMBROSIA)
    way.pirates = {pirate}
    sight = look(ambrosia.sm)
    assert ship in under_fire(sight, full)
    assert way.step(sight, full) == Press("space") and len(way._route) < 20
    ambrosia.party.wind_direction = Direction.EAST
    assert way.step(look(ambrosia.sm), full) == Press("left")


def test_the_doors_to_the_pirate_and_beyond_are_counted_together(ambrosia, full):  # noqa: F811
    """Two to the north bay, and one from it to the shrine."""
    way, sight = Go([INTELLIGENCE], AMBROSIA), look(ambrosia.sm)
    way.pirates = {NORTH}
    ambrosia.party.members[0].keys = 2
    assert way.step(look(ambrosia.sm), full) == Failed("no way")
    ambrosia.party.members[0].keys = 3
    assert way.step(look(ambrosia.sm), full) != Failed("no way") and NORTH in way._route
    assert sight.craft == Transport.FOOT


def test_on_sosaria_no_pirate_is_gone_to(play):  # noqa: F811
    """One beside the road, and no ship: the hunt brings one, not the walk."""
    put(play, (45, 18), ("pirate", 45, 16))
    assert go_on(play, FAWN, everything())[:2] == (Failed("no way"), [])


def test_a_pirate_is_dearer_than_any_way_without():
    assert PIRATE > DOOR * 12  # Ambrosia has a dozen doors


def test_a_way_by_a_pirate_keeps_its_price_only_while_the_pirate_is_there(full):  # noqa: F811
    way = (WEST_SHORE, WEST, "b", next((WEST[0] + dx, WEST[1] + dy) for dx, dy in BESIDE
                                      if full.tile(AMBROSIA, WEST[0] + dx, WEST[1] + dy) == "water"))  # fmt: skip
    assert price(full, AMBROSIA, way, pirates={WEST}) == PIRATE + 3
    assert price(full, AMBROSIA, way) == float("inf")
