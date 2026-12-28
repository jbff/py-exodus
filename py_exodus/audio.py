"""Audio manager for background music streaming and sound effects playback."""
from __future__ import annotations

import os
import queue
import random
import sys
import threading
import time
import types
from collections import deque
from pathlib import Path
from typing import Any

import pygame

from py_exodus import sound_effects
from py_exodus.speaker import SAMPLE_RATE, wav_bytes

#: The fallback for a machine without a mixer: (sounddevice, soundfile) once
#: loaded, False when they can't be, None: not asked for yet.
_fallback: Any = None


def _sounddevice() -> Any:
    """(sounddevice, soundfile), or None. Loaded when a sound first needs
    them, not with this module: importing sounddevice opens the machine's
    sound system, which crashed test workers that play nothing (2026-12-22).
    Under SDL's dummy driver nothing is to be heard: never loaded."""
    global _fallback
    if _fallback is None and os.environ.get("SDL_AUDIODRIVER") != "dummy":
        try:
            import sounddevice
            import soundfile

            _fallback = (sounddevice, soundfile)
        except Exception:
            _fallback = False
    return _fallback or None


# --- SDL_mixer calls that must not hold the GIL ------------------------------
#
# pygame-ce 2.5.8's music.pause() and music.unpause() call Mix_PauseMusic /
# Mix_ResumeMusic, which take SDL's audio lock, without releasing the GIL.
# The audio thread holds that lock while a channel finishes, and pygame's
# channel-done callback (endsound_callback) then waits for the GIL to drop
# the finished Sound: a sound effect ending just as a warble pauses or
# resumes the music froze the game (2026-12-03, a py-spy dump of the frozen
# game). The same functions called through ctypes, on the SDL_mixer pygame
# loaded, release the GIL for the call. Every other pygame mixer call the
# game makes either releases the GIL itself or takes no lock.

_mix_lib: Any = None  # the ctypes handle; False once none is to be had


def _loaded_sdl_mixer() -> Any:
    """The SDL_mixer library already loaded in this process (pygame's own,
    frozen app or not), or None. Never loads another copy."""
    import ctypes

    if sys.platform == "win32":
        k32 = ctypes.WinDLL("kernel32")
        k32.GetModuleHandleW.restype = ctypes.c_void_p
        k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        handle = k32.GetModuleHandleW("SDL2_mixer.dll")
        return ctypes.CDLL("SDL2_mixer.dll", handle=handle) if handle else None
    paths: list[str] = []
    if sys.platform == "darwin":
        dyld = ctypes.CDLL(None)
        dyld._dyld_image_count.restype = ctypes.c_uint32
        dyld._dyld_get_image_name.restype = ctypes.c_char_p
        dyld._dyld_get_image_name.argtypes = [ctypes.c_uint32]
        for i in range(dyld._dyld_image_count()):
            name = dyld._dyld_get_image_name(i)
            if name:
                paths.append(os.fsdecode(name))
    else:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as maps:
            fields = (line.split(None, 5) for line in maps)
            paths = [f[5].strip() for f in fields if len(f) == 6]
    for path in dict.fromkeys(paths):
        if "SDL2_mixer" in os.path.basename(path):
            try:
                return ctypes.CDLL(path, mode=getattr(os, "RTLD_NOLOAD", 0))
            except OSError:
                continue
    return None


def _mix_call(func: str, fallback: Any) -> Any:
    """Call SDL_mixer's ``func`` (no arguments; Mix_PauseMusic,
    Mix_ResumeMusic) with the GIL released, in place of ``fallback``,
    pygame's own call to it. The pygame call when it is not pygame's (a
    test's stand-in), the mixer is not open, or no SDL_mixer is found."""
    global _mix_lib
    if not isinstance(fallback, types.BuiltinFunctionType):
        return fallback()
    try:
        if not pygame.mixer.get_init():
            return fallback()
        if _mix_lib is None:
            import ctypes

            lib = _loaded_sdl_mixer()
            if lib is not None:
                # The copy pygame opened answers for the open device.
                freq, fmt, chans = ctypes.c_int(), ctypes.c_uint16(), ctypes.c_int()
                if not lib.Mix_QuerySpec(ctypes.byref(freq), ctypes.byref(fmt),
                                         ctypes.byref(chans)):
                    lib = None
            _mix_lib = lib if lib is not None else False
        if _mix_lib:
            fn = getattr(_mix_lib, func)
            fn.restype = None
            fn.argtypes = []
            return fn()
    except Exception:
        _mix_lib = False
    return fallback()


# Default track filename mapping (case-insensitive keys)
MUSIC_TRACKS: dict[str, str] = {
    "alive": "Alive.ogg",
    "castles": "Castles.ogg",
    "castle": "Castles.ogg",
    "combat": "Combat.ogg",
    "dungeon": "Dungeon.ogg",
    "exodus": "Exodus.ogg",
    "fanfare": "Fanfare.ogg",
    "rule britannia": "Rule Britannia.ogg",
    "shopping": "Shopping.ogg",
    "towns": "Towns.ogg",
    "town": "Towns.ogg",
    "wander": "Wander.ogg",
    "outside": "Wander.ogg",
    "sosaria": "Wander.ogg",
}

#: LairWare's song numbers (gSongCurrent / gSongNext; MusicUpdate plays
#: Music/Song_<n>.mov, 10 and 11 as Song_A and Song_B) as our soundtrack
#: names them. There is no song 9. Matched by ear of the machine,
#: 2026-11-26: the notes of each Song_*.mov against each of our tracks
#: (chroma, time-warped); 1-7 and 10 match clearly, 8 and 11 less so but
#: each is the best match and the only track left.
LW_SONGS: dict[int, str] = {
    1: "wander",
    2: "towns",
    3: "castles",
    4: "dungeon",
    5: "combat",
    6: "shopping",
    7: "exodus",
    8: "rule britannia",
    10: "alive",
    11: "fanfare",
}

