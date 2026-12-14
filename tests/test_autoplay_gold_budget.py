"""Fewer, bigger Ambrosia return trips (user 2026-12-01).

Before: item 7's trip gate (ambrosia_trip_due at ambrosia_trip_gold, the
4,500 shrine budget plus food and keys short) fired before the return-trip
gate, so with the bulk key stock every return trip left at ~4,500 gold:
5-6 trips a game. Now a return trip saves up to RETURN_TRIP_MAX_GOLD, the
gold spread over the members with H (a purse stops at 9,999) and pooled
on the offering member with J at the shrines.
"""
from __future__ import annotations

from tests.kit_helpers import readied_party
import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.equipment import GOLD_SPREAD_ABOVE, GOLD_SPREAD_KEEP, gold_hand_off
from py_exodus.autoplay.planner import (
    AMBROSIA_ENTRY_FOOD,
    AMBROSIA_RETURN_KEYS,
    AMBROSIA_SHRINE_BUDGET,
    RAID_GOLD_CAP,
    RAID_TRIP_MARGIN,
    RETURN_TRIP_MAX_GOLD,
    SHRINE_RESERVE,
    Goal,
    ambrosia_trip_due,
    ambrosia_trip_gold,
    deep_marks_held,
    evaluate_goal,
    next_shrine_goal,
    raid_gold_target,
    return_trip_cost,
    return_trip_gold,
    trip_gold_target,
)
from py_exodus.constants import ArmorType, Transport, WeaponType
from py_exodus.state_machine import StateMachine
from py_exodus.world import tile_effects
from py_exodus.world.chests import chest_booty

GREY = 6


@pytest.fixture(autouse=True)
def _temp_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


@pytest.fixture(scope="module")
def am():
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    return batch._assets()


def _party(gold: int = 0, keys: int = 20, cards=(1, 1, 1, 1)):
    """Level 25, every mark, Exotics, fed, keys and torches; the whole
    return-trip plan still to buy. ``gold`` spread evenly."""
    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys = 25, 400, 0
        m.max_hp = m.hp = 2550
        m.marks, m.cards = [1, 1, 1, 1], list(cards)
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].keys = keys
    party.members[0].torches = 30  # a raid's (dungeon_raid.raid_torch_goal)
    _spread(party, gold)
    party.map_id = 0
    return party


def _spread(party, total: int) -> None:
    n = len(party.members)
    for i, m in enumerate(party.members):
        m.gold = total // n + (1 if i < total % n else 0)


# -- the trip's budget ------------------------------------------------------


def test_a_return_trip_saves_up_to_the_new_budget():
    party = _party()
    assert RETURN_TRIP_MAX_GOLD == 8500
    assert return_trip_cost(party) > RETURN_TRIP_MAX_GOLD  # the whole plan left
    most_extras = SHRINE_RESERVE + 4 * AMBROSIA_ENTRY_FOOD * 6 // 5 + 50 * AMBROSIA_RETURN_KEYS
    trip = return_trip_gold(party)
    # Fed and keyed: only the reserve on top of the capped stats.
    assert trip == RETURN_TRIP_MAX_GOLD - 500 - most_extras + SHRINE_RESERVE
    assert trip > 6000  # ~6,200 of shrine points a trip (user 2026-12-14: smaller trips)
    # The raids stop past it, within the budget cap.
    assert raid_gold_target(party, RAID_GOLD_CAP) == trip + RAID_TRIP_MARGIN
    assert trip + RAID_TRIP_MARGIN <= RETURN_TRIP_MAX_GOLD
    # Short of keys: the keys to buy are in both, the raid still under the cap.
    party.members[0].keys = 0
    assert return_trip_gold(party) == trip + 50 * AMBROSIA_RETURN_KEYS
    assert raid_gold_target(party, RAID_GOLD_CAP) <= RETURN_TRIP_MAX_GOLD
    # The rest of the plan, when under the budget, is the target.
    while return_trip_cost(party) > 3000:
        i, stat, _cap, goal = next_shrine_goal(party)
        setattr(party.members[i], stat, goal)
    party.members[0].keys = 20
    assert return_trip_gold(party) == return_trip_cost(party) + SHRINE_RESERVE


