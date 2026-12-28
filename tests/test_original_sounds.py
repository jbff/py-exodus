"""The original Ultima III's sound effects, played at the original's triggers.

User ruling 2026-12-01: every sound effect is the original game's 1-bit
speaker sound, made from its algorithm by the
game itself (py_exodus/sound_effects.py; no files), and played where the original plays it; the
earlier sound effects are gone. Each test pins one event to
the original's routine (its ID and call site in the docstring). Game logic
below the screens sends its sounds through ``audio.cue``; the ``cues``
fixture records them.
"""
from __future__ import annotations

import hashlib
import random
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.world.whirlpool import Whirlpool
from py_exodus import audio as sfx
from py_exodus import sound_effects
from py_exodus.audio import MUSIC_TRACKS, AudioManager, attack_sound, spell_cast_sounds, spell_sound
from py_exodus.combat.magic import SpellResult
from py_exodus.constants import Direction, Profession, Race, Spell, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.sound_effects import CATALOGUE
from py_exodus.speaker import CLOCK_HZ, SAMPLE_RATE
from py_exodus.world.map import DungeonMap, DungeonTile

SOUND_DIR = Path("assets/sound")

#: Sound effects py-exodus used to ship, all replaced by the original's.
OLD_SOUNDS = (
    "blocked", "boom", "cannon", "enemy_magic_proj", "giggle",
    "moongate_flash", "pc_attack", "title_fade", "tornado", "trigger",
    "walk_normal", "AncientSpirits", "DivineMed", "magic",
    "Error1", "Error2", "ForceField", "CombatStart", "Attack", "Hit", "Ouch",
    "Swish", "Swish1", "Swish2", "Swish3", "Swish4", "Shrine", "LBLevelRise",
    "Step", "HorseWalk", "Bump", "MountHorse", "Moongate", "Sink", "Creak",
    "Alarm", "TorchIgnite", "Dissolve", "Shoot", "DeathMale", "DeathFemale",
    "MonsterSpell", "BigDeath", "Immolate", "Downwards", "Upwards",
    "Invocation", "Heal", "MiscSpell", "FailedSpell", "CombatVictory",
)


class Recorder:
    def __init__(self) -> None:
        self.played: list[str] = []

    def play_sfx(self, name, volume=None):
        self.played.append(name)
        return True

    def play_music(self, name, loops=-1, volume=None):
        return True

    def stop_music(self):
        pass

    def music_busy(self):
        return False


@pytest.fixture
def cues():
    rec = Recorder()
    previous = sfx.set_cue_sink(rec)
    yield rec
    sfx.set_cue_sink(previous)


def _member(name="Hero", sex="M", hp=200, **kw) -> Character:
    return Character(name, sex, Race.HUMAN, Profession.FIGHTER, hp=hp, max_hp=300, **kw)


def _party(*members: Character) -> Party:
    party = Party()
    for m in members or (_member(),):
        party.add_member(m)
    return party


# --- The sounds, made by the game --------------------------------------


def test_every_sound_effect_is_made_by_the_game_and_none_is_a_file():
    """assets/sound holds the music alone."""
    made = {s.name for s in CATALOGUE.values() if s.shipped}
    assert not made & sfx.LIVE_SOUNDS
    assert made | sfx.LIVE_SOUNDS == set(sfx.SOUND_EFFECTS)
    assert {p.name for p in SOUND_DIR.iterdir()} == set(MUSIC_TRACKS.values())


def test_the_old_sound_effects_are_gone():
    left = sorted(p.name for p in SOUND_DIR.iterdir() if p.stem in OLD_SOUNDS)
    assert left == []
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path("py_exodus").rglob("*.py"))
    calls = re.findall(r"""(?:play_sfx|cue)\(\s*["']([^"']+)["']""", text)
    assert calls == []  # every sound goes by its audio constant


def test_every_sound_constant_the_code_plays_ships():
    """Each ``sfx.NAME`` the code plays is a shipped sound, and every
    shipped sound is played somewhere."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path("py_exodus").rglob("*.py")
                     if p.name != "audio.py")
    # (sfx.SONG_* are the original's song numbers: music, not sounds.)
    used = {getattr(sfx, n) for n in re.findall(r"\bsfx\.(?!SONG_)([A-Z][A-Z0-9_]+)\b", text)}
    assert used <= set(sfx.SOUND_EFFECTS)
    used |= {sfx.attack_sound(n) for n in range(4)}  # combat_screen: attack_sound(slot)
    used |= {spell_sound(s) for s in Spell}  # spell_cast_sounds
    assert used == set(sfx.SOUND_EFFECTS)


def test_the_sounds_without_dice_never_change():
    """Sample for sample what they were as WAV files (compared one by one
    2026-12-27, when the files went)."""
    digest = hashlib.sha256()
    for sound in CATALOGUE.values():
        if sound.shipped and not sound.dice:
            digest.update(sound_effects.samples(sound.name).astype("<i2").tobytes())
    assert digest.hexdigest() == (
        "80218d3f17f9e74a97dae7ceff2632f24fcfd9356435446c06fbaab14510fb78")


def test_dice_make_every_take_its_own_and_only_where_the_original_had_them():
    for sound in CATALOGUE.values():
        takes = {tuple(sound_effects.flips_for(sound, random.Random(n))[0]) for n in range(4)}
        assert (len(takes) > 1) == sound.dice, sound.name


def test_a_sounds_length_is_known_without_making_it():
    for name in (sfx.HIT, sfx.VICTORY, sfx.WALK):
        assert sfx.sound_length(name) == len(sound_effects.samples(name)) / SAMPLE_RATE
    assert sfx.sound_length("no such sound") == 0.0


def _made(am, names, seconds=30.0):
    """Wait for the maker's thread to have takes of ``names`` ready."""
    end = time.monotonic() + seconds
    while not set(names) <= set(am._takes) and time.monotonic() < end:
        time.sleep(0.005)
    assert set(names) <= set(am._takes)