# --- The original's songs and where it plays them ----------------------------
#
# Ultima III numbers its songs (the C64's $58/$59, LairWare's gSongCurrent /
# gSongNext; the numbers are the same). A song plays where the original plays
# it (user ruling 2026-12-01, both soundtracks): the screens ask for a song
# number, and the soundtrack chosen with --music decides what it sounds like.
# Like the original, a song is either kept (it loops) or played once and
# followed by another (``then``).

SONG_SILENCE = 0
SONG_SOSARIA = 1  # the overworld (C64 $5077, $6DBC, $777E)
SONG_TOWNS = 2  # a town ($596A)
SONG_CASTLES = 3  # Castle British ($5976)
SONG_DUNGEON = 4  # a dungeon ($8B29, $8FDD, $9190)
SONG_COMBAT = 5  # a fight, after its opening warble ($7F6B)
SONG_SHOP = 6  # a merchant's GOOD DAY! ($6703); then the place's song ($670A)
SONG_CASTLE_OF_DEATH = 7  # Exodus's castle ($596F)
SONG_LORD_BRITISH = 8  # WELCOME MY CHILD, once ($6742); then the castle's
#: Shrines ($59D4), the Time Lord ($8E9E), fountains ($8F9A), the rod
#: ($913E), a peer at a gem ($643A, $8DC1) and the end ($62AE).
SONG_SHRINE = 10
SONG_AMBROSIA = 11  # Ambrosia ($76A7), and after a shrine ($59D9)

#: The C64 title screen's jukebox (BOOT $1218, in order, repeats and all):
#: LairWare's View plays 1-8, 10, 11 once each; the C64 is the older.
TITLE_SONGS: tuple[int, ...] = (1, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 10, 10, 11)

#: The soundtracks --music chooses from.
SOUNDTRACKS: dict[str, str] = {
    "midi": "the original game's music by Kenneth W. Arnold, as MIDI (assets/sound)",
    "sid": "the C64's SID music, Kenneth W. Arnold's original (assets/music/sid)",
}
DEFAULT_SOUNDTRACK = "midi"


def soundtrack_listing() -> str:
    """The '--music list' line: the default first, marked [default]."""
    rest = [name for name in SOUNDTRACKS if name != DEFAULT_SOUNDTRACK]
    return ", ".join([f"{DEFAULT_SOUNDTRACK} [default]", *rest])


def sid_song_file(song: int) -> str:
    """The SID rendering of ``song`` (scripts/render_sid_music.py)."""
    return f"song_{int(song):02x}.ogg"


def play_song(audio: Any, song: int, then: int | None = None) -> bool:
    """Play the original's ``song`` on ``audio`` (None: nothing): kept
    (looping) when ``then`` is None or the song itself, else once and then
    ``then`` (0: silence). An audio object without songs plays the MIDI
    track by name."""
    if audio is None:
        return False
    fn = getattr(audio, "play_song", None)
    if callable(fn):
        return bool(fn(song, then))
    name = LW_SONGS.get(int(song))
    if name is None:
        return False
    once = then is not None and then != song
    return bool(audio.play_music(name, loops=0 if once else -1))


def then_song(audio: Any, song: int) -> None:
    """The original's ``gSongNext = song`` alone: the song playing finishes
    its pass, then ``song`` (kept) follows. At once when nothing plays."""
    if audio is None:
        return
    fn = getattr(audio, "then_song", None)
    if callable(fn):
        fn(song)
    else:
        play_song(audio, song)


