"""Going somewhere below ground (py_exodus/hands/go.py over below.py): in
the real game, under the hands, with the plainest job there can be."""
import random

import pytest

from py_exodus.constants import SOSARIA, Direction, Transport
from py_exodus.hands import below
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.go import KEYS, NO_HEADWAY
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, Walk, enter
from py_exodus.quest.view import Spot
from py_exodus.ui.text_log import shared_history
from py_exodus.world.dungeon import FOUNTAIN_TILES, NO_LADDER, NO_STEP, SAYS
from py_exodus.world.map import DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import ENTRY, PERINIAN_DOOR, PERINIAN_FOUNTAIN, PERINIAN_ROD
from tests.test_game_loop import _build_test_party
from tests.test_hands_eyes import PERINIAN, light
from tests.test_hands_eyes import below as underground
from tests.test_hands_lord_british import run
from tests.test_hands_shops import YEW as YEW_GROCER

ROD = PERINIAN_ROD  # a rod of Kings on Perinian's level 1
FOUNTAIN = PERINIAN_FOUNTAIN  # the healing fountain, on level 2
DOOR_BELOW = (12, 1, 0)  # a door of level 1, in a passage west to east


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    return begun(assets)


def begun(assets):
    """A game on Sosaria where nothing roams or attacks."""
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    session.screen.random_encounters_enabled = False
    return session


class Dice(random.Random):
    """A dungeon's dice that always roll the same: 0 never starts a fight
    and dodges every trap, 129 starts one (DungeonState._encounter_roll)."""

    def __init__(self, roll=0):
        super().__init__()
        self.roll = roll

    def randint(self, a, b):
        return self.roll


def to(order, sight, chart):
    """A job for these tests, the plainest there can be: be on the order's
    spot; one on Sosaria is anywhere out there."""
    way = enter(order, sight, chart)
    spot = order.spot
    if way or sight.place != "dungeon" or (sight.x, sight.y, sight.level) == spot[1:]:
        return way or Done()
    return Walk(spot.map_id, (spot[1:],))


@pytest.fixture
def deep(assets):
    """A map in the head of its own: these tests write on it."""
    return Chart.full(assets)


@pytest.fixture
def sent(monkeypatch, deep):
    monkeypatch.setitem(JOBS, "to", to)

    def send(spot):
        hands = Hands(deep)
        hands.give(Order("to", "", spot))
        return hands

    return send


def stand(play, at, facing="east", fights=False):
    """In Perinian as if the party had walked there, in the dark."""
    screen = underground(play)
    state = screen.state
    state.x, state.y, state.z, state.dir = *at, Direction[facing.upper()]
    play.party.dungeon_level = state.z
    state.rng = random.Random(1) if fights else Dice()
    return screen


def spoken(play, since=0):
    return shared_history(play.party).since(since)


def test_into_a_dungeon_by_its_door_and_on_in_the_dark(play, sent, deep):
    """Going in is the same for every job: to the door, E; then the walk.
    It lights nothing and passes no turn."""
    door = deep.ways_in(PERINIAN)[0]
    assert door == (PERINIAN_DOOR.x, PERINIAN_DOOR.y)
    play.party.x, play.party.y = next(
        (door[0] + dx, door[1] + dy) for dx, dy in KEYS if deep.open_to(SOSARIA, door[0] + dx, door[1] + dy, Transport.FOOT)
    )
    for member in play.party.members:
        member.torches = 5
    hands = sent(ROD)
    end, keys = run(play, hands)
    sight = look(play.sm)
    assert end == Done() and (sight.map_id, sight.x, sight.y, sight.level) == ROD
    assert keys[1] == "e" and keys.count("e") == 1 and not {"i", "space"} & set(keys)
    assert not sight.lit and [m.torches for m in play.party.members] == [5] * 4
    assert NO_STEP not in spoken(play) and "NOT HERE!" not in spoken(play)


def test_no_turn_is_made_on_a_door(play, sent, deep):
    """Standing on one, facing away from the way to go: it backs out."""
    stand(play, DOOR_BELOW, "west")
    route = below.find(deep.levels, PERINIAN, (*DOOR_BELOW, "west"), [ROD[1:]], look(play.sm).members)
    end, keys = run(play, sent(ROD))
    assert end == Done() and keys[0] == "down" and "NOT HERE!" not in spoken(play)
    moves = [key for key in keys if key != "escape"]  # the rod's question, closed
    assert len(moves) == route.steps and keys.count("escape") == 1


