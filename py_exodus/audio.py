"""Audio manager for background music streaming and sound effects playback."""
from __future__ import annotations

import time
from collections import deque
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
        # Sound effects play one after another, as on the original's single
        # speaker (each held the game until it ended): a sound asked for
        # while another plays waits its turn here (see ``update``).
        self._sfx_queue: deque[tuple[Any, float]] = deque()
        self._sfx_busy_until: float = 0.0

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
                now = time.monotonic()
                if self._sfx_queue or now < self._sfx_busy_until:
                    if len(self._sfx_queue) >= self.SFX_QUEUE_MAX:
                        return False  # far behind (a held key): dropped
                    self._sfx_queue.append((snd, vol))
                    return True
                if self._start_sfx(snd, vol, now):
                    return True

        if _HAVE_SOUNDDEVICE:
            try:
                data, fs = sf.read(str(file_path))
                sd.play(data * vol, fs)
                return True
            except Exception:
                pass

        return False

    #: Sounds that may wait behind the one playing.
    SFX_QUEUE_MAX = 8

    def _start_sfx(self, snd: Any, vol: float, now: float) -> bool:
        try:
            snd.set_volume(vol)
            snd.play()
        except (NotImplementedError, AttributeError, pygame.error, Exception):
            return False
        try:
            length = snd.get_length()
        except Exception:
            length = 0.0
        if not isinstance(length, (int, float)):
            length = 0.0
        self._sfx_busy_until = now + float(length)
        return True

    def update(self) -> None:
        """Start the next waiting sound effect once the last has ended
        (the game loop calls this every frame)."""
        if not self._sfx_queue:
            return
        if not self.enabled:
            self._sfx_queue.clear()
            return
        now = time.monotonic()
        while self._sfx_queue and now >= self._sfx_busy_until:
            snd, vol = self._sfx_queue.popleft()
            self._start_sfx(snd, vol, now)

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


# --- Ultima III's sound effects ---------------------------------------------
#
# Every sound effect is the original game's: its 1-bit speaker sounds,
# regenerated from their algorithms by scripts/gen_original_sfx.py into
# assets/sound/u3_*.wav, played at the original's triggers (user ruling
# 2026-12-01). Each constant names the original routine. The screens play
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
MADE_IT = "u3_made_it"  # $FD($C0,$20) twice: the whirlpool's far shore
MONSTER_SPELL = "u3_monster_spell"  # $FD($40,$40): a monster casts
HEAL = "u3_heal"  # $FD($C0,$80): a temple's healing (LairWare: "was Whine(0xC0,0x80)")
SIREN = "u3_siren"  # $75E0: a whirlpool takes a ship
INTRO_STATIC = "u3_intro_static"  # the title's static burst
INTRO_DISSOLVE = "u3_intro_dissolve"  # one pass of the title's dissolve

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


#: Every sound effect the game ships (assets/sound/<name>.wav).
SOUND_EFFECTS: tuple[str, ...] = (
    ERROR, WHAT, FORCE_FIELD, CANNON, FAIL, SWOOSH, HIT, STEP, WALK, RIDE,
    SHRINE, COMBAT_START, VICTORY, LEVEL_UP, EVOCARE, MADE_IT, MONSTER_SPELL, HEAL,
    SIREN, INTRO_STATIC, INTRO_DISSOLVE,
    *(attack_sound(n) for n in range(4)),
    *(f"u3_spell_{c.lower()}" for c in _SPELL_LETTERS),
)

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
    if "incapacitated" in message or " cannot cast " in f" {message}":
        return [ERROR]
    if getattr(spell, "name", None) in _TARGET_CHECKED:
        return [s for s in (spell_sound(spell),) if s] + [FAIL]
    return [FAIL]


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
    if not getattr(res, "success", False):
        message = str(getattr(res, "message", "") or "").lower()
        if spell == Spell.FAL_DIVI and "m.p." in message:
            return [*out, ERROR]  # the cleric spell's M.P. TOO LOW!
        if spell == Spell.FAL_DIVI and "cancel" in message:
            return out
        return [*out, FAIL]
    if getattr(res, "hit", False):
        out.append(HIT)
    elif getattr(spell, "name", None) in _AREA_STRIKE_SPELLS:
        out.extend([HIT] * max(0, int(getattr(res, "targets_affected", 0) or 0)))
    return out


def is_cast_sound(name: str | None) -> bool:
    """True for a spell's cast sound (the first of ``spell_cast_sounds``)."""
    return bool(name) and str(name).startswith("u3_spell_")
