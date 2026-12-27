"""The planner's errands done by the hands, in the real game."""
import pytest

from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.entities.upkeep import RAISE, healer_prices
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.player.orders import order_for
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import Spot
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game
from tests.test_hands_shops import CLERIC, GROCERS, alive, foods, golds, party, town

STANDS = {spot.map_id: spot for spot in GROCERS[:2]}  # in Britain, and in Yew, which has a healer


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


class Trip:
    """What the planner sends the party for until everyone is alive, or it
    wants gold or nobody is left; it is asked again after every key.
    ``trouble`` may change the party once an errand has gone on for so many keys."""

    def __init__(self, play, way="", after=0, trouble=None, limit=3000 * AGE_EVERY_OFF_SOSARIA):  # a rest in a town takes that many times the turns
        self.play, self.sent, self.unfed, self.keys, self.refused, self.short = play, [], [], 0, [], []
        planner, book, chart = Planner(tree.load(), costs.load()), fill.everything(), Chart.full(play.asset_mgr)
        hands, orders, errand, here = Hands(chart), {}, None, 0
        while any(alive(play)) and not all(alive(play)):
            chosen = planner.now(self.now(), book)
            if chosen is not errand:
                errand, does = chosen, planner.tree.ways[chosen.way]
                self.sent.append((errand.way, foods(play)))
                if does.does == "hunt":
                    break
                if id(errand) not in orders:
                    orders[id(errand)] = errand, order_for(errand, does, planner.tree)
                hands.give(orders[id(errand)][1])
            before = alive(play), foods(play)
            answer = hands.step(play.sm)
            while not isinstance(answer, (Done, Failed, Press)):
                answer = hands.step(play.sm)
            self.unfed += [before[1] for was, is_ in zip(before[0], alive(play)) if is_ and not was and self.hungry(before[1], before[0])]
            if isinstance(answer, Press):
                self.keys += 1
                planner.tick(1)
                assert self.keys < limit, self.sent
                here += errand.way == way
                if trouble and here == after:
                    trouble(play)
                    trouble = None
            else:
                if answer == Failed("refused") and "alive" in planner.tree.ways[errand.way].yields:
                    self.refused.append(errand.way)  # nobody in the game refuses a raising
                if answer == Failed("too little food"):
                    self.short.append(len(self.sent))  # where the next errand will be
                planner.over("done" if answer == Done() else "failed", self.now(), book, 0)
                errand = None
        self.troubled = trouble is None
        self.ways = [way for way, _ in self.sent]

    def now(self):
        sight = look(self.play.sm)
        # The full chart knows the Castle of Death whole (player/trips.known).
        return view_of(self.play.party, Spot(sight.map_id, sight.x, sight.y), known=frozenset({"castle_plan"}))

    @staticmethod
    def hungry(food, living):
        """Someone dead had nothing, though there was a ration for each."""
        return sum(food) >= len(food) and not all(food[i] for i, up in enumerate(living) if not up)


def start(assets, seed, stand, food, dead, gold=3000):
    play = new_game(assets, seed, exp=0)
    party(play, food, (gold, 0, 0, 0), dead=dead)
    town(play, STANDS[stand])
    return play


#: Two dead with the living on 45 each, and three with the last one on 90 or 60.
POSITIONS = [((45, 0, 0, 45), (1, 2)), ((90, 0, 0, 0), (1, 2, 3)), ((60, 0, 0, 0), (1, 2, 3))]


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("stand", STANDS)
@pytest.mark.parametrize("food, dead", POSITIONS)
def test_the_dead_are_fed_raised_and_live_on(assets, seed, stand, food, dead):
    """A hundred turns later all are alive, and each was paid for once: what
    else is gone is in their packs as food, but for what was eaten."""
    play = start(assets, seed, stand, food, dead)
    trip = Trip(play)
    for _ in range(100):
        play.press("space")
    assert all(alive(play)) and not trip.unfed and not trip.refused, trip.sent
    assert trip.ways[:2] == ["grocer", "pay_raise"], trip.sent
    left = 3000 - healer_prices()[RAISE] * len(dead) - sum(m.food for m in play.party.members)
    assert sum(golds(play)) >= left, trip.sent


def hurt(play):
    for m in play.party.members:
        m.hp = 0 if m.is_disabled() else 15


def hungry(play):
    for m in play.party.members:
        m.food = m.food if m.is_disabled() else 9


def peckish(play):
    """Enough for the living, until they share it with the dead."""
    for m in play.party.members:
        m.food = 0 if m.is_disabled() else 70 // sum(alive(play))


@pytest.mark.parametrize("trouble", (hurt, hungry, peckish))
@pytest.mark.parametrize("gold", (548, 590, 3000))
@pytest.mark.parametrize("food, dead", POSITIONS)
@pytest.mark.parametrize("after", (5, 25, 45, 60))
def test_whatever_cuts_in_the_dead_are_raised_fed(assets, trouble, gold, food, dead, after):
    """On the way to the counter, or there: the food may be taken back, and
    is shared again; or there is too little, and more is bought first."""
    play = start(assets, 0, 4, food, dead, gold)
    trip = Trip(play, "pay_raise", after, trouble)
    assert not trip.unfed and not trip.refused and len(trip.sent) < 20, trip.sent
    assert all(alive(play)) or (gold < 3000 and any(alive(play))), trip.sent


@pytest.mark.parametrize("food, dead", POSITIONS)
@pytest.mark.parametrize("after", (5, 45))
def test_the_hungry_raise_nobody_until_they_have_bought_food(assets, food, dead, after):
    """The raising ends for too little food; then the grocer, then the healer."""
    play = start(assets, 0, 4, food, dead)
    trip = Trip(play, "pay_raise", after, peckish)
    assert trip.short and all(trip.ways[i] == "grocer" and trip.ways[i + 1].startswith("pay_") for i in trip.short), trip.sent
    assert len(trip.short) <= 2 and all(alive(play)) and not trip.unfed and not trip.refused, trip.sent


@pytest.mark.parametrize("trouble", (hurt, hungry))
@pytest.mark.parametrize("after", range(1, 12, 2))
def test_a_cast_raising_after_an_interruption(assets, trouble, after):
    play = start(assets, 3, 4, (60, 60, 60, 0), (3,))
    cleric = play.party.members[CLERIC].character
    cleric.max_mp = cleric.mp = 99
    trip = Trip(play, "cast_raise", after, trouble)
    assert trip.troubled and not trip.unfed and not trip.refused and len(trip.sent) < 20 and all(alive(play)), trip.sent
