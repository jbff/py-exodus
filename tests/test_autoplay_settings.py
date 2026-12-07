"""Tests for the main menu's Autoplay Settings screen and party presets."""
from __future__ import annotations

import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import GameApp, parse_args
from py_exodus.autoplay.batch import PARTY_SETUP
from py_exodus.autoplay.party_gen import can_reach_alcort
from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.paths import party_save_path, roster_save_path
from py_exodus.save_system import SaveSystem
from py_exodus.screens.autoplay_settings_screen import AutoplaySettingsScreen
from py_exodus.screens.start import StartScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _key(screen, key):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_start_screen_opens_autoplay_settings_and_esc_returns(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    start = sm.current_screen
    _key(start, pygame.K_6)
    assert isinstance(sm.current_screen, AutoplaySettingsScreen)
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert sm.current_screen is start

    # Shortcut 'A' also opens Autoplay Settings
    _key(start, pygame.K_a)
    assert isinstance(sm.current_screen, AutoplaySettingsScreen)


def test_autoplay_settings_persist_and_update_live_controller(pygame_setup):
    app = GameApp(headless=True, sound_enabled=False)
    sm = app.state_machine
    assert app.autoplay.policy.name == "classic"
    assert app.autoplay.raid_strategy == "death-gulch"

    screen = AutoplaySettingsScreen(
        asset_mgr=app.asset_mgr, audio=None, return_screen=sm.current_screen, manager=sm
    )
    # Row 0: Autoplay engine -> cycle to general
    _key(screen, pygame.K_RIGHT)
    assert screen.values["autoplay_policy"] == "general"
    assert app.autoplay.policy.name == "general"
    assert cfg.load_settings()["autoplay_policy"] == "general"

    # Row 1: Raid mode -> cycle to dungeon
    _key(screen, pygame.K_DOWN)
    _key(screen, pygame.K_RETURN)
    assert screen.values["raid_strategy"] == "dungeon"
    assert app.autoplay.raid_strategy == "dungeon"
    assert cfg.load_settings()["raid_strategy"] == "dungeon"


def test_cli_flags_override_saved_autoplay_settings():
    cfg.save_settings({"autoplay_policy": "general", "raid_strategy": "dungeon"})
    args = parse_args([])
    cli = cfg.resolve_args(args)
    assert args.autoplay_policy == "general"
    assert args.raid_strategy == "dungeon"
    assert "autoplay_policy" not in cli
    assert "raid_strategy" not in cli

    args2 = parse_args(["--autoplay-policy", "classic", "--raid-strategy", "death-gulch"])
    cli2 = cfg.resolve_args(args2)
    assert args2.autoplay_policy == "classic"
    assert args2.raid_strategy == "death-gulch"
    assert "autoplay_policy" in cli2
    assert "raid_strategy" in cli2


def _saved_party_names():
    return [m.name for m in SaveSystem.load_game(party_save_path()).members]


def test_create_party_actions_add_to_the_roster_and_form_the_party(pygame_setup, asset_mgr):
    start = StartScreen(asset_mgr=asset_mgr, game_over=True, won=True)
    start.party = object()
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr, return_screen=start)

    # 1. Standard party: four new records, formed into the party.
    roster = screen.trigger_action("create_standard")
    loaded = SaveSystem.load_roster(roster_save_path())
    assert [c.name for c in loaded] == [row[0] for row in PARTY_SETUP]
    assert [c.roster_slot for c in loaded] == [1, 2, 3, 4]
    assert _saved_party_names() == [row[0] for row in PARTY_SETUP]
    assert start.party is None
    assert start.game_over is False
    assert start.won is False
    assert "standard party" in screen.status_message.lower()

    # 2. Randomish party (constrained): the first four stay in the roster.
    roster = screen.trigger_action("create_randomish", rng=random.Random(42))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 8
    assert [c.roster_slot for c in loaded] == list(range(1, 9))
    assert [c.name for c in loaded[:4]] == [row[0] for row in PARTY_SETUP]
    assert _saved_party_names() == [c.name for c in roster]
    assert any("wizard" in get_castable_spell_types(c.profession) for c in roster)
    assert any(can_reach_alcort(c.race, c.profession) for c in roster)
    assert "randomish party" in screen.status_message.lower()

    # 3. Truly random party (unconstrained, valid 50-point split)
    roster = screen.trigger_action("create_truly_random", rng=random.Random(99))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 12
    assert _saved_party_names() == [c.name for c in roster]
    for c in roster:
        assert c.str + c.dex + c.int + c.wis == 50
        assert all(5 <= v <= 25 for v in (c.str, c.dex, c.int, c.wis))
    assert "truly random party" in screen.status_message.lower()


def test_new_party_keeps_what_the_dispersed_party_gained(pygame_setup, asset_mgr):
    """The party in use goes back to its roster records as it stands."""
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party

    install_new_party(generate_standard_party())
    party = SaveSystem.load_game(party_save_path())
    party.members[0].character.exp = 777
    SaveSystem.save_game(party, party_save_path())

    install_new_party(generate_standard_party())
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 8
    assert loaded[0].exp == 777
    assert SaveSystem.load_game(party_save_path()).members[0].character.exp == 0


def test_full_roster_refuses_a_new_party_and_changes_nothing(pygame_setup, asset_mgr):
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr)
    for _ in range(4):  # 16 records
        assert screen.trigger_action("create_standard")
    assert screen.trigger_action("create_standard")  # 20: full
    before = roster_save_path().read_bytes(), party_save_path().read_bytes()
    assert screen.trigger_action("create_truly_random", rng=random.Random(1)) == []
    assert (roster_save_path().read_bytes(), party_save_path().read_bytes()) == before
    assert "no truly random party" in screen.status_message.lower()
    assert "room for 0" in screen.status_detail


@pytest.mark.parametrize("size", [(640, 480), (960, 720), (1920, 1440)])
def test_autoplay_settings_renders_cleanly_at_all_sizes(pygame_setup, asset_mgr, size):
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr)
    screen.trigger_action("create_standard")
    surface = pygame.Surface(size)
    screen.render(surface)
