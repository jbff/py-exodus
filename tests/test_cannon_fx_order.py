"""Cannon fire in LairWare's order, played in game time (combat.fx).

User report 2026-12-02: a cannon shot that reaches its target should make
the Hit sound and show the ball on it. LairWare:

- Fire (UltimaMain.c:1523-1580): "Shoot" (async), the ball (0xF4, the fire
  tile) one tile per DrawMapPause over the empty tiles, up to three; on a
  monster, the ball drawn on it and "Hit" (synchronous), always, before the
  rolls; shrugged off, or ShowHit's burst (0x7A), "<names> DESTROYED!" and
  the monster gone.
- moveshoot (UltimaMisc.c:1245-1278): "Shoot" (async), the ball (0x7A) one
  tile per DrawMapPause, up to three; reaching the party is BombTrap
  (UltimaMain.c:1728-1742): "Hit" (synchronous) for each living member.
"""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus import audio as sfx
from py_exodus.assets import AssetManager
from py_exodus.audio import AudioManager
from py_exodus.combat import fx
from py_exodus.constants import Direction, Profession, Race, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens import overworld as overworld_module
from py_exodus.screens.overworld import OverworldScreen


class _Rec:
    """An audio stand-in: what is asked for, and when (game seconds)."""

    enabled = True

    def __init__(self):
        self.now = 0.0
        self.played: list[tuple[float, str]] = []

    def play_sfx(self, name, volume=None):
        self.played.append((round(self.now, 4), name))
        return True

    def sfx_length(self, name):
        return sfx.sound_length(name)

    def __getattr__(self, name):  # music and the rest: no-ops
        return lambda *a, **k: None


@pytest.fixture
def asset_mgr():
    pygame.init()
    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_xml_definitions()
    return am


def _make(asset_mgr, monkeypatch, audio=None, members=1):
    heroes = [PartyMember(Character(f"H{i}", "M", Race.HUMAN, Profession.FIGHTER, hp=300))
              for i in range(members)]
    party = Party(heroes, x=20, y=20, gold=500, transport=Transport.SHIP)
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, audio=audio,
                         start_x=20, start_y=20, random_encounters=False)
    ow.creatures = []
    party.wind_direction = Direction.SOUTH
    monkeypatch.setattr(overworld_module, "can_move_to", lambda *a, **k: True)
    ow._check_moongates = lambda: None  # type: ignore[method-assign]
    water = asset_mgr.get_tile_by_name("water")
    for x in range(10, 31):
        for y in range(10, 31):
            ow.game_map.set_tile(x, y, water)
    return ow


@pytest.fixture
def ow(asset_mgr, monkeypatch):
    return _make(asset_mgr, monkeypatch, audio=_Rec())


def _rolls(monkeypatch, *values):
    seq = list(values)
    real = overworld_module.random.Random(7).randint
    # Once the shot's rolls are spent, the turn's others (the wind) roll as usual.
    monkeypatch.setattr(overworld_module.random, "randint", lambda a, b: seq.pop(0) if seq else real(a, b))


def _shape(steps):
    out = []
    for s in steps:
        if s.kind == "sound":
            out.append(("sound", s.sound, s.wait))
        elif s.kind == "missile":
            out.append(("missile", tuple(s.path)))
        elif s.kind == "burst":
            out.append(("burst", s.pos, s.sound))
        else:
            out.append((s.kind, s.text))
    return out


def _run(ow, seconds=3.0, dt=1 / 60):
    """Play in game time, logging what shows each frame."""
    shown = []
    t = 0.0
    while t < seconds and ow.cannon_fx_playing:
        t += dt
        ow.audio.now = t
        ow.update(dt)
        step = ow._cannon_timeline.current if ow._cannon_timeline else None
        shown.append((round(t, 4), step.kind if step else None))
    return shown


# --- The party's shot --------------------------------------------------------


def test_a_shot_that_hits_and_kills(ow, monkeypatch):
    orc = {"tile_name": "orc", "tile": "orc", "x": 22, "y": 20}
    ow.creatures = [orc]
    _rolls(monkeypatch, 200)
    ow._fire_cannons(Direction.EAST)
    assert _shape(ow.last_cannon_fx) == [
        ("sound", sfx.CANNON, False),
        ("missile", ((21, 20),)),
        ("burst", (22, 20), sfx.HIT),
        ("burst", (22, 20), None),
        ("log", "ORCS\nDESTROYED!"),
    ]
    # The game state changes at once; the orc stays drawn, and the line
    # waits, until the burst is over.
    assert ow.creatures == [] and ow._cannon_ghosts == [orc]
    assert ow.audio.played == [(0.0, sfx.CANNON)]
    assert "DESTROYED!" not in ow.text_log.history
    _run(ow)
    names = [n for _, n in ow.audio.played]
    assert names == [sfx.CANNON, sfx.HIT]
    # The Hit sounds when the ball reaches the orc: after one tile's pause.
    assert ow.audio.played[1][0] == pytest.approx(fx.MISSILE_STEP, abs=1 / 60)
    assert ow.text_log.history[-2:] == ["ORCS", "DESTROYED!"]
    assert ow._cannon_ghosts == [] and not ow.cannon_fx_playing


