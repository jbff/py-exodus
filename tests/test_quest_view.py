import math
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.autoplay import batch
from py_exodus.constants import ArmorType, Spell, Status, Transport, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.quest import tree
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Member, Spot, Test, View, chest_refill, heal_magic, measure, refill_turns, rest_turns, shortfall
from tests.quest_helpers import FIT, member, view


def test_who_a_test_is_about():
    v = view(levels=(5, 5, 2, 5))
    assert measure(v, Test("level", 5, "all_but_one"))
    assert not measure(v, Test("level", 5, "everyone"))
    v = view(levels=(5, 5, 5, 5), dead=(2,), food=(150, 150, 0, 150))
    assert measure(v, Test("food", 150, "living"))
    assert not measure(v, Test("food", 150, "everyone"))
    assert not measure(v, Test("alive", 1, "everyone"))


def test_all_but_two_and_any():
    v = view(levels=(5, 1, 2, 5))
    assert measure(v, Test("level", 5, "all_but_two"))
    assert not measure(v, Test("level", 5, "all_but_one"))
    assert measure(v, Test("level", 5, "any"))
    assert not measure(view(), Test("level", 5, "any"))


def test_shortfall_adds_up_over_members():
    v = view(food=(150, 100, 140, 200), keys=3)
    assert shortfall(v, Test("food", 150, "living")) == 60
    assert shortfall(v, Test("keys", 8)) == 5


def test_shortfall_leaves_out_the_furthest_behind():
    v = view(levels=(5, 1, 4, 5))
    assert shortfall(v, Test("level", 5, "all_but_one")) == 1
    assert shortfall(v, Test("level", 5, "any")) == 0


def test_an_unknown_measure_is_an_error():
    with pytest.raises(KeyError):
        measure(view(), Test("luck", 1))
    with pytest.raises(KeyError):
        measure(view(), Test("luck", 1, "everyone"))
    with pytest.raises(KeyError):
        measure(view(), Test("mark:sword", 1, "any"))
    with pytest.raises(KeyError):
        measure(view(), Test("card:ace"))


def test_a_per_member_measure_needs_a_who():
    with pytest.raises(ValueError):
        measure(view(), Test("level", 1))


def test_party_measures_marks_cards_and_done():
    v = view(gold=500, cards=frozenset({"sol"}), done=frozenset({"fountain"}), ship=True)
    assert measure(v, Test("gold", 500))
    assert not measure(v, Test("gold", 501))
    assert measure(v, Test("card:sol"))
    assert not measure(v, Test("card:love"))
    assert measure(v, Test("done:fountain"))
    assert not measure(v, Test("done:other"))
    assert measure(v, Test("ship"))
    m = member(marks=frozenset({"kings"}))
    v = replace(view(), members=(m,))
    assert measure(v, Test("mark:kings", 1, "everyone"))
    assert not measure(v, Test("mark:fire", 1, "any"))


def test_percent_measures_are_100_without_a_maximum():
    v = replace(view(), members=(member(hp=0, max_hp=0, mp=0, max_mp=0),))
    assert measure(v, Test("hp_pct", 100, "everyone"))
    assert measure(v, Test("mp_pct", 100, "everyone"))
    v = replace(view(), members=(member(hp=75, max_hp=150, mp=5, max_mp=10),))
    assert measure(v, Test("hp_pct", 50, "everyone"))
    assert not measure(v, Test("hp_pct", 51, "everyone"))
    assert measure(v, Test("mp_pct", 50, "everyone"))


def test_stats_and_rise_seen_follow_the_member():
    v = replace(view(), members=(member(stats_short=0, ready_to_rise=True), member(stats_short=3)))
    assert measure(v, Test("stats", 1, "any"))
    assert not measure(v, Test("stats", 1, "everyone"))
    assert measure(v, Test("rise_seen", 1, "any"))
    assert not measure(v, Test("rise_seen", 1, "everyone"))


def test_spell_mp_counts_only_those_who_can_cast():
    healer = member(mp=20, max_mp=30, can_heal=True)
    dead_healer = member(mp=20, max_mp=30, can_heal=True, alive=False)
    other = member(mp=40, max_mp=40)
    v = replace(view(), members=(healer, dead_healer, other))
    assert shortfall(v, Test("heal_mp", 10, "any")) == 0
    assert shortfall(v, Test("heal_mp", 10, "everyone")) == 20
    assert shortfall(v, Test("cure_mp", 10, "any")) == 10
    assert shortfall(v, Test("raise_mp", 10, "any")) == 10


