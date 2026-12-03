"""Cannon steps don't wait on their sounds while sound effects are off."""
from types import SimpleNamespace

from py_exodus.screens.overworld import OverworldScreen


def _screen(audio):
    return SimpleNamespace(audio=audio, manager=SimpleNamespace(autoplay=False))


def test_sfx_off_means_no_wait() -> None:
    audio = SimpleNamespace(enabled=True, sfx_audible=False)
    assert OverworldScreen._cannon_sound_on(_screen(audio)) is False


def test_sound_off_means_no_wait() -> None:
    audio = SimpleNamespace(enabled=False, sfx_audible=False)
    assert OverworldScreen._cannon_sound_on(_screen(audio)) is False
