"""A machine with no sound device: the game neither stalls nor waits."""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus import audio as sfx
from py_exodus.audio import AudioManager
from py_exodus.combat.fx import waits_for_sound


@pytest.fixture
def asked(monkeypatch):
    """The times the mixer was asked to start; it never does."""
    times = []

    def init(*_args):
        times.append(1)
        raise pygame.error("no audio device")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)
    monkeypatch.setattr(pygame.mixer, "init", init)
    monkeypatch.setattr(sfx, "_sounddevice", lambda: None)
    return times


def test_the_mixer_is_asked_once(asked):
    """Each try takes a tenth of a second: every sound, every step stalled."""
    am = AudioManager(enabled=True)
    for _ in range(5):
        assert not am.play_sfx(sfx.HIT)
        am.play_song(1)
    assert len(asked) == 1


@pytest.mark.parametrize("switch", ["enabled", "music_on", "sfx_on"])
def test_sound_turned_on_asks_again(asked, switch):
    am = AudioManager(enabled=True)
    setattr(am, switch, False)
    setattr(am, switch, True)
    am.play_sfx(sfx.HIT)
    assert len(asked) == 2


def test_no_step_waits_for_a_sound_nobody_hears(asked):
    """Fights waited out each sound's length in silence, 4 to 7 s a spell."""
    am = AudioManager(enabled=True)
    assert not am.sfx_audible
    assert not waits_for_sound(SimpleNamespace(audio=am, manager=None))


def test_a_fallback_that_cannot_play_is_asked_once_and_not_waited_for(asked, monkeypatch):
    plays = []

    def play(*_args, **_kw):
        plays.append(1)
        raise OSError("no device")

    monkeypatch.setattr(sfx, "_sounddevice", lambda: (SimpleNamespace(play=play), None))
    am = AudioManager(enabled=True)
    assert am.sfx_audible  # not known yet
    assert not am._play_fallback(sfx.sound_effects.samples(sfx.HIT, __import__("random").Random(0)), 0.5)
    assert not am._play_fallback(None, 0.5)
    assert len(plays) == 1 and not am.sfx_audible
