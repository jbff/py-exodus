"""STARVING! and POISON! in the log (user ruling 2026-12-05).

The C64's AgeChars prints STARVING! ($748B, then SFX $F7 and 5 HP) and
POISON! ($73E6, 1 HP) inside its per-member loop, once for each member hit.
``Party.age_chars`` collects the lines; the screen whose turn it was logs
them: the overworld (Ambrosia too), towns, dungeons and combat.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pygame
import pytest

from py_exodus.constants import Profession, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyDeathException


def _member(
    name: str = "Hero", hp: int = 100, food: int = 150, status: Status = Status.GOOD
) -> Character:
    m = Character(
        name=name,
        profession=Profession.FIGHTER,
        hp=hp,
        max_hp=100,
        mp=0,
        max_mp=0,
        food=food,
        gold=100,
        status=status,
    )
    m.food_tenths = 0 if food == 0 else 9
    return m


def _party(*members: Character) -> Party:
    party = Party()
    for m in members:
        party.add_member(m)
    return party


def _starving_and_poisoned() -> Party:
    """Ann starves, Bob is poisoned. The loop runs from the last member to
    the first (LW ``for (x = 3; x >= 0; x--)``): POISON! comes first."""
    return _party(_member("Ann", food=0), _member("Bob", status=Status.POISONED))


# --- Party.age_chars ------------------------------------------------------------


def test_each_starving_member_gets_its_own_line():
    party = _party(_member("Ann", food=0), _member("Bob", food=0), _member("Cy"))
    party.age_chars(sosaria=True)
    assert party.take_messages() == ["STARVING!", "STARVING!"]
    assert party.take_messages() == []  # taken once


def test_poison_prints_every_tick_it_bites():
    party = _party(_member(status=Status.POISONED))
    for _ in range(3):
        party.age_chars(sosaria=True)
    assert party.take_messages() == ["POISON!"] * 3
    assert party.members[0].hp == 97


def test_starving_prints_only_on_the_tick_that_bites():
    """The underflow leaves the tenths at 9: the next STARVING! is 10 ticks
    on, and the ticks between print nothing."""
    party = _party(_member(food=0))
    party.age_chars(sosaria=True)
    assert party.take_messages() == ["STARVING!"]
    for _ in range(9):
        party.age_chars(sosaria=True)
    assert party.take_messages() == []
    party.age_chars(sosaria=True)
    assert party.take_messages() == ["STARVING!"]


def test_a_member_starving_and_poisoned_gets_both_in_the_c64_order():
    party = _party(_member(food=0, status=Status.POISONED))
    party.age_chars(sosaria=True)
    assert party.take_messages() == ["STARVING!", "POISON!"]


def test_off_tick_calls_print_nothing():
    party = _party(_member(status=Status.POISONED))
    party.age_chars(sosaria=False)  # the first call ticks
    party.take_messages()
    for _ in range(3):
        party.age_chars(sosaria=False)
    assert party.take_messages() == []


def test_the_line_survives_a_wipe():
    party = _party(_member(hp=3, food=0))
    with pytest.raises(PartyDeathException):
        party.age_chars(sosaria=True)
    assert party.take_messages() == ["STARVING!"]


def test_the_lines_are_not_saved():
    party = _starving_and_poisoned()
    party.age_chars(sosaria=True)
    assert "messages" not in party.to_dict()
    assert Party.from_dict(party.to_dict()).messages == []


# --- the screens ----------------------------------------------------------------


def _logged(screen) -> list[str]:
    return [ln for ln in screen.text_log.history if ln in ("STARVING!", "POISON!")]


def test_overworld_logs_the_lines(pygame_setup, asset_mgr):
    from py_exodus.screens.overworld import OverworldScreen

    scr = OverworldScreen(
        party=_starving_and_poisoned(),
        map_id=0,
        asset_mgr=asset_mgr,
        start_x=44,
        start_y=20,
        random_encounters=False,
    )
    scr.creatures = []
    scr._check_moongates = lambda: None  # type: ignore[method-assign]
    scr._finish_turn(None)
    assert _logged(scr) == ["POISON!", "STARVING!"]
    assert not scr.text_log.is_waiting_for_input  # never waits for a key
    assert scr.party.messages == []


def test_town_logs_the_lines(pygame_setup, asset_mgr):
    from py_exodus.screens.town import TownScreen

    scr = TownScreen(
        party=_starving_and_poisoned(),
        map_id=3,
        asset_mgr=asset_mgr,
        start_x=1,
        start_y=1,
    )
    scr.game_map.npcs = []
    scr._finish_turn(None)  # the first off-Sosaria call ticks
    assert _logged(scr) == ["POISON!", "STARVING!"]
    assert not scr.text_log.is_waiting_for_input


def _dungeon_screen(party: Party):
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.map import DungeonMap, DungeonTile

    dmap = DungeonMap(id=99, name="Test", width=16, height=16, levels=8)
    dmap.tiles = [
        [
            [
                DungeonTile.WALL if x in (0, 15) or y in (0, 15) else DungeonTile.NOTHING
                for x in range(16)
            ]
            for y in range(16)
        ]
        for _ in range(8)
    ]
    scr = DungeonScreen(
        party=party, dungeon_map=dmap, map_id=99, asset_mgr=None, audio=MagicMock()
    )
    scr.state._encounter_roll = lambda: None  # type: ignore[method-assign]
    return scr


def test_dungeon_pass_logs_the_lines(pygame_setup):
    scr = _dungeon_screen(_starving_and_poisoned())
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert _logged(scr) == ["POISON!", "STARVING!"]


def test_dungeon_turn_logs_the_lines(pygame_setup):
    scr = _dungeon_screen(_party(_member(status=Status.POISONED)))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT))
    assert _logged(scr) == ["POISON!"]
    assert not scr.text_log.is_waiting_for_input


def test_combat_round_carries_the_lines(pygame_setup, asset_mgr):
    from py_exodus.combat.arena import CombatArena
    from py_exodus.world.loader import MapLoader

    party = _starving_and_poisoned()
    combat_map = MapLoader(asset_mgr).load_conflict_map("cnflct_a.json")
    arena = CombatArena(
        party=party,
        combat_map=combat_map,
        creature_tile="skeleton",
        asset_mgr=asset_mgr,
        monster_count=1,
    )
    # combatstart's AgeChars (the first round's) ticks: its lines join the
    # round's log, which the combat screen mirrors.
    assert [m for m in arena.log_messages if m in ("STARVING!", "POISON!")] == [
        "POISON!",
        "STARVING!",
    ]
    assert party.messages == []
