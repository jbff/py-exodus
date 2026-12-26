"""The risk rule (py_exodus/entities/risk.py): a danger's toll in gold, from
the game's own odds, and whether it is worth what it brings."""
import random

import pytest

from py_exodus.entities import risk
from py_exodus.entities.upkeep import CURE, FOOD, chest_gold_hand, fee, healer_prices, piece_prices
from py_exodus.world import chests
from py_exodus.world.dungeon import GREMLINS_TAKE
from py_exodus.world.shots import FIRES, SURFACE_HITS, SURFACE_MOST

RAISING = fee("dead")


def test_no_shot_kills_a_member_it_cannot_reach():
    """A hit takes ``SURFACE_MOST`` at most: over that a turn in reach is free,
    and so are two turns over twice that."""
    assert risk.shots([SURFACE_MOST + 1] * 4, 1) == 0
    assert risk.shots([2 * SURFACE_MOST + 1] * 4, 2) == 0
    assert risk.shots([SURFACE_MOST] * 4, 1) > 0
    assert risk.shots([1, 1, 1, 1], 0) == 0


def test_one_turn_in_reach_is_the_games_odds():
    """One member whom every hit kills, beside three whom none can: half
    the turns a shot, so half a raising."""
    assert FIRES == chests.ROLLS // 2 and risk.shots([min(SURFACE_HITS), 500, 500, 500], 1) == RAISING // 2


def test_a_wipe_costs_far_more_than_its_raisings():
    alone = risk.shots([min(SURFACE_HITS)], 1)
    assert alone == (1 + risk.LOST_IN_RAISINGS) * RAISING // 2


def test_sure_deaths_cost_their_fees_and_a_wipe_the_game():
    assert risk.sure(2 * RAISING, False) == 2 * RAISING
    assert risk.sure(4 * RAISING, True) == (4 + risk.LOST_IN_RAISINGS) * RAISING


def test_a_long_line_of_fire_is_priced_at_once():
    """Thirty turns in reach, for a party it may or may not kill: no wait in
    the middle of a step. What keeps it short, counted and not timed: the
    sums of each number of shots are worked out once, from those of one shot
    fewer; shots that take the same in all are one sum, so there are no more
    sums than totals; and no sums are worked out for a number of shots that
    cannot kill, or cannot fail to."""
    turns, hps = 30, [1400, 900, 1500, 1200]
    for cached in (risk._sums, risk._taken):
        cached.cache_clear()
    assert risk.shots(hps, turns) > 0
    worked = risk._sums.cache_info()
    assert worked.misses == worked.currsize <= turns + 1  # each number of shots once, however often it is asked
    assert worked.hits > 0  # and it was asked more than once
    assert all(len(risk._sums(hits)) <= hits * SURFACE_MOST + 1 for hits in range(turns + 1))
    risk._sums.cache_clear()
    assert risk._taken.__wrapped__(1, 2 * SURFACE_MOST) == 0.0 and risk._taken.__wrapped__(turns, min(SURFACE_HITS)) == 1.0
    assert risk._sums.cache_info().misses == 0  # neither needed a sum


def test_more_turns_and_fewer_hit_points_cost_more():
    tolls = [risk.shots([hp] * 4, turns) for turns in (1, 2, 3) for hp in (150, 100, 50)]
    assert [risk.shots([150] * 4, turns) for turns in (1, 2, 3, 4)] == sorted({risk.shots([150] * 4, t) for t in (1, 2, 3, 4)})
    assert all(risk.shots([hp] * 4, 2) > risk.shots([hp + 50] * 4, 2) for hp in (50, 100))
    assert all(toll >= 0 for toll in tolls)


def test_the_shots_toll_is_what_the_game_deals(monkeypatch):
    """Two turns in reach of a party at 100 each, played with the game's
    dice: the raisings it costs on average are the toll, the wipe aside."""
    rng, games, dead = random.Random(7), 20_000, 0
    for _ in range(games):
        hps = [100] * 4
        for _turn in range(2):
            if rng.randrange(chests.ROLLS) < FIRES:
                hps = [hp - chests.c64_bomb_damage(0, rng) for hp in hps]
        dead += sum(hp < 1 for hp in hps)
    monkeypatch.setattr(risk, "LOST_IN_RAISINGS", 0)
    assert risk.shots([100] * 4, 2) == pytest.approx(dead / games * RAISING, rel=0.1)


