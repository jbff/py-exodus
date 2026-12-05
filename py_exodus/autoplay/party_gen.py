"""Optimal 50-point starting-stat table and constrained random party generator."""
from __future__ import annotations

import random

from py_exodus.autoplay.general import class_disarm_bonus
from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import Profession, Race, Sex, Spell
from py_exodus.entities.character import Character

# Default 50-point starting allocations (STR, DEX, INT, WIS), matching the
# canonical party for Thief, Fighter, Cleric, and Wizard.
_DEFAULT_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.THIEF: (15, 25, 5, 5),
    Profession.FIGHTER: (25, 15, 5, 5),
    Profession.BARBARIAN: (25, 15, 5, 5),
    Profession.CLERIC: (15, 5, 5, 25),
    Profession.WIZARD: (15, 5, 25, 5),
    Profession.DRUID: (15, 5, 5, 25),
    Profession.PALADIN: (25, 15, 5, 5),
    Profession.RANGER: (20, 20, 5, 5),
    Profession.ILLUSIONIST: (15, 5, 5, 25),
    Profession.ALCHEMIST: (5, 15, 25, 5),
    Profession.LARK: (20, 20, 5, 5),
}

_ALCORT_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.CLERIC: (15, 5, 5, 25),
    Profession.DRUID: (15, 5, 5, 25),
    Profession.PALADIN: (15, 5, 5, 25),
    Profession.RANGER: (5, 5, 20, 20),
    Profession.ILLUSIONIST: (15, 5, 5, 25),
}

_OPENER_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.THIEF: (15, 25, 5, 5),
    Profession.FIGHTER: (15, 25, 5, 5),
    Profession.BARBARIAN: (15, 25, 5, 5),
    Profession.CLERIC: (5, 25, 5, 15),
    Profession.WIZARD: (5, 25, 15, 5),
    Profession.DRUID: (5, 25, 5, 15),
    Profession.PALADIN: (15, 25, 5, 5),
    Profession.RANGER: (15, 25, 5, 5),
    Profession.ILLUSIONIST: (5, 25, 5, 15),
    Profession.ALCHEMIST: (5, 25, 15, 5),
    Profession.LARK: (15, 25, 5, 5),
}

_NAMES = (
    "ALDRIC", "BRYNN", "CAELUM", "DARIA", "ELARA", "FENRIS", "GWEN", "HALDEN",
    "ISOLDE", "JORIN", "KESTREL", "LYRA", "MAREN", "NERO", "ORIN", "PETRA",
    "QUINN", "ROWAN", "SABLE", "TORIN", "ULRIC", "VESPER", "WREN", "YARA",
)


def can_reach_alcort(race: Race, profession: Profession) -> bool:
    """Return True if ``(race, profession)`` can ever reach 35 MP in the Cleric book."""
    if not Spell.ALCORT.can_cast(profession):
        return False
    if profession == Profession.CLERIC:
        return race.max_wis >= 35
    if profession in (Profession.PALADIN, Profession.ILLUSIONIST):
        return race.max_wis >= 70
    if profession == Profession.DRUID:
        return race.max_wis >= 70 or race.max_int >= 70
    if profession == Profession.RANGER:
        return race.max_int >= 70 and race.max_wis >= 70
    return False


def _alcort_cost_rank(race: Race, profession: Profession) -> int:
    """Estimated shrine-point gap from optimal ALCORT starting stats (smaller = cheaper)."""
    if not can_reach_alcort(race, profession):
        return 10_000
    if profession == Profession.CLERIC:
        return 10
    if profession in (Profession.DRUID, Profession.PALADIN, Profession.ILLUSIONIST):
        return 45
    if profession == Profession.RANGER:
        return 100
    return 10_000


def optimal_starting_stats(
    race: Race,
    profession: Profession,
    *,
    primary_alcort: bool = False,
    primary_opener: bool = False,
) -> tuple[int, int, int, int]:
    """Return optimal 50-point ``(str, dex, int, wis)`` for ``(race, profession)``.

    When a member holds both ``primary_alcort`` and ``primary_opener``,
    ``primary_alcort`` takes precedence so they start with usable casting MP
    and a smaller Trip-1 gold gap; their DEX is raised at the shrine on Trip 1.
    """
    if primary_alcort and can_reach_alcort(race, profession):
        if profession == Profession.DRUID and race.max_wis < 70:
            # Elf Druid reaches ALCORT via INT 70 (max_wis is 50).
            return (15, 5, 25, 5)
        return _ALCORT_STATS[profession]
    if primary_opener:
        if profession == Profession.DRUID and race.max_wis < 70:
            return (5, 25, 15, 5)
        return _OPENER_STATS[profession]
    if profession == Profession.DRUID and race.max_wis < 70:
        return (15, 5, 25, 5)
    return _DEFAULT_STATS[profession]


def generate_random_party(
    rng: random.Random, *, allow_duplicates: bool = True
) -> list[Character]:
    """Generate a 4-member Level 1 party subject to:
    1. At least one Wizard-book caster.
    2. At least one member who can reach ALCORT (35 MP in the Cleric book).
    3. The best eventual trap-evader placed in slot 1 (index 0).
    """
    races = list(Race)
    profs = list(Profession)
    all_pairs = [(r, p) for r in races for p in profs]

    while True:
        if allow_duplicates:
            picked = [rng.choice(all_pairs) for _ in range(4)]
        else:
            chosen_profs = rng.sample(profs, 4)
            picked = [(rng.choice(races), p) for p in chosen_profs]

        has_wizard_book = any("wizard" in get_castable_spell_types(p) for _, p in picked)
        has_alcort = any(can_reach_alcort(r, p) for r, p in picked)
        if has_wizard_book and has_alcort:
            break

    # Place best eventual trap-evader in slot 1 (index 0).
    opener_idx = max(
        range(4),
        key=lambda i: (class_disarm_bonus(picked[i][1]) + picked[i][0].max_dex, -i),
    )
    if opener_idx != 0:
        picked[0], picked[opener_idx] = picked[opener_idx], picked[0]

    # Pick cheapest ALCORT caster for primary_alcort stats.
    alcort_idx = min(
        range(4),
        key=lambda i: (_alcort_cost_rank(picked[i][0], picked[i][1]), i),
    )

    names = rng.sample(_NAMES, 4)
    sexes = [rng.choice(list(Sex)) for _ in range(4)]

    roster: list[Character] = []
    for i, (race, prof) in enumerate(picked):
        s, d, it, w = optimal_starting_stats(
            race,
            prof,
            primary_alcort=(i == alcort_idx),
            primary_opener=(i == 0),
        )
        c = Character(
            names[i],
            sexes[i],
            race,
            prof,
            strength=s,
            dexterity=d,
            intelligence=it,
            wisdom=w,
            gold=150,
            roster_slot=i + 1,
        )
        c.give_starting_kit()
        roster.append(c)
    return roster