@pytest.mark.parametrize("craft", ("can_heal", "can_cure", "can_raise"))
def test_a_caster_counts_at_0_mp_but_not_when_dead(craft):
    v = replace(view(), members=(member(), member(mp=0, **{craft: True})))
    assert measure(v, Test(craft, 1, "any"))
    assert not measure(v, Test(craft, 1, "everyone"))
    v = replace(view(), members=(member(), member(alive=False, mp=65, **{craft: True})))
    assert not measure(v, Test(craft, 1, "any"))


def test_a_party_without_magic_is_not_shut_out():
    v = view(mp=(0, 0, 0, 0))
    assert measure(v, Test("full_mp", 99, "living"))
    assert not measure(v, Test("heal_mp", 10, "any"))


def test_a_small_pool_need_only_be_full():
    small = member(mp=5, max_mp=5)
    assert measure(replace(view(), members=(small,)), Test("full_mp", 20, "living"))
    low = member(mp=5, max_mp=30)
    assert not measure(replace(view(), members=(low,)), Test("full_mp", 20, "living"))


def test_view_of_a_real_party():
    party = batch.build_party()
    assert [m.name for m in party.members] == [s[0] for s in batch.PARTY_SETUP]
    party.members[0].status = Status.POISONED
    party.members[0].gold = 40
    party.members[1].gold = 60
    for m in party.members[2:]:
        m.gold = 0
    party.members[1].marks[2] = 1  # Snake
    party.members[2].cards[1] = 1
    party.members[3].cards[0] = 1
    v = view_of(party, Spot(0, 44, 20), frozenset({"dark"}))
    assert v.gold == 100
    assert v.at == Spot(0, 44, 20)
    assert v.signals == frozenset({"dark"})
    assert [m.poisoned for m in v.members] == [True, False, False, False]
    assert all(m.alive for m in v.members)
    assert v.members[1].marks == frozenset({"snake"})
    assert v.members[0].marks == frozenset()
    assert v.cards == frozenset({"sol", "death"})
    assert not v.ship
    healer = v.members[2]  # the Cleric: 25 MP casts Sanctu (10), not Alcort (35)
    assert healer.can_heal and not healer.can_cure
    party.members[2].max_mp = 40
    assert view_of(party, Spot(0, 44, 20)).members[2].can_cure
    assert not v.members[1].can_heal  # the Fighter
    assert v.members[0].stats_short > 0


def test_a_moored_ship_is_still_the_partys():
    party, here = batch.build_party(), Spot(0, 44, 20)
    assert not view_of(party, here).ship
    assert view_of(party, here, moored=True).ship
    party.transport = Transport.SHIP
    assert view_of(party, here).ship


def test_view_of_gear_rise_and_the_dead():
    party = Party([Character(name="A"), Character(name="B")])
    a, b = party.members
    def has():
        m = view_of(party, Spot(0, 1, 1)).members[0]
        return m.armed, m.armoured

    assert has() == (False, False)
    a.weapon = WeaponType.DAGGER
    assert has() == (True, False)
    a.armor = ArmorType.CLOTH
    b.status = Status.DEAD
    v = view_of(party, Spot(0, 1, 1))
    assert has() == (True, True)
    assert not v.members[1].alive
    a.exp = 100 * int(a.level)
    assert view_of(party, Spot(0, 1, 1)).members[0].ready_to_rise == 1
    a.exp = 100 * int(a.level) + 200
    assert view_of(party, Spot(0, 1, 1)).members[0].ready_to_rise == 3
    a.exp = 2000  # he stops at 5 without the Mark
    assert view_of(party, Spot(0, 1, 1)).members[0].ready_to_rise == 5 - a.level
    a.level = 5
    a.exp = 900
    assert not view_of(party, Spot(0, 1, 1)).members[0].ready_to_rise  # needs the Mark of Kings


def test_purses_are_each_members_own():
    party = Party([Character(name="A"), Character(name="B")])
    party.members[0].gold, party.members[1].gold = 20, 500
    v = view_of(party, Spot(0, 1, 1))
    assert [m.gold for m in v.members] == [20, 500] and v.gold == 520


def test_marks_are_read_in_the_games_slot_order():
    """Kings, Fire, Snake, Force (marks[0..3])."""
    party = Party([Character(name="A")])
    for slot, name in enumerate(("kings", "fire", "snake", "force")):
        party.members[0].marks = [0, 0, 0, 0]
        party.members[0].marks[slot] = 1
        assert view_of(party, Spot(0, 1, 1)).members[0].marks == frozenset({name})


def test_a_card_held_by_the_dead_does_not_count():
    """Only the living can insert it."""
    party = Party([Character(name="A"), Character(name="B")])
    a, b = party.members
    a.cards[0] = 1
    a.status, a.hp = Status.DEAD, 0
    assert view_of(party, Spot(0, 1, 1)).cards == frozenset()
    b.cards[0] = 1
    assert view_of(party, Spot(0, 1, 1)).cards == {"death"}


