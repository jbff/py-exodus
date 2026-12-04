"""Tests for APPAR_UNEM chest pipeline (Java GameScreen.getChest
/ DungeonScreen.getChest with disarmed=true) and the dungeon spells
(Java SpellUtil.spellYup/spellZdown/spellLibRec/spellXit)."""
import contextlib
import random as pyrandom
import re

import pytest
from py_exodus.assets import AssetManager
from py_exodus.constants import Direction, Profession, Race, Spell, Status, Transport
from py_exodus.combat.magic import cast_spell
from py_exodus.combat.arena import CombatArena
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.world.dungeon import DungeonState
from py_exodus.world.map import DungeonMap, DungeonTile
from py_exodus.world.loader import MapLoader


@contextlib.contextmanager
def seeded_random_state(seed):
    """Seed the shared RNG for a test and restore its draw state afterwards
    (same hygiene convention as tests/test_magic_system.py): needed since the
    GBC 25% APPAR_UNEM fizzle (menucmd.c:1311-1313) rolls before open_chest."""
    state = pyrandom.getstate()
    pyrandom.seed(seed)
    try:
        yield
    finally:
        pyrandom.setstate(state)


@pytest.fixture
def asset_mgr():
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_xml_definitions()
    return am


@pytest.fixture
def cleric_party():
    c1 = Character("Father Bob", "M", Race.HUMAN, Profession.CLERIC, mp=50, hp=100)
    c2 = Character("Friar Tuck", "M", Race.HUMAN, Profession.CLERIC, mp=50, hp=100)
    party = Party([PartyMember(c1), PartyMember(c2)], x=10, y=10, gold=100)
    return party


# --- APPAR_UNEM takes NO direction (USER RULING 2026-11-11) ---
# Java prompts a direction (SpellInputProcessor.java:52-61) and then ignores
# it — the chest effect reads the player's tile (SpellUtil.java:140-148).
# The ruling removes the prompt entirely. Without a direction the cast
# proceeds to the chest logic (mana still spent, Java SpellUtil.java:57).

def test_appar_unem_no_direction_proceeds_to_chest_logic(cleric_party):
    res = cast_spell(
        spell=Spell.APPAR_UNEM,
        caster=cleric_party.members[0],
        party=cleric_party,
    )
    assert not res.success
    assert "NOT HERE!" in res.message
    # Java deducts mana before the getChest effect, so an empty-handed cast
    # still spends it (SpellUtil.java:57 precedes the effect dispatch).
    assert cleric_party.members[0].mp == 45


def test_appar_unem_overworld_dynamic_chest(cleric_party):
    """APPAR_UNEM opens the chest at the party's own tile (Java getChest scans
    exactly cx == x && cy == y) and awards gold through the Task 1 pipeline.
    The direction is prompted but ignored (SpellUtil.java:140-148)."""
    cleric_party.dynamic_objects.append({"tile": "chest", "x": 10, "y": 10})
    initial_gold = cleric_party.gold
    initial_hp = cleric_party.members[0].hp

    with seeded_random_state(3):
        res = cast_spell(
            spell=Spell.APPAR_UNEM,
            caster=cleric_party.members[0],
            target_dir=Direction.NORTH,
            party=cleric_party,
        )

        assert res.success
        assert len(cleric_party.dynamic_objects) == 0
        assert cleric_party.gold > initial_gold  # rand(50)+rand(8)+10 credited
        assert "GOLD+" in res.message
        # disarmed=True — no trap ever fires
        assert cleric_party.members[0].hp == initial_hp


