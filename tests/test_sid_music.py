"""The selectable soundtrack (--music midi|sid) and the original's music
triggers.

User rulings 2026-12-01: the MIDI soundtrack stays the default; ``--music
sid`` plays the C64 original's SID music (Kenneth W. Arnold, 1983, only
that), rendered loop-exact by scripts/render_sid_music.py; and both play
where the original plays its music. The screens ask for the original's
song numbers (the C64's $58/$59, LairWare's gSongCurrent/gSongNext); each
trigger test names the C64 call site and the LairWare line.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest
import soundfile

from py_exodus import audio as sfx
from py_exodus.__main__ import main, parse_args
from py_exodus.audio import (
    LW_SONGS,
    SOUNDTRACKS,
    TITLE_SONGS,
    AudioManager,
    sid_song_file,
    soundtrack_listing,
)

SID_DIR = Path("assets/music/sid")
SOUND_DIR = Path("assets/sound")
#: The original's songs with music ($09, $0C-$0E are empty; $0F is the C64
#: title's ten-second rest).
SONGS = (1, 2, 3, 4, 5, 6, 7, 8, 10, 11)


# --- --music ------------------------------------------------------------------


def test_music_option_parses_like_tiles():
    assert parse_args([]).music is None
    assert parse_args(["--music", "sid"]).music == "sid"
    assert parse_args(["--music", "list"]).music == "list"


def test_music_list_prints_the_soundtracks(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--music", "list"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert out.strip() == "Soundtracks: midi [default], sid"
    assert soundtrack_listing() == "midi [default], sid"
    assert set(SOUNDTRACKS) == {"midi", "sid"}


def test_an_unknown_soundtrack_is_refused(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--music", "opl3"])
    assert exc.value.code == 2
    assert "Unknown soundtrack: opl3" in capsys.readouterr().out


def test_midi_is_the_default():
    assert AudioManager(enabled=False).soundtrack == "midi"
    assert AudioManager(enabled=False, soundtrack="SID").soundtrack == "sid"
    assert AudioManager(enabled=False, soundtrack="bogus").soundtrack == "midi"


def test_the_game_hands_the_choice_to_its_audio():
    from py_exodus.__main__ import GameApp

    app = GameApp(assets_dir="assets", headless=True, sound_enabled=False, music="sid")
    assert app.audio.soundtrack == "sid"
    assert app.audio.song_path(1) == app.asset_mgr.assets_dir / "music" / "sid" / "song_01.ogg"
    app = GameApp(assets_dir="assets", headless=True, sound_enabled=False)
    assert app.audio.soundtrack == "midi"


# --- the tracks -----------------------------------------------------------------


def test_songs_map_to_tracks_by_number():
    sid = AudioManager(enabled=False, soundtrack="sid")
    midi = AudioManager(enabled=False)
    for song in SONGS:
        assert sid.song_path(song) == SID_DIR / sid_song_file(song)
        assert midi.song_path(song) == SOUND_DIR / sfx.MUSIC_TRACKS[LW_SONGS[song]]
    assert sid_song_file(10) == "song_0a.ogg" and sid_song_file(11) == "song_0b.ogg"
    for song in (0, 9, 15):  # silence, an empty slot, the title's rest
        assert sid.song_path(song) is None and midi.song_path(song) is None


def test_a_missing_sid_track_falls_back_to_midi(tmp_path):
    (tmp_path / sid_song_file(4)).write_bytes(b"OggS")
    am = AudioManager(enabled=False, soundtrack="sid", sid_dir=tmp_path)
    assert am.song_path(4) == tmp_path / "song_04.ogg"
    assert am.song_path(1) == SOUND_DIR / "Wander.ogg"
    assert am.song_path(8) == SOUND_DIR / "Rule Britannia.ogg"


def test_every_song_has_its_loop_file():
    """One OGG per song, mono 44.1 kHz, exactly the length the render
    script measured (in samples), named by song number; loops.json says
    which loop (all but Lord British's, played once)."""
    manifest = json.loads((SID_DIR / "loops.json").read_text())
    assert sorted(int(k, 16) for k in manifest["songs"]) == list(SONGS)
    assert {p.name for p in SID_DIR.glob("*.ogg")} == {sid_song_file(n) for n in SONGS}
    assert not list(SID_DIR.glob("*.sid")) and not list(Path("assets").rglob("*.sid"))
    for key, entry in manifest["songs"].items():
        path = SID_DIR / f"song_{key}.ogg"
        assert path.stat().st_size > 10_000
        info = soundfile.info(str(path))
        assert info.channels == 1 and info.samplerate == 44_100
        assert info.frames == entry["samples"]
        assert entry["loops"] == (key != "08")
        if entry["loops"]:  # one pass: its ticks at the measured tick
            assert abs(entry["samples"] - entry["ticks"] * manifest["samples_per_tick"]) <= 2


def test_the_sid_tracks_sit_at_the_midi_tracks_loudness():
    """Normalised (one gain) to the MIDI soundtrack's median loudness."""
    manifest = json.loads((SID_DIR / "loops.json").read_text())
    levels = sorted(e["lufs"] for e in manifest["songs"].values())
    median = (levels[4] + levels[5]) / 2
    assert -19.0 <= median <= -15.0
    assert all(-21.0 <= lv <= -14.0 for lv in levels)


def test_the_render_script_builds_its_psid_and_finds_the_loops(tmp_path):
    """The script's 6502 runs the driver: the songs' lengths come from the
    driver itself. (Needs the user's .sid, named by U3_MUSI_SID; skipped
    without it.)"""
    import importlib.util
    import sys

    script = Path("scripts/render_sid_music.py")
    spec = importlib.util.spec_from_file_location("render_sid_music", script)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["render_sid_music"] = mod
    spec.loader.exec_module(mod)
    assert set(mod.SONGS) == set(SONGS) and mod.ONE_SHOT == {8}
    psid = mod.psid(0x1000, 0x1000, 0x1003, 1, b"\x60\x60\x60\x60")
    assert psid[:4] == b"PSID" and len(psid) == 0x7C + 2 + 4
    sid = os.environ.get(mod.SID_ENV)
    if not sid or not Path(sid).is_file():
        pytest.skip(f"no MUSI .sid ({mod.SID_ENV} unset)")
    driver = mod.read_driver(Path(sid))
    manifest = json.loads((SID_DIR / "loops.json").read_text())
    for song in (4, 6):
        n, periodic_from = mod.song_length(driver, song)
        assert n == manifest["songs"][f"{song:02x}"]["ticks"]
        assert periodic_from <= n


# --- songs: kept, once, then ----------------------------------------------------


class _Music:
    def __init__(self, log):
        self.log = log
        self.busy = False
        self.paused = False
        self.loops = None

    def get_busy(self):
        return self.busy and not self.paused

    def stop(self):
        self.log.append(("stop", ""))
        self.busy = self.paused = False

    def load(self, path):
        self.log.append(("load", Path(path).name))

    def set_volume(self, v):
        pass

    def play(self, loops=-1):
        self.log.append(("play", loops))
        self.loops = loops
        self.busy, self.paused = True, False

    def pause(self):
        self.log.append(("pause", ""))
        self.paused = True

    def unpause(self):
        self.log.append(("unpause", ""))
        self.paused = False


class _Snd:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def set_volume(self, v):
        pass

    def play(self):
        self.log.append(("sfx", self.name))
        return SimpleNamespace(stop=lambda: None)

    def get_length(self):
        return 3.0


@pytest.fixture(params=["midi", "sid"])
def mixer(monkeypatch, request):
    """An AudioManager (each soundtrack) over a fake mixer and clock."""
    log: list[tuple[str, object]] = []
    clock = [100.0]
    music = _Music(log)
    monkeypatch.setattr(sfx.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(pygame.mixer, "music", music)
    am = AudioManager(enabled=False, soundtrack=request.param)
    am._ensure_mixer = lambda: True
    am._mixer_initialized = True
    am.enabled = True
    am._sfx_cache = {n: _Snd(log, n) for n in sfx.SOUND_EFFECTS}

    def tick(seconds=1 / 60):
        clock[0] += seconds
        am.update()

    def loaded():
        return [v for k, v in log if k == "load"]

    return SimpleNamespace(am=am, log=log, tick=tick, music=music, loaded=loaded,
                           sid=request.param == "sid")


def _file(mixer, song):
    return sid_song_file(song) if mixer.sid else sfx.MUSIC_TRACKS[LW_SONGS[song]]


def test_a_kept_song_loops_and_is_never_restarted(mixer):
    am = mixer.am
    assert am.play_song(sfx.SONG_SOSARIA)
    assert mixer.loaded() == [_file(mixer, 1)] and mixer.music.loops == -1
    assert am.play_song(sfx.SONG_SOSARIA)  # re-asserted (back from the Book)
    assert mixer.loaded() == [_file(mixer, 1)]
    assert am.current_song == 1 and am.next_song is None


def test_a_song_once_then_the_next(mixer):
    """Lord British: $08 once, then the castle's song, kept."""
    am, tick = mixer.am, mixer.tick
    am.play_song(sfx.SONG_CASTLES)
    am.play_song(sfx.SONG_LORD_BRITISH, then=sfx.SONG_CASTLES)
    assert mixer.loaded()[-1] == _file(mixer, 8) and mixer.music.loops == 0
    tick(5.0)
    assert am.current_song == 8
    mixer.music.busy = False  # it ends
    tick()
    assert am.current_song == 3 and mixer.loaded()[-1] == _file(mixer, 3)
    assert mixer.music.loops == -1 and am.next_song is None


def test_then_song_lets_a_kept_song_finish_its_pass(mixer, monkeypatch):
    """The shop's song after GOOD DAY: when the shopping is done it plays
    to the end of its pass, then the town's follows (gSongNext alone)."""
    am, tick = mixer.am, mixer.tick
    monkeypatch.setattr(am, "_track_length", lambda track: 16.0)
    am.play_song(sfx.SONG_SHOP)
    tick(20.0)  # into the second pass
    am.then_song(sfx.SONG_TOWNS)
    assert am.current_song == 6 and am.next_song == 2
    tick(11.0)  # 31 s: still the shop's
    assert am.current_song == 6
    tick(1.0)  # 32 s: its pass ends
    assert am.current_song == 2 and mixer.loaded()[-1] == _file(mixer, 2)


def test_then_song_counts_only_the_music_played(mixer, monkeypatch):
    """A warble pauses the music, and the pass's end waits with it."""
    am, tick = mixer.am, mixer.tick
    monkeypatch.setattr(am, "_track_length", lambda track: 16.0)
    am.play_song(sfx.SONG_SHRINE)
    tick(10.0)
    am.then_song(sfx.SONG_AMBROSIA)
    am.play_sfx(sfx.SHRINE)  # SHAZAM!: 3 s, the music paused
    assert mixer.music.paused
    tick(3.5)  # resumed 13.5 s in, after 10 s of music
    assert not mixer.music.paused and am.current_song == 10
    tick(5.9)  # 15.9 s of music: not yet
    assert am.current_song == 10
    tick(0.2)
    assert am.current_song == 11


def test_then_song_with_nothing_playing_plays_now(mixer):
    mixer.am.then_song(sfx.SONG_DUNGEON)
    assert mixer.am.current_song == 4 and mixer.loaded() == [_file(mixer, 4)]


def test_a_long_warble_pauses_either_soundtrack(mixer):
    """PAUSES_MUSIC (user ruling 2026-12-01) with both soundtracks: the
    music pauses for the warble and resumes where it was."""
    am, tick, log = mixer.am, mixer.tick, mixer.log
    am.play_song(sfx.SONG_COMBAT)
    am.play_sfx(sfx.COMBAT_START)
    assert log[-2:] == [("sfx", sfx.COMBAT_START), ("pause", "")]
    assert am.music_busy()
    tick(2.9)
    assert mixer.music.paused
    tick(0.2)
    assert not mixer.music.paused and log[-1] == ("unpause", "")
    assert [k for k, _ in log].count("play") == 1  # resumed, not restarted


def test_a_once_only_song_ending_in_silence(mixer):
    """The View's jukebox: each song once, then nothing (the View starts
    the next)."""
    am, tick = mixer.am, mixer.tick
    am.play_song(3, then=sfx.SONG_SILENCE)
    mixer.music.busy = False
    tick()
    assert am.current_song == sfx.SONG_SILENCE and not am.music_busy()
    am.play_song(3, then=sfx.SONG_SILENCE)  # the C64 plays $03 twice
    assert mixer.loaded() == [_file(mixer, 3)] * 2


def test_stop_music_forgets_the_songs(mixer):
    am = mixer.am
    am.play_song(sfx.SONG_LORD_BRITISH, then=sfx.SONG_CASTLES)
    am.stop_music()
    assert am.current_song is None and am.next_song is None
    mixer.tick()
    assert mixer.loaded() == [_file(mixer, 8)]


# --- the original's triggers ----------------------------------------------------


class SongAudio:
    """Records the songs the screens ask for."""

    enabled = True

    def __init__(self):
        self.log: list[tuple] = []

    def play_song(self, song, then=None):
        self.log.append(("song", song, then))
        return True

    def then_song(self, song):
        self.log.append(("then", song))

    def play_music(self, name, loops=-1, volume=None):
        self.log.append(("music", name))
        return True

    def stop_music(self):
        self.log.append(("stop",))

    def music_busy(self):
        return False

    def play_sfx(self, name, volume=None):
        self.log.append(("sfx", name))
        return True

    def songs(self):
        return [e for e in self.log if e[0] in ("song", "then", "stop")]


def _screen(cls, **attrs):
    scr = cls.__new__(cls)
    for k, v in attrs.items():
        setattr(scr, k, v)
    return scr


@pytest.mark.parametrize("map_id, song", [(0, 1), (13, 11)])
def test_sosaria_and_ambrosia(map_id, song):
    """Sosaria $01 (C64 $5077, $6DBC; LairWare 1028); Ambrosia $0B (C64
    $76A7; GoWhirlPool 3075). The catalog's "$07 Ambrosia" was wrong."""
    from py_exodus.screens.overworld import OverworldScreen

    audio = SongAudio()
    scr = _screen(OverworldScreen, audio=audio, map_id=map_id)
    assert scr.place_song() == song
    scr._play_overworld_music()
    assert audio.songs() == [("song", song, None)]


@pytest.mark.parametrize("map_id, song", [
    (1, sfx.SONG_CASTLES),  # Castle British: $03 (was the Fanfare)
    (2, sfx.SONG_CASTLE_OF_DEATH),  # Castle of Death, Exodus's: $07
    (3, sfx.SONG_TOWNS), (7, sfx.SONG_TOWNS), (10, sfx.SONG_TOWNS),  # Devil Guard, Death Gulch
    (11, sfx.SONG_TOWNS),
])
def test_towns_and_castles(map_id, song):
    """C64 $595D-$5978 / LairWare 1506-1519: a town $02; a castle $03,
    or $07 when it is Exodus's."""
    from py_exodus.screens.town import TownScreen

    audio = SongAudio()
    scr = _screen(TownScreen, audio=audio, map_id=map_id)
    assert scr.place_song() == song
    scr._play_town_music()
    assert audio.songs() == [("song", song, None)]


def test_a_shop_plays_its_song_then_the_place_s():
    """GOOD DAY!: $06 kept while shopping (C64 $6703; UltimaMain.c:2325);
    when done, gSongNext = the place's (C64 $670A; 2329)."""
    from py_exodus.screens.town import TownScreen

    audio = SongAudio()
    scr = _screen(TownScreen, audio=audio, map_id=4)
    scr.play_song(sfx.SONG_SHOP)
    scr._shop_music_ends()
    assert audio.songs() == [("song", 6, None), ("then", 2)]


def test_the_shop_code_asks_for_the_shop_song():
    text = Path("py_exodus/screens/town.py").read_text(encoding="utf-8")
    shop = text[text.index("def _start_vendor_shopping"):text.index("def _look(self)")]
    assert "self.play_song(sfx.SONG_SHOP)" in shop
    assert "_play_town_music" not in shop  # every way out lets the song finish
    assert shop.count("_shop_music_ends") >= 2  # the dialog's end, and no dialog


def test_lord_british_plays_his_song_once():
    """WELCOME MY CHILD: $08 once, then the castle's (C64 $6742 sets $58
    alone; UltimaMain.c:2349 ``gSongCurrent = 8``)."""
    from py_exodus.screens.town import TownScreen

    audio = SongAudio()
    scr = _screen(TownScreen, audio=audio, map_id=1, party=SimpleNamespace(active_member=None),
                  text_log=SimpleNamespace(add_message=lambda m: None))
    scr._interact_lord_british(None)
    assert audio.songs() == [("song", 8, 3)]


def test_a_peer_at_a_gem_plays_the_vision_once():
    """$0A once, then the place's (C64 $643A, $8DC1-$8DC5; LairWare
    DrawMiniMap ``gSongCurrent = 10``, DrawMiniDng ``gSongNext = 4``)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.screens.town import TownScreen

    for cls, attrs, place in ((OverworldScreen, {"map_id": 0}, 1),
                              (OverworldScreen, {"map_id": 13}, 11),
                              (TownScreen, {"map_id": 1}, 3),
                              (DungeonScreen, {}, 4)):
        audio = SongAudio()
        scr = _screen(cls, audio=audio, **attrs)
        scr.peer_song()
        assert audio.songs() == [("song", 10, place)], cls.__name__
    for path in ("overworld.py", "town.py", "dungeon_screen.py"):
        text = Path("py_exodus/screens", path).read_text(encoding="utf-8")
        assert text.count("self.gem_view_active = True\n") == text.count("self.peer_song()"), path


def test_a_shrine_plays_its_song_then_ambrosia_s():
    """``gSongCurrent = gSongNext = 0x0A; Shrine(); gSongNext = 0x0B``
    (C64 $59D0-$59DB; UltimaMain.c:1481-1483)."""
    from py_exodus.screens.overworld import OverworldScreen

    audio = SongAudio()
    log = SimpleNamespace(add_message=lambda m: None, prompt=lambda *a, **k: None)
    member = SimpleNamespace(is_disabled=lambda: False)
    party = SimpleNamespace(members=[member], get_member=lambda i: member, x=10)
    scr = _screen(OverworldScreen, audio=audio, map_id=13, text_log=log, party=party,
                  shrine_member=None)
    scr._shrine_who("1")
    assert audio.songs() == [("song", 10, None)]
    scr._shrine_close()
    assert audio.songs() == [("song", 10, None), ("then", 11)]
    scr._shrine_close()  # a second close (cancel after an offer) adds nothing
    assert len(audio.songs()) == 2


def test_dungeon_fixtures_play_the_vision_song():
    """The Time Lord: $0A, then gSongNext = 4 when his words are done (C64
    $8E9A, $8F37; UltimaDngn.c:215, 222). A fountain: $0A while asked,
    $04 kept on leaving (C64 $8F96, $8FD9; 225, 232). The rod: $0A while
    asked, $04 kept on any answer (C64 $913A, $918C; 298, 307)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.map import DungeonTile

    audio = SongAudio()
    prompts = []
    log = SimpleNamespace(prompt=lambda text, callback, **k: prompts.append(callback),
                          add_message=lambda m: None)
    scr = _screen(DungeonScreen, audio=audio, text_log=log, is_finished=False, manager=None,
                  _picture=None, gem_view_active=False, _idle_time=0.0,
                  cast_flash=SimpleNamespace(holding=False, playing=False),
                  stats_panel=SimpleNamespace(inspect_index=None))
    assert scr.place_song() == 4
    scr._show_time_lord(SimpleNamespace(tile=DungeonTile.TIME_LORD))
    assert audio.songs() == [("song", 10, None)] and scr._picture == "timelord"
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert audio.songs()[-1] == ("then", 4)

    audio.log.clear()
    scr._ask_fountain()
    assert audio.songs() == [("song", 10, None)]
    prompts[-1]("x")  # any key but 1-4 leaves
    assert audio.songs() == [("song", 10, None), ("song", 4, None)]

    audio.log.clear()
    scr._ask_rod()
    prompts[-1]("9")
    assert audio.songs() == [("song", 10, None), ("song", 4, None)]


def test_combat_and_victory():
    """The fight's song $05 after its warbles (C64 $7F6B); the victory
    stops the music for its warbles ($8352-$8386) and the place's song
    comes back with the place."""
    text = Path("py_exodus/screens/combat_screen.py").read_text(encoding="utf-8")
    assert "self.play_song(sfx.SONG_COMBAT)" in text
    victory = text[text.index("if self.arena.is_victory:"):text.index("elif self.arena.is_defeat:")]
    assert "self.audio.stop_music()" in victory and "fanfare" not in victory.lower().split(
        "plays no fanfare")[-1]


def test_the_end_plays_the_vision_song():
    """The fourth card: ``gSongCurrent = gSongNext = 10`` (C64 $62AE;
    UltimaMisc.c:2362)."""
    from py_exodus.screens.final import FinalScreen

    audio = SongAudio()
    scr = _screen(FinalScreen, audio=audio, return_screen=None, party=None,
                  phase=None, _clock=0.0)
    scr._enter = lambda phase: None
    scr._begin_ending()
    assert audio.songs() == [("song", 10, None)]


def test_a_dead_party_stops_the_music():
    """ALL PLAYERS OUT!: gSongCurrent = gSongNext = 0 (UltimaMain.c:2809)."""
    from py_exodus.screens.base import BaseScreen

    class Scr(BaseScreen):
        pass

    audio = SongAudio()
    party = SimpleNamespace(is_party_dead=lambda: True, moves=1)
    scr = Scr(manager=SimpleNamespace(autoplay_enabled=True))
    scr.audio, scr.party = audio, party
    scr.text_log = SimpleNamespace(add_message=lambda m: None)
    assert scr.check_party_death()
    assert audio.songs() == [("stop",)]


def test_the_view_plays_the_c64_title_jukebox():
    from py_exodus.screens import intro

    assert TITLE_SONGS == (1, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 10, 10, 11)
    assert intro.VIEW_SONGS == TITLE_SONGS
    audio = SongAudio()
    scr = _screen(intro.IntroScreen, audio=audio, song=0)
    scr._next_song()
    assert audio.songs() == [("song", 1, 0)]


def test_without_audio_nothing_happens():
    """Batches run with audio=None: no song call reaches anything."""
    assert sfx.play_song(None, 1) is False
    sfx.then_song(None, 1)
    from py_exodus.screens.overworld import OverworldScreen

    scr = _screen(OverworldScreen, audio=None, map_id=0)
    scr.peer_song()
    scr.play_place_song()
    scr.song_then_place()


# --- review follow-ups ------------------------------------------------------------
#
# The Book (F1) and the quick-reference cards (F3/F4) pause the screen under
# them and leave its music alone; a warble's hold survives stop_music; the
# sounddevice fallback knows when a track ends.


@pytest.fixture(scope="module")
def assets():
    from py_exodus.assets import AssetManager

    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    return am


@pytest.fixture
def game(mixer, assets):
    """A StateMachine over the fake mixer's AudioManager (each soundtrack)."""
    from py_exodus.autoplay.batch import build_party
    from py_exodus.state_machine import StateMachine

    sm = StateMachine(asset_mgr=assets, audio=mixer.am)
    party = build_party()
    return SimpleNamespace(sm=sm, am=mixer.am, mixer=mixer, party=party, assets=assets)


def _overlay_round_trip(game, key):
    """Open the Book (F1) or a card (F3/F4) and close it again."""
    from py_exodus.screens.book import BookScreen
    from py_exodus.screens.quickref import QuickRefScreen

    under = game.sm.current_screen
    game.sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode="", mod=0))
    assert isinstance(game.sm.current_screen, (BookScreen, QuickRefScreen))
    game.mixer.tick()
    game.sm.pop_screen()
    assert game.sm.current_screen is under
    game.mixer.tick()


