"""Audio manager for background music streaming and sound effects playback."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pygame

try:
    import sounddevice as sd
    import soundfile as sf
    _HAVE_SOUNDDEVICE = True
except Exception:
    _HAVE_SOUNDDEVICE = False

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
    "rule brittania": "Rule Brittania.ogg",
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


class AudioManager:
    """Manages background music playback and sound effect caching and playback."""

    def __init__(
        self,
        sound_dir: str | Path = "src/main/resources/assets/sound",
        music_volume: float = 0.5,
        sfx_volume: float = 0.7,
        enabled: bool = True,
    ) -> None:
        self.sound_dir = Path(sound_dir)
        if not self.sound_dir.exists():
            alt = Path("assets/sound")
            if alt.exists():
                self.sound_dir = alt

        self.music_volume = max(0.0, min(1.0, music_volume))
        self.sfx_volume = max(0.0, min(1.0, sfx_volume))
        self.enabled = enabled

        self.current_track: str | None = None
        self._sfx_cache: dict[str, Any] = {}
        self._mixer_initialized: bool = False

        if self.enabled:
            self._ensure_mixer()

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
                return True
            mixer.init()
            self._mixer_initialized = True
            return True
        except (NotImplementedError, AttributeError, ModuleNotFoundError, pygame.error, Exception):
            self._mixer_initialized = False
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
        """Stream and play background music in a loop."""
        if not self.enabled:
            return False

        file_path = self.resolve_sound_file(track_name)
        if file_path is None or not file_path.exists():
            return False

        vol = self.music_volume if volume is None else max(0.0, min(1.0, volume))

        if self._ensure_mixer():
            try:
                mixer = pygame.mixer
                music = mixer.music
                if self.current_track == str(file_path) and music.get_busy():
                    return True

                # Music invariant: exactly ONE music track at a time. The
                # single mixer.music stream holds music, so an explicit stop
                # of whatever is streaming precedes every track change.
                # (Re-asserting the already-playing track never restarts it.)
                music.stop()
                music.load(str(file_path))
                music.set_volume(vol)
                music.play(loops)
                self.current_track = str(file_path)
                return True
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass

        if _HAVE_SOUNDDEVICE:
            try:
                data, fs = sf.read(str(file_path))
                sd.stop()
                sd.play(data * vol, fs, loop=(loops != 0))
                self.current_track = str(file_path)
                return True
            except Exception:
                pass

        return False

    def stop_music(self) -> None:
        """Stop active background music."""
        if self._mixer_initialized:
            try:
                pygame.mixer.music.stop()
                self.current_track = None
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass
        if _HAVE_SOUNDDEVICE:
            try:
                sd.stop()
                self.current_track = None
            except Exception:
                pass

    def music_busy(self) -> bool:
        """True while a music track is still playing."""
        if not self._mixer_initialized:
            return False
        try:
            return bool(pygame.mixer.music.get_busy())
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            return False

    def pause_music(self) -> None:
        """Pause active background music."""
        if not self._mixer_initialized:
            return
        try:
            pygame.mixer.music.pause()
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            pass

    def unpause_music(self) -> None:
        """Unpause background music."""
        if not self._mixer_initialized:
            return
        try:
            pygame.mixer.music.unpause()
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            pass

    def set_music_volume(self, volume: float) -> None:
        """Set music volume between 0.0 and 1.0."""
        self.music_volume = max(0.0, min(1.0, volume))
        if self._mixer_initialized:
            try:
                pygame.mixer.music.set_volume(self.music_volume)
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass

    def get_music_volume(self) -> float:
        """Return current music volume."""
        return self.music_volume

    def play_sfx(self, sfx_name: str, volume: float | None = None) -> bool:
        """Load and play a sound effect with caching."""
        if not self.enabled:
            return False

        # Music invariant: mixer.music is the ONLY music stream. A request for
        # a music-class track (anything in the MUSIC_TRACKS alias table, e.g.
        # Fanfare reaching the SFX path) must never load a mixer.Sound channel
        # on top of the running stream — it routes through play_music here,
        # which stops the current track before starting the new one. Sound
        # effects are unaffected and may overlap music.
        if sfx_name.strip().lower() in MUSIC_TRACKS:
            return self.play_music(sfx_name)

        file_path = self.resolve_sound_file(sfx_name)
        if file_path is None or not file_path.exists():
            return False

        vol = self.sfx_volume if volume is None else max(0.0, min(1.0, volume))

        if self._ensure_mixer():
            snd = self._sfx_cache.get(sfx_name.lower())
            if snd is None:
                try:
                    snd = pygame.mixer.Sound(str(file_path))
                    self._sfx_cache[sfx_name.lower()] = snd
                except (NotImplementedError, AttributeError, pygame.error, Exception):
                    snd = None

            if snd is not None:
                try:
                    snd.set_volume(vol)
                    snd.play()
                    return True
                except (NotImplementedError, AttributeError, pygame.error, Exception):
                    pass

        if _HAVE_SOUNDDEVICE:
            try:
                data, fs = sf.read(str(file_path))
                sd.play(data * vol, fs)
                return True
            except Exception:
                pass

        return False

    def set_sfx_volume(self, volume: float) -> None:
        """Set default sound effect volume between 0.0 and 1.0."""
        self.sfx_volume = max(0.0, min(1.0, volume))
        for snd in self._sfx_cache.values():
            try:
                snd.set_volume(self.sfx_volume)
            except (NotImplementedError, AttributeError, pygame.error, Exception):
                pass

    def get_sfx_volume(self) -> float:
        """Return current SFX volume."""
        return self.sfx_volume


# --- LairWare's sound effects -------------------------------------------
#
# Every sound effect is one of LairWare's (assets/sound/<Name>.wav, the
# names its PlaySoundFile calls use), played where LairWare plays it; the
# user ruled (2026-12-01) that most of LairWare's are its own inventions,
# so only a small set is kept and the rest of those events are silent. The
# screens play theirs through their own ``audio``; game logic below them
# (damage, chests, traps, combat turns) sends its cues through ``cue``,
# which plays on the sink the game registers (its AudioManager) and does
# nothing when none is set (tests, headless tools).

_cue_sink: Any = None


def set_cue_sink(sink: Any) -> Any:
    """Register the object (anything with ``play_sfx``) that ``cue`` plays
    on, or None for silence. Returns the previous sink."""
    global _cue_sink
    previous, _cue_sink = _cue_sink, sink
    return previous


def cue(name: str) -> None:
    """Play LairWare sound ``name`` from game logic (see above)."""
    sink = _cue_sink
    if sink is None:
        return
    try:
        sink.play_sfx(name)
    except Exception:
        pass


#: The one sound every spell cast plays, party or monster, before its
#: outcome: the Java port's magic.ogg (user ruling 2026-12-01; LairWare's
#: Flashriek and MonsterSpell sounds are its own inventions). None would
#: make every cast silent.
SPELL_CAST_SOUND: str | None = "magic"

#: LairWare BigDeath's spells (UltimaSpellCombat.c:475-495) and Repond and
#: Pontori's kill roll: each monster struck is ``targets_affected``.
_AREA_STRIKE_SPELLS = ("NOXUM", "DAG_MENTAR", "ZXKUQYB", "UNSPEAKABLE", "REPOND", "PONTORI")


def spell_sound(spell: Any) -> str | None:
    """The casting sound for ``spell`` (a constants.Spell), else None."""
    from py_exodus.constants import Spell

    if not isinstance(spell, Spell):
        return None
    return SPELL_CAST_SOUND


def spell_cast_sounds(res: Any, spell: Any = None) -> list[str]:
    """The sounds for a cast's ``SpellResult``, in order: the casting sound
    on every cast that ran, then Ouch when it fails in its effect (user
    ruling 2026-12-01, for LairWare's FailedSpell) or one Hit per target
    struck (a bolt that lands; each monster an area spell strikes), else
    nothing more. A refusal before it ran is silent (not enough MP,
    ProcessMagic 96-99). ``spell`` stands in when the result does not name
    its spell."""
    if res is None or not getattr(res, "executed", True):
        return []
    spell = getattr(res, "spell", None) or spell
    out = [s for s in (spell_sound(spell),) if s]
    if not getattr(res, "success", False):
        return [*out, "Ouch"]
    if getattr(res, "hit", False):
        out.append("Hit")
    elif getattr(spell, "name", None) in _AREA_STRIKE_SPELLS:
        out.extend(["Hit"] * max(0, int(getattr(res, "targets_affected", 0) or 0)))
    return out
