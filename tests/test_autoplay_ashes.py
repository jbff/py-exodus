"""Autoplay treats a member in ashes as it treats a dead one: unable to act,
not hurt, not a key holder, not counted among the living."""
from __future__ import annotations

from py_exodus.autoplay import planner
from py_exodus.autoplay.batch import build_party
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.dungeon_raid import select_raid_tier
from py_exodus.autoplay.policy import POLICY
from py_exodus.constants import Status


def _party(ashen: int):
    """The standard party (Thief, Fighter, Cleric, Wizard), fit and
    high-level, with member ``ashen`` in ashes at 0 HP."""
    party = build_party()
    for m in party.members:
        m.level = 10
        m.max_hp = 1050
        m.hp = m.max_hp
        m.max_mp = 50
        m.mp = 50
        m.exp = 0
    victim = party.members[ashen]
    victim.status = Status.ASH
    victim.hp = 0
    return party


def test_an_ashen_caster_is_not_picked_to_cast():
    party = _party(ashen=3)  # the Wizard
    assert POLICY.mana_chest_caster(party) is party.members[2]
    party.members[2].status = Status.ASH  # and the Cleric: no caster left
    party.members[2].hp = 0
    assert POLICY.mana_chest_caster(party) is None
    opener = POLICY.chest_opener(party)
    assert opener is not None and opener[0] == "get" and opener[1] in (1, 2)
    light = POLICY.dungeon_light_caster(party)
    assert light is None or light[0] != 4


def test_an_ashen_cleric_does_not_count_as_a_cure():
    party = _party(ashen=2)  # the Cleric
    assert not POLICY.party_has_alcort(party)
    assert select_raid_tier(party) is None


def test_an_ashen_member_is_not_sent_to_lord_british():
    party = _party(ashen=1)
    victim = party.members[1]
    victim.level = 2
    victim.exp = 900
    assert not AutoPlayController._can_level_at_british(victim)
    victim.status = Status.GOOD
    assert AutoPlayController._can_level_at_british(victim)


def test_an_ashen_member_is_not_hurt():
    party = _party(ashen=0)
    assert not planner.needs_heal(party)
    assert not planner.needs_heal(party, planner.TOWN_REST_BELOW_PCT)


def test_an_ashen_member_does_not_hold_the_party_s_fire_mark_or_keys():
    from py_exodus.autoplay.controller import _able

    party = _party(ashen=0)
    party.members[0].keys = 3
    assert not any(m.keys > 0 for _i, m in _able(party))
    assert not planner.every_living_has_mark(party, 1)
    for m in party.members[1:]:
        m.marks[1] = 1
    assert planner.every_living_has_mark(party, 1)


def test_lava_is_a_route_only_when_every_living_member_has_the_mark_of_fire():
    """Lava burns each living member without the Mark for 50, so one
    member's Mark must not open it to the path search."""
    from py_exodus.world import tile_effects

    party = build_party()
    assert not tile_effects.lava_is_safe(party)
    party.members[0].marks[1] = 1
    assert not tile_effects.lava_is_safe(party)
    for m in party.members[1:3]:
        m.marks[1] = 1
    party.members[3].status = Status.DEAD  # the unmarked one is not burned
    assert tile_effects.lava_is_safe(party)
    party.members[3].status = Status.GOOD
    assert not tile_effects.lava_is_safe(party)