def test_the_game_makes_them_on_a_thread_and_a_fresh_take_for_each_play(monkeypatch):
    """The sounds asked for before they are made are left out; then each
    play of one with dice is another take, the rest play the same Sound
    again, and the game's dice are never touched."""
    few = {n: CATALOGUE[n] for n in (sfx.INTRO_STATIC, sfx.ERROR, sfx.HIT)}
    monkeypatch.setattr(sound_effects, "CATALOGUE", few)
    am = AudioManager(enabled=False)
    am._ensure_mixer = lambda: True
    am.enabled = True
    played = []
    am._make_sound = lambda name, take: SimpleNamespace(
        set_volume=lambda v: None, get_length=lambda: 0.0,
        play=lambda: played.append((name, take.tobytes())))
    assert not am.play_sfx(sfx.HIT)
    random.seed(5)
    dice = random.getstate()
    am.make_sounds()
    _made(am, few)
    for _ in range(3):
        _made(am, [sfx.HIT])
        length = len(am._takes[sfx.HIT]) / SAMPLE_RATE
        assert am.sfx_length(sfx.HIT) == length
        assert am.play_sfx(sfx.HIT) and am.play_sfx(sfx.ERROR)
        am.update()
    assert random.getstate() == dice
    assert len({t for n, t in played if n == sfx.HIT}) == 3
    assert len({t for n, t in played if n == sfx.ERROR}) == 1


def test_the_title_dissolves_are_made_with_their_picture():
    """One sound each for the whole dissolve, never skipped."""
    assert sfx.LIVE_SOUNDS == {sfx.INTRO_DISSOLVE_1, sfx.INTRO_DISSOLVE_2}
    for name in sfx.LIVE_SOUNDS:
        assert name not in sfx.PLAY_IF_IDLE


def test_a_sound_made_as_it_plays_keeps_the_one_at_a_time_rules(mixer):
    import numpy as np

    am = mixer.am
    am._make_sound = lambda name, samples: _Snd(mixer.log, name)
    am.play_sfx(sfx.HIT)
    assert am.play_samples(sfx.INTRO_DISSOLVE_1, np.zeros(100, dtype=np.int16))
    assert mixer.played() == [sfx.HIT]  # waits its turn
    mixer.tick(0.2)
    assert mixer.played() == [sfx.HIT, sfx.INTRO_DISSOLVE_1]
    am.sfx_on = False
    assert not am.play_samples(sfx.INTRO_DISSOLVE_2, np.zeros(100, dtype=np.int16))


