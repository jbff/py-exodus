"""LairWare's sound effects, played where LairWare plays them.

Every sound effect is one of LairWare's (refs/ultima3/Resources/Sounds,
copied to assets/sound under the same names); the Java port's are gone, and
so are LairWare's own inventions (user ruling 2026-12-01): only Error1,
ForceField, CombatStart, Attack, Hit, Ouch and Swish (LairWare's Swish3)
remain, and every spell cast plays the Java port's magic.ogg.
Each test pins the sound of one event to LairWare's PlaySoundFile call
(File.c:line in the docstring). Game logic below the screens sends its
sounds through ``audio.cue``; the ``cues`` fixture records them.
"""
from __future__ import annotations

import inspect
import random
import re
from pathlib import Path

import pygame
import pytest

from py_exodus import audio as audio_mod
from py_exodus.audio import MUSIC_TRACKS, AudioManager, spell_cast_sounds, spell_sound
from py_exodus.combat.magic import SpellResult
from py_exodus.constants import Direction, Profession, Race, Spell, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.world.map import DungeonMap, DungeonTile

SOUND_DIR = Path("assets/sound")

#: The Java port's (gdx-exodus) sound files, all replaced but magic.ogg,
#: the casting sound (user ruling 2026-12-01).
JAVA_SOUNDS = (
    "blocked", "boom", "cannon", "enemy_magic_proj", "giggle",
    "moongate_flash", "pc_attack", "title_fade", "tornado", "trigger",
    "walk_normal", "AncientSpirits", "DivineMed",
)

_CALL = re.compile(r"""(?:play_sfx|play_music|cue)\(\s*f?["']([^"']+)["']""")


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
    previous = audio_mod.set_cue_sink(rec)
    yield rec
    audio_mod.set_cue_sink(previous)


def _member(name="Hero", sex="M", hp=200, **kw) -> Character:
    return Character(name, sex, Race.HUMAN, Profession.FIGHTER, hp=hp, max_hp=300, **kw)


def _party(*members: Character) -> Party:
    party = Party()
    for m in members or (_member(),):
        party.add_member(m)
    return party


def _source_names() -> set[str]:
    """Every sound name the code plays by literal (an f-string's stem as
    <stem>1-4)."""
    names: set[str] = set()
    for path in Path("py_exodus").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        # A call's other literals too: cue("DeathFemale" if ... else "DeathMale").
        for line in text.splitlines():
            if _CALL.search(line):
                names.update(re.findall(r'"([A-Z][A-Za-z0-9]+)"', line))
        for name in _CALL.findall(text):
            if "{" in name:
                stem = name.split("{")[0]
                names.update(f"{stem}{n}" for n in range(1, 5))
            else:
                names.add(name)
    if audio_mod.SPELL_CAST_SOUND is not None:
        names.add(audio_mod.SPELL_CAST_SOUND)
    names.update(re.findall(r'"([A-Z][A-Za-z0-9]+)"', inspect.getsource(spell_cast_sounds)))
    return names


# --- The sound files ------------------------------------------------------


def test_every_sound_the_code_plays_exists():
    am = AudioManager(enabled=False)
    missing = sorted(n for n in _source_names() if am.resolve_sound_file(n) is None)
    assert missing == []


def test_every_sound_file_is_played():
    """No file in assets/sound sits unused."""
    used = {Path(n).stem.lower() for n in _source_names()}
    used |= {Path(v).stem.lower() for v in MUSIC_TRACKS.values()}
    unused = sorted(p.name for p in SOUND_DIR.iterdir() if p.stem.lower() not in used)
    assert unused == []


def test_the_java_ports_sounds_are_gone():
    left = sorted(p.name for p in SOUND_DIR.iterdir() if p.stem in JAVA_SOUNDS)
    assert left == []
    assert not (_source_names() & set(JAVA_SOUNDS))


# LairWare-only sounds the user ruled out as not the original game's.
NOT_ORIGINAL = (
    "Shrine", "LBLevelRise",
    # User ruling 2026-12-01: LairWare's own embellishments.
    "Step", "HorseWalk", "Bump", "MountHorse", "Moongate", "Sink", "Creak",
    "Alarm", "TorchIgnite", "Dissolve", "Shoot", "DeathMale", "DeathFemale",
    "MonsterSpell", "BigDeath", "Immolate", "Downwards", "Upwards",
    "Invocation", "Heal", "MiscSpell", "FailedSpell", "Error2",
    "Swish1", "Swish2", "Swish3", "Swish4",
)

