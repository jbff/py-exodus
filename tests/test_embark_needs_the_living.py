"""A party of the dead cannot set out (it would end at its first step)."""
import pygame

from py_exodus.constants import Profession, Race, Sex, Status
from py_exodus.entities.character import Character
from py_exodus.screens.roster_screen import RosterScreen
from py_exodus.state_machine import StateMachine


def test_a_party_of_the_dead_cannot_embark(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    dead = Character(name="GONE", sex=Sex.MALE, race=Race.HUMAN, profession=Profession.FIGHTER,
                     hp=0, max_hp=150)
    dead.roster_slot = 1
    dead.status = Status.DEAD
    sm = StateMachine(asset_mgr)
    scr = RosterScreen(asset_mgr=asset_mgr, manager=sm, roster=[dead])
    sm.push_screen(scr)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert len(scr.party.members) == 1
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert sm.current_screen is scr
    assert any("Nobody in the party is alive" in msg for msg in scr.text_log.history)
    assert not (tmp_path / "saves" / "party.json").exists()
