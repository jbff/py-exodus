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
from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party
from py_exodus.entities.party import Party
from py_exodus.paths import party_save_path
from py_exodus.save_system import SaveSystem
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


# -- a game goes by one autoplay ----------------------------------------------


@pytest.mark.parametrize("key", [pygame.K_F9, pygame.K_F8])
@pytest.mark.parametrize("first, other", [("1.0", "2.0"), ("2.0", "1.0")])
def test_a_game_stays_with_the_autoplay_that_first_plays_it(app, first, other, key):
    a = app(autoplay_version=first)
    party = _play(a, build_party())
    a.run(max_frames=3)
    assert party.autoplay_version is None and "autoplay_version" not in party.to_dict()
    _press(a, key)
    assert party.autoplay_version == first and type(a.autoplay) is CONTROLLERS[first]
    a.state_machine.autoplay_version = other
    a.run(max_frames=3)
    assert type(a.autoplay) is CONTROLLERS[first] and a.autoplay.enabled
    # Saved and loaded, in a game set to the other.
    b = app(autoplay_version=other)
    loaded = _play(b, Party.from_dict(party.to_dict()))
    _press(b, pygame.K_F9)
    assert type(b.autoplay) is CONTROLLERS[first] and b.autoplay.enabled
    assert loaded.autoplay_version == first


def test_until_then_the_setting_counts(app):
    a = app(autoplay_version="1.0")
    party = _play(a, build_party())
    a.run(max_frames=2)
    a.state_machine.autoplay_version = "2.0"
    _press(a, pygame.K_F9)
    assert party.autoplay_version == "2.0" and type(a.autoplay) is Ap2Controller


def test_the_next_game_goes_by_the_setting_again(app):
    a = app(autoplay_version="2.0")
    old = build_party()
    old.autoplay_version = "1.0"
    _play(a, old)
    _press(a, pygame.K_F9)
    assert type(a.autoplay) is AutoPlayController
    new = _play(a, build_party())
    a.run(max_frames=1)
    assert type(a.autoplay) is Ap2Controller and a.autoplay.enabled and new.autoplay_version == "2.0"


def test_a_save_from_before_the_version_was_kept():
    """1.0.1's hold no version, and the notebook whoever played; what
    Autoplay 2.0's discovery found out is there only if it played."""
    old = build_party().to_dict()
    assert Party.from_dict(old).autoplay_version is None
    assert Party.from_dict({**old, "discovery": {"facts": []}}).autoplay_version is None
    assert Party.from_dict({**old, "autoplay2": {"book": {}}}).autoplay_version == "2.0"


def test_a_version_this_game_does_not_have_leaves_it_to_the_setting(app):
    a = app()
    party = Party.from_dict({**build_party().to_dict(), "autoplay_version": "9.0"})
    assert a.state_machine.autoplay_for(party) == "2.0"


def _save_a_game(version):
    install_new_party(generate_standard_party("2.0"))
    party = SaveSystem.load_game(party_save_path())
    party.autoplay_version = version
    SaveSystem.save_game(party, party_save_path())


def test_the_row_is_greyed_once_the_saved_game_has_its_autoplay(app):
    _save_a_game("1.0")
    a = app()
    screen = _screen(a)
    assert screen._greyed(0)
    _press(a, pygame.K_RIGHT)
    assert a.state_machine.autoplay_version == "2.0" and "autoplay_version" not in cfg.load_saved()
    screen.render(pygame.Surface((960, 600)))


def test_the_row_is_free_before_that(app):
    _save_a_game(None)
    a = app()
    screen = _screen(a)
    assert not screen._greyed(0)
    _press(a, pygame.K_RIGHT)
    assert a.state_machine.autoplay_version == "1.0"


def test_a_new_party_can_have_the_other_autoplay(app):
    _save_a_game("1.0")
    a = app()
    screen = _screen(a)
    screen.trigger_action("watch_standard")
    assert "Autoplay 2.0" in screen.status_message and not screen._greyed(0)  # the setting, not the old game's
    _press(a, pygame.K_RIGHT)
    assert "Autoplay 1.0" in screen.status_message
    _press(a, pygame.K_LEFT)
    screen.render(pygame.Surface((960, 600)))
    _press(a, pygame.K_y)
    party = a.state_machine.current_screen.party
    assert type(a.autoplay) is Ap2Controller and a.autoplay.enabled and party.autoplay_version == "2.0"


def test_watch_the_current_party_goes_on_with_its_own(app):
    _save_a_game("1.0")
    a = app()
    assert _screen(a).trigger_action("watch_current")
    assert type(a.autoplay) is AutoPlayController and a.autoplay.enabled


# -- --switch-autoplay, for testing --------------------------------------------


def test_the_flag_hands_a_game_to_the_other_autoplay(app):
    assert parse_args(["--switch-autoplay"]).switch_autoplay and not parse_args([]).switch_autoplay
    a = app(autoplay_version="1.0")
    a.state_machine.switch_autoplay = True
    party = build_party()
    party.autoplay_version = "2.0"
    _play(a, party)
    a.run(max_frames=2)
    assert party.autoplay_version == "2.0"  # not before it is on
    _press(a, pygame.K_F9)
    assert type(a.autoplay) is AutoPlayController and party.autoplay_version == "1.0"


def test_with_the_flag_the_row_is_not_greyed(app):
    _save_a_game("1.0")
    a = app()
    a.state_machine.switch_autoplay = True
    assert not _screen(a)._greyed(0)