def test_samples_become_a_sound_of_their_length():
    import numpy as np

    from py_exodus.speaker import SAMPLE_RATE

    try:
        pygame.mixer.init()
    except pygame.error:
        pytest.skip("no audio device")
    try:
        am = AudioManager(enabled=False)
        snd = am._make_sound("x", np.zeros(SAMPLE_RATE // 2, dtype=np.int16))
        assert snd.get_length() == pytest.approx(0.5, abs=0.01)
    finally:
        pygame.mixer.quit()


@pytest.mark.parametrize("name, flips, ms", [
    ("u3_error", 16, 101), ("u3_what", 48, 86), ("u3_forcefield", 128, 65),
    ("u3_cannon", 251, 172), ("u3_fail", 160, 70), ("u3_swoosh", 161, 160),
    ("u3_hit", 255, None), ("u3_step", 8, None), ("u3_walk", 16, None), ("u3_ride", 24, None),
    ("u3_attack1", 636, 378), ("u3_attack4", 636, 415), ("u3_level_up", 6784, 2426),
    ("u3_monster_spell", 6784, 1365), ("u3_victory", 11872, 3718),
    ("u3_combat_start", 5512, 3485), ("u3_siren", 2560, 3939),
    ("u3_spell_a", 5408, None), ("u3_spell_p", 6608, None), ("u3_intro_static", 1280, None),
])
def test_each_sound_has_the_originals_flips_and_length(name, flips, ms):
    """The flip counts are the original routines' (e.g. $FF: 16, $FD(X,Y):
    106 * Y, the siren 128 x 20); those without dice last exactly as
    long as the original's cycle counts make them (checked against
    renders of the original code: 0 cycles apart, flip for flip)."""
    got, length = sound_effects.flips_for(CATALOGUE[name])
    assert len(got) == flips
    if ms is not None:
        assert round(length / CLOCK_HZ * 1000) == pytest.approx(ms, abs=1)


def test_the_warble_is_cycle_exact():
    """$FD($E0,$06), flip by flip: the first gaps of the duty sweep (d1 =
    $E0 passes high, d2 = 1 low), in CPU cycles; these matched a render of
    the original routine with 0 cycles' difference over every flip."""
    sp = sound_effects.Speaker(random.Random(0))
    sound_effects.sfx_warble(sp, 0xE0, 6)
    gaps = [b - a for a, b in zip(sp.flips, sp.flips[1:4])]
    assert gaps == [44, 1167, 44]


# --- One sound at a time, never late; long warbles pause the music -----------


class _Channel:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def stop(self):
        self.log.append(("stop", self.name))


class _Snd:
    LENGTHS = {sfx.WALK: 0.05, sfx.RIDE: 0.09, sfx.HIT: 0.14, sfx.FAIL: 0.07,
               sfx.SWOOSH: 0.16, sfx.CANNON: 0.17, sfx.ERROR: 0.1, sfx.WHAT: 0.09,
               sfx.STEP: 0.005, sfx.FORCE_FIELD: 0.065,
               sfx.INTRO_DISSOLVE_1: 6.62, sfx.INTRO_DISSOLVE_2: 5.63,
               sfx.INTRO_STATIC: 0.57, **{attack_sound(n): 0.4 for n in range(4)}}

    def __init__(self, log, name):
        self.log, self.name = log, name

    def set_volume(self, v):
        pass

    def play(self):
        self.log.append(("sfx", self.name))
        return _Channel(self.log, self.name)

    def get_length(self):
        return self.LENGTHS.get(self.name, 3.0)  # the warbles: seconds long


class _Music:
    def __init__(self, log):
        self.log = log
        self.busy = False
        self.paused = False

    def get_busy(self):
        return self.busy and not self.paused

    def stop(self):
        self.log.append(("music", "stop"))
        self.busy = self.paused = False

    def load(self, path):
        self.log.append(("music", "load " + Path(path).stem))

    def set_volume(self, v):
        pass

    def play(self, loops=-1):
        self.log.append(("music", "play"))
        self.busy, self.paused = True, False

    def pause(self):
        self.log.append(("music", "pause"))
        self.paused = True

    def unpause(self):
        self.log.append(("music", "unpause"))
        self.paused = False


@pytest.fixture
def mixer(monkeypatch):
    """An AudioManager over a fake mixer and clock: ``tick(s)`` advances the
    clock and runs one frame (``update``); ``log`` records what plays."""
    log: list[tuple[str, str]] = []
    clock = [100.0]
    music = _Music(log)
    monkeypatch.setattr(sfx.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(pygame.mixer, "music", music)
    am = AudioManager(enabled=False)
    am._ensure_mixer = lambda: True
    am._mixer_initialized = True
    am.enabled = True
    am._sfx_cache = {n: _Snd(log, n) for n in sfx.SOUND_EFFECTS}

    def tick(seconds=1 / 60):
        clock[0] += seconds
        am.update()

    def played():
        return [n for kind, n in log if kind == "sfx"]

    return SimpleNamespace(am=am, log=log, tick=tick, played=played, music=music, clock=clock)


def test_one_event_plays_in_order_one_after_another(mixer):
    """A cast and a hit per target, asked for in one frame: one event, in
    order, each after the last ends."""
    am, tick = mixer.am, mixer.tick
    for name in (spell_sound(Spell.NOXUM), sfx.HIT, sfx.HIT):
        am.play_sfx(name)
    assert mixer.played() == ["u3_spell_k"]
    tick(2.0)
    assert mixer.played() == ["u3_spell_k"]
    tick(1.05)
    assert mixer.played() == ["u3_spell_k", sfx.HIT]
    tick(0.15)
    assert mixer.played() == ["u3_spell_k", sfx.HIT, sfx.HIT]


def test_a_later_event_waits_only_briefly_then_is_dropped(mixer):
    am, tick = mixer.am, mixer.tick
    am.play_sfx(sfx.CANNON)  # 0.17 s
    tick()
    am.play_sfx(sfx.HIT)  # waits for the cannon: in time
    tick(0.2)
    assert mixer.played() == [sfx.CANNON, sfx.HIT]
    tick(0.5)
    am.play_sfx(spell_sound(Spell.MITTAR))  # 3 s
    tick()
    am.play_sfx(sfx.HIT)  # a new event: too late by the time the warble ends
    am.play_sfx(sfx.FAIL)  # same frame as that hit: its event, dropped with it
    tick(1.0)
    tick(2.5)
    tick(1.0)
    assert mixer.played() == [sfx.CANNON, sfx.HIT, spell_sound(Spell.MITTAR)]
    assert not am._sfx_queue


def test_footsteps_never_wait(mixer):
    """Steps quicker than their ticks (autoplay on horseback) skip the
    ticks rather than queue them."""
    am, tick = mixer.am, mixer.tick
    for _ in range(20):
        am.play_sfx(sfx.RIDE)  # 0.09 s of ticks a step...
        tick(0.08)  # ...a step every 0.08 s
    played = mixer.played()
    assert set(played) == {sfx.RIDE}
    assert 8 <= len(played) <= 11
    assert not am._sfx_queue
    tick(0.2)
    am.play_sfx(sfx.HIT)
    assert am.play_sfx(sfx.WALK) is True  # the same event: lava, then the step
    tick(0.2)
    tick(0.2)
    assert mixer.played()[-2:] == [sfx.HIT, sfx.WALK]


def test_a_long_warble_cuts_in_rather_than_wait(mixer):
    """VICTORY! as the last cast still plays: the cast stops, its hits are
    dropped, the fanfare plays at once."""
    am, tick = mixer.am, mixer.tick
    am.play_sfx(spell_sound(Spell.NOXUM))
    am.play_sfx(sfx.HIT)
    tick(0.5)
    am.play_sfx(sfx.VICTORY)
    assert ("stop", "u3_spell_k") in mixer.log
    assert mixer.played() == ["u3_spell_k", sfx.VICTORY]
    tick(3.5)
    assert mixer.played() == ["u3_spell_k", sfx.VICTORY]


def test_autoplay_combat_never_falls_behind(mixer):
    """A sound every 0.1 s for 30 s: nothing ever waits longer than the
    window, and the queue never builds up."""
    am, tick = mixer.am, mixer.tick
    names = [spell_sound(Spell.MITTAR), sfx.HIT, sfx.SWOOSH, sfx.FAIL, sfx.MONSTER_SPELL,
             attack_sound(0), sfx.WALK, sfx.CANNON]
    for i in range(300):
        am.play_sfx(names[i % len(names)])
        assert len(am._sfx_queue) <= 5  # what waits is never older than the window
        tick(0.1)
    tick(10.0)
    assert not am._sfx_queue


def test_a_long_warble_pauses_the_music_and_it_resumes_where_it_was(mixer):
    """User ruling 2026-12-01: the music pauses (not restarts) for exactly
    as long as the warble; the hits after it play over the music."""
    am, tick, log = mixer.am, mixer.tick, mixer.log
    am.play_music("combat")
    am.play_sfx(spell_sound(Spell.NOXUM))  # 3 s
    am.play_sfx(sfx.HIT)
    am.play_sfx(sfx.HIT)
    assert log[-2:] == [("sfx", "u3_spell_k"), ("music", "pause")]
    assert am.music_busy()  # paused counts as playing: the View waits
    assert am.play_music("combat") is True  # re-asserting it keeps the pause
    assert ("music", "load Combat") in log and log.count(("music", "play")) == 1
    tick(2.9)
    assert mixer.music.paused
    tick(0.2)
    assert not mixer.music.paused
    assert log[-2:] == [("music", "unpause"), ("sfx", sfx.HIT)]
    tick(0.15)
    assert log[-1] == ("sfx", sfx.HIT)
    assert log.count(("music", "pause")) == 1


def test_short_sounds_play_over_the_music(mixer):
    am, tick = mixer.am, mixer.tick
    am.play_music("wander")
    for name in (sfx.WALK, sfx.HIT, sfx.SWOOSH, sfx.FAIL, sfx.ERROR, sfx.WHAT, sfx.FORCE_FIELD,
                 sfx.CANNON, sfx.STEP, attack_sound(3), sfx.INTRO_STATIC):
        am.play_sfx(name)
        tick(1.0)
    assert ("music", "pause") not in mixer.log


def test_the_pausing_sounds_are_the_long_warbles():
    long = {sfx.COMBAT_START, sfx.VICTORY, sfx.LEVEL_UP, sfx.SHRINE, sfx.EVOCARE, sfx.MOONGATE,
            sfx.HEAL, sfx.MONSTER_SPELL, sfx.SIREN, *(spell_sound(s) for s in Spell)}
    assert sfx.PAUSES_MUSIC == long
    for sound in CATALOGUE.values():
        if sound.shipped:
            assert (sound.name in long) == (sfx.sound_length(sound.name) > 1.0), sound.name


def test_a_new_track_under_a_warble_waits_then_plays(mixer):
    """The fanfare starts as VICTORY! plays: it waits out the warble, then
    plays; nothing stays paused."""
    am, tick = mixer.am, mixer.tick
    am.play_music("combat")
    am.play_sfx(sfx.VICTORY)
    am.play_music("fanfare", loops=0)
    assert mixer.music.paused
    tick(3.1)
    assert not mixer.music.paused and mixer.music.busy


@pytest.mark.parametrize("how", ["clear", "sound_off", "stop_music"])
def test_nothing_stays_paused(mixer, how):
    """A screen change (clear_sfx), sound off, or the music stopped while a
    warble plays: the warble stops, nothing waits, and the music is never
    left paused; music stopped stays stopped."""
    am, tick = mixer.am, mixer.tick
    am.play_music("towns")
    am.play_sfx(sfx.HEAL)
    am.play_sfx(sfx.HIT)
    assert mixer.music.paused
    if how == "clear":
        am.clear_sfx()
        assert ("stop", sfx.HEAL) in mixer.log
        assert not mixer.music.paused and mixer.music.busy
    elif how == "sound_off":
        am.enabled = False
        am.stop_music()
        assert ("stop", sfx.HEAL) in mixer.log
        assert not am.play_sfx(sfx.HIT)
    else:
        am.stop_music()
    assert not am._sfx_queue or how == "stop_music"
    tick(10.0)
    assert am._music_paused_until is None
    assert mixer.played() == [sfx.HEAL] + ([sfx.HIT] if how == "stop_music" else [])
    if how != "clear":
        assert not mixer.music.busy
        assert ("music", "unpause") not in mixer.log or how == "sound_off"


def test_a_new_screen_starts_with_no_sound_left_over(pygame_setup, asset_mgr, mixer):
    """The state machine clears the sound effects on every screen change,
    before the new screen's own (COMBAT START) begin."""
    from py_exodus.screens.base import BaseScreen
    from py_exodus.state_machine import StateMachine

    class Quiet(BaseScreen):
        pass

    sm = StateMachine(asset_mgr=asset_mgr, audio=mixer.am)
    mixer.am.play_sfx(sfx.SIREN)
    mixer.am.play_sfx(sfx.HIT)
    sm.set_screen(Quiet())
    assert ("stop", sfx.SIREN) in mixer.log and not mixer.am._sfx_queue
    mixer.am.play_sfx(sfx.SHRINE)
    sm.push_screen(Quiet())
    assert ("stop", sfx.SHRINE) in mixer.log
    mixer.am.play_sfx(sfx.EVOCARE)
    sm.pop_screen()
    assert ("stop", sfx.EVOCARE) in mixer.log
    mixer.tick(10.0)
    assert mixer.played() == [sfx.SIREN, sfx.SHRINE, sfx.EVOCARE]


def test_skipping_the_intro_stops_its_dissolve(pygame_setup, asset_mgr, mixer):
    """The first dissolve's sound plays once, as one sound; a key that
    skips to the View cuts it off and leaves nothing waiting."""
    from py_exodus.screens.intro import IntroScreen
    from py_exodus.state_machine import StateMachine

    mixer.am._make_sound = lambda name, samples: _Snd(mixer.log, name)
    sm = StateMachine(asset_mgr=asset_mgr, audio=mixer.am)
    intro = IntroScreen(asset_mgr=asset_mgr, audio=mixer.am)
    sm.set_screen(intro)
    sm.render = lambda *a: None
    surf = pygame.Surface((960, 600))
    for _ in range(240):  # into the first dissolve
        intro.render(surf)
        sm.update(1 / 60)
        mixer.tick()
    assert mixer.played() == [sfx.INTRO_DISSOLVE_1]
    assert mixer.am.sfx_busy()
    mixer.am.play_sfx(sfx.INTRO_STATIC)  # waiting as the key comes
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" "))
    for _ in range(5):
        sm.update(1 / 60)
    assert intro.in_view  # the View: the intro's own next screen
    assert not mixer.am._sfx_queue
    assert ("stop", sfx.INTRO_DISSOLVE_1) in mixer.log
    assert not mixer.am.sfx_busy()
    mixer.tick(10.0)
    assert mixer.played() == [sfx.INTRO_DISSOLVE_1]


# --- The dungeon ------------------------------------------------------------


def _dungeon(tile, party, rng=None):
    from py_exodus.world.dungeon import DungeonState

    dmap = DungeonMap(id=99, name="T", width=16, height=16, levels=8)
    dmap.tiles = [
        [[DungeonTile.WALL if x in (0, 15) or y in (0, 15) else DungeonTile.NOTHING
          for x in range(16)] for y in range(16)]
        for _ in range(8)
    ]
    dmap.level_texts = [""] * 8
    dmap.set_tile(5, 4, 0, tile)
    return DungeonState(dmap, 5, 5, 0, Direction.NORTH, party=party,
                        rng=rng or random.Random(1), random_encounters=False)


def test_gremlins_chirp(cues):
    """GREMLINS!: $FA ($910A)."""
    state = _dungeon(DungeonTile.GREMLINS, _party(_member(food=150)))
    state.move_forward()
    assert cues.played == [sfx.FAIL]


def test_the_strange_wind_is_silent(cues):
    """STRANGE WIND!: no sound in the original."""
    state = _dungeon(DungeonTile.WIND_TRAP, _party())
    state.move_forward()
    assert cues.played == []


def test_the_trap_ticks_then_hits_each_member(cues):
    """ARGH!! A TRAP!!: one $F6 tick ($8F5B), then the bomb trap's $F7 for
    each living member ($5BB9)."""
    rng = random.Random()
    rng.randint = lambda a, b: b  # the disarm roll fails; full damage
    party = _party(_member("A", hp=300), _member("B", hp=300))
    state = _dungeon(DungeonTile.PIT_TRAP, party, rng)
    state.move_forward()
    assert cues.played == [sfx.STEP, sfx.HIT, sfx.HIT]


def test_the_damage_fountain_and_the_mark_hit(cues):
    """YUCK! HORRIBLE! ($905A) and IT LEFT A MARK! ($91B2): $F7."""
    state = _dungeon(DungeonTile.FOUNTAIN_ACID, _party(_member(hp=300)))
    state.x, state.y = 5, 4
    state.drink_fountain(0)
    assert cues.played == [sfx.HIT]
    cues.played.clear()
    state.dmap.set_tile(5, 4, 0, DungeonTile.MARK_KINGS)
    state.touch_mark(0)
    assert cues.played == [sfx.HIT]


def test_a_dead_member_at_the_fountain_buzzes(cues):
    """CAN'T!: $FF ($8FF4)."""
    from py_exodus.constants import Status

    dead = _member(hp=300)
    dead.status = Status.DEAD
    state = _dungeon(DungeonTile.FOUNTAIN_ACID, _party(dead, _member("B")))
    state.x, state.y = 5, 4
    state.drink_fountain(0)
    assert cues.played == [sfx.ERROR]


def test_walking_the_dungeon_is_quiet_and_a_wall_buzzes(pygame_setup):
    """The original's dungeon steps are silent; a wall is INVALID MOVE!'s
    $FF ($8CE1)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen

    dmap = _dungeon(DungeonTile.NOTHING, _party()).dmap
    rec = Recorder()
    scr = DungeonScreen(party=_party(), dungeon_map=dmap, audio=rec, start_x=5,
                        start_y=5, start_z=0, start_dir=Direction.NORTH)
    scr.state.random_encounters_enabled = False
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert rec.played == []
    scr.state.y = 1
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert rec.played == [sfx.ERROR]


# --- Chests -------------------------------------------------------------------


def test_chest_trap_evaded_chirps_and_the_booty_is_silent(cues, monkeypatch):
    """TRAP EVADED!: $FA ($5C34)."""
    from py_exodus.world import chests

    rolls = iter([0, 0])  # a trap; the disarm roll succeeds
    monkeypatch.setattr(chests.random, "randrange", lambda n: next(rolls, 0))
    party = _party()
    chests.open_chest(party, party.members[0])
    assert cues.played == [sfx.FAIL]


def test_bomb_trap_hits_each_living_member(cues, monkeypatch):
    """BOMB TRAP!: $F7 per living member ($5BB9)."""
    from py_exodus.world import chests

    monkeypatch.setattr(chests, "steal_disarm_fails", lambda m: True)
    rolls = iter([0, 2, 2])  # a trap; the type roll: 2 & 2 & 3 = bomb
    monkeypatch.setattr(chests.random, "randrange", lambda n: next(rolls, 0))
    party = _party(_member("A"), _member("B"))
    chests.open_chest(party, party.members[0])
    assert cues.played == [sfx.HIT, sfx.HIT]


# --- The surface ------------------------------------------------------------------


@pytest.fixture
def overworld(pygame_setup, asset_mgr):
    from py_exodus.screens.overworld import OverworldScreen

    def make(x, y, party=None):
        rec = Recorder()
        scr = OverworldScreen(party=party or _party(), map_id=0, asset_mgr=asset_mgr,
                              audio=rec, start_x=x, start_y=y, random_encounters=False)
        scr.party.x, scr.party.y = x, y
        scr.creatures = []
        scr._check_moongates = lambda: None
        for m in scr.party.members:
            m.food_tenths = 9
        return scr, rec

    return make


def test_lava_swooshes_burns_then_walks(overworld, cues):
    """The step onto lava: $F8 ($717B), $F7 for each member it burns (the
    Mark of Fire spares, $71A4), then the step's two ticks ($710A)."""
    marked = _member("Marked")
    marked.marks[1] = 1
    scr, rec = overworld(49, 35, _party(_member("Bare"), marked))  # lava at (50, 35)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, unicode=""))
    assert (scr.party.x, scr.party.y) == (50, 35)
    assert cues.played == [sfx.SWOOSH, sfx.HIT]
    assert rec.played == [sfx.WALK]


def test_a_step_ticks_twice_on_foot_and_thrice_on_horseback(overworld, monkeypatch):
    """$710A-$7130: two $F6 ticks a step, three on a horse; a ship sails
    silently; a blocked step is INVALID MOVE!'s $FF ($5209)."""
    for transport, sound in ((Transport.FOOT, [sfx.WALK]), (Transport.HORSE, [sfx.RIDE])):
        scr, rec = overworld(49, 35)
        scr.party.transport = transport
        # South onto grass (49, 36); east is lava.
        scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, unicode=""))
        assert (scr.party.x, scr.party.y) == (49, 36)
        assert rec.played == sound
    import py_exodus.screens.overworld as ow

    scr, rec = overworld(49, 35)
    monkeypatch.setattr(ow, "can_move_to", lambda *a, **k: False)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, unicode=""))
    assert (scr.party.x, scr.party.y) == (49, 35)
    assert rec.played[:1] == [sfx.ERROR]