def test_down_a_ladder_and_an_outside_goal_walks_out_first(play, sent, deep):
    stand(play, ENTRY[:3])
    end, keys = run(play, sent(FOUNTAIN))
    assert end == Done() and keys.count("d") == 1 and keys[-1] == "escape"  # the fountain's question, closed
    assert (play.screen.state.x, play.screen.state.y, play.screen.state.z) == FOUNTAIN[1:]
    # An order for a town: out of the dungeon first, as out of another town.
    out = below.find(deep.levels, PERINIAN, (*FOUNTAIN[1:], look(play.sm).facing), below.way_out(deep.levels, PERINIAN), ())
    hands = Hands(deep)
    hands.give(Order("buy", "food", YEW_GROCER, 500, shop="grocer"))
    end, keys = run(play, hands, upto=out.steps)
    assert end is None and look(play.sm).place == "surface"
    # In the dark all the way: no torch lit, no turn passed, and nobody drank.
    assert keys[-1] == "k" and keys.count("k") == 2 and not {"i", "space", "escape"} & set(keys)
    assert not {SAYS[tile] for tile in FOUNTAIN_TILES & set(SAYS)} & set(spoken(play))


def test_headway_counts_the_dungeon_turns(play, sent):
    """Something puts the party back before every key: the walk fails after
    its headway of turns. A
    fight on the way takes none of them."""
    for fight_at in (None, 10):
        screen = stand(play, (3, 3, 0))
        moves = play.party.moves

        def back(n, screen=screen, fight_at=fight_at, moves=moves):
            if play.screen is not screen:
                screen.state.rng.roll = 0  # the fight has begun
                return
            if play.party.moves - moves == fight_at:
                screen.state.rng.roll = 129
            screen.state.x, screen.state.y = 3, 3

        hands = sent(ROD)
        order = hands._order
        end, keys = run(play, hands, back)
        assert end == Failed("no headway") and keys == ["up"] * NO_HEADWAY
        assert play.party.moves == moves + NO_HEADWAY
        assert order.memory.get("fought", False) == (fight_at is not None)
        play.sm.pop_screen()


def test_a_fight_on_the_way_and_the_walk_goes_on(play, sent, deep):
    screen = stand(play, ENTRY[:3])
    light(play)  # in the dark the chest underfoot would not be seen
    begun = play.party.moves - 1  # the torch's

    def fight(n):
        screen.state.rng.roll = 129 if play.screen is screen and play.party.moves - begun == 6 else 0

    hands = sent(ROD)
    order = hands._order
    end, keys = run(play, hands, fight)
    assert end == Done() and order.memory["fought"]
    assert (screen.state.x, screen.state.y) == ROD[1:3]
    # A chest lies where the fight was: the levels know it, and it is the planner's.
    chests = [(x, y) for x in range(16) for y in range(16) if deep.levels.tile(PERINIAN, 0, x, y) == DungeonTile.CHEST]
    assert len(chests) == 5 and len([key for key in keys if key != "escape"]) == 29


def test_invalid_move_marks_a_wall_and_routes_again(play, sent, deep):
    """The map in the head is wrong: a wall it takes for floor."""
    wall = (PERINIAN, 0, 7, 2)
    deep.levels._tiles[wall] = DungeonTile.NOTHING
    stand(play, (7, 3, 0), "north")
    end, keys = run(play, sent(Spot(PERINIAN, 7, 1, 0)))
    assert end == Done() and keys == ["up", "right", "up", "left", "up", "up", "right", "down"]
    assert spoken(play).count(NO_STEP) == 1 and deep.levels.tile(*wall) == DungeonTile.WALL
    assert deep.levels.tile(PERINIAN, 0, 7, 4) == DungeonTile.NOTHING  # behind the party: as it was


def test_invalid_cmd_forgets_a_ladder_and_routes_again(play, sent, deep):
    """A ladder up that is not there: K is refused, and the way out is the other one."""
    floor = (PERINIAN, 0, 3, 3)
    deep.levels._tiles[floor] = DungeonTile.LADDER_UP
    stand(play, (4, 3, 0), "west")
    end, keys = run(play, sent(PERINIAN_DOOR))
    assert end == Done() and look(play.sm).place == "surface"
    assert keys[:2] == ["up", "k"] and keys.count("k") == 2 and spoken(play).count(NO_LADDER) == 1
    assert deep.levels.tile(*floor) == DungeonTile.NOTHING and deep.levels.way_out(PERINIAN) == (ENTRY[:2],)


def test_through_traps_and_a_wind_when_there_is_no_other_way(play, sent, deep):
    """Perinian's level 4: three traps and a stretch of wind on the only
    way. They cost, and are no wall; the walk does not light the torch the
    wind put out."""
    screen = stand(play, (6, 1, 3), fights=True)
    screen.state.random_encounters_enabled = False
    for member in play.party.members:  # a party strong enough for three bombs of level 4
        member.max_hp = member.hp = 400
    light(play)
    end, keys = run(play, sent(Spot(PERINIAN, 6, 15, 3)))
    said = spoken(play)
    assert end == Done() and (screen.state.x, screen.state.y) == (6, 15)
    assert said.count(SAYS[DungeonTile.PIT_TRAP]) == 3 and SAYS[DungeonTile.WIND_TRAP] in said
    assert not look(play.sm).lit and "i" not in keys
    assert all(deep.levels.tile(PERINIAN, 3, 5, y) == DungeonTile.NOTHING for y in (1, 2, 3))  # sprung: floor now
