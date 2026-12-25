"""What is said of the characters is worked out again as soon as anything of
theirs is another (entities/character.while_unchanged)."""
from enum import Enum

import pytest

from py_exodus.constants import ArmorType, Profession, Race, Sex, Status, WeaponType
from py_exodus.entities.character import Character, while_unchanged

OTHER = {"sex": Sex.OTHER, "race": Race.ELF, "profession": Profession.LARK, "status": Status.POISONED,
         "weapon": WeaponType.BOW, "armor": ArmorType.PLATE, "name": "MO"}  # fmt: skip


@pytest.fixture
def asked():
    people, times = [Character(name="A"), Character(name="B")], []

    @while_unchanged
    def said(them):
        times.append(1)
        return [c.name for c in them]

    return lambda: (said(people), len(times))[1], people


def test_asked_again_of_the_same_it_is_not_worked_out_again(asked):
    ask, _ = asked
    assert [ask(), ask(), ask()] == [1, 1, 1]


@pytest.mark.parametrize("field", sorted(vars(Character())))
def test_any_value_that_changes_is_seen(asked, field):
    ask, people = asked
    ask()
    value = getattr(people[1], field)
    if isinstance(value, dict):
        value[next(iter(value))] += 1  # in place, as the game does
    elif isinstance(value, list):
        value[-1] += 1
    else:
        setattr(people[1], field, OTHER[field] if field in OTHER else (value or 0) + 1)
    assert [ask(), ask()] == [2, 2]


def test_one_who_leaves_or_changes_places_is_seen(asked):
    ask, people = asked
    ask()
    people.reverse()
    assert ask() == 2
    people.pop()
    assert ask() == 3


def test_what_is_kept_shares_nothing_that_changes_in_place():
    """The values are copied one level deep: a set, or a list in a dict or in
    a list, would change in what is kept too, and nobody would see it."""
    for field, value in vars(Character()).items():
        inside = value if isinstance(value, list) else value.values() if isinstance(value, dict) else (value,)
        for one in inside:
            assert isinstance(one, (int, str, Enum, type(None))), f"{field}: while_unchanged does not copy {one!r}"
