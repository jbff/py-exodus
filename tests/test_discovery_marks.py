"""Discovery on a mark nobody left can safely touch (2026-12-15, seed
10368): the fountain that would fix it counts only once the party has found
it. It used to count from the real map, and the party stood on the rod
pressing K and Esc while the poison ran."""
from __future__ import annotations

from types import SimpleNamespace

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
    dk.learn_spot(nb, 15, 11, 3, 1, DungeonTile.MARK_KINGS)  # found before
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
    dk.learn_spot(nb, 17, 5, 14, 7, DungeonTile.MARK_FIRE)  # found before
    dk.learn_spot(nb, 17, 4, 10, 7, DungeonTile.MARK_FORCE)
    for m in party.members:
        m.marks = [1, 0, 0, 0]
        m.hp, m.status = m.max_hp * 2 // 5, Status.POISONED
    if healed:
        party.members[0].hp = party.members[0].max_hp
    assert mark_reachable(party, 2)
    goes = discovery.gate(party, Goal.GET_REMAINING_MARKS, 0) == Goal.GET_REMAINING_MARKS
    assert goes == healed


# --- discovery finds the Marks itself (user 2026-12-15) ----------------------


def _seeker(map_id: int, marks, gems: int = 9):
    """A strong party that has heard of the Marks and been in no dungeon."""
    party = _party(level=25, marks=marks)
    party.map_id = map_id
    party.discovery_active = True
    nb = discovery.notebook(party)
    nb["places"] = list(discovery.PLACES)
    nb["facts"] = ["marks_dungeons", "fire_dungeon", "mark_snake", "mark_names", "mark_kings", "time_lord"]
    party.members[0].gems = gems
    return party, nb


SEARCHES = [
    (15, Goal.GET_MARK_KINGS, (0, 1, 1, 1), {"MARK_KINGS"}),
    (17, Goal.GET_REMAINING_MARKS, (1, 0, 1, 0), {"MARK_FIRE", "MARK_FORCE"}),
    (19, Goal.GET_REMAINING_MARKS, (1, 1, 0, 1), {"MARK_SNAKE"}),
    (20, Goal.SEEK_TIME_LORD, (1, 1, 1, 1), None),
]


@pytest.mark.parametrize("map_id, goal, marks, names", SEARCHES)
def test_a_party_that_knows_nothing_finds_it(am, map_id, goal, marks, names):  # noqa: F811
    """Each Mark is behind a secret door: the gems show the doors, and the
    search walks what they show until it stands on the Mark."""
    party, nb = _seeker(map_id, marks)
    sm, ds = _dungeon(am, party, map_id, (1, 1, 0))
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: goal

    def found() -> bool:
        # The Lord of Time is found once he has spoken.
        return discovery.has(nb, "card_order") if names is None else dk.fixtures_found(nb, map_id, names)

    assert not found()
    for _ in range(40_000):
        ctrl.step(sm)
        for m in party.members:
            m.hp, m.status, m.food, m.torches, m.mp = m.max_hp, Status.GOOD, 500, 8, m.max_mp
        if found() or sm.current_screen is not ds:
            break
    assert found(), (ds.state.x, ds.state.y, ds.state.z, nb["peered"])


@pytest.mark.parametrize("map_id, goal, marks, names", SEARCHES)
def test_the_trip_plans_on_the_known_dungeon_only(am, map_id, goal, marks, names):  # noqa: F811
    """With no gem and only the first hall seen, no step is planned toward a
    Mark: the one place that gets the real map is the search."""
    party, nb = _seeker(map_id, marks, gems=0)
    sm, ds = _dungeon(am, party, map_id, (1, 1, 0))
    ds.state.torchtime = 255
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: goal
    searched = []
    ctrl._disc_clear = lambda *_a, **kw: searched.append(kw["search"]) or 0
    ctrl.step(sm)
    assert searched == [1 if map_id == 15 else 7]


def test_a_search_is_stocked_with_a_gem_a_level_before_it_sets_out():
    """A level cleared on foot counts as unseen here: what is left to find
    on it is behind a secret door."""
    party, nb = _seeker(0, (0, 0, 0, 0), gems=0)
    nb["dcleared"] = [[15, 0], [15, 1]]
    party.members[0].gold = 1000
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.BUY_GEMS
    party.members[0].gems = 2
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.GET_MARK_KINGS
    party.members[0].gems = 0
    dk.learn_spot(nb, 15, 11, 3, 1, DungeonTile.MARK_KINGS)
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.GET_MARK_KINGS  # knows the way


def test_a_search_that_found_nothing_rests_before_the_next():
    party, nb = _seeker(0, (0, 0, 0, 0))
    nb["search_rest"] = {"15": party.moves + 10}
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) != Goal.GET_MARK_KINGS
    party.moves += 10
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.GET_MARK_KINGS


@pytest.mark.parametrize("discovery_on", [False, True])
def test_a_raid_goes_on_while_the_whirlpool_is_unknown(am, monkeypatch, discovery_on):  # noqa: F811
    """Seed 53562: the raid ended for an Ambrosia trip the party had not
    heard how to make, and outside it wanted gold: in and out for 883,000
    steps."""
    import pygame

    from py_exodus.autoplay import dungeon_raid

    monkeypatch.setattr(dungeon_raid, "ambrosia_trip_due", lambda _p: True)
    party, nb = _seeker(18, (1, 1, 1, 1))
    party.discovery_active = discovery_on
    nb["dexhausted"] = {"18": 7}
    sm, ds = _dungeon(am, party, 18, (1, 1, 0))
    for z in range(8):
        dk.record_sight(nb, 18, z, {(x, y) for x in range(16) for y in range(16)})
    ds.state.torchtime = 255
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = discovery_on
    ctrl._eval_goal = lambda *_a: Goal.GRIND_AND_LEVEL
    assert (ctrl.step(sm) == pygame.K_k) is not discovery_on