def test_cards_are_read_in_the_games_slot_order():
    """Death, Sol, Moons, Love (cards[0..3])."""
    party = Party([Character(name="A")])
    for slot, name in enumerate(("death", "sol", "moons", "love")):
        party.members[0].cards = [0, 0, 0, 0]
        party.members[0].cards[slot] = 1
        assert view_of(party, Spot(0, 1, 1)).cards == frozenset({name})


def test_an_exotic_is_had_readied_or_in_the_pack():
    """Each by itself, and whoever has died has none dug up for them."""
    here = Spot(0, 1, 1)
    for piece, used, pack, exotic in (
        ("weapon", "weapon", "weapons", WeaponType.EXOTIC), ("armour", "armor", "armors", ArmorType.EXOTIC),
    ):  # fmt: skip
        a, b = Character(name="A"), Character(name="B")
        everyone = Test(f"exotic:{piece}", 1, "everyone")
        party = Party([a, b])
        assert view_of(party, here).members[0].exotics == frozenset() and not measure(view_of(party, here), everyone)
        setattr(a, used, exotic)
        assert view_of(party, here).members[0].exotics == {piece} and not measure(view_of(party, here), everyone)
        getattr(b, pack)[exotic] = 1
        assert view_of(party, here).members[1].exotics == {piece} and measure(view_of(party, here), everyone)
    with pytest.raises(KeyError):
        measure(view_of(party, here), Test("exotic:boots", 1, "everyone"))


def test_what_holds_the_party_in():
    """The Castle of Death and Dawn, and nowhere else."""
    for name, map_id in MAP_NAME_TO_ID.items():
        v, held = view(at=Spot(map_id, 1, 1)), name in ("EXODUS", "DAWN")
        assert (measure(v, Test("held_in")), measure(v, Test("free_to_go"))) == (held, not held), name


def test_a_party_leaves_to_raise_its_dead_but_not_past_the_way_to_exodus():
    """The user, 2026-12-24: from the Castle of Death only while it does not
    know the way to Exodus; from Dawn never."""
    for name, map_id in MAP_NAME_TO_ID.items():
        for plan in (False, True):
            v = replace(view(at=Spot(map_id, 1, 1)), done=frozenset({"castle_plan"} if plan else ()))
            assert measure(v, Test("free_to_raise")) == (name != "DAWN" and not (name == "EXODUS" and plan)), (name, plan)


def test_in_a_town_is_neither_sosaria_nor_a_dungeon():
    """A rest in a town is for a party in one: off Sosaria it may be below
    ground, where there is no such rest, or on Ambrosia, where the hands take none."""
    where = {name: measure(view(at=Spot(MAP_NAME_TO_ID[name], 1, 1)), Test("in_town")) for name in ("MOON", "BRITISH", "PERINIAN", "FIRE", "AMBROSIA", "EXODUS")}
    # Nor is the Castle of Death a place to rest: its ball falls on who stands about.
    assert where == {"MOON": 1, "BRITISH": 1, "PERINIAN": 0, "FIRE": 0, "AMBROSIA": 0, "EXODUS": 0}
    assert not measure(view(at=Spot(0, 42, 20)), Test("in_town"))
    assert tree.load().needs["indoors"].test == Test("in_town")


def test_the_rations_of_the_party_are_everyones():
    """The dead's too: to share them with the dead undoes nothing."""
    bar = Test("rations", 100)
    for food, short in (((45, 0, 0, 45), 10), ((25, 25, 25, 25), 0), ((0, 0, 99, 0), 1), ((0, 0, 0, 0), 100)):
        for dead in ((), (1,), (1, 2)):
            assert shortfall(view(food=food, dead=dead), bar) == short


def test_a_purse_is_one_living_members():
    v = view(dead=(1,))
    v = replace(v, members=tuple(replace(m, gold=g) for m, g in zip(v.members, (20, 500, 60, 20))))
    assert shortfall(v, Test("purse", 100, "any")) == 40


def test_there_are_two_smiths():
    with pytest.raises(KeyError):
        measure(view(), Test("spares:jewels"))


def _rested_in_the_game(ann: Character, bar: Test) -> tuple[int, int, View]:
    """Turns of rest on Sosaria the game takes (Party.age_chars) till one
    member meets ``bar``, the rations they eat meanwhile, and the member as
    the planner saw them first (quest/from_game)."""
    party = Party()
    party.add_member(ann)
    first = view_of(party, Spot(0, 1, 1))
    turns = 0
    while not measure(view_of(party, Spot(0, 1, 1)), bar):
        party.age_chars(sosaria=True)
        turns += 1
    return turns, 900 - party.members[0].food, first


