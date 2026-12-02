"""Combat feedback in LairWare's order (user ruling 2026-12-02).

Every blow: its sound (the swing, the cast, the swoosh), then the missile,
then the burst on the target, then the hit sound while the burst shows.
Field spells burst only on the monsters they strike. Monsters' blows and
spells at the party follow the same rules. Under autoplay nothing waits on
a sound and a blow takes at most one autoplay step (py_exodus/combat/fx.py).
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from py_exodus import audio as sfx
from py_exodus.combat import arena as arena_mod
from py_exodus.combat import fx
from py_exodus.combat import magic
from py_exodus.combat.arena import Action
from py_exodus.combat.resolver import AttackResolution
from py_exodus.constants import Direction, Profession, Race, Spell, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party

FRAME_DT = 1.0 / 60.0


class Trace:
    """An audio stand-in that writes, frame by frame, every sound asked for
    and (through ``watch``) every flash, missile and burst as it appears."""

    enabled = True

    def __init__(self) -> None:
        self.frame = 0
        self.events: list[tuple[int, str, object]] = []

    def play_sfx(self, name, volume=None):
        self.events.append((self.frame, "sound", name))
        return True

    def play_music(self, *a, **k):
        return True

    def play_song(self, *a, **k):
        return True

    def stop_music(self):
        pass

    def music_busy(self):
        return False

    def order(self) -> list[tuple[str, object]]:
        return [(kind, what) for _, kind, what in self.events]


def watch(scr, trace: Trace) -> None:
    real = scr._on_fx_steps

    def wrapped(finished, started):
        for step in started:  # each step's picture, then its sound
            if step.kind == "burst":
                trace.events.append((trace.frame, "burst", step.pos))
            elif step.kind in ("missile", "flash"):
                trace.events.append((trace.frame, step.kind, step.tile if step.kind == "missile" else None))
            real([], [step])
        real(finished, [])

    scr._on_fx_steps = wrapped


def run(scr, trace: Trace, limit: int = 2000) -> int:
    """Play frames until the blow (and any monster turns) end; the count."""
    n = 0
    while scr._anim_stage is not None and n < limit:
        trace.frame += 1
        n += 1
        scr.update(FRAME_DT)
    assert scr._anim_stage is None
    return n


def _fighter(name: str, **kw) -> Character:
    return Character(name, "M", Race.HUMAN, Profession.FIGHTER, hp=300, max_hp=300, **kw)


def _screen(asset_mgr, members, monsters=1, audio=None):
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    party = Party()
    for m in members:
        party.add_member(m)
    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    trace = audio if audio is not None else Trace()
    scr = CombatScreen(party=party, combat_map=c_map, creature_tile="orc",
                       asset_mgr=asset_mgr, audio=trace, monster_count=monsters)
    for i, m in enumerate(scr.arena.monsters):
        m.hp = 200
        m.x, m.y = 5, 3 - i
    scr.arena.player_positions[0] = (5, 5)
    if len(members) > 1:
        scr.arena.player_positions[1] = (8, 9)
    watch(scr, trace)
    return scr, trace


@pytest.fixture
def no_monster_turns(monkeypatch):
    """The monsters stay out of a test of the party's blows."""
    monkeypatch.setattr(arena_mod.CombatArena, "execute_monster_turns", lambda self: [])


# --- The party's blows -------------------------------------------------------


