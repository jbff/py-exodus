"""One way over land and sea (hands/go.py, hands/route.py, hands/sea.py), and
the ships the notebook holds, in the real game."""
import importlib.util
from pathlib import Path

import pytest

from py_exodus.constants import SOSARIA, START, Direction, Transport
from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.hands import go as go_module
from py_exodus.hands import sea
from py_exodus.hands.answers import STANDING, Do, Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import to_a_chest
from py_exodus.hands.fire import under_fire
from py_exodus.hands.go import NO_HEADWAY, Go
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.keyboard import press
from py_exodus.hands.order import Order, Walk
from py_exodus.hands.route import Ways, find, price
from py_exodus.player.player import Player
from py_exodus.player.view import view
from py_exodus.quest import fill
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot
from py_exodus.world.grounds import circuit, landmass
from tests.quest_helpers import YEW_GATE, gate
from tests.test_hands_go import assets, full, let_run, monsters, play, town, walk  # noqa: F401

FAWN = gate("FAWN")  # on an isle, and so is the frigate's bay on the mainland's shore
BAY = (45, 17)
OPEN_SEA = (50, 12)  # no land beside it
ISLE = (30, 1)  # the sea beside Fawn
FAR = (5, 60)  # for the whirlpool
SAILS = {"up": "north", "down": "south", "left": "west", "right": "east"}
SEA_DAY = Path(__file__).parent.parent / "scripts" / "watch_sea.py"


@pytest.fixture
def bay(play):  # noqa: F811
    """The party beside the castle, a frigate in the bay, the whirlpool far
    away, and a wind that is against no heading but south."""
    play.party.x, play.party.y = START
    play.party.dynamic_objects = [{"tile": "frigate", "x": BAY[0], "y": BAY[1]}]
    play.party.wind_direction = Direction.SOUTH
    play.screen.whirlpool.x, play.screen.whirlpool.y = FAR
    return play


def aboard(play, at):  # noqa: F811
    play.party.transport, play.party.dynamic_objects = Transport.SHIP, []
    play.party.x, play.party.y = at


def trip(goal, ships=(BAY,)):
    way = Go([goal], SOSARIA)
    way.ships = set(ships)
    return way


def noting(play, way, book, then=lambda turn: None):  # noqa: F811
    """Before each look: the hands' note-taker, and what the test does."""

    def before(turn):
        then(turn)
        sea.note(look(play.sm), book)
        way.ships = {(s.x, s.y) for s in book.ships(SOSARIA)}

    return before


# --- the wind --------------------------------------------------------------------


@pytest.mark.parametrize("key", SAILS)
def test_the_picture_names_the_heading_the_game_refuses(play, key):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = Direction[SAILS[key].upper()]
    assert look(play.sm).wind == SAILS[key]
    press(play.sm, key)
    assert (play.party.x, play.party.y) == OPEN_SEA
    press(play.sm, next(other for other in SAILS if other != key))
    assert (play.party.x, play.party.y) != OPEN_SEA


def test_in_a_calm_there_is_no_wind(play):  # noqa: F811
    play.party.wind_direction = None
    assert look(play.sm).wind is None


# --- the ships in the notebook -----------------------------------------------------


def test_a_ship_seen_is_held_until_its_square_is_seen_empty():
    book = Book()
    book.note_ships(SOSARIA, {(1, 1), (2, 2)}, {(2, 2)})
    book.note_ships(SOSARIA, {(9, 9)}, ())  # out of sight it stays
    assert book.ships(SOSARIA) == (Spot(SOSARIA, 2, 2),)
    book.note_ships(SOSARIA, {(2, 2)}, ())
    assert book.ships(SOSARIA) == ()
    book.note_ships(SOSARIA, {(2, 2)}, {(2, 2)})  # and it may come back
    assert book.ships(SOSARIA) == (Spot(SOSARIA, 2, 2),)


