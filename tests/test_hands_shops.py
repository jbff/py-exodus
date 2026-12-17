"""At a shop's counter (py_exodus/hands/shops.py) and the jobs done there
(town_jobs.py), in the real game."""
import json
import random

import pytest

from py_exodus.constants import Status
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.quest.view import Spot
from py_exodus.screens.town import TownScreen
from py_exodus.screens.vendor_dialog import FoodVendorDialog
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game, run

#: The grocers that can be walked to, each with a stand at the counter.
GROCERS = [Spot(3, 48, 49), Spot(4, 31, 17), Spot(5, 18, 49), Spot(6, 26, 25), Spot(9, 32, 49)]
YEW = GROCERS[1]


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


def party(play, food, gold, dead=()):
    for i, m in enumerate(play.party.members):
        m.food, m.gold = food[i], gold[i]
        if i in dead:
            m.character.status, m.hp = Status.DEAD, 0


@pytest.fixture
def play(assets):
    play = new_game(assets, exp=0)
    party(play, (5, 60, 10, 0), (1000, 0, 0, 0))
    return play


def town(play, spot=YEW, away=3):
    """In the shop's town, some steps to the side of the counter's stand."""
    play.sm.push_screen(TownScreen(
        party=play.party, map_id=spot.map_id, asset_mgr=play.asset_mgr, start_x=spot.x - away, start_y=spot.y))
    return play.screen


def grocer(play):
    return next(n for n in play.screen.game_map.npcs if n.vendor and n.vendor.vendor_type == "FOOD")


def buy(amount=100, spot=YEW):
    return Order("buy", "food", spot, amount, shop="grocer")


def ordered(chart, order):
    hands = Hands(chart)
    hands.give(order)
    return hands


def foods(play):
    return [m.food for m in play.party.members]


def golds(play):
    return [m.gold for m in play.party.members]


def member(play, i):
    return play.party.members[i]


# --- food for everyone ---------------------------------------------------------


@pytest.mark.parametrize("spot", GROCERS)
def test_from_sosaria_to_a_hundred_each(play, full, spot):
    end, keys = run(play, ordered(full, buy(spot=spot)))
    assert end == Done() and min(foods(play)) >= 100 and max(foods(play)) < 110
    assert keys.count("t") == 1 and "j" not in keys and keys.count("h") <= 4
    assert golds(play)[0] > 1000 - 400 + 75 - 40  # what is carried is not bought again, only what was eaten


def test_they_have_enough(play, full):
    party(play, (100, 101, 100, 250), (50, 0, 0, 0))
    assert run(play, ordered(full, buy())) == (Done(), [])


def test_what_they_carry_would_do(play, full):
    """They share it where they are, and buy nothing."""
    party(play, (450, 0, 0, 0), (50, 0, 0, 0))
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and min(foods(play)) >= 100 and len(keys) == 3 * 8 and play.party.gold == 50


def test_gold_split_four_ways(play, full):
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and min(foods(play)) >= 100 and keys.count("j") == 1 and keys.count("t") == 1


def test_all_the_gold_with_a_dead_member(play, full):
    party(play, (0, 0, 0, 40), (0, 0, 0, 900), dead=[3])
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and min(foods(play)[:3]) >= 100 and foods(play)[3] == 0
    assert keys.count("j") == 1 and keys.count("t") == 1


def test_thirty_seven_gold_buys_thirty_seven(play, full):
    party(play, (0, 0, 0, 0), (10, 20, 0, 7))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("no gold") and golds(play) == [0] * 4
    assert sum(foods(play)) >= 37 - 4 and min(foods(play)) >= 8 and keys.count("t") == 1


def test_no_gold_at_all(play, full):
    """It is not even walked to the shop for."""
    party(play, (0, 0, 0, 0), (0, 0, 0, 0))
    assert run(play, ordered(full, buy())) == (Failed("no gold"), [])


def test_every_grocer_takes_one_gold_for_a_ration(assets):
    prices = {(item.price, item.quantity) for shop in assets.vendor_classes["FOOD"].vendors for item in shop.items}
    assert prices == {(1, 1)}


def test_only_food_so_far(play, full):
    order = Order("buy", "torches", YEW, 10, shop="guild")
    assert run(play, ordered(full, order)) == (Failed("not built"), [])


def test_first_used_in_the_town_by_a_party_that_knows_little(play, assets):
    """In discovery: the streets, and behind the counter only the keeper."""
    town(play, away=15)
    end, _ = run(play, ordered(Chart.blank(assets), buy()))
    assert end == Done() and min(foods(play)) >= 100


# --- the keeper ----------------------------------------------------------------


def walks_off(play, times):
    """The keeper is at the far end whenever the direction is asked for."""
    def move(_):
        if look(play.sm).question == "talk:direction" and times:
            keeper = grocer(play)
            times.pop()
            keeper.x = 28 if play.screen.avatar_x > 31 else 34
    return move


def test_the_keeper_walks_off_before_the_direction(play, full):
    town(play)
    end, keys = run(play, ordered(full, buy()), walks_off(play, [1]))
    assert end == Done() and min(foods(play)) >= 100 and keys.count("t") == 2


def test_not_for_ever(play, full):
    town(play)
    end, keys = run(play, ordered(full, buy()), walks_off(play, [1] * 50))
    assert isinstance(end, Failed) and keys.count("t") == 2 and golds(play)[0] == 1000


def test_no_keeper(play, full):
    town(play)
    play.screen.game_map.npcs.remove(grocer(play))
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("not there") and len(keys) <= 40 and "t" not in keys