def _town(game, map_id):
    from py_exodus.screens.town import TownScreen

    town = TownScreen(party=game.party, map_id=map_id, asset_mgr=game.assets, audio=game.am)
    game.sm.push_screen(town)
    return town


@pytest.mark.parametrize("key", [pygame.K_F1, pygame.K_F3, pygame.K_F4])
def test_an_overlay_keeps_lord_british_s_song(game, key):
    town = _town(game, 1)
    assert game.am.current_song == sfx.SONG_CASTLES
    town.play_song(sfx.SONG_LORD_BRITISH, then=town.place_song())
    loads = list(game.mixer.loaded())
    _overlay_round_trip(game, key)
    assert game.am.current_song == sfx.SONG_LORD_BRITISH
    assert game.am.next_song == sfx.SONG_CASTLES
    assert game.mixer.loaded() == loads  # nothing restarted or replaced


def test_an_overlay_keeps_the_shop_s_song(game):
    town = _town(game, 4)
    town.play_song(sfx.SONG_SHOP)
    _overlay_round_trip(game, pygame.K_F1)
    assert game.am.current_song == sfx.SONG_SHOP


def test_an_overlay_keeps_a_shrine_s_song(game):
    from py_exodus.screens.overworld import OverworldScreen

    ow = OverworldScreen(party=game.party, map_id=13, asset_mgr=game.assets, audio=game.am)
    game.sm.push_screen(ow)
    assert game.am.current_song == sfx.SONG_AMBROSIA
    ow.play_song(sfx.SONG_SHRINE)  # Who enters? answered
    _overlay_round_trip(game, pygame.K_F1)
    assert game.am.current_song == sfx.SONG_SHRINE