def test_the_force_field_buzzes_and_strikes(asset_mgr, cues):
    """$FC ($7143), then $F7 for the member struck ($716D)."""
    from py_exodus.world import tile_effects

    party = _party(_member(hp=300))
    energy = asset_mgr.get_tile_by_name("energy_field")
    assert tile_effects.apply_force_field_strike(party, energy)
    assert cues.played == [sfx.FORCE_FIELD, sfx.HIT]


def test_a_death_is_silent(cues):
    """The original has no death cry."""
    party = _party(_member("Ann", "F", hp=10), _member("Bob", "M", hp=10), _member("Cy", "O", hp=10))
    for m in party.members:
        m.apply_damage(20, True)
        m.apply_damage(20, True)
    assert cues.played == []


def test_starving_hits(cues):
    """STARVING!: $F7 ($749F)."""
    party = _party(_member(food=0, hp=300))
    party.members[0].food_tenths = 0
    party.members[0].food = 0
    party.age_chars()
    assert cues.played == [sfx.HIT]


def test_a_failed_theft_chirps(cues):
    """WATCH OUT!: $FA ($6643)."""
    from py_exodus import special_commands

    rng = random.Random()
    rolls = iter([255, 0])  # StealDisarmFail fails; then the guards (& 3 == 0)
    rng.randrange = lambda n: next(rolls)
    party = _party()
    special_commands.do_steal(party, party.members[0], 5, 5, Direction.NORTH, None, rng=rng)
    assert cues.played == [sfx.FAIL]


