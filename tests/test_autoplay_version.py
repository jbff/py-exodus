"""Autoplay 2.0 or 1.0: the setting, and which one plays."""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import CONTROLLERS, GameApp, parse_args
from py_exodus.ap2_controller import Ap2Controller
from py_exodus.autoplay import AutoPlayController
from py_exodus.autoplay.batch import build_party
from py_exodus.screens.autoplay_settings_screen import AutoplaySettingsScreen
from py_exodus.screens.overworld import OverworldScreen


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


@pytest.fixture
def app(pygame_setup):
    made = []

    def make(**kw):
        a = GameApp(headless=True, sound_enabled=False, **kw)
        a.clock = SimpleNamespace(tick=lambda fps: 1000 / 60)
        made.append(a)
        return a

    yield make
    for a in made:
        a.cleanup()


def _screen(app):
    """The Autoplay screen, opened from the main menu."""
    app.state_machine.current_screen._open_autoplay_settings()
    screen = app.state_machine.current_screen
    assert isinstance(screen, AutoplaySettingsScreen)
    return screen


def _press(app, key, frames=1):
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))
    app.run(max_frames=frames)


def _play(app, party):
    sm = app.state_machine
    sm.set_screen(OverworldScreen(party=party, map_id=0, asset_mgr=app.asset_mgr, manager=sm))
    return party


def test_the_setting_and_the_flag():
    option = cfg.OPTION_BY_KEY["autoplay_version"]
    assert set(option.choices) == set(CONTROLLERS) and option.default == "2.0"
    args = parse_args([])
    cfg.resolve_args(args, saved=cfg.defaults())
    assert args.autoplay_version == "2.0"
    args = parse_args(["--autoplay-version", "1.0"])
    assert "autoplay_version" in cfg.resolve_args(args, saved=cfg.defaults()) and args.autoplay_version == "1.0"
    args = parse_args([])
    cfg.resolve_args(args, saved={**cfg.defaults(), "autoplay_version": "1.0"})
    assert args.autoplay_version == "1.0"


def test_2_0_plays_unless_1_0_is_asked_for(app):
    assert type(app().autoplay) is Ap2Controller
    assert type(app(autoplay_version="1.0").autoplay) is AutoPlayController


def test_the_row_changes_which_autoplay_plays(app):
    a = app(discovery=True, stop_before_exodus=True)
    a.autoplay.step_interval = 0.02
    screen = _screen(a)
    _press(a, pygame.K_RETURN)  # row 0
    assert screen.values["autoplay_version"] == "1.0" == cfg.load_settings()["autoplay_version"]
    now = a.autoplay
    assert type(now) is AutoPlayController and a.state_machine.autoplay_controller is now
    assert (now.discovery, now.stop_before_exodus, now.step_interval, now.notes) == (True, True, 0.02, a.notes)
    screen.render(pygame.Surface((960, 600)))