def test_appar_unem_world_chest_tile_at_party_position(asset_mgr, cleric_party):
    """GameScreen.getChest falls back to the chest *tile* under the party."""
    loader = MapLoader(asset_mgr)
    town_map = loader.load_map(1)

    px, py = cleric_party.x, cleric_party.y
    chest_tile = asset_mgr.get_tile_by_name("chest") or asset_mgr.get_tile_by_index(64)
    assert chest_tile is not None
    town_map.set_tile(px, py, chest_tile)

    initial_gold = cleric_party.gold
    initial_hp = cleric_party.members[0].hp
    with seeded_random_state(5):
        res = cast_spell(
            spell=Spell.APPAR_UNEM,
            caster=cleric_party.members[0],
            target_dir=Direction.SOUTH,
            party=cleric_party,
            world_map=town_map,
        )

        assert res.success
        assert cleric_party.gold > initial_gold
        assert cleric_party.members[0].hp == initial_hp
        new_tile = town_map.get_tile(px, py)
        assert new_tile.name != "chest"


def test_appar_unem_world_no_chest_nearby(cleric_party):
    res = cast_spell(
        spell=Spell.APPAR_UNEM,
        caster=cleric_party.members[0],
        target_dir=Direction.WEST,
        party=cleric_party,
    )
    assert res.success is False
    assert "NOT HERE!" in res.message
    # The attempted cast still burns the spell's mana once validated — but no
    # chest means Java logs "NOT HERE!" after getChest is reached post-deduct.
    assert cleric_party.gold == 100


def test_appar_unem_dungeon_chest(cleric_party):
    """APPAR_UNEM in dungeon opens the chest on the party tile, disarmed,
    through the shared chests pipeline (DungeonScreen.getChest, disarmed)."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    tiles = [[[DungeonTile.NOTHING for _ in range(16)] for _ in range(16)] for _ in range(8)]
    dmap.tiles = tiles
    state = DungeonState(dmap, start_x=2, start_y=2, start_z=0, party=cleric_party)
    dmap.set_tile(2, 2, 0, DungeonTile.CHEST)

    initial_gold = cleric_party.gold
    initial_hp = cleric_party.members[0].hp

    with seeded_random_state(7):
        res = cast_spell(
            spell=Spell.APPAR_UNEM,
            caster=cleric_party.members[0],
            target_dir=Direction.NORTH,
            party=cleric_party,
            world_map=state,
        )

        assert res.success
        assert cleric_party.gold > initial_gold
        assert cleric_party.members[0].hp == initial_hp
        assert dmap.get_tile(2, 2, 0) == DungeonTile.NOTHING


def test_appar_unem_dungeon_never_opens_the_overworld_chest(cleric_party):
    """DungeonScreen.getChest (DungeonScreen.java:1224-1252) scans ONLY the
    dungeon level's chest tiles at (x, y) — Java never reads the main-game
    chest drawables from inside a dungeon. A stale overworld chest object at
    (party.x, party.y) must not be opened by a dungeon cast."""
    state = DungeonState(
        DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8),
        start_x=2, start_y=2, start_z=0, party=cleric_party,
    )
    # The party keeps a chest object at its (stale) overworld tile.
    cleric_party.dynamic_objects.append({"tile": "chest", "x": 10, "y": 10})

    before_gold = cleric_party.gold
    res = cast_spell(
        spell=Spell.APPAR_UNEM,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )

    assert not res.success
    assert "NOT HERE!" in res.message
    assert cleric_party.gold == before_gold
    # The overworld chest object survives the dungeon cast untouched.
    assert len(cleric_party.dynamic_objects) == 1


def test_appar_unem_dungeon_chest_opens_exactly_once(cleric_party):
    """Chest cleared exactly once and gold credited exactly once; the second
    cast on the same (now cleared) tile says "NOT HERE!" (DungeonScreen.getChest
    removes the model and sets the tile to NOTHING before any later cast)."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    dmap.tiles = [
        [[DungeonTile.NOTHING for _ in range(16)] for _ in range(16)] for _ in range(8)
    ]
    state = DungeonState(dmap, start_x=2, start_y=2, start_z=0, party=cleric_party)
    dmap.set_tile(2, 2, 0, DungeonTile.CHEST)

    with seeded_random_state(11):
        res = cast_spell(
            spell=Spell.APPAR_UNEM,
            caster=cleric_party.members[0],
            party=cleric_party,
            world_map=state,
        )
        assert res.success
        gold_after_first = cleric_party.gold
        m = re.search(r"GOLD\+(\d+)", res.message)
        assert m is not None
        assert int(m.group(1)) in set(range(12, 28)) | set(range(48, 64))  # C64 $5C43

        res2 = cast_spell(
            spell=Spell.APPAR_UNEM,
            caster=cleric_party.members[1],
            party=cleric_party,
            world_map=state,
        )
        assert not res2.success
        assert "NOT HERE!" in res2.message
        assert cleric_party.gold == gold_after_first


