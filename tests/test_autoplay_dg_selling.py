"""Spare gear sold at Death Gulch on a visit made anyway (user 2026-12-01:
"sell spare gear at Death Gulch (walk the merchant row safely)").

The weapon and armour merchants (16, 9) and (16, 54) are hostile (0xC0) and
walk the floor row behind their counters; the stands across the sign row,
(16, 11) and (16, 52), are out of their reach. The walk there never bribes,
unlocks or passes anyone; with no open way the sale is off for the visit.
"""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay import controller as controller_mod
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.nav import find_2d_step
from py_exodus.autoplay.planner import Goal
from py_exodus.constants import ArmorType, Profession, Transport, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world import portal_entry

DG = 10
WEP_STAND, ARM_STAND = (16, 11), (16, 52)


@pytest.fixture(scope="module")
def assets():
    pygame.init()
    pygame.font.init()
    return batch._assets()


def _party():
    """Exotic-armed, no raid wanted (the raid's own tests cover that)."""
    p = batch.build_party()
    for m in p.members:
        for wt in list(m.weapons):
            m.weapons[wt] = 0
        for at in list(m.armors):
            m.armors[at] = 0
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        m.cards, m.marks = [1, 1, 1, 1], [1, 1, 1, 1]
        m.food, m.gold, m.hp, m.keys = 300, 0, m.max_hp, 3
    return p


def _fighter(p):
    return next(m for m in p.members if m.profession == Profession.FIGHTER)


def _in_death_gulch(assets, monkeypatch, party, at=None):
    monkeypatch.setattr(controller_mod, "evaluate_goal", lambda *a, **k: Goal.GRIND_AND_LEVEL)
    monkeypatch.setattr(controller_mod, "raid_gold_target", lambda *a, **k: 0)  # no raid
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    party.x, party.y = 56, 31
    assert portal_entry.enter_portal(sm.current_screen, 56, 31)
    sm.update(batch.FRAME_DT)
    town = sm.current_screen
    assert town.game_map.id == DG
    # The townsfolk stand still (reproducible); the merchants keep their
    # hostile walk, so their reach stays real.
    for n in town.game_map.npcs:
        if n.movement == "WANDER":
            n.movement = "FIXED"
    if at is not None:
        town.avatar_x, town.avatar_y = at
    return sm, town


def _danger(town):
    pen, roam = AutoPlayController._town_danger_parts(town.game_map, DG)
    return pen | roam


def test_the_stands_are_out_of_the_merchants_reach(assets, monkeypatch):
    sm, town = _in_death_gulch(assets, monkeypatch, _party())
    gm, danger = town.game_map, _danger(town)
    assert WEP_STAND not in danger and ARM_STAND not in danger
    assert gm.get_tile(16, 10).rule == "signs" and gm.get_tile(16, 53).rule == "signs"
    # Where they start: the turn that ends Enter has already moved them.
    merchants = {(n.start_x, n.start_y) for n in gm.npcs if n.tile_name == "merchant"}
    assert {(16, 9), (16, 54)} <= merchants


def test_leaving_death_gulch_sells_spare_gear_without_a_fight(assets, monkeypatch):
    party = _party()
    f = _fighter(party)
    f.weapons[WeaponType.SWORD] = 2   # weapon shop, (16, 11)
    f.armors[ArmorType.PLATE] = 1     # armour shop, (16, 52)
    sm, town = _in_death_gulch(assets, monkeypatch, party)
    guards = sum(1 for n in town.game_map.npcs if n.tile_name == "guard")
    keys = sum(m.keys for m in party.members)
    danger = _danger(town)
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    for _ in range(600):
        ctrl.step(sm)
        sm.update(0.05)
        assert sm.current_screen is town, "left or fought before selling"
        assert (town.avatar_x, town.avatar_y) not in danger
        if f.weapons[WeaponType.SWORD] == 0 and f.armors[ArmorType.PLATE] == 0:
            break
    assert f.weapons[WeaponType.SWORD] == 0 and f.armors[ArmorType.PLATE] == 0
    assert f.gold == 2 * 200 + 2500
    assert f.weapon == WeaponType.EXOTIC and f.armor == ArmorType.EXOTIC
    # Nobody bribed, no door opened.
    assert sum(1 for n in town.game_map.npcs if n.tile_name == "guard") == guards
    assert sum(m.keys for m in party.members) == keys


def test_nothing_to_sell_leaves_as_before(assets, monkeypatch):
    party = _party()
    sm, town = _in_death_gulch(assets, monkeypatch, party, at=(16, 30))
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._sell_spare_gear(sm, town, town.game_map, party, DG, 16, 30, set()) is None


