"""The stats a party buys at the shrines (entities/stat_targets.py): the
table of the stage 6 spec, party by party."""
import inspect

import pytest

from py_exodus.autoplay.batch import build_party
from py_exodus.constants import Profession, Race, Spell, Status
from py_exodus.entities import stat_targets
from py_exodus.entities.character import Character
from py_exodus.entities.stat_targets import BUYING_ORDER, cure_points, cure_shares, cure_to_come, stats_short, targets
from py_exodus.quest import from_game
from py_exodus.quest.view import Spot
from py_exodus.world.shrine import SHRINE_STATS

STATS = SHRINE_STATS


def party(*names):
    """By race and class: "elf thief"."""
    made = []
    for name in names:
        race, profession = name.split()
        made.append(Character(race=Race(race), profession=Profession(profession)))
    return made


def want(strength, dexterity, **caster):
    return {"strength": strength, "dexterity": dexterity, **caster}


def test_the_standard_partys_targets_are_as_they_were():
    members = build_party().members
    assert [(m.race, m.profession) for m in members] == [
        (Race.ELF, Profession.THIEF), (Race.DWARF, Profession.FIGHTER),
        (Race.BOBBIT, Profession.CLERIC), (Race.FUZZY, Profession.WIZARD),
    ]
    assert targets(members) == [want(55, 60), want(66, 74), want(55, 40, wisdom=99), want(25, 40, intelligence=99)]
    short = stats_short(members)
    assert [sum(s.values()) for s in short] == [75, 100, 149, 119]
    by_stat = {stat: sum(s.get(stat, 0) for s in short) for stat in STATS}
    assert by_stat == {"strength": 131, "dexterity": 164, "intelligence": 74, "wisdom": 74}


@pytest.mark.parametrize("members, wanted", [
    (["fuzzy wizard"] * 4, [want(25, 40, intelligence=99)] * 4),
    (["human paladin", "dwarf fighter", "elf thief", "fuzzy wizard"],
     [want(66, 74, wisdom=70), want(66, 74), want(55, 60), want(25, 40, intelligence=99)]),
    (["dwarf fighter"] * 4, [want(66, 74)] * 4),
    (["bobbit druid", "human lark", "fuzzy alchemist", "elf illusionist"],
     [want(55, 50, wisdom=70), want(66, 74), want(25, 60), want(55, 60)]),
    (["fuzzy fighter", "bobbit thief", "elf paladin", "dwarf fighter"],
     [want(25, 74), want(55, 50), want(66, 74, wisdom=50), want(66, 74)]),
])  # fmt: skip
def test_the_table_of_the_spec(members, wanted):
    assert targets(party(*members)) == wanted


def test_with_a_cleric_nobody_else_buys_wisdom():
    """A dead one too: they are raised again."""
    members = party("human paladin", "bobbit druid", "bobbit cleric", "human ranger")
    members[2].status, members[2].hp = Status.DEAD, 0
    assert ["wisdom" in t for t in targets(members)] == [False, False, True, False]


def test_a_rangers_magic_takes_both_stats():
    """It is the lower of two halves."""
    assert targets(party("human ranger")) == [want(66, 74, wisdom=70, intelligence=70)]
    assert targets(party("elf ranger")) == [want(66, 74, wisdom=50, intelligence=50)]


def test_a_druid_reaches_the_cure_by_the_stat_its_race_can_have():
    """An elf's Wisdom stops at 50, too little for ALCORT."""
    assert targets(party("elf druid")) == [want(55, 60, intelligence=70)]


@pytest.mark.parametrize("race, intelligence, wisdom, stat", [
    ("human", 25, 10, "intelligence"), ("human", 10, 25, "wisdom"), ("human", 10, 10, "wisdom"),
    ("human", 60, 70, "wisdom"),  # the cure learnt: no more to buy
    ("elf", 5, 45, "intelligence"),  # an elf's Wisdom never gives it
    ("dwarf", 5, 5, "wisdom"),
])  # fmt: skip
def test_a_druid_buys_the_stat_that_wants_fewer_points(race, intelligence, wisdom, stat):
    """Either gives the magic (the user, 2026-12-26); and as it is bought it stays the one."""
    [druid] = members = with_stats([f"{race} druid"], (intelligence, wisdom))
    while True:
        [wanted] = targets(members)
        assert {"intelligence", "wisdom"} & set(wanted) == {stat} and wanted[stat] == 70
        if getattr(druid, stat) >= 70:
            break
        setattr(druid, stat, getattr(druid, stat) + 1)


