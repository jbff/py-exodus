"""Before sailing for the Castle of Death (Goal.CONQUER_EXODUS) Full Autoplay spends
the last of its gold on town Healer's Heals (200 gold, HP to max; LairWare
UltimaMisc.c:1726-1777, choice b), most hurt first, with no resurrection
reserve (user ruling 2026-12-01). Food is bought first; one round only."""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.autoplay import services
from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import (
    EXODUS_ENTRY_FOOD,
    HEALER_HEAL_PRICE,
    Goal,
    evaluate_goal,
    pre_exodus_heal_patient,
    return_trip_cost,
    stat_cap,
)
from py_exodus.autoplay.trip import obj_serial
from py_exodus.constants import ArmorType, Transport, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine

YEW = MAP_NAME_TO_ID["YEW"]
YEW_HEALER = (48, 10)


@pytest.fixture(scope="module")
def am():
    pygame.init()
    yield batch._assets()


@pytest.fixture(autouse=True)
def _no_user_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _ready_party(gold: int, missing=(0, 0, 0, 0), food: int = 400):
    """Level 25, all marks, cards and Exotics, stats bought: CONQUER_EXODUS.
    The first member holds all the gold."""
    party = batch.build_party()
    for m, loss in zip(party.members, missing):
        m.level = 25
        m.exp = 2400
        m.max_hp = 2550
        m.hp = 2550 - loss
        m.food = food
        m.food_tenths = 9  # a ration just opened
        m.keys = 5
        m.gold = 0
        m.marks = [1, 1, 1, 1]
        m.cards = [1, 1, 1, 1]
        m.weapon = WeaponType.EXOTIC
        m.armor = ArmorType.EXOTIC
        m.weapons[WeaponType.EXOTIC] = 1
        m.armors[ArmorType.EXOTIC] = 1
        for stat, cap in (("strength", "max_str"), ("dexterity", "max_dex"),
                          ("intelligence", "max_int"), ("wisdom", "max_wis")):
            setattr(m, stat, stat_cap(m, cap))
        m.mp = m.max_mp
    party.members[0].gold = gold
    party.transport = Transport.FOOT
    assert return_trip_cost(party) == 0
    return party


def _in_yew(am, party, at=YEW_HEALER):
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=YEW, start_x=at[0], start_y=at[1])
    sm.set_screen(ts)
    return sm, ts


def _overworld(am, party):
    sm = StateMachine(asset_mgr=am, audio=None)
    ow = OverworldScreen(party=party, asset_mgr=am, random_encounters=False)
    ow.creatures = []
    sm.set_screen(ow)
    return sm, ow


def test_gold_for_two_heals_heals_the_two_most_hurt(am):
    party = _ready_party(gold=450, missing=(300, 900, 0, 600))
    assert evaluate_goal(party, map_id=YEW) == Goal.CONQUER_EXODUS
    assert pre_exodus_heal_patient(party) == 2
    sm, ts = _in_yew(am, party)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(80):
        ctrl.step(sm)
        if party.gold < HEALER_HEAL_PRICE and not ts.text_log.is_waiting_for_input:
            break
    hp = [m.hp for m in party.members]
    assert hp == [2250, 2550, 2550, 2550]
    assert party.gold == 50
    # The round is over: nothing more is bought, nobody else is a patient.
    assert ctrl._paid_heal_patient(ts, party, Goal.CONQUER_EXODUS, *YEW_HEALER) is None
    assert ctrl._pre_exodus_heal_done == obj_serial(party)


def test_any_wound_counts_and_no_reserve_is_kept(am):
    """Under the old paid-Heal rule a 100 HP wound and 300 gold buy
    nothing (200+ HP loss and a 500 reserve); before the Castle of Death they do."""
    party = _ready_party(gold=300, missing=(0, 0, 100, 0))
    sm, ts = _in_yew(am, party)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(60):
        ctrl.step(sm)
        if party.members[2].hp == 2550 and not ts.text_log.is_waiting_for_input:
            break
    assert party.members[2].hp == 2550
    assert party.gold == 100


