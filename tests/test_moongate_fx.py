"""The moongate's inverted map, in both references' order.

LairWare HandleMoonStep (UltimaMisc.c:1569-1596) and the C64 ($778F,
called only from $6DCD) do the same:

    draw the map at the gate, invert it, warble $FD($C0,$20), invert back,
    draw the map at the destination, invert it, warble again, invert back.

py-exodus's u3_moongate asset holds both warbles, so the first half of it
plays over the inverted map at the gate the party stepped into and the
second half over the inverted map at the destination. Input waits for it;
autoplay never does (as combat's timeline: combat.fx budget, no sound
waits). The whirlpool trips have no moongate routine in either reference
(C64 $7782 ends in an RTS before $778F; LairWare's GoWhirlPool plays no
Moongate sound).
"""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus import audio as sfx
from py_exodus.assets import AssetManager
from py_exodus.combat import fx
from py_exodus.constants import Profession, Race, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.ui.invert import invert
from py_exodus.world.whirlpool import Whirlpool

DT = 1 / 60
HALF = sfx.sound_length(sfx.MOONGATE) / 2


class _Rec:
    """An audio stand-in: the sounds asked for, in order."""

    enabled = True
    sfx_audible = True

    def __init__(self):
        self.played: list[str] = []

    def play_sfx(self, name, volume=None):
        self.played.append(name)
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
    am.load_definitions()
    return am


def _party(x=10, y=10):
    hero = PartyMember(Character("H", "M", Race.HUMAN, Profession.FIGHTER, hp=300))
    return Party([hero], x=x, y=y, gold=100, transport=Transport.FOOT)


def _overworld(asset_mgr, monkeypatch, audio=None, manager=None):
    from py_exodus.screens.overworld import OverworldScreen

    scr = OverworldScreen(party=_party(), map_id=0, asset_mgr=asset_mgr, audio=audio,
                          start_x=10, start_y=10, random_encounters=False, manager=manager)
    scr.party.x, scr.party.y = 10, 10
    scr.creatures = []
    scr.game_map.moongates = [SimpleNamespace(x=10, y=10, phase=0),
                              SimpleNamespace(x=20, y=20, phase=1)]
    monkeypatch.setattr(type(scr), "trammel_phase", property(lambda self: 0))
    monkeypatch.setattr(type(scr), "felucca_phase", property(lambda self: 1))
    return scr


def _town(asset_mgr, audio=None, manager=None):
    from py_exodus.screens.town import TownScreen

    scr = TownScreen(party=_party(), map_id=2, asset_mgr=asset_mgr, audio=audio,
                     start_x=30, start_y=12, manager=manager)
    scr.game_map.set_tile(30, 12, asset_mgr.get_tile_by_name("moongate"))
    return scr


def _autoplay_manager(step=0.08):
    return SimpleNamespace(autoplay_enabled=True, autoplay_step_interval=step)


def _key(k=pygame.K_UP):
    return pygame.event.Event(pygame.KEYDOWN, key=k, unicode="", mod=0)


# --- The steps ---------------------------------------------------------------


def test_the_steps_split_the_asset_between_the_two_maps():
    steps = fx.moongate_steps((10, 10), (20, 20))
    assert [(s.kind, s.pos, s.sound, s.starts) for s in steps] == [
        ("flash", (10, 10), sfx.MOONGATE, True),
        ("flash", (20, 20), sfx.MOONGATE, False),
    ]
    tl = fx.FxTimeline(steps, sfx.sound_length, sound_on=True)
    assert tl.durations == pytest.approx([HALF, HALF])
    # The halfway point lies in the gap between the two warbles: silence.
    assert HALF > 1.7


def test_with_sound_off_each_map_flashes_briefly():
    tl = fx.FxTimeline(fx.moongate_steps((1, 1), (2, 2)), sfx.sound_length, sound_on=False)
    assert tl.durations == [fx.SILENT_FLASH, fx.SILENT_FLASH]


def test_invert_turns_every_pixel_over():
    s = pygame.Surface((4, 4))
    s.fill((10, 20, 30))
    invert(s)
    assert s.get_at((2, 2))[:3] == (245, 235, 225)


def test_combat_inverts_with_the_shared_helper():
    from py_exodus.screens import combat_screen

    assert combat_screen.invert is invert


# --- The overworld gate ---------------------------------------------------------


def test_the_first_warble_plays_over_the_gate_and_the_second_over_the_destination(asset_mgr, monkeypatch):
    rec = _Rec()
    scr = _overworld(asset_mgr, monkeypatch, audio=rec)
    scr._check_moongates()
    # The party has moved; the view still shows the gate it stepped into.
    assert (scr.party.x, scr.party.y) == (20, 20)
    assert rec.played == [sfx.MOONGATE]
    assert scr.moongate_fx.playing and scr.moongate_fx.inverted
    assert scr.moongate_fx.view((20, 20)) == (10, 10)
    t = 0.0
    while t + DT < HALF - 0.05:
        scr.update(DT)
        t += DT
    assert scr.moongate_fx.view((20, 20)) == (10, 10)
    while t < HALF + 0.05:
        scr.update(DT)
        t += DT
    assert scr.moongate_fx.inverted
    assert scr.moongate_fx.view((20, 20)) == (20, 20)
    while t < 2 * HALF + 0.05:
        scr.update(DT)
        t += DT
    assert not scr.moongate_fx.playing and not scr.moongate_fx.inverted
    assert rec.played == [sfx.MOONGATE]  # one asset, both warbles


