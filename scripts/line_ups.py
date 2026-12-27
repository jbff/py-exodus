"""The party tournament's line-ups: an ideal character of each class, and
every party of four they make with somebody who can heal in it.

A line-up is named by its classes' first letters, in the order of the slots:
``TFCW`` is a Thief, a Fighter, a Cleric and a Wizard. ``--party TFCW`` of
watch_ap2.py, ap2_batch.py and ap2_moment.py plays it, and any other four
letters too; tournament.py plays them all.

Whatever is left to chance here (the sexes, the names, the slots) hangs on
the letters alone, so it comes out the same each time, on every computer.
"""
from __future__ import annotations

import random
from functools import cache
from itertools import combinations_with_replacement

from py_exodus.autoplay.party_gen import _NAMES, can_cast_sanctu, optimal_starting_stats
from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.entities.party import MAX_PARTY_MEMBERS, Party
from py_exodus.entities.stat_targets import targets
from py_exodus.world.chests import disarm_factor

#: The race that can have the most of what matters to the class (constants.
#: Race's caps): of the one stat a caster lives by; for the others, of
#: strength, dexterity and what gives them magic, all together. Of two as
#: good, the one with more of what the class does first.
RACES = {
    Profession.CLERIC: Race.BOBBIT,  # wisdom 99
    Profession.WIZARD: Race.FUZZY,  # intelligence 99
    Profession.DRUID: Race.BOBBIT,  # wisdom 99 (a Fuzzy's intelligence is as good, but its strength ends at 25)
    Profession.FIGHTER: Race.DWARF,  # strength 99, dexterity 75; an Elf has them the other way round
    Profession.BARBARIAN: Race.DWARF,  # the same
    Profession.THIEF: Race.ELF,  # dexterity 99, strength 75
    Profession.LARK: Race.ELF,  # and intelligence 75
    Profession.ALCHEMIST: Race.ELF,  # the same
    Profession.PALADIN: Race.DWARF,  # strength 99, dexterity 75, wisdom 75
    Profession.ILLUSIONIST: Race.DWARF,  # the same
    Profession.RANGER: Race.HUMAN,  # 75 of all four: its magic is the lower of two
}
#: No two classes begin with the same letter.
CLASSES = {p.name[0]: p for p in sorted(RACES, key=lambda p: p.name)}


def ideal(letter: str) -> Character:
    """The class's ideal character, not yet named. Whoever can heal starts
    with the magic for it."""
    profession = CLASSES[letter]
    race = RACES[profession]
    strength, dexterity, intelligence, wisdom = optimal_starting_stats(race, profession, primary_alcort=True)
    sex = random.Random(profession.name).choice(list(Sex))
    one = Character("", sex, race, profession, strength=strength, dexterity=dexterity,
                    intelligence=intelligence, wisdom=wisdom)  # fmt: skip
    one.start_out()
    return one


def is_line_up(name: str) -> bool:
    return len(name) == MAX_PARTY_MEMBERS and set(name) <= set(CLASSES)


def party(name: str) -> Party:
    """The line-up as a new party, in the order of its letters."""
    members = [ideal(letter) for letter in name]
    for slot, (member, called) in enumerate(zip(members, random.Random(name).sample(_NAMES, len(members))), start=1):
        member.name, member.roster_slot = called, slot
    return Party(members=members)


def openers(name: str) -> list[int]:
    """By member, how well it dodges a trap (of 256) once it has the stats
    Autoplay 2.0 buys it."""
    members = [ideal(letter) for letter in name]
    for member, bought in zip(members, targets(members)):
        member.dexterity = max(member.dexterity, bought.get("dexterity", 0))
    return [disarm_factor(m) for m in members]


def in_slots(letters: str) -> str:
    """The line-up with these classes: the best trap-opener first, by lot
    where two are as good, and the others by lot too."""
    dealt = random.Random("".join(sorted(letters))).sample(sorted(letters), len(letters))
    factors = openers("".join(dealt))
    first = dealt.pop(factors.index(max(factors)))
    return first + "".join(dealt)


@cache
def line_ups() -> tuple[str, ...]:
    """Every party of four ideal characters, two or more of a class too, in
    which somebody can cast Sanctu from the start."""
    healers = {letter for letter in CLASSES if can_cast_sanctu(ideal(letter))}
    four = combinations_with_replacement(CLASSES, MAX_PARTY_MEMBERS)
    return tuple(in_slots("".join(letters)) for letters in four if healers & set(letters))