def test_a_shot_that_hits_and_is_shrugged_off_still_hits(ow, monkeypatch):
    pirate = {"tile_name": "pirate", "tile": "pirate", "x": 21, "y": 20}
    ow.creatures = [pirate]
    _rolls(monkeypatch, 10)  # the pirate's own roll: shrugged off
    ow._fire_cannons(Direction.EAST)
    assert _shape(ow.last_cannon_fx) == [
        ("sound", sfx.CANNON, False),
        ("burst", (21, 20), sfx.HIT),
    ]
    shown = _run(ow)
    assert "burst" in [k for _, k in shown]  # the ball shows on the pirate
    assert [n for _, n in ow.audio.played] == [sfx.CANNON, sfx.HIT]
    assert ow.creatures == [pirate]
    assert not any("DESTROYED" in m for m in ow.text_log.history)


def test_a_shot_with_nothing_in_range_flies_three_tiles(ow, monkeypatch):
    ow.creatures = [{"tile_name": "serpent", "x": 24, "y": 20}]
    ow._fire_cannons(Direction.EAST)
    assert _shape(ow.last_cannon_fx) == [
        ("sound", sfx.CANNON, False),
        ("missile", ((21, 20), (22, 20), (23, 20))),
    ]
    shown = _run(ow)
    assert [n for _, n in ow.audio.played] == [sfx.CANNON]
    # Three DrawMapPauses.
    assert shown[-1][0] == pytest.approx(3 * fx.MISSILE_STEP, abs=1 / 60)


# --- A pirate's shot -----------------------------------------------------------


def test_a_pirate_shot_that_reaches_the_party_hits_each_member(asset_mgr, monkeypatch):
    ow = _make(asset_mgr, monkeypatch, audio=_Rec(), members=3)
    ow.party.members[1].hp = 0
    ow.party.members[1].status = overworld_module.Status.DEAD
    _rolls(monkeypatch, 0, 0, 0)  # fires; damage rolls
    ow._lw_monster_shoot({"tile_name": "pirate", "x": 22, "y": 20})
    assert _shape(ow.last_cannon_fx) == [
        ("sound", sfx.CANNON, False),
        ("missile", ((21, 20), (20, 20))),
        ("burst", (20, 20), sfx.HIT),
        ("burst", (20, 20), sfx.HIT),
    ]
    assert [m.hp for m in ow.party.members] == [292, 0, 292]
    _run(ow)
    played = ow.audio.played
    assert [n for _, n in played] == [sfx.CANNON, sfx.HIT, sfx.HIT]
    # The first Hit when the ball lands, the next once the first has played.
    assert played[1][0] == pytest.approx(2 * fx.MISSILE_STEP, abs=1 / 60)
    assert played[2][0] - played[1][0] == pytest.approx(
        sfx.sound_length(sfx.HIT) + fx.BURST_PAUSE, abs=1 / 60)


def test_a_pirate_shot_that_falls_short(ow, monkeypatch):
    _rolls(monkeypatch, 0)
    ow._lw_monster_shoot({"tile_name": "pirate", "x": 24, "y": 20})  # 4 away
    assert _shape(ow.last_cannon_fx) == [
        ("sound", sfx.CANNON, False),
        ("missile", ((23, 20), (22, 20), (21, 20))),
    ]
    _run(ow)
    assert [n for _, n in ow.audio.played] == [sfx.CANNON]
    assert ow.party.members[0].hp == 300


def test_the_pirate_fires_back_after_the_party_shot_has_played(ow, monkeypatch):
    """LairWare's shots are synchronous: the pirate's broadside, in the
    same turn, waits for the party's shot to end."""
    pirate = {"tile_name": "pirate", "tile": "pirate", "x": 22, "y": 20}
    ow.creatures = [pirate]
    _rolls(monkeypatch, 10, 0, 0)
    ow._fire_cannons(Direction.EAST)
    ow._lw_monster_shoot(pirate)
    _run(ow)
    played = ow.audio.played
    assert [n for _, n in played] == [sfx.CANNON, sfx.HIT, sfx.CANNON, sfx.HIT]
    party_shot = fx.MISSILE_STEP + sfx.sound_length(sfx.HIT) + fx.BURST_PAUSE
    assert played[2][0] == pytest.approx(party_shot, abs=1 / 60)


