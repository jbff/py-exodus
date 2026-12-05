"""Per-turn tick: food, starving, poison, healing and mana, per member.

LairWare AgeChars ($7470, UltimaMisc.c:1403-1468) and EatFood ($761D,
1470-1488), by the user's rulings of 2026-11-25 (ledger T-16..T-20): one tick
every Sosaria turn and every 4th turn elsewhere (Party[3] > 0); each tick
eats a tenth of a member's ration (the C64's 10 ticks a ration, ruling
2026-12-05), takes 5 from a member whose food underflows (every 10th tick),
1 from the poisoned, gives +1 MP (a Druid +2, Book of Lore) and, every 10th
tick, +1 HP to every living member. Gold is per member (Java
``objects/SaveGame.java:190-192,390-392``).
"""
from __future__ import annotations

import pygame
import pytest

from py_exodus.constants import Profession, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyDeathException


def make_party(*members: Character) -> Party:
    party = Party()
    for m in members:
        party.add_member(m)
    return party


def hero(
    name: str = "Hero",
    hp: int = 100,
    max_hp: int = 100,
    mp: int = 0,
    max_mp: int | None = 10,
    food: int = 150,
    gold: int = 100,
    profession: Profession = Profession.FIGHTER,
    status: Status = Status.GOOD,
) -> Character:
    return Character(
        name=name,
        profession=profession,
        hp=hp,
        max_hp=max_hp,
        mp=mp,
        max_mp=max_mp,
        food=food,
        gold=gold,
        status=status,
    )


class TestFoodTenthsTick:
    """C64 food ($73D1, $7463; user ruling 2026-12-05): each tick eats a
    tenth of a ration, exactly 10 ticks a ration."""

    def test_main_map_first_tick_opens_a_ration(self):
        """Sosaria: a tick every turn. A new character holds 150.0: the first
        tick borrows a ration (149.9), the 11th the next (148.9)."""
        party = make_party(hero())
        m = party.members[0]
        party.end_turn(sosaria=True)
        assert (m.food, m.food_tenths) == (149, 9)
        for _ in range(9):
            party.end_turn(sosaria=True)
        assert (m.food, m.food_tenths) == (149, 0)
        party.end_turn(sosaria=True)
        assert (m.food, m.food_tenths) == (148, 9)

    def test_town_food_ticks_every_fourth_turn(self):
        """Towns: a tick every 4th turn (the first turn ticks); the 11th
        tick is turn 41 and opens the second ration."""
        party = make_party(hero(food=500))
        m = party.members[0]
        for _ in range(40):
            party.end_turn(sosaria=False)
        assert (m.food, m.food_tenths) == (499, 0)
        party.end_turn(sosaria=False)
        assert (m.food, m.food_tenths) == (498, 9)

    def test_exactly_ten_ticks_a_ration(self):
        party = make_party(hero(food=100))
        m = party.members[0]
        for _ in range(1000):
            party.age_chars(sosaria=True)
        assert (m.food, m.food_tenths) == (0, 0)

    def test_moves_increment_once_per_tick(self):
        party = make_party(hero())
        party.end_turn(sosaria=True)
        party.end_turn(sosaria=False)
        assert party.moves == 2

    def test_each_member_ticks_its_own_food(self):
        """Per member: one member's tenths and food are independent."""
        party = make_party(hero(name="A"), hero(name="B"))
        party.members[0].food = 150
        party.members[1].food = 99900
        party.members[1].food_tenths = 5
        for _ in range(11):
            party.end_turn(sosaria=True)
        assert (party.members[0].food, party.members[0].food_tenths) == (148, 9)
        # B: 5 tenths, then a ration opens on tick 6 (9 tenths), 5 more.
        assert (party.members[1].food, party.members[1].food_tenths) == (99899, 4)


