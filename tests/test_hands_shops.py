"""At a shop's counter (py_exodus/hands/shops.py) and the jobs done there
(town_jobs.py), in the real game."""
import json
import random
from dataclasses import replace

import pytest

from py_exodus import special_commands
from py_exodus.assets import AssetManager
from py_exodus.constants import MOST_GOLD, ArmorType, Status, WeaponType
from py_exodus.entities.gear import BEST_WEAPONS, smith_prices
from py_exodus.entities.upkeep import CURE, HEAL, RAISE, RECALL, healer_prices, piece_prices
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.gear import hand_on, prices, ranked
from py_exodus.hands.go import NO_HEADWAY
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.hands.shops import SERVICES, SMITHS, SUPPLIES, join_gold
from py_exodus.player.player import Player
from py_exodus.quest.fill import everything
from py_exodus.quest.from_game import view_of
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot
from py_exodus.screens.town import TownScreen
from py_exodus.screens.vendor_dialog import FoodVendorDialog, GuildVendorDialog
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game, run
from tests.quest_helpers import GULCH_GROCER, shop, shops

#: The grocers that can be walked to, each with a stand at the counter.
GROCERS = shops("grocer", "LCB", "YEW", "MOON", "GREY", "MONTOR_W")
YEW = GROCERS[1]
GUILD = shop("guild", "GREY")
WEAPONS = shops("weapons", "LCB", "GREY", "MONTOR_E", "MONTOR_W")
ARMOUR = shops("armour", "LCB", "GREY", "MONTOR_E", "MONTOR_W")
HEALERS = shops("healer", "BRITISH", "YEW", "MOON")
FEES, PIECE = healer_prices(), piece_prices()
SOLD_WEAPONS, SOLD_ARMOUR = smith_prices("weapons"), smith_prices("armour")  # what the smiths pay: what they sell for
TREE = load()  # its starving line and spare go with the orders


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


def bought(play, each=100):
    """Each of the living holds ``each``: who was short bought it."""
    return all(m.food >= each for m in play.party.members if not m.is_disabled())


def golds(play):
    return [m.gold for m in play.party.members]


def member(play, i):
    return play.party.members[i]


# --- food for everyone ---------------------------------------------------------


@pytest.mark.parametrize("spot", GROCERS)
def test_from_sosaria_to_a_hundred_each(play, full, spot):
    end, keys = run(play, ordered(full, buy(spot=spot)))
    assert end == Done() and bought(play) and sum(foods(play)) < 4 * 110
    assert keys.count("t") == 4 and "h" not in keys  # each through themselves
    assert sum(golds(play)) > 1000 - 400 + 75 - 40  # what is carried is not bought again, only what was eaten


def test_they_have_enough(play, full):
    party(play, (100, 101, 100, 250), (50, 0, 0, 0))
    assert run(play, ordered(full, buy())) == (Done(), [])


def test_one_who_has_it_buys_nothing_for_the_others(play, full):
    """Each eats and starves on their own food: one with 450 is not the others'.
    With no gold the hands fail; a share is the planner's way (share_food)."""
    party(play, (450, 0, 0, 0), (0, 0, 0, 0))
    assert run(play, ordered(full, buy())) == (Failed("no gold"), []) and foods(play) == [450, 0, 0, 0]


def test_who_is_short_buys_what_they_lack(play, full):
    """57 and 45 of 50: five, for the one at 45, through them (round 3b)."""
    party(play, (57, 0, 0, 45), (50, 0, 0, 0), dead=[1, 2])
    town(play)
    end, keys = run(play, ordered(full, buy(amount=50)))
    assert end == Done() and foods(play)[3] == 51 and foods(play)[0] >= 50 and keys.count("t") == 1  # and a spare


def test_gold_split_four_ways(play, full):
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and bought(play) and keys.count("t") == 4


def test_all_the_gold_with_a_dead_member(play, full):
    party(play, (0, 0, 0, 40), (0, 0, 0, 900), dead=[3])
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and bought(play) and foods(play)[3] == 40  # the dead keep theirs: nothing is shared
    assert keys.count("t") == 3


def test_the_deads_food_is_not_the_livings(play, full):
    """The dead cannot trade: their food is no part of what the living hold.
    Done with it counted, the planner asked for the same food again and the
    hands were Done again, with no key between (round 3b, 2026-12-20)."""
    party(play, (100, 99, 100, 300), (50, 0, 0, 0), dead=[3])
    town(play)
    end, keys = run(play, ordered(full, buy()))
    # The one short buys; who was at 100 and ate on the way buys after (each eats their own).
    assert end == Done() and 1 <= keys.count("t") <= 3 and min(foods(play)[:3]) >= 100 and foods(play)[3] == 300


def test_thirty_seven_gold_buys_thirty_seven(play, full):
    """And is done with it: he sold what there was gold for (2026-12-25)."""
    party(play, (0, 0, 0, 0), (10, 20, 0, 7))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Done() and golds(play) == [0] * 4
    assert sum(foods(play)) == 37 and keys.count("t") == 1


def test_gold_in_full_purses(play, full):
    """One purse holds 9999. What does not fit stays with the others."""
    party(play, (0,) * 4, (6000, 5000, 3000, 0))
    town(play)
    end, keys = run(play, ordered(full, buy(2000)))
    assert end == Done() and keys.count("j") == 1 and play.party.gold >= 14000 - 8010


def test_a_full_purse_is_all_the_gold_one_can_join(play):
    """Whoever asks for all of it: nothing is left to do (the key was pressed
    in vain till the errand failed)."""
    party(play, (0,) * 4, (MOST_GOLD, 5000, 0, 0))
    sight = look(play.sm)
    assert join_gold(Order("bribe", "", None), sight, 1, sight.gold) is None


def test_no_gold_at_all(play, full):
    """It is not even walked to the shop for."""
    party(play, (0, 0, 0, 0), (0, 0, 0, 0))
    assert run(play, ordered(full, buy())) == (Failed("no gold"), [])


def test_every_grocer_takes_one_gold_for_a_ration(assets):
    prices = {(item.price, item.quantity) for shop in assets.vendor_classes["FOOD"].vendors for item in shop.items}
    assert prices == {(1, 1)}