def test_the_map_shows_inverted_at_the_gate(asset_mgr, monkeypatch):
    scr = _overworld(asset_mgr, monkeypatch, audio=_Rec())
    plain = pygame.Surface((320, 200))
    scr.render(plain)  # the party on the gate, before the step
    scr._check_moongates()
    shown = pygame.Surface((320, 200))
    scr.render(shown)
    for p in ((3, 3), (88, 88), (40, 150), (170, 20)):
        r, g, b = plain.get_at(p)[:3]
        assert shown.get_at(p)[:3] == (255 - r, 255 - g, 255 - b)


def test_keys_wait_for_the_effect(asset_mgr, monkeypatch):
    scr = _overworld(asset_mgr, monkeypatch, audio=_Rec())
    scr._check_moongates()
    turns = scr.party.moves
    scr.handle_event(_key())
    assert (scr.party.x, scr.party.y) == (20, 20)
    assert scr.moongate_fx.playing
    assert scr.party.moves == turns
    assert not scr._at_command_wait()


def test_autoplay_never_waits_on_it(asset_mgr, monkeypatch):
    mgr = _autoplay_manager()
    scr = _overworld(asset_mgr, monkeypatch, audio=_Rec(), manager=mgr)
    scr._check_moongates()
    assert scr.moongate_fx.timeline.total <= mgr.autoplay_step_interval + 1e-9
    assert scr._at_command_wait()
    scr.handle_event(_key())  # its key ends the effect and acts
    assert not scr.moongate_fx.playing


def test_autoplay_does_not_stop_mid_effect(asset_mgr, monkeypatch):
    from py_exodus.autoplay.controller import _safe_stop

    scr = _overworld(asset_mgr, monkeypatch, audio=_Rec())
    scr._check_moongates()
    assert not _safe_stop(scr)


def test_without_audio_the_maps_still_flash(asset_mgr, monkeypatch):
    scr = _overworld(asset_mgr, monkeypatch, audio=None)
    scr._check_moongates()
    assert scr.moongate_fx.timeline.durations == [fx.SILENT_FLASH, fx.SILENT_FLASH]


# --- The town gate (LairWare HandleMoonStep off Sosaria) ---------------------------


def test_a_town_gate_inverts_the_old_spot_then_the_new(asset_mgr):
    rec = _Rec()
    scr = _town(asset_mgr, audio=rec)
    scr._moon_step()
    new = (scr.avatar_x, scr.avatar_y)
    assert new != (30, 12)
    assert rec.played == [sfx.MOONGATE]
    assert scr.moongate_fx.view(new) == (30, 12)
    t = 0.0
    while t < HALF + 0.05:
        scr.update(DT)
        t += DT
    assert scr.moongate_fx.view(new) == new and scr.moongate_fx.inverted
    scr.handle_event(_key())  # waits
    assert (scr.avatar_x, scr.avatar_y) == new
    while t < 2 * HALF + 0.05:
        scr.update(DT)
        t += DT
    assert not scr.moongate_fx.playing


def test_the_town_map_shows_inverted(asset_mgr):
    scr = _town(asset_mgr, audio=_Rec())
    plain = pygame.Surface((320, 200))
    scr.render(plain)
    scr._moon_step()
    shown = pygame.Surface((320, 200))
    scr.render(shown)
    r, g, b = plain.get_at((88, 88))[:3]
    assert shown.get_at((88, 88))[:3] == (255 - r, 255 - g, 255 - b)


# --- The whirlpool: no moongate in either reference ------------------------------


def test_the_whirlpool_engulf_has_no_moongate(asset_mgr, monkeypatch):
    rec = _Rec()
    scr = _overworld(asset_mgr, monkeypatch, audio=rec)
    scr._load_world_map = lambda: None
    scr._play_overworld_music = lambda: None
    scr.autosave = lambda: None
    scr.party.x, scr.party.y = 49, 35
    scr.party.transport = Transport.SHIP
    scr.whirlpool = Whirlpool(49, 35)
    scr._check_whirlpool_engulf()
    assert rec.played == [sfx.SIREN]
    assert not scr.moongate_fx.playing


def test_the_ambrosia_whirlpool_return_has_no_moongate(asset_mgr):
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.world import portal_entry

    rec = _Rec()
    party = _party(32, 57)
    party.whirlpool_return = (50, 4)
    scr = OverworldScreen(party=party, map_id=13, asset_mgr=asset_mgr, audio=rec,
                          start_x=32, start_y=57, random_encounters=False)
    assert portal_entry.step_in_whirlpool_portal(scr, 32, 58)
    assert (party.x, party.y) == (50, 4)
    assert rec.played == [sfx.SIREN]
    assert not scr.moongate_fx.playing
