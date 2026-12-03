"""The main menu's Settings and Quit items (beta4).

Settings change the options the command line sets (--tiles, --music,
--dungeon, --vignettes, --font), save them to settings.json in the save
folder, and a flag given on the command line wins for that run.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import parse_args
from py_exodus.screens.settings_screen import SettingsScreen
from py_exodus.screens.start import StartScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    """Every test here keeps its settings file in its own temp folder."""
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _key(screen, key):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


C64_LOOK = {"tiles": "c64", "music": "sid", "dungeon": "c64", "vignettes": "c64", "font": "c64"}


# --- the main menu -------------------------------------------------------------


def test_main_menu_has_settings_and_quit(pygame_setup, asset_mgr):
    labels = [label for label, _ in StartScreen(asset_mgr=asset_mgr).options]
    assert labels[-2:] == ["Settings", "Quit"]
    # The four items before them keep their places (and number keys).
    assert labels[:4] == ["Journey Onward", "New Game / Roster", "Book of Lore",
                          "Return to the View"]


def test_settings_item_opens_the_settings_screen_and_esc_comes_back(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    start = sm.current_screen
    _key(start, pygame.K_5)
    assert isinstance(sm.current_screen, SettingsScreen)
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert sm.current_screen is start


def test_quit_ends_the_program(pygame_setup):
    from py_exodus.__main__ import GameApp

    app = GameApp(headless=True, sound_enabled=False)
    start = app.state_machine.current_screen
    assert isinstance(start, StartScreen)
    pygame.event.clear()
    start.selected_idx = len(start.options) - 1
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    app.run(max_frames=10)
    assert start.quit_requested
    assert app.running is False


def test_q_key_quits(pygame_setup, asset_mgr):
    start = StartScreen(asset_mgr=asset_mgr)
    pygame.event.clear()
    _key(start, pygame.K_q)
    assert start.quit_requested
    assert any(e.type == pygame.QUIT for e in pygame.event.get())


# --- the settings file ---------------------------------------------------------


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    assert cfg.save_settings(C64_LOOK, path)
    assert cfg.load_settings(path) == C64_LOOK


def test_settings_file_lives_in_the_save_dir(tmp_path):
    assert cfg.settings_path() == tmp_path / "saves" / "settings.json"
    cfg.save_settings({"tiles": "apple2"})
    assert (tmp_path / "saves" / "settings.json").is_file()
    assert cfg.load_settings()["tiles"] == "apple2"


def test_missing_settings_file_gives_the_defaults(tmp_path):
    assert cfg.load_settings(tmp_path / "nothing.json") == cfg.defaults()


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", "", "\x00\xff", '"ega"'])
def test_corrupt_settings_file_gives_the_defaults(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_bytes(text.encode("latin-1"))
    assert cfg.load_settings(path) == cfg.defaults()


def test_bad_values_fall_back_one_by_one(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"tiles": "nonsense", "music": 7, "font": "C64"}))
    loaded = cfg.load_settings(path)
    assert loaded["tiles"] == cfg.defaults()["tiles"]
    assert loaded["music"] == cfg.defaults()["music"]
    assert loaded["font"] == "c64"


# --- precedence: command line, then saved, then default --------------------------


def test_saved_settings_fill_flags_not_given():
    cfg.save_settings(C64_LOOK)
    args = parse_args([])
    given = cfg.resolve_args(args)
    assert given == set()
    assert {k: getattr(args, k) for k in C64_LOOK} == C64_LOOK


def test_command_line_flag_beats_a_saved_setting():
    cfg.save_settings({"tiles": "apple2", "music": "sid"})
    args = parse_args(["--tiles", "MCGA"])
    given = cfg.resolve_args(args)
    assert given == {"tiles"}
    assert args.tiles == "mcga"  # the flag wins
    assert args.music == "sid"  # the saved setting
    assert args.dungeon == cfg.defaults()["dungeon"]  # the default


def test_c64_flag_still_sets_its_five_options():
    cfg.save_settings({"tiles": "apple2", "music": "midi", "dungeon": "stone",
                       "vignettes": "ours", "font": "barlow"})
    args = parse_args(["--c64"])
    given = cfg.resolve_args(args)
    assert {k: getattr(args, k) for k in C64_LOOK} == C64_LOOK
    assert given == set(C64_LOOK)
    # One given by name as well keeps its own value.
    args = parse_args(["--c64", "--music", "midi"])
    cfg.resolve_args(args)
    assert args.music == "midi" and args.tiles == "c64"


def test_no_settings_file_means_the_defaults():
    args = parse_args([])
    cfg.resolve_args(args)
    assert {k: getattr(args, k) for k in C64_LOOK} == cfg.defaults()


# --- the Settings screen -------------------------------------------------------


def test_changing_the_tile_set_reloads_the_tiles(pygame_setup, asset_mgr):
    before = pygame.image.tobytes(asset_mgr.tiles["grass"][0], "RGB")
    screen = SettingsScreen(asset_mgr=asset_mgr)
    assert screen.options[0].key == "tiles"
    _key(screen, pygame.K_RIGHT)  # ega -> mcga
    new = asset_mgr.tileset
    assert new != cfg.defaults()["tiles"] and new in cfg.OPTION_BY_KEY["tiles"].choices
    assert pygame.image.tobytes(asset_mgr.tiles["grass"][0], "RGB") != before
    assert cfg.load_settings()["tiles"] == new  # saved for next time
    _key(screen, pygame.K_LEFT)  # and back
    assert asset_mgr.tileset == cfg.defaults()["tiles"]
    assert pygame.image.tobytes(asset_mgr.tiles["grass"][0], "RGB") == before


def test_every_setting_cycles_applies_and_saves(pygame_setup, asset_mgr):
    class Audio:
        soundtrack = "midi"

        def set_soundtrack(self, name):
            self.soundtrack = name

    audio = Audio()
    screen = SettingsScreen(asset_mgr=asset_mgr, audio=audio)
    for i, option in enumerate(screen.options):
        screen.selected_idx = i
        if option.key == "tiles":
            continue
        _key(screen, pygame.K_RETURN)
        assert cfg.load_settings()[option.key] != option.default
    assert audio.soundtrack == "sid"
    assert asset_mgr.dungeon_view == "c64"
    assert asset_mgr.vignettes == "c64"
    assert asset_mgr.ui_font == "c64"


def test_a_change_does_not_save_other_command_line_values(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    sm.cli_settings = {"tiles"}
    asset_mgr.set_tileset("apple2")  # as --tiles apple2 would
    screen = SettingsScreen(asset_mgr=asset_mgr, manager=sm)
    screen.selected_idx = 2  # dungeon view
    _key(screen, pygame.K_RIGHT)
    saved = json.loads(cfg.settings_path().read_text())
    assert saved.get("dungeon") == "c64"
    assert "tiles" not in saved
    asset_mgr.set_tileset(cfg.defaults()["tiles"])


def test_soundtrack_switch_takes_known_names_only(tmp_path):
    from py_exodus.audio import AudioManager

    audio = AudioManager(sound_dir=tmp_path, enabled=False)
    audio.set_soundtrack("sid")
    assert audio.soundtrack == "sid"
    audio.set_soundtrack("nonsense")
    assert audio.soundtrack == "sid"


@pytest.mark.parametrize("size", [(320, 240), (640, 480), (960, 720), (1920, 1440)])
@pytest.mark.parametrize("font", ["barlow", "c64"])
def test_settings_and_menu_render_at_every_size(pygame_setup, asset_mgr, size, font):
    asset_mgr.ui_font = font
    surface = pygame.Surface(size)
    StartScreen(asset_mgr=asset_mgr).render(surface)
    screen = SettingsScreen(asset_mgr=asset_mgr)
    for i in range(len(screen.options)):
        screen.selected_idx = i
        screen.render(surface)
    asset_mgr.ui_font = cfg.defaults()["font"]