#: What is left: user ruling 2026-12-01.
KEPT = ("Error1", "ForceField", "CombatStart", "Attack", "Hit", "Ouch", "Swish")


def test_lairware_only_sounds_are_gone():
    """User 2026-12-01: the level-up bell (LBLevelRise), the shrine chant
    and LairWare's other inventions are not original; none ships or plays."""
    left = sorted(p.name for p in SOUND_DIR.iterdir() if p.stem in NOT_ORIGINAL)
    assert left == []
    assert not (_source_names() & set(NOT_ORIGINAL))


def test_only_the_kept_sound_effects_ship():
    wavs = sorted(p.stem for p in SOUND_DIR.glob("*.wav"))
    assert wavs == sorted(KEPT)
    oggs = {p.stem for p in SOUND_DIR.glob("*.ogg")}
    assert oggs - {Path(v).stem for v in MUSIC_TRACKS.values()} == {"magic"}
    allowed = set(KEPT) | {"magic"} | {Path(v).stem for v in MUSIC_TRACKS.values()} | set(MUSIC_TRACKS)
    assert _source_names() <= allowed


# --- The dungeon ------------------------------------------------------------


def _dungeon(tile, party, rng=None):
    from py_exodus.world.dungeon import DungeonState

    dmap = DungeonMap(id=99, name="T", width=16, height=16, levels=8)
    dmap.tiles = [
        [[DungeonTile.WALL if x in (0, 15) or y in (0, 15) else DungeonTile.FLOOR
          for x in range(16)] for y in range(16)]
        for _ in range(8)
    ]
    dmap.level_texts = [""] * 8
    dmap.set_tile(5, 4, 0, tile)
    return DungeonState(dmap, 5, 5, 0, Direction.NORTH, party=party,
                        rng=rng or random.Random(1), random_encounters=False)


def test_gremlins_play_ouch(cues):
    """UltimaDngn.c:330: PlaySoundFile(CFSTR("Ouch"), FALSE) (was the
    Java port's giggle)."""
    state = _dungeon(DungeonTile.GREMLINS, _party(_member(food=150)))
    state.move_forward()
    assert cues.played == ["Ouch"]


def test_the_strange_wind_is_silent(cues):
    """UltimaDngn.c:281-284: message 158 and the torch out, no sound (was
    the Java port's tornado)."""
    state = _dungeon(DungeonTile.WIND_TRAP, _party())
    state.move_forward()
    assert cues.played == []


def test_the_trap_is_bombtraps_hit_on_each_member(cues):
    """BombTrap's Hit per living member (UltimaMain.c:1734); was the Java
    port's boom. UltimaDngn.c:288's Step is dropped (user 2026-12-01)."""
    rng = random.Random()
    rng.randint = lambda a, b: b  # the disarm roll fails; full damage
    party = _party(_member("A", hp=300), _member("B", hp=300))
    state = _dungeon(DungeonTile.PIT_TRAP, party, rng)
    state.move_forward()
    assert cues.played == ["Hit", "Hit"]


def test_the_damage_fountain_and_the_mark_hit(cues):
    """UltimaDngn.c:265 (the damage fountain) and 313 (the brand)."""
    state = _dungeon(DungeonTile.FOUNTAIN_ACID, _party(_member(hp=300)))
    state.x, state.y = 5, 4
    state.drink_fountain(0)
    assert cues.played == ["Hit"]
    cues.played.clear()
    state.dmap.set_tile(5, 4, 0, DungeonTile.MARK_KINGS)
    state.touch_mark(0)
    assert cues.played == ["Hit"]