def test_food_short_buys_food_first(am):
    party = _ready_party(gold=1500, missing=(0, 600, 0, 0), food=150)
    assert evaluate_goal(party, map_id=YEW) == Goal.BUY_FOOD
    assert pre_exodus_heal_patient(party) is None
    sm, ts = _in_yew(am, party, at=(31, 18))
    ctrl = AutoPlayController(enabled=True)
    food_done_at = heal_at = None
    for step in range(400):
        ctrl.step(sm)
        if food_done_at is None and all(m.food >= EXODUS_ENTRY_FOOD for m in party.members):
            food_done_at = step
        if heal_at is None and party.members[1].hp == 2550:
            heal_at = step
            break
    assert food_done_at is not None and heal_at is not None
    assert food_done_at < heal_at


def test_under_a_heals_price_buys_nothing(am):
    party = _ready_party(gold=199, missing=(0, 900, 0, 0))
    assert pre_exodus_heal_patient(party) is None
    sm, ts = _in_yew(am, party)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(30):
        ctrl.step(sm)
        assert ctrl._paid_heal_idx is None
    assert party.gold == 199
    assert ctrl._pre_exodus_heal_done == obj_serial(party)


@pytest.mark.parametrize("goal", [g for g in Goal if g != Goal.CONQUER_EXODUS])
def test_other_goals_keep_the_old_rule(am, goal):
    """A 100 HP wound with 300 gold: the old rule buys nothing under any
    other goal, and the round before the Castle of Death is never touched."""
    party = _ready_party(gold=300, missing=(0, 0, 100, 0))
    sm, ts = _in_yew(am, party)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._paid_heal_patient(ts, party, goal, *YEW_HEALER) is None
    assert ctrl._pre_exodus_heal_done is None


def test_big_wound_under_other_goals_is_unchanged(am):
    party = _ready_party(gold=3000, missing=(0, 600, 0, 0))
    sm, ts = _in_yew(am, party)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._paid_heal_patient(ts, party, Goal.GRIND_AND_LEVEL, *YEW_HEALER) == 2
    party.members[0].gold = 600  # under the 500 reserve after paying
    assert ctrl._paid_heal_patient(ts, party, Goal.GRIND_AND_LEVEL, *YEW_HEALER) is None


def test_far_healer_is_a_trip_on_the_surface(am):
    """Far beyond _PAID_HEAL_WALK the round still sets out for a healer."""
    party = _ready_party(gold=450, missing=(0, 600, 0, 0))
    party.x, party.y = 12, 42
    sm, ow = _overworld(am, party)
    ctrl = AutoPlayController(enabled=True)
    assert evaluate_goal(party) == Goal.CONQUER_EXODUS
    assert ctrl._paid_heal_patient(ow, party, Goal.CONQUER_EXODUS, 12, 42) == 2
    assert ctrl._paid_heal_portals == frozenset(
        services.GATES[mid] for mid in services.HEALERS if mid != 11  # Dawn: rarely open
    )


def test_unreachable_healer_ends_the_round(am, monkeypatch):
    party = _ready_party(gold=450, missing=(0, 600, 0, 0))
    sm, ow = _overworld(am, party)
    ctrl = AutoPlayController(enabled=True)
    real = ctrl._trip_drive

    def no_route_to_healer(state_machine, screen, gmap, party_, px, py, map_id, dest):
        if dest.label == "paid_heal":
            return None
        return real(state_machine, screen, gmap, party_, px, py, map_id, dest)

    monkeypatch.setattr(ctrl, "_trip_drive", no_route_to_healer)
    ctrl.step(sm)
    assert ctrl._pre_exodus_heal_done == obj_serial(party)
    for _ in range(20):
        ctrl.step(sm)
        assert ctrl._paid_heal_idx is None
    assert party.gold == 450


def test_past_the_serpent_and_in_castle_fire_never_heal(am):
    party = _ready_party(gold=450, missing=(0, 600, 0, 0))
    party.x, party.y = 10, 54
    sm, ow = _overworld(am, party)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._paid_heal_patient(ow, party, Goal.CONQUER_EXODUS, 10, 54) is None
    assert ctrl._pre_exodus_heal_done == obj_serial(party)

    party2 = _ready_party(gold=450, missing=(0, 600, 0, 0))
    sm2 = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party2, asset_mgr=am, map_id=2)
    sm2.set_screen(ts)
    ctrl2 = AutoPlayController(enabled=True)
    assert ctrl2._paid_heal_patient(ts, party2, Goal.CONQUER_EXODUS, party2.x, party2.y) is None
    assert ctrl2._pre_exodus_heal_done == obj_serial(party2)