def test_a_trap_that_can_kill_nobody_costs_its_cures():
    """Over the bomb's most: the poison's cure for the opener and the gas's
    for everyone, by the chances the game rolls them with."""
    sprung = 1 / chests.TRAPPED * (1 - 20 / chests.ROLLS)  # trapped, and not dodged at a factor of 20
    cures = sprung * (3 / 16 + 4 * 1 / 16) * healer_prices()[CURE]
    assert risk.trap([SURFACE_MOST + 1] * 4, 0, 20) == pytest.approx(cures, abs=1)


def test_a_better_dodger_and_a_fitter_party_pay_less():
    assert risk.trap([60] * 4, 0, 154) < risk.trap([60] * 4, 0, 20) < risk.trap([30] * 4, 0, 20)
    assert risk.trap([150] * 4, 0, chests.ROLLS) == 0  # a trap always dodged


def test_the_acid_is_the_openers_alone():
    """A hurt opener may die of the acid; the same member, not opening, may not."""
    assert risk.trap([20, 150, 150, 150], 0, 20) > risk.trap([20, 150, 150, 150], 1, 20)


def test_a_new_party_opens_its_chests_and_a_hurt_one_does_not():
    """The rule itself: worth it for what brings more gold than the toll."""
    assert risk.worth(risk.trap([150] * 4, 0, 20), chest_gold_hand())
    assert not risk.worth(risk.trap([40] * 4, 0, 20), chest_gold_hand())
    assert not risk.worth(41, 41) and risk.worth(40, 41)


# --- below ground -------------------------------------------------------------


def test_the_bomb_of_a_chest_is_its_levels():
    """On Sosaria and on a dungeon's first level the bomb is the same; deeper
    it takes more, and a party it could not kill up there it may kill."""
    assert chests.bomb_hits(0) == SURFACE_HITS
    hps = [max(chests.bomb_hits(0)) + 1] * 4
    assert risk.trap(hps, 0, 20) == risk.trap(hps, 0, 20, 0) < risk.trap(hps, 0, 20, 3) < risk.trap(hps, 0, 20, 7)


def test_a_way_that_crosses_nothing_costs_nothing():
    assert risk.crossing([1, 1, 1, 1], 0, [], 0, 4) == 0


def test_a_trap_on_the_way_is_the_bomb_of_its_level():
    """Dodged for everyone by the first member, or taken by each of the
    living: nothing over the bomb's most, a raising where it must kill."""
    most = max(chests.bomb_hits(7))
    assert risk.crossing([most + 1] * 4, 0, [7], 0, 4) == 0
    assert risk.crossing([most + 1] * 4, 0, [7, 7, 7], 0, 4) == 0  # each weighed at the hit points they have now
    assert risk.crossing([1, 500, 500, 500], 0, [0], 0, 4) == RAISING  # never dodged, and any hit kills the one
    assert risk.crossing([1, 500, 500, 500], chests.ROLLS // 2, [0], 0, 4) == RAISING // 2
    assert risk.crossing([1, 500, 500, 500], chests.ROLLS, [0], 0, 4) == 0  # always dodged
    one, two = (risk.crossing([20] * 4, 20, [0] * n, 0, 4) for n in (1, 2))
    assert 0 < one and two == pytest.approx(2 * one, abs=1)
    assert risk.crossing([20] * 4, 20, [0], 0, 4) < risk.crossing([20] * 4, 20, [5], 0, 4)


def test_gremlins_cost_the_food_they_take_at_the_grocers():
    """From one member of them all: a dead one's share is not lost."""
    food = piece_prices()[FOOD]
    assert risk.crossing([100] * 4, 0, [], 1, 4) == GREMLINS_TAKE * food
    assert risk.crossing([100] * 4, 0, [], 3, 4) == 3 * GREMLINS_TAKE * food
    assert risk.crossing([100] * 2, 0, [], 1, 4) == GREMLINS_TAKE * food // 2
