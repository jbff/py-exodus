"""Discovery on a mark nobody left can safely touch (2026-12-15, seed
10368): the fountain that would fix it counts only once the party has found
it. It used to count from the real map, and the party stood on the rod
pressing K and Esc while the poison ran."""
from __future__ import annotations

import pytest

from py_exodus.autoplay import discovery
from py_exodus.autoplay import dungeon_knowledge as dk
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal, mark_reachable, rod_plan
from py_exodus.constants import Status
from py_exodus.world.map import DungeonTile
from tests.test_autoplay_dungeon import _dungeon, _party, am  # noqa: F401

SNAKE, ROD, FOUNTAIN = 19, (6, 15, 7), (9, 5, 6)


def _stuck_party(discovery_on: bool = True):
    """One member has the Mark of the Snake; the rest are poisoned, too hurt
    for the rod, and nobody has the MP to help."""
    party = _party(level=15, marks=(1, 1, 0, 1))
    party.map_id = SNAKE
    party.discovery_active = discovery_on
    party.members[3].marks[2] = 1
    for m in party.members:
        m.mp = 0
    for m in party.members[:3]:
        m.hp, m.status = m.max_hp * 2 // 5, Status.POISONED
    assert rod_plan(party, 2)[0] == "off"
    if discovery_on:
        nb = discovery.notebook(party)
        nb["places"] = list(discovery.PLACES)
        nb["facts"] = ["marks_dungeons", "fire_dungeon", "mark_snake", "mark_names", "mark_kings"]
    return party


def _learn_fountain(party, map_id=SNAKE, at=FOUNTAIN):
    dk.learn_spot(discovery.notebook(party), map_id, *at, DungeonTile.FOUNTAIN_HEAL)


def test_the_fountain_near_a_mark_counts_once_found():
    party = _stuck_party()
    assert not mark_reachable(party, 2)
    _learn_fountain(party, at=(9, 5, 3))  # too far from the mark
    assert not mark_reachable(party, 2)
    _learn_fountain(party)
    assert mark_reachable(party, 2)


def test_a_walkthrough_party_knows_the_fountain():
    assert mark_reachable(_stuck_party(discovery_on=False), 2)


def test_a_healed_party_goes_back_for_the_mark():
    party = _stuck_party()
    party.members[0].hp = party.members[0].max_hp
    assert mark_reachable(party, 2)


def test_nobody_presses_k_and_esc_on_the_rod(am):  # noqa: F811
    party = _stuck_party()
    sm, ds = _dungeon(am, party, SNAKE, ROD)
    ds.state.torchtime = 255
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    for _ in range(40):
        ctrl.step(sm)
        ds.state.torchtime = 255
        if (ds.state.x, ds.state.y, ds.state.z) != ROD:
            break
    assert (ds.state.x, ds.state.y, ds.state.z) != ROD


@pytest.mark.parametrize("healed", [False, True])
def test_the_mark_of_kings_waits_outside_until_someone_can_touch_it(healed):
    party = _stuck_party()
    party.map_id = 0
    nb = discovery.notebook(party)
    nb["peered"] = [[15, 0], [15, 1]]
    for m in party.members:
        m.marks = [0, 0, 0, 0]
        m.hp, m.status = m.max_hp * 2 // 5, Status.POISONED
    if healed:
        party.members[0].hp = party.members[0].max_hp
    goes = discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.GET_MARK_KINGS
    assert goes == healed


@pytest.mark.parametrize("healed", [False, True])
def test_the_next_dungeons_own_marks_decide_the_trip(healed):
    """Seed 35640: the fountain by the Mark of the Snake was found, so "a
    mark can be had" sent the party to the Fires of Hell, the next mark
    dungeon, whose marks nobody could touch: in and out of it for good."""
    party = _stuck_party()
    party.map_id = 0
    _learn_fountain(party)  # by the Snake's mark
    nb = discovery.notebook(party)
    nb["peered"] = [[17, z] for z in range(8)]
    for m in party.members:
        m.marks = [1, 0, 0, 0]
        m.hp, m.status = m.max_hp * 2 // 5, Status.POISONED
    if healed:
        party.members[0].hp = party.members[0].max_hp
    assert mark_reachable(party, 2)
    goes = discovery.gate(party, Goal.GET_REMAINING_MARKS, 0) == Goal.GET_REMAINING_MARKS
    assert goes == healed
