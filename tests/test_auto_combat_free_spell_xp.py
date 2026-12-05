"""Tests for lowest-XP REPOND/PONTORI tiebreaker in auto_combat."""
from types import SimpleNamespace

from py_exodus.combat.arena import ActionType
from py_exodus.combat.auto_combat import choose_auto_combat_action
from py_exodus.constants import Profession, Race, Sex, Spell, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party


def _arena_with(members_specs, monster_tile="orc", undead=False):
    party = Party()
    for i, (race, prof, exp, level, status) in enumerate(members_specs, start=1):
        c = Character(
            f"M{i}", Sex.FEMALE, race, prof,
            strength=15, dexterity=15, intelligence=15, wisdom=15,
            exp=exp, level=level, status=status,
        )
        party.add_member(c)
    tile = SimpleNamespace(attribs=0)
    cmap = SimpleNamespace(width=11, height=11, get_tile=lambda x, y: tile)
    monster = SimpleNamespace(
        x=5, y=2, hp=30, max_hp=30, is_dead=False, visible=True, tile=monster_tile,
        undead=undead, exp=10, definition=SimpleNamespace(undead=undead, poisons=False),
    )
    arena = SimpleNamespace(
        party=party,
        combat_map=cmap,
        monsters=[monster],
        player_positions={i: (3 + i, 8) for i in range(len(party.members))},
        repond_latch=False,
        pontori_latch=False,
        ship_battle=False,
    )
    return arena


def test_lower_xp_caster_gets_repond_when_flag_enabled():
    arena = _arena_with([
        (Race.FUZZY, Profession.WIZARD, 200, 2, Status.GOOD),
        (Race.BOBBIT, Profession.DRUID, 50, 1, Status.GOOD),
    ], monster_tile="orc")
    # Higher-XP Wizard defers REPOND to lower-XP Druid.
    wiz_act = choose_auto_combat_action(arena, 0, prefer_low_xp_free_spell=True)
    assert not (wiz_act.type == ActionType.CAST and wiz_act.spell == Spell.REPOND)
    # Lower-XP Druid casts REPOND.
    druid_act = choose_auto_combat_action(arena, 1, prefer_low_xp_free_spell=True)
    assert druid_act.type == ActionType.CAST and druid_act.spell == Spell.REPOND


def test_lower_xp_caster_gets_pontori_when_flag_enabled():
    arena = _arena_with([
        (Race.BOBBIT, Profession.CLERIC, 300, 3, Status.GOOD),
        (Race.DWARF, Profession.PALADIN, 80, 1, Status.GOOD),
    ], monster_tile="skeleton", undead=True)
    cleric_act = choose_auto_combat_action(arena, 0, prefer_low_xp_free_spell=True)
    assert not (cleric_act.type == ActionType.CAST and cleric_act.spell == Spell.PONTORI)
    pal_act = choose_auto_combat_action(arena, 1, prefer_low_xp_free_spell=True)
    assert pal_act.type == ActionType.CAST and pal_act.spell == Spell.PONTORI


def test_higher_xp_caster_casts_when_lower_xp_caster_is_dead():
    arena = _arena_with([
        (Race.FUZZY, Profession.WIZARD, 200, 2, Status.GOOD),
        (Race.BOBBIT, Profession.DRUID, 50, 1, Status.DEAD),
    ], monster_tile="orc")
    wiz_act = choose_auto_combat_action(arena, 0, prefer_low_xp_free_spell=True)
    assert wiz_act.type == ActionType.CAST and wiz_act.spell == Spell.REPOND


def test_flag_false_preserves_classic_first_caster_behavior():
    arena = _arena_with([
        (Race.FUZZY, Profession.WIZARD, 200, 2, Status.GOOD),
        (Race.BOBBIT, Profession.DRUID, 50, 1, Status.GOOD),
    ], monster_tile="orc")
    wiz_act = choose_auto_combat_action(arena, 0, prefer_low_xp_free_spell=False)
    assert wiz_act.type == ActionType.CAST and wiz_act.spell == Spell.REPOND