def test_ships_are_kept_by_map_and_saved():
    book = Book()
    book.note_ships(SOSARIA, (), {(2, 2), (1, 1)})
    book.note_ships(MAP_NAME_TO_ID["AMBROSIA"], (), {(3, 3)})
    again = Book.from_dict(book.to_dict())
    assert again.ships(SOSARIA) == book.ships(SOSARIA) == (Spot(SOSARIA, 1, 1), Spot(SOSARIA, 2, 2))
    assert [s[1:3] for s in again.ships(MAP_NAME_TO_ID["AMBROSIA"])] == [(3, 3)]


def test_a_book_from_before_there_were_ships_loads():
    old = Book().to_dict()
    del old["ships"]
    assert Book.from_dict(old).ships(SOSARIA) == ()


def test_a_ship_come_or_gone_does_not_make_the_planner_try_again_what_failed():
    book = Book()
    book.note_ships(SOSARIA, (), {(2, 2)})
    book.note_ships(SOSARIA, {(2, 2)}, ())
    assert book.changes == 0


# --- is there a ship ----------------------------------------------------------------


def knows(*ships):
    book = Book()
    book.note_ships(SOSARIA, (), set(ships))
    return book


@pytest.mark.parametrize("ships, has", [((), False), ((BAY,), True), ((OPEN_SEA,), False), ((ISLE,), False), ((ISLE, BAY), True)])
def test_a_ship_is_one_the_party_can_walk_to_and_step_onto(bay, full, ships, has):  # noqa: F811
    sight, book = look(bay.sm), knows(*ships)
    assert sea.has_ship(sight, full, book) == has
    assert any(find(full, SOSARIA, START, [ship], ships=set(ships)) for ship in ships) == has  # as Go finds it