def test_walking_the_dungeon_is_quiet_and_a_wall_beeps(pygame_setup):
    """LairWare Forward/Left/Right make no sound; a wall (NoGo's Bump,
    UltimaDngn.c:353-354, UltimaMain.c:3280) is Error1 (user 2026-12-01)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen

    dmap = _dungeon(DungeonTile.FLOOR, _party()).dmap
    rec = Recorder()
    scr = DungeonScreen(party=_party(), dungeon_map=dmap, audio=rec, start_x=5,
                        start_y=5, start_z=0, start_dir=Direction.NORTH)
    scr.state.random_encounters_enabled = False
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert rec.played == []
    scr.state.y = 1
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert rec.played == ["Error1"]


# --- Chests -------------------------------------------------------------------


def test_chest_trap_evaded_is_ouch_and_the_booty_silent(cues, monkeypatch):
    """GetChest: an evaded trap is Ouch (UltimaMain.c:1633); the booty's
    Creak (1684) is dropped (user 2026-12-01)."""
    from py_exodus.world import chests

    rolls = iter([0, 0])  # a trap; the disarm roll succeeds
    monkeypatch.setattr(chests.random, "randrange", lambda n: next(rolls, 0))
    party = _party()
    chests.open_chest(party, party.members[0])
    assert cues.played == ["Ouch"]


def test_bomb_trap_hits_each_living_member(cues, monkeypatch):
    """Case 2 BombTrap: a Hit per living member (UltimaMain.c:1734), no
    booty."""
    from py_exodus.world import chests

    monkeypatch.setattr(chests, "steal_disarm_fails", lambda m: True)
    rolls = iter([0, 2, 2])  # a trap; the type roll: 2 & 2 & 3 = bomb
    monkeypatch.setattr(chests.random, "randrange", lambda n: next(rolls, 0))
    party = _party(_member("A"), _member("B"))
    chests.open_chest(party, party.members[0])
    assert cues.played == ["Hit", "Hit"]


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
            m.submorsels = 400
        return scr, rec

    return make


def test_lava_step_is_step_attack_and_a_hit_per_member_burned(overworld, cues):
    """ValidDir (UltimaMain.c:3196-3216): Attack on the lava, a Hit for each
    member it burns (the Mark of Fire spares), and no Step (Step only plays
    for tiles below 48; lava is 132)."""
    marked = _member("Marked")
    marked.marks[1] = 1
    scr, rec = overworld(49, 35, _party(_member("Bare"), marked))  # lava at (50, 35)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, unicode=""))
    assert (scr.party.x, scr.party.y) == (50, 35)
    assert rec.played == []
    assert cues.played == ["Attack", "Hit"]


def test_walking_is_silent_and_a_bump_beeps(overworld, monkeypatch):
    """ValidDir's Step and HorseWalk (UltimaMain.c:3212-3216) are dropped;
    a blocked step (NoGo's Bump, 3280) is Error1 (user 2026-12-01)."""
    for transport in (Transport.FOOT, Transport.HORSE):
        scr, rec = overworld(49, 35)
        scr.party.transport = transport
        # South onto grass (49, 36); west is lava, which plays its burn instead.
        scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, unicode=""))
        assert (scr.party.x, scr.party.y) == (49, 36)
        assert rec.played == []
    import py_exodus.screens.overworld as ow

    scr, rec = overworld(49, 35)
    monkeypatch.setattr(ow, "can_move_to", lambda *a, **k: False)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, unicode=""))
    assert (scr.party.x, scr.party.y) == (49, 35)
    assert rec.played[:1] == ["Error1"]


def test_the_force_field_strikes_with_its_sound(asset_mgr, cues):
    """ValidDir (UltimaMain.c:3180, 3185): ForceField, then the struck
    member's Hit."""
    from py_exodus.world import tile_effects

    party = _party(_member(hp=300))
    energy = asset_mgr.get_tile_by_name("energy_field")
    assert tile_effects.apply_force_field_strike(party, energy)
    assert cues.played == ["ForceField", "Hit"]


def test_a_death_is_silent(cues):
    """HPSubtract's death cries (UltimaMain.c:3265-3270) are dropped (user
    2026-12-01)."""
    party = _party(_member("Ann", "F", hp=10), _member("Bob", "M", hp=10), _member("Cy", "O", hp=10))
    for m in party.members:
        m.apply_damage(20, True)
        m.apply_damage(20, True)
    assert cues.played == []


def test_a_failed_theft_is_ouch(cues):
    """Steal (UltimaMain.c:2272-2273): Ouch as the guards turn; the Alarm is
    dropped (user 2026-12-01)."""
    from py_exodus import special_commands

    rng = random.Random()
    rolls = iter([255, 0])  # StealDisarmFail fails; then the guards (& 3 == 0)
    rng.randrange = lambda n: next(rolls)
    party = _party()
    special_commands.do_steal(party, party.members[0], 5, 5, Direction.NORTH, None, rng=rng)
    assert cues.played == ["Ouch"]


