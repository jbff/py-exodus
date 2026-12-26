"""A party on Ambrosia in trouble (py_exodus/player): the planner names an
errand of Sosaria, and the hands get there by the way out. And a won game is
told as won. In the real game."""
import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, START, TOP_LEVEL, Direction, Status
from py_exodus.entities.character import max_hp_at
from py_exodus.entities.stat_targets import stats_short
from py_exodus.hands import below, route, sea
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.eyes import look
from py_exodus.player.player import Player
from py_exodus.player.trips import Trips
from py_exodus.quest.book import Book
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot
from py_exodus.quest.fill import everything
from py_exodus.screens.final import CARD_PANELS, PANEL_Y
from tests.test_hands_ambrosia import AMBROSIA, POND, on_ambrosia
from tests.test_hands_castle import inside, ready  # noqa: F401
from tests.test_hands_go import assets, full, monsters, play  # noqa: F401

FRAME = 1 / 60


@pytest.fixture
def there(play, assets):  # noqa: F811
    """The party at the landing at level 9, with gold for a healer or a
    grocer, and a frigate by the shore; and its player."""
    on_ambrosia(play)
    for m in play.party.members:
        m.character.level, m.character.max_hp = 9, max_hp_at(9)
        m.hp, m.food, m.gold, m.mp = m.max_hp, 150, 500, 0
    play.party.dynamic_objects.append({"tile": "frigate", "x": POND[0], "y": POND[1] - 2})
    return play, Player(assets, everything())


def dead(party):
    party.members[0].hp, party.members[0].status = 0, Status.DEAD


def poison(party):
    party.members[0].status = Status.POISONED


def starve(party):
    for m in party.members:
        m.food = 5


def near_death(party):
    party.members[0].hp = 50


@pytest.mark.parametrize("trouble, wanted", ((dead, "alive"), (poison, "cured"), (starve, "food"), (near_death, "hp")))
def test_in_trouble_it_goes_to_sosaria_for_help(there, trouble, wanted):
    play, player = there  # noqa: F811
    trouble(play.party)
    errand = None
    for _ in range(20_000):
        player.step(play.sm)
        play.sm.update(FRAME)
        errand = errand or player.planner.errands[-1]
        if look(play.sm).map_id == SOSARIA:
            break
    assert errand.need == wanted and errand.spot.map_id not in (SOSARIA, AMBROSIA)  # a shop of a town
    assert look(play.sm).map_id == SOSARIA and (play.party.x, play.party.y) == START
    assert [c.result for c in player.choices if c.result.startswith("failed")] == []


@pytest.fixture
def stranded(play, assets):  # noqa: F811
    """The party as the whirlpool leaves it, with no ship and the game's own
    monsters, and one member poisoned; and its player."""
    on_ambrosia(play)
    play.screen._load_world_map()
    play.screen.random_encounters_enabled = True  # they move only with it; none is ever new here
    for m in play.party.members:
        m.character.level, m.character.max_hp = 9, 1000
        m.hp, m.food, m.gold, m.mp = m.max_hp, 500, 500, 0
    poison(play.party)
    return play, Player(assets, everything())


