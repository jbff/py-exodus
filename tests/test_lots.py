"""Choices as good as each other fall by the dice in Discovery, thrown once a
game (py_exodus/lots.py; the user, 2026-12-26): different numbers go different
ways, one number always the same one, and never to and fro."""
import json
import random

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA
from py_exodus.hands import below, rounds
from py_exodus.hands.answers import Done
from py_exodus.hands.castle_jobs import plan_known
from py_exodus.hands.chart import SIZE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.order import Order
from py_exodus.hands.route import find
from py_exodus.lots import Lots
from py_exodus.player.player import Player
from py_exodus.quest import costs, tree
from py_exodus.quest.book import Book
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import DUNGEONS, Spot
from tests.test_hands_castle import ALL, CASTLE, SPOT, calm, inside, ready  # noqa: F401
from tests.test_hands_go import assets, full, play  # noqa: F401
from tests.test_hands_lord_british import run
from tests.test_hands_shops import ordered
from tests.test_hands_talk import streets

NUMBERS = range(12)
TOWNS = [MAP_NAME_TO_ID[name] for name in ("BRITISH", "LCB", "YEW", "MONTOR_W")]  # in the others one order is the best


def field(assets, number):  # noqa: F811
    """Sosaria, were it all grass."""
    chart = Chart.blank(assets, Lots(number))
    chart._lands[SOSARIA] = ["grass"] * SIZE * SIZE
    return chart


def bends(squares):
    ways = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(squares, squares[1:])]
    return sum(a != b for a, b in zip(ways, ways[1:]))


# --- the number ----------------------------------------------------------------


def test_the_dice_of_the_game_are_not_thrown_for_it():
    random.seed(5)
    first = random.random()
    random.seed(5)
    number = Lots.thrown().number
    assert Lots.thrown().number == number and random.random() == first
    assert Lots.thrown().number != number  # they lie otherwise now


def test_without_a_number_the_order_is_as_ever():
    squares = [(3, 1), (1, 2), (2, 9)]
    assert not Lots() and Lots().mixed(squares) == squares and Lots().rank((3, 1)) == (3, 1)


def test_each_number_has_an_order_of_its_own():
    squares = [(x, 0) for x in range(10)]
    orders = [Lots(n).mixed(squares) for n in NUMBERS]
    assert all(sorted(order) == squares for order in orders) and len(set(map(tuple, orders))) == len(orders)
    assert orders == [Lots(n).mixed(squares[::-1]) for n in NUMBERS]  # however they come


# --- the ways ------------------------------------------------------------------


def test_of_squares_as_near_any_may_be_the_one(assets):  # noqa: F811
    goals = [(30, 20), (30, 40), (20, 30), (40, 30)]
    found = [find(field(assets, n), SOSARIA, (30, 30), goals).squares[-1] for n in range(40)]
    assert set(found) == set(goals)
    assert all(find(field(assets, n), SOSARIA, (30, 30), [*goals, (30, 31)]).squares == ((30, 31),) for n in NUMBERS)  # a nearer one always


def test_a_way_is_as_short_as_ever_and_no_stair(assets):  # noqa: F811
    ways = [(find(field(assets, n), SOSARIA, (30, 30), [(37, 35)])) for n in (None, *NUMBERS)]
    assert {way.steps for way in ways} == {12} and len({way.squares for way in ways}) == 2
    assert all(bends([(30, 30), *way.squares]) == 1 for way in ways)


def test_on_the_way_the_same_square_stays_the_nearest(assets):  # noqa: F811
    goals = [(30, 20), (30, 40), (20, 30), (40, 30), (25, 25), (35, 35)]
    for n in NUMBERS:
        chart, at = field(assets, n), (30, 30)
        goal, left = find(chart, SOSARIA, at, goals).squares[-1], 10
        while at != goal:
            way = find(chart, SOSARIA, at, goals)  # asked anew at every step
            assert way.squares[-1] == goal and way.steps == left
            at, left = way.squares[0], left - 1


