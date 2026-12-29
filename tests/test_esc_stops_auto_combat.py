"""Esc switches a player's auto-combat off during a blow's playback too."""
import pygame

from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.loader import MapLoader


def _fight(asset_mgr, manager=None):
    party = Party()
    for i in range(4):
        party.add_member(Character(f"H{i}", "M", hp=900, max_hp=900))
    scr = CombatScreen(
        party=party, combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"),
        creature_tile="orc", asset_mgr=asset_mgr, monster_count=8, context_map_id=0,
        encounter_x=3, encounter_y=3,
    )
    scr.manager = manager
    scr.on_enter()
    scr.auto_combat = True
    return scr


def _esc(scr):
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))


def test_esc_during_a_playback_switches_auto_combat_off(pygame_setup, asset_mgr):
    scr = _fight(asset_mgr)
    scr._anim_stage = object()  # a blow's playback is running
    _esc(scr)
    assert scr.auto_combat is False
    assert any("Auto-combat OFF." in str(m) for m in scr.text_log.history)


def test_esc_in_a_full_autoplay_fight_leaves_the_players_choice(pygame_setup, asset_mgr):
    """Autoplay switched its own auto-combat straight on again, but the
    player's setting for the fights to come was lost."""
    sm = StateMachine(asset_mgr)
    sm.auto_combat_enabled = sm.autoplay_enabled = True
    scr = _fight(asset_mgr, sm)
    _esc(scr)
    assert sm.auto_combat_enabled and scr.auto_combat
