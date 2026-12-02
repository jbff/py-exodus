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
    KEY_BULK_RESERVE,
    KEY_BULK_STOCK,
    KEY_RESTOCK,
    TORCH_PACK_PRICE,
    TORCHES_DEEP_TRIP,
    Goal,
    death_gulch_key_stock,
    evaluate_goal,
    return_trip_cost,
    wants_torches,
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
    # The bulk stock, or the Death Gulch stock for the raids still to come
    # when that is more (a return trip raids to RETURN_TRIP_MAX_GOLD).
    stock = max(KEY_BULK_STOCK, death_gulch_key_stock(party))
    bought = _shop(party)
    assert bought == stock - 8
    assert _keys(party) == stock and party.gold == 5000 - 50 * bought
    assert evaluate_goal(party, GREY) != Goal.BUY_KEYS


def test_a_bulk_buy_keeps_the_resurrection_reserve():
    """Review of 7d26b66: the bulk left 400-449 gold, under the 500
    resurrection reserve every optional purchase keeps."""
    assert KEY_BULK_RESERVE == 500 >= DEATH_GULCH_BRIBE_GOLD
    for gold in range(450, 1300, 10):
        party = _party(keys=8, gold=gold, cards=(1, 1, 0, 1))
        bought = _shop(party)
        assert party.gold >= min(gold, KEY_BULK_RESERVE), gold
        assert bought == min(KEY_BULK_STOCK - 8, max(0, gold - KEY_BULK_RESERVE) // 50), gold
    # With every card, the Death Gulch stock rule (older, sized to the raids
    # still to come) may still buy down to the bribe gold: unchanged.
    party = _party(keys=4, gold=700)
    _shop(party)
    assert party.gold >= DEATH_GULCH_BRIBE_GOLD


def _torch_party(gold: int, torches: int = 10):
    """A deep mark still to fetch, a Card missing, short of the deep trip's
    torches."""
    party = _party(keys=8, gold=gold, cards=(1, 1, 0, 1))
    for m in party.members:
        m.marks = [1, 1, 0, 1]
    party.members[0].torches = torches
    return party


def _buy_torches(party, map_id=GREY) -> int:
    packs = 0
    while evaluate_goal(party, map_id) == Goal.BUY_TORCHES:
        assert packs < 50
        party.members[0].gold -= TORCH_PACK_PRICE
        party.members[0].torches += 5
        packs += 1
    return packs


@pytest.mark.parametrize("gold", [460, 500, 553, 574, 600])
def test_torches_come_before_the_bulk_at_a_guild(gold):
    """Review of 7d26b66, smoke seed 85 steps 37,910-39,946: at Fawn on
    BUY_TORCHES with 15 keys and 574 gold, the bulk bought 3 keys to 424
    and the party left without torches, then sailed to Grey for them."""
    party = _torch_party(gold)
    assert wants_torches(party, TORCHES_DEEP_TRIP) == (gold - TORCH_PACK_PRICE >= 500)
    if gold - TORCH_PACK_PRICE >= 500:
        assert evaluate_goal(party, GREY) == Goal.BUY_TORCHES
        assert evaluate_goal(party, 0) == Goal.BUY_TORCHES
    _buy_torches(party)
    _shop(party)
    assert party.gold >= min(gold, 500)
    # Leaving the guild: no errand sends it straight back.
    assert evaluate_goal(party, 0) not in (Goal.BUY_KEYS, Goal.BUY_TORCHES)


def test_a_rich_party_buys_torches_then_the_bulk_in_one_visit():
    party = _torch_party(3000)
    assert evaluate_goal(party, GREY) == Goal.BUY_TORCHES
    _buy_torches(party)
    assert sum(m.torches for m in party.members) >= TORCHES_DEEP_TRIP
    assert _shop(party) == KEY_BULK_STOCK - 8
    assert party.gold >= 500
    assert evaluate_goal(party, 0) not in (Goal.BUY_KEYS, Goal.BUY_TORCHES)


def test_restock_fires_under_ten_with_the_gold_for_the_bulk():
    need = lambda keys: KEY_BULK_RESERVE + 50 * (KEY_BULK_STOCK - keys)  # noqa: E731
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


def _one_key_run_a_trip(log, most: int = 1):
    """Past the first trip (the start-up from few keys and little gold):
    one key run between trips (up to ``most``), and never with KEY_RESTOCK
    keys in hand."""
    log = _after_first_trip(log)
    runs = 0
    for goal, keys, _gold in log[1:]:
        if goal == Goal.BUY_KEYS:
            assert keys < KEY_RESTOCK, log
            runs += 1
        elif goal == Goal.SAIL_WHIRLPOOL:
            assert 1 <= runs <= most, log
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
    # A return trip saves up to RETURN_TRIP_MAX_GOLD (user 2026-12-01):
    # ~22 raid keys and the trip's 8 between trips, so 2-3 full restocks
    # (each at KEY_RESTOCK, to the stock), the same keys a gold as before.
    _one_key_run_a_trip(log, most=3)
    # Each run past the first trip fills the bulk stock (or more: the
    # Death Gulch stock for the raids still to come).
    log = _after_first_trip(log)
    assert all(
        log[i + 1][1] >= KEY_BULK_STOCK for i, (g, _k, _g) in enumerate(log) if g == Goal.BUY_KEYS
    ), log


def test_a_card_trip_cycle_buys_its_keys_in_one_run():
    party = _party(keys=0, gold=300, cards=(1, 1, 0, 1))
    _one_key_run_a_trip(_cycle(party, trips=4))