def test_an_overlay_keeps_a_peer_s_song(game):
    from py_exodus.screens.overworld import OverworldScreen

    ow = OverworldScreen(party=game.party, map_id=0, asset_mgr=game.assets, audio=game.am)
    game.sm.push_screen(ow)
    ow.peer_song()
    _overlay_round_trip(game, pygame.K_F3)
    assert (game.am.current_song, game.am.next_song) == (sfx.SONG_SHRINE, sfx.SONG_SOSARIA)


def test_an_overlay_keeps_a_dungeon_fixture_s_song(game):
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.loader import load_map

    ds = DungeonScreen(party=game.party, dungeon_map=load_map(15, game.assets),
                       asset_mgr=game.assets, map_id=15, audio=game.am)
    game.sm.push_screen(ds)
    assert game.am.current_song == sfx.SONG_DUNGEON
    for start in (lambda: ds.play_song(sfx.SONG_SHRINE),  # fountain, rod, Time Lord
                  ds.peer_song):
        start()
        before = (game.am.current_song, game.am.next_song)
        _overlay_round_trip(game, pygame.K_F1)
        assert (game.am.current_song, game.am.next_song) == before


def test_an_overlay_over_a_fight_keeps_its_music_or_its_silence(game):
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    town = _town(game, 4)
    cmap = MapLoader(game.assets).load_conflict_map("cnflct_g.json")
    fight = CombatScreen(party=game.party, combat_map=cmap, creature_tile="orc",
                         asset_mgr=game.assets, audio=game.am, monster_count=1)
    game.sm.push_screen(fight)
    assert game.am.current_song == sfx.SONG_COMBAT
    _overlay_round_trip(game, pygame.K_F1)  # the Book does not stop the fight's song
    assert game.am.current_song == sfx.SONG_COMBAT and game.am.music_busy()
    game.am.stop_music()  # the victory
    _overlay_round_trip(game, pygame.K_F4)
    assert game.am.current_song is None  # still silent
    game.sm.pop_screen()  # the fight closes: the place's song again
    assert game.sm.current_screen is town and game.am.current_song == sfx.SONG_TOWNS