@pytest.mark.parametrize("does, need, shop", [
    ("buy", "torches", "grocer"), ("buy", "food", "guild"), ("buy", "powders", "guild"), ("buy", "food", ""),
    ("buy", "armed", "healer"), ("buy", "armoured", "weapons"), ("buy", "armed", "armour"), ("sell", "gold", "guild"), ("sell", "armed", "weapons"),
    ("pay_healer", "hp", "guild"), ("pay_healer", "food", "healer"),
])
def test_what_the_shop_does_not_do(play, full, does, need, shop):
    order = Order(does, need, YEW, 10, shop=shop)
    assert run(play, ordered(full, order)) == (Failed("not built"), [])


def test_first_used_in_the_town_by_a_party_that_knows_little(play, assets):
    """In discovery: the streets, and behind the counter only the keeper."""
    town(play, away=15)
    end, _ = run(play, ordered(Chart.blank(assets), buy()))
    assert end == Done() and bought(play)


# --- behind a locked door ------------------------------------------------------

GULCH = GULCH_GROCER  # Death Gulch's grocer


def at_the_gulch(play, *keys):
    party(play, (20,) * 4, (900, 0, 0, 0))
    carry(play, "keys", *keys)
    return town(play, GULCH, away=51)


def test_food_behind_a_locked_door(play, full):
    at_the_gulch(play, 0, 1, 0, 0)
    end, keys = run(play, ordered(full, buy(spot=GULCH)))
    assert end == Done() and bought(play) and keys.count("u") == 1 and holds(play, "keys") == 0


def test_the_door_stays_open_for_the_next_order(play, full):
    """The key is gone, and the way out of the town is the way it came."""
    at_the_gulch(play, 1, 0, 0, 0)
    hands = ordered(full, buy(spot=GULCH))
    assert run(play, hands)[0] == Done()
    hands.give(healer("cured", HEALERS[0]))
    member(play, 0).character.status = Status.POISONED
    for _ in range(3000):
        answer = hands.step(play.sm)
        if look(play.sm).place == "surface":
            return
        assert not isinstance(answer, (Done, Failed)), answer
        play.sm.update(1 / 60)
    raise AssertionError("never out")


def test_after_a_stop_the_door_is_locked_again(play, full):
    """Also when the order had ended by itself: somebody else may play then."""
    at_the_gulch(play, 1, 0, 0, 0)
    hands = ordered(full, buy(spot=GULCH))
    assert run(play, hands)[0] == Done() and not full.locked(10, 33, 32)
    hands.stop(play.sm)
    play.sm.pop_screen()
    at_the_gulch(play, 0, 0, 0, 0)
    hands.give(buy(200, GULCH))
    assert hands.step(play.sm) == Failed("no way") and full.locked(10, 33, 32)


def test_a_door_that_never_opens(play, full):
    """The key is gone between the two questions, again and again."""
    at_the_gulch(play)

    def steal(_):
        carry(play, "keys", int(look(play.sm).question != "unlock:direction"))

    end, keys = run(play, ordered(full, buy(spot=GULCH)), steal)
    assert end == Failed("no headway") and NO_HEADWAY <= keys.count("u") <= NO_HEADWAY + 1


def test_a_fight_at_the_door(play, full):
    at_the_gulch(play, 1, 0, 0, 0)
    fought = []

    def attack(_):
        if not fought and look(play.sm).question == "unlock:direction":
            fought.append(1)
            play.enter_combat("orc", monster_count=1)

    end, _ = run(play, ordered(full, buy(spot=GULCH)), attack)
    assert fought and end == Done() and holds(play, "keys") == 0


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
    assert end == Done() and bought(play) and keys.count("t") >= 2  # one more, where the keeper walked off


def test_not_for_ever(play, full):
    town(play)
    end, keys = run(play, ordered(full, buy()), walks_off(play, [1] * 50))
    assert end == Failed("no question") and keys.count("t") == 2 and sum(golds(play)) == 1000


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
    assert end == Done() and bought(play) and keys.count("space") > 5


@pytest.mark.parametrize("spot", GROCERS)
def test_a_keeper_who_wanders(assets, full, spot):
    done = 0
    for seed in range(8):
        play = new_game(assets, seed, exp=0)
        party(play, (5, 60, 10, 0), (1000, 0, 0, 0))
        town(play, spot)
        grocer(play).movement = "WANDER"
        end, keys = run(play, ordered(full, buy(spot=spot)), limit=400)  # a visit for each who is short
        done += end == Done()
        assert end in (Done(), Failed("no headway"), Failed("not there")), seed
    assert done >= 6  # a visit for each who is short: four chances to lose the keeper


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
    assert end == Done() and "space" not in keys and bought(play)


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
    assert end == Failed("refused") and keys.count("t") == 2 and sum(golds(play)) == 1000
    assert look(play.sm).waiting == "command"


def test_the_gold_cannot_be_joined(play, full, monkeypatch):
    monkeypatch.setattr(type(play.party), "pool_gold", lambda party, target: None)
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    town(play)
    end, keys = run(play, ordered(full, buy()))
    assert end == Failed("refused") and "j" in keys  # who has too little cannot be given more


def test_a_fight_while_the_amount_is_typed(play, full):
    town(play)
    fought = []

    def attack(_):
        if not fought and look(play.sm).typed:  # at the first figure typed
            fought.append(1)
            play.enter_combat("orc", monster_count=1)

    end, _ = run(play, ordered(full, buy()), attack)
    assert fought and end == Done() and bought(play) and sum(foods(play)) < 4 * 110


# --- sharing -------------------------------------------------------------------


def share(need="food"):
    return Order("share_food", need, None)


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


@pytest.mark.parametrize("amount", [100, 150])
def test_at_the_grocer_it_buys_what_the_order_says(play, full, amount):
    """However rich: how much is the planner's to say (the user,
    2026-12-19: all the gold went on food, and the armour was never bought)."""
    party(play, (60,) * 4, (2000, 0, 0, 0))
    town(play)
    end, keys = run(play, ordered(full, Order("buy", "food", YEW, amount, shop="grocer")))
    assert end == Done() and keys.count("t") == 4  # each through themselves
    assert all(amount <= f <= amount + 1 for f in foods(play)) and 2000 - sum(golds(play)) < 4 * amount - 200


def test_more_food_than_one_can_carry(play, full):
    """A member holds 9999 at most."""
    party(play, (100, 9999, 9999, 9999), (0,) * 4, dead=[1, 2, 3])
    end, _ = run(play, ordered(full, share()))
    assert end == Done() and foods(play)[0] >= 9990