class AudioManager:
    """Manages background music playback and sound effect caching and playback."""

    def __init__(
        self,
        sound_dir: str | Path = "assets/sound",
        music_volume: float = 0.5,
        sfx_volume: float = 0.7,
        enabled: bool = True,
        soundtrack: str = DEFAULT_SOUNDTRACK,
        sid_dir: str | Path | None = None,
    ) -> None:
        self.sound_dir = Path(sound_dir)
        # --music: which soundtrack the original's songs sound like. A song
        # the SID soundtrack lacks plays from the MIDI one.
        self.soundtrack = soundtrack.lower() if soundtrack else DEFAULT_SOUNDTRACK
        if self.soundtrack not in SOUNDTRACKS:
            self.soundtrack = DEFAULT_SOUNDTRACK
        self.sid_dir = (
            Path(sid_dir) if sid_dir is not None
            else self.sound_dir.parent / "music" / "sid"
        )
        # The original's two song variables: the song playing (gSongCurrent)
        # and the one to play when it ends (gSongNext); None when no song
        # was asked for (or the music was stopped).
        self.current_song: int | None = None
        self.next_song: int | None = None
        # A kept song told to give way (then_song) does so at the end of
        # its pass: this many seconds of music in.
        self._song_switch_at: float | None = None
        # The music's own clock (seconds played, pauses excluded).
        self._music_started: float | None = None
        self._music_paused_since: float | None = None
        self._music_paused_total: float = 0.0
        self._lengths: dict[str, float | None] = {}
        self._once = False  # the current song plays once, then next_song
        # The sounddevice fallback (no mixer): when the track playing ends
        # (inf: looping; None: nothing plays).
        self._fallback_until: float | None = None

        self.music_volume = max(0.0, min(1.0, music_volume))
        self.sfx_volume = max(0.0, min(1.0, sfx_volume))
        self.current_track: str | None = None
        # The sound effects ready to play, by name. The game makes them all
        # itself (make_sounds): a thread puts its samples in ``_takes``, and
        # the mixer's Sound of them goes in ``_sfx_cache`` when it first plays.
        self._sfx_cache: dict[str, Any] = {}
        self._takes: dict[str, Any] = {}
        self._to_make: queue.LifoQueue[str] = queue.LifoQueue()
        self._maker: threading.Thread | None = None
        self._mixer_initialized: bool = False
        # The mixer would not start (no sound device): asking again takes a
        # tenth of a second, so it is asked again only when the player turns
        # the sound, the music or the sound effects on.
        self._mixer_failed: bool = False
        self._fallback_failed: bool = False  # nor would sounddevice play
        # One sound effect at a time, never behind the game (see
        # _request_sfx): when the one playing ends, its channel, and those
        # waiting: (name, sound, volume, deadline), deadline None for a
        # sound that follows the one ahead of it in the same event.
        self._sfx_queue: deque[tuple[str, Any, float, float | None]] = deque()
        self._sfx_busy_until: float = 0.0
        self._sfx_channel: Any = None
        # Frames (update calls): the sounds asked for in one frame are one
        # event, played in order.
        self._frame: int = 0
        self._event_frame: int = -1
        # While a long warble plays the music is paused, until this time.
        self._music_paused_until: float | None = None
        # The Settings screen's Music and Sound effects (on/off), apart
        # from ``enabled`` (the game's V command: all sound). Music off
        # stops the song and plays none, but keeps the song the game asked
        # for last (``_held_song``), so music back on picks it up.
        self._music_on = True
        self._sfx_on = True
        self._held_song: int | None = None
        self._enabled = False
        self.enabled = enabled

        if self.enabled:
            self._ensure_mixer()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        """Sound off silences the sound effect playing and drops those
        waiting (and lets paused music go; the screens stop it)."""
        value = bool(value)
        if self._enabled and not value:
            self.clear_sfx()
        if value and not self._enabled:
            self._ask_for_a_device_again()
        self._enabled = value

    @property
    def music_on(self) -> bool:
        return self._music_on

    @music_on.setter
    def music_on(self, value: bool) -> None:
        """Music off stops the song playing and plays none until it is on
        again, then the song the game asked for last starts."""
        value = bool(value)
        if value == self._music_on:
            return
        if not value:
            held = self._wanted_song()
            self.stop_music()
            self._held_song = held
            self._music_on = False
            return
        self._music_on = True
        self._ask_for_a_device_again()
        held, self._held_song = self._held_song, None
        if held is not None and held != SONG_SILENCE and self.enabled:
            self.play_song(held)

    @property
    def sfx_on(self) -> bool:
        return self._sfx_on

    @sfx_on.setter
    def sfx_on(self, value: bool) -> None:
        """Sound effects off silences the one playing, drops those waiting
        and plays none: nothing waits on a sound (``sfx_busy`` is False)."""
        value = bool(value)
        if self._sfx_on and not value:
            self.clear_sfx()
        if value and not self._sfx_on:
            self._ask_for_a_device_again()
        self._sfx_on = value



    def _wanted_song(self) -> int | None:
        """The song the game wants playing for good: the song kept, or the
        one to follow a song played once."""
        if self.current_song is None:
            return None
        if self._once and self.next_song is not None:
            return self.next_song
        if self._song_switch_at is not None and self.next_song is not None:
            return self.next_song
        return self.current_song

    def _ask_for_a_device_again(self) -> None:
        self._mixer_failed = self._fallback_failed = False

    def _ensure_mixer(self) -> bool:
        """Ensure pygame.mixer is initialized safely without failing in headless mode."""
        if not self.enabled:
            return False
        try:
            if not hasattr(pygame, "mixer"):
                return False
            mixer = pygame.mixer
            if getattr(mixer, "get_init", None) is None:
                return False
            if mixer.get_init() is not None:
                self._mixer_initialized = True
                self._mixer_failed = False
                return True
            if self._mixer_failed:
                return False
            mixer.init()
            self._mixer_initialized = True
            return True
        except (NotImplementedError, AttributeError, ModuleNotFoundError, pygame.error, Exception):
            self._mixer_initialized = False
            self._mixer_failed = True
            return False

    def resolve_sound_file(self, filename_or_name: str) -> Path | None:
        """Locate sound file in sound directory with flexible matching."""
        raw = filename_or_name.strip()
        lower = raw.lower()

        # Check alias dictionary first
        if lower in MUSIC_TRACKS:
            candidate = self.sound_dir / MUSIC_TRACKS[lower]
            if candidate.exists():
                return candidate

        # Direct path check
        p = Path(raw)
        if p.exists() and p.is_file():
            return p

        # Check inside sound_dir
        direct = self.sound_dir / raw
        if direct.exists():
            return direct

        with_ogg = self.sound_dir / f"{raw}.ogg"
        if with_ogg.exists():
            return with_ogg

        with_mp3 = self.sound_dir / f"{raw}.mp3"
        if with_mp3.exists():
            return with_mp3

        # Case-insensitive search in directory
        if self.sound_dir.exists():
            for item in self.sound_dir.iterdir():
                stem = item.stem.lower()
                name = item.name.lower()
                if lower in (stem, name):
                    return item

        return None

    def play_music(
        self,
        track_name: str,
        loops: int = -1,
        volume: float | None = None,
    ) -> bool:
        """Stream and play background music in a loop (``loops`` repeats;
        -1 forever). Outside the song bookkeeping: see ``play_song``."""
        self.current_song = self.next_song = None
        self._song_switch_at = None
        return self._play_track(track_name, loops, volume)

    def _play_track(
        self,
        track_name: str,
        loops: int = -1,
        volume: float | None = None,
    ) -> bool:
        if not self.enabled or not self._music_on:
            return False

        file_path = self.resolve_sound_file(track_name)
        if file_path is None or not file_path.exists():
            return False

        vol = self.music_volume if volume is None else max(0.0, min(1.0, volume))

        if self._ensure_mixer():
            try:
                mixer = pygame.mixer
                music = mixer.music
                if self.current_track == str(file_path) and (
                    music.get_busy() or self._music_paused_until is not None
                ):
                    return True  # still playing (or paused under a warble)

                # Music invariant: exactly ONE music track at a time. The
                # single mixer.music stream holds music, so an explicit stop
                # of whatever is streaming precedes every track change.
                # (Re-asserting the already-playing track never restarts it.)
                music.stop()
                music.load(str(file_path))
                music.set_volume(vol)
                music.play(loops)
                self.current_track = str(file_path)
                self._start_music_clock()
                if self._music_paused_until is not None:
                    # a long warble still plays: wait it out
                    _mix_call("Mix_PauseMusic", music.pause)
                    self._music_paused_since = time.monotonic()
                return True
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass

        if not self._fallback_failed and (fallback := _sounddevice()) is not None:
            sd, sf = fallback
            try:
                data, fs = sf.read(str(file_path))
            except Exception:
                return False  # the file, not the device
            try:
                sd.stop()
                sd.play(data * vol, fs, loop=(loops != 0))
                self.current_track = str(file_path)
                # No mixer to ask whether it still plays: the file's length
                # says (a song once, the View's jukebox).
                length = len(data) / float(fs)
                self._lengths[str(file_path)] = length
                self._start_music_clock()
                self._fallback_until = (
                    time.monotonic() + length if loops == 0 else float("inf")
                )
                return True
            except Exception:
                self._fallback_failed = True

        return False

    def _stream_busy(self) -> bool:
        """Whether the music stream still plays (paused counts as not)."""
        if self._mixer_initialized:
            try:
                return bool(pygame.mixer.music.get_busy())
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                return False
        return self._fallback_until is not None and time.monotonic() < self._fallback_until

    # -- the original's songs -------------------------------------------------

    def song_path(self, song: int) -> Path | None:
        """The file ``song`` plays from in the chosen soundtrack: the SID
        rendering, or (MIDI, or a SID song missing) the MIDI track. None
        for a song the soundtrack has no music for."""
        song = int(song)
        if self.soundtrack == "sid":
            sid = self.sid_dir / sid_song_file(song)
            if sid.is_file():
                return sid
        name = LW_SONGS.get(song)
        if name is None:
            return None
        path = self.resolve_sound_file(name)
        return path if path is not None and path.exists() else None

    def play_song(self, song: int, then: int | None = None) -> bool:
        """The original's ``gSongCurrent = song; gSongNext = then``: play
        ``song``, kept (looping) when ``then`` is None or the song itself,
        else once and then ``then`` (kept; 0 is silence). Asking for the
        song already kept never restarts it: a once-only ask lets it finish
        its pass, then ``then`` follows. A song with no music is skipped
        straight to ``then``."""
        song = int(song)
        then = song if then is None else int(then)
        if not self.enabled:
            return False
        if not self._music_on:
            self._held_song = then  # music back on plays the song kept
            return False
        if song == SONG_SILENCE:
            self.stop_music()
            if then != SONG_SILENCE:
                return self.play_song(then)
            self.current_song = SONG_SILENCE
            return True
        path = self.song_path(song)
        if path is None:
            self.stop_music()
            if then not in (song, SONG_SILENCE):
                return self.play_song(then)
            return False
        if (self.current_song == song and self.current_track == str(path)
                and self.music_busy()):
            if then == song:
                # Kept now: a pass about to end rolls on.
                self._song_switch_at = None
                self.next_song = song if self._once else None
                return True
            self.then_song(then)
            return True
        once = then != song
        self._song_switch_at = None
        self.current_track = None  # a new ask starts the song afresh
        ok = self._play_track(str(path), loops=0 if once else -1)
        self.current_song = song
        self.next_song = then if once else None
        self._once = once
        return ok

    def then_song(self, song: int) -> None:
        """The original's ``gSongNext = song`` alone: the song playing
        finishes its pass (a kept song, the pass it is in), then ``song``
        is kept. At once when no song plays."""
        song = int(song)
        if not self.enabled:
            return
        if not self._music_on:
            self._held_song = song
            return
        if self.current_song in (None, SONG_SILENCE) or not self.music_busy():
            self.play_song(song)
            return
        if song == self.current_song:
            if self._once:
                self.next_song = song  # it ends, then starts again, kept
            return
        self.next_song = song
        if self._once:
            return  # update() starts it when this pass ends
        length = self._track_length(self.current_track)
        if not length:
            self.play_song(song)
            return
        played = self._music_elapsed()
        self._song_switch_at = (int(played // length) + 1) * length

    def _track_length(self, track: str | None) -> float | None:
        """A track's length in seconds (cached; None when unknown)."""
        if track is None:
            return None
        if track not in self._lengths:
            length = None
            try:
                import soundfile

                info = soundfile.info(track)
                length = float(info.frames) / float(info.samplerate)
            except Exception:
                length = None
            self._lengths[track] = length if length and length > 0 else None
        return self._lengths[track]

    def _start_music_clock(self) -> None:
        self._music_started = time.monotonic()
        self._music_paused_since = None
        self._music_paused_total = 0.0

    def _music_elapsed(self) -> float:
        """Seconds of the current track played since it started (pauses
        under a warble excluded)."""
        if self._music_started is None:
            return 0.0
        now = time.monotonic()
        paused = self._music_paused_total
        if self._music_paused_since is not None:
            paused += now - self._music_paused_since
        return max(0.0, now - self._music_started - paused)

    def _update_song(self) -> None:
        """Once a frame: a song played once that has ended, or a kept song
        at the end of the pass it was told to finish, gives way to the
        next song."""
        if self.next_song is None or self.current_song is None:
            return
        if self._music_paused_until is not None:
            return  # under a warble: the music's clock is stopped too
        if self._song_switch_at is not None:
            if self._music_elapsed() + 1.0 / 120 >= self._song_switch_at:
                self.play_song(self.next_song)
            return
        if not self._once:
            return
        if self._stream_busy():
            return
        nxt = self.next_song
        if nxt == SONG_SILENCE:
            self.current_track = None
            self.current_song, self.next_song = SONG_SILENCE, None
            return
        self.play_song(nxt)

    def set_soundtrack(self, name: str) -> None:
        """Switch soundtrack (the Settings screen): a song playing restarts
        from the new one, kept as it was; the next song asked for plays
        from it anyway."""
        name = (name or DEFAULT_SOUNDTRACK).lower()
        if name not in SOUNDTRACKS or name == self.soundtrack:
            return
        self.soundtrack = name
        song = self.current_song
        if song is not None and song != SONG_SILENCE and self.enabled and self.music_busy():
            nxt = self.next_song
            self.stop_music()
            self.play_song(song, nxt)

    def stop_music(self) -> None:
        """Stop active background music. Stopped stays stopped; a warble
        that still plays keeps its hold, so music started under it waits
        for it to end."""
        if self._music_paused_until is not None and time.monotonic() >= self._music_paused_until:
            self._music_paused_until = None
        self._music_paused_since = None
        self._fallback_until = None
        self.current_song = self.next_song = None
        self._held_song = None  # stopped stays stopped with music off too
        self._song_switch_at = None
        self._music_started = None
        if self._mixer_initialized:
            try:
                pygame.mixer.music.stop()
                self.current_track = None
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass
        if _fallback:  # what was never loaded plays nothing
            try:
                _fallback[0].stop()
                self.current_track = None
            except Exception:
                pass

    def music_busy(self) -> bool:
        """True while a music track is still playing (paused under a long
        warble counts: it resumes)."""
        if not self._mixer_initialized:
            return self._stream_busy()  # the sounddevice fallback, or none
        if self._music_paused_until is not None and self.current_track is not None:
            return True
        try:
            return bool(pygame.mixer.music.get_busy())
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            return False

    def pause_music(self) -> None:
        """Pause active background music."""
        if not self._mixer_initialized:
            return
        try:
            _mix_call("Mix_PauseMusic", pygame.mixer.music.pause)
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            pass

    def unpause_music(self) -> None:
        """Unpause background music."""
        if not self._mixer_initialized:
            return
        try:
            _mix_call("Mix_ResumeMusic", pygame.mixer.music.unpause)
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            pass



    def make_sounds(self) -> None:
        """Start making the sound effects (sound_effects.py) on a thread of
        their own, the title's first; the game goes on meanwhile. One with
        dice gets its next take made each time it plays."""
        if self._maker is not None:
            return
        # Python's threads take turns, 5 ms each: at that the title stutters.
        sys.setswitchinterval(0.0005)
        for name in reversed(sound_effects.CATALOGUE):  # the last in is made first
            if name in SOUND_EFFECTS:
                self._to_make.put(name)
        self._maker = threading.Thread(target=self._make_takes, daemon=True)
        self._maker.start()

    def _make_takes(self) -> None:
        dice = random.Random()  # the sounds' own: the game's dice stay as they fall
        made: set[str] = set()
        while True:
            name = self._to_make.get()
            if name not in made or sound_effects.CATALOGUE[name].dice:
                began = time.perf_counter()
                self._takes[name] = sound_effects.samples(name, dice)
                made.add(name)
                time.sleep(time.perf_counter() - began)  # half the time is the game's

    def _want(self, name: str) -> None:
        """Have a take of sound ``name`` made next."""
        if self._maker is not None:
            self._to_make.put(name)

    def _ready_sound(self, name: str) -> Any:
        """The mixer's Sound of ``name``, its newest take; None before the
        first is made."""
        take = self._takes.pop(name, None)
        if take is not None and (snd := self._make_sound(name, take)) is not None:
            self._sfx_cache[name] = snd
        return self._sfx_cache.get(name)

    def play_sfx(self, sfx_name: str, volume: float | None = None) -> bool:
        """Play a sound effect (none with sound effects off; a music track
        asked for here follows Music). One not made yet is left out, never
        waited for, and made next."""
        if not self.enabled:
            return False

        # Music invariant: mixer.music is the ONLY music stream. A request for
        # a music-class track (anything in the MUSIC_TRACKS alias table, e.g.
        # Fanfare reaching the SFX path) must never load a mixer.Sound channel
        # on top of the running stream — it routes through play_music here,
        # which stops the current track before starting the new one. Short
        # sound effects play over music; the long warbles pause it.
        name = sfx_name.strip().lower()
        if name in MUSIC_TRACKS:
            return self.play_music(sfx_name)
        if not self._sfx_on or name not in sound_effects.CATALOGUE:
            return False

        vol = self.sfx_volume if volume is None else max(0.0, min(1.0, volume))
        if self._ensure_mixer():
            snd = self._ready_sound(name)
            if snd is not None:
                return self._request_sfx(name, snd, vol)
        elif (take := self._takes.get(name)) is not None:
            if sound_effects.CATALOGUE[name].dice:
                self._want(name)
            return self._play_fallback(take, vol)
        self._want(name)
        return False

    def _play_fallback(self, samples: Any, vol: float) -> bool:
        """Without a mixer: the samples through sounddevice."""
        if self._fallback_failed or self._fallback_song_plays() or (fallback := _sounddevice()) is None:
            return False
        try:
            fallback[0].play(samples / 32768 * vol, SAMPLE_RATE)
            return True
        except Exception:
            self._fallback_failed = True
            return False

    def _fallback_song_plays(self) -> bool:
        """Without a mixer, sounddevice plays one sound at a time: an effect
        would end the song for good (nothing restarts it), so while a song
        plays there the effects are left out."""
        return (
            not self._mixer_initialized
            and self._fallback_until is not None
            and time.monotonic() < self._fallback_until
        )

    def play_samples(self, name: str, samples: Any, volume: float | None = None) -> bool:
        """A sound made as it plays (``LIVE_SOUNDS``: the title's dissolves):
        16-bit mono samples at speaker.SAMPLE_RATE, under the same rules as
        ``play_sfx`` (none with sound effects off, one at a time)."""
        if not self.enabled or not self._sfx_on:
            return False
        vol = self.sfx_volume if volume is None else max(0.0, min(1.0, volume))
        if not self._ensure_mixer():
            return self._play_fallback(samples, vol)
        snd = self._make_sound(name, samples)
        return snd is not None and self._request_sfx(name, snd, vol)

    def _make_sound(self, name: str, samples: Any) -> Any:
        """The samples as a mixer Sound (through a WAV, so the mixer converts
        them to its own rate and channels); None if the mixer refuses."""
        import io

        try:
            return pygame.mixer.Sound(file=io.BytesIO(wav_bytes(samples)))
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            return None

    #: How long a sound may wait for the one playing before it is too late
    #: to belong to its moment, and is dropped (seconds).
    SFX_WINDOW = 0.4

    def sfx_busy(self) -> bool:
        """True while a sound effect plays or waits its turn (never with
        sound effects off)."""
        if not self._sfx_on:
            return False
        return time.monotonic() < self._sfx_busy_until or bool(self._sfx_queue)

    def _request_sfx(self, name: str, snd: Any, vol: float) -> bool:
        """One sound effect at a time, never late (user ruling 2026-12-01).

        - Nothing playing: it plays now.
        - The sounds asked for in one frame are one event (a cast then a hit
          per target; a cannon then its hit; lava then each burn, then the
          step): they play in order, one after another.
        - A footstep starting an event plays only if
          nothing plays or waits; otherwise it is skipped.
        - A long warble (``PAUSES_MUSIC``) starting an event cuts off what
          plays, drops what waits, and plays now.
        - Any other event waits for the sound playing, but only SFX_WINDOW
          seconds: if it cannot start by then it is dropped, the rest of
          the event with it.
        Returns False for a sound skipped at once.
        """
        now = time.monotonic()
        busy = now < self._sfx_busy_until or bool(self._sfx_queue)
        if busy and self._frame == self._event_frame:
            self._sfx_queue.append((name, snd, vol, None))
            return True
        if busy and name in PLAY_IF_IDLE:
            return False
        self._event_frame = self._frame
        if busy and name in PAUSES_MUSIC:
            self._stop_sfx()
            busy = False
        if not busy:
            return self._start_sfx(name, snd, vol, now)
        self._sfx_queue.append((name, snd, vol, now + self.SFX_WINDOW))
        return True

    def _start_sfx(self, name: str, snd: Any, vol: float, now: float) -> bool:
        snd = self._ready_sound(name) or snd  # a fresh take made while it waited
        try:
            snd.set_volume(vol)
            self._sfx_channel = snd.play()
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            return False
        if name in sound_effects.CATALOGUE and sound_effects.CATALOGUE[name].dice:
            self._want(name)
        try:
            length = snd.get_length()
        except Exception:
            length = 0.0
        if not isinstance(length, (int, float)):
            length = 0.0
        self._sfx_busy_until = now + float(length)
        if name in PAUSES_MUSIC:
            self._pause_music_until(self._sfx_busy_until)
        return True

    def _pause_music_until(self, until: float) -> None:
        """No sound effect over music: a long warble pauses the music for
        as long as it plays; ``update`` resumes it where it left off."""
        if self._music_paused_until is None and self.current_track is not None:
            self.pause_music()
            self._music_paused_since = time.monotonic()
        # Held even with no music playing: a song started under the warble
        # (a fight closed during VICTORY!) waits for it (_play_track).
        self._music_paused_until = until

    def _resume_music(self) -> None:
        if self._music_paused_until is None:
            return
        self._music_paused_until = None
        if self._music_paused_since is not None:
            self._music_paused_total += time.monotonic() - self._music_paused_since
            self._music_paused_since = None
        if self.current_track is not None:  # music stopped stays stopped
            self.unpause_music()

    def _stop_sfx(self) -> None:
        self._sfx_queue.clear()
        self._sfx_busy_until = 0.0
        channel, self._sfx_channel = self._sfx_channel, None
        if channel is not None:
            try:
                channel.stop()
            except Exception:
                pass

    def clear_sfx(self) -> None:
        """Silence the sound effect playing, drop those waiting, and let
        music paused under a warble go on: a new screen (a death, a load, a
        skipped intro) or sound off keeps nothing over from before."""
        self._stop_sfx()
        self._event_frame = -1
        self._resume_music()

    def update(self) -> None:
        """Once a frame (the game loop): resume the music when its warble
        ends, and start the next waiting sound effect once the last has
        ended, dropping any too late (with the rest of its event)."""
        self._frame += 1
        now = time.monotonic()
        if self._music_paused_until is not None and now >= self._music_paused_until:
            self._resume_music()
        self._update_song()
        if not self._sfx_queue:
            return
        if not self.enabled or not self._sfx_on:
            self.clear_sfx()
            return
        if any(e[3] is not None and now > e[3] for e in self._sfx_queue):
            kept: deque[tuple[str, Any, float, float | None]] = deque()
            late = False
            for entry in self._sfx_queue:
                if entry[3] is not None:
                    late = now > entry[3]
                if not late:
                    kept.append(entry)
            self._sfx_queue = kept  # too late: dropped, with their events
        while self._sfx_queue and now >= self._sfx_busy_until:
            name, snd, vol, deadline = self._sfx_queue.popleft()
            if deadline is not None and now > deadline:
                while self._sfx_queue and self._sfx_queue[0][3] is None:
                    self._sfx_queue.popleft()  # the rest of a late event
                continue
            self._start_sfx(name, snd, vol, now)



    @property
    def sfx_audible(self) -> bool:
        """Whether sound effects can be heard (sound on, sound effects on,
        and a device to play them): what waits on a sound's length waits
        only then."""
        deaf = self._mixer_failed and (self._fallback_failed or _sounddevice() is None)
        return self.enabled and self._sfx_on and not deaf

    def sfx_length(self, name: str) -> float:
        """Seconds sound effect ``name`` plays: the very take that plays
        next, once made."""
        take = self._takes.get(name)
        if take is not None:
            return len(take) / SAMPLE_RATE
        snd = self._sfx_cache.get(name)
        return snd.get_length() if snd is not None else sound_length(name)


# --- Ultima III's sound effects ---------------------------------------------
#
# Every sound effect is the original game's: its 1-bit speaker sounds, made
# by the game from their algorithms (sound_effects.py; no files), played at
# the original's triggers (user ruling 2026-12-01). The title's two
# dissolves (LIVE_SOUNDS) are made with their picture: the C64's dissolve routine run on py-exodus's own title art, a click
# per strip drawn (title_dissolve). Each constant names the original routine. The screens play
# theirs through their own ``audio``; game logic below them (damage,
# chests, traps, combat turns) sends its cues through ``cue``, which plays
# on the sink the game registers (its AudioManager) and does nothing when
# none is set (tests, headless tools).

ERROR = "u3_error"  # $FF: INVALID MOVE!, NOT HERE!, NOT ENOUGH!, M.P. TOO LOW!
WHAT = "u3_what"  # $FE: WHAT?, a command combat has no use for
FORCE_FIELD = "u3_forcefield"  # $FC: a step into a force field
CANNON = "u3_cannon"  # $FB: a cannon, a monster's ranged or breath attack
FAIL = "u3_fail"  # $FA: FAILED!, TRAP EVADED!, PILFERED!, POISONED!, GREMLINS!
SWOOSH = "u3_swoosh"  # $F8: a monster's blow, a step onto lava
HIT = "u3_hit"  # $F7: a hit, a trap, starving, a damaging fountain, the cards
STEP = "u3_step"  # $F6: one tick (ARGH!! A TRAP!!)
WALK = "u3_walk"  # $F6 twice: a step on foot, a combat move
RIDE = "u3_ride"  # $F6 three times: a step on horseback
SHRINE = "u3_shrine"  # the shrine's $FD($D8,$30): SHAZAM!
COMBAT_START = "u3_combat_start"  # $FD($F0,$10) x2, ($F0,$04), ($F0,$10)
VICTORY = "u3_victory"  # $FD($80,$10) x3, ($60,$40): VICTORY!
LEVEL_UP = "u3_level_up"  # $FD($80,$40): THOU ART GREATER
EVOCARE = "u3_evocare"  # $FD($C0,$40): Yell EVOCARE, past the serpent
MOONGATE = "u3_moongate"  # $FD($C0,$20), flash, $FD($C0,$20): a moongate (combat.fx.moongate_steps)
MONSTER_SPELL = "u3_monster_spell"  # $FD($40,$40): a monster casts
HEAL = "u3_heal"  # $FD($C0,$80): a temple's healing (LairWare: "was Whine(0xC0,0x80)")
SIREN = "u3_siren"  # $75E0: a whirlpool takes a ship
INTRO_STATIC = "u3_intro_static"  # the title's static burst
INTRO_DISSOLVE_1 = "u3_intro_dissolve1"  # EXOD $84D5: the first logo's dissolve, made as it plays
INTRO_DISSOLVE_2 = "u3_intro_dissolve2"  # EXOD $84D5: the second logo's dissolve, made as it plays

#: Sounds made with their picture (AudioManager.play_samples), not in
#: sound_effects.CATALOGUE: the title's dissolves, a click per strip of the picture drawn
#: (title_dissolve; screens/intro.py).
LIVE_SOUNDS: frozenset[str] = frozenset({INTRO_DISSOLVE_1, INTRO_DISSOLVE_2})

_SPELL_LETTERS = "ABCDEFGHIJKLMNOP"


def attack_sound(slot: int) -> str:
    """A party member's swing, $FD($E0 + 8 * slot, $06): pitched by party
    slot (0-3)."""
    return f"u3_attack{int(slot) % 4 + 1}"


def spell_sound(spell: Any) -> str | None:
    """A spell's cast ($5806): its sparkle then its warble, both set by the
    spell's letter (A-P, the same in both books). None for a non-spell."""
    from py_exodus.constants import Spell

    if not isinstance(spell, Spell):
        return None
    return f"u3_spell_{spell.value[0].lower()}"


#: Every sound effect the game plays.
SOUND_EFFECTS: tuple[str, ...] = (
    ERROR, WHAT, FORCE_FIELD, CANNON, FAIL, SWOOSH, HIT, STEP, WALK, RIDE,
    SHRINE, COMBAT_START, VICTORY, LEVEL_UP, EVOCARE, MOONGATE, MONSTER_SPELL, HEAL,
    SIREN, INTRO_STATIC, INTRO_DISSOLVE_1, INTRO_DISSOLVE_2,
    *(attack_sound(n) for n in range(4)),
    *(f"u3_spell_{c.lower()}" for c in _SPELL_LETTERS),
)

#: The long warbles: while one plays the music pauses, then resumes where
#: it left off (user ruling 2026-12-01). Every other sound effect is short
#: and plays over the music.
PAUSES_MUSIC: frozenset[str] = frozenset({
    COMBAT_START, VICTORY, LEVEL_UP, SHRINE, EVOCARE, MOONGATE, HEAL,
    MONSTER_SPELL, SIREN, *(f"u3_spell_{c.lower()}" for c in _SPELL_LETTERS),
})

#: Sounds that start an event only when no other sound plays or waits:
#: never queued, so steps quicker than their ticks never fall behind.
PLAY_IF_IDLE: frozenset[str] = frozenset({STEP, WALK, RIDE})

_cue_sink: Any = None


def set_cue_sink(sink: Any) -> Any:
    """Register the object (anything with ``play_sfx``) that ``cue`` plays
    on, or None for silence. Returns the previous sink."""
    global _cue_sink
    previous, _cue_sink = _cue_sink, sink
    return previous


def cue(name: str) -> None:
    """Play sound effect ``name`` from game logic (see above)."""
    sink = _cue_sink
    if sink is None:
        return
    try:
        sink.play_sfx(name)
    except Exception:
        pass


#: Spells that strike monster after monster: each one struck is a hit, in
#: turn (the original's area spells play $F7 per target).
_AREA_STRIKE_SPELLS = ("NOXUM", "DAG_MENTAR", "ZXKUQYB", "UNSPEAKABLE", "REPOND", "PONTORI")
#: Spells that check their target after the sparkle: a target they cannot
#: help is the cast and then FAILED! (the original's Cure, Resurrect,
#: Recall).
_TARGET_CHECKED = ("SANCTU", "ALCORT", "SANCTU_MANI", "SURMANDUM", "ANJU_SERMANI")


def _refusal_sounds(res: Any, spell: Any) -> list[str]:
    """A cast refused before it ran: M.P. TOO LOW! is the error buzz ($FF,
    as are a caster who cannot cast and a class without the spell); a
    cancelled prompt or a missing direction is silent; a target the spell
    cannot help is the cast then FAILED!; any other refusal (the wrong
    place, the battle's one Repond, negated) is FAILED! ($FA)."""
    message = str(getattr(res, "message", "") or "").lower()
    if "magic points" in message or "m.p." in message:
        return [ERROR]
    if "direction" in message or "cancel" in message or "unknown spell" in message:
        return []
    from py_exodus.spell_menu import NOT_A_MAGE

    # (The class gate's line is NOT A MAGE!; the test looked for a
    # "cannot cast" that nothing prints, so it chirped FAILED! instead.)
    if "incapacitated" in message or NOT_A_MAGE.lower() in message:
        return [ERROR]
    if getattr(spell, "name", None) in _TARGET_CHECKED:
        return [s for s in (spell_sound(spell),) if s] + [FAIL]
    return [FAIL]


def _is_bolt(spell: Any) -> bool:
    from py_exodus.combat.magic import PROJECTILE_SPELLS

    return spell in PROJECTILE_SPELLS


def sound_length(name: str) -> float:
    """Seconds sound effect ``name`` plays (0.0 for no such sound). Combat
    waits this long where the original's sound was synchronous (combat.fx)."""
    return sound_effects.seconds(name)


def spell_cast_sounds(res: Any, spell: Any = None) -> list[str]:
    """The sounds for a cast's ``SpellResult``, in order: the spell's cast
    sound on every cast that ran, then FAILED!'s chirp when it fails, or a
    hit per target struck (a bolt that lands; each monster an area spell
    strikes), else nothing more (refusals: ``_refusal_sounds``). ``spell``
    stands in when the result does not name its spell; for Fal Divi
    (``spell``) its own cast sounds before the cleric spell it casts."""
    if res is None:
        return []
    from py_exodus.constants import Spell

    named = getattr(res, "spell", None)
    if spell == Spell.FAL_DIVI and named not in (None, Spell.FAL_DIVI):
        return [spell_sound(Spell.FAL_DIVI), *spell_cast_sounds(res, named)]
    spell = named or spell
    if not getattr(res, "executed", True):
        return _refusal_sounds(res, spell)
    out = [s for s in (spell_sound(spell),) if s]
    if not getattr(res, "cast_fx", True):
        out = []  # a wrong place fails before any cast FX (C64)
    if not getattr(res, "success", False):
        message = str(getattr(res, "message", "") or "").lower()
        if spell == Spell.FAL_DIVI and "m.p." in message:
            return [*out, ERROR]  # the cleric spell's M.P. TOO LOW!
        if spell == Spell.FAL_DIVI and "cancel" in message:
            return out
        return [*out, FAIL]
    if getattr(res, "hit", False):
        out.append(HIT)
    elif "failed" in str(getattr(res, "message", "") or "").lower() and _is_bolt(spell):
        out.append(FAIL)  # a bolt that strikes nothing: Projectile's Failed()
    elif getattr(spell, "name", None) in _AREA_STRIKE_SPELLS:
        out.extend([HIT] * max(0, int(getattr(res, "targets_affected", 0) or 0)))
    return out
