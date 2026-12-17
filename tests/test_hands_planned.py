"""The planner's errands done by the hands, in the real game."""
import pytest

from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import Spot
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game
from tests.test_hands_shops import alive, foods, golds, party, town

STANDS = {3: Spot(3, 48, 49), 4: Spot(4, 31, 17)}  # in Moon, and in Yew, which has a healer


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def errands(play, limit=3000):
    """What the planner sends the party for until everyone is alive, asked
    again after every key: [way, the food when it set out]."""
    planner, book, chart = Planner(tree.load(), costs.load()), fill.everything(), Chart.full(play.asset_mgr)
    hands, orders, sent, errand, keys = Hands(chart), {}, [], None, 0

    def now():
        sight = look(play.sm)
        return view_of(play.party, Spot(sight.map_id, sight.x, sight.y))

    while not all(alive(play)):
        chosen = planner.now(now(), book)
        if chosen is not errand:
            errand, way = chosen, planner.tree.ways[chosen.way]
            if id(errand) not in orders:
                orders[id(errand)] = errand, Order(way.does, errand.need, errand.spot, errand.amount, shop=way.spot or "")
            hands.give(orders[id(errand)][1])
            sent.append((errand.way, foods(play)))
        answer = hands.step(play.sm)
        while not isinstance(answer, (Done, Failed, Press)):
            answer = hands.step(play.sm)
        if isinstance(answer, Press):
            keys += 1
            planner.tick(1)
            assert keys < limit, sent
        else:
            planner.over("done" if answer == Done() else "failed", now(), book, 0)
            errand = None
    return sent


def raised(assets, seed, stand, food, dead):
    play = new_game(assets, seed, exp=0)
    party(play, food, (3000, 0, 0, 0), dead=dead)
    town(play, STANDS[stand])
    sent = errands(play)
    for _ in range(100):
        play.press("space")
    return play, sent


#: Two dead with the living on 45 each, and three with the last one on 90 or 60.
POSITIONS = [((45, 0, 0, 45), (1, 2)), ((90, 0, 0, 0), (1, 2, 3)), ((60, 0, 0, 0), (1, 2, 3))]


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("stand", STANDS)
@pytest.mark.parametrize("food, dead", POSITIONS)
def test_the_dead_are_fed_raised_and_live_on(assets, seed, stand, food, dead):
    """A hundred turns later all are alive, and each was paid for once."""
    play, sent = raised(assets, seed, stand, food, dead)
    assert all(alive(play)), sent
    taken = [way for way, _ in sent]
    assert taken[:3] == ["grocer", "feed_dead", "pay_raise"] and taken.count("grocer") == taken.count("feed_dead") == 1, sent
    assert all(min(had) > 0 for way, had in sent if way == "pay_raise"), sent
    assert sum(golds(play)) >= 3000 - 500 * len(dead) - 150, sent