# --- a rod tells nothing until it is touched (user 2026-12-15) ---------------


def _at_rod(am, marks, facts):  # noqa: F811
    """At the Mark of the Snake's rod, never touched; every member ``marks``."""
    party, nb = _seeker(SNAKE, marks)
    nb["facts"] = facts
    sm, ds = _dungeon(am, party, SNAKE, ROD)
    ds.state.torchtime = 255
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: Goal.CLEAR_DUNGEON
    hp = [m.hp for m in party.members]
    for _ in range(12):
        ctrl.step(sm)
        ds.state.torchtime = 255
        if (ds.state.x, ds.state.y, ds.state.z) != ROD:
            break
    burnt = sum(a > b.hp for a, b in zip(hp, party.members))
    return dk.spot_learned(nb, SNAKE, *ROD), burnt


def test_an_unknown_rod_is_touched_by_one_to_find_out(am):  # noqa: F811
    """They lack the Mark of Kings; this rod gives the Snake, which all have."""
    assert _at_rod(am, (0, 1, 1, 1), ["marks_dungeons"]) == ("MARK_SNAKE", 1)


def test_with_all_four_marks_the_rods_are_left_alone(am):  # noqa: F811
    assert _at_rod(am, (1, 1, 1, 1), ["marks_dungeons", "mark_names"]) == (None, 0)


def test_not_knowing_there_are_only_four_one_still_tries_it(am):  # noqa: F811
    assert _at_rod(am, (1, 1, 1, 1), ["marks_dungeons"]) == ("MARK_SNAKE", 1)


def test_a_search_buys_its_torches_first():
    """Seeds 98478, 26997, 43290, 10368: out of torches, the search for the
    Lord of Time went in and out of his dungeon for good."""
    party, nb = _seeker(0, (0, 0, 0, 0))
    party.members[0].gold = 1000
    for m in party.members:
        m.torches = 0
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.BUY_TORCHES
    for m in party.members:
        m.gold = m.mp = 0
    assert discovery.gate(party, Goal.GET_MARK_KINGS, 0) == Goal.GRIND_AND_LEVEL


def test_a_dungeon_left_at_its_door_is_left_alone(am):  # noqa: F811
    """Whatever the reason (here no light): not straight back in."""
    party, nb = _seeker(20, (1, 1, 1, 1))
    for m in party.members:
        m.torches = m.mp = 0
    nb["peered"] = [[20, z] for z in range(8)]
    sm, ds = _dungeon(am, party, 20, (1, 1, 0))
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: Goal.SEEK_TIME_LORD
    ctrl.step(sm)
    assert (ds.state.x, ds.state.y, ds.state.z) == (1, 1, 0)
    party.map_id = 0  # and out
    ctrl._disc_door(SimpleNamespace(), party)
    assert dk.door_resting(party, nb, 20)
    for m in party.members:
        m.torches = 20
    nb["facts"].append("time_lord")
    assert discovery._search(party, nb, Goal.SEEK_TIME_LORD, 20, 7, ("TIME_LORD",)) != Goal.SEEK_TIME_LORD
    assert dk.clear_target(party, nb) != 20
    party.moves += 301
    assert not dk.door_resting(party, nb, 20)


def test_an_errand_for_elsewhere_does_not_end_a_visit():
    party, nb = _seeker(18, (1, 1, 1, 1))
    assert discovery.gate(party, Goal.CONQUER_EXODUS, 18) == Goal.CLEAR_DUNGEON
    assert discovery.gate(party, Goal.CONQUER_EXODUS, 20) == Goal.SEEK_TIME_LORD


def test_a_search_goes_down_past_levels_cleared_on_foot(am):  # noqa: F811
    """Seed 40: all eight levels cleared on foot, the Lord of Time not met."""
    party, nb = _seeker(20, (1, 1, 1, 1))
    nb["dexhausted"] = {"20": 7}
    nb["dcleared"] = [[20, z] for z in range(8)]
    nb["dseen"] = {"20": "ff" * dk._MAP_BYTES}
    nb["peered"] = [[20, 0]]
    sm, ds = _dungeon(am, party, 20, (1, 1, 0))
    ds.state.torchtime = 255
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: Goal.SEEK_TIME_LORD
    for _ in range(300):
        ctrl.step(sm)
        if ds.state.z == 1:
            break
    assert ds.state.z == 1


def test_a_dungeon_with_no_chest_they_know_the_way_to_is_not_raided(am):  # noqa: F811
    """Seeds 12 and 40: they knew the Mines' shaft and no chest. The raid
    left at the door and the grind sent it back in, 850,000 steps."""
    from py_exodus.autoplay.dungeon_raid import TIER_LATE

    party, nb = _seeker(16, (1, 1, 1, 1), gems=0)
    nb["dexhausted"] = {"16": 7}
    raids = lambda: dk.raids_allowed(party, 16, TIER_LATE.max_z)  # noqa: E731
    assert raids()
    sm, ds = _dungeon(am, party, 16, (1, 1, 0))
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._eval_goal = lambda *_a: Goal.GRIND_AND_LEVEL
    ctrl.step(sm)
    assert not raids()
    nb["dseen"]["16"] = "ff" * dk._MAP_BYTES  # they learn more of it: worth another look
    assert raids()
