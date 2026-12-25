"""A chart that grows (the stage 7 design, section 8): one filled square by
square, in any order, answers every route and land question as one given the
same squares at once; and it counts what it learns."""
import random
from dataclasses import replace

import pytest

from py_exodus.constants import SOSARIA, Transport
from py_exodus.entities.upkeep import chest_gold_spell
from py_exodus.hands import fire, route, sea
from py_exodus.hands.chart import SIZE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import _land
from py_exodus.hands.order import Order
from py_exodus.player.trips import Trips
from py_exodus.quest import fill, tree
from py_exodus.quest.view import Spot
from py_exodus.world.loader import MapLoader
from tests.quest_helpers import BRITISH_GATE
from tests.test_hands_go import BRITAIN, GULCH, assets, full, play  # noqa: F401 (fixtures)

HOME = [(x, y) for y in range(32) for x in range(30, 64)]  # the quarter of Sosaria the game begins in
#: The party's own square, Britain's gate, two squares across the water (an
#: islet, and the land of Perinian's Depths), one at sea, one not in HOME.
PARTY, SEA = (45, 19), (50, 12)
CORNERS = (PARTY, (46, 19), (52, 14), (56, 7), SEA, (20, 20))
DOOR = (33, 32)  # Death Gulch's, before its grocer (tests/test_hands_go.py)


def hunt():
    return Order("hunt", "gold", Spot(SOSARIA, *BRITISH_GATE), prey=chest_gold_spell())


def answers(chart, trips, sight, order):
    """Every question a table made from the chart answers, as plain values."""
    lands = sea.lands(chart, SOSARIA)
    groups = {}
    for at, one in lands.items():
        groups.setdefault(one, set()).add(at)

    def found(a, b, craft=Transport.FOOT):
        way = route.find(chart, SOSARIA, a, [b], craft=craft.value)
        return way and (way.steps, way.squares)

    return {
        "lands": {frozenset(g) for g in groups.values()},
        "on foot": {(a, b): found(a, b) for a in CORNERS for b in CORNERS},
        "by ship": {b: found(SEA, b, Transport.SHIP) for b in CORNERS},
        "yells": chart.yells(SOSARIA),
        "unseen reach": fire.unseen_reach(chart, SOSARIA),
        "hunt's land": _land(order, chart),
        "walks": {b: trips._walk(sight, (b,)) for b in CORNERS},
        "on isle": trips.on_isle(sight),
    }


def given_at_once(assets, full, squares, map_id=SOSARIA):
    numbers, keep = full.to_dict()[str(map_id)], {y * SIZE + x for x, y in squares}
    return Chart.from_dict({str(map_id): [n if i in keep else None for i, n in enumerate(numbers)]}, assets)


def grown(assets, full, order, sight, asks):
    chart = Chart.blank(assets)
    trips, hunting = Trips(chart, tree.load(), fill.new()), hunt()
    for i, (x, y) in enumerate(order):
        chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))
        if i % 50 == 0:
            asks(chart, trips, replace(sight), hunting)  # every table is filled while the chart is small
    return chart, trips, hunting


@pytest.mark.parametrize("order", [HOME, random.Random(7).sample(HOME, len(HOME))], ids=["by rows", "shuffled"])
def test_a_chart_that_grew_answers_as_one_given_the_same_squares(assets, play, full, order):
    sight = look(play.sm)  # a party on foot beside Lord British's castle
    assert (sight.x, sight.y) == PARTY
    chart, trips, hunting = grown(assets, full, order, sight, answers)
    once = given_at_once(assets, full, HOME)
    grew = answers(chart, trips, replace(sight), hunting)
    assert grew == answers(once, Trips(once, tree.load(), fill.new()), replace(sight), hunt())
    assert grew["walks"][(46, 19)] and not grew["walks"][(20, 20)]  # it is asked of something


def test_the_chart_counts_what_it_learns(assets):
    chart = Chart.blank(assets)
    assert chart.changes == 0
    chart._put(SOSARIA, 5, 5, "grass")
    chart._put(SOSARIA, 5, 5, "grass")  # known already
    assert chart.changes == 1
    chart._put(SOSARIA, 5, 5, "floor")  # known as something else
    assert chart.changes == 2


def test_a_full_charts_count_stands_still_on_sosaria(play, full):
    before = full.changes
    full.note(look(play.sm))
    assert full.changes == before