def test_nobody_is_left_without_any(play, full):
    """Even if one ration is all there is for each."""
    party(play, (5, 0, 0, 0), (0,) * 4, dead=[3])
    assert run(play, ordered(full, share()))[0] == Done() and min(foods(play)[:3]) == 1


def alive_after_a_raising(assets, full, seed):
    """Three dead, all raised at the healer, and 100 turns. Who has no food
    may be dead again before the healer is done."""
    play = new_game(assets, seed, exp=0)
    party(play, (200, 0, 0, 0), (2000, 0, 0, 0), dead=[1, 2, 3])
    town(play, HEALERS[1])
    end, _ = run(play, ordered(full, healer("alive")))
    for _ in range(100):
        play.press("space")
    return end == Done() and all(alive(play))


def rations(amount=100, spot=YEW):
    return Order("buy", "rations", spot, amount, shop="grocer", spare=TREE.needs["rations"].spare)


def test_food_for_the_dead_too(play, full):
    """The party holds so much in all, whoever carries it."""
    party(play, (45, 0, 0, 45), (0, 900, 0, 0), dead=[1, 2])
    town(play)
    end, keys = run(play, ordered(full, rations()))
    assert end == Done() and 108 <= sum(foods(play)) <= 113 and keys.count("t") == 1
    assert sum(golds(play)) >= 900 - 30
    assert run(play, ordered(full, rations())) == (Done(), [])


def test_food_for_the_dead_as_far_as_the_gold_goes(play, full):
    party(play, (45, 0, 0, 0), (7, 0, 0, 0), dead=[1, 2, 3])
    town(play)
    end, keys = run(play, ordered(full, rations()))
    assert end == Failed("no gold") and keys.count("t") == 1 and sum(golds(play)) == 0


def test_the_raised_live_on(assets, full):
    assert all(alive_after_a_raising(assets, full, seed) for seed in range(20))


# --- the guild -------------------------------------------------------------------


def supplies(need, amount):
    return Order("buy", need, GUILD, amount, shop="guild")


def holds(play, need):
    return sum(getattr(m, need) for m in play.party.members)


def carry(play, need, *counts):
    for m, n in zip(play.party.members, counts):
        setattr(m.character, need, n)


def rich(play, *gold):
    party(play, (150,) * 4, gold)


@pytest.mark.parametrize("need, amount, price, said", [
    ("torches", 10, 10 * PIECE["torch"], "tyt"), ("keys", 2, 2 * PIECE["key"], "kyk"), ("gems", 3, 3 * PIECE["gem"], "gygyg")
])
def test_from_sosaria_to_the_guild(play, full, need, amount, price, said):
    rich(play, 1000, 0, 0, 0)
    carry(play, need, 0, 0, 0, 0)
    end, keys = run(play, ordered(full, supplies(need, amount)))
    assert end == Done() and holds(play, need) == amount and play.party.gold == 1000 - price
    assert "".join(keys[keys.index("t"):]) == "t1up" + said + "escape"


def test_twelve_torches_wanted_and_three_in_hand(play, full):
    """The dead carry some of them."""
    rich(play, 50, 10, 0, 0)
    play.party.members[3].character.status = Status.DEAD
    carry(play, "torches", 1, 0, 0, 2)
    town(play, GUILD, away=2)
    end, keys = run(play, ordered(full, supplies("torches", 12)))
    assert end == Done() and holds(play, "torches") == 13 and play.party.gold == 0
    assert keys.count("y") == 1 and keys.count("j") == 1


def test_gold_for_one_lot_of_three(play, full):
    rich(play, 20, 20, 0, 0)
    carry(play, "torches", 0, 0, 0, 0)
    town(play, GUILD, away=2)
    end, _ = run(play, ordered(full, supplies("torches", 15)))
    assert end == Failed("no gold") and holds(play, "torches") == 5 and play.party.gold == 10


def test_the_richest_has_no_room_for_more(play, full):
    rich(play, 900, 0, 0, 0)
    carry(play, "keys", 99, 0, 0, 0)
    town(play, GUILD, away=2)
    end, _ = run(play, ordered(full, supplies("keys", 101)))
    assert end == Done() and holds(play, "keys") == 101


def test_more_than_one_can_carry(play, full):
    """The rest goes to the next."""
    rich(play, 9000, 0, 0, 0)
    carry(play, "keys", 0, 0, 0, 0)
    town(play, GUILD, away=2)
    end, _ = run(play, ordered(full, supplies("keys", 110)))
    assert end == Done() and holds(play, "keys") == 110


@pytest.mark.parametrize("amount, why", [(397, "refused"), (400, "unexpected: shop:full")])
def test_nobody_has_room_for_more(play, full, amount, why):
    rich(play, 900, 0, 0, 0)
    carry(play, "keys", 99, 99, 99, 99)
    town(play, GUILD, away=2)
    end, keys = run(play, ordered(full, supplies("keys", amount)))
    assert end == Failed(why) and keys.count("t") == 2 and play.party.gold == 900


def test_a_guild_that_sells_nothing(play, full, monkeypatch):
    monkeypatch.setattr(GuildVendorDialog, "set_response", lambda shop, text: shop._end())
    rich(play, 900, 0, 0, 0)
    carry(play, "gems", 0, 0, 0, 0)
    town(play, GUILD, away=2)
    end, keys = run(play, ordered(full, supplies("gems", 1)))
    assert end == Failed("refused") and keys.count("t") == 2


# --- the smiths, and what is used ---------------------------------------------------

PALADIN, CLERIC, WIZARD, THIEF = range(4)  # as the party is made


def gear(shop, spot):
    return Order("buy", {"weapons": "armed", "armour": "armoured"}[shop], spot, shop=shop)


def sell(shop, spot):
    return Order("sell", "gold", spot, shop=shop)


def ready():
    return Order("ready", "kitted", Spot(0, 0, 0))


def bare(play, *who):
    for i in who:
        c = member(play, i).character
        c.weapon, c.armor, c.weapons, c.armors = WeaponType.NONE, ArmorType.NONE, {}, {}


def pack(play, i, **pieces):
    """WEAPON=count and ARMOUR=count into a member's pack."""
    c = member(play, i).character
    for name, n in pieces.items():
        if name in ArmorType.__members__ and name != "EXOTIC":
            c.armors[ArmorType[name]] = n
        else:
            c.weapons[WeaponType[name]] = n


