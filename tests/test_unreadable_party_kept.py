"""A saved game that cannot be read is kept aside when a new party embarks."""
from pathlib import Path

import pygame
import pytest

from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party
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


BROKEN = '{"magic": "U3PY", "payload": {"members": ['


def _roster_screen(asset_mgr, monkeypatch, tmp_path):
    """One hero chosen, over an unreadable saved game that can't be renamed."""
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    party_save_path().parent.mkdir(parents=True, exist_ok=True)
    party_save_path().write_text(BROKEN, encoding="utf-8")

    def refuse(self, target):
        raise PermissionError("held by another program")

    monkeypatch.setattr(Path, "rename", refuse)
    hero = Character(name="HERO", sex=Sex.MALE, race=Race.HUMAN, profession=Profession.FIGHTER,
                     hp=150, max_hp=150)
    hero.roster_slot = 1
    sm = StateMachine(asset_mgr)
    scr = RosterScreen(asset_mgr=asset_mgr, manager=sm, roster=[hero])
    sm.push_screen(scr)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    return sm, scr


@pytest.mark.parametrize("key", [pygame.K_e, pygame.K_p])
def test_a_save_that_cannot_be_moved_aside_is_never_written_over(
    pygame_setup, asset_mgr, monkeypatch, tmp_path, key
):
    sm, scr = _roster_screen(asset_mgr, monkeypatch, tmp_path)
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
    assert party_save_path().read_text(encoding="utf-8") == BROKEN
    assert sm.current_screen is scr and not scr.is_finished
    assert any("can't be read or moved aside" in line for line in scr.text_log.history)


def test_a_new_party_to_watch_keeps_the_unreadable_save_too(monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    party_save_path().write_text(BROKEN, encoding="utf-8")
    install_new_party(generate_standard_party("2.0"))
    assert (tmp_path / "party.unreadable.json").read_text(encoding="utf-8") == BROKEN
    assert len(SaveSystem.load_game(party_save_path()).members) == 4


def test_no_new_party_to_watch_when_the_save_cannot_be_moved_aside(asset_mgr, monkeypatch, tmp_path):
    _roster_screen(asset_mgr, monkeypatch, tmp_path)
    with pytest.raises(OSError):
        install_new_party(generate_standard_party("2.0"))
    assert party_save_path().read_text(encoding="utf-8") == BROKEN
    assert not (tmp_path / "roster.json").exists()
