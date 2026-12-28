"""A saved game that cannot be read is kept aside when a new party embarks."""
import pygame

from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.paths import party_save_path
from py_exodus.save_system import SaveSystem
from py_exodus.screens.roster_screen import RosterScreen
from py_exodus.state_machine import StateMachine


def test_embark_keeps_the_unreadable_save_under_another_name(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    path = party_save_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"magic": "U3PY", "payload": {"members": [', encoding="utf-8")
    hero = Character(name="HERO", sex=Sex.MALE, race=Race.HUMAN, profession=Profession.FIGHTER,
                     hp=150, max_hp=150)
    hero.roster_slot = 1
    sm = StateMachine(asset_mgr)
    scr = RosterScreen(asset_mgr=asset_mgr, manager=sm, roster=[hero])
    sm.push_screen(scr)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    aside = path.with_name("party.unreadable.json")
    assert aside.read_text(encoding="utf-8") == '{"magic": "U3PY", "payload": {"members": ['
    assert SaveSystem.load_game(path).members[0].name == "HERO"