def test_a_door_locked_again_on_entering_moves_the_count(assets):
    chart = Chart.full(assets)
    assert chart.locked(GULCH, *DOOR)
    chart._put(GULCH, *DOOR, "floor")  # noted open
    before = chart.changes
    chart.enter(GULCH)
    assert chart.changes == before + 1 and chart.locked(GULCH, *DOOR)


def test_an_empty_chart_reads_no_map(assets, monkeypatch):
    monkeypatch.setattr(MapLoader, "load_map", lambda *a, **k: pytest.fail("a map was read"))
    assert Chart.blank(assets).land(SOSARIA) == ()


@pytest.mark.parametrize("shuffled", [False, True], ids=["by rows", "shuffled"])
def test_a_town_filled_in_two_orders_has_the_same_pens_and_ways(assets, full, shuffled):
    squares = [(x, y) for y in range(SIZE) for x in range(SIZE)]
    if shuffled:
        random.Random(7).shuffle(squares)
    keepers = [(n.x, n.y) for n in MapLoader(assets).load_map(BRITAIN).npcs if n.vendor]
    stands = [at for keeper in keepers for at in full.stands(BRITAIN, keeper)]
    gate = next((p.start_x, p.start_y) for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == BRITAIN)
    assert stands
    chart = Chart.blank(assets)
    for i, (x, y) in enumerate(squares):
        chart._put(BRITAIN, x, y, full.tile(BRITAIN, x, y))
        if i % 50 == 0:
            for stand in stands:
                chart.pen(BRITAIN, stand)

    def asked(c):
        return [(c.pen(BRITAIN, s), route.find(c, BRITAIN, gate, [s])) for s in stands]

    assert asked(chart) == asked(full)


@pytest.mark.parametrize("map_id, craft", [(SOSARIA, Transport.FOOT), (SOSARIA, Transport.SHIP), (BRITAIN, Transport.FOOT)])
def test_a_walk_is_the_same_from_every_square_of_it(assets, full, map_id, craft):
    """``Chart.walks`` keeps one for all its squares: it is what a search
    from each of them finds, off some squares too, and as the chart grows."""
    dice, chart = random.Random(7), Chart.blank(assets)
    squares = dice.sample([(x, y) for y in range(SIZE) for x in range(SIZE)], SIZE * SIZE)
    for part in (squares[:3000], squares[3000:3900], squares[3900:]):
        for x, y in part:
            chart._put(map_id, x, y, full.tile(map_id, x, y))
        for off in ((), frozenset(dice.sample(squares, 300))):
            for at in dice.sample(squares, 150):
                assert chart.walks(map_id, {at}, craft, off) == set(chart._steps(map_id, {at}, craft, off))


def test_no_square_off_a_towns_edge_is_open_but_as_a_way_out(assets, full):
    """``Chart.walks`` takes every open square that takes nobody away for one
    the party can come back from: none off the map may be."""
    for chart in (full, Chart.blank(assets)):
        for map_id in (m for m in assets.map_defs if chart._holds(m) and not chart.wraps(m)):
            for craft in Transport:
                for x, y in chart.open_squares(map_id, craft).keys() - chart.away_squares(map_id).keys():
                    assert 0 <= x < SIZE and 0 <= y < SIZE, (map_id, craft, x, y)
            assert all(chart.takes_away(map_id, *at) for i in range(-1, SIZE + 1) for at in ((i, -1), (-1, i), (i, SIZE), (SIZE, i)))


def test_the_hunts_shore_is_the_charts_as_it_is_now(assets, full):
    near = sorted(HOME, key=lambda at: abs(at[0] - BRITISH_GATE[0]) + abs(at[1] - BRITISH_GATE[1]))
    chart, order = Chart.blank(assets), hunt()
    for x, y in near[:200]:
        chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))
    begun = _land(order, chart)
    for x, y in near[200:]:
        chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))
    assert _land(order, chart) == _land(hunt(), chart) != begun
    assert "shore" not in order.memory and "gates" not in order.memory


def test_a_hunt_saved_with_the_old_memory_loads(assets, full):
    order = Order.from_dict({**hunt().to_dict(), "memory": {"shore": [[1, 1]], "gates": [[2, 2]]}})
    assert _land(order, full) == _land(hunt(), full)