def packs(play):
    """What is left over in all the packs."""
    stacks = [stack for m in play.party.members for pieces in (m.weapons, m.armors) for stack in pieces.items()]
    return {kind.name: n for kind, n in stacks if n}


def weapons(play):
    return [m.weapon for m in play.party.members]


def armours(play):
    return [m.armor for m in play.party.members]


@pytest.mark.parametrize("shop, spot", [("weapons", s) for s in WEAPONS] + [("armour", s) for s in ARMOUR])
def test_from_sosaria_to_gear_for_all(play, full, shop, spot):
    rich(play, 100, 100, 0, 0)
    bare(play, PALADIN, WIZARD)
    end, keys = run(play, ordered(full, gear(shop, spot)))
    assert end == Done() and keys.count("t") == 2
    if shop == "weapons":
        assert weapons(play) == [WeaponType.DAGGER, WeaponType.MACE, WeaponType.DAGGER, WeaponType.SLING]
        assert play.party.gold == 190
    else:
        assert armours(play) == [ArmorType.CLOTH, ArmorType.CLOTH, ArmorType.CLOTH, ArmorType.LEATHER]
        assert play.party.gold == 50


def test_what_is_in_the_pack_is_readied_and_nothing_bought(play, full):
    """Nor is anyone who has a weapon in hand made to change it."""
    bare(play, PALADIN)
    pack(play, PALADIN, MACE=1, AXE=1)
    pack(play, CLERIC, DAGGER=1)
    pack(play, THIEF, SWORD=1)
    end, keys = run(play, ordered(full, gear("weapons", WEAPONS[0])))
    assert end == Done() and keys == ["r", "1", "e"] and weapons(play)[THIEF] == WeaponType.SLING


def test_a_wizard_with_only_a_sword_gets_a_dagger(play, full):
    bare(play, WIZARD)
    pack(play, WIZARD, SWORD=1)
    town(play, WEAPONS[0])
    end, _ = run(play, ordered(full, gear("weapons", WEAPONS[0])))
    assert end == Done() and weapons(play)[WIZARD] == WeaponType.DAGGER and packs(play) == {"SWORD": 1}


def test_gold_for_one_suit_of_two(play, full):
    rich(play, 50, 50, 0, 0)
    bare(play, CLERIC, THIEF)
    town(play, ARMOUR[0])
    end, _ = run(play, ordered(full, gear("armour", ARMOUR[0])))
    assert end == Failed("no gold") and play.party.gold == 25
    assert armours(play)[CLERIC] == ArmorType.CLOTH and armours(play)[THIEF] == ArmorType.NONE


def test_the_dead_are_bought_nothing(play, full):
    bare(play, THIEF)
    member(play, THIEF).character.status = Status.DEAD
    assert run(play, ordered(full, gear("weapons", WEAPONS[0]))) == (Done(), [])


@pytest.mark.parametrize("shop, spot", [("weapons", s) for s in WEAPONS] + [("armour", s) for s in ARMOUR])
def test_from_sosaria_to_all_spares_sold(play, full, shop, spot):
    rich(play, 0, 0, 0, 0)
    pack(play, CLERIC, DAGGER=2, MACE=1, CLOTH=2)
    pack(play, WIZARD, SWORD=1, CHAIN=1)
    end, _ = run(play, ordered(full, sell(shop, spot)))
    assert end == Done()
    if shop == "weapons":  # the Thief keeps the sling, and the sword is left
        assert weapons(play)[THIEF] == WeaponType.SLING and packs(play) == {"CLOTH": 2, "CHAIN": 1}
    else:  # the Cleric has the chain, and her cloth is left
        assert armours(play)[CLERIC] == ArmorType.CHAIN
        assert packs(play) == {"DAGGER": 2, "MACE": 1, "SWORD": 1}
    sold = {
        "weapons": 2 * SOLD_WEAPONS[WeaponType.DAGGER] + SOLD_WEAPONS[WeaponType.MACE] + SOLD_WEAPONS[WeaponType.SWORD],
        "armour": 3 * SOLD_ARMOUR[ArmorType.CLOTH],
    }
    assert play.party.gold == sold[shop]


def longer_than_a_page(play, i, shop):
    """One of every weapon, or of every armour, in a member's pack: their list
    then waits at "(more)"."""
    kinds = {"weapons": WeaponType, "armour": ArmorType}[shop]
    stack = getattr(member(play, i).character, {"weapons": "weapons", "armour": "armors"}[shop])
    stack.update({kind: 1 for kind in kinds if kind.name != "NONE"})
    assert len(stack) + 1 > play.screen.text_log.page_rows()


@pytest.mark.parametrize("shop, spot", [("weapons", WEAPONS[0]), ("armour", ARMOUR[0])])
def test_a_list_longer_than_a_page_is_read_to_its_question(play, full, shop, spot):
    bare(play, PALADIN)
    town(play, spot)
    longer_than_a_page(play, PALADIN, shop)
    end, keys = run(play, ordered(full, gear(shop, spot)))
    held = (weapons if shop == "weapons" else armours)(play)[PALADIN]
    assert end == Done() and held.name != "NONE" and "escape" in keys and "t" not in keys


@pytest.mark.parametrize("shop, spot", [("weapons", WEAPONS[0]), ("armour", ARMOUR[0])])
def test_spares_from_a_list_longer_than_a_page_are_sold(play, full, shop, spot):
    rich(play, 0, 0, 0, 0)
    town(play, spot)
    longer_than_a_page(play, PALADIN, shop)
    end, _ = run(play, ordered(full, sell(shop, spot)))
    assert end == Done() and play.party.gold > 0


def test_the_sword_is_readied_and_the_dagger_sold(play, full):
    rich(play, 0, 0, 0, 0)
    member(play, THIEF).character.weapon = WeaponType.DAGGER
    pack(play, THIEF, SWORD=1)
    town(play, WEAPONS[0])
    end, _ = run(play, ordered(full, sell("weapons", WEAPONS[0])))
    assert end == Done() and weapons(play)[THIEF] == WeaponType.SWORD and golds(play) == [0, 0, 0, 5]