@pytest.mark.parametrize("cure, points, shares", [
    ({"wisdom": 50, "intelligence": 60}, 45, {"wisdom": 18, "intelligence": 27}),
    ({"wisdom": 32, "intelligence": 60}, 27, {"intelligence": 27}),  # asked again at the second shrine
    ({"wisdom": 60, "intelligence": 60}, 45, {"wisdom": 23, "intelligence": 22}),
    ({"wisdom": 37, "intelligence": 60}, 22, {"intelligence": 22}),
    ({"wisdom": 50, "intelligence": 60}, 5, {"intelligence": 5}),
    ({"wisdom": 10, "intelligence": 10}, 45, {"wisdom": 10, "intelligence": 10}),
    ({"wisdom": 50}, 45, {"wisdom": 45}), ({"wisdom": 50}, 0, {}), ({}, 45, {}),
])  # fmt: skip
def test_two_stats_that_bring_the_cure_are_raised_together(cure, points, shares):
    assert cure_shares(cure, points) == shares


def test_of_two_as_good_the_one_with_less_to_buy():
    assert ["wisdom" in t for t in targets(party("human ranger", "human paladin"))] == [False, True]


@pytest.mark.parametrize("name", ["human paladin", "bobbit druid", "bobbit illusionist", "human ranger", "fuzzy ranger"])
def test_what_is_bought_is_just_enough_for_the_cure(name):
    member, = party(name)
    [wanted] = targets([member])
    for stat in ("wisdom", "intelligence"):
        setattr(member, stat, wanted.get(stat, 5))
    assert Spell.ALCORT.castable_with(member.profession, member.compute_max_mp())
    member.wisdom -= 1
    assert not Spell.ALCORT.castable_with(member.profession, member.compute_max_mp())


def test_only_what_is_short_is_told_and_the_dead_want_nothing():
    members = party("dwarf fighter", "dwarf fighter", "dwarf fighter")
    members[0].strength, members[0].dexterity = 99, 70
    members[1].status, members[1].hp = Status.DEAD, 0
    members[2].status, members[2].hp = Status.ASHES, 0
    assert stats_short(members) == [{"dexterity": 4}, {}, {}]


def test_the_planner_reads_the_same():
    members = build_party()
    view = from_game.view_of(members, Spot(0, 1, 1))
    assert [m.stats_short for m in view.members] == [sum(s.values()) for s in stats_short(members.members)]


def test_the_cure_is_to_come_till_somebody_has_its_magic():
    """The dead count: they are raised again."""
    c = party("dwarf fighter", "bobbit cleric")
    c[1].wisdom = 25
    assert cure_to_come(c)
    c[1].status = Status.DEAD
    assert cure_to_come(c)
    c[1].wisdom = Spell.ALCORT.cost - 1
    assert cure_to_come(c)
    c[1].wisdom = Spell.ALCORT.cost
    assert not cure_to_come(c)


@pytest.mark.parametrize("names", (("dwarf fighter",) * 4, ("fuzzy wizard",) * 4, ("elf paladin", "dwarf fighter")))
def test_no_cure_is_to_come_where_nobody_will_ever_cast_it(names):
    """The Elf's Wisdom stops at 50, and gives a Paladin half of that."""
    assert not cure_to_come(party(*names))


def with_stats(names, *stats):
    """The party with those of Intelligence and Wisdom."""
    members = party(*names)
    for m, (intelligence, wisdom) in zip(members, stats):
        m.intelligence, m.wisdom = intelligence, wisdom
    return members


@pytest.mark.parametrize("names, stats, points", [
    (["elf druid", "fuzzy wizard"], [(10, 10), (25, 5)], [{"intelligence": 60}, {}]),
    (["human ranger", "fuzzy wizard"], [(10, 20), (25, 5)], [{"wisdom": 50, "intelligence": 60}, {}]),
    (["bobbit cleric", "dwarf fighter", "human cleric"], [(5, 15), (5, 5), (5, 25)], [{}, {}, {"wisdom": 10}]),
    (["bobbit cleric"], [(5, 35)], [{}]),  # learnt
    (["elf paladin", "fuzzy wizard"], [(5, 5), (5, 5)], [{}, {}]),  # never to come
])  # fmt: skip
def test_the_cure_comes_soonest_by_the_one_with_the_fewest_points(names, stats, points):
    members = with_stats(names, *stats)
    assert cure_points(members) == points
    if any(points):
        assert cure_to_come(members)
        for m, bought in zip(members, points):
            for stat, n in bought.items():
                setattr(m, stat, getattr(m, stat) + n)
            m.mp = m.max_mp = m.compute_max_mp()
        assert not cure_to_come(members)


def test_the_dead_buy_no_cure():
    """The next one of the living does, if any can."""
    members = with_stats(["human cleric", "bobbit cleric"], (5, 25), (5, 15))
    members[0].status, members[0].hp = Status.DEAD, 0
    assert cure_points(members) == [{}, {"wisdom": 20}]
    members[1].status, members[1].hp = Status.DEAD, 0
    assert cure_points(members) == [{}, {}] and cure_to_come(members)


def test_the_order_of_buying_names_every_stat():
    assert BUYING_ORDER == ("wisdom", "intelligence", "dexterity", "strength") and set(BUYING_ORDER) == set(STATS)


def test_no_class_is_named():
    said = inspect.getsource(stat_targets) + inspect.getsource(from_game)
    assert "Profession." not in said
