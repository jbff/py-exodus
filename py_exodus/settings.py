"""The player's settings: the look and sound options the main menu's
Settings screen changes and the command line can set for one run.

They live in ``settings.json`` beside the saves (``paths.save_dir()``, so
``PY_EXODUS_SAVE_DIR`` moves it too). Precedence at start-up: a flag given
on the command line wins for that run; otherwise the saved setting;
otherwise the default. A missing, unreadable or corrupt file, or an unknown
value in it, falls back to the defaults.

"Look and sound" (``look``, the ``--look`` flag; ``--c64`` is short for
``--look c64``) is a preset over five options (``LOOK_KEYS``): ``c64`` sets
them to the C64 original's values and ``pyexodus`` to py-exodus's own
(``LOOK_VALUES``), except one given by name on the command line;
``custom`` leaves each to its own setting. Their own saved values are kept
apart, so choosing Custom brings them back. A settings file from before
the preset (``c64`` on or off) reads as C64 or Custom. Music and Sound
effects (``music_on``, ``sfx_on``) and Save at a death (``death_save``)
have no flags.

Only ``__main__.main`` reads the file: batches and tests that build a
``GameApp`` themselves never see the player's settings.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from py_exodus.assets import (
    DEFAULT_DUNGEON_VIEW,
    DEFAULT_TILESET,
    DEFAULT_UI_FONT,
    DEFAULT_VIGNETTES,
    DUNGEON_VIEWS,
    LAIRWARE_TILESETS,
    UI_FONTS,
    VIGNETTE_SETS,
)
from py_exodus.audio import DEFAULT_SOUNDTRACK, SOUNDTRACKS

SETTINGS_FILE = "settings.json"


@dataclass(frozen=True)
class Option:
    """One setting: its key (the command-line flag's name), the label the
    Settings screen shows, its choices (name -> description) and default."""

    key: str
    label: str
    choices: dict[str, str]
    default: str


#: What the "C64 original" look (``--c64``) sets.
C64_VALUES: dict[str, str] = {
    "tiles": "c64", "music": "sid", "dungeon": "c64", "vignettes": "c64", "font": "c64",
}
#: What the "py-exodus" look sets: the modern replacements (the defaults).
PYEXODUS_VALUES: dict[str, str] = {
    "tiles": DEFAULT_TILESET, "music": DEFAULT_SOUNDTRACK, "dungeon": DEFAULT_DUNGEON_VIEW,
    "vignettes": DEFAULT_VIGNETTES, "font": DEFAULT_UI_FONT,
}
#: The look presets (user 2026-12-07); "custom" sets nothing.
LOOK_VALUES: dict[str, dict[str, str]] = {"c64": C64_VALUES, "pyexodus": PYEXODUS_VALUES}
#: The five options a look preset holds.
LOOK_KEYS: tuple[str, ...] = tuple(C64_VALUES)

#: The settings, in the Settings screen's order.
OPTIONS: tuple[Option, ...] = (
    Option("look", "Look and sound", {
        "c64": "the C64 original's tiles, music, dungeon, pictures and font",
        "pyexodus": "the modern look: py-exodus's tiles, music, dungeon, pictures and font",
        "custom": "each look and sound option set on its own",
    }, "pyexodus"),
    Option("tiles", "Tile set", LAIRWARE_TILESETS, DEFAULT_TILESET),
    Option("music", "Soundtrack", SOUNDTRACKS, DEFAULT_SOUNDTRACK),
    Option("dungeon", "Dungeon view", DUNGEON_VIEWS, DEFAULT_DUNGEON_VIEW),
    Option("vignettes", "Event pictures", VIGNETTE_SETS, DEFAULT_VIGNETTES),
    Option("font", "Message font", UI_FONTS, DEFAULT_UI_FONT),
    Option("music_on", "Music", {
        "on": "the music plays", "off": "no music",
    }, "on"),
    Option("sfx_on", "Sound effects", {
        "on": "the sound effects play", "off": "no sound effects",
    }, "on"),
    # User ruling 2026-12-04: the C64 saves when a member dies; off is the
    # old escape of popping the disk out (a wipe is the last death).
    Option("death_save", "Save at a death", {
        "on": "a death or a wipe saves the game, as on the C64",
        "off": "a death or a wipe leaves the last save as it was",
    }, "on"),
    # User 2026-12-20: off for a first game, where its names give the quest away.
    Option("quest_tracker", "Quest Tracker (F6)", {
        "on": "while you play: the Marks, Cards and Exotics, held or not, under the map (autoplay picks its own panel)",
        "off": "while you play: the last clues you heard instead; Ztats shows only what you hold (autoplay picks its own panel)",
    }, "on"),
    # User 2026-12-15: a general setting, not an autoplay one.
    Option("trace", "Record Game Trace", {
        "off": "nothing is recorded",
        "on": "every game is recorded, your keys and autoplay's, in the traces folder beside your saves",
    }, "off"),
)
#: Autoplay settings shown in the main menu's Autoplay screen
#: (user 2026-12-09: every command-line flag has its place in the menus).
#: The raid mode went the same day; a settings file that still names it is
#: read without it.
AUTOPLAY_OPTIONS: tuple[Option, ...] = (
    Option("autoplay_version", "Autoplay Version", {
        "2.0": "the new autoplay, written from scratch; a game keeps the one that first plays it",
        "1.0": "the autoplay of py-exodus 1.0; a game keeps the one that first plays it",
    }, "2.0"),
    Option("stop_before_exodus", "Stop Before Castle of Death", {
        "off": "autoplay plays the game to the end",
        "on": "autoplay stops at the castle's gate: the final fight is yours (F9 goes on)",
    }, "off"),
    Option("autoplay_mode", "Autoplay Mode", {
        "walkthrough": "autoplay knows the whole game and goes the shortest way",
        "discovery": "autoplay knows only the map and the Book of Lore, and acts on what it is told",
    }, "walkthrough"),
)
ALL_OPTIONS: tuple[Option, ...] = OPTIONS + AUTOPLAY_OPTIONS
OPTION_BY_KEY: dict[str, Option] = {o.key: o for o in ALL_OPTIONS}
_ON_OFF = {"on": "On", "off": "Off"}

#: How the Settings screen names a choice (the key itself when missing).
DISPLAY_NAMES: dict[str, dict[str, str]] = {
    "tiles": {"c64": "C64", "ega": "EGA"},
    "music": {"midi": "MIDI", "sid": "C64 SID"},
    "dungeon": {"stone": "Stone", "c64": "C64 wireframe"},
    "vignettes": {"ours": "py-exodus", "c64": "C64 scenes"},
    "font": {"barlow": "Barlow", "c64": "C64 8x8"},
    "look": {"c64": "C64 original", "pyexodus": "py-exodus", "custom": "Custom"},
    "music_on": _ON_OFF,
    "sfx_on": _ON_OFF,
    "death_save": _ON_OFF,
    "quest_tracker": _ON_OFF,
    "stop_before_exodus": _ON_OFF,
    "trace": _ON_OFF,
    "autoplay_version": {"2.0": "Autoplay 2.0", "1.0": "Autoplay 1.0"},
    "autoplay_mode": {"walkthrough": "Walkthrough", "discovery": "Discovery"},
}

#: Descriptions the screen shows that read better than the --list text.
DESCRIPTIONS: dict[str, dict[str, str]] = {
    "tiles": {
        "c64": "the C64 original's tiles",
        "ega": "the PC EGA tiles",
    },
}


def defaults() -> dict[str, str]:
    """Every setting at its default."""
    return {o.key: o.default for o in ALL_OPTIONS}


def display_name(key: str, value: str) -> str:
    """How the Settings screen names ``value`` of setting ``key``."""
    return DISPLAY_NAMES.get(key, {}).get(value, value)


def description(key: str, value: str) -> str:
    """One line about ``value`` of setting ``key``."""
    own = DESCRIPTIONS.get(key, {}).get(value)
    if own is not None:
        return own
    return OPTION_BY_KEY[key].choices.get(value, "")


def settings_path() -> Path:
    """``settings.json`` in the save folder (follows PY_EXODUS_SAVE_DIR)."""
    from py_exodus.paths import save_dir

    return save_dir() / SETTINGS_FILE


def _valid(key: str, value: Any) -> str | None:
    """``value`` lower-cased when it is one of ``key``'s choices, else None."""
    if not isinstance(value, str):
        return None
    value = value.lower()
    return value if value in OPTION_BY_KEY[key].choices else None


def load_saved(path: Path | None = None) -> dict[str, str]:
    """Only the settings the file holds with a good value (a missing,
    unreadable or corrupt file holds none)."""
    path = settings_path() if path is None else Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    values = {k: v for k in OPTION_BY_KEY if (v := _valid(k, data.get(k))) is not None}
    # A file from before the look preset: "C64 original" on is the C64
    # look; off, or any of the five set on its own, is Custom.
    if "look" not in values:
        if data.get("c64") == "on":
            values["look"] = "c64"
        elif "c64" in data or any(k in data for k in LOOK_KEYS):
            values["look"] = "custom"
    return values


def load_settings(path: Path | None = None) -> dict[str, str]:
    """The saved settings, every key present: a missing, unreadable or
    corrupt file, or a bad value, gives the default for that setting."""
    values = defaults()
    values.update(load_saved(path))
    return values


def save_settings(values: dict[str, str], path: Path | None = None) -> bool:
    """Write ``values`` (known keys with valid values only). False when the
    file could not be written; the game goes on with the change all the same."""
    path = settings_path() if path is None else Path(path)
    clean = {k: v for k in OPTION_BY_KEY if (v := _valid(k, values.get(k))) is not None}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError:
        return False
    return True


def keep_setting(key: str, value: str, manager: Any) -> None:
    """Save one setting a screen changed: with what was saved, no defaults
    pinned. It is the player's now, no longer the command line's."""
    saved = load_saved()
    saved[key] = value
    save_settings(saved)
    cli = getattr(manager, "cli_settings", None)
    if isinstance(cli, set):
        cli.discard(key)


def resolve_args(args: Any, saved: dict[str, str] | None = None) -> set[str]:
    """Fill each setting the command line left out (None on ``args``) from
    ``saved`` (default: the settings file). Returns the keys the command
    line gave, which win for this run (``look`` for ``--look`` or ``--c64``,
    and of a preset's five only those also given by name:
    ``args.named_settings``, which ``parse_args`` records). ``args.look``
    ends as the look in effect, from the flag or the saved setting, and
    ``args.c64`` True when that is the C64 original."""
    saved = load_settings() if saved is None else saved
    named = getattr(args, "named_settings", None)
    given: set[str] = set()
    look = getattr(args, "look", None)
    if look is None and getattr(args, "c64", False):
        look = "c64"
    if look is not None:
        look = look.lower()
        given.add("look")
    else:
        look = saved.get("look", OPTION_BY_KEY["look"].default)
    args.look = look
    args.c64 = look == "c64"
    preset = LOOK_VALUES.get(look, {})
    for option in ALL_OPTIONS:
        if option.key == "look":
            continue
        value = getattr(args, option.key, None)
        by_name = value is not None and (
            named is None or option.key not in LOOK_KEYS or option.key in named
        )
        if by_name:
            given.add(option.key)
            setattr(args, option.key, value.lower())
        elif option.key in preset:
            setattr(args, option.key, preset[option.key])
        else:
            setattr(args, option.key, saved.get(option.key, option.default))
    return given


def current_values(asset_mgr: Any, audio: Any) -> dict[str, str]:
    """The settings in effect now, read from the asset manager and audio."""
    values = defaults()
    if asset_mgr is not None:
        values["tiles"] = (getattr(asset_mgr, "tileset", None) or DEFAULT_TILESET).lower()
        values["dungeon"] = getattr(asset_mgr, "dungeon_view", DEFAULT_DUNGEON_VIEW)
        values["vignettes"] = getattr(asset_mgr, "vignettes", DEFAULT_VIGNETTES)
        values["font"] = getattr(asset_mgr, "ui_font", DEFAULT_UI_FONT)
    if audio is not None:
        values["music"] = getattr(audio, "soundtrack", DEFAULT_SOUNDTRACK)
        values["music_on"] = "on" if getattr(audio, "music_on", True) else "off"
        values["sfx_on"] = "on" if getattr(audio, "sfx_on", True) else "off"
    # Not held by the assets or the audio: as saved (the Settings screen
    # shows the command line's look for --look and --c64).
    saved = load_saved()
    values["look"] = saved.get("look", OPTION_BY_KEY["look"].default)
    values["death_save"] = saved.get("death_save", "on")
    for key in ("stop_before_exodus", "trace", "quest_tracker"):
        values[key] = saved.get(key, OPTION_BY_KEY[key].default)
    return values


def apply_setting(key: str, value: str, asset_mgr: Any, audio: Any) -> None:
    """Put ``value`` of setting ``key`` into effect now: the tile set is
    reloaded, the music switches soundtrack or goes on or off, the sound
    effects go on or off, and the dungeon view, event pictures and message
    font are used by every screen built from here on (the main menu builds
    a new game's screens). ``look`` itself changes nothing here: the
    Settings screen applies its five options one by one. Nor does
    ``death_save``, ``quest_tracker`` or ``autoplay_version``: the state
    machine holds them, which main and the menus' screens set."""
    value = _valid(key, value)
    if value is None:
        raise ValueError(f"bad value for setting {key!r}")
    if key in ("look", "death_save", "stop_before_exodus", "trace", "quest_tracker", "autoplay_version"):
        return
    if key in ("music_on", "sfx_on"):
        if audio is not None:
            fn = getattr(audio, f"set_{key}", None)
            if callable(fn):
                fn(value == "on")
            else:
                setattr(audio, key, value == "on")
        return
    if key == "music":
        if audio is not None:
            fn = getattr(audio, "set_soundtrack", None)
            if callable(fn):
                fn(value)
            else:
                audio.soundtrack = value
        return
    if asset_mgr is None:
        return
    if key == "tiles":
        asset_mgr.set_tileset(value)
    elif key == "dungeon":
        asset_mgr.dungeon_view = value
    elif key == "vignettes":
        asset_mgr.vignettes = value
    elif key == "font":
        asset_mgr.ui_font = value
