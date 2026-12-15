"""Autoplay readies the C64's starting kit at once (user ruling 2026-12-04):
a new party owns its Dagger and Cloth but has neither readied, so the first
moves are R and W for each member, before anything else."""
from __future__ import annotations

import pygame

from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.constants import ArmorType, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine


def test_autoplay_readies_the_dagger_and_wears_the_cloth_first(pygame_setup):
    am = batch._assets()
    party = batch.build_party()
    assert all(m.weapon == WeaponType.NONE and m.armor == ArmorType.NONE for m in party.members)
    sm = StateMachine(asset_mgr=am, audio=None)
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=am, start_x=party.x, start_y=party.y,
                         random_encounters=False)
    sm.set_screen(ow)
    ctrl = AutoPlayController(enabled=True)
    keys = []
    for _ in range(40):
        keys.append(ctrl.step(sm))
        if all(m.weapon == WeaponType.DAGGER and m.armor == ArmorType.CLOTH for m in party.members):
            break
    assert all(m.weapon == WeaponType.DAGGER for m in party.members)
    assert all(m.armor == ArmorType.CLOTH for m in party.members)
    assert (party.x, party.y) == (44, 20)  # not a step taken first
    assert keys[0] == pygame.K_r


def test_a_truly_random_batch_party_is_fixed_by_the_seed():
    def kinds(party):
        return [(m.race, m.profession, m.strength, m.dexterity) for m in party.members]

    a = batch.build_party(truly_random=True, world_seed=7)
    b = batch.build_party(truly_random=True, world_seed=7)
    assert kinds(a) == kinds(b)
    assert len(a.members) == 4
    assert {kinds(batch.build_party(truly_random=True, world_seed=s))[0] for s in range(20)} != {kinds(a)[0]}