def test_what_the_smith_does_not_deal_in_is_kept(play, full):
    """Nor does a dead member sell."""
    member(play, PALADIN).character.weapon = WeaponType.SWORD_P4
    member(play, THIEF).character.status = Status.DEAD
    pack(play, PALADIN, SWORD_P2=1)
    pack(play, WIZARD, SWORD_P4=1)
    pack(play, THIEF, AXE=1)
    assert run(play, ordered(full, sell("weapons", WEAPONS[0]))) == (Done(), [])
    member(play, WIZARD).character.weapons[WeaponType.EXOTIC] = 2
    town(play, WEAPONS[0])
    end, _ = run(play, ordered(full, sell("weapons", WEAPONS[0])))
    assert end == Done() and weapons(play)[CLERIC] == weapons(play)[WIZARD] == WeaponType.EXOTIC
    assert packs(play) == {"SWORD_P2": 1, "SWORD_P4": 1, "AXE": 1} and play.party.gold == 1000 + SOLD_WEAPONS[WeaponType.DAGGER] + SOLD_WEAPONS[WeaponType.MACE]


def test_the_purse_is_too_full_to_sell(play, full):
    rich(play, 9950, 0, 0, 0)
    pack(play, PALADIN, DAGGER=11)
    town(play, WEAPONS[0])
    end, _ = run(play, ordered(full, sell("weapons", WEAPONS[0])))
    assert end == Failed("no question") and golds(play)[0] == 9995 and packs(play) == {"DAGGER": 2}


def test_everyone_uses_their_best(play, full):
    """Nobody takes the swords: the Thief keeps the sling, which ranks above
    them, and the Paladin has a two-handed one."""
    bare(play, CLERIC)
    pack(play, PALADIN, SWORD_2H=1, PLATE=1)
    pack(play, CLERIC, MACE=1, DAGGER=1, SWORD=1, CHAIN=1, PLATE=1)
    pack(play, WIZARD, SWORD=1, LEATHER=1)
    end, keys = run(play, ordered(full, ready()))
    assert end == Done() and "".join(keys) == "r1h" + "r2c" + "w1e" + "w2d"
    assert weapons(play) == [WeaponType.SWORD_2H, WeaponType.MACE, WeaponType.DAGGER, WeaponType.SLING]
    assert armours(play) == [ArmorType.PLATE, ArmorType.CHAIN, ArmorType.CLOTH, ArmorType.LEATHER]
    assert run(play, ordered(full, ready())) == (Done(), [])


# --- the best, and a spare for a friend ---------------------------------------------


def all_ready(play, full):
    """The keys of it. Ordered again, there are none."""
    end, keys = run(play, ordered(full, ready()))
    assert end == Done() and run(play, ordered(full, ready())) == (Done(), [])
    return "".join(keys)


def test_the_bows_are_best():
    assert (ranked("weapons"), ranked("armour")) == ("njfpomlkidhgecba", "hgfedcba")


def test_in_the_castle_of_death_the_exotic_is_best():
    """Nothing else hits there (the user, 2026-12-26)."""
    assert (ranked("weapons", castle=True), ranked("armour", castle=True)) == ("pnjfomlkidhgecba", "hgfedcba")


def test_the_weapons_rank_as_the_old_autoplay_had_them():
    """The user (2026-12-18): the bows, the plain bow above the Exotic, the
    +4 blades, the gloves, the +2 blades, then the sling before the plain
    blades."""
    W = WeaponType
    assert BEST_WEAPONS == (W.BOW_P4, W.BOW_P2, W.BOW, W.EXOTIC, W.SWORD_P4, W.AXE_P4, W.GLOVES, W.SWORD_P2,
                            W.AXE_P2, W.SLING, W.SWORD_2H, W.SWORD, W.AXE, W.MACE, W.DAGGER)


def test_a_thief_keeps_the_bow_though_a_sword_is_there(play, full):
    """And the sling it frees goes to the Paladin, above his own weapon."""
    pack(play, THIEF, BOW=1, SWORD=1)
    assert all_ready(play, full) == "r4f" + "h41wd" + "r1d" and packs(play) == {"SWORD": 1}


def test_a_wizards_sword_goes_to_the_paladin_and_his_dagger_on(play, full):
    bare(play, CLERIC)
    member(play, CLERIC).character.armor = ArmorType.CLOTH
    member(play, PALADIN).character.weapon = WeaponType.DAGGER
    pack(play, WIZARD, SWORD=1)
    assert all_ready(play, full) == "h31wg" + "r1g" + "h12wb" + "r2b" and not packs(play)


def test_armour_is_handed_on_too(play, full):
    pack(play, WIZARD, PLATE=1)
    assert all_ready(play, full) == "h31ae" + "w1e" + "h12ac" + "w2c" and packs(play) == {"CLOTH": 1}


def test_what_nobody_can_use_better_is_sold_and_nothing_else(play, full):
    """On the way to the smith the Thief takes the sword."""
    rich(play, 0, 0, 0, 0)
    bare(play, THIEF)
    pack(play, WIZARD, SWORD=1, DAGGER=2, CHAIN=1)
    town(play, WEAPONS[0])
    end, _ = run(play, ordered(full, sell("weapons", WEAPONS[0])))
    assert end == Done() and weapons(play)[THIEF] == WeaponType.SWORD
    assert play.party.gold == 5 + 5 and packs(play) == {"CHAIN": 1}
    assert run(play, ordered(full, sell("weapons", WEAPONS[0]))) == (Done(), [])


def test_the_dead_neither_give_nor_take(play, full):
    bare(play, CLERIC, THIEF)
    struck(play, Status.GOOD, Status.DEAD, Status.GOOD, Status.ASHES)
    pack(play, CLERIC, BOW=1, PLATE=1)
    pack(play, WIZARD, MACE=1)
    assert all_ready(play, full) == ""


def test_only_what_they_do_not_need_is_handed_on(play):
    """The one bow in the Paladin's pack is for him, not readied as it is."""
    pack(play, PALADIN, BOW=1)
    assert hand_on(look(play.sm), "weapons") is None
    pack(play, PALADIN, BOW=2)
    assert hand_on(look(play.sm), "weapons") == (1, 4, "f")


def test_the_gift_that_helps_most_is_first(play):
    """The sword is more to a bare Thief than to the Paladin with a dagger."""
    bare(play, THIEF)
    member(play, PALADIN).character.weapon = WeaponType.DAGGER
    pack(play, WIZARD, SWORD=1, MACE=1)
    assert hand_on(look(play.sm), "weapons") == (3, 4, "g")


