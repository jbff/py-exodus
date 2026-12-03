"""The Settings screen's Music and Sound effects (on/off) on the audio
manager: off is silent at once, and nothing waits on a sound that never
plays (Tab auto-combat's wait for the combat-start warbles, the combat
effects paced by sound lengths)."""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pathlib import Path

import pytest

from py_exodus import audio as sfx
from py_exodus.audio import AudioManager
from tests.test_combat_autoexit import _fight
from tests.test_game_loop import sample_party  # noqa: F401  (fixture)

SOUND_DIR = Path("assets/sound")


class _Sound:
    """A mixer sound that only counts its plays."""

    def __init__(self, length=1.0):
        self.length = length
        self.plays = 0

    def set_volume(self, v):
        pass

    def play(self):
        self.plays += 1
        return None

    def get_length(self):
        return self.length


@pytest.fixture
def audio(monkeypatch):
    """An AudioManager whose mixer and music stream are stand-ins: the
    tracks it would play are recorded."""
    am = AudioManager(sound_dir=SOUND_DIR, enabled=True)
    am.tracks = []

    def play_track(track, loops=-1, volume=None):
        if not am.enabled or not am.music_on:
            return False
        am.tracks.append(track)
        am.current_track = track
        return True

    monkeypatch.setattr(am, "_play_track", play_track)
    monkeypatch.setattr(am, "_ensure_mixer", lambda: True)
    monkeypatch.setattr(am, "music_busy", lambda: am.current_track is not None)
    monkeypatch.setattr(am, "stop_music", _stopper(am, am.stop_music))
    am.sound = _Sound()
    am._sfx_cache = {n.lower(): am.sound for n in sfx.SOUND_EFFECTS}
    return am


def _stopper(am, real):
    def stop():
        real()
        am.current_track = None

    return stop


# --- sound effects -----------------------------------------------------------


def test_sfx_off_plays_nothing_and_is_never_busy(audio):
    audio.sfx_on = False
    assert audio.play_sfx(sfx.HIT) is False
    assert audio.play_sfx(sfx.COMBAT_START) is False
    assert audio.sound.plays == 0
    assert not audio.sfx_busy()
    assert not audio.sfx_audible


def test_sfx_off_silences_the_sound_playing_and_those_waiting(audio):
    assert audio.play_sfx(sfx.COMBAT_START)
    audio.play_sfx(sfx.HIT)  # the same event: waits its turn
    assert audio.sfx_busy()
    audio.sfx_on = False
    assert not audio.sfx_busy()
    assert not audio._sfx_queue
    audio.update()
    assert audio.sound.plays == 1


def test_sfx_back_on_plays_again(audio):
    audio.sfx_on = False
    audio.sfx_on = True
    assert audio.play_sfx(sfx.HIT)
    assert audio.sound.plays == 1


def test_cues_from_game_logic_are_silent_with_sfx_off(audio):
    previous = sfx.set_cue_sink(audio)
    try:
        audio.sfx_on = False
        sfx.cue(sfx.HIT)
        assert audio.sound.plays == 0
    finally:
        sfx.set_cue_sink(previous)


# --- music ---------------------------------------------------------------------


def test_music_off_stops_the_song_and_plays_none(audio):
    assert audio.play_song(1)
    assert audio.current_track is not None
    audio.music_on = False
    assert audio.current_track is None and audio.current_song is None
    assert audio.play_song(2) is False
    assert audio.play_music("fanfare") is False
    audio.then_song(3)
    assert len(audio.tracks) == 1


def test_music_back_on_plays_the_song_asked_for_last(audio):
    audio.play_song(1)
    audio.music_on = False
    audio.play_song(2)  # the game moves on while the music is off
    audio.music_on = True
    assert audio.current_song == 2
    assert audio.tracks[-1] == str(audio.song_path(2))


def test_music_back_on_after_a_stop_stays_quiet(audio):
    audio.play_song(1)
    audio.music_on = False
    audio.stop_music()  # the main menu is quiet
    audio.music_on = True
    assert audio.current_song is None
    assert len(audio.tracks) == 1


def test_sfx_off_leaves_the_music_alone(audio):
    audio.play_song(1)
    audio.sfx_on = False
    assert audio.current_song == 1 and audio.current_track is not None


# --- nothing waits on a sound that never plays -------------------------------


def _armed(asset_mgr, party, audio, autoplay=False):
    sm, ow, combat = _fight(asset_mgr, party)
    combat.audio = audio
    combat._combat_start_played = False
    combat.on_enter()
    combat.auto_combat = True
    combat._auto_combat_timer = 0.0
    sm.autoplay_enabled = autoplay
    acted = []
    combat._execute_action = lambda action: acted.append(action)
    return combat, acted


def test_tab_auto_combat_does_not_wait_with_sfx_off(pygame_setup, asset_mgr, sample_party, audio):
    audio.sfx_on = False
    combat, acted = _armed(asset_mgr, sample_party, audio)
    assert audio.sound.plays == 0  # no combat-start warbles
    combat.update(0.1)
    assert not combat._await_start_sfx
    assert acted


def test_sfx_off_mid_warble_frees_tab_auto_combat(pygame_setup, asset_mgr, sample_party, audio):
    audio.sound.length = 60.0  # a warble that would hold the fight a minute
    combat, acted = _armed(asset_mgr, sample_party, audio)
    combat.update(0.1)
    assert acted == [] and combat._await_start_sfx
    audio.sfx_on = False
    combat.update(0.1)
    assert acted


def test_combat_effects_do_not_wait_on_silent_sounds(pygame_setup, asset_mgr, sample_party, audio):
    combat, _ = _armed(asset_mgr, sample_party, audio)
    assert combat._fx_sound_on()
    audio.sfx_on = False
    assert not combat._fx_sound_on()
