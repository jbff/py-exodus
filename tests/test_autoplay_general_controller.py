"""Integration tests for AutoPlayController wired with GeneralPolicy."""
import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.general import GENERAL_POLICY
from py_exodus.autoplay.policy import CLASSIC_POLICY
from py_exodus.constants import Profession, Race, Sex, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from tests.test_autoplay_death_gulch import _in_death_gulch


def _party(specs):
    p = Party()
    for i, (race, prof, s, d, it, w) in enumerate(specs, start=1):
        c = Character(
            f"M{i}", Sex.FEMALE, race, prof,
            strength=s, dexterity=d, intelligence=it, wisdom=w,
            gold=1000,
        )
        c.give_starting_kit()
        p.add_member(c)
    return p


def test_paladin_casts_alcort_and_appar_unem():
    pygame.init()
    pygame.font.init()
    p = _party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.PALADIN, 25, 15, 5, 70),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    p.members[1].mp = 35
    p.members[0].status = Status.POISONED

    ctrl = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    # Paladin is the only APPAR_UNEM caster (pre-ALCORT or non-raid).
    assert ctrl._chest_opener(p, raid=False) == ("cast", 2)

    # On the overworld, Paladin casts ALCORT ("2h1") on poisoned Barbarian.
    from py_exodus.autoplay.batch import _assets

    am = _assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
    sm.autoplay_enabled = True
    # Ready starting kit first so step goes to ALCORT
    for m in p.members:
        m.ready_weapon(1)
        m.wear_armor(1)
    key = ctrl.step(sm)
    assert key == pygame.K_c
    assert list(ctrl._key_queue) == [pygame.K_2, pygame.K_h, pygame.K_1]


def test_ranger_casts_alcort_and_lorum_with_book_prefix():
    pygame.init()
    pygame.font.init()
    p = _party([
        (Race.HUMAN, Profession.RANGER, 5, 5, 70, 70),
        (Race.DWARF, Profession.BARBARIAN, 25, 15, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.ELF, Profession.THIEF, 15, 25, 5, 5),
    ])
    p.members[0].mp = 35
    p.members[1].status = Status.POISONED

    ctrl = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    assert ctrl.policy.dungeon_light_caster(p) == (1, "1wc")

    from py_exodus.autoplay.batch import _assets

    am = _assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
    sm.autoplay_enabled = True
    for m in p.members:
        m.ready_weapon(1)
        m.wear_armor(1)
    key = ctrl.step(sm)
    assert key == pygame.K_c
    assert list(ctrl._key_queue) == [pygame.K_1, pygame.K_c, pygame.K_h, pygame.K_2]


def test_barbarian_opens_raid_chest_once_alcort_online():
    pygame.init()
    pygame.font.init()
    p = _party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.PALADIN, 25, 15, 5, 70),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    from py_exodus.constants import ArmorType, WeaponType

    for m in p.members:
        m.weapon = WeaponType.EXOTIC
        m.armor = ArmorType.EXOTIC
        m.level = 10
        m.max_hp = 1050
        m.hp = 1050
        m.marks = [1, 1, 1, 1]
        m.keys = 5
    p.members[1].mp = 0

    sm, town = _in_death_gulch(p)
    town.avatar_x, town.avatar_y = 23, 56
    ctrl = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    sm.autoplay_enabled = True
    key = ctrl.step(sm)
    assert key == pygame.K_g
    assert list(ctrl._key_queue)[:1] == [pygame.K_1]


