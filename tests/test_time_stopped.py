"""Stopped time in a fight (LairWare gTimeNegate): Altair, the N key, and
what the monsters miss."""
import pytest

from py_exodus.assets import AssetManager
from py_exodus.combat.arena import Action, CombatArena
from py_exodus.combat.magic import cast_spell
from py_exodus.constants import Profession, Race, Spell, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.world.loader import MapLoader
from tests.kit_helpers import run_turn


@pytest.fixture
def asset_mgr():
    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    return am


@pytest.fixture
def conflict_map(asset_mgr):
    loader = MapLoader(asset_mgr)
    return loader.load_conflict_map("cnflct_a.json")


def test_free_spell_check_order(asset_mgr, conflict_map, monkeypatch):
    """The free spells (REPOND/PONTORI) cost 0: the mana check passes even
    at 0 MP, and the cast sets the battle latch (LW g5521, A-02)."""
    import py_exodus.combat.magic as magic

    party = Party()
    caster = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD, intelligence=75, mp=0)
    party.add_member(caster)
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1)
    monkeypatch.setattr(magic.random, "randrange", lambda n: 255)
    res = cast_spell(Spell.REPOND, caster=caster, party=party, arena=arena)
    assert res.success  # cost 0 — the mana check passes even at 0 MP
    assert arena.repond_latch is True


# --- stopped time skips monster turns ---

def test_stopped_time_skips_monster_turns_in_combat(asset_mgr, conflict_map):
    party = Party()
    wiz = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD, intelligence=75, mp=75)
    party.add_member(wiz)
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1)

    party.time_stopped = 5
    positions_before = [(m.x, m.y) for m in arena.monsters]
    hp_before = [m.hp for m in arena.monsters]

    for expected in (4, 3, 2, 1):
        results = arena.execute_monster_turns()
        assert results == []
        assert [(m.x, m.y) for m in arena.monsters] == positions_before
        assert [m.hp for m in arena.monsters] == hp_before
        assert party.time_stopped == expected

    # At 0 the monsters act again
    arena.execute_monster_turns()
    assert not party.time_stopped
    assert not party.time_stopped


def test_combat_negate_time_key_consumes_powder(asset_mgr, conflict_map, pygame_setup):
    """CombatScreen N (LW UltimaSpellCombat.c:1057-1060; user ruling
    2026-12-08): the member whose turn it is burns their own powder for
    10 stopped turns, never another member's, and the turn is over either way."""
    from py_exodus.screens.combat_screen import CombatScreen

    m1 = Character("A", "M", Race.HUMAN, Profession.CLERIC, powder=0)
    m2 = Character("B", "M", Race.HUMAN, Profession.CLERIC, powder=3)
    party = Party([PartyMember(m1), PartyMember(m2)])

    screen = CombatScreen(party=party, combat_map=conflict_map,
                          creature_tile="orc", asset_mgr=asset_mgr)
    # A has none: B's powder is not touched, and A's turn is spent.
    assert screen.arena.active_party_member_idx == 0
    screen._negate_time()
    assert (m1.powder, m2.powder) == (0, 3)
    assert not party.time_stopped
    assert any("NONE LEFT!" in line for line in screen.text_log.lines)
    assert screen.arena.active_party_member_idx == 1

    # B burns one of their own, and the turn passes on.
    screen._negate_time()
    assert (m1.powder, m2.powder) == (0, 2)
    assert party.time_stopped
    # B was the round's last member: the monsters' phase is skipped and
    # counts one off the 10 (UltimaSpellCombat.c:1102-1105).
    assert party.time_stopped == 9
    assert any("NEGATE TIME!" in line for line in screen.text_log.lines)
    assert screen.arena.active_party_member_idx == 0


def test_combat_negate_time_none_message(asset_mgr, conflict_map, pygame_setup):
    from py_exodus.screens.combat_screen import CombatScreen

    party = Party([PartyMember(Character("Solo", "M", Race.HUMAN, Profession.CLERIC, powder=0))])
    screen = CombatScreen(party=party, combat_map=conflict_map,
                          creature_tile="orc", asset_mgr=asset_mgr)
    screen.text_log.add_message("seed")
    screen._negate_time()
    assert any("NONE LEFT!" in line for line in screen.text_log.lines)


# --- ALTAIR and DAG LORUM consume the caster's turn ---

@pytest.mark.parametrize("spell", [
    Spell.DAG_ACRON, Spell.REC_SU, Spell.REC_DU, Spell.SUR_ACRON, Spell.DOR_ACRON,
    Spell.LIB_REC, Spell.SEQUITU, Spell.VIEDA,
], ids=lambda s: s.name)
def test_a_spell_barred_in_battle_spends_the_turn(asset_mgr, conflict_map, spell):
    """A spell barred in battle spends its MP and the turn and prints
    FAILED! (C64; user ruling 2026-12-04, ledger P-14). Until 1.0.1 these
    left the caster the turn."""
    party = Party()
    prof = Profession.WIZARD if spell.spell_type == "wizard" else Profession.CLERIC
    wiz = Character("Wiz", "M", Race.FUZZY, prof, intelligence=99, wisdom=99, mp=99)
    party.add_member(wiz)
    party.add_member(Character("Two", "M", Race.HUMAN, Profession.FIGHTER))
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1)
    res = run_turn(arena, Action.cast(spell))
    assert not res.success and "FAILED!" in res.message
    assert wiz.mp == 99 - spell.cost
    assert arena.active_party_member_idx != 0