def test_the_state_machine_marks_overlay_trips_only():
    from py_exodus.screens.base import BaseScreen
    from py_exodus.screens.book import BookScreen
    from py_exodus.screens.quickref import QuickRefScreen
    from py_exodus.state_machine import StateMachine

    seen = []

    class Game(BaseScreen):
        def on_enter(self):
            super().on_enter()
            seen.append(("enter", self.overlay_return))

        def on_exit(self):
            super().on_exit()
            seen.append(("exit", self.covered))

    assert BookScreen.is_overlay and QuickRefScreen.is_overlay and not BaseScreen.is_overlay
    sm = StateMachine()
    g = Game()
    sm.push_screen(g)
    sm.push_screen(QuickRefScreen(card="commands"))
    sm.pop_screen()
    sm.push_screen(Game())
    sm.pop_screen()
    assert seen[1:] == [("exit", True), ("enter", True),  # the card
                        ("exit", False), ("enter", False),  # another screen over it
                        ("exit", False), ("enter", False)]  # and back
    assert not g.covered and not g.overlay_return


def test_a_song_started_under_a_warble_waits_for_it(mixer):
    """VICTORY! plays in silence; a song asked for before it ends (a fight
    closed by autoplay) starts paused and plays once the warble is done."""
    am, tick = mixer.am, mixer.tick
    am.play_song(sfx.SONG_COMBAT)
    am.stop_music()  # the victory
    am.play_sfx(sfx.VICTORY)  # 3 s here
    tick(1.0)
    am.play_song(sfx.SONG_TOWNS)
    assert mixer.music.paused and am.music_busy()
    tick(1.0)
    assert mixer.music.paused
    tick(1.1)
    assert not mixer.music.paused and am.current_song == sfx.SONG_TOWNS