def test_unlock_is_silent(asset_mgr, cues):
    """Unlock: no sound in the original."""
    from py_exodus.assets import TileDef
    from py_exodus.world import doors

    class _Map:
        width = height = 4

        def __init__(self):
            self.t = {(1, 1): TileDef(index=46, name="locked_door", rule="locked_door")}

        def get_tile(self, x, y):
            return self.t.get((x, y), TileDef(index=8, name="floor", rule="floors"))

        def set_tile(self, x, y, t):
            self.t[(x, y)] = t

    member = _party(_member(keys=1)).members[0]
    assert doors.unlock_door(_Map(), 1, 1, member)
    assert cues.played == []


def test_the_broadside_fires_with_the_falling_sweep(overworld):
    """Fire: $FB ($5A02) as the ball leaves."""
    scr, rec = overworld(49, 35)
    scr._fire_cannons(Direction.NORTH)
    assert rec.played[:1] == [sfx.CANNON]


def test_the_whirlpool_sirens(overworld):
    """A whirlpool takes the ship: the siren ($75DA). The far shore has no
    moongate: $7782 draws the map and returns before $778F."""
    scr, rec = overworld(49, 35)
    scr._load_world_map = lambda: None
    scr._play_overworld_music = lambda: None
    scr.autosave = lambda: None
    scr.party.transport = Transport.SHIP
    scr.whirlpool = Whirlpool(49, 35)
    scr._check_whirlpool_engulf()
    assert rec.played == [sfx.SIREN]


