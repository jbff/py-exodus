"""A dead mainland: every surface slot held by a monster that can't reach it.

Batch dgbribes-5cf120f seed 51: LairWare never removes a surface monster
and spawns only into a free slot of 32 (SpawnMonster, UltimaMisc.c:
1141-1189). Monsters spawned in the walled-in valley west of Castle British
(its only way in, the moongate at (31, 31)), in the pocket by it, or on the
islands never reach the mainland. From step 75,469 the table held 32 of
them: no fight in 20,000 steps, the Fighter and Cleric stuck at levels 24
and 23, food runs taking the gold from 7,001 to 0, and the party starved.
Six frigates were parked about the coasts the whole time; it never lost a
ship, and Death Gulch was not wanted (the gold had no use left).
"""
from __future__ import annotations

import pytest

from py_exodus.world.whirlpool import Whirlpool
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal
from py_exodus.autoplay.trip import terrain_for
from tests.test_autoplay_trip import _all_cards_party, _overworld

# In the valley west of Castle British; no walk from the mainland reaches it.
VALLEY_ORC = (20, 28)
# Patrol spot on the mainland, north of the valley's mountain wall.
MAINLAND = (17, 24)


def _dead_mainland(asset_mgr, level=25, idle=None):
    # Under Death Gulch's bribe gold: no raid (seed 51's gold had no use).
    party = _all_cards_party(level=level, gold=100)
    party.x, party.y = MAINLAND
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile": "orc", "tile_name": "orc", "x": VALLEY_ORC[0], "y": VALLEY_ORC[1]}]
    ctrl = AutoPlayController(enabled=True)
    ctrl._grind_idle = ctrl._GRIND_IDLE_HUNT if idle is None else idle
    return sm, ow, party, ctrl


def _dest(ctrl, sm, ow, party):
    living = [m for m in party.members if not m.is_dead()]
    return ctrl._destination_for(sm, ow, ow.game_map, party, party.x, party.y, Goal.GRIND_AND_LEVEL, living, 0)


def test_the_valley_is_cut_off_from_the_mainland(pygame_setup, asset_mgr):
    party = _all_cards_party()
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    mainland = ctrl._mainland(ow.game_map, party)
    assert MAINLAND in mainland
    terr = terrain_for(ow.game_map, party, 0)
    assert all(n not in mainland for n in terr.neighbours(*VALLEY_ORC))


def test_a_short_quiet_spell_keeps_the_mainland(pygame_setup, asset_mgr):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr, idle=AutoPlayController._GRIND_IDLE_HUNT - 1)
    dest, _ = _dest(ctrl, sm, ow, party)
    assert dest.label == "mainland"


def test_a_dead_mainland_sends_the_party_after_a_cut_off_monster(pygame_setup, asset_mgr):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr)
    dest, on_arrive = _dest(ctrl, sm, ow, party)
    assert dest.label == "monster_hunt" and dest.moving
    terr = terrain_for(ow.game_map, party, 0)
    assert dest.tiles == {n for n in terr.neighbours(*VALLEY_ORC) if n in terr.foot}
    # A trip gets there (the moongate into the valley, or a ship).
    plan = ctrl._replan(ow.game_map, party, ow, 0, (party.x, party.y), party.transport, dest)
    assert plan is not None and plan.legs


def test_sea_monsters_and_whirlpools_are_no_hunt(pygame_setup, asset_mgr):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr)
    ow.creatures = [
        {"tile": "squid", "tile_name": "squid", "x": 30, "y": 46},
    ]
    ow.whirlpool = Whirlpool(30, 47)
    dest, _ = _dest(ctrl, sm, ow, party)
    assert dest.label == "mainland"


def test_a_weak_party_never_hunts(pygame_setup, asset_mgr):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr, level=AutoPlayController._HUNT_MIN_LEVEL - 1)
    dest, _ = _dest(ctrl, sm, ow, party)
    assert dest.label != "monster_hunt"


def test_no_trip_means_a_pause_before_the_next_try(pygame_setup, asset_mgr):
    """Hunting with no trip to any monster: the grind patrols as before, and
    the planner isn't asked again for _HUNT_RETRY_TURNS turns."""
    sm, ow, party, ctrl = _dead_mainland(asset_mgr)
    ctrl._replan = lambda *a, **k: None
    ctrl._step_overworld(sm, ow, party, party.x, party.y, Goal.GRIND_AND_LEVEL)
    assert ctrl._hunt_retry_at > ctrl._ow_turn
    dest, _ = _dest(ctrl, sm, ow, party)
    assert dest.label == "mainland"


def test_a_land_fight_ends_the_hunt(pygame_setup, asset_mgr):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr)

    class _Arena:
        ship_battle = True
        is_finished = True
        is_victory = True

    class _Fight:
        arena = _Arena()

    ctrl._step_combat(sm, _Fight())
    assert ctrl._grind_idle == ctrl._GRIND_IDLE_HUNT  # a fight at sea goes on
    _Arena.ship_battle = False
    ctrl._step_combat(sm, _Fight())
    assert ctrl._grind_idle == 0


@pytest.mark.parametrize("idle_before", [0, 10])
def test_the_grind_counts_turns_with_nothing_to_chase(pygame_setup, asset_mgr, idle_before):
    sm, ow, party, ctrl = _dead_mainland(asset_mgr, idle=idle_before)
    living = list(party.members)
    ctrl._grind_local(sm, ow, ow.game_map, party, party.x, party.y, living)
    assert ctrl._grind_idle == idle_before + 1
    # A monster on the mainland within reach: chased, the count is reset.
    ow.creatures = [{"tile": "orc", "tile_name": "orc", "x": MAINLAND[0] + 3, "y": MAINLAND[1]}]
    ctrl._grind_local(sm, ow, ow.game_map, party, party.x, party.y, living)
    assert ctrl._grind_idle == 0