def play_on(play, player, looks=1_500):  # noqa: F811
    """Until the party is on Sosaria. The wind turns, as by the game's own clock."""
    winds = tuple(Direction)
    for _ in range(looks):
        play.party.wind_direction = winds[play.party.moves // 3 % len(winds)]
        player.step(play.sm)
        play.sm.update(FRAME)
        if look(play.sm).map_id == SOSARIA:
            return True
    return False


def test_with_no_ship_it_wins_one_from_a_pirate_and_comes_home(stranded):
    """What the hands see of the pirates, and where they are gone up to, are
    the hands' own wiring: no help from the test."""
    play, player = stranded  # noqa: F811
    assert play_on(play, player) and (play.party.x, play.party.y) == START
    assert [c.result for c in player.choices if c.result.startswith("failed")] == []


def test_with_no_way_out_known_it_waits_for_a_pirate(stranded):
    """None is in the notebook: turns pass, one comes into sight, and is gone up to."""
    play, player = stranded  # noqa: F811
    play.party.x, play.party.y = 15, 58  # where the shore is straight: a ship won cornerwise can be stepped onto
    monsters(play, ("pirate", 23, 61))
    player.book.note_pirates(AMBROSIA, sea.pirates(player.book, AMBROSIA), ())
    assert not look(play.sm).figures
    assert play_on(play, player) and (play.party.x, play.party.y) == START


def test_with_none_left_its_turns_still_pass(there):
    """Nothing comes, and no look is without an end."""
    play, player = there  # noqa: F811
    play.party.dynamic_objects.clear()
    player.book.note_pirates(AMBROSIA, sea.pirates(player.book, AMBROSIA), ())
    began = play.party.moves
    for _ in range(400):
        player.step(play.sm)
        play.sm.update(FRAME)
    assert play.party.moves - began > 100


def test_a_gate_of_sosaria_is_none_on_ambrosia(there, full):  # noqa: F811
    """Where a town of Sosaria has its gate, Ambrosia has none to go back into."""
    play, player = there  # noqa: F811
    play.party.x, play.party.y = next(at for at in full.ways_in(MAP_NAME_TO_ID["LCB"]))
    assert "at_gate" not in player._view(play.sm, look(play.sm)).signals


def test_a_won_game_is_told_as_won(ready, assets):  # noqa: F811
    """The game sets its flag as the fourth Card goes in: the errand is done,
    and so is the quest."""
    for m, short in zip(ready.party.members, stats_short(ready.party.members)):
        m.character.level = TOP_LEVEL
        for stat, points in short.items():
            setattr(m.character, stat, getattr(m, stat) + points)
        m.mp = m.max_mp
    inside(ready, (CARD_PANELS["love"][0], PANEL_Y))
    player, answer = Player(assets, everything()), None
    for _ in range(20_000):
        answer = player.step(ready.sm)
        ready.sm.update(FRAME)
        if answer in (Done(), Failed("over")):
            break
    assert ready.party.exodus_defeated and answer == Done()
    assert (player.choices[-1].way, player.choices[-1].result) == ("enter_castle", "done")
    assert player.step(ready.sm) == Done()


def test_the_dead_are_told_as_over(there):
    play, player = there  # noqa: F811
    player.step(play.sm)
    for m in play.party.members:
        m.hp, m.status = 0, Status.DEAD
    assert player.step(play.sm) == Failed("over") == player.step(play.sm)


def test_from_ambrosia_the_way_to_a_place_on_sosaria_is_priced_with_the_way_out(play, full):  # noqa: F811
    """Seed 1018 (2026-12-25): on foot on Ambrosia with no ship known, a
    healer on the mainland was priced as from Ambrosia's door. The way out
    counts: the hands' own way to it by a ship they know of, and with none
    nothing is known, so the table's figure stands (Costs.travel)."""
    on_ambrosia(play)
    book, healer = Book(), Spot(MAP_NAME_TO_ID["BRITISH"], 46, 26)
    trips = Trips(full, load(), book=book)
    assert trips.below(look(play.sm), healer) is None  # on foot, and the way out lies in the water
    book.note_ships(AMBROSIA, (), {(POND[0], POND[1] - 2)})
    by_ship = trips.below(look(play.sm), healer)
    assert by_ship is not None and 0 < by_ship < 20  # to the frigate by the shore, aboard, and out
    assert trips.below(look(play.sm), Spot(AMBROSIA, 6, 6)) is None  # a shrine: nothing to leave


def test_from_ambrosia_a_place_in_a_dungeon_is_priced_with_the_way_down_to_it_too(play, full):  # noqa: F811
    """It was priced as if it stood at the dungeon's door."""
    on_ambrosia(play)
    book = Book()
    book.note_ships(AMBROSIA, (), {(POND[0], POND[1] - 2)})
    trips, sight = Trips(full, load(), book=book), look(play.sm)
    rod = next(s for s in everything().spots("rod:kings") if s.z == 0)
    door = Spot(rod.map_id, 1, 1)
    x, y = next(iter(full.ways_in(rod.map_id)))
    sail = trips.below(sight, Spot(SOSARIA, x, y))
    way = below.find(full.levels, rod.map_id, (1, 1, 0, "east"), [tuple(rod[1:])], sight.members)
    assert trips.below(sight, door) == sail and trips.below(sight, rod) >= sail + len(way.squares)


def test_the_way_out_of_ambrosia_is_looked_for_once_a_look(play, full, monkeypatch):  # noqa: F811
    """The same for every place of Sosaria: it was found anew for each one asked about."""
    on_ambrosia(play)
    trips, find, looked = Trips(full, load()), route.find, []
    monkeypatch.setattr(route, "find", lambda *a, **k: looked.append(a) or find(*a, **k))
    sight = look(play.sm)
    assert trips.below(sight, Spot(SOSARIA, 44, 20)) is trips.below(sight, Spot(SOSARIA, 10, 10)) is None and len(looked) == 1
    trips.below(look(play.sm), Spot(SOSARIA, 44, 20))
    assert len(looked) == 2