@pytest.mark.parametrize(
    "who, hp, mp, bar",
    [
        ("CLERIC", 30, 0, Test("heal_pct", FIT, "living")),
        ("CLERIC", 1, 0, Test("heal_pct", 100, "living")),
        ("CLERIC", 150, 3, Test("mp_pct", 100, "living")),
        ("DRUID", 150, 3, Test("mp_pct", 100, "living")),  # two a turn (Book of Lore)
    ],
)
def test_a_rest_takes_the_turns_the_game_takes(who, hp, mp, bar):
    """``rest_turns`` is the game's own count: the turns a rest takes, and so
    the rations it eats (one in ten HP healed, a ration a member)."""
    from py_exodus.constants import Profession
    from py_exodus.entities.upkeep import rations_eaten

    ann = Character(name="Ann", profession=Profession[who], hp=hp, max_hp=150, food=900)
    ann.mp, ann.max_mp = mp, 25
    turns, rations, one = _rested_in_the_game(ann, bar)
    assert rest_turns(one, bar) == turns
    assert rations_eaten(rest_turns(one, bar)) == rations


def test_a_rest_that_could_never_do_it_never_ends():
    """Nobody who can heal: a rest for the healer's magic never ends, so the
    planner never chooses it (the hands refuse it at once, "no magic")."""
    assert rest_turns(view(), Test("heal_mp", 10, "any")) == math.inf
    assert rest_turns(view(), Test("heal_pct", 100, "living")) == 0  # already healed


def test_a_heals_magic_is_that_of_the_spells_the_hands_would_cast():
    """combat/magic ``healing_spells``: the big heal for who lacks more than
    the small one can give, while there is the magic for it."""
    def needed(hp, max_hp=1000, well=True, at_least=100):
        healer = Member(level=5, hp=max_hp, max_hp=max_hp, mp=0, max_mp=99, food=9, can_heal=True, can_heal_well=well)
        return heal_magic(View(members=(healer, Member(level=5, hp=hp, max_hp=max_hp, mp=0, max_mp=0, food=9))), Test("heal_pct", at_least, "living"))

    small, big = Spell.SANCTU.cost, Spell.SANCTU_MANI.cost
    assert needed(1000) == needed(990) == small and needed(970) == 2 * small
    assert needed(920) == 4 * small  # not enough yet for a big one
    assert needed(900) == big + 2 * small  # 60 and twice 20; five small ones would do, but nobody casts five
    assert needed(900, well=False) == 5 * small  # a Ranger knows only the small one


def test_the_wait_between_castings_is_for_the_magic_the_healer_does_not_hold():
    """At the healer's own rate (entities/party ``mana_a_tick``). The first
    rest, for one who holds too little to cast, is priced as a rest."""
    def wait(hp, mp, rate=1, max_mp=25, heals=True):
        healer = Member(level=5, hp=750, max_hp=750, mp=mp, max_mp=max_mp, food=9, can_heal=heals, can_heal_well=True, mp_a_turn=rate)
        hurt = Member(level=5, hp=hp, max_hp=750, mp=0, max_mp=0, food=9)
        return refill_turns(View(members=(healer, hurt)), Test("heal_pct", 100, "living"))

    one = Spell.SANCTU.cost
    assert wait(750, 0) == wait(740, 25) == wait(710, 25) == 0  # none, one and two castings
    assert wait(650, 25) == 5 * one - 25 and wait(650, 25, rate=2) == math.ceil((5 * one - 25) / 2)
    assert wait(650, 20) == 5 * one - 20  # what it holds counts
    assert wait(650, 0) == wait(650, 25)  # the rest that fills it first is another errand's price
    assert wait(650, 25, heals=False) == wait(650, 5, max_mp=5) == 0  # nobody casts at all


@pytest.mark.parametrize("mp, chests, turns", [(0, 1, 0), (3, 1, 3), (5, 1, 5), (20, 1, 5), (0, 3, 10), (20, 3, 15)])
def test_a_chest_spells_magic_is_counted_once(mp, chests, turns):
    """What the caster lacks for the first chest is the rest's before it."""
    caster = Member(level=1, hp=100, max_hp=100, mp=mp, max_mp=20, food=100, can_open=True)
    assert chest_refill(View(members=(caster,)), chests) == turns
    assert chest_refill(View(members=(replace(caster, mp_a_turn=2),)), 1) == -(-min(mp, 5) // 2)
    assert chest_refill(View(members=(replace(caster, can_open=False),)), chests) == 0