def test_the_first_trip_and_the_raids_before_the_cards_are_unchanged():
    party = _party(cards=(0, 0, 0, 0))
    assert RAID_GOLD_CAP == 9000
    assert raid_gold_target(party, RAID_GOLD_CAP) == RAID_GOLD_CAP
    assert ambrosia_trip_gold(party) == AMBROSIA_SHRINE_BUDGET
    _spread(party, AMBROSIA_SHRINE_BUDGET - 1)
    assert not ambrosia_trip_due(party)
    _spread(party, AMBROSIA_SHRINE_BUDGET)
    assert ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL


def test_a_return_trip_no_longer_sails_at_the_first_trips_4500():
    """bulkkeys2-smoke seeds 1, 20: with 8+ keys held, item 7's trip sailed
    the moment the gold reached 4,500 (4,378-4,862 at every return trip)."""
    party = _party()
    _spread(party, AMBROSIA_SHRINE_BUDGET + 500)
    assert not ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL
    _spread(party, return_trip_gold(party) - 1)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL  # raid on
    _spread(party, return_trip_gold(party))
    assert ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL


def test_trips_between_the_marks_keep_the_4500_gate():
    """Item 7 (user 2026-11-25): with all cards but a mark still to fetch,
    a trip sets out at 4,500 as before (the mark comes first). The big
    budget applies only once every deep mark is held."""
    party = _party()
    for m in party.members:
        m.marks = [1, 1, 0, 1]  # the Snake still to fetch
    assert not deep_marks_held(party)
    assert trip_gold_target(party) == ambrosia_trip_gold(party) == AMBROSIA_SHRINE_BUDGET
    _spread(party, AMBROSIA_SHRINE_BUDGET - 1)
    assert not ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) != Goal.SAIL_WHIRLPOOL
    _spread(party, AMBROSIA_SHRINE_BUDGET)
    assert ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL
    # Every mark held: the trip waits for its budget.
    for m in party.members:
        m.marks = [1, 1, 1, 1]
    assert deep_marks_held(party)
    assert trip_gold_target(party) == return_trip_gold(party) > AMBROSIA_SHRINE_BUDGET
    assert not ambrosia_trip_due(party)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL
    # A dead member's missing mark doesn't count (the living raid).
    for m in party.members:
        m.marks = [1, 1, 0, 1]
    from py_exodus.constants import Status

    party.members[3].status = Status.DEAD
    for m in party.members[:3]:
        m.marks = [1, 1, 1, 1]
    assert deep_marks_held(party)