def test_stop_music_keeps_a_warble_s_hold(mixer):
    am, tick = mixer.am, mixer.tick
    am.play_song(sfx.SONG_TOWNS)
    am.play_sfx(sfx.HEAL)  # pauses the town's song
    am.stop_music()
    assert am._music_paused_until is not None  # the warble still holds
    am.play_song(sfx.SONG_SOSARIA)
    assert mixer.music.paused
    tick(3.1)
    assert not mixer.music.paused and am._music_paused_until is None


def test_nothing_opens_the_sound_system_without_a_sound_to_play(tmp_path):
    """Importing sounddevice opens the real sound system: not with the
    package, and under the dummy driver not for a sound either."""
    import os
    import subprocess
    import sys

    (tmp_path / "sounddevice.py").write_text("print('OPENED')\n")
    code = (
        "import sys, py_exodus.__main__\n"
        "from py_exodus.audio import AudioManager\n"
        "am = AudioManager(enabled=True)\n"
        "am._ensure_mixer = lambda: False\n"
        "am.stop_music(); am.play_sfx('step'); am.play_song(1)\n"
        "print('sounddevice' in sys.modules)\n"
    )
    env = dict(os.environ, SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy",
               PYGAME_HIDE_SUPPORT_PROMPT="1",
               PYTHONPATH=os.pathsep.join([str(tmp_path), os.getcwd()]))
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["False"]


