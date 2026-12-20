"""Unit tests for autoplay's party-dependent decisions (PartyPolicy)."""
from py_exodus.autoplay import batch, planner
from py_exodus.autoplay.policy import (
    POLICY,
    PartyPolicy,
    alcort_member_steps,
    class_disarm_bonus,
    potential_disarm_factor,
)
from py_exodus.constants import Profession, Race, Sex, Spell, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party


def _make_party(specs):
    party = Party()
    for i, (race, prof, s, d, it, w) in enumerate(specs, start=1):
        c = Character(
            f"M{i}", Sex.FEMALE, race, prof,
            strength=s, dexterity=d, intelligence=it, wisdom=w,
            gold=150,
        )
        c.give_starting_kit()
        party.add_member(c)
    return party


def test_standard_party_plan():
    """The standard Thief / Fighter / Cleric / Wizard party's answers, as
    the profession-keyed engine gave them (pinned 2026-12-07 when the two
    engines became one, after 40 full games matched row for row)."""
    p = batch.build_party()
    assert POLICY.alcort_wisdom_gap(p) == 10
    assert POLICY.ambrosia_trip_gold(p) == 4900
    assert POLICY.raid_gold_target(p, 9000) == 9000
    assert POLICY.return_trip_cost(p) == 43200
    # A new party's casters start with full MP (user ruling 2026-12-20), so
    # on the first turn the policy already gives the answers it gives a
    # party with MP; 1.0 gave them a few turns later, once the MP had come
    # back. With no MP the answers are the ones pinned in 2026-12-07.
    assert POLICY.chest_opener(p, raid=True) == ("cast", 3)
    assert POLICY.chest_opener(p, raid=False) == ("cast", 3)
    assert POLICY.dungeon_light_caster(p) == (4, "4c")
    for m in p.members:
        m.mp = 0
    assert POLICY.chest_opener(p, raid=True) is None
    assert POLICY.chest_opener(p, raid=False) is None
    assert POLICY.dungeon_light_caster(p) is None

    steps = []
    while (g := POLICY.next_shrine_goal(p)) is not None:
        steps.append(g)
        setattr(p.members[g[0]], g[1], g[3])
    assert steps == [
        (2, "wisdom", "max_wis", 35), (0, "dexterity", "max_dex", 99),
        (2, "wisdom", "max_wis", 99), (1, "dexterity", "max_dex", 40),
        (2, "dexterity", "max_dex", 40), (3, "dexterity", "max_dex", 40),
        (3, "intelligence", "max_int", 50), (3, "intelligence", "max_int", 75),
        (1, "strength", "max_str", 66), (0, "strength", "max_str", 55),
        (1, "dexterity", "max_dex", 74), (3, "intelligence", "max_int", 99),
        (0, "strength", "max_str", 75), (1, "strength", "max_str", 99),
        (2, "strength", "max_str", 75), (3, "strength", "max_str", 25),
    ]


def test_elf_druid_reaches_alcort_via_intelligence():
    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.ELF, Profession.DRUID, 15, 5, 25, 5),
        (Race.HUMAN, Profession.LARK, 20, 20, 5, 5),
    ])
    druid = p.members[2]
    assert alcort_member_steps(druid) == [("intelligence", "max_int", 70)]
    assert POLICY.alcort_wisdom_gap(p) == 45
    assert POLICY.next_shrine_goal(p) == (2, "intelligence", "max_int", 70)
    druid.intelligence = 70
    assert druid.max_mp == 35
    assert POLICY.alcort_wisdom_gap(p) == 0
    assert POLICY.party_has_alcort(p) is True