def test_he_comes_while_the_party_waits(play, full):
    """At first he stands where he can't be served from."""
    town(play)
    keeper = grocer(play)
    keeper.x, keeper.y, keeper.movement = 31, 14, "FIXED"

    def come(_):
        if play.party.moves > 12:
            keeper.y = 15

    end, keys = run(play, ordered(full, buy()), come)
    assert end == Done() and min(foods(play)) >= 100 and keys.count("space") > 5


@pytest.mark.parametrize("spot", GROCERS)
def test_a_keeper_who_wanders(assets, full, spot):
    done = 0
    for seed in range(8):
        play = new_game(assets, seed, exp=0)
        party(play, (5, 60, 10, 0), (1000, 0, 0, 0))
        town(play, spot)
        grocer(play).movement = "WANDER"
        end, keys = run(play, ordered(full, buy(spot=spot)), limit=150)
        done += end == Done()
        assert end in (Done(), Failed("no headway"), Failed("not there")), seed
    assert done >= 7


def test_someone_else_in_the_street_is_no_keeper(play, full):
    """A keeper of another shop neither."""
    screen = town(play)
    healer = next(n for n in screen.game_map.npcs if n.vendor and n.vendor.vendor_type == "HEALER")
    screen.game_map.npcs = [healer]
    healer.x, healer.y, healer.movement = 31, 18, "FIXED"
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("not there") and "t" not in keys


def test_someone_stands_where_the_keeper_could_be_served_from(play, full):
    """The keeper stays level with the party, so only walking on along the
    counter brings them to a free stand. Moon's healer has such a visitor."""
    screen = town(play, away=6)
    keeper, visitor = grocer(play), next(n for n in screen.game_map.npcs if not n.vendor)
    screen.game_map.npcs = [keeper, visitor]
    keeper.x, (visitor.x, visitor.y, visitor.movement) = 28, (28, 17, "FIXED")
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and "space" not in keys and keys.count("t") == 1


@pytest.mark.parametrize("says", ["OUT! YOU SCUM!", "Not enough room!"])
def test_a_grocer_who_sells_nothing(play, full, monkeypatch, says):
    def refuse(shop, text):
        if says.startswith("OUT"):
            shop._end(says)
        else:
            shop._room_full()

    monkeypatch.setattr(FoodVendorDialog, "set_response", refuse)
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("refused") and keys.count("t") == 2 and golds(play)[0] == 1000
    assert look(play.sm).waiting == "command"


def test_the_gold_cannot_be_joined(play, full, monkeypatch):
    monkeypatch.setattr(type(play.party), "pool_gold", lambda party, target: None)
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("refused") and keys.count("j") == 2 and "t" not in keys


def test_a_fight_while_the_amount_is_typed(play, full):
    town(play)
    fought = []

    def attack(_):
        if not fought and look(play.sm).typed == "33":
            fought.append(1)
            play.enter_combat("orc", monster_count=1)

    end, _ = run(play, ordered(full, buy()), attack)
    assert fought and end == Done() and 100 <= min(foods(play)) <= max(foods(play)) < 110


# --- sharing -------------------------------------------------------------------


def share():
    return Order("share_food", "food", Spot(0, 0, 0))


def test_sharing_takes_at_most_four(assets, full):
    dice = random.Random(1)
    for seed in range(40):
        play = new_game(assets, seed)
        food = [dice.choice((0, 3, dice.randrange(1000))) for _ in range(4)]
        party(play, food, (0,) * 4, dead=dice.sample(range(4), dice.randrange(4)))
        end, keys = run(play, ordered(full, share()))
        living = [m.food for m in play.party.members if not m.is_disabled()]
        assert end == Done() and keys.count("h") <= 4, food
        assert min(living) >= (sum(food) - len(keys)) // len(living) - 2, food


def test_the_dead_hand_theirs_over_and_get_none(play, full):
    party(play, (30, 0, 200, 0), (0,) * 4, dead=[1, 2])
    end, keys = run(play, ordered(full, share()))
    assert end == Done() and foods(play)[1:3] == [0, 0] and min(foods(play)[0], foods(play)[3]) >= 113


def test_they_have_as_much_as_each_other(play, full):
    party(play, (30, 31, 30, 29), (0,) * 4)
    assert run(play, ordered(full, share())) == (Done(), [])


def test_more_food_than_one_can_carry(play, full):
    """A member holds 9999 at most."""
    party(play, (100, 9999, 9999, 9999), (0,) * 4, dead=[1, 2, 3])
    end, _ = run(play, ordered(full, share()))
    assert end == Done() and foods(play)[0] >= 9990


# --- kept, and played again ------------------------------------------------------


def test_a_saved_and_loaded_order_goes_on(play, assets):
    """New hands, and the order from a file, before every command."""
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    chart = Chart.full(assets)
    hands, saved = ordered(chart, buy()), [buy()]

    def load(_):
        nonlocal hands
        if look(play.sm).waiting == "command":
            saved.append(Order.from_dict(json.loads(json.dumps(saved[-1].to_dict()))))
            hands = ordered(chart, saved[-1])

    class Latest:
        def step(self, sm):
            return hands.step(sm)

    end, keys = run(play, Latest(), load)
    assert end == Done() and min(foods(play)) >= 100 and keys.count("t") == 1 and saved[-1].shop == "grocer"


def test_the_same_seed_gives_the_same_keys(assets, full):
    def game():
        play = new_game(assets, 7, exp=0)
        party(play, (5, 60, 10, 0), (400, 0, 300, 0))
        play.screen.random_encounters_enabled = True
        return run(play, ordered(full, buy()))

    assert game() == game()