def test_the_last_mark_turns_trips_to_raids_without_bouncing():
    """At the last mark the gate jumps from 4,500 to the return trip's
    budget: a party holding 6,000 then raids on (it doesn't sail with the
    small purse), and nothing it does takes the mark back, so the goal
    can't flip back to the 4,500 trip; at the budget it sails."""
    party = _party()
    for m in party.members:
        m.marks = [1, 1, 1, 0]
    _spread(party, 6000)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL  # between the marks
    for m in party.members:
        m.marks = [1, 1, 1, 1]  # the Force, fetched on the way instead
    seen = []
    while party.gold < return_trip_gold(party):
        goal = evaluate_goal(party, 0)
        seen.append(goal)
        assert goal == Goal.GRIND_AND_LEVEL, seen
        assert party.gold < raid_gold_target(party, RAID_GOLD_CAP)
        party.members[len(seen) % 4].gold += 860
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL
    assert len(seen) == -(-(return_trip_gold(party) - 6000) // 860)


@pytest.mark.xfail(strict=True, reason=(
    "open list: a sailing party's meals raise return_trip_gold (the food "
    "still to buy) past its gold, and the goal flips back to raiding; "
    "the same on the dungeon mode before 2026-12-09, hidden while this "
    "test modelled Death Gulch raids"
))
def test_raiding_and_sailing_never_bounce_at_the_new_line():
    """The ccd5f52 and 2026-11-23 loops: a purchase or a meal put the party
    back under the trip line, back to raiding, which spends a key, back to
    the guild... Model the cycle with the planner: a raid pays ~860 for
    some food (a dungeon raid uses no key), a guild sells keys one at a time while BUY_KEYS, the
    grocer food while BUY_FOOD, and the sail and walk eat food. Once the
    party turns to the trip it never goes back to raiding, and it gets
    there in about as many raids as the budget takes."""
    random.seed(7)
    party = _party(gold=600, keys=12)
    for m in party.members:
        m.food = 160
    where = 0
    goals = []
    raids = 0
    for _ in range(2000):
        goal = evaluate_goal(party, where)
        goals.append(goal)
        if goal == Goal.SAIL_WHIRLPOOL:
            # The walk out and the sail: meals on the way never turn it back
            # to raiding (under the food floor it tops up, then sails).
            for _meal in range(60):
                for m in party.members:
                    m.food -= 1
                assert evaluate_goal(party, 0) in (Goal.SAIL_WHIRLPOOL, Goal.BUY_FOOD)
            break
        if goal == Goal.GRIND_AND_LEVEL:
            assert party.gold < raid_gold_target(party, RAID_GOLD_CAP)
            where = 0
            raids += 1
            party.members[raids % 4].gold += random.randint(700, 1000)
            for m in party.members:
                m.food -= 4
        elif goal == Goal.BUY_KEYS:
            where = GREY
            payer = max(party.members, key=lambda m: m.gold)
            payer.gold -= 50
            party.members[0].keys += 1
        elif goal == Goal.BUY_FOOD:
            where = GREY
            for m in party.members:
                if m.food < AMBROSIA_ENTRY_FOOD:
                    max(party.members, key=lambda m: m.gold).gold -= 25
                    m.food += 25
                    break
        else:
            pytest.fail(f"unexpected goal {goal}")
        assert all(m.gold <= 9999 for m in party.members)
    assert goals[-1] == Goal.SAIL_WHIRLPOOL
    flips = sum(
        1 for a, b in zip(goals, goals[1:])
        if a == Goal.GRIND_AND_LEVEL and b != Goal.GRIND_AND_LEVEL
    )
    # A key run, a meal stop and the trip's food: each a few raids apart,
    # never back and forth.
    assert flips <= 5, goals
    assert len(goals) < 150
    assert raids <= RETURN_TRIP_MAX_GOLD // 700 + 2
    assert party.gold >= return_trip_gold(party)


# -- the gold spread ----------------------------------------------------------


def test_gold_hand_off_moves_the_excess_to_the_poorest():
    party = _party()
    for m, g in zip(party.members, (9100, 3000, 500, 8000)):
        m.gold = g
    assert gold_hand_off(party) == (1, 3, 9100 - GOLD_SPREAD_KEEP)
    party.members[0].gold = GOLD_SPREAD_ABOVE
    assert gold_hand_off(party) is None  # at the line: nothing to do
    # The taker never ends over GOLD_SPREAD_KEEP, so it never hands back.
    for m, g in zip(party.members, (9999, 8200, 8250, 8300)):
        m.gold = g
    assert gold_hand_off(party) == (1, 2, 100)
    # Everyone full: nothing to move.
    for m in party.members:
        m.gold = 9500
    assert gold_hand_off(party) is None
    # The dead take only when nobody living has room.
    for m, g in zip(party.members, (9500, 8300, 0, 8300)):
        m.gold = g
    party.members[2].hp = 0
    from py_exodus.constants import Status

    party.members[2].status = Status.DEAD
    assert gold_hand_off(party) == (1, 3, 9500 - GOLD_SPREAD_KEEP)
    party.members[1].gold = 1000
    assert gold_hand_off(party) == (1, 2, 9500 - GOLD_SPREAD_KEEP)


def test_raid_gold_is_spread_and_never_lost_to_the_purse_cap(am, monkeypatch):
    """Chest after chest into one purse (the raid's chest opener) while the
    controller runs in a town: it hands the excess on with the game's H
    command, so no chest's gold is cut by the 9,999 cap, though the party
    ends with far more than one purse can hold."""
    from py_exodus.screens.town import TownScreen
    from py_exodus.world import chests

    # Gold only: a dropped weapon would be sold, and the sale is not a loss.
    monkeypatch.setattr(chests, "_chest_item_drops", lambda member: [])
    random.seed(3)
    party = _party(gold=0)
    for i in (0, 1):  # the Fighter's and Thief's spare Bows, already bought
        party.members[i].weapons[WeaponType.BOW] = 1
    opener = party.members[2]  # the Cleric, APPAR UNEM
    for m, g in zip(party.members, (4000, 6000, GOLD_SPREAD_ABOVE, 2000)):
        m.gold = g
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=3)
    sm.set_screen(ts)
    ctrl = AutoPlayController(enabled=True)
    expected = party.gold
    hands = 0
    for step in range(900):
        if step % 6 == 0 and party.gold < 30000:
            expected += chest_booty(opener)
        if ctrl.step(sm) == pygame.K_h:
            hands += 1
        sm.update(1.0 / 60.0)
        assert all(m.gold <= 9999 for m in party.members)
        assert party.gold == expected, (step, [m.gold for m in party.members])
    assert hands >= 3
    assert party.gold > 9999 * 2
    assert all(m.gold <= GOLD_SPREAD_ABOVE + 300 for m in party.members)