def test_dag_lorum_consumes_combat_turn(asset_mgr, conflict_map):
    """LW UltimaSpellCombat.c:227-230: Dag Lorum casts anywhere, and in a
    fight it is an ordinary cast that ends the caster's turn."""
    party = Party()
    wiz = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD, intelligence=75, mp=75)
    party.add_member(wiz)
    party.add_member(Character("Two", "M", Race.HUMAN, Profession.FIGHTER))
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1)
    res = run_turn(arena, Action.cast(Spell.DAG_LORUM))
    assert res.success
    assert wiz.mp == 35
    # The turn passed to the next member
    assert arena.active_party_member_idx != 0


@pytest.mark.parametrize("spell, turns", [
    (Spell.LORUM, 10), (Spell.LUMINAE, 10), (Spell.DAG_LORUM, 250), (Spell.SOMINAE, 250),
], ids=lambda v: getattr(v, "name", v))
@pytest.mark.parametrize("below", [True, False], ids=["dungeon", "elsewhere"])
def test_a_light_cast_in_a_fight_burns_on_in_the_dungeon(asset_mgr, conflict_map, spell, turns, below):
    """C64 $54E6 and $556C test no place (user ruling 2026-12-28): the MP and
    the turn go, nothing FAILED!s, and the dungeon the fight is in is lit."""
    from py_exodus.world.dungeon import DungeonState
    from py_exodus.world.map import DungeonMap

    state = DungeonState(DungeonMap(id=1, name="D", width=16, height=16, levels=8),
                         start_x=1, start_y=1, start_z=0) if below else None
    prof = Profession.WIZARD if spell.spell_type == "wizard" else Profession.CLERIC
    caster = Character("One", "M", Race.FUZZY, prof, intelligence=99, wisdom=99, mp=99)
    party = Party()
    party.add_member(caster)
    party.add_member(Character("Two", "M", Race.HUMAN, Profession.FIGHTER))
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1, dungeon=state)
    res = run_turn(arena, Action.cast(spell))
    assert res.success and "FAILED!" not in res.message
    assert caster.mp == 99 - spell.cost
    assert arena.active_party_member_idx != 0
    if below:
        assert state.torchtime == turns


def test_the_dungeon_screen_hands_its_light_to_the_fight(asset_mgr):
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.map import DungeonMap

    party = Party()
    party.add_member(Character("One", "M", Race.HUMAN, Profession.FIGHTER))
    screen = DungeonScreen(party=party, asset_mgr=asset_mgr, dungeon_map=DungeonMap(
        id=1, name="D", width=16, height=16, levels=8))
    screen._trigger_combat("orc")
    assert screen.next_screen.arena.dungeon is screen.state


def test_altair_consumes_combat_turn_and_stops_time(asset_mgr, conflict_map):
    """LW UltimaSpellCombat.c:238: Altair sets gTimeNegate = 20 and, like
    every cast, ends the caster's turn; the monster phase that follows is
    the first of the 20 stopped ones (1102-1105)."""
    party = Party()
    wiz = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD, intelligence=75, mp=75)
    party.add_member(wiz)
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1)
    res = run_turn(arena, Action.cast(Spell.ALTAIR))
    assert res.success
    assert party.time_stopped
    # GBC menucmd.c:1551 — amended 2026-11-14: 20 rounds per LW
    # UltimaSpellCombat.c:238 + NES Bank0F.asm:3329 agreement.
    # The lone caster's turn ended the round; one stopped phase has passed.
    assert party.time_stopped == 19
    assert arena.round_count == 2


# --- Task 17 (GBC parity): stop-time does not work on the EXODUS map ----------

def test_exodus_map_stopped_time_does_not_skip_monster_turns(asset_mgr, conflict_map, monkeypatch):
    """USER-DIRECTED GBC-RULES DEVIATION (ruled item 16, 2026-11-14, both
    referees): stopped time has NO effect during combat on
    the EXODUS map — the creature-phase skip does not fire and the
    monsters still act (GBC ult3.c:1024-1034; LW UltimaSpellCombat.c:1082,
    1102-1105)."""
    import py_exodus.combat.arena as arena_mod
    from py_exodus.assets import MAP_NAME_TO_ID

    party = Party()
    wiz = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD, intelligence=75, mp=75)
    party.add_member(wiz)
    arena = CombatArena(party=party, combat_map=conflict_map, creature_tile="orc",
                        asset_mgr=asset_mgr, monster_count=1,
                        context_map_id=MAP_NAME_TO_ID["EXODUS"])
    monkeypatch.setattr(arena_mod.random, "randrange", lambda n: 99)  # no teleport/ranged bolt
    monster = arena.monsters[0]
    px, py = arena.player_positions[0]
    monster.x, monster.y = min(px + 3, 10), py
    monster.hp = monster.max_hp = 100

    party.time_stopped = 20
    arena.execute_monster_turns()
    # The monster advanced (creature phase ran) though time is stopped
    assert monster.x < px + 3