def test_unlock_is_silent(asset_mgr, cues):
    """Unlock (UltimaMain.c:2427): the door's Creak is dropped (user
    2026-12-01)."""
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


# --- Combat and spells ---------------------------------------------------------------


def test_every_spell_casts_with_magic():
    """User 2026-12-01: Flashriek's sounds are LairWare's own; every spell
    casts with the Java port's magic.ogg, through the one SPELL_CAST_SOUND."""
    assert audio_mod.SPELL_CAST_SOUND == "magic"
    assert all(spell_sound(sp) == "magic" for sp in Spell)
    assert AudioManager(enabled=False).resolve_sound_file("magic") == SOUND_DIR / "magic.ogg"


def test_a_cast_works_fails_or_is_refused():
    """Every cast that ran is magic, then Ouch on a failure (for
    FailedSpell, UltimaSpellCombat.c:540; user 2026-12-01) or a Hit per
    target struck, else nothing more; a refusal before it ran is silent."""
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.MITTAR, hit=True)) == ["magic", "Hit"]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.MITTAR)) == ["magic"]
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR)) == ["magic", "Ouch"]
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR, executed=False)) == []
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.ALTAIR)) == ["magic"]
    assert spell_cast_sounds(SpellResult(success=True), Spell.SANCTU) == ["magic"]


def test_an_area_spell_hits_once_per_monster_struck():
    """BigDeath (UltimaSpellCombat.c:475-495): a Hit for each monster
    struck; Necorp strikes none."""
    res = SpellResult(success=True, spell=Spell.NOXUM, targets_affected=3)
    assert spell_cast_sounds(res) == ["magic", "Hit", "Hit", "Hit"]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.NOXUM)) == ["magic"]
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.NECORP, targets_affected=3)) == ["magic"]


def test_the_casting_sound_plugs_in_in_one_place(monkeypatch):
    """SPELL_CAST_SOUND is the one place the casting sound is set."""
    monkeypatch.setattr(audio_mod, "SPELL_CAST_SOUND", None)
    assert all(spell_sound(sp) is None for sp in Spell)
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR)) == ["Ouch"]


def test_a_monster_cast_is_magic(cues, monkeypatch, pygame_setup, asset_mgr):
    """monmagic (UltimaSpellCombat.c:1150): the casting sound, then the
    blow's Attack (and a Hit when it lands)."""
    from py_exodus.combat import arena as arena_mod
    from py_exodus.combat.resolver import AttackResolution
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    scr = CombatScreen(party=_party(), combat_map=c_map, creature_tile="orc",
                       asset_mgr=asset_mgr, audio=Recorder(), monster_count=1)
    arena = scr.arena
    monster = arena.monsters[0]
    monkeypatch.setattr(arena, "_figure_new_mon_position", lambda m: (0, False, None, (0, 0)))
    monkeypatch.setattr(arena_mod, "try_monster_magic_poke",
                        lambda *a, **k: AttackResolution(hit=False))
    cues.played.clear()
    arena._execute_single_monster_ai(monster)
    assert cues.played[:2] == ["magic", "Attack"]


def test_a_combat_cast_plays_magic_then_its_hits_in_sequence(pygame_setup, asset_mgr, monkeypatch):
    """The cast flash plays magic; the Hits follow one by one after it."""
    from types import SimpleNamespace

    from py_exodus.combat.arena import Action
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    rec = Recorder()
    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    scr = CombatScreen(party=_party(), combat_map=c_map, creature_tile="orc",
                       asset_mgr=asset_mgr, audio=rec, monster_count=1)
    scr.on_enter()
    rec.played.clear()
    spell_res = SpellResult(success=True, spell=Spell.NOXUM, targets_affected=2)
    monkeypatch.setattr(scr.arena, "execute_player_action",
                        lambda idx, action: SimpleNamespace(
                            success=True, spell_res=spell_res, attack_res=None,
                            attack_refused=False, dying=[]))
    monkeypatch.setattr(scr, "_complete_pending_action", lambda: setattr(scr, "_anim_stage", None))
    scr._execute_action(Action.cast(Spell.NOXUM))
    assert rec.played == ["magic"]
    scr.update(0.16)
    assert rec.played == ["magic", "Hit"]
    scr.update(0.21)
    assert rec.played == ["magic", "Hit", "Hit"]


