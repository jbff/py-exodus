"""A won fight closes by itself after the victory warbles (user ruling
2026-12-02, the C64 original; LairWare Victory, UltimaSpellCombat.c:849-862,
redraws the map with no key). A wipe still waits for a key (LairWare
CheckAllDead's WaitKeyMouse, UltimaMain.c:2786-2812)."""
from __future__ import annotations

import wave
from pathlib import Path
from unittest.mock import MagicMock

import pygame
import pytest

from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.combat.arena import Action
from py_exodus.screens.combat_screen import VICTORY_EXIT_DELAY, CombatScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.loader import MapLoader

from tests.test_game_loop import sample_party  # noqa: F401  (fixture)

DT = 1.0 / 60.0


def _fight(asset_mgr, party):
    sm = StateMachine(asset_mgr)
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)
    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_b.json")
    combat = CombatScreen(
        party=party, combat_map=c_map, creature_tile="orc",
        asset_mgr=asset_mgr, return_screen=ow, manager=sm,
    )
    sm.push_screen(combat)
    return sm, ow, combat


def _win(combat):
    res = MagicMock()
    res.attack_res = None
    res.spell_res = None
    combat.arena.execute_turn = MagicMock(return_value=res)
    combat.arena.is_finished = True
    combat.arena.is_victory = True
    combat.arena.is_defeat = False
    combat._execute_action(Action.pass_turn())


def _run(sm, seconds):
    for _ in range(int(round(seconds / DT))):
        sm.update(DT)


def test_delay_matches_the_victory_wav():
    with wave.open(str(Path("assets/sound/u3_victory.wav"))) as w:
        length = w.getnframes() / w.getframerate()
    assert abs(VICTORY_EXIT_DELAY - length) < 0.02


def test_victory_exits_without_a_key(pygame_setup, asset_mgr, sample_party):
    sm, ow, combat = _fight(asset_mgr, sample_party)
    _win(combat)
    assert any("****VICTORY!****" in ln for ln in combat.text_log.lines)
    assert not any("Press Enter" in ln for ln in combat.text_log.lines)
    assert combat.victory_exit_pending
    _run(sm, VICTORY_EXIT_DELAY - 0.2)
    assert sm.current_screen is combat, "the warbles still play"
    _run(sm, 0.3)
    assert sm.current_screen is ow
    assert combat._end_combat_notified


def test_keys_during_the_warbles_are_ignored(pygame_setup, asset_mgr, sample_party):
    sm, ow, combat = _fight(asset_mgr, sample_party)
    _win(combat)
    for key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE, pygame.K_a):
        sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))
        assert sm.current_screen is combat
    _run(sm, 1.0)
    assert sm.current_screen is combat, "a key does not skip ahead"
    _run(sm, VICTORY_EXIT_DELAY)
    assert sm.current_screen is ow


def test_defeat_still_waits_for_a_key(pygame_setup, asset_mgr, sample_party):
    from py_exodus.screens.start import StartScreen

    sm, ow, combat = _fight(asset_mgr, sample_party)
    combat.party.kill_all()
    combat.arena.is_defeat = True
    combat.arena.is_victory = False
    combat.arena.is_finished = True
    _run(sm, VICTORY_EXIT_DELAY * 2)
    assert sm.current_screen is combat
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(sm.current_screen, StartScreen)


def test_autoplay_emits_no_steps_during_the_warbles(pygame_setup, asset_mgr, sample_party):
    sm, ow, combat = _fight(asset_mgr, sample_party)
    ctrl = AutoPlayController(enabled=True, step_interval=0.08)
    keys = []
    real = ctrl.step
    ctrl.step = lambda s: keys.append(real(s))
    _win(combat)
    for _ in range(int(round((VICTORY_EXIT_DELAY + 0.1) / DT))):
        if sm.current_screen is not combat:
            break
        ctrl.update(DT, sm)
        sm.update(DT)
    assert sm.current_screen is ow
    assert keys == [], "the victory exit costs no autoplay step"


def test_autoplay_never_waits_out_the_warble(pygame_setup, asset_mgr, sample_party):
    """User 2026-12-02: a sound must never hold autoplay up. Under autoplay
    the won fight closes within one autoplay step, at any speed."""
    for interval in (0.01, 0.08, 0.5):
        sm, ow, combat = _fight(asset_mgr, sample_party)
        ctrl = AutoPlayController(enabled=True, step_interval=interval)
        _win(combat)
        frames = 0
        while sm.current_screen is combat and frames < 600:
            ctrl.update(DT, sm)
            sm.update(DT)
            frames += 1
        assert sm.current_screen is ow
        assert frames * DT <= interval + 2 * DT, (interval, frames)


def _ashes_and_three_dead(party):
    from py_exodus.constants import Status

    party.kill_all()
    party.members[0].status = Status.ASHES


def test_ashes_and_three_dead_end_as_a_defeat(pygame_setup, asset_mgr, sample_party):
    """LairWare CheckAlive (UltimaMain.c:2895-2903): only Good or Poisoned
    is alive, so a member in ashes is out for CheckAllDead's wipe."""
    sm, ow, combat = _fight(asset_mgr, sample_party)
    _ashes_and_three_dead(combat.party)
    combat.arena._evaluate_party_status()
    assert combat.arena.is_finished
    assert combat.arena.is_defeat and not combat.arena.is_victory


def test_a_finish_that_is_no_victory_takes_a_key(pygame_setup, asset_mgr, sample_party):
    """Belt and braces: a finish flagged neither victory nor defeat (the old
    ashes softlock) still leaves on a key, to the game over when all are out."""
    from py_exodus.screens.start import StartScreen

    sm, ow, combat = _fight(asset_mgr, sample_party)
    _ashes_and_three_dead(combat.party)
    combat.arena.is_finished = True
    combat.arena.is_victory = False
    combat.arena.is_defeat = False
    _run(sm, VICTORY_EXIT_DELAY * 2)
    assert sm.current_screen is combat
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(sm.current_screen, StartScreen)


def test_autoplay_presses_enter_on_a_finish_that_is_no_victory(pygame_setup, asset_mgr, sample_party):
    """Autoplay keys off is_victory: any other finish gets Enter. (A wholly
    dead party switches autoplay off before _step_combat, as before.)"""
    sm, ow, combat = _fight(asset_mgr, sample_party)
    combat.arena.is_finished = True
    combat.arena.is_victory = False
    combat.arena.is_defeat = False
    ctrl = AutoPlayController(enabled=True, step_interval=0.08)
    assert ctrl.step(sm) == pygame.K_RETURN
    assert sm.current_screen is ow
