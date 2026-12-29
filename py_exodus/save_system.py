"""JSON save system for Ultima III party, roster, and overworld state.

Save integrity envelope (Task 27 / D2):

    USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): save integrity envelope
    (GBC SRAM checksum pattern; ult3.c:1743-1757, menucmd2.c:1137-1139).

Every party or roster save this module writes is a
``{"magic": "U3PY", "checksum": int, "payload": ...}`` document, where
``payload`` is the party dict (or roster list) and ``checksum`` is
``zlib.crc32(json.dumps(payload, sort_keys=True, indent=None).encode())``.
Anything else, or a checksum that doesn't match, raises
:class:`SaveChecksumError` (message includes the file path).

The checksum is computed at SAVE time only. The GBC original recomputes it
at every state mutation because its battery-backed SRAM is mutable in place
between saves (menucmd2.c:1137-1139 re-verifies on load against a value
ult3.c:1743-1757 keeps current through play); Python's JSON saves are
written as a whole file in one operation, so nothing mutates an enveloped
save behind the checksum's back between writes — verifying at load time
against the save-time value is sufficient (ledger ruling).
"""
from __future__ import annotations

import json
import os
import zlib
from pathlib import Path
from typing import Any

from py_exodus.entities.character import Character
from py_exodus.entities.party import Party

SAVE_MAGIC = "U3PY"


class SaveChecksumError(Exception):
    """Raised when a file is no save, or its checksum does not match its payload.

    The message includes the save file's path."""


def _save_checksum(payload: Any) -> int:
    """CRC32 over the canonical JSON encoding of ``payload``."""
    return zlib.crc32(json.dumps(payload, sort_keys=True, indent=None).encode())


def _wrap_save(payload: Any) -> dict[str, Any]:
    """Envelope ``payload`` (party dict or roster list) for writing."""
    return {"magic": SAVE_MAGIC, "checksum": _save_checksum(payload), "payload": payload}


def _unwrap_save(raw: Any, path: str | Path) -> Any:
    """Return the payload of a save, raising :class:`SaveChecksumError`
    (with the path in the message) when there is none or the checksum does
    not match it."""
    if not isinstance(raw, dict) or raw.get("magic") != SAVE_MAGIC or "payload" not in raw:
        raise SaveChecksumError(f"Not a py-exodus save: {path}")
    expected = _save_checksum(raw["payload"])
    if raw.get("checksum") != expected:
        raise SaveChecksumError(
            f"Save checksum mismatch in {path}: "
            f"stored {raw.get('checksum')!r}, computed {expected}"
        )
    return raw["payload"]


def _write_json(path: Path, document: Any) -> None:
    """Write a save whole or not at all: the document goes to a file beside
    the save, which then takes its place. A crash or a full disk part-way
    leaves the old save as it was (writing in place cut it short, and a
    save cut short does not load)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(document, f, indent=2)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def set_aside(path: Path) -> Path:
    """Move a save that could not be read out of the way of the next one,
    under a free name (party.unreadable.json, party.unreadable2.json...),
    which is returned. ``OSError`` when it can't be moved: it is still in
    its place then, and must not be written over."""
    aside = path.with_name(f"{path.stem}.unreadable.json")
    n = 2
    while aside.exists():
        aside = path.with_name(f"{path.stem}.unreadable{n}.json")
        n += 1
    path.rename(aside)
    return aside


def autosave_allowed(manager: Any) -> bool:
    """Whether LairWare's classic AutoSave may write the save now.

    LW's classic preferences set U3PrefAutoSave (PrefsDialog.m:111), so the
    game saves on entering a town, castle or dungeon, on the whirlpool trip
    into Ambrosia, at each death and at a wipe (user ruling 2026-11-25; the
    leave-time saves dropped by user ruling 2026-12-04). Only the player's
    own game does:
    the state machine's ``autosave_enabled`` is set by a windowed GameApp
    alone, so headless batches and tests never touch the save, and live
    autoplay (``autoplay_enabled``) leaves it alone too.
    """
    return (
        manager is not None
        and bool(getattr(manager, "autosave_enabled", False))
        and not bool(getattr(manager, "autoplay_enabled", False))
    )


def sync_roster(party: Any, path: str | Path | None = None) -> None:
    """LairWare PutRoster with PutParty (UltimaMisc.c:709-755): write each
    party member into its own roster record (``roster_slot``), as dispersing
    the party does, so the roster never holds a stale copy (a wiped party
    lies dead there too). Members without a slot are left out; nothing is written when no member has one."""
    if path is None:
        from py_exodus.paths import roster_save_path

        path = roster_save_path()
    members = [
        getattr(m, "character", m)
        for m in getattr(party, "members", ())
        if getattr(getattr(m, "character", m), "roster_slot", 0)
    ]
    if not members:
        return
    p = Path(path)
    try:
        roster = SaveSystem.load_roster(p) if p.exists() else []
    except Exception:
        # A roster that cannot be read is left as it is (the roster screen
        # sets it aside and says so): the party's own save, written just
        # before, did not fail, and Q must not say it did.
        from py_exodus.errors import report

        report(f"the roster {p} could not be read; it is left as it is:")
        return
    for char in members:
        idx = next(
            (i for i, r in enumerate(roster) if getattr(r, "roster_slot", 0) == char.roster_slot),
            None,
        )
        if idx is None:
            roster.append(char)
        else:
            roster[idx] = char
    SaveSystem.save_roster(roster, p)


class SaveSystem:
    """Manages serialization of party, character roster, and dynamic overworld deltas."""

    @classmethod
    def save_game(
        cls,
        party: Party,
        path: str | Path,
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Save active party state and dynamic overworld delta to human-readable JSON.

        ``extra`` carries screen-side location context stored alongside the
        party record. Unknown keys are ignored by
        ``Party.from_dict``.
        """
        data = party.to_dict()
        if extra:
            data.update(extra)
        cls.save_data(data, path)

    @classmethod
    def save_data(cls, payload: Any, path: str | Path) -> None:
        """Write a save's contents (a party's record or a list of
        characters) with the checksum that goes with them."""
        _write_json(Path(path), _wrap_save(payload))

    @classmethod
    def load_game(cls, path: str | Path) -> Party:
        """Load the party from a save (see the module docstring)."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Save file not found: {path}")

        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)

        return Party.from_dict(_unwrap_save(raw, p))

    @classmethod
    def load_game_data(cls, path: str | Path) -> dict[str, Any]:
        """Load the save record: the party dict plus any screen-side
        ``extra`` context (DungeonScreen's dungeon block, OverworldScreen's
        ``overworld`` block), out of its envelope. Callers that need
        the extras (Journey Onward's world-state restore) build the party
        themselves via ``Party.from_dict``.
        """
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Save file not found: {path}")

        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)

        data = _unwrap_save(raw, p)
        if not isinstance(data, dict):
            raise SaveChecksumError(f"Party save is not a record: {path}")
        return data

    @classmethod
    def save_roster(cls, roster: list[Character], path: str | Path) -> None:
        """Save a list of roster characters to JSON (enveloped; see module docstring)."""
        data = [char.to_dict() for char in roster]
        _write_json(Path(path), _wrap_save(data))

    @classmethod
    def load_roster(cls, path: str | Path) -> list[Character]:
        """Load a roster's characters (see the module docstring)."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Roster file not found: {path}")

        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)

        data = _unwrap_save(raw, p)
        if not isinstance(data, list):
            raise SaveChecksumError(f"Roster save is not a list of characters: {path}")
        return [Character.from_dict(cd) for cd in data]