def test_aboard_it_has_one(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    assert sea.has_ship(look(play.sm), full, Book())


def test_standing_on_it_too(bay, full):  # noqa: F811
    bay.party.x, bay.party.y = OPEN_SEA
    assert sea.has_ship(look(bay.sm), full, knows(OPEN_SEA))


def test_in_a_town_the_ship_outside_counts(bay, full):  # noqa: F811
    """Or the need of one would come and go at every gate."""
    town(bay, MAP_NAME_TO_ID["BRITISH"], (32, 60))
    assert sea.has_ship(look(bay.sm), full, knows(BAY))
    assert not sea.has_ship(look(bay.sm), full, knows(ISLE))


def test_the_land_is_walked_over_once_for_as_long_as_it_is_the_same(bay, assets, monkeypatch):  # noqa: F811
    chart, walks = Chart.full(assets), []
    walk_over = chart.walks
    monkeypatch.setattr(chart, "walks", lambda *a: walks.append(a) or walk_over(*a))
    once = 0
    for x in range(40, 45):
        bay.party.x = x
        assert sea.has_ship(look(bay.sm), chart, knows(BAY))
        once = once or len(walks)
    assert len(walks) == once > 0
    chart._put(SOSARIA, 43, 17, "water")  # the land is another now
    sea.has_ship(look(bay.sm), chart, knows(BAY))
    assert len(walks) > once


def test_the_planner_is_told_at_the_first_look(bay, assets):  # noqa: F811
    player = Player(assets, Book())
    bay.party.x, bay.party.y = 41, 17
    assert BAY in {(f.x, f.y) for f in look(bay.sm).figures}
    assert player._view(bay.sm, look(bay.sm)).ship
    assert Book.from_dict(player.to_dict()["book"]).ships(SOSARIA) == (Spot(SOSARIA, *BAY),)
    bay.party.dynamic_objects = []
    assert not player._view(bay.sm, look(bay.sm)).ship


# --- the way ------------------------------------------------------------------------


def test_by_land_to_the_ship_over_the_sea_and_by_land_again(bay, full):  # noqa: F811
    end, keys, squares = walk(bay, trip(FAWN), full)
    assert end == Done() and squares[-1] == FAWN
    assert [k for k in keys if k in "bx"] == ["b", "x"]
    assert squares[keys.index("b")] == BAY and bay.party.transport == Transport.FOOT


def test_by_land_if_there_is_any_way_by_land(bay, full):  # noqa: F811
    with_one = walk(bay, trip(YEW_GATE), full)
    bay.party.x, bay.party.y = START
    without = walk(bay, trip(YEW_GATE, ()), full)
    assert with_one == without and with_one[0] == Done()


@pytest.mark.parametrize("ships", [(), (OPEN_SEA,), (ISLE,)])
def test_with_no_ship_to_step_onto_there_is_no_way(bay, full, ships):  # noqa: F811
    assert walk(bay, trip(FAWN, ships), full)[:2] == (Failed("no way"), [])


def test_from_aboard_it_lands_where_the_whole_way_left_is_cheapest(play, full):  # noqa: F811
    aboard(play, ISLE)
    end, keys, squares = walk(play, trip(YEW_GATE, ()), full)
    left = squares[keys.index("x")]
    costs = {}
    for at in ((x, y) for x in range(20, 46) for y in range(12)):
        if at != ISLE and full.open_to(SOSARIA, *at, Transport.SHIP):
            sailed, walked = find(full, SOSARIA, ISLE, [at], craft="ship"), find(full, SOSARIA, at, [YEW_GATE])
            if sailed and walked:
                costs[at] = len(sailed.squares) + 1 + len(walked.squares)
    assert end == Done() and keys.count("x") == 1 and "b" not in keys
    assert costs[left] == min(costs.values()) == len(keys)


def test_a_ship_sails_round_another(full):  # noqa: F811
    line = find(full, SOSARIA, (50, 12), [(52, 12)], craft="ship").squares
    assert line == ((51, 12), (52, 12))
    assert price(full, SOSARIA, line, craft="ship", ships={(51, 12)}) == float("inf")
    assert find(full, SOSARIA, (50, 12), [(52, 12)], craft="ship", ships={(51, 12)}).steps == 4


def test_a_voyage_is_priced_as_it_was_found(full):  # noqa: F811
    way = {"ships": {BAY}, "wary": {(48, 10)}, "dear": {(46, 14)}, "fire": {(40, 1)}}
    route = find(full, SOSARIA, START, [FAWN], **way)
    assert price(full, SOSARIA, route.squares, **way) == route.steps
    assert price(full, SOSARIA, route.squares) == float("inf")  # the ship is gone


def test_the_sea_is_looked_over_only_when_a_route_is_chosen(bay, full, monkeypatch):  # noqa: F811
    looked = []
    monkeypatch.setattr(go_module, "Ways", lambda *a, **how: looked.append(how["ships"]) or Ways(*a, **how))
    end, keys, _ = walk(bay, trip(FAWN), full)
    assert end == Done() and len(keys) > 30 and "space" not in keys and "down" not in keys
    assert looked == [{BAY}]  # the town is on another land: no way there by land is looked for


# --- a fight on the way ---------------------------------------------------------------


@pytest.mark.parametrize("key", ["b", "x"])
@pytest.mark.parametrize("after", [False, True])
def test_a_fight_beside_a_change_of_craft_changes_nothing(bay, full, key, after):  # noqa: F811
    monsters(bay)
    way, fought = trip(FAWN), []

    def before(turn):
        let_run(bay)
        # The key is due next once this look's step is made; or was the last one pressed.
        due = way._route[1:2] == (key,)
        pressed = way._route[:1] == (key,)
        if not fought and (pressed if after else due):
            fought.append(turn)
            bay.screen._trigger_combat("serpent")
            let_run(bay)

    end, keys, squares = walk(bay, way, full, before)
    assert fought and end == Done() and squares[-1] == FAWN
    assert [k for k in keys if k in "bx"] == ["b", "x"]


# --- the ship is gone ------------------------------------------------------------------


def test_the_ship_it_remembers_is_gone_and_the_walk_ends(bay, full):  # noqa: F811
    bay.party.dynamic_objects = []
    bay.party.x, bay.party.y = 37, 24  # it can't be seen from here
    book, way = knows(BAY), trip(FAWN)
    assert BAY not in look(bay.sm).seen
    end, keys, _ = walk(bay, way, full, noting(bay, way, book))
    assert end == Failed("no way") and 0 < len(keys) < 15
    assert book.ships(SOSARIA) == () and not sea.has_ship(look(bay.sm), full, book)


def test_taken_from_under_the_party_before_it_goes_aboard(bay, full):  # noqa: F811
    way, book = trip(FAWN), knows(BAY)

    def whirl(turn):
        if (bay.party.x, bay.party.y) == BAY:
            bay.party.dynamic_objects = []

    end, keys, _ = walk(bay, way, full, noting(bay, way, book, whirl))
    assert end == Failed("no way") and "b" not in keys


def test_with_the_near_one_gone_it_goes_to_the_other(bay, full):  # noqa: F811
    other = next(at for at in ((46, y) for y in range(9, 17)) if full.open_to(SOSARIA, *at, Transport.SHIP)
                 and full.open_to(SOSARIA, at[0] - 1, at[1], Transport.FOOT))
    bay.party.dynamic_objects = [{"tile": "frigate", "x": other[0], "y": other[1]}]
    way = trip(FAWN)
    end, keys, squares = walk(bay, way, full, noting(bay, way, knows(BAY, other)))
    assert end == Done() and squares[keys.index("b")] == other


@pytest.mark.parametrize("gone", [((53, 33), (53, 32)), ((53, 33),), ((53, 32),)])
def test_a_way_on_foot_over_ships_is_no_way_once_one_of_them_is_gone(bay, full, gone):  # noqa: F811
    """Discovery seed 1079, 2026-12-25: off its own ship to walk ashore over
    two that lay there no more, and the whirlpool took its own meanwhile."""
    two = ((53, 33), (53, 32))
    aboard(bay, (55, 41))
    bay.party.dynamic_objects = [{"tile": "frigate", "x": x, "y": y} for x, y in two if (x, y) not in gone]
    way, book = trip((45, 18), two), knows(*two)
    assert way.step(look(bay.sm), full) == Press("up") and way._route[8:13] == ((53, 34), "x", *two, (52, 32))
    end, keys, squares = walk(bay, way, full, noting(bay, way, book))
    assert end == Done() and keys.count("x") == 1 and len(keys) == len(squares) - 1 == len(set(squares))  # never at the water


# --- the wind on the way ----------------------------------------------------------------


def test_against_the_wind_it_takes_another_heading_that_is_as_close(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    goal = (OPEN_SEA[0] + 2, OPEN_SEA[1] + 2)
    plain = Go([goal], SOSARIA).step(look(play.sm), full).key
    play.party.wind_direction = Direction[SAILS[plain].upper()]
    assert Go([goal], SOSARIA).step(look(play.sm), full) == Press({"right": "down", "down": "right"}[plain])


def test_with_no_heading_as_close_it_waits_for_the_wind(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = Direction.EAST
    play.screen.whirlpool.x, play.screen.whirlpool.y = 5, 40  # out of sight: with it in sight the ship does not wait

    def turns(turn):
        if turn == 5:
            play.party.wind_direction = Direction.NORTH

    end, keys, _ = walk(play, trip((53, 12), ()), full, turns)
    assert end == Done() and keys == ["space"] * 5 + ["right"] * 3


def test_the_winds_turns_do_not_count_against_its_patience(play, full):  # noqa: F811
    """User, 2026-12-21: 4 legs of 80 were given up for bad wind alone."""
    aboard(play, OPEN_SEA)
    play.party.wind_direction = None
    held = NO_HEADWAY + 10

    def turns(turn):
        if turn == held:
            play.party.wind_direction = Direction.NORTH

    end, keys, _ = walk(play, trip((53, 12), ()), full, turns)
    assert end == Done() and keys == ["space"] * held + ["right"] * 3


@pytest.mark.parametrize("off, key", [((3, 0), "right"), ((0, -1), "up"), ((-2, 0), "left"), ((4, 0), ""), ((2, 2), "")])
def test_in_a_calm_it_fires_at_a_monster_in_line(play, full, off, key):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = None
    monsters(play, ("pirate", OPEN_SEA[0] + off[0], OPEN_SEA[1] + off[1]))
    answer = trip((53, 12), ()).step(look(play.sm), full)
    assert answer == (Do("f", (("fire:direction", key),)) if key else Press("space"))


def test_the_shot_is_the_games_own(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = None
    monsters(play, ("serpent", OPEN_SEA[0] + 3, OPEN_SEA[1]))
    shots = []
    play.screen._fire_cannons = shots.append
    play.screen._update_creatures = lambda: None
    with pytest.raises(AssertionError, match="no end after 3 keys"):  # the calm goes on
        walk(play, trip((53, 12), ()), full, limit=3)
    assert shots and set(shots) == {Direction.EAST}


def test_while_the_wind_blows_it_does_not_fire(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = Direction.EAST
    monsters(play, ("serpent", OPEN_SEA[0], OPEN_SEA[1] - 2))
    assert isinstance(trip((53, 12), ()).step(look(play.sm), full), Press)


def test_against_the_wind_in_a_shots_reach_it_sails_on_another_way(play, full):  # noqa: F811
    aboard(play, OPEN_SEA)
    play.party.wind_direction = Direction.EAST
    monsters(play, ("pirate", OPEN_SEA[0] - 2, OPEN_SEA[1]))
    sight = look(play.sm)
    assert OPEN_SEA in under_fire(sight, full)
    answer = trip((53, 12), ()).step(sight, full)
    assert isinstance(answer, Press) and answer.key in ("up", "down", "left")


def test_from_aboard_it_lands_for_a_chest_on_the_shore(play, full):  # noqa: F811
    """What a monster beaten along the coast leaves."""
    aboard(play, BAY)
    monsters(play)
    play.screen.whirlpool.x, play.screen.whirlpool.y = FAR
    chest = next((x, y) for x in range(43, 48) for y in range(15, 20) if full.tile(SOSARIA, x, y) == "grass")
    play.party.dynamic_objects = [{"tile": "chest", "x": chest[0], "y": chest[1]}]
    route = to_a_chest(look(play.sm), full)
    assert "x" in route.squares and route.squares[-1] == chest
    assert "chest" in view(look(play.sm), play.party, full).signals
    hands = Hands(full, Book())
    hands.give(Order("open_hand", "opened", None))
    for _ in range(4000):
        end = hands.step(play.sm)
        if isinstance(end, (Done, Failed)):
            break
        play.sm.update(1 / 60)
    assert end == Done() and play.party.transport == Transport.FOOT
    assert not any(o["tile"] == "chest" for o in play.party.dynamic_objects)


def test_it_does_not_leave_its_ship_for_a_chest_with_the_whirlpool_in_sight(play, full):  # noqa: F811
    """Seeds 947 and 959 (2026-12-24): ashore for one chest on an isle of two
    squares, the whirlpool beside the ship; it sank it that same turn, and
    the party stood there to the end. Nor on the mainland, nor when it only
    comes in sight on the way."""
    order = Order("open_hand", "opened", None)

    def goes(whirl):
        play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
        sight = look(play.sm)
        way = to_a_chest(sight, full)
        assert ("chest" in view(sight, play.party, full).signals) is (way is not None)
        assert isinstance(JOBS["open_hand"](order, sight, full), Walk) is (way is not None)
        return way

    monsters(play)
    land = next((x, y) for x in range(43, 48) for y in range(15, 20) if full.tile(SOSARIA, x, y) == "grass")
    for ship, chest in (((21, 44), (20, 44)), (BAY, land)):
        aboard(play, ship)
        play.party.dynamic_objects = [{"tile": "chest", "x": chest[0], "y": chest[1]}]
        assert goes(FAR).squares[-1] == chest and "x" in goes(FAR).squares
        assert goes((ship[0], ship[1] + 5)) is None and goes((ship[0], ship[1] + 1)) is None
    aboard(play, (21, 44))
    play.party.dynamic_objects = [{"tile": "chest", "x": 20, "y": 44}]
    play.party.transport = Transport.FOOT  # ashore already: it has no ship to stay on
    play.party.x = 19
    assert goes((21, 43)) is not None


@pytest.mark.parametrize("does, spot, moored, whirl, lands", [
    ("talk", MAP_NAME_TO_ID["FAWN"], (28, 3), (26, 3), False),  # seed 1605 (2026-12-26): the ship was sunk, and the party stood on the isle to the end
    ("talk", MAP_NAME_TO_ID["FAWN"], (28, 3), (28, 6), False),
    ("talk", MAP_NAME_TO_ID["FAWN"], (28, 3), FAR, True),
    ("talk", MAP_NAME_TO_ID["DEATH"], (59, 33), (59, 35), False),  # seed 1735
    ("talk", MAP_NAME_TO_ID["DEATH"], (57, 41), (60, 43), False),  # seed 1724
    ("talk", MAP_NAME_TO_ID["LCB"], BAY, (47, 17), True),  # the mainland: whoever loses the ship there is not cut off
])  # fmt: skip
def test_no_ship_is_left_for_an_isle_with_the_whirlpool_in_sight(play, full, does, spot, moored, whirl, lands):  # noqa: F811
    """The user (2026-12-26): the rule of the digs, for every isle with no moongate."""
    aboard(play, moored)
    monsters(play)
    play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
    hands = Hands(full, fill.everything())
    hands.give(Order(does, "learn", Spot(spot, 1, 1)))
    assert hands.step(play.sm) == (Press("x") if lands else Failed("by the whirlpool"))


def test_nor_for_prey_on_an_isle(play, full):  # noqa: F811
    """Seed 1735 again: refused at the town it hunted on the same isle, and lost the ship so."""
    aboard(play, (59, 36))
    monsters(play, ("orc", 57, 36))
    play.party.wind_direction = Direction.NORTH
    play.screen.whirlpool.x, play.screen.whirlpool.y = 61, 38
    way = trip((58, 36), ())
    for grounds, answer in ((fill.everything().grounds(), Failed("by the whirlpool")), (frozenset(), Press("x"))):
        way.grounds = grounds
        assert way.step(look(play.sm), full) == answer
    assert "by the whirlpool" in STANDING  # about this square, not the place it goes to


def test_nor_is_a_chest_on_an_isle_chosen_then(play, full):  # noqa: F811
    """Discovery seed 1787 (2026-12-26): refused at the step off its ship, it
    chose the chest again a square on, for 37 turns, beside the whirlpool."""
    aboard(play, (59, 36))
    monsters(play)
    play.party.dynamic_objects = [{"tile": "chest", "x": 58, "y": 36}]
    book = fill.everything()
    for whirl, chosen in (((62, 39), False), (FAR, True)):
        play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
        sight = look(play.sm)
        assert ("chest" in view(sight, play.party, full, book=book).signals) is chosen
        order = Order("open_hand", "opened", None)
        assert isinstance(JOBS["open_hand"](order, sight, full), Done) is not chosen


def test_home_from_an_isle(play, full):  # noqa: F811
    """Seeds 3 and 98 (2026-12-21), the two losses of 100 games: after the
    dig the party rested some 460 turns on the isle, its ship was gone, and
    it starved there. The planner sends it home first (go_home)."""
    play.party.x, play.party.y = 33, 3
    monsters(play)
    play.screen.whirlpool.x, play.screen.whirlpool.y = FAR
    play.party.dynamic_objects = [{"tile": "frigate", "x": 34, "y": 3}]
    mainland, book = landmass(full, START), Book()
    hands = Hands(full, book)
    hands.give(Order("go_home", "ashore", Spot(SOSARIA, *circuit((33, 3)).start)))
    for _ in range(20000):
        end = hands.step(play.sm)
        if isinstance(end, (Done, Failed)):
            break
        play.sm.update(1 / 60)
    assert end == Done() and (play.party.x, play.party.y) in mainland


def test_with_no_ship_it_rests_on_the_isle(play, full):  # noqa: F811
    play.party.x, play.party.y = 33, 3
    monsters(play)
    for m in play.party.members:
        m.hp = m.max_hp - 5
    hands = Hands(full, Book())
    hands.give(Order("rest", "hp", None, 100))
    assert hands.step(play.sm) == Press("space")


# --- the whirlpool ------------------------------------------------------------------------


@pytest.mark.parametrize("whirl", [(OPEN_SEA[0] - 1, OPEN_SEA[1]), (OPEN_SEA[0] - 2, OPEN_SEA[1])])
def test_held_by_the_wind_it_waits_with_the_whirlpool_in_sight_only_when_no_way_is_left(play, full, whirl):  # noqa: F811
    """Discovery seed 1005, level 1: aboard beside it, nine turns passed for
    the wind, until it drifted onto the ship. Randomish 82: three turns
    passed two squares from it. TFCW 3203: in a calm every errand failed
    there, and no turn was ever passed (the user, 2026-12-27)."""
    aboard(play, OPEN_SEA)
    play.party.wind_direction = Direction.EAST
    play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
    answer = trip((53, 12), ()).step(look(play.sm), full)
    assert isinstance(answer, Press) and answer.key != "space"  # another way round, however long
    play.party.wind_direction = None
    assert trip((53, 12), ()).step(look(play.sm), full) == Press("space")  # in a calm there is none


@pytest.mark.parametrize("wind, whirl", [(None, (3, 0)), (Direction.EAST, (1, 0))])
def test_kept_from_the_only_ship_by_the_whirlpool_it_waits(bay, full, wind, whirl):  # noqa: F811
    """Ashore on an isle every errand would have no way, and no turn would be
    passed: as aboard, it waits for the wind (the user, 2026-12-27)."""
    bay.party.wind_direction = wind
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = BAY[0] + whirl[0], BAY[1] + whirl[1]
    assert trip(FAWN, {BAY}).step(look(bay.sm), full) == Press("space")
    assert trip(FAWN, ()).step(look(bay.sm), full) == Failed("no way")


def test_it_keeps_off_the_whirlpool_and_the_squares_round_it(play, full):  # noqa: F811
    aboard(play, (50, 12))
    play.party.wind_direction = Direction.SOUTH
    play.screen.whirlpool.x, play.screen.whirlpool.y = 53, 11
    end, _, squares = walk(play, trip((56, 1), ()), full)
    assert end == Done() and min(max(abs(x - 53), abs(y - 11)) for x, y in squares) > 1


def test_past_it_when_there_is_no_way_round(play, full):  # noqa: F811
    aboard(play, (50, 12))
    play.party.wind_direction = Direction.WEST
    play.screen.whirlpool.x, play.screen.whirlpool.y = 53, 11
    assert walk(play, trip((53, 12), ()), full)[0] == Done()


def test_into_it_when_it_is_the_goal(play, full):  # noqa: F811
    aboard(play, (50, 11))
    play.party.wind_direction = Direction.WEST
    play.screen.whirlpool.x, play.screen.whirlpool.y = 53, 11
    way = trip((53, 11), ())
    keys = []
    for _ in range(3):
        answer = way.step(look(play.sm), full)
        keys.append(answer.key)
        press(play.sm, answer.key)
    assert keys == ["right"] * 3 and str(play.screen.map_id) == str(MAP_NAME_TO_ID["AMBROSIA"])


# --- the sea day -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def day():
    spec = importlib.util.spec_from_file_location("watch_sea_script", SEA_DAY)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


#: But for the one with a fight before every key: that takes a minute.
@pytest.mark.parametrize("n", [n for n in range(1, 16) if n != 6])
def test_the_sea_day(day, assets, full, monkeypatch, n):  # noqa: F811
    monkeypatch.setitem(day.JOBS, day.TO, day._to)
    trial = next(t for t in day.trials(full) if t.n == n)
    assert day.play(trial, 0, assets, lambda sm, pressed: None)[1] == []


@pytest.mark.parametrize("phase", (0, 11))
def test_to_the_snake_and_home_by_moongate(day, assets, monkeypatch, phase):  # noqa: F811
    """The hands themselves, with no ship and the game's own monsters."""
    monkeypatch.setitem(day.JOBS, day.TO, day._to)
    line, came_home = day.by_gate(phase, assets, lambda sm, pressed: None)
    assert came_home, line
