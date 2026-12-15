"""Full Autoplay pays a town Healer's Heal (200 gold, HP to max; LairWare
UltimaMisc.c:1726-1777) for a big HP loss, only with spare gold and a healer
at hand; otherwise the Sanctu casts and rests stand."""
from __future__ import annotations

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import AutoPlayController, evaluate_goal
from py_exodus.autoplay.planner import (
    HEALER_HEAL_PRICE,
    big_wound_patient,
    paid_heal_affordable,
    saving_target,
)
from py_exodus.constants import ArmorType, Profession, Race, Sex, Transport, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture(scope="module")
def am():
    pygame.init()
    mgr = AssetManager("data")
    mgr.load_all()
    yield mgr
    pygame.quit()


@pytest.fixture(autouse=True)
def _no_user_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _party(gold_each: int, missing: int, x: int = 44, y: int = 20) -> Party:
    """Level-5 party (550 max HP) in plate with swords; the Fighter misses
    ``missing`` HP. Every member holds ``gold_each`` gold."""
    party = Party(members=[], x=x, y=y, map_id=0, transport=Transport.FOOT, gold=gold_each, food=2000)
    for name, sex, race, prof in (
        ("SHADOW", Sex.MALE, Race.FUZZY, Profession.THIEF),
        ("GRUMM", Sex.MALE, Race.DWARF, Profession.FIGHTER),
        ("SERENA", Sex.FEMALE, Race.HUMAN, Profession.CLERIC),
        ("ZIRCON", Sex.MALE, Race.ELF, Profession.WIZARD),
    ):
        c = Character(name=name, sex=sex, race=race, profession=prof, gold=gold_each)
        c.level = 5
        c.exp = 500
        c.max_hp = c.hp = 550
        c.food = 500
        c.weapons[WeaponType.SWORD] = 1
        c.weapon = WeaponType.SWORD
        c.armors[ArmorType.PLATE] = 1
        c.armor = ArmorType.PLATE
        party.add_member(c)
    party.members[1].hp = 550 - missing
    # A Cleric able to cast Sanctu: the paid Heal must win over it.
    party.members[2].max_mp = party.members[2].mp = 50
    return party


def _in_britain(am, party):
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=1, start_x=46, start_y=26)
    sm.set_screen(ts)
    return sm, ts


def _run_town(sm, ts, party, steps: int = 40) -> None:
    ctrl = AutoPlayController(enabled=True)
    for _ in range(steps):
        ctrl.step(sm)
        if party.members[1].hp == party.members[1].max_hp and not ts.text_log.is_waiting_for_input:
            break


def test_big_wound_with_spare_gold_buys_a_heal_at_the_healer(am):
    party = _party(gold_each=3000, missing=300)
    assert big_wound_patient(party) == 2 and paid_heal_affordable(party)
    gold = party.gold
    sm, ts = _in_britain(am, party)
    _run_town(sm, ts, party)
    assert party.members[1].hp == 550
    assert party.gold == gold - HEALER_HEAL_PRICE
    assert ts.text_log.is_waiting_for_input is False


def test_small_wound_buys_nothing(am):
    party = _party(gold_each=3000, missing=150)
    assert big_wound_patient(party) is None
    gold = party.gold
    sm, ts = _in_britain(am, party)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(30):
        ctrl.step(sm)
        assert ctrl._paid_heal_idx is None
    assert party.gold == gold


@pytest.mark.parametrize("gold_each", [150, 170])
def test_gold_at_reserve_buys_nothing(am, gold_each):
    """600 or 680 gold would leave under the 500 resurrection reserve, which
    stands while the member has half their HP left."""
    party = _party(gold_each=gold_each, missing=270)
    assert big_wound_patient(party) == 2
    assert not paid_heal_affordable(party)
    gold = party.gold
    sm, ts = _in_britain(am, party)
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party, map_id=1)
    assert ctrl._paid_heal_patient(ts, party, goal, 46, 26) is None
    for _ in range(30):
        ctrl.step(sm)
    assert party.gold == gold


def test_gold_saved_for_a_trip_still_pays_for_a_heal():
    """2,000 gold is under the Ambrosia trip the party is saving for, but a
    Heal may spend saved gold down to the 500 reserve."""
    party = _party(gold_each=500, missing=300)
    assert saving_target(party) > party.gold
    assert paid_heal_affordable(party)
    party.members[0].gold = party.members[1].gold = 0
    party.members[2].gold = 0
    party.members[3].gold = 700
    assert paid_heal_affordable(party)
    party.members[3].gold = 699
    assert not paid_heal_affordable(party)


def _overworld(am, party):
    sm = StateMachine(asset_mgr=am, audio=None)
    ow = OverworldScreen(party=party, asset_mgr=am, random_encounters=False)
    ow.creatures = []
    sm.set_screen(ow)
    return sm, ow


def test_no_healer_near_buys_nothing(am):
    party = _party(gold_each=3000, missing=300, x=12, y=42)
    sm, ow = _overworld(am, party)
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party)
    assert ctrl._paid_heal_patient(ow, party, goal, 12, 42) is None
    # The surface heal stands: the Cleric casts Sanctu.
    assert ctrl.step(sm) == pygame.K_c


def test_healer_near_on_the_surface_walks_there_instead_of_casting(am):
    party = _party(gold_each=3000, missing=270, x=44, y=20)
    sm, ow = _overworld(am, party)
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party)
    assert ctrl._paid_heal_patient(ow, party, goal, 44, 20) == 2
    assert ctrl._paid_heal_portals == frozenset({(45, 18)})  # Castle British
    assert ctrl.step(sm) != pygame.K_c


def test_a_heal_not_bought_is_tried_again_later(am):
    """Seeds 64811 and 83322: one failed visit ended paid Heals for good."""
    from py_exodus.autoplay.controller import _PAID_HEAL_RETRY_MOVES

    party = _party(gold_each=3000, missing=300)
    sm, ts = _in_britain(am, party)
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party, map_id=1)
    ctrl._paid_heal_off, ctrl._paid_heal_off_at = True, party.moves
    assert ctrl._paid_heal_patient(ts, party, goal, 46, 26) is None
    party.moves += _PAID_HEAL_RETRY_MOVES
    assert ctrl._paid_heal_patient(ts, party, goal, 46, 26) == 2


def test_people_in_the_way_of_a_heal_are_waited_out(am):
    import copy

    party = _party(gold_each=3000, missing=300)
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=1, start_x=46, start_y=29)
    sm.set_screen(ts)
    walker = next(n for n in ts.game_map.npcs if n.movement != "FIXED")
    crowd = []
    for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
        n = copy.copy(walker)
        n.x, n.y = 46 + dx, 29 + dy
        crowd.append(n)
    ts.game_map.npcs.extend(crowd)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl.step(sm) == pygame.K_SPACE
    assert ctrl._paid_heal_idx == 2 and not ctrl._paid_heal_off