def test_appar_unem_dungeon_opens_nothing_at_a_neighbouring_chest(cleric_party):
    """Java reads the caster's own tile only — a chest one tile ahead is NOT
    opened by APPAR_UNEM (SpellUtil.java:142-147 casts at currentPos)."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    dmap.tiles = [
        [[DungeonTile.NOTHING for _ in range(16)] for _ in range(16)] for _ in range(8)
    ]
    state = DungeonState(dmap, start_x=2, start_y=2, start_z=0, party=cleric_party)
    dmap.set_tile(2, 1, 0, DungeonTile.CHEST)  # one tile north of the party

    before_gold = cleric_party.gold
    res = cast_spell(
        spell=Spell.APPAR_UNEM,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert not res.success
    assert "NOT HERE!" in res.message
    assert cleric_party.gold == before_gold
    assert dmap.get_tile(2, 1, 0) == DungeonTile.CHEST


# --- Free combat spell limits (LairWare latch, A-02) ---

def test_free_combat_spell_limits(asset_mgr, cleric_party, monkeypatch):
    """PONTORI and REPOND get one try per battle, whoever casts it: the
    g56E7 latch (UltimaSpellCombat.c:257-262), cleared at each combat start
    (:871). A second caster, or the same one, FAILED!s (C64 $5667, USER
    RULING 2026-12-04)."""
    import random as _random

    # 128 passes the 50% roll; 128 & 3 == 0 then spares every skeleton, so
    # each later cast still meets its own type (LW tests the type first).
    monkeypatch.setattr(_random, "randrange", lambda *a, **k: 128)
    loader = MapLoader(asset_mgr)
    cmap = loader.load_conflict_map(41)

    arena = CombatArena(
        party=cleric_party,
        combat_map=cmap,
        creature_tile="skeleton",
        asset_mgr=asset_mgr,
        monster_count=2,
    )

    caster1 = cleric_party.members[0]
    caster2 = cleric_party.members[1]

    res1 = cast_spell(spell=Spell.PONTORI, caster=caster1, arena=arena, party=cleric_party)
    assert res1.success

    for caster in (caster1, caster2):
        res = cast_spell(spell=Spell.PONTORI, caster=caster, arena=arena, party=cleric_party)
        assert not res.success and res.executed
        assert "FAILED!" in res.message

    arena2 = CombatArena(
        party=cleric_party,
        combat_map=cmap,
        creature_tile="skeleton",
        asset_mgr=asset_mgr,
        monster_count=1,
    )
    res4 = cast_spell(spell=Spell.PONTORI, caster=caster1, arena=arena2, party=cleric_party)
    assert res4.success


# --- Dungeon spells at full parity (SpellUtil.java:511-608) ---

def _dungeon(party, z=0, tile=DungeonTile.NOTHING):
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    dmap.tiles = [[[tile for _ in range(16)] for _ in range(16)] for _ in range(8)]
    return DungeonState(dmap, start_x=8, start_y=8, start_z=z, party=party)


def test_rec_su_climbs_and_relocates(cleric_party):
    state = _dungeon(cleric_party, z=2)
    res = cast_spell(
        spell=Spell.REC_SU,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert state.z == 1
    assert cleric_party.dungeon_level == 1
    # Relocation lands on a valid spot of the new level
    assert 0 <= state.x < 16 and 0 <= state.y < 16


def test_sur_acron_climbs_out_at_level_zero(cleric_party):
    """spellYup at level 0 exits to the overworld (SpellUtil.java:514-519)."""
    state = _dungeon(cleric_party, z=0)
    res = cast_spell(
        spell=Spell.REC_SU,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert res.exit_dungeon is True
    assert state.z == 0


def test_dor_acron_descends(cleric_party):
    state = _dungeon(cleric_party, z=1)
    res = cast_spell(
        spell=Spell.REC_DU,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert state.z == 2
    assert cleric_party.dungeon_level == 2


def test_dor_acron_refused_on_bottom_level(cleric_party):
    """LW DownLevel (UltimaSpellCombat.c:594-597) fails on the eighth level;
    the MP goes and it FAILED!s (C64, USER RULING 2026-12-04): the party
    stays put on z=7."""
    state = _dungeon(cleric_party, z=7)
    res = cast_spell(
        spell=Spell.REC_DU,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert not res.success and res.message.endswith("FAILED!")
    assert state.z == 7
    assert (state.x, state.y) == (8, 8)


def test_lib_rec_teleports_within_level(cleric_party):
    state = _dungeon(cleric_party, z=3)
    res = cast_spell(
        spell=Spell.LIB_REC,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert state.z == 3
    assert cleric_party.dungeon_level == 3
    # Land is anywhere valid in the 16x16 level (all NOTHING here)
    assert 0 <= state.x < 16 and 0 <= state.y < 16


def test_sequitu_exits_with_label_log(cleric_party):
    """spellXit logs "Leaving " + label and transitions the screen (501-509)."""
    party = Party([PartyMember(Character("C", "F", Race.BOBBIT, Profession.CLERIC, mp=60))])
    state = _dungeon(party, z=4)
    state.dmap.name = "Doom"
    res = cast_spell(
        spell=Spell.SEQUITU,
        caster=party.members[0],
        party=party,
        world_map=state,
    )
    assert res.success
    assert res.exit_dungeon is True
    assert res.message == "SEQUITU\nEXIT TO SOSARIA!"


# --- Light spells write the torch counter -------------------------------
# LairWare: LORUM/LUMINAE gTorch = 10, SOMINAE 250 (UltimaSpellCombat.c:
# 203-206, 278-281, 317-320); user rule 2026-11-25 (ledger P-18): no light
# source ever shortens the light, so max(current, value).


def test_sominae_sets_torchtime_250(cleric_party):
    state = _dungeon(cleric_party, z=2)
    assert cleric_party.members[0].mp >= Spell.SOMINAE.mp_cost
    res = cast_spell(
        spell=Spell.SOMINAE,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert state.torchtime == 250
    assert state.is_torch_on is True


def test_lorum_tops_up_to_at_least_10(cleric_party, asset_mgr):
    c1 = Character("Willow", "F", Race.HUMAN, Profession.WIZARD, mp=50, hp=80)
    party = Party([PartyMember(c1), PartyMember(cleric_party.members[0].character)], x=10, y=10)
    party.members[1].character.profession = Profession.CLERIC
    state = _dungeon(party, z=0)

    # From dark: the top-up floor applies.
    res = cast_spell(
        spell=Spell.LORUM,
        caster=party.members[0],
        party=party,
        world_map=state,
    )
    assert res.success
    assert state.torchtime == 10

    # From a higher count: light never shortens.
    state.torchtime = 50
    cast_spell(
        spell=Spell.LORUM,
        caster=party.members[0],
        party=party,
        world_map=state,
    )
    assert state.torchtime == 50


def test_luminae_tops_up_to_at_least_10(cleric_party):
    state = _dungeon(cleric_party, z=1)
    res = cast_spell(
        spell=Spell.LUMINAE,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert res.success
    assert state.torchtime == 10
    state.torchtime = 90
    cast_spell(
        spell=Spell.LUMINAE,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=state,
    )
    assert state.torchtime == 90


def test_light_spells_outside_dungeon_stay_noops_on_world_map(cleric_party):
    """No torchtime on the target (overworld map): the legacy boolean alias
    path is skipped and the cast still succeeds."""
    res = cast_spell(
        spell=Spell.LUMINAE,
        caster=cleric_party.members[0],
        party=cleric_party,
        world_map=None,
    )
    assert res.success