# --- Every sound plays: the real one-at-a-time sound queue ------------------


class _Snd:
    def __init__(self, log, name):
        self.log, self.name = log, name

    def set_volume(self, v):
        pass

    def play(self):
        self.log.append(self.name)
        return SimpleNamespace(stop=lambda: None)

    def get_length(self):
        return sfx.sound_length(self.name)


def test_every_hit_of_two_busy_turns_is_heard(asset_mgr, monkeypatch):
    """The cause of the report: a turn's sounds were all asked for at fire
    time (the broadside, the Hit, a pirate's broadside, a Hit per member),
    one event of about a second strung out behind a 0.35 s picture, the
    Hit never on the ball. The next shot, fired once the picture was gone,
    waited behind that string past SFX_WINDOW and was dropped whole, its
    Hit with it. Asked for at their moments, every sound plays, each with
    its picture."""
    clock = [100.0]
    monkeypatch.setattr(sfx.time, "monotonic", lambda: clock[0])
    log: list[str] = []
    am = AudioManager(enabled=False)
    am._ensure_mixer = lambda: True
    am._mixer_initialized = True
    am.enabled = True
    am._sfx_cache = {n: _Snd(log, n) for n in sfx.SOUND_EFFECTS}
    ow = _make(asset_mgr, monkeypatch, audio=am, members=4)
    pirate = {"tile_name": "pirate", "tile": "pirate", "x": 22, "y": 20}
    for _turn in range(2):
        ow.creatures = [pirate]
        _rolls(monkeypatch, 10, 0, 0, 0, 0, 0)
        ow._fire_cannons(Direction.EAST)
        ow._lw_monster_shoot(pirate)
        frames = 0
        while ow.cannon_fx_playing and frames < 600:  # the player waits for it
            frames += 1
            clock[0] += 1 / 60
            am.update()
            ow.update(1 / 60)
        assert not ow.cannon_fx_playing
    for _ in range(60):
        clock[0] += 1 / 60
        am.update()
    turn = [sfx.CANNON, sfx.HIT, sfx.CANNON] + [sfx.HIT] * 4
    assert log == turn + turn


# --- Keys and autoplay --------------------------------------------------------


def _key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, unicode="", mod=0)


def test_a_key_skips_the_playback_without_acting(ow, monkeypatch):
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 22, "y": 20}]
    _rolls(monkeypatch, 200)
    ow._fire_cannons(Direction.EAST)
    moves = ow.party.moves
    ow.handle_event(_key(pygame.K_UP))
    assert not ow.cannon_fx_playing
    assert ow.text_log.history[-2:] == ["ORCS", "DESTROYED!"]
    assert [n for _, n in ow.audio.played] == [sfx.CANNON, sfx.HIT]
    assert (ow.party.x, ow.party.y) == (20, 20) and ow.party.moves == moves
    ow.handle_event(_key(pygame.K_UP))  # the next key acts
    assert (ow.party.x, ow.party.y) == (20, 19)


def test_autoplay_squeezes_a_shot_into_one_step_and_its_key_acts(ow, monkeypatch):
    ow.manager = SimpleNamespace(autoplay_enabled=True, autoplay_step_interval=0.05,
                                 current_screen=ow)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 22, "y": 20}]
    _rolls(monkeypatch, 200)
    ow._fire_cannons(Direction.EAST)
    assert ow._cannon_timeline.total <= 0.05 + 1e-9
    _rolls(monkeypatch, 0, 0, 0)
    pirate = {"tile_name": "pirate", "tile": "pirate", "x": 18, "y": 20}
    ow._lw_monster_shoot(pirate)  # a second shot the same turn: still one step
    assert ow._cannon_timeline.total <= 0.05 + 1e-9
    ow.party.wind_ctr = 8  # the wait's call below must not roll the wind
    ow.update(0.05)
    assert not ow.cannon_fx_playing
    # A key mid-playback ends it and still acts: autoplay is never held.
    _rolls(monkeypatch, 200)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 22, "y": 20}]
    ow._fire_cannons(Direction.EAST)
    assert ow.cannon_fx_playing
    monkeypatch.setattr(overworld_module.random, "randint", lambda a, b: 255)
    ow.handle_event(_key(pygame.K_UP))
    assert not ow.cannon_fx_playing
    assert (ow.party.x, ow.party.y) == (20, 19)
