"""The game's window wears the castle of the desktop builds, not pygame's own
icon."""
import pygame

from py_exodus import __main__ as entry
from py_exodus.assets import AssetManager


def test_the_window_gets_the_castle_icon(monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    shown = []
    monkeypatch.setattr(pygame.display, "set_icon", lambda surface: shown.append(surface.get_size()))
    app = entry.GameApp(headless=False)
    try:
        assert shown == [(512, 512)]
    finally:
        app.cleanup()


def test_the_icon_is_one_file_shared_with_the_builds():
    icon = AssetManager._resolve_assets_dir() / "graphics" / "icon.png"
    assert icon.is_file()
    spec = (AssetManager._resolve_assets_dir().parent / "packaging" / "py-exodus.spec").read_text()
    assert '"assets" / "graphics" / "icon.png"' in spec
