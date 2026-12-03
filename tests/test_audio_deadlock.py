"""Pausing or resuming the music never deadlocks against a sound ending.

2026-12-03, the user's frozen game: pygame-ce's music.unpause() (and
pause()) take SDL's audio lock while holding the GIL; the audio thread,
holding that lock, finishes a channel and pygame's endsound_callback waits
for the GIL. AudioManager now makes those two calls through ctypes
(``audio._mix_call``), which releases the GIL.

The stress runs in a child process with SDL's dummy audio driver (whose
audio thread mixes and runs the callbacks like a real one) and is killed
if it hangs. On the unfixed code it hangs within a second or two.
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

STRESS = textwrap.dedent("""
    import array, sys, time
    import pygame
    from py_exodus import audio
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=64)
    except pygame.error as exc:
        print("SKIP", exc)
        sys.exit(0)
    pygame.mixer.set_num_channels(32)
    am = audio.AudioManager(sound_dir=sys.argv[1])
    assert am.play_music("wander"), "no music"
    blip = pygame.mixer.Sound(buffer=array.array("h", [900, -900] * 8).tobytes())
    end = time.monotonic() + float(sys.argv[2])
    rounds = 0
    while time.monotonic() < end:
        for _ in range(8):
            blip.play()  # each ends within a buffer or two
        am.pause_music()
        am.unpause_music()
        rounds += 1
    assert pygame.mixer.music.get_busy(), "music left paused"
    print("OK", rounds, bool(audio._mix_lib))
""")


def _run(seconds: float, timeout: float) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, SDL_AUDIODRIVER="dummy", PYGAME_HIDE_SUPPORT_PROMPT="1")
    return subprocess.run(
        [sys.executable, "-c", STRESS, str(ROOT / "assets" / "sound"), str(seconds)],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout,
    )


def test_music_pause_and_resume_survive_sounds_ending():
    try:
        proc = _run(3.0, timeout=20.0)
    except subprocess.TimeoutExpired:
        pytest.fail("deadlock: music pause/unpause hung against a sound ending")
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.strip().splitlines()[-1]
    if out.startswith("SKIP"):
        pytest.skip(f"no dummy audio driver: {out}")
    tag, rounds, via_ctypes = out.split()
    assert tag == "OK" and int(rounds) > 0
    # The GIL-free path: pygame's own SDL_mixer was found and used.
    assert via_ctypes == "True"


def test_mix_call_leaves_stand_ins_alone():
    """A test's stand-in for pygame's call (not pygame's C function) is
    called as it is: the ctypes path replaces only pygame's own."""
    from py_exodus import audio

    calls = []
    assert audio._mix_call("Mix_PauseMusic", lambda: calls.append(1)) is None
    assert calls == [1]
