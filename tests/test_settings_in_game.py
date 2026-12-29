"""F10: Settings over the game, with the cheats in it (user 2026-12-29)."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pygame
import pytest

from py_exodus import debug
from py_exodus import settings as cfg
from py_exodus.__main__ import GameApp
from py_exodus.autoplay.batch import build_party
from py_exodus.constants import Status
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.settings_screen import SettingsScreen
from py_exodus.screens.start import StartScreen


@pytest.fixture(autouse=True)
def _own(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))
    was = dataclasses.replace(debug.CHEATS)
    yield
    for f in dataclasses.fields(was):
        setattr(debug.CHEATS, f.name, getattr(was, f.name))


def _press(sm, key):
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode="", mod=0))


def _game(**kw):
    app = GameApp(headless=True, sound_enabled=False, **kw)
    app.clock = SimpleNamespace(tick=lambda fps: 1000 / 60)
    party = build_party()
    sm = app.state_machine
    sm.set_screen(OverworldScreen(party=party, map_id=0, asset_mgr=app.asset_mgr, start_x=party.x,
                                  start_y=party.y, random_encounters=False))
    return app, sm, party


def _open(sm):
    _press(sm, pygame.K_F10)
    assert isinstance(sm.current_screen, SettingsScreen)
    return sm.current_screen


def _choose(screen, row):
    screen.selected_idx = screen.rows.index(row)


@pytest.mark.parametrize("back", [pygame.K_F10, pygame.K_ESCAPE])
def test_it_goes_back_to_where_the_game_was(pygame_setup, back):
    app, sm, party = _game()
    under, before = sm.current_screen, party.to_dict()
    said = list(under.text_log.history)
    _open(sm)
    sm.update(500)
    sm.render(pygame.Surface((960, 720)))
    _press(sm, back)
    assert sm.current_screen is under and len(sm.screen_stack) == 1
    assert party.to_dict() == before and under.text_log.history == said


def test_a_question_waits_under_it(pygame_setup):
    app, sm, _ = _game()
    log = sm.current_screen.text_log
    log.prompt("Direction?", lambda answer: None)
    _open(sm)
    _press(sm, pygame.K_UP)
    _press(sm, pygame.K_ESCAPE)
    assert log.is_waiting_for_input and log.current_prompt == "Direction?"


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_autoplay_waits_under_it_and_goes_on(pygame_setup, version):
    app, sm, party = _game(autoplay_version=version)
    sm.start_full_autoplay()
    app.run(max_frames=30)
    _open(sm)
    before = party.to_dict()
    app.run(max_frames=60)
    assert isinstance(sm.current_screen, SettingsScreen) and party.to_dict() == before
    assert app.autoplay.enabled
    _press(sm, pygame.K_ESCAPE)
    app.run(max_frames=120)
    assert party.to_dict() != before


def test_a_new_look_reaches_the_game_beneath(pygame_setup):
    app, sm, _ = _game()
    under = sm.current_screen
    face = under.text_log.face
    screen = _open(sm)
    _choose(screen, "look")
    screen.set_value("look", "c64")
    assert under.text_log.face != face
    sm.render(pygame.Surface((960, 720)))
    _press(sm, pygame.K_ESCAPE)
    sm.render(pygame.Surface((960, 720)))


def test_the_cheats_are_for_the_run_only(pygame_setup):
    app, sm, party = _game()
    party.members[0].status = Status.POISONED
    screen = _open(sm)
    before = cfg.load_saved()
    for cheat in debug.CHEAT_LIST:
        _choose(screen, cheat.attr)
        _press(sm, pygame.K_RIGHT)
    assert debug.active_cheats() == [c.label for c in debug.CHEAT_LIST]
    assert party.members[0].status == Status.GOOD  # No Damage cures
    assert cfg.load_saved() == before
    _press(sm, pygame.K_RETURN)
    assert not debug.CHEATS.supplies


def test_heal_all_is_done_once_and_needs_a_party(pygame_setup):
    app, sm, party = _game()
    party.members[1].status, party.members[1].hp = Status.DEAD, 0
    screen = _open(sm)
    _choose(screen, "heal_all")
    _press(sm, pygame.K_RETURN)
    assert party.members[1].status == Status.GOOD and party.members[1].hp == party.members[1].max_hp
    assert not debug.active_cheats()

    sm.set_screen(StartScreen(asset_mgr=app.asset_mgr, audio=None, manager=sm))
    menu = SettingsScreen(asset_mgr=app.asset_mgr, audio=None, return_screen=sm.current_screen, manager=sm)
    assert "heal_all" not in menu.rows and "nofight" in menu.rows


def test_f10_does_nothing_at_the_menu(pygame_setup):
    app = GameApp(headless=True, sound_enabled=False)
    sm = app.state_machine
    start = StartScreen(asset_mgr=app.asset_mgr, audio=None, manager=sm)
    sm.set_screen(start)
    _press(sm, pygame.K_F10)
    assert sm.current_screen is start


@pytest.mark.parametrize("place", ["town", "dungeon", "fight"])
def test_every_game_screen_opens_it_and_takes_a_new_look(pygame_setup, place):
    app, sm, party = _game()
    if place == "town":
        from py_exodus.screens.town import TownScreen

        under = TownScreen(party=party, map_id=1, asset_mgr=app.asset_mgr)
    elif place == "dungeon":
        from py_exodus.screens.dungeon_screen import DungeonScreen
        from py_exodus.world.loader import load_map

        under = DungeonScreen(party=party, dungeon_map=load_map(15, app.asset_mgr), map_id=15,
                              asset_mgr=app.asset_mgr)
    else:
        from py_exodus.screens.combat_screen import CombatScreen
        from py_exodus.world.loader import MapLoader

        under = CombatScreen(party=party, creature_tile="orc", asset_mgr=app.asset_mgr, monster_count=1,
                             combat_map=MapLoader(app.asset_mgr).load_conflict_map("cnflct_g.json"))
    sm.push_screen(under)
    depth, surface = len(sm.screen_stack), pygame.Surface((960, 720))
    sm.render(surface)
    screen = _open(sm)
    screen.set_value("look", "c64")
    sm.render(surface)
    _press(sm, pygame.K_F10)
    assert sm.current_screen is under and len(sm.screen_stack) == depth
    sm.render(surface)