def test_a_moongate_warbles(pygame_setup, asset_mgr, monkeypatch):
    """Stepping into a moongate: $FD($C0,$20), the party moves by the
    moon's phase, $FD($C0,$20) ($6DCD -> $778F)."""
    from py_exodus.screens.overworld import OverworldScreen

    rec = Recorder()
    scr = OverworldScreen(party=_party(), map_id=0, asset_mgr=asset_mgr, audio=rec,
                          start_x=10, start_y=10, random_encounters=False)
    scr.party.x, scr.party.y = 10, 10
    scr.game_map.moongates = [SimpleNamespace(x=10, y=10, phase=0),
                              SimpleNamespace(x=20, y=20, phase=1)]
    monkeypatch.setattr(type(scr), "trammel_phase", property(lambda self: 0))
    monkeypatch.setattr(type(scr), "felucca_phase", property(lambda self: 1))
    rec.played.clear()
    scr._check_moongates()
    assert (scr.party.x, scr.party.y) == (20, 20)
    assert rec.played == [sfx.MOONGATE]


def test_the_roster_beeps_only_at_a_refused_stat(pygame_setup, asset_mgr):
    """BOOT's one sound ($1D78): the $FE beep when a stat value is refused
    in Create a Character; its other refusals are silent."""
    text = Path("py_exodus/screens/roster_screen.py").read_text(encoding="utf-8")
    assert text.count("play_sfx(") == 1
    assert "play_sfx(sfx.WHAT)  # BOOT's one sound ($1D78): a stat value refused" in text


def test_the_shrine_warbles_its_blessing(overworld, monkeypatch):
    """SHAZAM!: the shrine's $FD($D8,$30) (SHNE $9612); too little gold is
    YOU CAN'T CHEAT THE GODS!'s $FF (SHNE $953C)."""
    from py_exodus.world import shrine

    scr, rec = overworld(49, 35)
    scr.shrine_member = 0
    for msg, sound in ((shrine.MSG_SHAZAM, [sfx.SHRINE]), (shrine.MSG_CHEAT, [sfx.ERROR]),
                       (shrine.MSG_BEGONE, [])):
        rec.played.clear()
        monkeypatch.setattr(shrine, "offer", lambda *a, _m=msg, **k: _m)
        scr._shrine_offer("1")
        assert rec.played == sound


# --- Combat and spells ---------------------------------------------------------------


def test_each_spell_has_its_letters_sound():
    """$5806: the sparkle's length and the warble's pitch follow the
    letter, A-P, the same in both books."""
    assert spell_sound(Spell.REPOND) == spell_sound(Spell.PONTORI) == "u3_spell_a"
    assert spell_sound(Spell.UNSPEAKABLE) == "u3_spell_p"
    assert {spell_sound(s) for s in Spell} == {f"u3_spell_{c}" for c in "abcdefghijklmnop"}
    assert spell_sound("MITTAR") is None


def test_a_cast_works_fails_or_is_refused():
    """A cast that ran is its letter's sound, then FAILED!'s $FA ($57FD) or
    an $F7 per target struck; M.P. TOO LOW! is $FF ($5407); a cast in
    the wrong place is FAILED! alone; a cancelled direction is silent."""
    b = spell_sound(Spell.MITTAR)
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.MITTAR, hit=True)) == [b, sfx.HIT]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.MITTAR)) == [b]
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR)) == [b, sfx.FAIL]
    assert spell_cast_sounds(SpellResult(
        success=False, spell=Spell.MITTAR, executed=False,
        message="Thou dost not have enough magic points!")) == [sfx.ERROR]
    assert spell_cast_sounds(SpellResult(
        success=False, spell=Spell.MITTAR, executed=False,
        message="Thou must indicate a direction to cast the spell!")) == []
    assert spell_cast_sounds(SpellResult(
        success=False, spell=Spell.DAG_ACRON, executed=False, message="NOT HERE!")) == [sfx.FAIL]
    assert spell_cast_sounds(SpellResult(
        success=False, spell=Spell.ALCORT, executed=False,
        message="Hero is not poisoned.")) == [spell_sound(Spell.ALCORT), sfx.FAIL]
    assert spell_cast_sounds(SpellResult(success=True), Spell.SANCTU) == [spell_sound(Spell.SANCTU)]


def test_fal_divi_sounds_its_own_cast_then_the_cleric_spells():
    """Fal Divi ($5576): its own sparkle and warble, then the cleric
    spell's cast."""
    res = SpellResult(success=True, spell=Spell.SANCTU)
    assert spell_cast_sounds(res, Spell.FAL_DIVI) == [spell_sound(Spell.FAL_DIVI), spell_sound(Spell.SANCTU)]
    low = SpellResult(success=False, spell=Spell.FAL_DIVI, message="M.P. too low!")
    assert spell_cast_sounds(low, Spell.FAL_DIVI) == [spell_sound(Spell.FAL_DIVI), sfx.ERROR]


