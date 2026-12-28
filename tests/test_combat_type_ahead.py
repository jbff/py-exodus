"""A command letter typed during a blow's playback still gives the command."""
import random

import pygame

from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.world.loader import MapLoader


def _key(scr, key, uni=""):
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=uni))


def _fight(asset_mgr):
    random.seed(1)
    party = Party()
    party.add_member(Character("H0", "M", hp=500, max_hp=500, dexterity=99, strength=50))
    scr = CombatScreen(
        party=party, combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"),
        creature_tile="orc", asset_mgr=asset_mgr, monster_count=1, context_map_id=0,
        encounter_x=3, encounter_y=3,
    )
    scr.on_enter()
    return scr


def test_attack_typed_ahead_attacks_and_does_not_walk(pygame_setup, asset_mgr):
    scr = _fight(asset_mgr)
    start = scr.arena.player_positions[0]
    _key(scr, pygame.K_a, "a")
    _key(scr, pygame.K_UP)
    assert scr._anim_stage is not None  # the first blow is playing
    _key(scr, pygame.K_a, "a")  # typed ahead
    if not scr.arena.is_finished:
        assert scr.text_log.is_waiting_for_input  # ATTACK DIR- is asked
        _key(scr, pygame.K_UP)
    assert scr.arena.player_positions[0] == start


def test_space_during_a_playback_is_still_swallowed(pygame_setup, asset_mgr):
    scr = _fight(asset_mgr)
    _key(scr, pygame.K_a, "a")
    _key(scr, pygame.K_UP)
    assert scr._anim_stage is not None
    lines = len(scr.text_log.history)
    _key(scr, pygame.K_SPACE, " ")
    assert not any("Pass" in str(m) for m in list(scr.text_log.history)[lines:])
