"""Finding the whirlpool (hands/sea_jobs.to_the_whirlpool, world/grounds.WHIRLPOOL_LOOP), in the real game."""
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands import jobs
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order, Walk
from py_exodus.hands.route import find
from py_exodus.hands.sea_jobs import to_the_whirlpool
from py_exodus.quest.book import Book
from py_exodus.world import grounds
from tests.test_hands_go import assets, full, play  # noqa: F401
from tests.test_hands_sea import BAY, FAR, OPEN_SEA, aboard, bay  # noqa: F401

LOOP = grounds.WHIRLPOOL_LOOP.waypoints


def order():
    return Order("to_the_whirlpool", "afloat", None)


@pytest.fixture(autouse=True)
def job(monkeypatch):
    """The tree's joining (task 6) is not here yet: the job is named for this test only."""
    monkeypatch.setitem(jobs.JOBS, "to_the_whirlpool", to_the_whirlpool)


def test_seen_it_is_sailed_at(bay, full):  # noqa: F811
    aboard(bay, OPEN_SEA)
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 53, 11
    assert to_the_whirlpool(order(), look(bay.sm), full) == Walk(SOSARIA, ((53, 11),), trip="whirlpool")


def test_followed_as_it_drifts_until_it_takes_the_ship(bay, full):  # noqa: F811
    aboard(bay, OPEN_SEA)
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 53, 11
    hands = Hands(full, Book())
    hands.give(order())
    for _ in range(3000):
        end = hands.step(bay.sm)
        if isinstance(end, (Done, Failed)):
            break
        bay.sm.update(1 / 60)
    assert end == Done() and str(bay.screen.map_id) == str(MAP_NAME_TO_ID["AMBROSIA"])


def test_not_seen_the_nearest_waypoint_and_then_on(bay, full):  # noqa: F811
    aboard(bay, (10, 62))
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 47, 17
    one = order()
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((2, 62),)
    bay.party.x, bay.party.y = 2, 62
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((20, 62),)


def test_lost_again_the_nearest_waypoint_not_the_first(bay, full):  # noqa: F811
    aboard(bay, (38, 60))
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 40, 60
    one = order()
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((40, 60),)
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 47, 17
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((40, 60),)  # where it was lost, first
    bay.party.x, bay.party.y = 40, 60
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((38, 62),)


def test_lost_in_a_bay_off_the_loop_it_is_looked_for_where_it_was(bay, full):  # noqa: F811
    """Seen in the west bay from its shore, then lost on the way to the
    ship: the search goes back to where it was, not to the rim (seed 4)."""
    aboard(bay, (26, 46))
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 28, 44
    one = order()
    to_the_whirlpool(one, look(bay.sm), full)
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 47, 17
    bay.party.x, bay.party.y = 20, 52
    assert to_the_whirlpool(one, look(bay.sm), full).goals == ((28, 44),)


def test_on_ambrosia_it_is_done(bay, full):  # noqa: F811
    aboard(bay, OPEN_SEA)
    assert to_the_whirlpool(order(), replace(look(bay.sm), map_id=MAP_NAME_TO_ID["AMBROSIA"]), full) == Done()


def test_with_no_ship_it_fails(bay, full):  # noqa: F811
    bay.party.dynamic_objects = []
    hands = Hands(full, Book())
    hands.give(order())
    assert hands.step(bay.sm) == Failed("no way")


def test_the_loop_is_no_hunting_circuit():
    assert grounds.WHIRLPOOL_LOOP not in grounds.circuits()
    assert len(LOOP) == 9 and all(x == 2 or y == 62 for x, y in LOOP if (x, y) != (20, 46))  # but the look into the bay


def test_every_waypoint_and_leg_is_open_sea(full):  # noqa: F811
    for a, b in zip(LOOP, LOOP[1:] + LOOP[:1]):
        assert full.open_to(SOSARIA, *a, Transport.SHIP)
        assert find(full, SOSARIA, a, {b}, craft=Transport.SHIP)


def test_the_loop_over_water_not_seen_looks_round_towards_the_waypoint(bay, assets, full):  # noqa: F811
    """Only the sea round the party is known: the leg's waypoint is not. With
    no way to it, the walk is to the frontier at sea nearest it."""
    from py_exodus.hands import look_round
    from tests.test_hands_look_round import box, patch

    aboard(bay, (10, 62))
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 47, 17
    chart = patch(assets, full, box(6, 14, 56, 63))
    sight = look(bay.sm)
    walk = to_the_whirlpool(order(), sight, chart)
    assert walk.goals == ((2, 62),) and chart.tile(SOSARIA, 2, 62) is None
    edge = look_round.frontier(chart, SOSARIA, Transport.SHIP, sight.seen)
    seek = walk.instead
    assert isinstance(seek, Walk) and seek.trip.startswith("look ") and seek.goals[0] in edge
    nearest = min(grounds.sosaria_steps(at, (2, 62)) for at in edge)
    assert grounds.sosaria_steps(seek.goals[0], (2, 62)) == nearest
    # and with no way known to that either, the frontier at sea it has a way to
    assert seek.instead == look_round.walk(sight, chart, edge) and seek.instead.trip.startswith("look ")


def test_on_a_full_chart_the_search_is_as_it_was(bay, full):  # noqa: F811
    aboard(bay, (10, 62))
    bay.screen.whirlpool.x, bay.screen.whirlpool.y = 47, 17
    assert to_the_whirlpool(order(), look(bay.sm), full) == Walk(SOSARIA, ((2, 62),), trip="leg 5")
