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
    assert labels[-3:] == ["Settings", "Autoplay", "Quit"]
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
    values = {**C64_LOOK, "look": "c64", "music_on": "off", "sfx_on": "off",
              "death_save": "off", "stop_before_exodus": "on", "trace": "on",
              "quest_tracker": "off",
              "autoplay_version": "1.0", "autoplay_mode": "discovery"}
    assert cfg.save_settings(values, path)
    assert cfg.load_settings(path) == values


def test_settings_file_lives_in_the_save_dir(tmp_path):
    assert cfg.settings_path() == tmp_path / "saves" / "settings.json"
    cfg.save_settings({"tiles": "c64"})
    assert (tmp_path / "saves" / "settings.json").is_file()
    assert cfg.load_settings()["tiles"] == "c64"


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
    cfg.save_settings({**C64_LOOK, "look": "custom"})
    args = parse_args([])
    given = cfg.resolve_args(args)
    assert given == set()
    assert {k: getattr(args, k) for k in C64_LOOK} == C64_LOOK


def test_command_line_flag_beats_a_saved_setting():
    cfg.save_settings({"look": "custom", "tiles": "ega", "music": "sid"})
    args = parse_args(["--tiles", "C64"])
    given = cfg.resolve_args(args)
    assert given == {"tiles"}
    assert args.tiles == "c64"  # the flag wins
    assert args.music == "sid"  # the saved setting
    assert args.dungeon == cfg.defaults()["dungeon"]  # the default


def test_c64_flag_still_sets_its_five_options():
    cfg.save_settings({"look": "custom", "tiles": "ega", "music": "midi", "dungeon": "stone",
                       "vignettes": "ours", "font": "barlow"})
    args = parse_args(["--c64"])
    given = cfg.resolve_args(args)
    assert {k: getattr(args, k) for k in C64_LOOK} == C64_LOOK
    assert given == {"look"}  # the preset, marked as given on the command line
    assert args.look == "c64" and args.c64 is True
    # One given by name as well keeps its own value.
    args = parse_args(["--c64", "--music", "midi"])
    cfg.resolve_args(args)
    assert args.music == "midi" and args.tiles == "c64"


def test_no_settings_file_means_the_defaults():
    args = parse_args([])
    cfg.resolve_args(args)
    assert {k: getattr(args, k) for k in C64_LOOK} == {k: cfg.defaults()[k] for k in C64_LOOK}
    assert (args.c64, args.music_on, args.sfx_on) == (False, "on", "on")
    assert args.look == "pyexodus"


def test_look_flag_picks_a_preset_and_a_named_flag_still_wins():
    cfg.save_settings({"look": "c64", "tiles": "c64", "font": "c64"})
    args = parse_args(["--look", "pyexodus"])
    assert cfg.resolve_args(args) == {"look"}
    assert {k: getattr(args, k) for k in C64_LOOK} == cfg.PYEXODUS_VALUES
    args = parse_args(["--look", "pyexodus", "--music", "sid"])
    assert cfg.resolve_args(args) == {"look", "music"}
    assert args.music == "sid" and args.tiles == "ega"
    # Custom: each option's own saved value.
    args = parse_args(["--look", "custom"])
    cfg.resolve_args(args)
    assert (args.tiles, args.font, args.music) == ("c64", "c64", "midi")


def test_settings_file_from_before_the_look_preset():
    """"C64 original" on reads as the C64 look; off, or any of the five
    set on its own, as Custom (the values the player chose stay)."""
    path = cfg.settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"c64": "on", "tiles": "ega"}))
    assert cfg.load_settings()["look"] == "c64"
    path.write_text(json.dumps({"c64": "off", "tiles": "c64"}))
    assert cfg.load_settings()["look"] == "custom"
    path.write_text(json.dumps({"font": "c64"}))
    assert cfg.load_settings()["look"] == "custom"
    path.write_text(json.dumps({"music_on": "off"}))
    assert cfg.load_settings()["look"] == "pyexodus"
    # A tile set that is gone falls back to the default.
    path.write_text(json.dumps({"c64": "off", "tiles": "apple2"}))
    assert cfg.load_settings()["tiles"] == "ega"


# --- the Settings screen -------------------------------------------------------