class TestManaRegenTick:
    """LairWare AgeChars mana (UltimaMisc.c:1418-1447): +1 MP a tick up to
    the class cap, the dead and ashes included; a Druid +2 to its max (user
    ruling 2026-11-25, Book of Lore). Java's exceed-max quirk is not
    reproduced."""

    def test_surface_five_turns_gains_five_mana(self):
        party = make_party(hero(mp=0, max_mp=10))
        for _ in range(5):
            party.age_chars(sosaria=True)
        assert party.members[0].mp == 5

    def test_druid_surface_gains_two_per_turn_capped_at_max(self):
        party = make_party(
            hero(name="D", mp=0, max_mp=10, profession=Profession.DRUID)
        )
        for _ in range(5):
            party.age_chars(sosaria=True)
        assert party.members[0].mp == 10  # 2 x 5, capped at max

    def test_mana_never_exceeds_max(self):
        party = make_party(
            hero(name="D", mp=9, max_mp=10, profession=Profession.DRUID)
        )
        m = party.members[0]
        party.age_chars(sosaria=True)
        assert m.mp == 10

        # Already at max: no regen.
        party.age_chars(sosaria=True)
        assert m.mp == 10

    def test_town_mana_once_every_four_turns(self):
        """Off Sosaria a tick every 4th call; LW's gTime[0] starts at 0, so
        the first call ticks."""
        party = make_party(hero(mp=0, max_mp=10))
        m = party.members[0]
        party.age_chars(sosaria=False)  # 1st call ticks
        assert m.mp == 1
        for _ in range(3):
            party.age_chars(sosaria=False)
        assert m.mp == 1
        party.age_chars(sosaria=False)  # 5th call
        assert m.mp == 2

    def test_town_druid_gains_two_in_the_same_tick(self):
        """Druids gain 2 in the same tick, not +1 every 2nd turn."""
        party = make_party(
            hero(name="D", mp=0, max_mp=10, profession=Profession.DRUID)
        )
        m = party.members[0]
        party.age_chars(sosaria=False)
        assert m.mp == 2
        for _ in range(3):
            party.age_chars(sosaria=False)
        assert m.mp == 2  # not every 2nd turn
        party.age_chars(sosaria=False)
        assert m.mp == 4

    def test_ashes_regain_mana(self):
        """UltimaMisc.c:1415-1449: the mana block runs before the status
        test, so ashes regain MP as in LairWare."""
        party = make_party(hero(mp=0, max_mp=10, status=Status.ASH))
        m = party.members[0]
        party.age_chars(sosaria=True)
        assert m.mp == 1

    def test_dead_members_regain_mana(self):
        party = make_party(hero(status=Status.DEAD, hp=0, mp=0, max_mp=10))
        m = party.members[0]
        party.age_chars(sosaria=True)
        assert m.mp == 1

    def test_age_count_carries_across_screen_hops(self):
        """The 4-call count (gTime[0]) is one party counter: Sosaria ticks
        leave it alone, the next off-Sosaria calls carry on from it."""
        party = make_party(hero(mp=0, max_mp=10))
        party.age_chars(sosaria=False)  # ticks: count back to 4
        party.age_chars(sosaria=False)  # 3
        party.age_chars(sosaria=True)  # Sosaria tick, count untouched
        assert party.members[0].mp == 2
        party.age_chars(sosaria=False)  # 2
        party.age_chars(sosaria=False)  # 1
        assert party.members[0].mp == 2
        party.age_chars(sosaria=False)  # 0: ticks
        assert party.members[0].mp == 3


