"""A yelled word that asks a question takes its turn after the answer."""
import pygame

from py_exodus.constants import Profession, Race
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.map import DungeonTile


def _keys(sm, seq):
    for k in seq:
        code = pygame.key.key_code(k) if len(k) > 1 else ord(k)
        uni = chr(code) if 32 <= code < 127 else ""
        sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, unicode=uni))
        sm.update(0.02)


def test_yelling_search_waits_for_its_member_before_the_turn(pygame_setup, asset_mgr, monkeypatch):
    import py_exodus.world.dungeon as dungeon

    monkeypatch.setattr(dungeon, "_fight_comes", lambda roll, z: False)
    party = Party()
    for name, job in (("A", Profession.WIZARD), ("B", Profession.CLERIC)):
        c = Character(name, "M", Race.HUMAN, job)
        c.hp = c.max_hp = 900
        c.food = 900
        party.add_member(c)
    sm = StateMachine(asset_mgr=asset_mgr)
    scr = DungeonScreen(party=party, map_id=14, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(scr)
    st = scr.state
    st.x, st.y = next((x, y) for y in range(16) for x in range(16)
                      if st.dmap.get_tile(x, y, 0) == DungeonTile.NOTHING)
    moves = party.moves
    _keys(sm, ["y", "1", *"search", "return"])
    assert scr.text_log.is_waiting_for_input  # SEARCH asks its member
    assert party.moves == moves  # no turn yet
    _keys(sm, ["1"])
    assert not scr.text_log.is_waiting_for_input
    assert party.moves == moves + 1
