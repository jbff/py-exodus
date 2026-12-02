"""Tab/F2 switch auto-combat anywhere the player is (user 2026-12-02:
Tab stopped working in a fight, and did nothing on the map)."""
from __future__ import annotations

import pygame

from tests.test_combat_autoexit import _fight
from tests.test_game_loop import sample_party  # noqa: F401  (fixture)


def _tab(sm):
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB, mod=0, unicode="\t"))


def test_tab_toggles_during_a_playback(pygame_setup, asset_mgr, sample_party):
    sm, ow, combat = _fight(asset_mgr, sample_party)
    combat.auto_combat = True
    sm.auto_combat_enabled = True
    combat._anim_stage = "player"  # a blow is playing back
    _tab(sm)
    assert combat.auto_combat is False
    assert sm.auto_combat_enabled is False
    _tab(sm)
    assert combat.auto_combat is True


def test_tab_toggles_at_a_prompt(pygame_setup, asset_mgr, sample_party):
    sm, ow, combat = _fight(asset_mgr, sample_party)
    combat.text_log.prompt_direction(lambda d: None) if hasattr(
        combat.text_log, "prompt_direction") else None
    before = combat.auto_combat
    _tab(sm)
    assert combat.auto_combat is (not before)


def test_tab_on_the_map_sets_the_next_fight(pygame_setup, asset_mgr, sample_party):
    from py_exodus.__main__ import GameApp
    from py_exodus.screens.overworld import OverworldScreen

    app = GameApp(headless=True, sound_enabled=False)
    sm = app.state_machine
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)
    sm.auto_combat_enabled = True
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_TAB, mod=0, unicode="\t"))
    app.run(max_frames=1)
    assert sm.auto_combat_enabled is False
    assert any("Auto-combat OFF." in ln for ln in ow.text_log.lines)
