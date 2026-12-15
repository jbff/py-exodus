"""Dropped-chest pursuit gives up a chest it gets no closer to, for a while.

Batch 53305dc seeds 85, 40, 89: on foot with a pirate ship 4-6 tiles off,
the chest move stepped toward a dropped chest and the lane escape (or the
chest move's own re-route) stepped back, 400-2,400 steps between two tiles;
seed 40 ended in a wipe. Chests never expire, so the give-up is temporary.
"""
from __future__ import annotations

import pytest

from py_exodus.autoplay import controller as controller_mod
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal
from py_exodus.constants import Profession
from tests.test_autoplay import _make_party
from tests.test_autoplay_trip import _overworld, asset_mgr, pygame_setup  # noqa: F401

STALL = controller_mod._CHEST_STALL_MOVES
SHUN = controller_mod._CHEST_SHUN_MOVES
CHEST = (44, 17)  # three steps north of (44, 20)


@pytest.fixture(autouse=True)
def _temp_saves(monkeypatch, tmp_path):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _setup(asset_mgr, moves=1000):
    party = _make_party(level=10, x=44, y=20)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25  # APPAR UNEM: chests are safe
    party.dynamic_objects = [{"tile": "chest", "x": CHEST[0], "y": CHEST[1]}]
    party.objects_map_id = 0
    party.moves = moves
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    ctrl._emit_key = lambda _sm, key, **_kw: 0
    called: list[set] = []
    ctrl._move_toward = lambda _sm, _g, _p, _pos, goals: called.append(set(goals)) or 0
    return party, sm, ow, ctrl, called


def _chases(party, sm, ow, ctrl, called) -> bool:
    """One overworld turn at the party's tile; True when it went for CHEST."""
    called.clear()
    ctrl._step_overworld(sm, ow, party, party.x, party.y, Goal.GRIND_AND_LEVEL)
    return any(CHEST in g for g in called)


def test_a_chest_the_party_gets_no_closer_to_is_given_up(pygame_setup, asset_mgr):
    """Seed 85: (18, 14)/(19, 14) for ~2,400 steps. Pinned at one distance,
    the chest is pursued for _CHEST_STALL_MOVES moves, then dropped and not
    picked again straight away."""
    party, sm, ow, ctrl, called = _setup(asset_mgr)
    start = party.moves
    for i in range(STALL):
        party.moves = start + i
        assert _chases(party, sm, ow, ctrl, called), i
    party.moves = start + STALL
    assert not _chases(party, sm, ow, ctrl, called)
    assert ctrl._chest_target is None
    for i in range(1, 30):
        party.moves = start + STALL + i
        assert not _chases(party, sm, ow, ctrl, called), i


def test_a_given_up_chest_is_fetched_again_after_the_cooldown(pygame_setup, asset_mgr):
    """Chests never expire (user rule): the give-up lasts _CHEST_SHUN_MOVES."""
    party, sm, ow, ctrl, called = _setup(asset_mgr)
    start = party.moves
    for i in range(STALL + 1):
        party.moves = start + i
        _chases(party, sm, ow, ctrl, called)
    given_up = start + STALL
    party.moves = given_up + SHUN - 1
    assert not _chases(party, sm, ow, ctrl, called)
    party.moves = given_up + SHUN
    assert _chases(party, sm, ow, ctrl, called)
    assert ctrl._chest_target == CHEST


def test_a_chest_walk_that_makes_progress_is_never_given_up(pygame_setup, asset_mgr):
    """A plain pickup: every move shortens the walk, the chest is fetched."""
    party, sm, ow, ctrl, called = _setup(asset_mgr)
    for y in (20, 19, 18):
        party.y = y
        party.moves += 1
        assert _chases(party, sm, ow, ctrl, called), y

    # A long walk that improves only now and then (a detour, a fight on the
    # way) is never cut short while it keeps getting closer.
    ctrl = AutoPlayController(enabled=True)
    now, dist = 5000, 60
    for _ in range(40):
        for _ in range(STALL - 1):
            assert not ctrl._chest_stalled(0, (10, 10), dist + 1, now)
            now += 1
        dist -= 1
        assert not ctrl._chest_stalled(0, (10, 10), dist, now)
        now += 1


def test_a_long_gap_between_chest_moves_starts_the_count_afresh():
    """Away on other business (a fight, a trip) is not time spent stalled."""
    ctrl = AutoPlayController(enabled=True)
    for now in range(100, 100 + STALL - 1):
        assert not ctrl._chest_stalled(0, (10, 10), 5, now)
    back = 100 + STALL - 2 + controller_mod._CHEST_GAP_MOVES + 1
    for now in range(back, back + STALL):
        assert not ctrl._chest_stalled(0, (10, 10), 5, now), now
    assert ctrl._chest_stalled(0, (10, 10), 5, back + STALL)


def test_two_chests_taking_turns_are_given_up_too():
    """Seed 37098 paced between two chests for 961 steps: each time the
    target changed, the count started over."""
    ctrl = AutoPlayController(enabled=True)
    gave_up = [
        i for i in range(2 * STALL)
        if ctrl._chest_stalled(0, ((56, 50), (56, 51))[i % 2], 1, 1000 + i)
    ]
    assert gave_up and gave_up[0] <= STALL + 1