class TestHealAndPoison:
    """LairWare AgeChars (UltimaMisc.c:1454-1462): POISON! -1 HP a tick;
    every 10th tick (gTime[1], one party counter) +1 HP to every member not
    dead or ashes, the poisoned and starving too. Both route through
    ``apply_damage``: a wipe raises ``PartyDeathException``."""

    def test_heal_caps_at_max_health(self):
        party = make_party(hero(hp=100, max_hp=100))
        for _ in range(10):
            party.age_chars(sosaria=True)
        assert party.members[0].hp == 100

    def test_poisoned_member_loses_one_hp_per_tick(self):
        party = make_party(hero(hp=50, status=Status.POISONED))
        m = party.members[0]
        for _ in range(5):
            party.age_chars(sosaria=True)
        assert m.hp == 45
        assert m.status == Status.POISONED  # poison persists through tick damage

    def test_poisoned_member_heals_on_the_tenth_tick_too(self):
        party = make_party(hero(hp=50, max_hp=100, status=Status.POISONED))
        for _ in range(10):
            party.age_chars(sosaria=True)
        assert party.members[0].hp == 41

    def test_no_regen_for_dead_member(self):
        party = make_party(hero(hp=0, status=Status.DEAD))
        for _ in range(10):
            party.age_chars(sosaria=True)
        assert party.members[0].hp == 0

    def test_heal_every_tenth_tick(self):
        party = make_party(hero(hp=98, max_hp=100))
        m = party.members[0]
        for _ in range(9):
            party.age_chars(sosaria=True)
        assert m.hp == 98
        party.age_chars(sosaria=True)
        assert m.hp == 99
        for _ in range(10):
            party.age_chars(sosaria=True)
        assert m.hp == 100


class TestStarvation:
    """LairWare EatFood (UltimaMisc.c:1477-1487): a member whose food (the
    fraction too) is gone starves for 5 HP every tick."""

    def test_food_zero_with_a_fraction_left_does_not_starve(self):
        party = make_party(hero(hp=50, food=0))
        m = party.members[0]
        m.food_tenths = 1
        party.end_turn(sosaria=True)  # 0.1 -> 0.0: no underflow
        assert m.hp == 50

    def test_food_gone_takes_5(self):
        party = make_party(hero(hp=20, food=0))
        m = party.members[0]
        party.end_turn(sosaria=True)
        assert m.hp == 15

    def test_starving_every_tenth_tick_once_gone(self):
        """C64 $7481: the underflow leaves the tenths at 9, so the next
        STARVING! comes 10 ticks later (user ruling 2026-12-05)."""
        party = make_party(hero(hp=100, max_hp=100, food=0))
        m = party.members[0]
        party.end_turn(sosaria=True)  # 100 -> 95, tenths wrap to 9
        assert (m.hp, m.food, m.food_tenths) == (95, 0, 9)
        for _ in range(9):
            party.end_turn(sosaria=True)
        assert (m.hp, m.food_tenths) == (96, 0)  # the 10th tick's +1 HP
        party.end_turn(sosaria=True)
        assert (m.hp, m.food_tenths) == (91, 9)

    def test_buying_food_never_touches_the_tenths(self):
        party = make_party(hero(hp=100, max_hp=100, food=0))
        m = party.members[0]
        party.end_turn(sosaria=True)  # starves, tenths 9
        for _ in range(4):
            party.end_turn(sosaria=True)
        assert m.food_tenths == 5
        m.food += 10
        party.end_turn(sosaria=True)
        assert (m.food, m.food_tenths) == (10, 4)

    def test_starvation_wipe_raises_party_death(self):
        party = make_party(
            hero(hp=1, food=0),
            hero(name="B", hp=1, food=0),
        )
        with pytest.raises(PartyDeathException):
            party.end_turn(sosaria=True)

    def test_meal_crossing_does_not_heal(self):
        """Healing rides the 10th tick, not the meal; mana ticks every
        tick."""
        party = make_party(hero(hp=50, max_hp=100, mp=0, max_mp=10))
        m = party.members[0]
        party.end_turn(sosaria=True)
        assert m.food == 149
        assert m.hp == 50
        assert m.mp == 1


