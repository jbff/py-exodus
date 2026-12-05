"""Tests for AutoPlayPolicy protocol and ClassicPolicy wrapper."""
import pytest

from py_exodus.autoplay import batch, planner, threats
from py_exodus.autoplay.policy import CLASSIC_POLICY, ClassicPolicy, policy_by_name
from py_exodus.constants import Spell


def test_classic_policy_matches_legacy_planner_on_standard_party():
    p = batch.build_party()
    pol = ClassicPolicy()
    assert pol.name == "classic"
    assert pol.prefer_low_xp_free_spell is False
    assert pol.alcort_wisdom_gap(p) == planner.alcort_wisdom_gap(p)
    assert pol.party_has_alcort(p) == threats.party_has_alcort(p)
    assert pol.alcort_coming(p, 0) == planner.alcort_coming(p, 0)
    assert pol.ambrosia_trip_gold(p) == planner.ambrosia_trip_gold(p)
    assert pol.next_shrine_goal(p) == planner.next_shrine_goal(p)
    assert pol.return_trip_cost(p) == planner.return_trip_cost(p)
    assert pol.raid_gold_target(p, 9000) == planner.raid_gold_target(p, 9000)
    assert pol.cast_prefix(p.members[2].profession, Spell.ALCORT) == ""
    assert policy_by_name("classic") is CLASSIC_POLICY


def test_policy_by_name_rejects_unknown():
    with pytest.raises(ValueError):
        policy_by_name("nonexistent")