def test_a_monster_blow_is_attack_then_hit(cues, monkeypatch):
    """afternext (UltimaSpellCombat.c:1206, 1232): Attack, and a Hit when it
    lands."""
    from py_exodus.combat.arena import CombatArena
    from py_exodus.combat.resolver import AttackResolution

    CombatArena._cue_afternext(AttackResolution(hit=True))
    CombatArena._cue_afternext(AttackResolution(hit=False, poisoned=True))
    assert cues.played == ["Attack", "Hit", "Ouch", "Attack"]


def test_combat_starts_once_a_move_is_silent_and_a_bump_beeps(pygame_setup, asset_mgr, monkeypatch):
    """CombatStart as the fight opens (UltimaSpellCombat.c:915), once even
    when the screen is re-entered; a member's move is silent (its Step, 645,
    dropped) and a refused move is Error1 (HandleMove's Bump, 845; user
    2026-12-01). A swing is the one Swish for every member."""
    from py_exodus.combat.arena import Action
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    rec = Recorder()
    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    scr = CombatScreen(party=_party(), combat_map=c_map, creature_tile="orc",
                       asset_mgr=asset_mgr, audio=rec, monster_count=1)
    scr.on_enter()
    scr.on_enter()
    assert rec.played == ["CombatStart"]
    rec.played.clear()
    pos = scr.arena.player_positions[0]
    free = next(d for d in (Direction.NORTH, Direction.SOUTH, Direction.EAST, Direction.WEST)
                if scr.arena.combat_map.get_tile(pos[0] + d.dx, pos[1] + d.dy) is not None
                and not any((m.x, m.y) == (pos[0] + d.dx, pos[1] + d.dy) for m in scr.arena.monsters))
    scr._execute_action(Action.move(free))
    assert rec.played == []
    real = scr.arena.execute_player_action

    def refused(idx, action):
        res = real(idx, action)
        res.success = False
        return res

    monkeypatch.setattr(scr.arena, "execute_player_action", refused)
    scr._execute_action(Action.move(free))
    assert rec.played == ["Error1"]


def test_the_wrong_card_is_a_hit():
    """OtherCommand INSERT (UltimaMisc.c:2335): the wrong card is a Hit (was
    the Java port's AncientSpirits)."""
    text = Path("py_exodus/screens/final.py").read_text(encoding="utf-8")
    assert '"AncientSpirits"' not in text
    assert 'play_sfx("Hit")  # the wrong card, UltimaMisc.c:2335' in text


# --- LairWare's error beeps ---------------------------------------------------
# ErrorTone plays Error1 (UltimaSound.m:59-61); What2 and NotHere call it
# (UltimaMain.c:2776-2784); What() and the combat's unusable letter play
# Error2 (UltimaMain.c:2773, UltimaSpellCombat.c:1072), which is silent now
# (user ruling 2026-12-01).


def _press(screen, key, uni=""):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=uni))


def test_board_what_and_fire_on_foot_beep(overworld):
    """Board with nothing here and Fire off a ship: What2's ErrorTone
    (UltimaMain.c:1381, 1527)."""
    scr, rec = overworld(49, 35)
    _press(scr, pygame.K_b, "b")
    assert rec.played == ["Error1"]
    rec.played.clear()
    _press(scr, pygame.K_f, "f")
    assert rec.played == ["Error1"]


def test_descend_klimb_and_ignite_beep_on_the_surface(overworld):
    """D and K are What2, I NotHere off the dungeon (UltimaMain.c:1391,
    2015, 1959); the port prints nothing, the beep stays."""
    scr, rec = overworld(49, 35)
    for key, uni in ((pygame.K_d, "d"), (pygame.K_k, "k"), (pygame.K_i, "i")):
        _press(scr, key, uni)
    assert rec.played == ["Error1"] * 3


def test_enter_in_a_town_is_what(pygame_setup, asset_mgr):
    """Enter inside a town is What() (UltimaMain.c:1403-1406): silent, its
    Error2 dropped (user 2026-12-01)."""
    from py_exodus.screens.town import TownScreen

    rec = Recorder()
    scr = TownScreen(party=_party(), map_id=3, asset_mgr=asset_mgr, audio=rec,
                     start_x=32, start_y=32)
    scr.avatar_x, scr.avatar_y = 32, 32
    _press(scr, pygame.K_e, "e")
    assert rec.played == []