def test_a_gift_that_never_comes(play, full, monkeypatch):
    """The piece stays with its giver, again and again."""
    pack(play, WIZARD, SWORD_P2=1)
    monkeypatch.setattr(special_commands, "add_item", lambda *taken: pack(play, WIZARD, SWORD_P2=1))
    end, keys = run(play, ordered(full, ready()))
    assert end == Failed("refused") and "".join(keys) == "h31wk" * 2


def test_gear_never_goes_to_and_fro(assets, full):
    dice = random.Random(1)
    for seed in range(40):
        play = new_game(assets, seed)
        for i in range(4):
            pack(play, i, **{kind.name: dice.randrange(3) for kind in dice.sample(list(WeaponType)[1:], 3)})
            pack(play, i, **{kind.name: dice.randrange(3) for kind in dice.sample(list(ArmorType)[1:7], 2)})
        struck(play, *dice.choices([Status.GOOD, Status.DEAD], (4, 1), k=3))
        all_ready(play, full)


# --- the healer -------------------------------------------------------------------


def healer(need, spot=HEALERS[1], amount=0):
    return Order("pay_healer", need, spot, amount, shop="healer", starving=TREE.starving)


def struck(play, *states):
    """A status for each, the dead and the ashes without hit points."""
    for m, status in zip(play.party.members, states):
        m.character.status = status
        if m.is_disabled():
            m.hp = 0


def alive(play):
    return [not m.is_disabled() for m in play.party.members]


@pytest.mark.parametrize("spot", HEALERS)
def test_from_sosaria_to_all_alive(play, full, spot):
    """Everyone dead but one."""
    rich(play, 0, *[FEES[RECALL]] * 3)
    struck(play, Status.DEAD, Status.GOOD, Status.DEAD, Status.ASHES)
    end, keys = run(play, ordered(full, healer("alive", spot)))
    assert end == Done() and all(alive(play)) and play.party.gold == 3 * FEES[RECALL] - (2 * FEES[RAISE] + FEES[RECALL]) and keys.count("t") == 3


@pytest.mark.parametrize("spot", HEALERS)
def test_from_sosaria_to_all_cured(play, full, spot):
    rich(play, *[FEES[CURE]] * 3, 0)
    struck(play, Status.POISONED, Status.GOOD, Status.POISONED, Status.GOOD)
    end, keys = run(play, ordered(full, healer("cured", spot)))
    assert end == Done() and play.party.gold == FEES[CURE] and keys.count("t") == 2
    assert all(m.status == Status.GOOD for m in play.party.members)


@pytest.mark.parametrize("spot", HEALERS)
def test_from_sosaria_to_all_healed(play, full, spot):
    rich(play, 900, 0, 0, 0)
    for m, hp in zip(play.party.members, (50, 100, 30, 70)):
        m.hp = hp
    end, keys = run(play, ordered(full, healer("hp", spot, 50)))
    assert end == Done() and play.party.gold == 900 - 2 * FEES[HEAL] and keys.count("t") == 2
    assert [m.hp == m.max_hp for m in play.party.members] == [True, True, True, False]


def test_the_worst_off_is_healed_first(play, full):
    """By their share: the Paladin has more hit points than the Wizard, and is worse off."""
    rich(play, 250, 0, 0, 0)
    for m, hp in zip(play.party.members, (45, 100, 40, 120)):
        m.hp = hp
    town(play, HEALERS[1])
    end, _ = run(play, ordered(full, healer("hp", amount=100)))
    assert end == Done() and member(play, 0).hp == 150 and member(play, 2).hp < 60


@pytest.mark.parametrize("poisoned", [1, 2, 3, 4])
def test_the_poisoned_are_healed_once(play, full, poisoned):
    """The poison takes a hit point again before the others are served."""
    rich(play, 5000, 0, 0, 0)
    struck(play, *[Status.POISONED] * poisoned)
    for m, hp in zip(play.party.members, (20, 25, 30, 35)):
        m.hp = hp
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("hp", amount=100)))
    assert end == Done() and keys.count("t") == 4 and play.party.gold == 5000 - 4 * FEES[HEAL]


def test_who_is_not_poisoned_is_healed_to_the_full(play, full):
    """The poisoned Cleric, as badly hurt, has enough."""
    rich(play, 1000, 0, 0, 0)
    struck(play, Status.GOOD, Status.POISONED)
    member(play, WIZARD).hp = member(play, CLERIC).hp = 95
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("hp", amount=100)))
    assert end == Done() and keys.count("t") == 1 and member(play, WIZARD).hp == 100 > member(play, CLERIC).hp


def test_the_worst_off_is_first_though_poisoned(play, full):
    rich(play, 200, 0, 0, 0)
    struck(play, Status.GOOD, Status.POISONED)
    member(play, CLERIC).hp, member(play, WIZARD).hp = 30, 35
    town(play, HEALERS[1])
    end, _ = run(play, ordered(full, healer("hp", amount=100)))
    assert end == Done() and member(play, CLERIC).hp > 90 and member(play, WIZARD).hp < 40


def test_of_the_poisoned_the_weakest_is_cured_first(play, full):
    """With gold for one cure: all lack it alike, and the poison takes the
    one with the fewest hit points first (discovery seed 993)."""
    rich(play, FEES[CURE], 0, 0, 0)
    struck(play, Status.POISONED, Status.GOOD, Status.POISONED, Status.POISONED)
    for m, hp in zip(play.party.members, (140, 150, 80, 110)):
        m.hp = hp
    town(play, HEALERS[1])
    run(play, ordered(full, healer("cured")))
    assert [m.status for m in play.party.members] == [Status.POISONED, Status.GOOD, Status.GOOD, Status.POISONED]


def test_a_healer_who_cured_one_before_the_gold_ran_out_is_not_set_aside(play, assets):
    """Discovery seed 881 died of poison with 419 gold, as the healer who
    had cured one of three was closed to it till it had 500 more."""
    rich(play, FEES[CURE], 0, 0, 0)
    struck(play, *[Status.POISONED] * 3)
    town(play, HEALERS[1])
    player = Player.new(assets)
    for _ in range(400):
        player.step(play.sm)
        play.sm.update(1 / 60)
        if play.party.gold < FEES[CURE] and player.choices and player.choices[-1].way == "pay_cure":
            break
    assert [m.status for m in play.party.members].count(Status.POISONED) == 2
    assert player.choices[-1].result == "done"
    assert not [way for way, *_ in player.planner._aside if way == "pay_cure"]