def test_below_ground_too(play, assets):  # noqa: F811
    """The top level of a dungeon, from its way in, to all the squares as far
    from it as each other, where there are the most of them."""
    members, dungeon, ends = look(play.sm).members, DUNGEONS[0], []
    for n in (None, *NUMBERS):
        levels = Chart.blank(assets, Lots(n)).levels
        levels.fill()
        start, first = (*levels.way_out(dungeon)[0], 0, "east"), {}
        for cost, at, _ in below.spread(levels, dungeon, start, members, 1):
            first.setdefault(at[:3], cost)
        by_cost = {}
        for at, cost in first.items():
            by_cost.setdefault(cost, set()).add(at)
        cost, goals = max(sorted(by_cost.items()), key=lambda near: len(near[1]))
        way = below.find(levels, dungeon, start, goals, members, 1)
        assert way.steps == cost
        ends.append((first, way.squares[-1][:3]))
    assert all(first == ends[0][0] for first, _ in ends)  # no way is longer for it
    assert len({end for _, end in ends}) > 1


# --- the round of a town -------------------------------------------------------


@pytest.mark.parametrize("town", TOWNS)
def test_a_town_is_walked_in_more_than_one_order_and_in_at_the_gate_first(assets, town):  # noqa: F811
    gate = next(p for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == town)
    here, street, found = (gate.start_x, gate.start_y), set(streets(assets, town)), []
    for n in NUMBERS:
        chart = Chart.blank(assets, Lots(n))
        chart.enter(town)
        want = street & rounds.inside(chart, town)
        stops, steps = rounds.plan(chart, town, here, street, want, (), ()), chart._steps(town, {here})
        assert steps[stops[0]] == min(steps[at] for at in stops)
        assert all(rounds.showing(chart, town, stops, {at}) for at in want)
        assert stops == rounds.plan(chart, town, here, street, want, (), ())
        found.append(tuple(stops))
    assert len(set(found)) > 1


# --- the Castle of Death, in the real game -------------------------------------


def explored(ready, assets, number):  # noqa: F811
    inside(ready)
    chart, squares = Chart.blank(assets, Lots(number)), []

    def note(_):
        sight = look(ready.sm)
        if sight.place == "town" and (not squares or squares[-1] != (sight.x, sight.y)):
            squares.append((sight.x, sight.y))

    end, _ = run(ready, ordered(chart, Order("explore_castle", "castle_plan", SPOT)), note)
    assert end == Done() and plan_known(chart, ALL)
    return tuple(squares)


def test_the_castle_is_looked_over_by_another_way_in_another_game(ready, assets, calm):  # noqa: F811
    routes = [explored(ready, assets, n) for n in range(4)]
    assert len(set(routes)) > 1 and explored(ready, assets, 0) == routes[0]
    for squares in routes:
        assert not any(a == c and b == d for a, b, c, d in zip(squares, squares[1:], squares[2:], squares[3:]))  # to and fro


# --- the planner's places, and the save ----------------------------------------


def test_places_as_near_as_each_other_fall_by_it_too(monkeypatch):
    spots, chosen = [Spot(SOSARIA, x, 5) for x in range(6)], []
    monkeypatch.setattr(Planner, "_travel", lambda self, spot, kind=None: 7)
    monkeypatch.setattr(Planner, "_risk", lambda self, way, spot: 0)
    t = tree.load()
    for n in (None, *NUMBERS):
        chosen.append(Planner(t, costs.load(), Lots(n))._nearest(t.ways["talk"], spots))
    assert chosen[0] == spots[0] and len(set(chosen)) > 1


def test_the_number_is_saved_with_the_game(assets):  # noqa: F811
    random.seed(3)
    player = Player.new(assets, discovery=True)
    known = json.loads(json.dumps(player.known()))
    again = Player.knowing(known, assets)
    assert player.chart.lots and known["lots"] == player.chart.lots.number == again.chart.lots.number
    assert again.chart.levels.lots is again.chart.lots is again.planner._lots
    del known["lots"]  # a game saved before there was one goes on as it was
    assert not Player.knowing(known, assets).chart.lots


def test_a_walkthrough_has_none(assets):  # noqa: F811
    player = Player.new(assets)
    assert not player.chart.lots and "lots" not in player.known() and not Player(assets, Book()).chart.lots