def test_no_ladder_is_invalcmd(pygame_setup):
    """dKlimb off a ladder is InvalCmd: ErrorTone (UltimaDngn.c:427, 489)."""
    from py_exodus.screens.dungeon_screen import DungeonScreen

    dmap = _dungeon(DungeonTile.FLOOR, _party()).dmap
    rec = Recorder()
    scr = DungeonScreen(party=_party(), dungeon_map=dmap, audio=rec, start_x=5,
                        start_y=5, start_z=0, start_dir=Direction.NORTH)
    scr.state.random_encounters_enabled = False
    _press(scr, pygame.K_k, "k")
    assert rec.played == ["Error1"]


def test_an_unusable_combat_letter_is_silent(pygame_setup, asset_mgr):
    """A letter combat has no use for: "NOT USABLE CMD!" (UltimaSpellCombat.c:
    1070-1072); its Error2 is dropped (user 2026-12-01)."""
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    rec = Recorder()
    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_g.json")
    scr = CombatScreen(party=_party(), combat_map=c_map, creature_tile="orc",
                       asset_mgr=asset_mgr, audio=rec, monster_count=1)
    scr.on_enter()
    rec.played.clear()
    _press(scr, pygame.K_b, "b")
    assert rec.played == []


def test_hand_more_than_the_giver_has(cues):
    """HandEquip "Not enough!" (UltimaMain.c:1799-1802)."""
    from py_exodus.screens.member_prompts import prompt_hand
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    party = _party(_member("A", food=10), _member("B", food=10))
    prompt_hand(log, party)
    for answer in ("1", "2", "F", "50"):
        log.submit_input(answer)
    assert "Not enough!" in log.history[-1]
    assert cues.played == ["Error1"]


def test_readying_a_weapon_not_owned(cues, asset_mgr):
    """ReadyWeapon "Not owned!" (UltimaMain.c:2231-2233)."""
    from py_exodus.screens.member_prompts import prompt_ready_weapon
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_ready_weapon(log, _party(), asset_mgr)
    log.submit_input("1")
    log.submit_input("P")
    assert "Failed!" in log.history[-1]
    assert cues.played == ["Error1"]


def test_ztats_of_an_empty_slot(cues):
    """DoStats on an empty slot (UltimaMacIF.c:1372-1374)."""
    from types import SimpleNamespace

    from py_exodus.screens.member_prompts import prompt_ztats
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_ztats(log, SimpleNamespace(inspect_index=None), _party())
    log.submit_input("3")
    assert cues.played == ["Error1"]


def test_the_oracle_without_the_gold(cues):
    """Shop 6 "WHAT? CAN'T PAY!" (UltimaMisc.c:2073-2077)."""
    from types import SimpleNamespace

    from py_exodus.screens.vendor_dialog import OracleVendorDialog
    from py_exodus.ui.text_log import TextLog

    member = _member(gold=100)
    dialog = OracleVendorDialog(SimpleNamespace(vendor_type="oracle"), member, TextLog())
    assert dialog._check_can_pay(500) is False
    assert cues.played == ["Error1"]


def test_digging_in_the_wrong_place(cues):
    """Dig off Sosaria is NotHere (UltimaMisc.c:2430-2431)."""
    from py_exodus import special_commands

    party = _party()
    assert special_commands.do_dig(party, party.members[0], 0, 0, None) == special_commands.NOT_HERE
    assert cues.played == ["Error1"]


def test_insert_away_from_the_machine(cues):
    """INSERT where no slot is: NotHere (UltimaMisc.c:2309-2311)."""
    from types import SimpleNamespace

    from py_exodus.screens.final import prompt_insert_card
    from py_exodus.ui.text_log import TextLog

    screen = SimpleNamespace(map_id=0, game_map=None, text_log=TextLog())
    prompt_insert_card(screen, 1, 1)
    assert cues.played == ["Error1"]


def test_chest_gold_overflowing(cues, monkeypatch):
    """GetChestBooty past 9999 gold: "(overflowing!)" and ErrorTone
    (UltimaMain.c:1695-1698)."""
    from py_exodus.world import chests

    monkeypatch.setattr(chests.random, "randrange", lambda n: 100 if n == 101 else 255)
    member = _member(gold=9990)
    chests.chest_booty(member)
    assert member.gold == 9999
    assert cues.played == ["Error1"]