def test_changing_the_tile_set_reloads_the_tiles(pygame_setup, asset_mgr):
    before = pygame.image.tobytes(asset_mgr.tiles["grass"][0], "RGB")
    screen = SettingsScreen(asset_mgr=asset_mgr)
    assert screen.options[0].key == "look"
    screen.set_value("look", "custom")
    _key(screen, pygame.K_DOWN)
    assert screen.options[screen.selected_idx].key == "tiles"
    _key(screen, pygame.K_RIGHT)  # ega -> c64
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
        music_on = True
        sfx_on = True

        def set_soundtrack(self, name):
            self.soundtrack = name

    audio = Audio()
    screen = SettingsScreen(asset_mgr=asset_mgr, audio=audio)
    screen.set_value("look", "custom")
    for i, option in enumerate(screen.options):
        screen.selected_idx = i
        if option.key in ("tiles", "look"):
            continue
        _key(screen, pygame.K_RETURN)
        assert cfg.load_settings()[option.key] != option.default
    assert audio.soundtrack == "sid"
    assert asset_mgr.dungeon_view == "c64"
    assert asset_mgr.vignettes == "c64"
    assert asset_mgr.ui_font == "c64"
    assert audio.music_on is False and audio.sfx_on is False


def test_a_change_does_not_save_other_command_line_values(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    sm.cli_settings = {"tiles"}
    asset_mgr.set_tileset("c64")  # as --tiles c64 would
    screen = SettingsScreen(asset_mgr=asset_mgr, manager=sm)
    screen.set_value("look", "custom")
    screen.selected_idx = [o.key for o in screen.options].index("dungeon")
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


# --- Look and sound: C64 original, py-exodus, Custom ------------------------------------------------------------


class _Audio:
    """The audio's settings face: the soundtrack and Music / Sound effects."""

    def __init__(self):
        self.soundtrack = "midi"
        self.music_on = True
        self.sfx_on = True

    def set_soundtrack(self, name):
        self.soundtrack = name


def _row(screen, key):
    return [o.key for o in screen.options].index(key)


def _look(screen):
    return {k: screen.values[k] for k in C64_LOOK}


def _restore(asset_mgr):
    asset_mgr.set_tileset(cfg.defaults()["tiles"])
    asset_mgr.dungeon_view = cfg.defaults()["dungeon"]
    asset_mgr.vignettes = cfg.defaults()["vignettes"]
    asset_mgr.ui_font = cfg.defaults()["font"]


def test_look_is_the_top_row_and_pyexodus_by_default(pygame_setup, asset_mgr):
    screen = SettingsScreen(asset_mgr=asset_mgr, audio=_Audio())
    assert screen.options[0].key == "look"
    assert screen.options[0].label == "Look and sound"
    assert list(screen.options[0].choices) == ["c64", "pyexodus", "custom"]
    assert screen.values["look"] == "pyexodus"
    assert all(screen.locked(k) for k in C64_LOOK)
    assert _look(screen) == cfg.PYEXODUS_VALUES


def test_look_presets_set_and_grey_the_five_and_custom_restores(pygame_setup, asset_mgr):
    audio = _Audio()
    screen = SettingsScreen(asset_mgr=asset_mgr, audio=audio)
    # Own values first, under Custom: C64 tiles and the C64 font, saved.
    screen.set_value("look", "custom")
    assert not any(screen.locked(k) for k in C64_LOOK)
    screen.set_value("tiles", "c64")
    screen.set_value("font", "c64")
    own = _look(screen)

    screen.selected_idx = 0
    _key(screen, pygame.K_RETURN)  # custom -> C64 original
    assert screen.values["look"] == "c64"
    assert _look(screen) == C64_LOOK
    assert asset_mgr.tileset == "c64" and audio.soundtrack == "sid"
    assert (asset_mgr.dungeon_view, asset_mgr.vignettes, asset_mgr.ui_font) == ("c64",) * 3
    assert all(screen.locked(k) for k in C64_LOOK)
    assert not screen.locked("music_on") and not screen.locked("look")
    saved = cfg.load_saved()
    assert saved["look"] == "c64"
    assert saved["tiles"] == "c64" and saved["font"] == "c64"

    # Greyed rows: Up/Down pass them by, and they can't be changed.
    _key(screen, pygame.K_DOWN)
    assert screen.options[screen.selected_idx].key == "music_on"
    _key(screen, pygame.K_UP)
    assert screen.selected_idx == 0
    screen.selected_idx = _row(screen, "tiles")
    _key(screen, pygame.K_RIGHT)
    assert screen.values["tiles"] == "c64" and asset_mgr.tileset == "c64"

    # py-exodus: the modern five, greyed too; the own values still saved.
    screen.selected_idx = 0
    _key(screen, pygame.K_RETURN)
    assert screen.values["look"] == "pyexodus"
    assert _look(screen) == cfg.PYEXODUS_VALUES
    assert asset_mgr.tileset == "ega" and audio.soundtrack == "midi"
    assert asset_mgr.ui_font == "barlow"
    assert all(screen.locked(k) for k in C64_LOOK)
    assert cfg.load_saved()["font"] == "c64"

    # Custom: the values they had come back, and the rows are free.
    _key(screen, pygame.K_RETURN)
    assert screen.values["look"] == "custom"
    assert _look(screen) == own
    assert asset_mgr.tileset == "c64" and audio.soundtrack == "midi"
    assert asset_mgr.ui_font == "c64" and asset_mgr.dungeon_view == "stone"
    assert not any(screen.locked(k) for k in C64_LOOK)
    assert cfg.load_saved()["look"] == "custom"
    _restore(asset_mgr)


def test_c64_greyed_rows_render_grey(pygame_setup, asset_mgr):
    """The locked rows' labels are drawn in dark grey."""
    from py_exodus.screens import settings_screen as mod

    seen = []
    real = mod.get_hud_font

    def spy(*a, **k):
        font = real(*a, **k)

        class F:
            def __getattr__(self, n):
                return getattr(font, n)

            def render(self, text, aa, colour, *rest):
                seen.append((text, tuple(colour)))
                return font.render(text, aa, colour, *rest)

        return F()

    screen = SettingsScreen(asset_mgr=asset_mgr, audio=_Audio())
    screen.set_value("look", "c64")
    import unittest.mock as um

    with um.patch.object(mod, "get_hud_font", spy):
        screen.render(pygame.Surface((960, 720)))
    colours = dict(seen)
    for key in C64_LOOK:
        assert colours[cfg.OPTION_BY_KEY[key].label] == mod.EGA_DARK_GRAY
    assert colours["Music"] != mod.EGA_DARK_GRAY
    screen.set_value("look", "pyexodus")
    _restore(asset_mgr)


def test_saved_c64_on_gives_the_c64_look_at_start_and_own_values_kept():
    cfg.save_settings({"look": "c64", "tiles": "ega"})
    args = parse_args([])
    given = cfg.resolve_args(args)
    assert given == set()
    assert args.c64 is True
    assert {k: getattr(args, k) for k in C64_LOOK} == C64_LOOK
    # A flag given by name still wins over it.
    args = parse_args(["--font", "barlow"])
    assert cfg.resolve_args(args) == {"font"}
    assert args.font == "barlow" and args.tiles == "c64"
    cfg.save_settings({"look": "custom", "tiles": "c64"})
    args = parse_args([])
    cfg.resolve_args(args)
    assert args.c64 is False and args.tiles == "c64"


def test_c64_flag_shows_the_toggle_on_with_the_command_line_mark(pygame_setup, asset_mgr):
    from py_exodus.screens import settings_screen as mod

    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    args = parse_args(["--c64"])
    sm.cli_settings = cfg.resolve_args(args)
    sm.cli_look = args.look
    for key, value in C64_LOOK.items():
        cfg.apply_setting(key, value, asset_mgr, None)
    screen = SettingsScreen(asset_mgr=asset_mgr, manager=sm)
    assert screen.values["look"] == "c64"
    assert all(screen.locked(k) for k in C64_LOOK)
    seen = []
    real = mod.get_hud_font

    def spy(*a, **k):
        font = real(*a, **k)

        class F:
            def __getattr__(self, n):
                return getattr(font, n)

            def render(self, text, *rest):
                seen.append(text)
                return font.render(text, *rest)

        return F()

    import unittest.mock as um

    with um.patch.object(mod, "get_hud_font", spy):
        screen.render(pygame.Surface((960, 720)))
    assert any(t.startswith("<  C64 original *") for t in seen)
    # Another look puts its values in (here the defaults); the mark goes.
    screen.selected_idx = 0
    _key(screen, pygame.K_RETURN)
    assert screen.values["look"] == "pyexodus" and "look" not in screen.cli_keys
    assert _look(screen) == {k: cfg.defaults()[k] for k in C64_LOOK}
    assert asset_mgr.tileset == cfg.defaults()["tiles"]
    _restore(asset_mgr)


# --- Music and Sound effects ---------------------------------------------------


def test_music_and_sfx_rows_switch_the_audio_and_are_saved(pygame_setup, asset_mgr):
    audio = _Audio()
    screen = SettingsScreen(asset_mgr=asset_mgr, audio=audio)
    assert screen.values["music_on"] == "on" and screen.values["sfx_on"] == "on"
    screen.selected_idx = _row(screen, "music_on")
    _key(screen, pygame.K_RETURN)
    assert audio.music_on is False
    screen.selected_idx = _row(screen, "sfx_on")
    _key(screen, pygame.K_RETURN)
    assert audio.sfx_on is False
    assert cfg.load_saved()["music_on"] == "off"
    assert cfg.load_saved()["sfx_on"] == "off"
    args = parse_args([])
    cfg.resolve_args(args)
    assert (args.music_on, args.sfx_on) == ("off", "off")


def test_game_app_starts_with_the_saved_music_and_sfx(pygame_setup):
    from py_exodus.__main__ import GameApp

    app = GameApp(headless=True, sound_enabled=False, music_on=False, sfx_on=False)
    assert app.audio.music_on is False and app.audio.sfx_on is False
    app = GameApp(headless=True, sound_enabled=False)
    assert app.audio.music_on is True and app.audio.sfx_on is True


# --- the title screen's spacing ------------------------------------------------


@pytest.mark.parametrize("size", [(640, 480), (960, 720), (1920, 1440)])
@pytest.mark.parametrize("game_over", [False, True])
def test_title_screen_blocks_never_overlap(pygame_setup, asset_mgr, size, game_over):
    """Logo, tagline, menu and footer, top to bottom, with room between:
    the tagline clear of the logo, the menu well clear of the tagline and
    the footer, and the menu in the middle of the room between them."""
    w, h = size
    k = w / 960
    screen = StartScreen(asset_mgr=asset_mgr, game_over=game_over)
    screen.render(pygame.Surface(size))
    lay = screen.layout
    logo, tag, menu, foot = lay["logo"], lay["tagline"], lay["menu"], lay["footer"]
    for top, bottom in lay.values():
        assert 0 <= top < bottom <= h
    assert tag[0] - logo[1] >= round(18 * k)  # the tagline sits below the logo
    above, below = menu[0] - tag[1], foot[0] - menu[1]
    assert above >= round(StartScreen.MENU_MIN_GAP * k)
    assert below >= round(StartScreen.MENU_MIN_GAP * k)
    assert abs(above - below) <= max(2, round(2 * k))  # balanced
    if not game_over:
        assert above >= round(36 * k)  # clear breathing room at every size


def test_main_menu_marks_the_choice_with_a_bar_not_an_arrow(pygame_setup, asset_mgr):
    """User 2026-12-03: the chosen item is green on a dark green bar; no ">"."""
    surface = pygame.Surface((960, 720))
    screen = StartScreen(asset_mgr=asset_mgr)
    screen.selected_idx = 4
    screen.render(surface)
    colour = pygame.Color(*StartScreen.MENU_BAR_COLOUR)
    px = pygame.PixelArray(surface)
    hits = [(x, y) for y in range(0, 720, 2) for x in range(0, 960, 4)
            if surface.unmap_rgb(px[x, y]) == colour]
    del px
    assert hits
    xs = [x for x, _ in hits]
    # One bar, centred on the window.
    assert abs((min(xs) + max(xs)) / 2 - 480) <= 4


# --- Save at a death (user ruling 2026-12-04) ------------------------------------


def test_save_at_a_death_defaults_on_and_is_kept(tmp_path):
    assert cfg.defaults()["death_save"] == "on"
    assert cfg.OPTION_BY_KEY["death_save"].label == "Save at a death"
    assert "death_save" not in cfg.C64_VALUES
    assert StateMachine().death_save is True
    path = tmp_path / "settings.json"
    cfg.save_settings({"death_save": "off"}, path)
    assert cfg.load_settings(path)["death_save"] == "off"
    cfg.save_settings({"death_save": "off"})
    args = parse_args([])
    assert cfg.resolve_args(args) == set()
    assert args.death_save == "off"


def test_save_at_a_death_row_sets_the_game_and_saves(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr)
    screen = SettingsScreen(asset_mgr=asset_mgr, manager=sm)
    assert screen.values["death_save"] == "on"
    screen.selected_idx = [o.key for o in screen.options].index("death_save")
    _key(screen, pygame.K_RETURN)
    assert sm.death_save is False
    assert cfg.load_settings()["death_save"] == "off"
    # Not one of the look's rows: it stays free with C64 original on.
    screen.set_value("look", "c64")
    assert not screen.locked("death_save")
    _key(screen, pygame.K_RETURN)
    assert sm.death_save is True and cfg.load_settings()["death_save"] == "on"