def test_a_healer_there_is_no_gold_for_has_failed(play, full):
    rich(play, FEES[CURE] - 1, 0, 0, 0)
    struck(play, Status.POISONED)
    town(play, HEALERS[1])
    assert run(play, ordered(full, healer("cured")))[0] == Failed("no gold")


def test_one_dead_and_one_in_ashes(play, full):
    rich(play, 700, 700, 0, 0)
    struck(play, Status.GOOD, Status.GOOD, Status.ASHES, Status.DEAD)
    town(play, HEALERS[1])
    assert run(play, ordered(full, healer("alive")))[0] == Done()
    assert all(alive(play)) and play.party.gold == 0


def test_gold_for_the_dead_but_not_for_the_ashes(play, full):
    """Who comes first in the party is passed over."""
    rich(play, 100, 100, 100, 200)
    struck(play, Status.ASHES, Status.GOOD, Status.GOOD, Status.DEAD)
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("alive")))
    assert end == Done() and alive(play) == [False, True, True, True]
    assert keys.count("j") == 1 and play.party.gold == 0


def test_the_dead_are_fed_at_the_counter(play, full):
    """The last thing before the healer is spoken to, the gold in one hand."""
    party(play, (121, 0, 0, 0), (900, 100, 0, 0), dead=[1, 2])
    town(play, HEALERS[1], away=1)
    end, keys = run(play, ordered(full, healer("alive")))
    said = "".join(key if len(key) == 1 else f"<{key}>" for key in keys)
    assert end == Done() and said == "h12f30<return>h13f30<return>h14f30<return>t1<up>32yj1t1<up>33y"
    assert run(play, ordered(full, healer("alive"))) == (Done(), [])


def test_no_sharing_at_the_counter_if_it_is_even(play, full):
    party(play, (31, 30, 30, 31), (500, 0, 0, 0), dead=[1])
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("alive")))
    assert end == Done() and "h" not in keys


@pytest.mark.parametrize("food", [(0,) * 4, (99, 0, 0, 0), (33, 0, 33, 33), (TREE.starving, TREE.starving - 1, TREE.starving, TREE.starving)])
def test_the_hungry_raise_nobody(play, full, food):
    """A share with the dead would leave the living under 25 each, starving:
    nothing is handed over, and nothing paid."""
    party(play, food, (500, 0, 0, 0), dead=[1])
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("alive")))
    assert end == Failed("too little food") and not {"h", "t"} & set(keys)
    assert foods(play)[1] == food[1] and golds(play)[0] == 500 and not alive(play)[1]


def test_food_taken_back_is_shared_again(play, full):
    party(play, (120, 0, 0, 0), (500, 0, 0, 0), dead=[1])
    town(play, HEALERS[1])
    taken = [118, 119, 120]  # one is eaten each time

    def take_back(_):
        if taken and look(play.sm).waiting == "command" and member(play, 1).food:
            party(play, (taken.pop(), 0, 0, 0), golds(play))

    end, _ = run(play, ordered(full, healer("alive")), take_back)
    assert end == Done() and not taken and alive(play)[1] and member(play, 1).food >= 28


def test_only_a_raising_feeds_the_dead(play, full):
    party(play, (80, 0, 0, 0), (500, 0, 0, 0), dead=[3])
    member(play, 1).character.status = Status.POISONED
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("cured")))
    assert end == Done() and "h" not in keys


def test_a_service_without_effect(play, full, monkeypatch):
    monkeypatch.setattr(type(member(play, 0)), "heal", lambda m, kind: False)
    struck(play, Status.GOOD, Status.POISONED, Status.POISONED, Status.GOOD)
    town(play, HEALERS[1])
    end, keys = run(play, ordered(full, healer("cured")))
    assert end == Failed("refused") and keys.count("t") == 2 and play.party.gold == 1000


def test_a_cure_that_worked_is_not_counted_though_they_are_poisoned_again(play, full):
    """Two in turn: whoever was served, once the next visit is on."""
    rich(play, 5000, 0, 0, 0)
    struck(play, Status.POISONED, Status.POISONED)
    town(play, HEALERS[1])
    again = [1] * 6

    def poison(_):
        if look(play.sm).question == "talk:member":
            for m in play.party.members[:2]:
                if again and m.status == Status.GOOD:
                    again.pop()
                    m.character.status = Status.POISONED

    end, keys = run(play, ordered(full, healer("cured")), poison)
    assert end == Done() and not again and keys.count("t") == 8 and play.party.gold == 5000 - 8 * FEES[CURE]


# --- the tables -------------------------------------------------------------------


def test_the_tables_say_what_the_shops_do(assets):
    """Dawn's smiths deal in more; the hands don't go there yet."""
    def items(kind):
        return [i for v in assets.vendor_classes[kind].vendors for i in v.items if not v.id.startswith("DAWN")]

    named = {"torch": "torches", "key": "keys", "gem": "gems", "powder": "time_stops"}
    sold = {("guild", named[i.guild_item_type]): (i.guild_item_type[0], i.quantity, i.price)
            for i in items("GUILDITEM") if i.guild_item_type in named}
    assert sold == {row: (lot.letter, lot.size, lot.price) for row, lot in SUPPLIES.items()}

    for shop, kind, pieces, named in (
        ("weapons", "WEAPON", WeaponType, "weapon_type"), ("armour", "ARMOR", ArmorType, "armor_type")
    ):
        letters = {i.choice: getattr(i, named) for i in items(kind)}
        order = [piece.name for piece in pieces]
        assert "".join(sorted(letters)) == SMITHS[shop].deals_in
        assert all(order["abcdefghijklmnop".index(c)] == name for c, name in letters.items())
        assert {i.price for i in items(kind) if i.choice == "b"} == {prices(shop)["b"]}

    healer = {i.heal_type: i.price for i in items("HEALER")}
    rows = {(need, s.number, s.price) for (_, need), services in SERVICES.items() for s in services}
    assert rows == {("cured", "1", healer["CURE"]), ("hp", "2", healer["FULLHEAL"]),
                    ("alive", "3", healer["RESURRECT"]), ("alive", "4", healer["RECALL"])}


# --- every shop --------------------------------------------------------------------