def test_ranger_alcort_requires_both_int_and_wis_and_raises_raid_cap():
    p = _make_party([
        (Race.HUMAN, Profession.RANGER, 5, 5, 20, 20),
        (Race.DWARF, Profession.BARBARIAN, 25, 15, 5, 5),
        (Race.ELF, Profession.LARK, 15, 25, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
    ])
    for m in p.members:
        m.food = planner.AMBROSIA_ENTRY_FOOD
        m.keys = planner.AMBROSIA_CARD_KEYS

    assert alcort_member_steps(p.members[0]) == [
        ("intelligence", "max_int", 70),
        ("wisdom", "max_wis", 70),
    ]
    assert POLICY.alcort_wisdom_gap(p) == 100
    trip_gold = POLICY.ambrosia_trip_gold(p)
    assert trip_gold == planner.AMBROSIA_SHRINE_BUDGET + 9000
    assert POLICY.raid_gold_target(p, 9000) == trip_gold + planner.RAID_TRIP_MARGIN


def test_bobbit_dex_50_does_not_trigger_pre_alcort_g_raid():
    p = _make_party([
        (Race.BOBBIT, Profession.CLERIC, 15, 50, 5, 25),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.BOBBIT, Profession.PALADIN, 15, 50, 5, 25),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    p.members[0].mp = 25
    # Bobbit Cleric is at race DEX cap (50), but disarm_factor is 50 < 228 and
    # no ALCORT yet -> must use APPAR_UNEM, not G.
    opener = POLICY.chest_opener(p, raid=True)
    assert opener is not None and opener[0] == "cast"

    # Once ALCORT is online, best trap-evader opens raid chests with G.
    p.members[0].wisdom = 35
    assert POLICY.party_has_alcort(p) is True
    opener2 = POLICY.chest_opener(p, raid=True)
    assert opener2 is not None and opener2[0] == "get"


def test_no_wizard_party_return_trip_steps_does_not_crash():
    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.PALADIN, 25, 15, 5, 5),
        (Race.BOBBIT, Profession.DRUID, 15, 5, 5, 25),
        (Race.HUMAN, Profession.RANGER, 20, 20, 5, 5),
    ])
    steps = POLICY.return_trip_steps(p)
    assert steps > 0
    assert POLICY.return_trip_cost(p) > 0
    # Druid reaches WIS 70 for ALCORT, then hybrids prioritize combat stats,
    # NOT raising Paladin/Ranger/Druid WIS/INT past ALCORT.
    plan = POLICY.shrine_plan(p)[:steps]
    assert (2, "wisdom", "max_wis", 70) in plan
    assert not any(
        idx in (1, 3) and stat in ("wisdom", "intelligence")
        for idx, stat, _cap, _t in plan
    )


def test_dual_book_cast_prefix_for_druid_and_ranger():
    pol = PartyPolicy()
    assert pol.cast_prefix(Profession.RANGER, Spell.ALCORT) == "c"
    assert pol.cast_prefix(Profession.RANGER, Spell.LORUM) == "w"
    assert pol.cast_prefix(Profession.DRUID, Spell.APPAR_UNEM) == "c"
    assert pol.cast_prefix(Profession.DRUID, Spell.LORUM) == "w"
    assert pol.cast_prefix(Profession.PALADIN, Spell.ALCORT) == ""
    assert pol.cast_prefix(Profession.ALCHEMIST, Spell.LORUM) == ""
    assert class_disarm_bonus(Profession.THIEF) == 129
    assert class_disarm_bonus(Profession.BARBARIAN) == 65
    assert class_disarm_bonus(Profession.FIGHTER) == 0
    p = batch.build_party()
    assert potential_disarm_factor(p.members[0]) == 228


def test_post_cards_raid_gold_target_uses_return_trip_max_gold_not_cap():
    """Once all 4 cards are owned, the raid goes up to min(return_trip_gold + margin, RETURN_TRIP_MAX_GOLD),
    not cap at DEATH_GULCH_GOLD_CAP (9,000)."""
    p = batch.build_party()
    for m in p.members:
        m.cards = [1, 1, 1, 1]
        m.marks = [1, 1, 1, 1]
    expected_trip = planner.return_trip_gold(p)
    assert expected_trip > 6000  # capped at RETURN_TRIP_MAX_GOLD (8,500, user 2026-12-14)
    expected = min(expected_trip + planner.RAID_TRIP_MARGIN, planner.RETURN_TRIP_MAX_GOLD)
    assert POLICY.raid_gold_target(p, 9000) == expected


def test_dungeon_light_prefers_non_healer_lorum_and_keeps_descend_mp_for_healer():
    """Important #2: prefer pure-mage LORUM over Druid/Ranger healers, and
    keep DESCEND_MP reserve when a healer casts LORUM."""
    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.BOBBIT, Profession.DRUID, 15, 5, 5, 70),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
    ])
    p.members[1].mp = 35
    p.members[2].mp = 25
    # Wizard (slot 3) casts LORUM, not Druid (slot 2)
    assert POLICY.dungeon_light_caster(p) == (3, "3c")

    # If Wizard has no MP and Druid only has 20 MP (= DESCEND_MP), Druid keeps
    # its 20 MP healing reserve instead of dropping to 10 MP.
    p.members[2].mp = 0
    p.members[1].mp = 20
    assert POLICY.dungeon_light_caster(p) is None

    # At 30 MP, Druid has 10 MP above DESCEND_MP and casts LORUM with 'w' prefix.
    p.members[1].mp = 30
    assert POLICY.dungeon_light_caster(p) == (2, "2wc")


def test_compute_threats_counts_a_paladin_alcort():
    """A Paladin who can hold ALCORT counts: squids are not avoided."""
    from types import SimpleNamespace
    from py_exodus.autoplay.threats import compute_threats

    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.PALADIN, 25, 15, 5, 70),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.FUZZY, Profession.WIZARD, 15, 5, 25, 5),
    ])
    gmap = SimpleNamespace(width=64, height=64, get_tile=lambda x, y: SimpleNamespace(name="water"))
    creatures = [{"tile": "squid", "x": 10, "y": 10}]
    th_gen = compute_threats(gmap, p, creatures)
    assert th_gen.squid_engage == set()