def test_controller_sets_low_xp_free_spell_flag_on_state_machine():
    pygame.init()
    pygame.font.init()
    from py_exodus.autoplay.batch import _assets

    am = _assets()
    p = _party([
        (Race.ELF, Profession.THIEF, 15, 25, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.BOBBIT, Profession.CLERIC, 15, 5, 5, 25),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    sm_gen = StateMachine(asset_mgr=am, audio=None)
    sm_gen.set_screen(OverworldScreen(party=p, asset_mgr=am))
    ctrl_gen = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    ctrl_gen.step(sm_gen)
    assert getattr(sm_gen, "autoplay_prefer_low_xp_free_spell", False) is True

    sm_cls = StateMachine(asset_mgr=am, audio=None)
    sm_cls.set_screen(OverworldScreen(party=p, asset_mgr=am))
    ctrl_cls = AutoPlayController(enabled=True, policy=CLASSIC_POLICY)
    ctrl_cls.step(sm_cls)
    assert getattr(sm_cls, "autoplay_prefer_low_xp_free_spell", False) is False


def test_saving_for_alcort_still_lets_non_alcort_healer_cast_sanctu():
    """Important #1: when the ALCORT caster is saving MP for ALCORT, a second
    SANCTU-capable healer who cannot reach ALCORT still heals hurt allies."""
    pygame.init()
    pygame.font.init()
    from py_exodus.autoplay.batch import _assets

    p = _party([
        (Race.BOBBIT, Profession.CLERIC, 15, 5, 5, 35),   # ALCORT caster, saving MP
        (Race.ELF, Profession.PALADIN, 25, 15, 5, 30),    # max_mp=15 (<35), can SANCTU
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    for m in p.members:
        m.ready_weapon(1)
        m.wear_armor(1)
        m.food = 300
    p.members[0].mp = 20   # saving for ALCORT (35)
    p.members[1].mp = 15   # Paladin can cast SANCTU (10)
    p.members[2].status = Status.POISONED
    p.members[2].hp = 70   # hurt (< 70% of 150) and > 25 HP

    am = _assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
    sm.autoplay_enabled = True
    ctrl = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    key = ctrl.step(sm)
    assert key == pygame.K_c
    assert list(ctrl._key_queue) == [pygame.K_2, pygame.K_c, pygame.K_3]


def test_ready_for_exodus_saves_mp_for_alcort_instead_of_looping_sanctu():
    """Live bug (2026-12-05): at Castle Exodus's gate with a poisoned member
    and an ALCORT caster below 35 MP, _ready_for_exodus used to burn 10 MP on
    SANCTU every time poison ticked, preventing MP from ever reaching 35."""
    pygame.init()
    pygame.font.init()
    from py_exodus.autoplay.batch import _assets

    am = _assets()
    for pol in (CLASSIC_POLICY, GENERAL_POLICY):
        p = _party([
            (Race.ELF, Profession.THIEF, 15, 25, 5, 5),
            (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
            (Race.BOBBIT, Profession.DRUID, 15, 5, 5, 70),
            (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
        ])
        p.members[2].mp = 20  # below ALCORT (35), above SANCTU (10)
        p.members[0].status = Status.POISONED
        p.members[0].hp = 140  # hurt by poison, well above 25 HP
        sm = StateMachine(asset_mgr=am, audio=None)
        sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
        ctrl = AutoPlayController(enabled=True, policy=pol)

        # Must pass (wait for 35 MP), NOT cast SANCTU
        key = ctrl._ready_for_exodus(sm, p)
        assert key == pygame.K_SPACE

        # Once at 35 MP, casts ALCORT on the poisoned member
        p.members[2].mp = 35
        key2 = ctrl._ready_for_exodus(sm, p)
        assert key2 == pygame.K_c
        assert list(ctrl._key_queue) == [pygame.K_3, pygame.K_c, pygame.K_h, pygame.K_1]


def test_town_walks_to_errand_before_resting_for_mp():
    """Walk-while-healing (2026-12-05): when hurt in town with a town errand
    (e.g. OUTFIT_BRITAIN) and the healer at 0 MP, walk toward the errand first
    (regenerating MP along the way) instead of pressing SPACE at the gate."""
    pygame.init()
    pygame.font.init()
    from py_exodus.autoplay.batch import _assets
    from py_exodus.screens.town import TownScreen

    am = _assets()
    p = _party([
        (Race.ELF, Profession.THIEF, 15, 25, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.BOBBIT, Profession.CLERIC, 15, 5, 5, 25),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    for m in p.members:
        m.ready_weapon(1)
        m.wear_armor(1)
        m.hp = 80  # < 70% of 150 -> _town_heal_due is True
        m.food = 200
        m.gold = 0
    p.members[0].gold = 400  # enough for Bow without needing Join Gold first
    p.members[2].mp = 0  # Cleric needs MP regen
    # Town 3 (Britain), party has gold for weapon upgrade -> OUTFIT_BRITAIN errand
    sm = StateMachine(asset_mgr=am, audio=None)
    town = TownScreen(party=p, map_id=3, asset_mgr=am)
    sm.set_screen(town)
    sm.autoplay_enabled = True

    ctrl = AutoPlayController(enabled=True, policy=GENERAL_POLICY)
    key = ctrl.step(sm)
    assert key != pygame.K_SPACE
    assert key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)