# -- the shrine ---------------------------------------------------------------


def test_shrine_offerings_spend_a_budget_spread_over_the_members(am):
    """At the Wisdom shrine with the Cleric's points to buy and the gold in
    four purses, none enough on its own: the offering member is topped up
    with J between offerings and buys every point."""
    from py_exodus.screens.overworld import OverworldScreen

    rng, trng = random.getstate(), tile_effects._rng.getstate()
    try:
        random.seed(1)
        tile_effects._rng.seed(1)
        batch._seed_dungeon_rngs()
        party = _party()
        for m in party.members:
            m.food = 300
        sm = StateMachine(asset_mgr=am, audio=None)
        scr = OverworldScreen(party=party, asset_mgr=am)
        sm.set_screen(scr)
        party.x, party.y = next((c["x"], c["y"]) for c in scr.creatures if c.get("tile_name") == "whirlpool")
        party.transport = Transport.SHIP
        scr._check_whirlpool_engulf()  # to Ambrosia
        assert scr.game_map.id in (13, "ambrosia")
        idx, stat, _cap, target = next_shrine_goal(party)
        assert stat == "wisdom"
        cleric = party.members[idx]
        cleric.wisdom = target - 60  # 6,000 gold of points
        for m, g in zip(party.members, (2500, 2500, 300, 2500)):
            m.gold = g
        assert max(m.gold for m in party.members) < 6000
        party.x, party.y = 55, 27  # on the Wisdom shrine
        party.transport = Transport.FOOT
        start_gold = party.gold
        ctrl = AutoPlayController(enabled=True, step_interval=0.08)
        sm.autoplay_enabled = True
        steps = 0
        orig = ctrl.step

        def counted(s):
            nonlocal steps
            steps += 1
            return orig(s)

        ctrl.step = counted
        while steps < 400 and cleric.wisdom < target:
            ctrl.update(batch.FRAME_DT, sm)
            sm.update(batch.FRAME_DT)
        assert cleric.wisdom == target, (steps, cleric.wisdom, [m.gold for m in party.members])
        assert party.gold == start_gold - 6000
    finally:
        random.setstate(rng)
        tile_effects._rng.setstate(trng)