def test_melee_hit_swing_then_burst_then_hit_sound(pygame_setup, asset_mgr, monkeypatch, no_monster_turns):
    monkeypatch.setattr(arena_mod, "resolve_player_attack",
                        lambda **k: AttackResolution(hit=True, damage=5, target_pos=(5, 4)))
    scr, trace = _screen(asset_mgr, [_fighter("A"), _fighter("B")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 4
    scr._execute_action(Action.attack(Direction.NORTH))
    run(scr, trace)
    assert trace.order() == [("sound", "u3_attack1"), ("burst", (5, 4)), ("sound", sfx.HIT)]
    swing, burst, hit = (f for f, _, _ in trace.events)
    # The burst waits for the swing's warble (synchronous in the original);
    # $F7 starts with the burst.
    assert burst - swing >= math.floor(sfx.sound_length("u3_attack1") / FRAME_DT)
    assert hit == burst


def test_melee_miss_still_bursts_on_the_target_with_no_hit_sound(pygame_setup, asset_mgr, monkeypatch, no_monster_turns):
    monkeypatch.setattr(arena_mod, "resolve_player_attack",
                        lambda **k: AttackResolution(hit=False, target_pos=(5, 4)))
    scr, trace = _screen(asset_mgr, [_fighter("A"), _fighter("B")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 4
    scr._execute_action(Action.attack(Direction.NORTH))
    run(scr, trace)
    assert trace.order() == [("sound", "u3_attack1"), ("burst", (5, 4))]


def test_missile_weapon_swing_flight_burst_hit(pygame_setup, asset_mgr, monkeypatch, no_monster_turns):
    monkeypatch.setattr(arena_mod, "resolve_player_attack",
                        lambda **k: AttackResolution(hit=True, damage=5, target_pos=(5, 2)))
    archer = _fighter("A", dexterity=25)
    archer.weapon = WeaponType.BOW
    scr, trace = _screen(asset_mgr, [archer, _fighter("B")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 2
    scr._execute_action(Action.attack(Direction.NORTH))
    missile = next(s for s in scr.last_fx if s.kind == "missile")
    assert missile.path[0] == (5, 4) and missile.path[-1] == (5, 2)
    run(scr, trace)
    assert trace.order() == [
        ("sound", "u3_attack1"), ("missile", fx.FIRE_TILE), ("burst", (5, 2)), ("sound", sfx.HIT),
    ]
    frames = [f for f, _, _ in trace.events]
    # The ball crosses one square per DrawMapPause (4 ticks).
    assert frames[2] - frames[1] >= len(missile.path) * 4 - 1


def _wizard(name: str = "Wiz") -> Character:
    return Character(name, "M", Race.FUZZY, Profession.WIZARD, intelligence=50, mp=99,
                     hp=300, max_hp=300)


def test_missile_spell_cast_flight_burst_hit(pygame_setup, asset_mgr, no_monster_turns):
    scr, trace = _screen(asset_mgr, [_wizard(), _fighter("B")])
    scr._execute_action(Action.cast(Spell.MITTAR, direction=Direction.NORTH))
    run(scr, trace)
    cast = sfx.spell_sound(Spell.MITTAR)
    assert trace.order() == [
        ("flash", None), ("sound", cast), ("missile", fx.MAGIC_TILE), ("burst", (5, 3)), ("sound", sfx.HIT),
    ]
    frames = [f for f, _, _ in trace.events]
    # The bolt waits for the whole cast sound, as Flashriek does.
    assert frames[2] - frames[1] >= math.floor(sfx.sound_length(cast) / FRAME_DT)


def test_missile_spell_that_strikes_nothing_fails_after_its_flight(pygame_setup, asset_mgr, no_monster_turns):
    scr, trace = _screen(asset_mgr, [_wizard(), _fighter("B")])
    scr._execute_action(Action.cast(Spell.MITTAR, direction=Direction.SOUTH))
    run(scr, trace)
    cast = sfx.spell_sound(Spell.MITTAR)
    assert trace.order() == [
        ("flash", None), ("sound", cast), ("missile", fx.MAGIC_TILE), ("sound", sfx.FAIL),
    ]


def test_mass_spell_bursts_and_hits_only_the_monsters_it_strikes(pygame_setup, asset_mgr, monkeypatch, no_monster_turns):
    scr, trace = _screen(asset_mgr, [_wizard(), _fighter("B")], monsters=3)
    struck_pos = [(m.x, m.y) for m in scr.arena.monsters]
    # BigDeath's (RandNum & 3) != 0 per monster: strike, spare, strike.
    rolls = iter([1, 0, 1])
    monkeypatch.setattr(magic.random, "randrange", lambda n: next(rolls))
    scr._execute_action(Action.cast(Spell.NOXUM))
    run(scr, trace)
    cast = sfx.spell_sound(Spell.NOXUM)
    assert trace.order() == [
        ("flash", None), ("sound", cast),
        ("burst", struck_pos[0]), ("sound", sfx.HIT),
        ("burst", struck_pos[2]), ("sound", sfx.HIT),
    ]
    # Each $F7 sounds while its own burst shows, one after the other.
    f = [fr for fr, _, _ in trace.events]
    assert f[2] == f[3] and f[4] == f[5] and f[4] > f[3]


def test_mass_spell_kills_still_show_and_sound(pygame_setup, asset_mgr, no_monster_turns, monkeypatch):
    """The bug the ruling names: a field spell's kills had no burst and no
    $F7. Every monster ZXKUQYB kills now shows both, and stays drawn until
    its burst ends."""
    cleric = Character("Cle", "F", Race.HUMAN, Profession.CLERIC, wisdom=50, mp=99,
                       hp=300, max_hp=300)
    scr, trace = _screen(asset_mgr, [cleric, _fighter("B")], monsters=2)
    for m in scr.arena.monsters:
        m.hp = 10
    monkeypatch.setattr(magic.random, "randrange", lambda n: 1)
    scr._execute_action(Action.cast(Spell.ZXKUQYB))
    assert all(m.is_dead for m in scr.arena.monsters)
    assert len(scr.dying_monsters) == 2
    run(scr, trace)
    assert [w for k, w in trace.order() if k == "sound"].count(sfx.HIT) == 2
    assert [k for k, _ in trace.order()].count("burst") == 2
    assert scr.dying_monsters == []


# --- The monsters' blows -----------------------------------------------------


def _monster_round(scr) -> None:
    """End the party's round so the monsters act (as the last member's
    action does)."""
    scr.arena.is_party_round_done = True
    scr._complete_pending_action()


@pytest.mark.parametrize("hit", [True, False])
def test_monster_melee_swoosh_then_burst_then_hit(pygame_setup, asset_mgr, monkeypatch, hit):
    monkeypatch.setattr(arena_mod, "resolve_monster_attack",
                        lambda **k: AttackResolution(hit=hit, damage=1 if hit else 0))
    scr, trace = _screen(asset_mgr, [_fighter("A")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 4  # next to A at (5, 5)
    _monster_round(scr)
    run(scr, trace)
    expected = [("sound", sfx.SWOOSH), ("burst", (5, 5))]
    if hit:
        expected.append(("sound", sfx.HIT))
    assert trace.order() == expected
    assert "PLR-1-HIT!" in scr.text_log.history or not hit


def test_monster_spell_warble_then_swoosh_burst_hit(pygame_setup, asset_mgr, monkeypatch):
    scr, trace = _screen(asset_mgr, [_fighter("A")])
    monkeypatch.setattr(scr.arena, "_figure_new_mon_position", lambda m: (0, False, None, (0, 0)))
    member = scr.party.members[0]
    monkeypatch.setattr(arena_mod, "try_monster_magic_poke",
                        lambda *a, **k: AttackResolution(hit=True, damage=1, target_pos=(5, 5)))
    _monster_round(scr)
    run(scr, trace)
    assert trace.order() == [
        ("flash", None), ("sound", sfx.MONSTER_SPELL), ("sound", sfx.SWOOSH),
        ("burst", (5, 5)), ("sound", sfx.HIT),
    ]
    burst = next(s for s in scr.last_monster_fx if s.kind == "burst")
    assert burst.tile == fx.MAGIC_TILE
    assert member.hp <= 300


def test_monster_fire_sweep_flight_burst_hit(pygame_setup, asset_mgr, monkeypatch):
    """monshoot: the cannon sweep, the ball square by square, then the burst
    and $F7 on the member it reaches."""
    scr, trace = _screen(asset_mgr, [_fighter("A")])
    m = scr.arena.monsters[0]
    m.tile = "dragon"
    m.x, m.y = 5, 1
    monkeypatch.setattr(arena_mod.random, "randint", lambda a, b: 0)  # fires (< 128)
    _monster_round(scr)
    run(scr, trace)
    assert trace.order() == [
        ("sound", sfx.CANNON), ("missile", fx.FIRE_TILE), ("burst", (5, 5)), ("sound", sfx.HIT),
    ]


# --- Autoplay never waits on a sound -------------------------------------------


@pytest.mark.parametrize("interval", [0.01, 0.08])
def test_autoplay_blows_take_at_most_one_step(pygame_setup, asset_mgr, monkeypatch, interval):
    """At any autoplay speed (0.01 s is the fastest) a blow, a cast (whose
    warble lasts seconds) and a monster round each take at most one
    autoplay step of frames, sound or no sound."""
    monkeypatch.setattr(arena_mod, "resolve_monster_attack",
                        lambda **k: AttackResolution(hit=True, damage=1))
    scr, trace = _screen(asset_mgr, [_wizard(), _fighter("B")], monsters=3)
    scr.manager = SimpleNamespace(autoplay_enabled=True, autoplay_step_interval=interval,
                                  auto_combat_enabled=False)
    bound = math.ceil(interval / FRAME_DT) + 1

    scr._execute_action(Action.cast(Spell.MITTAR, direction=Direction.NORTH))
    assert run(scr, trace) <= bound
    assert sfx.spell_sound(Spell.MITTAR) in [w for k, w in trace.order() if k == "sound"]

    scr.arena.monsters[1].x, scr.arena.monsters[1].y = 8, 8  # next to B at (8, 9)
    scr._execute_action(Action.attack(Direction.NORTH))  # B's swing ends the round
    frames = run(scr, trace)
    assert frames <= 2 * bound  # the swing's timeline, then the monsters'
    assert scr.last_monster_fx, "the monsters' round was shown"


# --- A key during a playback only skips it ---------------------------------------


def _key(scr, key):
    import pygame

    uni = " " if key == pygame.K_SPACE else ""
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=uni))


def test_a_key_that_skips_the_monsters_playback_does_not_also_pass(pygame_setup, asset_mgr, monkeypatch):
    import pygame

    monkeypatch.setattr(arena_mod, "resolve_monster_attack",
                        lambda **k: AttackResolution(hit=True, damage=1))
    scr, trace = _screen(asset_mgr, [_fighter("A"), _fighter("B")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 4
    _monster_round(scr)
    assert scr._anim_stage == "monsters"
    acted = []
    monkeypatch.setattr(scr, "_execute_action", lambda action: acted.append(action))
    idx = scr.arena.active_party_member_idx
    _key(scr, pygame.K_SPACE)
    assert scr._anim_stage is None  # skipped
    assert acted == [] and scr.arena.active_party_member_idx == idx
    _key(scr, pygame.K_SPACE)  # the next key is a command again
    assert len(acted) == 1


def test_a_key_during_the_killing_blow_of_a_wipe_does_not_end_the_game(pygame_setup, asset_mgr, monkeypatch):
    import pygame

    from py_exodus.combat.resolver import _deal_monster_damage_to_member

    def killing_blow(**k):
        _deal_monster_damage_to_member(k["target_player"], 9999)
        return AttackResolution(hit=True, damage=9999, killed=True)

    monkeypatch.setattr(arena_mod, "resolve_monster_attack", killing_blow)
    scr, trace = _screen(asset_mgr, [_fighter("A")])
    scr.arena.monsters[0].x, scr.arena.monsters[0].y = 5, 4
    _monster_round(scr)
    assert scr.arena.is_finished and scr._anim_stage == "monsters"
    exits = []
    monkeypatch.setattr(scr, "_handle_defeat_exit", lambda: exits.append(1))
    _key(scr, pygame.K_RETURN)
    assert exits == []  # the key only skipped the playback
    assert "Press Enter to continue." in scr.text_log.history
    _key(scr, pygame.K_RETURN)
    assert exits == [1]


def test_manual_auto_combat_after_autoplay_runs_in_game_time(pygame_setup, asset_mgr, no_monster_turns):
    """Autoplay leaves its step in auto_combat_interval; with autoplay off,
    Tab auto-combat goes back to its own pace and a blow's bursts keep time
    with their sounds."""
    from py_exodus.screens.combat_screen import AUTO_COMBAT_INTERVAL

    scr, trace = _screen(asset_mgr, [_fighter("A"), _fighter("B")])
    scr.manager = SimpleNamespace(autoplay_enabled=False, autoplay_step_interval=0.08,
                                  auto_combat_enabled=True)
    scr.auto_combat = True
    scr.auto_combat_interval = 0.08  # left by autoplay
    scr._execute_action(Action.attack(Direction.NORTH))
    scr.update(0.01)
    assert scr.auto_combat_interval == AUTO_COMBAT_INTERVAL
    assert scr._timeline.index == 0 and scr._timeline.elapsed == pytest.approx(0.01)