def test_blocked_row_is_skipped_for_the_visit(assets, monkeypatch):
    """With every open way to both shops shut by people (the courtyard
    corridor north, the armour corridor south) the party neither bribes nor
    fights nor waits: the sale is off for the visit and it walks out."""
    party = _party()
    f = _fighter(party)
    f.weapons[WeaponType.SWORD] = 1
    f.armors[ArmorType.PLATE] = 1
    sm, town = _in_death_gulch(assets, monkeypatch, party, at=(16, 30))
    gm = town.game_map
    guard = next(n for n in gm.npcs if n.tile_name == "guard")
    import copy

    for x in (15, 16, 17):
        for y in (25, 45):
            g = copy.copy(guard)
            g.x, g.y = x, y
            gm.npcs.append(g)
    npc_tiles = {(n.x, n.y) for n in gm.npcs} | _danger(town)
    for stand in (WEP_STAND, ARM_STAND):
        assert find_2d_step(gm, (16, 30), stand, Transport.FOOT, party=party,
                            avoid_tiles=npc_tiles, prefer_paths=True) is None
    guards = sum(1 for n in gm.npcs if n.tile_name == "guard")
    gold = party.gold
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    for _ in range(300):
        ctrl.step(sm)
        sm.update(0.05)
        if sm.current_screen is not town:
            break
        assert not getattr(town, "in_combat", False)
        assert sum(1 for n in gm.npcs if n.tile_name == "guard") == guards
    assert sm.current_screen is not town, "stalled in Death Gulch"
    assert isinstance(sm.current_screen, OverworldScreen), "a fight started"
    assert party.gold == gold
    assert f.weapons[WeaponType.SWORD] == 1 and f.armors[ArmorType.PLATE] == 1
    assert ctrl._sell_talks == controller_mod._SELL_TALKS_PER_VISIT


def test_a_locked_door_is_never_opened_to_sell(assets, monkeypatch):
    """East of (33, 32), the door still locked: no key spent, no sale."""
    party = _party()
    _fighter(party).weapons[WeaponType.SWORD] = 1
    sm, town = _in_death_gulch(assets, monkeypatch, party, at=(37, 32))
    gm = town.game_map
    assert gm.get_tile(33, 32).name == "locked_door"
    npc_tiles = {(n.x, n.y) for n in gm.npcs} | _danger(town)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._sell_spare_gear(sm, town, gm, party, DG, 37, 32, npc_tiles) is None
    assert gm.get_tile(33, 32).name == "locked_door"
    assert ctrl._sell_talks == controller_mod._SELL_TALKS_PER_VISIT


def test_spare_gear_is_no_reason_to_go_to_death_gulch(assets):
    """Never a trip to sell: the Death Gulch decision ignores spare gear."""
    party = _party()
    ctrl = AutoPlayController(enabled=True)
    living = [m for m in party.members if not m.is_dead()]
    before = ctrl._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL)
    _fighter(party).weapons[WeaponType.SWORD] = 3
    _fighter(party).armors[ArmorType.PLATE] = 2
    assert ctrl._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL) == before
    for m in party.members:
        m.gold = 0
    party.members[0].gold = 1000
    before = ctrl._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL)
    for m in party.members:
        m.weapons[WeaponType.SWORD] = 0
    assert ctrl._wants_death_gulch(party, living, 0, Goal.GRIND_AND_LEVEL) == before


@pytest.mark.parametrize("goal", [Goal.GRIND_AND_LEVEL, Goal.BUY_FOOD])
def test_no_sale_while_the_raid_runs_or_on_the_food_run(assets, monkeypatch, goal):
    """A raid turn with no step from here falls through to the town's
    leaving errands: the sale's walk and the raid's took turns (smoke
    2026-12-01, ~1,000 extra steps a game). The sale waits for the raid to
    end, and the stranded party's food run never sells."""
    party = _party()
    for m in party.members:  # a raiding party (test_autoplay_death_gulch)
        m.max_hp = m.hp = 1500
        m.gold, m.keys, m.dex, m.mp = 500, 9, 80, 50
    _fighter(party).weapons[WeaponType.SWORD] = 2
    sm, town = _in_death_gulch(assets, monkeypatch, party, at=(16, 30))
    gm = town.game_map
    grass = gm.get_tile(16, 30)
    for y in range(gm.height):  # every chest looted: the raid has no step
        for x in range(gm.width):
            if gm.get_tile(x, y).name == "chest":
                gm.set_tile(x, y, grass)
    monkeypatch.setattr(controller_mod, "evaluate_goal", lambda *a, **k: goal)
    monkeypatch.setattr(controller_mod, "raid_gold_target", lambda *a, **k: 10**6)
    monkeypatch.setattr(controller_mod, "gold_has_a_use", lambda *a, **k: True)
    calls = []
    real = AutoPlayController._sell_spare_gear
    monkeypatch.setattr(
        AutoPlayController, "_sell_spare_gear",
        lambda self, *a, **k: calls.append(1) or real(self, *a, **k),
    )
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    for _ in range(40):
        ctrl.step(sm)
        sm.update(0.05)
        if sm.current_screen is not town:
            break
    assert calls == []
    assert _fighter(party).weapons[WeaponType.SWORD] == 2
