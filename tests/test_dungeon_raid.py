"""Tests for tiered dungeon-raid mode (py_exodus.autoplay.dungeon_raid)."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.autoplay.batch import build_party
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.dungeon_raid import (
    DARDIN_MAP_ID,
    MINES_MAP_ID,
    RAID_ABORT_FOOD,
    RAID_GOLD_CEILING,
    RAID_HAZARD_TILES,
    TIER_LATE,
    TIER_MID,
    TIER_SHALLOW,
    find_raid_step,
    find_safe_raid_tiles,
    select_raid_tier,
    step_dungeon_raid,
    wants_dungeon_raid,
)
from py_exodus.autoplay.planner import AMBROSIA_RETURN_KEYS, Goal, evaluate_goal
from py_exodus.constants import ArmorType, Direction, Status, WeaponType
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonMap, DungeonTile


def _equip_exotics(party, *, level: int = 6, gold: int = 1000, food: int = 150, torches: int = 15):
    for i, m in enumerate(party.members):
        m.level = level
        m.max_hp = level * 100 + 50
        m.hp = m.max_hp
        m.marks[0] = 1
        m.weapon = WeaponType.EXOTIC
        m.weapons[WeaponType.EXOTIC] = 1
        m.armor = ArmorType.EXOTIC
        m.armors[ArmorType.EXOTIC] = 1
        m.food = food
        m.gold = gold // 4 if i < 3 else gold - 3 * (gold // 4)
        m.torches = torches if i == 0 else 0
    return party


# --- tier selection ------------------------------------------------------------


def test_select_raid_tier_requires_kings_exotics_and_living():
    party = build_party()
    assert select_raid_tier(party) is None  # no Mark of Kings or Exotics

    _equip_exotics(party, level=6)
    assert select_raid_tier(party) == TIER_SHALLOW

    party.members[0].status = Status.DEAD
    assert select_raid_tier(party) is None


def test_select_raid_tier_progression():
    # Pre-first-Ambrosia (L6, no ALCORT): shallow Dardin z<=2
    party = _equip_exotics(build_party(), level=6, gold=1000)
    assert select_raid_tier(party) == TIER_SHALLOW

    # Mid-game (L9, ALCORT ready, still needs gold for Ambrosia): Dardin z<=6
    party = _equip_exotics(build_party(), level=9, gold=1000)
    party.members[2].wisdom = 50  # Cleric max_mp = 50 >= 35 (ALCORT)
    assert select_raid_tier(party) == TIER_MID

    # Late-game (L15, all cards + stats maxed, levelling to 25): Mines z<=7
    party = _equip_exotics(build_party(), level=15, gold=2000)
    for m in party.members:
        m.cards = [1, 1, 1, 1]
        m.marks = [1, 1, 1, 1]
        m.strength = m.race.max_str
        m.dexterity = m.race.max_dex
        m.intelligence = m.race.max_int
        m.wisdom = m.race.max_wis
    assert select_raid_tier(party) == TIER_LATE

    # Late-game (L15) still needing lots of gold for stats: Dardin z<=6
    party = _equip_exotics(build_party(), level=15, gold=500)
    party.members[2].wisdom = 50
    for m in party.members:
        m.cards = [1, 1, 1, 1]
        m.marks = [1, 1, 1, 1]
    assert select_raid_tier(party) == TIER_MID


# --- hazard-avoiding BFS -------------------------------------------------------


def _blank_dmap(map_id: int, w: int = 5, h: int = 5, levels: int = 2, fill: DungeonTile = DungeonTile.WALL) -> DungeonMap:
    tiles = [[[fill for _ in range(w)] for _ in range(h)] for _ in range(levels)]
    return DungeonMap(id=map_id, name="Test", width=w, height=h, levels=levels, tiles=tiles)


def test_find_safe_raid_tiles_avoids_all_hazards():
    dmap = _blank_dmap(15, 5, 5, 2, DungeonTile.WALL)
    dmap.set_tile(1, 1, 0, DungeonTile.NOTHING)
    dmap.set_tile(2, 1, 0, DungeonTile.NOTHING)
    dmap.set_tile(3, 1, 0, DungeonTile.CHEST)
    dmap.set_tile(1, 2, 0, DungeonTile.PIT_TRAP)
    dmap.set_tile(1, 3, 0, DungeonTile.CHEST)
    # Ladder down at (2,1,0) to z=1 chest at (2,2,1)
    dmap.set_tile(2, 1, 0, DungeonTile.LADDER_DOWN)
    dmap.set_tile(2, 1, 1, DungeonTile.LADDER_UP)
    dmap.set_tile(2, 2, 1, DungeonTile.CHEST)

    chests_z0 = find_safe_raid_tiles(dmap, (1, 1, 0), {DungeonTile.CHEST}, max_z=0)
    assert chests_z0 == {(3, 1, 0)}  # (1,3,0) blocked by PIT_TRAP, z=1 excluded by max_z

    chests_z1 = find_safe_raid_tiles(dmap, (1, 1, 0), {DungeonTile.CHEST}, max_z=1)
    assert chests_z1 == {(3, 1, 0), (2, 2, 1)}

    # Verify every hazard type blocks routing
    for hazard in RAID_HAZARD_TILES:
        dmap.set_tile(2, 1, 0, hazard)
        assert find_safe_raid_tiles(dmap, (1, 1, 0), {DungeonTile.CHEST}, max_z=1) == set()
        assert find_raid_step(dmap, 1, 1, 0, Direction.EAST, {(3, 1, 0)}, max_z=1) is None


def test_real_dardin_and_mines_safe_chests(asset_mgr):
    dardin = load_map(DARDIN_MAP_ID, asset_mgr)
    mines = load_map(MINES_MAP_ID, asset_mgr)
    assert len(find_safe_raid_tiles(dardin, (1, 1, 0), {DungeonTile.CHEST}, max_z=2)) == 22
    assert len(find_safe_raid_tiles(dardin, (1, 1, 0), {DungeonTile.CHEST}, max_z=6)) == 88
    assert len(find_safe_raid_tiles(mines, (1, 1, 0), {DungeonTile.CHEST}, max_z=7)) == 24


# --- planner & controller integration ------------------------------------------


def test_planner_dungeon_mode_skips_dg_keys_and_buys_raid_torches():
    # Post-cards, post-marks, needs stats, 0 keys, 0 torches, 2000 gold
    party = _equip_exotics(build_party(), level=12, gold=2000, food=160, torches=0)
    party.members[2].wisdom = 50
    for m in party.members:
        m.cards = [1, 1, 1, 1]
        m.marks = [1, 1, 1, 1]
        m.keys = 0

    # Default Death Gulch mode wants BUY_KEYS (for Death Gulch / bulk keys)
    assert evaluate_goal(party, map_id=0) == Goal.BUY_KEYS

    # Dungeon mode with enough Ambrosia keys (8) but 0 torches wants BUY_TORCHES
    party.members[0].keys = AMBROSIA_RETURN_KEYS
    assert evaluate_goal(party, map_id=0, raid_strategy="dungeon") == Goal.BUY_TORCHES
    # Default Death Gulch mode STILL wants bulk keys up to 20 (since 8 < KEY_RESTOCK=10)
    assert evaluate_goal(party, map_id=0, raid_strategy="death-gulch") == Goal.BUY_KEYS

    # Once torches are stocked, dungeon mode enters GRIND_AND_LEVEL (which raids dungeons)
    party.members[0].torches = 20
    assert evaluate_goal(party, map_id=0, raid_strategy="dungeon") == Goal.GRIND_AND_LEVEL


def test_controller_wants_death_gulch_disabled_in_dungeon_mode():
    party = _equip_exotics(build_party(), level=12, gold=2000, food=160, torches=20)
    for m in party.members:
        m.marks = [1, 1, 1, 1]
        m.keys = 2

    ctrl_dg = AutoPlayController(enabled=True, raid_strategy="death-gulch")
    ctrl_dn = AutoPlayController(enabled=True, raid_strategy="dungeon")
    living = [m for m in party.members if not m.is_dead()]

    assert ctrl_dg._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL) is True
    assert ctrl_dn._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL) is False
    assert wants_dungeon_raid(party, living, 0, Goal.GRIND_AND_LEVEL) is not None


def test_wants_dungeon_raid_respects_cooldown_and_health():
    party = _equip_exotics(build_party(), level=10, gold=1000, food=150, torches=20)
    living = list(party.members)
    assert wants_dungeon_raid(party, living, 0, Goal.GRIND_AND_LEVEL, ow_turn=10, cooldown_until=50) is None
    assert wants_dungeon_raid(party, living, 0, Goal.GRIND_AND_LEVEL, ow_turn=50, cooldown_until=50) is not None

    party.members[0].hp = 100  # badly hurt -> rest first
    assert wants_dungeon_raid(party, living, 0, Goal.GRIND_AND_LEVEL) is None


def test_step_dungeon_raid_exits_on_low_food_or_gold_ceiling(pygame_setup, monkeypatch):
    from py_exodus.autoplay import dungeon_raid

    # No Ambrosia trip is due (that ends a raid whatever the levels).
    monkeypatch.setattr(dungeon_raid, "ambrosia_trip_due", lambda party: False)
    dmap = _blank_dmap(DARDIN_MAP_ID, 5, 5, 2, DungeonTile.NOTHING)
    dmap.set_tile(1, 1, 0, DungeonTile.LADDER_UP)
    dmap.set_tile(3, 1, 0, DungeonTile.CHEST)

    party = _equip_exotics(build_party(), level=6, gold=1000, food=150, torches=10)
    state = SimpleNamespace(x=1, y=1, z=0, dir=Direction.EAST, is_torch_on=True, dmap=dmap)
    screen = SimpleNamespace(party=party, state=state, dungeon_map=dmap, map_id=DARDIN_MAP_ID)
    sm = SimpleNamespace(handle_event=lambda e: None, current_screen=screen)

    ctrl = AutoPlayController(enabled=True, raid_strategy="dungeon")
    # Normal state: steps east toward chest at (3,1,0)
    key = step_dungeon_raid(ctrl, sm, screen, dmap, party, DungeonTile.LADDER_UP)
    assert key == pygame.K_UP

    # Low food: climbs out at (1,1,0) with K
    party.members[0].food = RAID_ABORT_FOOD - 1
    key = step_dungeon_raid(ctrl, sm, screen, dmap, party, DungeonTile.LADDER_UP)
    assert key == pygame.K_k
    assert ctrl._raid_cooldown_until > 0

    # Gold ceiling with a member still under level 25: the raid goes on
    # for the fights (leaving sent the party straight back in, for good).
    party.members[0].food = 150
    for m in party.members:
        m.gold = RAID_GOLD_CEILING // 4
    assert party.gold >= RAID_GOLD_CEILING
    key = step_dungeon_raid(ctrl, sm, screen, dmap, party, DungeonTile.LADDER_UP)
    assert key == pygame.K_UP

    # Gold ceiling with everyone at 25: climbs out at (1,1,0) with K
    for m in party.members:
        m.level = 25
    key = step_dungeon_raid(ctrl, sm, screen, dmap, party, DungeonTile.LADDER_UP)
    assert key == pygame.K_k


def test_the_kings_trip_stocks_torches_for_the_raid_it_turns_into():
    """User ruling 2026-12-08: in dungeon raid mode the Mark of Kings trip
    stays to raid Dardin's first levels, so it carries the shallow raid's
    torches, not only the Mark trip's."""
    from py_exodus.autoplay import planner

    assert planner.TORCHES_KINGS_RAID == TIER_SHALLOW.torch_stock > planner.TORCHES_KINGS_TRIP
    party = _equip_exotics(build_party(), level=5, gold=2000, food=300, torches=0)  # nothing to outfit
    for m in party.members:
        m.marks[0] = 0
        m.exp = 450
    party.members[0].torches = planner.TORCHES_KINGS_TRIP  # 8: enough for the Mark alone
    assert evaluate_goal(party, 0, raid_strategy="death-gulch") == Goal.GET_MARK_KINGS
    assert evaluate_goal(party, 0, raid_strategy="dungeon") == Goal.BUY_TORCHES
    party.members[0].torches = planner.TORCHES_KINGS_RAID
    assert evaluate_goal(party, 0, raid_strategy="dungeon") == Goal.GET_MARK_KINGS
