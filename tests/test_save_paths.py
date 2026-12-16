"""Saves live in the per-user data folder (2026-11-26), so a packaged app or
a read-only install folder can still save. Tests pin it to ./saves."""
import sys
from pathlib import Path

from py_exodus import paths


def test_tests_never_touch_the_players_folder(tmp_path):
    assert paths.save_dir() == tmp_path / "saves"


def test_per_user_folder_by_system(monkeypatch, tmp_path):
    monkeypatch.delenv(paths.SAVE_DIR_ENV)
    monkeypatch.setattr(paths.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert paths.save_dir() == tmp_path / "Roaming" / "py-exodus"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert paths.save_dir() == tmp_path / "Library" / "Application Support" / "py-exodus"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert paths.save_dir() == tmp_path / ".local" / "share" / "py-exodus"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert paths.party_save_path() == tmp_path / "xdg" / "py-exodus" / "party.json"
    assert paths.roster_save_path() == tmp_path / "xdg" / "py-exodus" / "roster.json"