class TestPerMemberGold:
    def test_party_gold_is_derived_sum_of_members(self):
        party = make_party(hero(gold=100), hero(name="B", gold=200))
        assert party.gold == 300

    def test_party_gold_setter_distributes_to_members(self):
        party = make_party(hero(gold=100), hero(name="B", gold=200))
        party.gold -= 50
        assert party.members[0].gold == 50
        assert party.members[1].gold == 200
        assert party.gold == 250

    def test_member_gold_is_spent_not_a_pool(self):
        """Vendors (Task 8) spend from a member's purse; there is no separate pool."""
        party = make_party(hero(gold=100))
        member = party.members[0]
        member.adjust_gold(-30)
        assert member.gold == 70
        assert party.gold == 70

    def test_adjust_gold_caps_at_9999(self):
        m = hero(gold=9995)
        m.adjust_gold(10)
        assert m.gold == 9999
        m.adjust_gold(-999999)
        assert m.gold == 0

    def test_pool_gold_joins_all_gold_into_one_member(self):
        """Java Party.poolGold(index): total lands on member[index], rest zeroed."""
        party = make_party(hero(gold=100), hero(name="B", gold=200))
        assert party.pool_gold(1) == 300
        assert party.members[0].gold == 0
        assert party.members[1].gold == 300


class TestScreenTickRouting:
    """Every consumed overworld turn routes through AgeChars: every turn on
    Sosaria, every 4th on Ambrosia (Party[3] > 0)."""

    @pytest.fixture
    def ow(self, pygame_setup, asset_mgr, monkeypatch):
        from py_exodus.screens import overworld as overworld_module
        from py_exodus.screens.overworld import OverworldScreen

        party = Party()
        party.add_member(
            Character(
                name="Hero",
                profession=Profession.FIGHTER,
                hp=50,
                max_hp=100,
                mp=0,
                max_mp=10,
                food=150,
                gold=100,
                status=Status.GOOD,
            )
        )
        o = OverworldScreen(
            party=party,
            map_id=0,
            asset_mgr=asset_mgr,
            start_x=10,
            start_y=10,
            random_encounters=False,
        )
        monkeypatch.setattr(overworld_module, "can_move_to", lambda *a, **k: True)
        o._check_moongates = lambda: None  # type: ignore[method-assign]
        o._check_random_encounter = lambda: None  # type: ignore[method-assign]
        return o

    def test_overworld_pass_counts_as_a_turn(self, ow):
        m = ow.party.members[0]
        hp_before = m.hp
        for _ in range(5):
            ow.handle_event(
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" ")
            )
        # Five ticks: 5 MP, no heal yet (the 10th tick), half a ration.
        assert m.hp == hp_before
        assert m.mp == 5
        assert m.food_tenths == 5

    def test_tenth_move_heals(self, ow):
        m = ow.party.members[0]
        hp_before = m.hp
        for _ in range(10):
            ow.handle_event(
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode="")
            )
        assert m.hp == hp_before + 1

    def test_ambrosia_ticks_every_fourth_turn(self, pygame_setup, asset_mgr, ow):
        """map_id 13 (Ambrosia): Party[3] > 0, so AgeChars acts on turns 1,
        5, 9 of 11: three tenths of a ration."""
        m = ow.party.members[0]
        ow.map_id = 13
        ow.party.map_id = 13
        ow._load_world_map()
        for _ in range(11):
            ow.handle_event(
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" ")
            )
        assert m.hp == 50
        assert (m.food, m.food_tenths) == (149, 7)
        assert m.mp == 3


def test_old_saves_load_their_food_pool_as_tenths():
    """Saves from before 2026-12-05 held a 396-point pool eaten 40 a tick
    (`submorsels`); its whole tenths carry over, at most 9."""
    base = Character(name="Hero").to_dict()
    assert "food_tenths" in base and "submorsels" not in base
    del base["food_tenths"]
    for pool, tenths in ((400, 9), (396, 9), (360, 9), (359, 8), (39, 0), (0, 0)):
        assert Character.from_dict({**base, "submorsels": pool}).food_tenths == tenths
    assert Character.from_dict(base).food_tenths == 0
    assert Character.from_dict({**base, "food_tenths": 4}).food_tenths == 4