@pytest.mark.parametrize("shop, does, need, amount", [
    ("grocer", "buy", "food", 200), ("guild", "buy", "torches", 10), ("weapons", "buy", "armed", 0),
    ("armour", "buy", "armoured", 0), ("healer", "pay_healer", "cured", 0),
])
def test_every_shop_of_the_game(assets, shop, does, need, amount):
    """From its town's gate, those over the sea too. Only Death Gulch's grocer
    takes a key. If someone is in the way, as in Grey, the same order again does it."""
    spots = everything().spots(shop)
    assert len(spots) >= 3
    for spot in spots:
        play, chart = new_game(assets, exp=0), Chart.full(assets)
        rich(play, 1000, 0, 0, 0)
        carry(play, "keys", 1, 0, 0, 0)
        carry(play, "torches", 0, 0, 0, 0)
        bare(play, PALADIN)
        struck(play, Status.GOOD, Status.POISONED)
        (play.party.x, play.party.y), = chart.ways_in(spot.map_id)
        hands = Hands(chart)
        hands.give(Order(does, need, spot, amount, shop=shop))
        end, _ = run(play, hands)
        assert end == Done(), spot
        assert holds(play, "keys") == (shop != "grocer" or spot.map_id != GULCH.map_id), spot


# --- kept, and played again ------------------------------------------------------


def run_loading(play, chart, order, **how):
    """New hands, and the order from a file, before every command."""
    hands = ordered(chart, order)

    def load(_):
        nonlocal hands, order
        if look(play.sm).waiting == "command":
            order = Order.from_dict(json.loads(json.dumps(order.to_dict())))
            hands = ordered(chart, order)

    class Latest:
        def step(self, sm):
            return hands.step(sm)

    return run(play, Latest(), load, **how)


def test_a_saved_and_loaded_order_goes_on(play, full):
    party(play, (0, 0, 0, 0), (110, 90, 130, 120))
    end, keys = run_loading(play, full, buy())
    assert end == Done() and bought(play) and keys.count("t") == 4


def test_so_do_the_other_shops(play, full):
    party(play, (90,) * 4, (900, 900, 900, 900), dead=[2, 3])
    bare(play, 0, 1)
    for order in (supplies("torches", 12), gear("weapons", WEAPONS[1]), healer("alive", HEALERS[2])):
        assert run_loading(play, full, order)[0] == Done()
    assert holds(play, "torches") == 15 and weapons(play)[:2] == [WeaponType.DAGGER] * 2 and all(alive(play))


def test_the_same_seed_gives_the_same_keys(assets, full):
    def game():
        play = new_game(assets, 7, exp=0)
        party(play, (5, 60, 10, 0), (400, 0, 300, 0))
        play.screen.random_encounters_enabled = True
        return run(play, ordered(full, buy()))

    assert game() == game()


# --- better gear, with the gold beyond a raising for each of the dead ----------------


def better(shop, spot):
    return Order("buy", f"outfitted:{shop}", spot, 1, shop=shop)


def outfitted(play, shop):
    """What the planner sees once the hands are done: nothing better to buy."""
    return shop not in view_of(play.party, Spot(0, 0, 0)).buys


def test_the_best_piece_the_gold_buys_goes_to_the_worst_off(play, full):
    """A bow for the Paladin and his dagger; the 50 left buy nothing better."""
    rich(play, 400, 0, 0, 0)
    member(play, PALADIN).character.weapon = WeaponType.DAGGER
    assert not outfitted(play, "weapons")
    end, keys = run(play, ordered(full, better("weapons", WEAPONS[0])))
    assert end == Done() and keys.count("t") == 1
    assert weapons(play) == [WeaponType.BOW, WeaponType.MACE, WeaponType.DAGGER, WeaponType.SLING]
    assert play.party.gold == 50 and outfitted(play, "weapons")


def test_a_raising_is_kept_for_the_dead(play, full):
    rich(play, 600, 0, 0, 0)
    member(play, PALADIN).character.weapon = WeaponType.DAGGER
    member(play, WIZARD).character.status = Status.DEAD
    end, _ = run(play, ordered(full, better("weapons", WEAPONS[0])))
    assert end == Done() and weapons(play)[PALADIN] == WeaponType.SLING
    assert play.party.gold == 540 and outfitted(play, "weapons")


def test_better_armour_for_who_may_wear_it(play, full):
    """Chain for the Cleric in cloth, not for the Paladin in leather; the
    Wizard may wear nothing better than cloth."""
    rich(play, 600, 0, 0, 0)
    end, _ = run(play, ordered(full, better("armour", ARMOUR[0])))
    assert end == Done() and outfitted(play, "armour") and play.party.gold == 25
    assert armours(play) == [ArmorType.LEATHER, ArmorType.CHAIN, ArmorType.CLOTH, ArmorType.LEATHER]


def test_the_smiths_letters_are_the_pieces():
    """What the hands ask for at the counter is the piece they mean."""
    assets = AssetManager()
    assets.load_definitions()
    for shop, name in (("weapons", "WEAPON"), ("armour", "ARMOR")):
        for smith in assets.vendor_classes[name].vendors:
            if smith.id != "DAWN":
                assert {i.choice: i.price for i in smith.items} == prices(shop)


def test_the_books_kind_of_each_vendor_type_has_one_home():
    from py_exodus.autoplay import services
    from py_exodus.hands.shops import KINDS
    from py_exodus.quest import fill

    assert set(KINDS) == set(services._STANDS) - {"HORSE"} and set(KINDS.values()) == set(fill.SHOPS)  # no horses


def test_powders_are_bought_too_at_the_same_counter(play, full):
    """At the guild for gems, with gold to spare (the user, 2026-12-23)."""
    rich(play, 1000, 0, 0, 0)
    carry(play, "gems", 0, 0, 0, 0)
    carry(play, "powder", 1, 0, 0, 0)
    end, _ = run(play, ordered(full, replace(supplies("gems", 1), also=[["time_stops", 2]])))
    assert end == Done() and holds(play, "gems") == 1 and holds(play, "powder") == 2
    assert play.party.gold == 1000 - PIECE["gem"] - PIECE["powder"]


def test_no_trip_is_made_for_powders_alone(play, full):
    """What it was sent for came to hand on the way: it does not go on to the guild."""
    rich(play, 1000, 0, 0, 0)
    carry(play, "gems", 1, 0, 0, 0)
    carry(play, "powder", 0, 0, 0, 0)
    end, keys = run(play, ordered(full, replace(supplies("gems", 1), also=[["time_stops", 2]])))
    assert end == Done() and not keys and not holds(play, "powder")
