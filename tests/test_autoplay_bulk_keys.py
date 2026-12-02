"""Keys bought in bulk while the party is rich (user 2026-12-01).

Trace 20261201-193748 (won at 94,929): BUY_KEYS took ~10,500 steps. After
each Ambrosia visit the party held ~150-400 gold, so a guild sold it 0-3
keys at a time (steps 48,178-50,442: four key runs, three bought nothing),
while before each trip it held 4,500-6,000. Now a guild visit buys up to
KEY_BULK_STOCK while the guards' bribe gold survives, and under
KEY_RESTOCK a party with the gold for the whole bulk goes and buys it.
"""
from __future__ import annotations

import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay.planner import (
    AMBROSIA_RETURN_KEYS,
    DEATH_GULCH_BRIBE_GOLD,
    DEATH_GULCH_KEYS,
    KEY_BULK_STOCK,
    KEY_RESTOCK,
    Goal,
    evaluate_goal,
    return_trip_cost,
)
from py_exodus.constants import ArmorType, WeaponType

GREY = 6  # a guild town (planner.GUILD_TOWN_IDS)
RAID_GOLD = 860  # a Death Gulch visit, per key (batch traces)


@pytest.fixture(autouse=True)
def _temp_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _party(keys: int, gold: int, cards=(1, 1, 1, 1)):
    """Level 25, every mark, Exotics, fed; the return-trip stats still to buy."""
    party = batch.build_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 400, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], list(cards)
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].keys = keys
    party.members[0].gold = gold
    party.map_id = 0
    return party


def _keys(party) -> int:
    return sum(m.keys for m in party.members)


def _shop(party, map_id=GREY) -> int:
    """Buy one key at a time while the planner says BUY_KEYS at the guild
    (the controller's purchase); return the number bought."""
    bought = 0
    while evaluate_goal(party, map_id) == Goal.BUY_KEYS:
        assert bought < 100, "endless key purchase"
        buyer = max(party.members, key=lambda m: m.gold)
        assert buyer.gold >= 50
        buyer.gold -= 50
        buyer.keys += 1
        bought += 1
    return bought


def test_constants():
    # One trip's 8 keys, the gate's 4 still held after it, and room for
    # the raids that pay for the trip.
    assert KEY_BULK_STOCK >= AMBROSIA_RETURN_KEYS + DEATH_GULCH_KEYS + 6
    assert DEATH_GULCH_KEYS < KEY_RESTOCK < KEY_BULK_STOCK


def test_a_rich_party_at_the_guild_buys_the_bulk_stock():
    party = _party(keys=8, gold=5000)
    assert return_trip_cost(party) > 0
    assert _shop(party) == KEY_BULK_STOCK - 8
    assert _keys(party) == KEY_BULK_STOCK and party.gold == 5000 - 50 * 12
    assert evaluate_goal(party, GREY) != Goal.BUY_KEYS


def test_a_poor_party_at_the_guild_keeps_the_bribe_gold():
    party = _party(keys=4, gold=700)
    assert _shop(party) == 6
    assert party.gold == DEATH_GULCH_BRIBE_GOLD and _keys(party) == 10
    party = _party(keys=4, gold=449)
    assert _shop(party) == 0


def test_restock_fires_under_ten_with_the_gold_for_the_bulk():
    need = lambda keys: DEATH_GULCH_BRIBE_GOLD + 50 * (KEY_BULK_STOCK - keys)  # noqa: E731
    keys = KEY_RESTOCK - 1
    party = _party(keys=keys, gold=need(keys))
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    party.members[0].gold -= 1
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL  # raid for it first
    # At KEY_RESTOCK, however rich, no key run (the return trip is short
    # of gold here, so the party raids).
    party = _party(keys=KEY_RESTOCK, gold=4000)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL


def test_no_bulk_keys_once_they_have_no_use():
    from tests.test_autoplay import _max_shrine_stats

    party = _party(keys=2, gold=8000)
    _max_shrine_stats(party)
    assert return_trip_cost(party) == 0
    assert evaluate_goal(party, 0) != Goal.BUY_KEYS
    assert evaluate_goal(party, GREY) != Goal.BUY_KEYS


def test_cards_missing_count_as_a_use():
    party = _party(keys=5, gold=3000, cards=(1, 1, 0, 1))
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    assert _shop(party) == KEY_BULK_STOCK - 5


def _cycle(party, trips: int, trip_keys: int = AMBROSIA_RETURN_KEYS):
    """Walk the gold/keys state machine through ``trips`` Ambrosia trips:
    GRIND raids Death Gulch (a key for RAID_GOLD) when it can go in, else
    fights on the mainland (100 gold), BUY_KEYS is a guild
    visit (_shop at Grey), SAIL_WHIRLPOOL a trip that spends ``trip_keys``
    keys and leaves 300 gold. Returns the goal log."""
    log = []
    done = 0
    for _ in range(500):
        goal = evaluate_goal(party, 0)
        log.append((goal, _keys(party), party.gold))
        if goal == Goal.GRIND_AND_LEVEL:
            if _keys(party) >= DEATH_GULCH_KEYS and party.gold >= DEATH_GULCH_BRIBE_GOLD:
                party.members[0].keys -= 1  # a Death Gulch raid
                party.members[0].gold += RAID_GOLD
            else:
                party.members[0].gold += 100  # mainland fights
        elif goal == Goal.BUY_KEYS:
            assert _shop(party) > 0, log[-5:]  # a key run never comes back empty
        elif goal == Goal.SAIL_WHIRLPOOL:
            party.members[0].keys -= trip_keys
            for m in party.members:
                m.gold = 0
            party.members[0].gold = 300
            done += 1
            if done == trips:
                return log
        else:
            raise AssertionError((goal, log[-5:]))
    raise AssertionError(("no progress", log[-10:]))


def _after_first_trip(log):
    first = next(i for i, (g, _k, _g) in enumerate(log) if g == Goal.SAIL_WHIRLPOOL)
    return log[first:]


def _one_key_run_a_trip(log):
    """Past the first trip (the start-up from few keys and little gold):
    exactly one key run between trips, and never with KEY_RESTOCK keys in
    hand."""
    log = _after_first_trip(log)
    runs = 0
    for goal, keys, _gold in log[1:]:
        if goal == Goal.BUY_KEYS:
            assert keys < KEY_RESTOCK, log
            runs += 1
        elif goal == Goal.SAIL_WHIRLPOOL:
            assert runs == 1, log
            runs = 0


def test_bulk_keys_never_oscillate_with_the_raids():
    """The ccd5f52 loop (seeds 100, 101, 105, 108, ~100,000 steps): buying
    keys put the party under a gold target, the raid back over it used a
    key, and that key sent it to the guild again. A restock fires only
    under KEY_RESTOCK and only with the gold for the whole bulk, and a
    purchase moves the gold and the bulk's price together, so once fired
    it fills the stock; full, it waits for 11 more keys to be used."""
    party = _party(keys=3, gold=300)  # just back from Ambrosia
    log = _cycle(party, trips=5)
    _one_key_run_a_trip(log)
    # Each run past the first trip fills the bulk stock.
    log = _after_first_trip(log)
    assert all(
        log[i + 1][1] == KEY_BULK_STOCK for i, (g, _k, _g) in enumerate(log) if g == Goal.BUY_KEYS
    ), log


def test_a_card_trip_cycle_buys_its_keys_in_one_run():
    party = _party(keys=0, gold=300, cards=(1, 1, 0, 1))
    _one_key_run_a_trip(_cycle(party, trips=4))
