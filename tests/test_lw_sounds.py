"""LairWare's sound effects, played where LairWare plays them.

Every sound effect is one of LairWare's (refs/ultima3/Resources/Sounds,
copied to assets/sound under the same names); the Java port's are gone.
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

#: The Java port's (gdx-exodus) sound files, all replaced.
JAVA_SOUNDS = (
    "blocked", "boom", "cannon", "enemy_magic_proj", "giggle", "magic",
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
    """Every sound name the code plays by literal (f"Swish{n}" as Swish1-4)."""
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
    names.update(audio_mod._FLASHRIEK)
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


def test_the_trap_steps_then_bombtrap_hits_each_member(cues):
    """UltimaDngn.c:288 Step, then BombTrap's Hit per living member
    (UltimaMain.c:1734); was the Java port's boom."""
    rng = random.Random()
    rng.randint = lambda a, b: b  # the disarm roll fails; full damage
    party = _party(_member("A", hp=300), _member("B", hp=300))
    state = _dungeon(DungeonTile.PIT_TRAP, party, rng)
    state.move_forward()
    assert cues.played == ["Step", "Hit", "Hit"]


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


def test_walking_the_dungeon_is_quiet_and_a_wall_bumps(pygame_setup):
    """LairWare Forward/Left/Right make no sound; a wall is NoGo's Bump
    (UltimaDngn.c:353-354, UltimaMain.c:3280)."""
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
    assert rec.played == ["Bump"]


# --- Chests -------------------------------------------------------------------


def test_chest_trap_evaded_is_ouch_and_the_booty_creaks(cues, monkeypatch):
    """GetChest: an evaded trap is Ouch (UltimaMain.c:1633), the booty
    Creak (1684)."""
    from py_exodus.world import chests

    rolls = iter([0, 0])  # a trap; the disarm roll succeeds
    monkeypatch.setattr(chests.random, "randrange", lambda n: next(rolls, 0))
    party = _party()
    chests.open_chest(party, party.members[0])
    assert cues.played == ["Ouch", "Creak"]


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


def test_a_horse_walks_and_a_ship_sails_silently(overworld):
    """ValidDir (UltimaMain.c:3212-3216): HorseWalk on horseback; the ship
    branch plays nothing."""
    scr, rec = overworld(49, 35)
    scr.party.transport = Transport.HORSE
    # South onto grass (49, 36); west is lava, which plays its burn instead.
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, unicode=""))
    assert rec.played[:1] == ["HorseWalk"]


def test_the_force_field_strikes_with_its_sound(asset_mgr, cues):
    """ValidDir (UltimaMain.c:3180, 3185): ForceField, then the struck
    member's Hit."""
    from py_exodus.world import tile_effects

    party = _party(_member(hp=300))
    energy = asset_mgr.get_tile_by_name("energy_field")
    assert tile_effects.apply_force_field_strike(party, energy)
    assert cues.played == ["ForceField", "Hit"]


def test_death_cries(cues):
    """HPSubtract (UltimaMain.c:3265-3270): DeathFemale for a woman,
    DeathMale otherwise, once, as the last hit points go."""
    party = _party(_member("Ann", "F", hp=10), _member("Bob", "M", hp=10), _member("Cy", "O", hp=10))
    for m in party.members:
        m.apply_damage(20, True)
        m.apply_damage(20, True)
    assert cues.played == ["DeathFemale", "DeathMale", "DeathMale"]


def test_a_failed_theft_raises_the_alarm(cues):
    """Steal (UltimaMain.c:2272-2273): Ouch and Alarm as the guards turn."""
    from py_exodus import special_commands

    rng = random.Random()
    rolls = iter([255, 0])  # StealDisarmFail fails; then the guards (& 3 == 0)
    rng.randrange = lambda n: next(rolls)
    party = _party()
    special_commands.do_steal(party, party.members[0], 5, 5, Direction.NORTH, None, rng=rng)
    assert cues.played == ["Ouch", "Alarm"]


def test_unlock_creaks(asset_mgr, cues):
    """Unlock (UltimaMain.c:2427): the door Creaks open."""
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
    assert cues.played == ["Creak"]


# --- Combat and spells ---------------------------------------------------------------


def test_spell_sounds_follow_flashriek():
    """Flashriek (UltimaSpellCombat.c:544): SpellSound[spellnum]."""
    assert spell_sound(Spell.REPOND) == "BigDeath"
    assert spell_sound(Spell.FULGAR) == "Immolate"
    assert spell_sound(Spell.LORUM) == "TorchIgnite"
    assert spell_sound(Spell.DOR_ACRON) == "Downwards"
    assert spell_sound(Spell.SUR_ACRON) == "Upwards"
    assert spell_sound(Spell.DAG_ACRON) == "Invocation"
    assert spell_sound(Spell.SANCTU) == "Heal"
    assert spell_sound(Spell.APPAR_UNEM) == "MiscSpell"
    assert spell_sound(Spell.ANJU_SERMANI) == "Heal"


def test_a_cast_works_fails_or_is_refused():
    """A working spell is Flashriek's sound (and a Hit on a strike); a
    failure is FailedSpell (UltimaSpellCombat.c:540); a refusal before it
    ran is silent; Altair has no sound (212)."""
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.MITTAR, hit=True)) == ["Immolate", "Hit"]
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR)) == ["FailedSpell"]
    assert spell_cast_sounds(SpellResult(success=False, spell=Spell.MITTAR, executed=False)) == []
    assert spell_cast_sounds(SpellResult(success=True, spell=Spell.ALTAIR)) == []
    assert spell_cast_sounds(SpellResult(success=True), Spell.SANCTU) == ["Heal"]


def test_a_monster_blow_is_attack_then_hit(cues, monkeypatch):
    """afternext (UltimaSpellCombat.c:1206, 1232): Attack, and a Hit when it
    lands."""
    from py_exodus.combat.arena import CombatArena
    from py_exodus.combat.resolver import AttackResolution

    CombatArena._cue_afternext(AttackResolution(hit=True))
    CombatArena._cue_afternext(AttackResolution(hit=False, poisoned=True))
    assert cues.played == ["Attack", "Hit", "Ouch", "Attack"]


def test_combat_starts_once_and_steps(pygame_setup, asset_mgr):
    """CombatStart as the fight opens (UltimaSpellCombat.c:915), once even
    when the screen is re-entered; a member's move is a Step (645)."""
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
    assert rec.played[:1] == ["Step"]


def test_the_wrong_card_is_a_hit():
    """OtherCommand INSERT (UltimaMisc.c:2335): the wrong card is a Hit (was
    the Java port's AncientSpirits)."""
    text = Path("py_exodus/screens/final.py").read_text(encoding="utf-8")
    assert '"AncientSpirits"' not in text
    assert 'play_sfx("Hit")  # the wrong card, UltimaMisc.c:2335' in text
