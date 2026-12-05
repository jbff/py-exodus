"""Tests for optimal starting-stat table and constrained random party generator."""
import random

from py_exodus.autoplay.general import potential_disarm_factor
from py_exodus.autoplay.party_gen import (
    can_reach_alcort,
    generate_random_party,
    optimal_starting_stats,
)
from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import Profession, Race, WeaponType, ArmorType
from py_exodus.entities.character import Character


def test_optimal_starting_stats_valid_for_all_race_class_combos():
    for race in Race:
        for prof in Profession:
            for primary_alcort in (False, True):
                for primary_opener in (False, True):
                    s, d, it, w = optimal_starting_stats(
                        race,
                        prof,
                        primary_alcort=primary_alcort,
                        primary_opener=primary_opener,
                    )
                    assert s + d + it + w == 50
                    ok, err = Character.validate_creation(race, prof, s, d, it, w)
                    assert ok, f"Invalid ({race}, {prof}): {err}"


def test_standard_party_classes_match_canonical_stats():
    assert optimal_starting_stats(Race.ELF, Profession.THIEF, primary_opener=True) == (15, 25, 5, 5)
    assert optimal_starting_stats(Race.DWARF, Profession.FIGHTER) == (25, 15, 5, 5)
    assert optimal_starting_stats(Race.BOBBIT, Profession.CLERIC, primary_alcort=True) == (15, 5, 5, 25)
    assert optimal_starting_stats(Race.FUZZY, Profession.WIZARD) == (15, 5, 25, 5)


def test_elf_druid_alcort_stats_maximize_int():
    assert can_reach_alcort(Race.ELF, Profession.DRUID) is True
    assert can_reach_alcort(Race.ELF, Profession.PALADIN) is False
    assert can_reach_alcort(Race.DWARF, Profession.RANGER) is False
    assert can_reach_alcort(Race.HUMAN, Profession.RANGER) is True
    assert optimal_starting_stats(Race.ELF, Profession.DRUID, primary_alcort=True) == (15, 5, 25, 5)


def test_alcort_wins_when_same_member_is_both_alcort_and_opener():
    assert optimal_starting_stats(
        Race.HUMAN, Profession.RANGER, primary_alcort=True, primary_opener=True
    ) == (5, 5, 20, 20)
    assert optimal_starting_stats(
        Race.BOBBIT, Profession.ILLUSIONIST, primary_alcort=True, primary_opener=True
    ) == (15, 5, 5, 25)


def test_generate_random_party_invariants_across_100_seeds():
    for seed in range(100):
        members = generate_random_party(random.Random(seed))
        assert len(members) == 4
        for slot, m in enumerate(members, start=1):
            assert m.roster_slot == slot
            assert m.str + m.dex + m.int + m.wis == 50
            ok, err = Character.validate_creation(m.race, m.profession, m.str, m.dex, m.int, m.wis)
            assert ok, f"seed {seed} slot {slot}: {err}"
            assert m.weapons.get(WeaponType.DAGGER, 0) == 1
            assert m.armors.get(ArmorType.CLOTH, 0) == 1
        # At least 1 Wizard-book caster
        assert any("wizard" in get_castable_spell_types(m.profession) for m in members)
        # At least 1 ALCORT-capable member
        assert any(can_reach_alcort(m.race, m.profession) for m in members)
        # Slot 1 is the best eventual trap-evader
        best_factor = max(potential_disarm_factor(m) for m in members)
        assert potential_disarm_factor(members[0]) == best_factor
