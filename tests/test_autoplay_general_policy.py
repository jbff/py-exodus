"""Unit tests for capability-driven GeneralPolicy."""
from py_exodus.autoplay import batch, planner
from py_exodus.autoplay.general import (
    GENERAL_POLICY,
    GeneralPolicy,
    alcort_member_steps,
    class_disarm_bonus,
    potential_disarm_factor,
)
from py_exodus.autoplay.policy import CLASSIC_POLICY, policy_by_name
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


def test_general_policy_matches_classic_on_standard_party():
    p_classic = batch.build_party()
    p_general = batch.build_party()
    assert policy_by_name("general") is GENERAL_POLICY
    assert GENERAL_POLICY.name == "general"
    assert GENERAL_POLICY.prefer_low_xp_free_spell is True

    assert GENERAL_POLICY.alcort_wisdom_gap(p_general) == CLASSIC_POLICY.alcort_wisdom_gap(p_classic)
    assert GENERAL_POLICY.ambrosia_trip_gold(p_general) == CLASSIC_POLICY.ambrosia_trip_gold(p_classic)
    assert GENERAL_POLICY.raid_gold_target(p_general, 9000) == CLASSIC_POLICY.raid_gold_target(p_classic, 9000)
    assert GENERAL_POLICY.return_trip_cost(p_general) == CLASSIC_POLICY.return_trip_cost(p_classic)
    assert GENERAL_POLICY.chest_opener(p_general, raid=True) == CLASSIC_POLICY.chest_opener(p_classic, raid=True)
    assert GENERAL_POLICY.chest_opener(p_general, raid=False) == CLASSIC_POLICY.chest_opener(p_classic, raid=False)
    assert GENERAL_POLICY.dungeon_light_caster(p_general) == CLASSIC_POLICY.dungeon_light_caster(p_classic)

    # Full step-by-step shrine plan exhaustion must match identically.
    classic_steps = []
    while (g := CLASSIC_POLICY.next_shrine_goal(p_classic)) is not None:
        classic_steps.append(g)
        setattr(p_classic.members[g[0]], g[1], g[3])

    general_steps = []
    while (g := GENERAL_POLICY.next_shrine_goal(p_general)) is not None:
        general_steps.append(g)
        setattr(p_general.members[g[0]], g[1], g[3])

    assert general_steps == classic_steps


def test_elf_druid_reaches_alcort_via_intelligence():
    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.FIGHTER, 25, 15, 5, 5),
        (Race.ELF, Profession.DRUID, 15, 5, 25, 5),
        (Race.HUMAN, Profession.LARK, 20, 20, 5, 5),
    ])
    druid = p.members[2]
    assert alcort_member_steps(druid) == [("intelligence", "max_int", 70)]
    assert GENERAL_POLICY.alcort_wisdom_gap(p) == 45
    assert GENERAL_POLICY.next_shrine_goal(p) == (2, "intelligence", "max_int", 70)
    druid.intelligence = 70
    assert druid.max_mp == 35
    assert GENERAL_POLICY.alcort_wisdom_gap(p) == 0
    assert GENERAL_POLICY.party_has_alcort(p) is True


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
    assert GENERAL_POLICY.alcort_wisdom_gap(p) == 100
    trip_gold = GENERAL_POLICY.ambrosia_trip_gold(p)
    assert trip_gold == planner.AMBROSIA_SHRINE_BUDGET + 9000
    assert GENERAL_POLICY.raid_gold_target(p, 9000) == trip_gold + planner.RAID_TRIP_MARGIN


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
    opener = GENERAL_POLICY.chest_opener(p, raid=True)
    assert opener is not None and opener[0] == "cast"

    # Once ALCORT is online, best trap-evader opens raid chests with G.
    p.members[0].wisdom = 35
    assert GENERAL_POLICY.party_has_alcort(p) is True
    opener2 = GENERAL_POLICY.chest_opener(p, raid=True)
    assert opener2 is not None and opener2[0] == "get"


def test_no_wizard_party_return_trip_steps_does_not_crash():
    p = _make_party([
        (Race.ELF, Profession.BARBARIAN, 15, 25, 5, 5),
        (Race.DWARF, Profession.PALADIN, 25, 15, 5, 5),
        (Race.BOBBIT, Profession.DRUID, 15, 5, 5, 25),
        (Race.HUMAN, Profession.RANGER, 20, 20, 5, 5),
    ])
    steps = GENERAL_POLICY.return_trip_steps(p)
    assert steps > 0
    assert GENERAL_POLICY.return_trip_cost(p) > 0
    # Druid reaches WIS 70 for ALCORT, then hybrids prioritize combat stats,
    # NOT raising Paladin/Ranger/Druid WIS/INT past ALCORT.
    plan = GENERAL_POLICY.shrine_plan(p)[:steps]
    assert (2, "wisdom", "max_wis", 70) in plan
    assert not any(
        idx in (1, 3) and stat in ("wisdom", "intelligence")
        for idx, stat, _cap, _t in plan
    )


def test_dual_book_cast_prefix_for_druid_and_ranger():
    pol = GeneralPolicy()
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
    """Critical #1: once all 4 cards are owned, both ClassicPolicy and
    GeneralPolicy must raid up to min(return_trip_gold + margin, RETURN_TRIP_MAX_GOLD),
    not cap at DEATH_GULCH_GOLD_CAP (9,000)."""
    p = batch.build_party()
    for m in p.members:
        m.cards = [1, 1, 1, 1]
        m.marks = [1, 1, 1, 1]
    expected_trip = planner.return_trip_gold(p)
    assert expected_trip > 9000
    expected = min(expected_trip + planner.RAID_TRIP_MARGIN, planner.RETURN_TRIP_MAX_GOLD)
    assert CLASSIC_POLICY.raid_gold_target(p, 9000) == expected
    assert GENERAL_POLICY.raid_gold_target(p, 9000) == expected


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
    assert GENERAL_POLICY.dungeon_light_caster(p) == (3, "3c")

    # If Wizard has no MP and Druid only has 20 MP (= DESCEND_MP), Druid keeps
    # its 20 MP healing reserve instead of dropping to 10 MP.
    p.members[2].mp = 0
    p.members[1].mp = 20
    assert GENERAL_POLICY.dungeon_light_caster(p) is None

    # At 30 MP, Druid has 10 MP above DESCEND_MP and casts LORUM with 'w' prefix.
    p.members[1].mp = 30
    assert GENERAL_POLICY.dungeon_light_caster(p) == (2, "2wc")


def test_compute_threats_respects_policy_for_paladin_alcort():
    """Important #3: compute_threats forwards policy to party_has_alcort."""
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
    th_gen = compute_threats(gmap, p, creatures, policy=GENERAL_POLICY)
    assert th_gen.squid_engage == set()