def test_an_area_spell_hits_once_per_monster_struck():
    """$55BB / $5627: an $F7 for each monster struck, in turn."""
    k = spell_sound(Spell.NOXUM)
    res = SpellResult(success=True, spell=Spell.NOXUM, targets_affected=3)
    assert spell_cast_sounds(res) == [k, sfx.HIT, sfx.HIT, sfx.HIT]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.NOXUM)) == [k]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.NECORP, targets_affected=3)) == [
        spell_sound(Spell.NECORP)]


def _combat(asset_mgr, rec=None, party=None):
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    return CombatScreen(party=party or _party(), combat_map=c_map, creature_tile="orc",
                        asset_mgr=asset_mgr, audio=rec or Recorder(), monster_count=1)


def test_a_monster_cast_warbles_then_strikes(monkeypatch, pygame_setup, asset_mgr):
    """A caster's spell: $FD($40,$40) ($847E) under the inverted board,
    then its blow: the swoosh ($F8) (combat.fx.monster_steps)."""
    from py_exodus.combat import arena as arena_mod
    from py_exodus.combat import fx
    from py_exodus.combat.resolver import AttackResolution

    scr = _combat(asset_mgr)
    arena = scr.arena
    monster = arena.monsters[0]
    monkeypatch.setattr(arena, "_figure_new_mon_position", lambda m: (0, False, None, (0, 0)))
    monkeypatch.setattr(arena_mod, "try_monster_magic_poke",
                        lambda *a, **k: AttackResolution(hit=False))
    steps = fx.monster_steps(arena._execute_single_monster_ai(monster))
    assert [s.sound for s in steps if s.sound][:2] == [sfx.MONSTER_SPELL, sfx.SWOOSH]
    assert next(s for s in steps if s.kind != "log").kind == "flash"


def test_a_combat_cast_plays_its_sound_then_its_hits_in_sequence(pygame_setup, asset_mgr, monkeypatch):
    """The cast's sound first; each monster struck then has its burst and
    $F7 in turn, after the cast sound has ended (LairWare BigDeath)."""
    from py_exodus.combat.arena import Action

    rec = Recorder()
    scr = _combat(asset_mgr, rec)
    scr.on_enter()
    rec.played.clear()
    spell_res = SpellResult(success=True, spell=Spell.NOXUM, targets_affected=2,
                            struck=[(5, 3), (6, 3)])
    monkeypatch.setattr(scr.arena, "execute_player_action",
                        lambda idx, action: SimpleNamespace(
                            success=True, spell_res=spell_res, attack_res=None,
                            attack_refused=False, dying=[]))
    monkeypatch.setattr(scr, "_complete_pending_action", lambda: setattr(scr, "_anim_stage", None))
    scr._execute_action(Action.cast(Spell.NOXUM))
    k = spell_sound(Spell.NOXUM)
    assert rec.played == [k]
    scr.update(sfx.sound_length(k) + 0.01)
    assert rec.played == [k, sfx.HIT]
    scr.update(1.0)
    assert rec.played == [k, sfx.HIT, sfx.HIT]


def test_a_monster_blow_swooshes_hits_then_pilfers():
    """LairWare afternext (UltimaSpellCombat.c:1196-1232): Poison or Pilfer
    first, -POISONED! or -PILFERRED!'s $FA, then the swoosh ($F8), then
    $F7 with the burst when the blow lands."""
    from py_exodus.combat import fx
    from py_exodus.combat.arena import MonsterTurnResult
    from py_exodus.combat.resolver import AttackResolution

    def sounds(ares):
        r = MonsterTurnResult("attack", (5, 3), attack_res=ares,
                              fx="melee", target_pos=(5, 4))
        return [s.sound for s in fx.monster_steps(r) if s.sound]

    assert sounds(AttackResolution(hit=True)) == [sfx.SWOOSH, sfx.HIT]
    assert sounds(AttackResolution(hit=True, poisoned=True)) == [sfx.FAIL, sfx.SWOOSH, sfx.HIT]
    assert sounds(AttackResolution(hit=False)) == [sfx.SWOOSH]


def test_a_member_attacks_with_their_slots_warble(pygame_setup, asset_mgr, monkeypatch):
    """ATTACK: $FD($E0 + 8 * slot, $06) ($81C2), then $F7 on a hit ($82A9)."""
    from types import SimpleNamespace

    from py_exodus.combat.arena import Action
    from py_exodus.combat.resolver import AttackResolution

    rec = Recorder()
    scr = _combat(asset_mgr, rec, _party(_member("A"), _member("B")))
    scr.on_enter()
    rec.played.clear()
    monkeypatch.setattr(scr.arena, "execute_player_action",
                        lambda idx, action: SimpleNamespace(
                            success=True, spell_res=None, attack_refused=False, dying=[],
                            attack_res=AttackResolution(hit=True, target_pos=(5, 4))))
    scr.arena.active_party_member_idx = 1
    monkeypatch.setattr(scr, "_complete_pending_action", lambda: setattr(scr, "_anim_stage", None))
    scr._execute_action(Action.attack(Direction.NORTH))
    assert rec.played == ["u3_attack2"]  # $F7 waits for the warble and the burst
    scr.update(sfx.sound_length("u3_attack2") + 0.01)
    assert rec.played == ["u3_attack2", sfx.HIT]


def test_combat_opens_once_a_move_walks_and_a_bump_buzzes(pygame_setup, asset_mgr, monkeypatch):
    """The fight opens with the original's warbles ($7F59), once even when
    the screen is re-entered; a move is two ticks ($7C8B) and a refused
    one INVALID MOVE!'s $FF ($809E)."""
    from py_exodus.combat.arena import Action

    rec = Recorder()
    scr = _combat(asset_mgr, rec)
    scr.on_enter()
    scr.on_enter()
    assert rec.played == [sfx.COMBAT_START]
    rec.played.clear()
    pos = scr.arena.player_positions[0]
    free = next(d for d in (Direction.NORTH, Direction.SOUTH, Direction.EAST, Direction.WEST)
                if scr.arena.combat_map.get_tile(pos[0] + d.dx, pos[1] + d.dy) is not None
                and not any((m.x, m.y) == (pos[0] + d.dx, pos[1] + d.dy) for m in scr.arena.monsters))
    scr._execute_action(Action.move(free))
    assert rec.played[0] == sfx.WALK  # then the monsters' turns, if any
    scr.flush_animations()
    rec.played.clear()
    real = scr.arena.execute_player_action

    def refused(idx, action):
        res = real(idx, action)
        res.success = False
        return res

    monkeypatch.setattr(scr.arena, "execute_player_action", refused)
    scr._execute_action(Action.move(free))
    assert rec.played[0] == sfx.ERROR


