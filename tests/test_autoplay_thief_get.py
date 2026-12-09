"""Experiment thief-get (2026-12-02): the Thief opens a raid's chests with
G instead of the Cleric's APPAR UNEM (once Death Gulch's, now the dungeon
raid's since that mode went, 2026-12-09), and the shrine plan buys the
Cleric's WIS to ALCORT, the Thief's DEX to the cap, then the Cleric's WIS
to the cap. Behind planner.THIEF_OPENS_RAID_CHESTS."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pytest

from py_exodus.autoplay import batch, planner
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.constants import Profession, Status

from tests.test_autoplay_death_gulch import _late_party as _raid_party


@pytest.fixture
def thief_gets(monkeypatch):
    monkeypatch.setattr(planner, "THIEF_OPENS_RAID_CHESTS", True)


def _member(p, prof):
    return next((i + 1, m) for i, m in enumerate(p.members) if m.profession == prof)


def test_thief_gets_the_raid_chest(thief_gets):
    p = _raid_party()
    cleric = _member(p, Profession.CLERIC)[1]
    cleric.wisdom = 35  # ALCORT
    cleric.mp = 0
    thief_idx, _thief = _member(p, Profession.THIEF)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._chest_opener(p, raid=True) == ("get", thief_idx)


def test_dead_thief_falls_back_to_appar_unem(thief_gets):
    p = _raid_party()
    _i, thief = _member(p, Profession.THIEF)
    thief.status = Status.DEAD
    thief.hp = 0
    _member(p, Profession.CLERIC)[1].mp = 25
    ctrl = AutoPlayController(enabled=True)
    opener = ctrl._chest_opener(p, raid=True)
    assert opener is not None and opener[0] == "cast"


def test_switch_off_keeps_appar_unem(monkeypatch):
    monkeypatch.setattr(planner, "THIEF_OPENS_RAID_CHESTS", False)
    p = _raid_party()
    _member(p, Profession.CLERIC)[1].mp = 25
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._chest_opener(p, raid=True)[0] == "cast"


def test_shrine_plan_order_with_the_thief_opening(thief_gets):
    p = batch.build_party()
    ci, cleric = _member(p, Profession.CLERIC)
    ti, thief = _member(p, Profession.THIEF)
    assert planner.next_shrine_goal(p) == (ci - 1, "wisdom", "max_wis", 35)
    cleric.wisdom = 35
    assert planner.next_shrine_goal(p) == (ti - 1, "dexterity", "max_dex", 99)
    thief.dexterity = 99
    assert planner.next_shrine_goal(p) == (ci - 1, "wisdom", "max_wis", 99)


def test_shrine_plan_with_the_switch_off(monkeypatch):
    monkeypatch.setattr(planner, "THIEF_OPENS_RAID_CHESTS", False)
    p = batch.build_party()
    ci, _cleric = _member(p, Profession.CLERIC)
    assert planner.next_shrine_goal(p) == (ci - 1, "wisdom", "max_wis", 99)


def test_full_shrine_plan_with_the_thief_opening(thief_gets):
    """The thief-get order, then the rest of the usual plan."""
    party = batch.build_party()
    steps = []
    while (g := planner.next_shrine_goal(party)) is not None:
        idx, stat, _cap, target = g
        steps.append((party.members[idx].profession.name, stat, target))
        setattr(party.members[idx], stat, target)
    assert steps[:4] == [
        ("CLERIC", "wisdom", 35),
        ("THIEF", "dexterity", 99),
        ("CLERIC", "wisdom", 99),
        ("FIGHTER", "dexterity", 40),
    ]


def test_before_alcort_appar_unem_opens(thief_gets):
    """No ALCORT yet and a DEX-40 Thief: APPAR UNEM, as before."""
    p = _raid_party()
    cleric = _member(p, Profession.CLERIC)[1]
    cleric.wisdom, cleric.mp = 25, 25
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._chest_opener(p, raid=True)[0] == "cast"


def test_before_alcort_a_dex_99_thief_opens(thief_gets):
    p = _raid_party()
    cleric = _member(p, Profession.CLERIC)[1]
    cleric.wisdom, cleric.mp = 25, 25
    ti, thief = _member(p, Profession.THIEF)
    thief.dex = 99
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._chest_opener(p, raid=True) == ("get", ti)


def test_druid_party_gets_alcort_before_thief_dex_and_budgets_trip_one(thief_gets):
    """Druid without Cleric: trip 1 saves for Druid WIS 70 + Thief DEX boost,
    and buys Druid WIS 70 before Thief DEX 99 so later raids use Thief-get."""
    p = batch.build_party()
    # Swap Fighter -> Barbarian and Cleric -> Druid (same stats/races).
    p.members[1].profession = Profession.BARBARIAN
    p.members[2].profession = Profession.DRUID
    for m in p.members:
        m.food = planner.AMBROSIA_ENTRY_FOOD
        m.keys = planner.AMBROSIA_CARD_KEYS

    # Trip-1 budget covers the extra 35 WIS points (45 vs Cleric's 10).
    assert planner.ambrosia_trip_gold(p) == planner.AMBROSIA_SHRINE_BUDGET + 3500

    # Shrine order: Druid WIS 70 first, then Thief DEX 99.
    assert planner.next_shrine_goal(p) == (2, "wisdom", "max_wis", 70)
    p.members[2].wisdom = 70
    assert planner.next_shrine_goal(p) == (0, "dexterity", "max_dex", 99)

    # Once Druid has ALCORT (WIS 70), ambrosia_trip_gold returns to baseline.
    assert planner.ambrosia_trip_gold(p) == planner.AMBROSIA_SHRINE_BUDGET


