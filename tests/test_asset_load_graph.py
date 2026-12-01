"""Every file the game loads by name exists after the asset sweep."""
from pathlib import Path

from py_exodus.assets import AssetManager
from py_exodus.audio import MUSIC_TRACKS, AudioManager


def test_music_tracks_exist():
    am = AudioManager(enabled=False)
    for v in set(MUSIC_TRACKS.values()):
        assert (am.sound_dir / v).exists(), v


def test_all_map_defs_resolve(asset_mgr):
    for m_def in asset_mgr.map_defs.values():
        assert asset_mgr.resolve_path("maps", f"{Path(m_def.fname).stem}.json").exists(), m_def.id


def test_atlas_and_text_assets_exist():
    assert AssetManager().resolve_path("graphics", "lairware", "ega.png").exists()
    assert AssetManager().resolve_path("data", "ultima3.txt").exists()
