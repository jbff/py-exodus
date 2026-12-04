"""The player's settings: the look and sound options the main menu's
Settings screen changes and the command line can set for one run.

They live in ``settings.json`` beside the saves (``paths.save_dir()``, so
``PY_EXODUS_SAVE_DIR`` moves it too). Precedence at start-up: a flag given
on the command line wins for that run; otherwise the saved setting;
otherwise the default. A missing, unreadable or corrupt file, or an unknown
value in it, falls back to the defaults.

"C64 original" (``c64``, the ``--c64`` flag) stands for its five options
(``C64_VALUES``): while it is on they take the C64 values, except one given
by name on the command line. Their own saved values are kept apart, so
turning it off brings them back. Music and Sound effects (``music_on``,
``sfx_on``) and Save at a death (``death_save``) have no flags.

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


#: What "C64 original" (``--c64``) sets.
C64_VALUES: dict[str, str] = {
    "tiles": "c64", "music": "sid", "dungeon": "c64", "vignettes": "c64", "font": "c64",
}

#: The settings, in the Settings screen's order.
OPTIONS: tuple[Option, ...] = (
    Option("c64", "C64 original", {
        "off": "each look and sound option set on its own",
        "on": "the C64 original's tiles, music, dungeon, pictures and font",
    }, "off"),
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
)
OPTION_BY_KEY: dict[str, Option] = {o.key: o for o in OPTIONS}
_ON_OFF = {"on": "On", "off": "Off"}

#: How the Settings screen names a choice (the key itself when missing).
DISPLAY_NAMES: dict[str, dict[str, str]] = {
    "tiles": {
        "lairware": "LairWare", "apple2": "Apple II", "c64": "C64",
        "ega": "EGA", "mcga": "MCGA", "ultima5": "Ultima V",
    },
    "music": {"midi": "MIDI", "sid": "C64 SID"},
    "dungeon": {"stone": "Stone", "c64": "C64 wireframe"},
    "vignettes": {"ours": "py-exodus", "c64": "C64 scenes"},
    "font": {"barlow": "Barlow", "c64": "C64 8x8"},
    "c64": _ON_OFF,
    "music_on": _ON_OFF,
    "sfx_on": _ON_OFF,
    "death_save": _ON_OFF,
}

#: Descriptions the screen shows that read better than the --list text.
DESCRIPTIONS: dict[str, dict[str, str]] = {
    "tiles": {
        "lairware": "LairWare's Macintosh tiles",
        "apple2": "the Apple II original's tiles",
        "c64": "the C64 original's tiles",
        "ega": "the PC EGA tiles",
        "mcga": "the PC MCGA tiles",
        "ultima5": "the Ultima V-style set",
    },
}


def defaults() -> dict[str, str]:
    """Every setting at its default."""
    return {o.key: o.default for o in OPTIONS}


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
    return {k: v for k in OPTION_BY_KEY if (v := _valid(k, data.get(k))) is not None}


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


def resolve_args(args: Any, saved: dict[str, str] | None = None) -> set[str]:
    """Fill each setting the command line left out (None on ``args``) from
    ``saved`` (default: the settings file). Returns the keys the command
    line gave, which win for this run (``c64`` for ``--c64``, and of its
    five only those also given by name: ``args.named_settings``, which
    ``parse_args`` records). ``args.c64`` ends True when the C64 original
    is on, from the flag or the saved setting."""
    saved = load_settings() if saved is None else saved
    named = getattr(args, "named_settings", None)
    given: set[str] = set()
    c64_on = bool(getattr(args, "c64", False))
    if c64_on:
        given.add("c64")
    else:
        c64_on = saved.get("c64") == "on"
    args.c64 = c64_on
    for option in OPTIONS:
        if option.key == "c64":
            continue
        value = getattr(args, option.key, None)
        by_name = value is not None and (
            named is None or option.key not in C64_VALUES or option.key in named
        )
        if by_name:
            given.add(option.key)
            setattr(args, option.key, value.lower())
        elif c64_on and option.key in C64_VALUES:
            setattr(args, option.key, C64_VALUES[option.key])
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
    # sets it on for --c64).
    values["c64"] = load_saved().get("c64", "off")
    values["death_save"] = load_saved().get("death_save", "on")
    return values


def apply_setting(key: str, value: str, asset_mgr: Any, audio: Any) -> None:
    """Put ``value`` of setting ``key`` into effect now: the tile set is
    reloaded, the music switches soundtrack or goes on or off, the sound
    effects go on or off, and the dungeon view, event pictures and message
    font are used by every screen built from here on (the main menu builds
    a new game's screens). ``c64`` itself changes nothing here: the
    Settings screen applies its five options one by one. Nor does
    ``death_save``: the state machine holds it (``death_save``), which
    main and the Settings screen set."""
    value = _valid(key, value)
    if value is None:
        raise ValueError(f"bad value for setting {key!r}")
    if key in ("c64", "death_save"):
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