def test_the_wrong_card_is_a_hit():
    """INSERT the wrong card: $F7 ($6252)."""
    text = Path("py_exodus/screens/final.py").read_text(encoding="utf-8")
    assert 'play_sfx(sfx.HIT)  # the wrong card, UltimaMisc.c:2335' in text


# --- The error buzz ($FF) and the WHAT? beep ($FE) -------------------------------


def _press(screen, key, uni=""):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=uni))


def test_board_what_and_fire_on_foot_buzz(overworld):
    """<-WHAT? (What2): $FF ($520F -> $5207)."""
    scr, rec = overworld(49, 35)
    _press(scr, pygame.K_b, "b")
    assert rec.played == [sfx.ERROR]
    rec.played.clear()
    _press(scr, pygame.K_f, "f")
    assert rec.played == [sfx.ERROR]


def test_descend_klimb_and_ignite_buzz_on_the_surface(overworld):
    """<-WHAT? and NOT HERE!: $FF ($5207)."""
    scr, rec = overworld(49, 35)
    for key, uni in ((pygame.K_d, "d"), (pygame.K_k, "k"), (pygame.K_i, "i")):
        _press(scr, key, uni)
    assert rec.played == [sfx.ERROR] * 3


def test_enter_in_a_town_is_what(pygame_setup, asset_mgr):
    """Enter in a town: WHAT? and its $FE beep ($5889 -> $50F5)."""
    from py_exodus.screens.town import TownScreen

    rec = Recorder()
    scr = TownScreen(party=_party(), map_id=3, asset_mgr=asset_mgr, audio=rec,
                     start_x=32, start_y=32)
    scr.avatar_x, scr.avatar_y = 32, 32
    _press(scr, pygame.K_e, "e")
    assert rec.played == [sfx.WHAT]


def test_no_ladder_is_invalid_cmd(pygame_setup):
    """INVALID CMD!: $FF ($8CFA)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen

    dmap = _dungeon(DungeonTile.NOTHING, _party()).dmap
    rec = Recorder()
    scr = DungeonScreen(party=_party(), dungeon_map=dmap, audio=rec, start_x=5,
                        start_y=5, start_z=0, start_dir=Direction.NORTH)
    scr.state.random_encounters_enabled = False
    _press(scr, pygame.K_k, "k")
    assert rec.played == [sfx.ERROR]


def test_an_unusable_combat_letter_beeps_what(pygame_setup, asset_mgr):
    """NOT USABLE CMD!: the $FE beep ($816E)."""
    rec = Recorder()
    scr = _combat(asset_mgr, rec)
    scr.on_enter()
    rec.played.clear()
    scr._await_start_sfx = True  # the opening sound still plays:
    _press(scr, pygame.K_b, "b")
    assert rec.played == []  # no command is taken (user, 2026-12-20)
    scr._await_start_sfx = False
    _press(scr, pygame.K_b, "b")
    assert rec.played == [sfx.WHAT]


def test_hand_more_than_the_giver_has(cues):
    """Hand: NOT ENOUGH!'s $FF ($5D95)."""
    from py_exodus.screens.member_prompts import prompt_hand
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    party = _party(_member("A", food=10), _member("B", food=10))
    prompt_hand(log, party)
    for answer in ("1", "2", "F", "50"):
        log.submit_input(answer)
    assert "NOT ENOUGH!" in log.history[-1]
    assert cues.played == [sfx.ERROR]


def test_hand_amount_is_never_negative(cues):
    """Hand: "-5" hands 5 over (LW UInputNum's Absolute); it used to take 5
    from the taker, below zero and past the giver's cap."""
    from py_exodus.screens.member_prompts import prompt_hand
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    party = _party(_member("A", food=10), _member("B", food=2))
    prompt_hand(log, party)
    for answer in ("1", "2", "F", "-5"):
        log.submit_input(answer)
    assert (party.members[0].food, party.members[1].food) == (5, 7)


def test_readying_a_weapon_not_owned(cues, asset_mgr):
    """NOT OWNED!: $FF ($65B5 -> $5207)."""
    from py_exodus.screens.member_prompts import prompt_ready_weapon
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_ready_weapon(log, _party(), asset_mgr)
    log.submit_input("1")
    log.submit_input("P")
    assert "NOT OWNED!" in log.history[-1]
    assert cues.played == [sfx.ERROR]


def test_ztats_of_an_empty_slot(cues):
    from types import SimpleNamespace

    from py_exodus.screens.member_prompts import prompt_ztats
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_ztats(log, SimpleNamespace(inspect_index=None), _party())
    log.submit_input("3")
    assert cues.played == [sfx.ERROR]


def test_the_oracle_without_the_gold(cues):
    from types import SimpleNamespace

    from py_exodus.screens.vendor_dialog import OracleVendorDialog
    from py_exodus.ui.text_log import TextLog

    member = _member(gold=100)
    dialog = OracleVendorDialog(SimpleNamespace(vendor_type="oracle", items=[]), member, TextLog())
    dialog.init()
    dialog.set_response("5")
    assert member.gold == 100
    assert cues.played == [sfx.ERROR]


def test_digging_in_the_wrong_place(cues):
    """NOT HERE!: $FF ($521E -> $5207)."""
    from py_exodus import special_commands

    party = _party()
    assert special_commands.do_dig(party, party.members[0], 0, 0, None) == special_commands.NOT_HERE
    assert cues.played == [sfx.ERROR]


def test_insert_away_from_the_machine(cues):
    from types import SimpleNamespace

    from py_exodus.screens.final import prompt_insert_card
    from py_exodus.ui.text_log import TextLog

    party = _party()
    screen = SimpleNamespace(map_id=0, game_map=None, text_log=TextLog(), party=party)
    prompt_insert_card(screen, 1, 1)
    screen.text_log.handle_char("1")
    screen.text_log.handle_char("n")
    assert cues.played == [sfx.ERROR]


def test_chest_gold_overflowing(cues, monkeypatch):
    from py_exodus.world import chests

    monkeypatch.setattr(chests.random, "randrange", lambda n: 100 if n == 101 else 255)
    member = _member(gold=9990)
    chests.chest_booty(member)
    assert member.gold == 9999
    assert cues.played == [sfx.ERROR]