def test_the_sounddevice_fallback_is_loaded_for_a_sound(monkeypatch):
    import sys

    monkeypatch.setenv("SDL_AUDIODRIVER", "pipewire")
    monkeypatch.setattr(sfx, "_fallback", None)
    sd, sf = SimpleNamespace(), SimpleNamespace()
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    monkeypatch.setitem(sys.modules, "soundfile", sf)
    assert sfx._sounddevice() == (sd, sf)


def test_the_sounddevice_fallback_knows_when_a_song_ends(monkeypatch):
    """No mixer, only sounddevice: a song once lasts its file's length, so
    Lord British's song and the View's jukebox do not skip a song a frame."""
    clock = [100.0]
    played = []
    monkeypatch.setattr(sfx.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(sfx, "_fallback", (
        SimpleNamespace(stop=lambda: None, play=lambda data, fs, loop=False: played.append(loop)),
        SimpleNamespace(read=lambda path: (__import__("numpy").zeros(44_100 * 16), 44_100)),
    ))
    am = AudioManager(enabled=False)
    am._ensure_mixer = lambda: False
    am._enabled = True
    assert not am._mixer_initialized
    am.play_song(sfx.SONG_LORD_BRITISH, then=sfx.SONG_CASTLES)
    assert am.music_busy() and played == [False]
    for _ in range(60):
        clock[0] += 0.25
        am.update()
    assert am.current_song == sfx.SONG_LORD_BRITISH  # 15 s of its 16
    clock[0] += 1.1
    am.update()
    assert am.current_song == sfx.SONG_CASTLES and played == [False, True]
    am.stop_music()
    assert not am.music_busy()
