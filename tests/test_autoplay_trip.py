"""Autoplay trip layer (single owner of B/X) and the pirate firing-lane rule."""
from __future__ import annotations

from tests.kit_helpers import readied_party
import ast
import inspect
import random
from pathlib import Path

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import controller as controller_mod
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal, evaluate_goal
from py_exodus.autoplay.threats import (
    compute_threats,
    foot_escape,
    lane_tiles_for,
    party_has_alcort,
    ship_escape,
)
from py_exodus.autoplay.trip import Destination, gate_hops, plan_trip
from py_exodus.constants import ArmorType, Direction, Profession, Transport, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.ui.renderer import can_move_to
from py_exodus.world.loader import load_map
from tests.test_autoplay import _make_party


@pytest.fixture(scope="module")
def pygame_setup():
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield


@pytest.fixture(scope="module")
def asset_mgr():
    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    return am


@pytest.fixture(scope="module")
def sosaria(asset_mgr):
    return load_map(0, asset_mgr)


def _pirate(x, y):
    return {"tile_name": "pirate", "tile": "pirate", "x": x, "y": y}


# ---------------------------------------------------------------------------
# Lane geometry (LairWare moveshoot: row, column or diagonal, 2 or 3 away)
# ---------------------------------------------------------------------------


def test_lane_tiles_are_rows_columns_and_diagonals_at_distance_2_and_3():
    lane = lane_tiles_for(64, 64, (10, 10))
    assert len(lane) == 16
    assert {(12, 10), (13, 10), (10, 7), (12, 12), (13, 13), (7, 13), (8, 8)} <= lane
    assert (11, 10) not in lane and (11, 11) not in lane  # distance 1: the battle
    assert (14, 10) not in lane and (12, 11) not in lane  # off every ray


def test_lane_stops_at_mountains(sosaria):
    """The shot stops at mountains, walls and the void (UltimaMisc.c:1265);
    by the moongate strip a mountain ridge at x=59 shields (58, 44)."""
    lane = lane_tiles_for(64, 64, (60, 44), sosaria)
    assert (58, 44) not in lane and (62, 44) in lane


def test_lane_tiles_wrap_the_map_seam():
    lane = lane_tiles_for(64, 64, (0, 5))
    assert (62, 5) in lane and (61, 5) in lane


def test_squid_reach_only_until_alcort(sosaria):
    party = _make_party(level=5)
    squid = [{"tile_name": "squid", "x": 30, "y": 30}]
    th = compute_threats(sosaria, party, squid)
    assert not party_has_alcort(party)
    assert (31, 30) in th.squid_engage and (32, 30) not in th.squid_engage
    assert (32, 31) in th.squid_coast
    for m in party.members:
        if m.profession == Profession.CLERIC:
            m.max_mp = 35
    th2 = compute_threats(sosaria, party, squid)
    assert th2.squid_engage == set()


# ---------------------------------------------------------------------------
# Escapes
# ---------------------------------------------------------------------------


class _Grid:
    """A tiny open map for escape decisions."""

    width = 64
    height = 64

    @staticmethod
    def get_tile(x, y):
        return "water"  # nothing stops a shot


def test_foot_escape_steps_off_the_line():
    party = _make_party(level=5)
    pirate = (10, 10)
    pos = (13, 10)  # distance 3, same row
    th = compute_threats(_Grid, party, [_pirate(*pirate)])
    assert th.in_lane(pos)
    move = foot_escape(_Grid, party, pos, th, lambda x, y: True, prefer_engage=False)
    assert move.key == "move"
    nxt = (pos[0] + move.direction.dx, pos[1] + move.direction.dy)
    assert not th.in_lane(nxt)


def test_foot_escape_closes_to_melee_when_it_can():
    party = _make_party(level=5)
    th = compute_threats(_Grid, party, [_pirate(10, 10)])
    move = foot_escape(_Grid, party, (12, 10), th, lambda x, y: True, prefer_engage=True)
    assert move.key == "move" and move.direction == Direction.WEST  # to (11, 10), next to the pirate


def test_foot_escape_attacks_an_adjacent_pirate():
    party = _make_party(level=5)
    th = compute_threats(_Grid, party, [_pirate(10, 10)])
    move = foot_escape(_Grid, party, (10, 11), th, lambda x, y: True, prefer_engage=True)
    assert move.key == "attack" and move.direction == Direction.NORTH


def test_foot_escape_walks_inland_from_a_shadowing_pirate(sosaria):
    """Discovery seed 5 (2026-12-11): beside Moon's gate (6, 13) a pirate in
    the water at x=4 followed the party up and down the shore, a row behind,
    and fired after each move. Judged by the pirate's present place, north
    and south looked safe and east (still in its row) did not, so the party
    stepped (6, 11) <-> (6, 10) until it wiped. Judged by where the chase
    step takes the pirate, inland is the way out."""
    from py_exodus.autoplay.threats import pirate_chase_step

    party = _make_party(level=4)
    can_enter = lambda x, y: can_move_to(sosaria, x, y, Transport.FOOT, party=party)
    pos, pirate = (6, 11), (4, 11)
    th = compute_threats(sosaria, party, [_pirate(*pirate)])
    assert th.in_lane(pos)
    # The old choice, north to (6, 10), only brings the pirate up to (4, 10).
    assert pirate_chase_step(sosaria, pirate, (6, 10)) == (4, 10)
    move = foot_escape(sosaria, party, pos, th, can_enter, prefer_engage=False)
    assert move.key == "move" and move.direction == Direction.EAST
    # One more step east and no water tile in reach has a lane on the party.
    nxt = (8, 11)
    moved = pirate_chase_step(sosaria, (4, 11), nxt)
    assert nxt not in lane_tiles_for(64, 64, moved, sosaria)


def test_ship_escape_sails_out_of_the_lane_any_open_way():
    """LairWare ships have no heading: any direction the wind allows."""
    party = _make_party(level=5, transport=Transport.SHIP)
    party.wind_direction = Direction.EAST  # from the east -> can't sail east (LW naming, Q25)
    th = compute_threats(_Grid, party, [_pirate(10, 10)])
    move = ship_escape(_Grid, party, (13, 10), th, lambda x, y: True, prefer_engage=False)
    assert move.key == "move" and move.direction in (Direction.NORTH, Direction.SOUTH)
    assert not th.unsafe_end(((13 + move.direction.dx), 10 + move.direction.dy))


def test_ship_escape_fires_when_becalmed():
    """A becalmed ship can't sail; LairWare fires any of four directions."""
    party = _make_party(level=5, transport=Transport.SHIP)
    party.wind_direction = None
    th = compute_threats(_Grid, party, [_pirate(10, 10)])
    move = ship_escape(_Grid, party, (13, 10), th, lambda x, y: True, prefer_engage=False)
    assert move.key == "fire" and move.direction == Direction.WEST


def test_ship_escape_fires_along_any_line_when_boxed_in():
    party = _make_party(level=5, transport=Transport.SHIP)
    party.wind_direction = Direction.EAST
    th = compute_threats(_Grid, party, [_pirate(13, 8)])  # due north, 2 tiles
    move = ship_escape(_Grid, party, (13, 10), th, lambda x, y: False, prefer_engage=False)
    assert move.key == "fire" and move.direction == Direction.NORTH


# ---------------------------------------------------------------------------
# Trip planner on the real Sosaria map
# ---------------------------------------------------------------------------


def test_gate_hops_follow_the_moon_phases():
    hops = gate_hops(8)
    assert hops[0] == [1, 2]
    assert hops[1] == [3, 4, 5]
    assert hops[7] == [5, 6]


def test_plan_walks_when_destination_is_on_the_same_land(sosaria):
    party = _make_party(level=5)
    dest = Destination(frozenset({(46, 19)}), Transport.FOOT, "britain")
    plan = plan_trip(sosaria, party, 0, (44, 20), Transport.FOOT, dest, {}, allow_capture=False)
    assert plan is not None
    assert [leg.action for leg in plan.legs] == ["ARRIVE"]
    assert all(m == Transport.FOOT for _, _, m in plan.path)


def test_plan_boards_a_coastal_frigate_to_reach_an_island(sosaria):
    party = _make_party(level=5)
    # (33, 3) is the exotic-weapon island. A frigate waits on the mainland coast.
    terr_dest = Destination(frozenset({(33, 3)}), Transport.FOOT, "dig")
    frigate = (46, 12)  # water next to the mainland's east coast
    assert not can_move_to(sosaria, *frigate, Transport.FOOT)
    assert can_move_to(sosaria, *frigate, Transport.SHIP)
    plan = plan_trip(sosaria, party, 0, (44, 20), Transport.FOOT, terr_dest, {frigate: 0.0}, allow_capture=False)
    assert plan is not None
    actions = [leg.action for leg in plan.legs]
    assert actions == ["B", "X", "ARRIVE"]
    assert plan.legs[0].end == frigate and plan.legs[0].mode == Transport.FOOT
    assert plan.legs[1].mode == Transport.SHIP


def test_plan_captures_a_ship_when_none_is_available(sosaria):
    party = _make_party(level=5)
    dest = Destination(frozenset({(33, 3)}), Transport.FOOT, "dig")
    plan = plan_trip(sosaria, party, 0, (44, 20), Transport.FOOT, dest, {})
    assert plan is not None
    assert plan.legs[0].action == "CAPTURE"
    assert [leg.action for leg in plan.legs][-2:] == ["X", "ARRIVE"]


def test_plan_lands_from_a_ship_for_a_town(sosaria):
    party = _make_party(level=5, transport=Transport.SHIP)
    dest = Destination(frozenset({(46, 19)}), Transport.FOOT, "britain")
    plan = plan_trip(sosaria, party, 0, (47, 12), Transport.SHIP, dest, {}, allow_capture=False)
    assert plan is not None
    assert [leg.action for leg in plan.legs] == ["X", "ARRIVE"]


def test_plan_needs_a_ship_at_a_sea_destination(sosaria):
    party = _make_party(level=5)
    dest = Destination(frozenset({(50, 13)}), Transport.SHIP, "whirlpool", moving=True)
    plan = plan_trip(sosaria, party, 0, (44, 20), Transport.FOOT, dest, {(46, 12): 0.0}, allow_capture=False)
    assert plan is not None
    assert [leg.action for leg in plan.legs] == ["B", "ARRIVE"]
    assert plan.legs[-1].mode == Transport.SHIP


def test_recent_reverse_transition_is_penalised(sosaria):
    """Re-boarding the ship we just left costs extra (no B/X ping-pong)."""
    from py_exodus.autoplay.trip import REVERSE_TRANSITION_PENALTY, Transition

    party = _make_party(level=5)
    dest = Destination(frozenset({(50, 13)}), Transport.SHIP, "whirlpool")
    plain = plan_trip(sosaria, party, 0, (46, 12), Transport.FOOT, dest, {(46, 12): 0.0}, allow_capture=False)
    pen = plan_trip(
        sosaria, party, 0, (46, 12), Transport.FOOT, dest, {(46, 12): 0.0},
        allow_capture=False, last_transition=Transition("X", (46, 12), 10), turn=20,
    )
    assert pen.cost == pytest.approx(plain.cost + REVERSE_TRANSITION_PENALTY)


# ---------------------------------------------------------------------------
# Planner: the goal never depends on the transport mode
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"level": 5, "marks": [1, 0, 0, 0], "gold": 0},
        {"level": 5, "marks": [1, 0, 0, 0], "gold": 0, "food": 100},
        {"level": 6, "marks": [1, 1, 1, 1], "cards": [1, 1, 1, 1], "gold": 0},
        {"level": 5, "marks": [1, 1, 1, 1], "gold": 1500, "weapon": WeaponType.EXOTIC, "armor": ArmorType.EXOTIC},
        {"level": 3, "gold": 500, "food": 500},
    ],
)
def test_goal_is_independent_of_transport(kwargs):
    foot = _make_party(transport=Transport.FOOT, **kwargs)
    ship = _make_party(transport=Transport.SHIP, **kwargs)
    for p in (foot, ship):
        for m in p.members:
            m.keys = 1
    assert evaluate_goal(foot) == evaluate_goal(ship)


def test_capture_ship_is_no_longer_a_goal():
    assert not hasattr(Goal, "CAPTURE_SHIP")
    p = _make_party(level=5, marks=[1, 0, 0, 0], gold=0)
    assert evaluate_goal(p) == Goal.DIG_EXOTICS


# ---------------------------------------------------------------------------
# Single owner: only the trip follower emits B or X
# ---------------------------------------------------------------------------


def _emit_sites(key_attr: str) -> list[str]:
    src = Path(inspect.getsourcefile(controller_mod)).read_text()
    tree = ast.parse(src)
    owners: list[str] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_emit_key"
                and len(node.args) >= 2
                and isinstance(node.args[1], ast.Attribute)
                and node.args[1].attr == key_attr
            ):
                owners.append(fn.name)
    return owners


def test_only_the_trip_follower_boards():
    # A shop's "Buy or Sell?" and its item letter are answers, not boarding.
    sites = [s for s in _emit_sites("K_b") if s not in ("_handle_town_prompt", "_answer_shop")]
    assert sites == ["_trip_drive"]


def test_only_the_trip_follower_leaves_the_ship():
    assert _emit_sites("K_x") == ["_trip_drive"]


# ---------------------------------------------------------------------------
# Controller integration: the lane rule beats everything that spends a turn
# ---------------------------------------------------------------------------


def _overworld(asset_mgr, party):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ow = OverworldScreen(party=party, asset_mgr=asset_mgr, random_encounters=False)
    ow.creatures = []
    sm.set_screen(ow)
    return sm, ow


@pytest.mark.parametrize("food, fawn", [(70, False), (20, True)])
def test_food_run_skips_fawn_while_the_island_holds_food_back(pygame_setup, asset_mgr, food, fawn):
    """Discovery seed 4 (2026-12-11): Fawn's gate (30, 2) is on the Exotic
    island, where the planner holds food back from a party without the
    Exotics and 100 food or more. Sailing for Fawn's grocer turned BUY_FOOD
    off within four tiles of the island and on again away from it, each
    step, until pirates sank the hovering party. Fawn is a food town only
    while the goal would still be BUY_FOOD inside it."""
    party = _make_party(level=3, gold=600, x=45, y=19)
    for m in party.members:
        m.food = food  # 4 x 70 = 280: hungry, yet the island's 100 or more
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    living = [m for m in party.members if not m.is_dead()]
    dest, _enter = ctrl._destination_for(sm, ow, ow.game_map, party, party.x, party.y, Goal.BUY_FOOD, living, 0)
    assert ((30, 2) in dest.tiles) is fawn
    assert (46, 19) in dest.tiles  # Britain's grocer is always one


def test_controller_never_rests_in_a_pirate_lane(pygame_setup, asset_mgr):
    """Hurt party on the coast would rest (SPACE); a pirate lane forces a step instead."""
    party = _make_party(level=5, marks=[1, 0, 0, 0], gold=0, food=500, x=44, y=20)
    for m in party.members:
        m.hp = m.max_hp // 2
        if m.profession == Profession.CLERIC:
            m.max_mp = 20
            m.mp = 0
    sm, ow = _overworld(asset_mgr, party)
    # Find a coastal tile with water two tiles to its east (pirate on water).
    gmap = ow.game_map
    spot = None
    for y in range(5, 60):
        for x in range(5, 60):
            if (
                can_move_to(gmap, x, y, Transport.FOOT)
                and can_move_to(gmap, x + 2, y, Transport.SHIP)
                and can_move_to(gmap, x - 1, y, Transport.FOOT)
            ):
                spot = (x, y)
                break
        if spot:
            break
    assert spot is not None
    party.x, party.y = spot
    ow.creatures = [_pirate(spot[0] + 2, spot[1])]
    ctrl = AutoPlayController(enabled=True)
    key = ctrl.step(sm)
    assert key != pygame.K_SPACE
    if key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
        assert not ctrl._threats.in_lane((party.x, party.y)) or (party.x, party.y) != spot


def test_lane_guard_blocks_a_step_into_a_lane(pygame_setup, asset_mgr):
    party = _make_party(level=5)
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(ow.game_map, party, [_pirate(party.x + 4, party.y)])
    # User rule (2026-11-21): a healthy party may step into the lane only
    # while advancing on the pirate (east, distance 4 -> 3).
    assert ctrl._lane_guard(sm, pygame.K_RIGHT) == pygame.K_RIGHT
    assert ctrl._lane_guard(sm, pygame.K_UP) == pygame.K_UP
    # A badly hurt party refuses, bars the tile and re-plans: no waiting.
    for m in party.members:
        m.hp = max(1, m.max_hp // 5)
    assert ctrl._lane_guard(sm, pygame.K_RIGHT) == pygame.K_SPACE
    assert (party.x + 1, party.y) in ctrl._active_blocks()
    assert ctrl._trip is None


def test_lane_guard_refuses_backing_along_a_lane(pygame_setup, asset_mgr):
    """Moving within a lane away from the pirate (distance 2 -> 3) is not
    advancing: refused, the tile is barred and the trip re-plans."""
    party = _make_party(level=5)
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(ow.game_map, party, [_pirate(party.x + 2, party.y)])
    for m in party.members:  # badly hurt: a healthy party takes the step (user 2026-12-14)
        m.hp = max(1, m.max_hp // 5)
    assert ctrl._lane_guard(sm, pygame.K_LEFT) == pygame.K_SPACE
    assert (party.x - 1, party.y) in ctrl._active_blocks()


def test_a_healthy_party_takes_a_lane_step_the_route_cannot_avoid(pygame_setup, asset_mgr):
    """User 2026-12-14: a healthy party takes a step into a pirate's lane
    and moves on, in either mode; badly hurt, it still refuses."""
    party = _make_party(level=3)
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(ow.game_map, party, [_pirate(party.x + 2, party.y)])
    assert ctrl._lane_guard(sm, pygame.K_LEFT) == pygame.K_LEFT
    for m in party.members:
        m.hp = max(1, m.max_hp // 5)
    assert ctrl._lane_guard(sm, pygame.K_LEFT) == pygame.K_SPACE


def test_dead_member_without_exotics_does_not_pin_dig_exotics():
    """Seed-1 smoke stall: a dead member can't dig, so the goal moves on once
    every LIVING member holds exotic weapon and armor."""
    from py_exodus.constants import Status

    p = _make_party(level=8, marks=[1, 0, 0, 0], gold=0, weapon=WeaponType.EXOTIC, armor=ArmorType.EXOTIC)
    dead = p.members[3]
    dead.status = Status.DEAD
    dead.hp = 0
    dead.weapons.clear()
    dead.armors.clear()
    dead.weapon = WeaponType.NONE
    dead.armor = ArmorType.NONE
    p.x, p.y = 33, 3  # standing on the weapon dig site
    assert evaluate_goal(p) != Goal.DIG_EXOTICS


def test_hand_transfer_never_gives_a_duplicate():
    """Smoke seed 1 looped at the dig site: the Thief's dug exotic was handed to
    the Fighter (who already owned one but had a +2 bow readied), so the Thief
    dug again forever. A member who owns the item never receives another."""
    from py_exodus.autoplay.equipment import hand_offer

    p = _make_party(level=8)
    thief, fighter = p.members[0], p.members[1]
    thief.weapons.clear()
    thief.weapons[WeaponType.EXOTIC] = 1  # dug, unequipped
    thief.weapon = WeaponType.BOW
    fighter.weapons.clear()
    fighter.weapons[WeaponType.EXOTIC] = 1  # owned, unequipped
    fighter.weapon = WeaponType.BOW_P2
    for m in p.members[2:]:
        m.weapons[WeaponType.EXOTIC] = 1
    transfer = hand_offer(p)
    assert transfer is None or transfer[1] != 2


def test_hand_transfer_never_ping_pongs_a_spare():
    """Batch 1c7525f seed 17: on a ship (ranged preferred) a spare Exotic
    went Thief -> Fighter -> Thief every step for 16,500 steps; both kept
    their bows, the party sat still and starved. The hand-off scores the
    weapon the way the receiver will choose what to ready."""
    from py_exodus.autoplay.equipment import best_owned_weapon, hand_offer

    for prefer_ranged in (True, False):
        p = _make_party(level=12)
        thief, fighter = p.members[0], p.members[1]
        thief.weapons.clear()
        thief.weapons[WeaponType.EXOTIC] = 1
        thief.weapon = WeaponType.BOW
        fighter.weapons.clear()
        fighter.weapon = WeaponType.BOW
        for m in p.members[2:]:
            m.weapons.clear()
            m.weapon = WeaponType.EXOTIC
        seen = []
        for _ in range(6):
            for m in p.members:
                best = best_owned_weapon(m, prefer_ranged)
                if best is not None:  # R: ready it, old weapon to the pack
                    m.weapons[m.weapon] = m.weapons.get(m.weapon, 0) + 1
                    m.weapons[best] -= 1
                    m.weapon = best
            t = hand_offer(p, prefer_ranged)
            if t is None:
                break
            giver, taker = p.members[t[0] - 1], p.members[t[1] - 1]
            w = next(w for w, c in giver.weapons.items() if c > 0 and w != giver.weapon)
            giver.weapons[w] -= 1
            taker.weapons[w] = taker.weapons.get(w, 0) + 1
            seen.append(t)
        assert len(seen) <= 1, (prefer_ranged, seen)


# ---------------------------------------------------------------------------
# Being chased (user rule 2026-11-21): outrun a deadly fight to a town, else
# fight; never dodge in circles.
# ---------------------------------------------------------------------------


def _hurt(party, frac=0.25):
    for m in party.members:
        m.hp = max(1, int(m.max_hp * frac))


def test_deadly_chase_outrunnable_flees_to_town(pygame_setup, asset_mgr):
    party = _make_party(level=5)
    party.x, party.y = 46, 22  # 3 steps south of the Britain portal (46, 19)
    _hurt(party)
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 46, "y": 29}]
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert ctrl._fleeing
    assert ctrl._trip is not None and ctrl._trip.dest.label == "rest"


def test_deadly_chase_not_outrunnable_fights(pygame_setup, asset_mgr):
    party = _make_party(level=5)
    party.x, party.y = 46, 22
    _hurt(party)
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 47, "y": 19}]  # by the portal
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert not ctrl._fleeing


def test_healthy_party_does_not_flee(pygame_setup, asset_mgr):
    party = _make_party(level=5)
    party.x, party.y = 46, 22
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 46, "y": 29}]
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert not ctrl._fleeing


def test_squid_fought_on_foot_when_healthy(pygame_setup, asset_mgr):
    """User rule (2026-11-21): the squid by Castle British is fought on foot
    by a healthy party (no keep-away zone); a poisoned party keeps clear."""
    from py_exodus.constants import Status

    party = _make_party(level=5)
    party.x, party.y = 45, 20
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "squid", "tile": "squid", "x": 44, "y": 22}]
    ctrl = AutoPlayController(enabled=True)
    ctrl._threat_escape(sm, ow, party, party.x, party.y)
    assert not ctrl._threats.squid_engage
    party.members[0].status = Status.POISONED
    ctrl._threat_escape(sm, ow, party, party.x, party.y)
    assert ctrl._threats.squid_engage


def test_chest_in_a_lane_is_looted_before_escaping(pygame_setup, asset_mgr):
    """User report (2026-11-21): stepping onto a chest in a pirate lane, the
    party stepped off before looting and walked back in, forever. Now it
    loots first."""
    party = _make_party(level=5)
    sm, ow = _overworld(asset_mgr, party)
    party.dynamic_objects.append({"tile": "chest", "x": party.x, "y": party.y})
    ow.creatures = [_pirate(party.x + 3, party.y)]
    for m in party.members:
        m.mp = 0  # no APPAR_UNEM: plain Get
    # A G opener: with the Cleric dead the Thief takes chests (user ruling
    # 2026-11-22; no DEX is trap-proof under LairWare).
    from py_exodus.constants import Profession, Status

    for m in party.members:
        if m.profession == Profession.CLERIC:
            m.status = Status.DEAD
            m.hp = 0
    ctrl = AutoPlayController(enabled=True)
    assert ctrl.step(sm) == pygame.K_g


def test_no_flee_to_town_when_town_cannot_heal(pygame_setup, asset_mgr):
    """User report (2026-11-21): a hurt level-3 party ran into Yew and
    straight back out, over and over: the town rests only with a healer who
    can cast (Cleric/Paladin/Druid, max MP >= 10). Without one, fight."""
    from py_exodus.constants import Profession

    party = _make_party(level=3)
    party.x, party.y = 46, 22
    _hurt(party)
    for m in party.members:
        if m.profession in (Profession.CLERIC, Profession.PALADIN, Profession.DRUID):
            m.max_mp = 5
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 46, "y": 29}]
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert not ctrl._fleeing
    assert ctrl._trip is None or ctrl._trip.dest.label != "rest"


def test_town_rest_matches_the_flee_decision(pygame_setup, asset_mgr):
    """Whatever sends the party indoors to rest, the town handler rests."""
    from py_exodus.autoplay.planner import evaluate_goal
    from py_exodus.screens.town import TownScreen

    party = _make_party(level=5)
    _hurt(party, 0.6)
    for m in party.members:  # too little gold for a paid Heal: rest instead
        m.gold = 150
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party, 4)
    assert ctrl._can_rest_indoors(party, goal)
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ts = TownScreen(party=party, asset_mgr=asset_mgr, map_id=4, start_x=32, start_y=62)
    sm.set_screen(ts)
    assert ctrl.step(sm) == pygame.K_SPACE


def test_healthy_party_chased_by_dragons_does_not_hide_in_town(pygame_setup, asset_mgr):
    """User report (2026-11-21): dragons outside Yew; the healthy low-level
    party ran in, had nothing to do, ran out, ran back in. Fight instead."""
    party = _make_party(level=3)
    party.x, party.y = 46, 22
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "dragon", "tile": "dragon", "x": 46, "y": 29}]
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert not ctrl._fleeing


def test_poisoned_party_without_alcort_does_not_rest_in_town(pygame_setup, asset_mgr):
    """User report (2026-11-21): resting in a town to regain MP for heal
    spells while poisoned loses to the poison. Without ALCORT in reach the
    party does not rest; with it, it rests (for the MP to cure)."""
    from py_exodus.constants import Profession, Status
    from py_exodus.screens.town import TownScreen

    party = _make_party(level=3, gold=20)
    _hurt(party, 0.6)
    party.members[0].status = Status.POISONED
    for m in party.members:
        if m.profession in (Profession.CLERIC, Profession.DRUID):
            m.max_mp = 20
    ctrl = AutoPlayController(enabled=True)
    goal = evaluate_goal(party, 4)
    assert not ctrl._can_rest_indoors(party, goal)
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ts = TownScreen(party=party, asset_mgr=asset_mgr, map_id=4, start_x=32, start_y=62)
    sm.set_screen(ts)
    assert ctrl.step(sm) != pygame.K_SPACE
    for m in party.members:
        if m.profession in (Profession.CLERIC, Profession.DRUID):
            m.max_mp = 40
    assert ctrl._can_rest_indoors(party, evaluate_goal(party, 4))


def test_first_ambrosia_trip_saves_the_full_shrine_budget(pygame_setup):
    """User ruling (2026-11-22, replacing the early ALCORT trip of
    2026-11-21): the first trip waits for the 4500 shrine budget plus the
    food and keys still to buy; with every stat capped, 1500."""
    from py_exodus.autoplay.planner import alcort_wisdom_gap, ambrosia_trip_gold
    from py_exodus.constants import Profession

    party = _make_party(level=5, marks=[1, 1, 1, 1])
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom = 25
    cleric.max_mp = None  # derived from wisdom
    for m in party.members:
        m.food = 300
        m.keys = 2  # 8 together: the card-trip key budget
    assert alcort_wisdom_gap(party) == 10
    assert ambrosia_trip_gold(party, 2) == 4500
    for m in party.members:
        m.food = 100  # 4 x 100 food still to buy at ~1.2 gp
    assert ambrosia_trip_gold(party, 2) == 4500 + 480
    for m in party.members:
        m.food = 300
        for stat in ("strength", "dexterity", "intelligence", "wisdom"):
            setattr(m, stat, getattr(m, "max_" + stat[:3], 99))
    assert ambrosia_trip_gold(party, 2) == 1500


def test_chest_opener_never_risks_a_trap_when_it_can_avoid_it(pygame_setup):
    """User report (2026-11-21): Death Gulch raids poisoned the party once
    the healer's MP ran out and a 25-dex Thief took chests with G. Open with
    APPAR UNEM (5 MP) or a dex-74+ member (dex+25 >= rand(100) always
    dodges); with neither, the raid is off."""
    from py_exodus.constants import Profession

    party = _make_party(level=10)
    ctrl = AutoPlayController(enabled=True)
    healer = next(
        i + 1 for i, m in enumerate(party.members)
        if m.profession in (Profession.CLERIC, Profession.PALADIN, Profession.DRUID)
    )
    party.members[healer - 1].mp = 5
    assert ctrl._chest_opener(party) == ("cast", healer)
    for m in party.members:
        m.mp = 4
        m.dex = 74  # no DEX is trap-proof under LairWare: wait for mana
    assert ctrl._chest_opener(party) is None


def test_thief_then_fighter_then_wizard_open_chests_once_the_cleric_is_dead(pygame_setup):
    """User report (2026-11-22): the Cleric died early, nobody could cast
    APPAR UNEM, the party never opened a chest, never had the 500 gold to
    resurrect, and stalled. With no living APPAR UNEM caster the Thief takes
    chests with G, then the Fighter, the Wizard last."""
    from py_exodus.constants import Profession, Status

    party = _make_party(level=3)
    ctrl = AutoPlayController(enabled=True)
    idx = {m.profession: i + 1 for i, m in enumerate(party.members)}
    party.members[idx[Profession.CLERIC] - 1].status = Status.DEAD
    assert ctrl._chest_opener(party) == ("get", idx[Profession.THIEF])
    assert not ctrl._chest_too_risky(party)
    party.members[idx[Profession.THIEF] - 1].status = Status.DEAD
    assert ctrl._chest_opener(party) == ("get", idx[Profession.FIGHTER])
    party.members[idx[Profession.FIGHTER] - 1].status = Status.DEAD
    assert ctrl._chest_opener(party) == ("get", idx[Profession.WIZARD])


def test_no_capture_planned_in_a_pond_pirates_never_reach(sosaria):
    """rules-c84c7c6 batch: parties took the moongate onto Exodus island and
    paced the 5-tile inner pond's shore for a pirate that can never appear
    there, until they starved. Capture waits need open water."""
    from py_exodus.autoplay.trip import terrain_for

    party = _make_party(level=25, marks=[1, 1, 1, 1], cards=[1, 1, 1, 1])
    terr = terrain_for(sosaria, party, 0)
    pond = terr.sea_comp[(10, 56)]
    assert terr.sea_comp_size[pond] < 100
    island = {(8, 54), (8, 55), (9, 55), (11, 55), (12, 54), (12, 55)}
    dest = Destination(frozenset({(10, 59)}), Transport.SHIP, "snake")
    plan = plan_trip(sosaria, party, 0, (12, 55), Transport.FOOT, dest, {},
                     pirates=frozenset(), pirates_spawn=True)
    assert plan is None or not any(
        leg.action == "CAPTURE" and leg.end in island for leg in plan.legs
    )


def test_capture_leg_hands_control_to_the_hunt_off_its_end_tile(
    pygame_setup, asset_mgr, monkeypatch
):
    """rules-c84c7c6 batch: the trip pulled the party back to the planned
    capture tile every turn, undoing each hunt/patrol step (pacing two
    tiles for thousands of turns). Off that tile but on the same land, the
    capture driver steers."""
    from py_exodus.autoplay.trip import Leg, TripPlan

    party = _make_party(level=10)
    party.x, party.y = 45, 20
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, random_encounters=False)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    dest = Destination(frozenset({(33, 3)}), Transport.FOOT, "dig")
    end = (44, 20)
    assert end in ctrl._foot_reachable(ow.game_map, party, (45, 20))
    ctrl._trip = TripPlan(dest, [Leg(Transport.FOOT, end, "CAPTURE"), Leg(Transport.FOOT, (33, 3), "ARRIVE")], 0.0, 0)
    ctrl._trip_frigates = frozenset(ctrl._frigate_costs(party, ow))
    ctrl._trip_planned_at = ctrl._ow_turn
    calls = []
    monkeypatch.setattr(ctrl, "_off_route", lambda *a, **k: False)
    monkeypatch.setattr(ctrl, "_drive_capture", lambda *a, **k: calls.append(a[4]) or pygame.K_SPACE)
    ctrl._trip_drive(None, ow, ow.game_map, party, 45, 20, 0, dest)
    assert calls == [(45, 20)]


def test_terrain_sees_the_snake_turn_to_water_after_evocare():
    """rules-f162646: the terrain cache keyed on id(gmap) kept the serpent
    after EVOCARE, so 4-card parties found no route to Exodus and starved."""
    import os

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.init()
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.trip import terrain_for
    from py_exodus.screens.overworld import OverworldScreen

    import random

    rng_state = random.getstate()  # later tests depend on the global RNG
    try:
        am = batch._assets()
        party = readied_party()
        ow = OverworldScreen(party=party, map_id=0, asset_mgr=am)
        gmap = ow.game_map
        assert (10, 58) not in terrain_for(gmap, party, 0).sea_comp
        water = am.get_tile_by_name("water")
        gmap.set_tile(10, 57, water)
        gmap.set_tile(10, 58, water)
        assert (10, 58) in terrain_for(gmap, party, 0).sea_comp
    finally:
        random.setstate(rng_state)


def test_strong_party_walks_up_to_a_pirate_and_attacks(pygame_setup, asset_mgr):
    """User report 2026-11-22: a 25/25/19/25 party two tiles west of a
    castle stepped out of a pirate's lane and straight back in, taking hits,
    instead of walking round and killing it. A strong party now hunts any
    pirate it can reach from land within a few steps."""
    party = _make_party(level=25, marks=[1, 1, 1, 1], gold=9000, food=1000, x=44, y=20)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    # A pirate on water whose nearest land neighbour is 3+ steps away.
    spot = None
    for y in range(5, 60):
        for x in range(5, 60):
            if not can_move_to(gmap, x, y, Transport.SHIP):
                continue
            for lx, ly in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if not can_move_to(gmap, lx, ly, Transport.FOOT):
                    continue
                # a land tile 3 steps away along land
                for sx, sy in ((lx - 3, ly), (lx + 3, ly), (lx, ly - 3), (lx, ly + 3)):
                    line = [((lx * (3 - i) + sx * i) // 3, (ly * (3 - i) + sy * i) // 3) for i in range(4)]
                    if all(can_move_to(gmap, a, b, Transport.FOOT) for a, b in line):
                        spot = ((x, y), (sx, sy))
                        break
                if spot:
                    break
            if spot:
                break
        if spot:
            break
    assert spot is not None
    (pxr, pyr), (party.x, party.y) = spot
    ow.creatures = [_pirate(pxr, pyr)]
    ctrl = AutoPlayController(enabled=True)
    arrows = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)
    for _ in range(8):  # ctrl.step delivers each key, so the party moves
        ctrl._key_queue.clear()
        before = (party.x, party.y)
        key = ctrl.step(sm)
        if key == pygame.K_a:
            assert abs(before[0] - pxr) + abs(before[1] - pyr) == 1
            return
        assert key in arrows, pygame.key.name(key)
    raise AssertionError("never closed on the pirate")


def test_shrine_caps_come_from_the_members_race():
    """Stat caps live on the race (Race.max_wis...). Reading member.max_wis
    defaulted every cap to 99: a Human Cleric at WIS 75 kept paying the
    shrine 100 gold a point for nothing, and the Thief dex-74 rule never
    fired (max_dex read as 0)."""
    from py_exodus.autoplay.planner import member_needs_shrine_stat, stat_cap
    from py_exodus.constants import Race
    from py_exodus.entities.character import Character

    cleric = Character("C", None, Race.HUMAN, Profession.CLERIC, strength=15, dexterity=15, intelligence=15, wisdom=75)
    assert stat_cap(cleric, "max_wis") == 75
    assert not member_needs_shrine_stat(cleric, "wisdom", "max_wis")
    bobbit = Character("B", None, Race.BOBBIT, Profession.CLERIC, strength=15, dexterity=15, intelligence=15, wisdom=75)
    assert member_needs_shrine_stat(bobbit, "wisdom", "max_wis")
    thief = Character("T", None, Race.HUMAN, Profession.THIEF, strength=15, dexterity=25, intelligence=15, wisdom=15)
    assert stat_cap(thief, "max_dex") >= 74


def test_shrine_plan_order_for_the_batch_party(monkeypatch):
    """User request 2026-11-22: one buying order for every Ambrosia visit.
    ALCORT wisdom, DEX 40 for all (always hit), the 50-MP spells, the
    multi-death bolts, STR, the rest of the MP pools, trap-proof DEX last;
    every target clamped to the member's race cap."""
    from py_exodus.autoplay import batch, planner
    from py_exodus.autoplay.planner import next_shrine_goal

    monkeypatch.setattr(planner, "THIEF_OPENS_RAID_CHESTS", False)  # APPAR UNEM plan
    party = readied_party()  # Elf Thief, Dwarf Fighter, Bobbit Cleric, Fuzzy Wizard
    steps = []
    while (g := next_shrine_goal(party)) is not None:
        idx, stat, _cap, target = g
        steps.append((party.members[idx].profession.name, stat, target))
        setattr(party.members[idx], stat, target)
    assert steps == [
        # Cleric WIS to the race cap first (user ruling 2026-11-22): ALCORT
        # and the biggest APPAR UNEM pool for faster raids.
        ("CLERIC", "wisdom", 99),
        ("FIGHTER", "dexterity", 40),
        ("THIEF", "dexterity", 40),
        ("CLERIC", "dexterity", 40),
        ("WIZARD", "dexterity", 40),
        ("WIZARD", "intelligence", 50),
        ("WIZARD", "intelligence", 75),
        ("FIGHTER", "strength", 66),
        ("THIEF", "strength", 55),
        ("FIGHTER", "dexterity", 74),
        ("THIEF", "dexterity", 60),
        ("WIZARD", "intelligence", 99),
        ("THIEF", "strength", 75),
        ("FIGHTER", "strength", 99),
        ("CLERIC", "strength", 75),
        ("WIZARD", "strength", 25),
        ("THIEF", "dexterity", 74),
    ]


def test_return_trips_for_stats_and_no_pointless_raids():
    """User ruling 2026-11-22: with all cards, raid (the dungeons since
    2026-12-09) and sail back to Ambrosia for the plan's return-trip steps (DEX 40 all, caster
    MP maxed, in plan order); once those are bought, stop raiding."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.policy import POLICY
    from py_exodus.autoplay.planner import (
        RETURN_TRIP_MAX_GOLD,
        gold_has_a_use,
        next_shrine_goal,
        return_trip_gold,
    )

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys = 20, 300, 5
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        m.gold = 0
    party.members[0].torches = 30  # a raid's
    assert gold_has_a_use(party)
    need = return_trip_gold(party)
    # Always reachable under the raids' cap (RETURN_TRIP_MAX_GOLD).
    assert 0 < need <= RETURN_TRIP_MAX_GOLD - 500
    _spread_gold(party, need - 1)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL
    _spread_gold(party, need)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL
    for m in party.members:
        m.food = 100
    # The food to buy is part of the target (so buying it never drops the
    # party back under): with that gold too, it stocks up.
    _spread_gold(party, return_trip_gold(party))
    assert evaluate_goal(party, 0) == Goal.BUY_FOOD
    # Buy every return-trip step: no more trips, no more raiding.
    steps = POLICY.return_trip_steps(party)
    while (g := next_shrine_goal(party, steps)) is not None:
        setattr(party.members[g[0]], g[1], g[3])
    assert return_trip_gold(party) == 0
    assert not gold_has_a_use(party)
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL  # levels, not stats
    assert POLICY.shrine_plan(party)[steps - 1][1:3] == ("intelligence", "max_int")


def test_card_trip_carries_keys_enough_to_reach_the_moons_card():
    """User live trace 2026-11-22: card trips sailed in with 4 keys; the
    Moons card is behind (45,17), (50,6) and (11,6), the exit rule fired on
    the last key five tiles short, and four visits in a row came back empty."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.planner import ambrosia_trip_gold

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 0, 1]  # Moons missing
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].gold = ambrosia_trip_gold(party)
    party.members[0].keys = 4
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    party.members[0].keys = 8  # the trip's (AMBROSIA_RETURN_KEYS)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL


def test_grind_patrol_widens_when_nothing_shows_up(pygame_setup):
    """User 2026-11-22: circling Britain forever starves the party when no
    monster comes (batch 775884a seeds 35, 50, 60: ~1,900 patrol steps, no
    fight, food to 0). After _GRIND_QUIET_LIMIT quiet moves the level-1 party
    takes the wide Sosaria patrol; a monster in range resets it."""
    from py_exodus.autoplay.controller import _SOSARIA_PATROL, AutoPlayController
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.state_machine import StateMachine

    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    party = _make_party(level=1)
    party.x, party.y = 42, 18  # the first point of the Britain loop
    ow = OverworldScreen(party=party, asset_mgr=am, start_x=42, start_y=18, random_encounters=False)
    ow.creatures = []
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(ow)
    ctrl = AutoPlayController(enabled=True)
    living = list(party.members)

    key = ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living)
    assert key in (pygame.K_LEFT, pygame.K_UP)  # toward (38,17)
    assert ctrl._grind_quiet == 1
    ctrl._grind_quiet = ctrl._GRIND_QUIET_LIMIT
    ctrl._patrol_idx = 0
    key = ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living)
    assert _SOSARIA_PATROL[0] == (44, 22) and key in (pygame.K_RIGHT, pygame.K_DOWN)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 44, "y": 22}]  # reachable
    ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living)
    assert ctrl._grind_quiet == 0

    # A hurt party skips the chase, but its patrol moves still count (user
    # live trace 2026-11-22: a hurt level-2 Cleric kept the count at 0).
    ow.creatures = []
    party.members[2].hp = party.members[2].max_hp // 2
    ctrl._grind_quiet = 0
    for _ in range(3):
        ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living)
    assert ctrl._grind_quiet == 3


def test_a_patrol_pinned_by_a_sea_monster_walks_out(pygame_setup):
    """Seeds 0-99 at 263c610, truly random 19, 35, 51, 75: the tiles near a
    squid or a pirate closed every way off a narrow shore, and the party
    passed 1,000-2,500 turns beside it until it starved. A few turns may
    pass (the monster moves on); then it walks out through them."""
    from py_exodus.autoplay.controller import AutoPlayController
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.state_machine import StateMachine

    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    party = _make_party(level=1)
    party.x, party.y = 42, 18
    ow = OverworldScreen(party=party, asset_mgr=am, start_x=42, start_y=18, random_encounters=False)
    ow.creatures = []
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(ow)
    ctrl = AutoPlayController(enabled=True)
    living = list(party.members)
    ring = {(41, 18), (43, 18), (42, 17), (42, 19)}

    ctrl._overworld_avoid = set(ring)
    keys = [
        ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living)
        for _ in range(ctrl._PINNED_PASSES + 1)
    ]
    assert keys[:-1] == [pygame.K_SPACE] * ctrl._PINNED_PASSES
    assert keys[-1] != pygame.K_SPACE

    # A way out in between starts the count again.
    ctrl._overworld_avoid = set()
    assert ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living) != pygame.K_SPACE
    ctrl._overworld_avoid = set(ring)
    assert ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, living) == pygame.K_SPACE


def test_resurrection_money_comes_before_food_that_can_wait():
    """Batch 775884a seed 3: the Cleric dead, 490 gold of the 500 to raise
    her, food 74 each: the party bought food, fell further short, and wiped.
    Food waits until someone is close to starving."""
    from py_exodus.constants import Status

    party = _make_party(level=3)
    for m in party.members:
        m.food, m.gold = 74, 0
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.status, cleric.hp = Status.DEAD, 0
    party.members[0].gold = 490
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL
    party.members[0].food = 30  # close to starving: food first
    assert evaluate_goal(party, 0) == Goal.BUY_FOOD
    party.members[0].food = 74
    party.members[0].gold = 500
    assert evaluate_goal(party, 0) == Goal.RESURRECT_DEAD


def test_fawn_is_not_castle_exodus_for_the_planner():
    """Batch 775884a seed 16 (STEP_CAP, all level 25): the planner took map
    12 (Fawn) for the castle, so inside Fawn the goal was CONQUER_EXODUS and
    outside it BUY_KEYS for a return trip; the party walked in and out of
    Fawn's west edge for 11k steps. Only Castle Exodus (map 2) holds the
    party to the conquest."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.planner import return_trip_gold

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].gold = return_trip_gold(party)
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    assert evaluate_goal(party, 12) == Goal.BUY_KEYS
    assert evaluate_goal(party, 2) == Goal.CONQUER_EXODUS
    party.members[1].level = 20
    party.members[0].gold = 0
    assert evaluate_goal(party, 12) == Goal.GRIND_AND_LEVEL
    assert evaluate_goal(party, 2) == Goal.CONQUER_EXODUS


def test_return_trip_buys_keys_first_and_keeps_one_to_leave_ambrosia():
    """Live run 2026-11-22: a return trip sailed in with no keys; the last
    one went on the way in, the intelligence shrine (behind (10,6)) and the
    exit basin (behind the water door (39,61)) were both locked, and the
    party was stranded on Ambrosia."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.planner import needs_shrine_stats, return_trip_gold

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys = 25, 300, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        m.gold = 0
    party.members[0].gold = return_trip_gold(party)
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    party.members[0].keys = 7
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS  # a visit can spend 5
    party.members[0].keys = 8  # the trip's (AMBROSIA_RETURN_KEYS)
    assert evaluate_goal(party, 0) == Goal.SAIL_WHIRLPOOL
    # On Ambrosia, shopping left to do: shop while keys remain, leave on the last.
    assert needs_shrine_stats(party)
    party.members[0].keys = 2
    assert evaluate_goal(party, 13) == Goal.AMBROSIA_CARDS_SHRINES
    party.members[0].keys = 1
    assert evaluate_goal(party, 13) == Goal.EXIT_AMBROSIA


def test_ship_escape_sails_on_through_the_lane_rather_than_sit_under_fire():
    """Batch be64d73 seed 0: in Ambrosia's water door (walls N and S), the
    pirate 2 tiles astern and upwind, the only open tile still in its lane:
    the ship waited and was sunk with the party aboard."""
    party = _make_party(level=5, transport=Transport.SHIP)
    party.wind_direction = Direction.EAST  # from the east: can't sail east, toward the pirate
    th = compute_threats(_Grid, party, [_pirate(12, 10)])
    pos = (10, 10)
    open_water = {(9, 10), (11, 10)}  # walls north and south
    move = ship_escape(_Grid, party, pos, th, lambda x, y: (x, y) in open_water,
                       prefer_engage=True)
    assert th.unsafe_end((9, 10))  # the only way out is still in the lane
    # Never wait under fire: LairWare's cannon bears on the pirate astern
    # (any direction), so the ship shoots back rather than sit.
    assert move.key == "fire" and move.direction == Direction.EAST


def test_the_tested_party_is_lairware_legal_and_shared_with_the_reset_script(tmp_path):
    """User 2026-11-22: live runs start from scripts/reset_new_game.py; the
    batches built the same four with 60 points each, over LairWare's 50
    (UltimaMacIF.c:2373). One definition now serves both. Each autoplay has
    a party of its own since 2026-12-27; the script writes 2.0's, or 1.0's."""
    import importlib.util

    from py_exodus.autoplay.batch import build_party
    from py_exodus.autoplay.party_gen import STANDARD_PARTIES
    from py_exodus.save_system import SaveSystem

    assert all(sum(row[4:]) == 50 for party in STANDARD_PARTIES.values() for row in party)
    spec = importlib.util.spec_from_file_location("reset_new_game", "scripts/reset_new_game.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    stats = lambda c: (c.name, c.race, c.profession, c.strength, c.dexterity, c.intelligence, c.wisdom)
    for how, whose in (({}, "2.0"), ({"autoplay": "1.0"}, "1.0")):
        mod.reset_new_game(tmp_path, **how)
        roster = SaveSystem.load_roster(tmp_path / "roster.json")
        assert [stats(c) for c in roster] == [stats(m) for m in build_party(autoplay=whose).members]


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_autoplay_on_an_empty_roster_creates_the_tested_party(pygame_setup, version):
    """User 2026-11-22: with no roster, autoplay creates the same party as
    scripts/reset_new_game.py (it used to roll four Human Fighters): the
    standard party of the autoplay that will play it."""
    from py_exodus.autoplay.batch import build_party
    from py_exodus.autoplay.controller import AutoPlayController
    from py_exodus.entities.party import Party
    from py_exodus.screens.roster_screen import RosterScreen
    from py_exodus.state_machine import StateMachine

    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    party = Party()
    rs = RosterScreen(party=party, roster=[], asset_mgr=am)
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(rs)
    sm.autoplay_version = version
    ctrl = AutoPlayController(enabled=True)
    for _ in range(600):
        if len(party.members) == 4:
            break
        ctrl.step(sm)
    stats = lambda c: (c.name, c.race, c.profession, c.strength, c.dexterity, c.intelligence, c.wisdom)
    assert [stats(m) for m in party.members] == [stats(m) for m in build_party(autoplay=version).members]


def test_a_cleric_who_can_alcort_cures_poison_instead_of_the_healer(pygame_setup):
    """User 2026-11-22: a poisoned party walked to a healer although its
    Cleric had WIS 35 (ALCORT's 35 MP). With the MP coming back before the
    poison bites, the party carries on and ALCORT is cast on the spot."""
    from py_exodus.constants import Status

    party = _make_party(level=5, food=300, gold=500, marks=[1, 0, 0, 0])
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.max_mp, cleric.mp = 35, 20  # 15 turns of MP on the surface
    victim = party.members[0]
    victim.status, victim.hp = Status.POISONED, 200
    assert evaluate_goal(party, 0) != Goal.CURE_POISON
    victim.hp = 30  # would drop under the margin before the MP is back
    assert evaluate_goal(party, 0) == Goal.CURE_POISON
    victim.hp = 200
    cleric.max_mp = 30  # can't reach ALCORT: the healer
    assert evaluate_goal(party, 0) == Goal.CURE_POISON


def test_one_laggard_does_not_hold_the_party_from_the_mark_of_kings(pygame_setup):
    """Batch 3bb71ce b1: the planner ground until all four were level 5;
    past 5 needs the Mark of Kings, so the three at 5 earned nothing while
    the Cleric's rare kills crawled, and 9 of 10 seeds starved at 5/5/2/5."""
    party = _make_party(level=5, food=300, gold=60)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.level = 2
    assert evaluate_goal(party, 0) in (Goal.GET_MARK_KINGS, Goal.BUY_TORCHES)
    party.members[0].level = 4  # two below 5: keep grinding
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL


def test_a_finished_party_short_of_stat_gold_buys_keys_and_raids(pygame_setup):
    """User live trace 2026-11-22 (trace_20261122-151023): all cards and
    marks, level 25+, 3 keys; the return trip needed more gold and the
    castle waits for the stat plan, so 5,549 gold went on food until the
    party was broke. It buys the trip's keys when it has the gold for all
    of them over KEY_BULK_RESERVE, and raids the dungeons for the rest
    (Death Gulch's raids and their keys went on 2026-12-09)."""
    from py_exodus.autoplay.dungeon_raid import raid_needs_gold_or_xp
    from py_exodus.autoplay.planner import (
        AMBROSIA_RETURN_KEYS, KEY_BULK_RESERVE, return_trip_cost, return_trip_gold,
    )

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].torches = 30  # a raid's
    assert return_trip_cost(party) > 0
    party.members[0].keys = 3
    party.members[0].gold = 2000
    assert party.gold < return_trip_gold(party)
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    stock = KEY_BULK_RESERVE + 50 * (AMBROSIA_RETURN_KEYS - 3)
    party.members[0].gold = stock - 1  # short of the keys over the reserve
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL
    assert raid_needs_gold_or_xp(party)


def test_return_trip_raids_only_for_what_the_stats_cost(pygame_setup):
    """User live run 2026-11-22: 11 INT points (1,100 gold) short of the
    plan, 4,000 gold in hand, still raiding toward 8,500. The
    raid stops at what the rest of the plan costs, and buying the trip's
    keys doesn't drop the party back under that."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.dungeon_raid import raid_needs_gold_or_xp
    from py_exodus.autoplay.planner import (
        RAID_GOLD_CAP, RAID_TRIP_MARGIN, raid_gold_target, return_trip_cost, return_trip_gold,
        stat_cap,
    )

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        for attr, cap in (("strength", "max_str"), ("dexterity", "max_dex"),
                          ("intelligence", "max_int"), ("wisdom", "max_wis")):
            setattr(m, attr, stat_cap(m, cap))
    wizard = party.members[3]
    wizard.intelligence -= 11
    assert return_trip_cost(party) == 1100
    party.members[0].keys = 4
    party.members[0].gold = 4000
    target = return_trip_gold(party)
    assert target < 2000
    assert raid_gold_target(party, RAID_GOLD_CAP) == target + RAID_TRIP_MARGIN
    assert not raid_needs_gold_or_xp(party)
    # Short of keys: buys them, and the purchase keeps it over the target.
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS
    party.members[0].keys = 8
    party.members[0].gold -= 200
    assert party.gold >= return_trip_gold(party)
    assert evaluate_goal(party, 0) != Goal.GRIND_AND_LEVEL


def test_return_trip_food_run_stays_over_the_trip_gold(pygame_setup):
    """User live trace 2026-11-22 (trace_20261122-154730): 1,752 gold was
    enough for the last return trip, but the food run filled everyone to
    400 and left 762, so the party went back to raiding. A return-trip
    food run buys only the entry food the target counts."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.planner import AMBROSIA_ENTRY_FOOD, return_trip_gold, stat_cap
    from py_exodus.screens.town import TownScreen

    am = AssetManager("data")
    am.load_all()
    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 120, 5, 0  # under AMBROSIA_FOOD_FLOOR; bulk keys
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        for attr, cap in (("strength", "max_str"), ("dexterity", "max_dex"),
                          ("intelligence", "max_int"), ("wisdom", "max_wis")):
            setattr(m, attr, stat_cap(m, cap))
    party.members[3].intelligence -= 11
    party.members[0].gold = return_trip_gold(party) + 100
    assert evaluate_goal(party, 3) == Goal.BUY_FOOD

    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=3, start_x=48, start_y=49)
    sm.set_screen(ts)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(300):
        ctrl.step(sm)
        if evaluate_goal(party, 3) != Goal.BUY_FOOD:
            break
    assert all(m.food >= AMBROSIA_ENTRY_FOOD for m in party.members)
    assert all(m.food < AMBROSIA_ENTRY_FOOD + 50 for m in party.members)
    assert party.gold >= return_trip_gold(party)


def _walk_dungeon(dmap, start, facing, goals, penalty):
    """Follow find_dungeon_step on one level; return the tiles entered."""
    from py_exodus.autoplay.nav import find_dungeon_step
    from py_exodus.world.dungeon import turn_left_dir, turn_right_dir

    x, y, z = start
    entered = []
    for _ in range(100):
        if (x, y, z) in goals:
            return entered
        key = find_dungeon_step(dmap, x, y, z, facing, goals, penalty_tiles=penalty)
        if key == pygame.K_UP:
            x, y = x + facing.dx, y + facing.dy
            entered.append((x, y, z))
        elif key == pygame.K_LEFT:
            facing = turn_left_dir(facing)
        elif key == pygame.K_RIGHT:
            facing = turn_right_dir(facing)
        else:
            raise AssertionError(f"unexpected key {key}")
    raise AssertionError("never arrived")


def test_dungeon_route_goes_around_gremlins():
    """Gremlins take 100 food from a member per tile (batch 1c7525f: about
    13 of 49 wipes starved after the Fire dungeon). With a way around, the
    party takes it; with none, it crosses as few as it must."""
    from py_exodus.world.map import DungeonMap, DungeonTile

    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [DungeonTile.WALL if x in (0, 7) or y in (0, 7) else DungeonTile.NOTHING for x in range(8)]
            for y in range(8)
        ]
        for _z in range(8)
    ]
    gremlins = {(3, 3, 0), (4, 3, 0)}
    for gx, gy, gz in gremlins:
        dmap.set_tile(gx, gy, gz, DungeonTile.GREMLINS)
    start, goal = (1, 3, 0), {(6, 3, 0)}
    # Plain BFS walks straight through both.
    assert gremlins <= set(_walk_dungeon(dmap, start, Direction.EAST, goal, None))
    # With them as penalties: around, none entered.
    assert not gremlins & set(_walk_dungeon(dmap, start, Direction.EAST, goal, gremlins))
    # A corridor with no way around: still arrives, crossing only those.
    for y in range(1, 7):
        if y != 3:
            for x in (3, 4):
                dmap.set_tile(x, y, 0, DungeonTile.WALL)
    entered = _walk_dungeon(dmap, start, Direction.EAST, goal, gremlins)
    assert entered[-1] == (6, 3, 0) and set(entered) & gremlins == gremlins



def test_dungeon_route_steps_around_strange_winds():
    """A strange wind puts the light out and the next move lights another
    torch (LairWare UltimaDngn.c:280-283; user 2026-12-01). With a short
    way around, the party takes it; with none, it still crosses."""
    from py_exodus.world.map import DungeonMap, DungeonTile

    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [DungeonTile.WALL if x in (0, 7) or y in (0, 7) else DungeonTile.NOTHING for x in range(8)]
            for y in range(8)
        ]
        for _z in range(8)
    ]
    wind = (3, 3, 0)
    dmap.set_tile(*wind, DungeonTile.WIND_TRAP)
    start, goal = (1, 3, 0), {(6, 3, 0)}
    # Open room: a row over, never on the wind.
    entered = _walk_dungeon(dmap, start, Direction.EAST, goal, None)
    assert entered[-1] == (6, 3, 0) and wind not in entered
    # A corridor with no way around: through the wind, never stuck.
    for y in range(1, 7):
        if y != 3:
            dmap.set_tile(3, y, 0, DungeonTile.WALL)
    entered = _walk_dungeon(dmap, start, Direction.EAST, goal, None)
    assert entered[-1] == (6, 3, 0) and wind in entered

def _room_dungeon(party, x=2, y=2):
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.map import DungeonMap, DungeonTile

    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [DungeonTile.WALL if xx in (0, 7) or yy in (0, 7) else DungeonTile.NOTHING for xx in range(8)]
            for yy in range(8)
        ]
        for _z in range(8)
    ]
    ds = DungeonScreen(party=party, dungeon_map=dmap, start_x=x, start_y=y, start_z=0)
    ds.state.is_torch_on = True
    return ds, dmap


def test_dungeon_chest_underfoot_is_opened_with_appar_unem(pygame_setup):
    """User 2026-11-22: chests the party walks over in dungeons are opened
    (the safe way), never searched for. A Cleric with MP casts APPAR UNEM."""
    from py_exodus.autoplay import batch
    from py_exodus.world.map import DungeonTile

    random.seed(7)  # the spell can fail: three times running, about once in 40, is all the steps below
    party = readied_party()
    for m in party.members:
        m.food = 300
    cleric = party.members[2]
    cleric.max_mp, cleric.mp = 40, 40
    ds, dmap = _room_dungeon(party)
    dmap.set_tile(2, 2, 0, DungeonTile.CHEST)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    gold0 = party.gold
    for _ in range(10):
        if dmap.get_tile(2, 2, 0) != DungeonTile.CHEST:
            break
        ctrl.step(sm)
    assert dmap.get_tile(2, 2, 0) != DungeonTile.CHEST
    # APPAR UNEM fails one cast in four (magic.py, GBC menucmd.c:1311-1313;
    # LW UltimaSpellCombat.c:268-273), so it may take more than one 5-MP cast.
    # The cast's turn follows it (1.0.1), so a point of MP may have come back.
    assert cleric.mp < 40
    assert party.gold >= gold0
    assert all(m.status.name == "GOOD" for m in party.members)


def test_dungeon_chest_is_left_while_the_cleric_lacks_mp(pygame_setup):
    """With the APPAR UNEM caster alive but under 5 MP, the party walks on:
    no G (traps), no waiting for MP."""
    from py_exodus.autoplay import batch
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m in party.members:
        m.food = 300
    party.members[2].max_mp, party.members[2].mp = 40, 2
    ds, dmap = _room_dungeon(party)
    dmap.set_tile(2, 2, 0, DungeonTile.CHEST)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    ctrl._step_dungeon(sm, ds)
    assert keys and keys[-1] not in (pygame.K_g, pygame.K_c)


def test_a_starving_member_turns_the_party_for_the_exit(pygame_setup, monkeypatch):
    """Batch 1c7525f: members hit 0 food on the Fire dungeon's level 4 and
    the party went on to level 7 for the Mark. Anyone at 0 food: leave."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay import controller as ctl
    from py_exodus.autoplay.nav import find_dungeon_step
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m in party.members:
        m.food = 300
    ds, dmap = _room_dungeon(party, x=3, y=1)
    dmap.set_tile(6, 6, 0, DungeonTile.MARK_FIRE)
    monkeypatch.setattr(ctl, "evaluate_goal", lambda *_a, **_k: Goal.GET_REMAINING_MARKS)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    st = ds.state
    to_mark = find_dungeon_step(dmap, st.x, st.y, st.z, st.dir, {(6, 6, 0)})
    to_exit = find_dungeon_step(dmap, st.x, st.y, st.z, st.dir, {(1, 1, 0)})
    assert to_mark != to_exit
    ctrl._step_dungeon(sm, ds)
    assert keys[-1] == to_mark
    # Too little for the others to spare (batch 1 item 1 feeds a member
    # at 0 from a fuller one first).
    for m in party.members:
        m.food = 15
    party.members[1].food = 0
    ctrl._step_dungeon(sm, ds)
    assert keys[-1] == to_exit


def test_no_flee_into_a_town_the_party_would_walk_straight_out_of(pygame_setup, asset_mgr, monkeypatch):
    """Batch 1c7525f seed 38: hurt and chased beside the Exotic dig site,
    the party fled into town 12 (30, 2) to rest. Near the site the food
    check waits; inside the town it fires, BUY_FOOD walks out (town 12 sells
    none), and in and out it went for 3,600 steps until it starved."""
    party = _make_party(level=5, marks=[1, 0, 0, 0], gold=40, food=224, x=30, y=2)  # at town 12
    for m in party.members:
        m.food = 56
    _hurt(party)
    assert evaluate_goal(party, 0) != Goal.BUY_FOOD
    # Town 12 now counts as the island, so its goal matches the gate's and
    # fleeing in there is fine. Keep the guard covered: make the inside
    # goal one the party walks out for, as it was in seed 38.
    assert evaluate_goal(party, 12) == evaluate_goal(party, 0)
    import py_exodus.autoplay.controller as controller_mod

    real = controller_mod.evaluate_goal
    monkeypatch.setattr(
        controller_mod,
        "evaluate_goal",
        lambda p, map_id=None, **k: Goal.BUY_FOOD if map_id == 12 else real(p, map_id, **k),
    )
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": 30, "y": 8}]
    ctrl = AutoPlayController(enabled=True)
    ctrl.step(sm)
    assert not ctrl._fleeing
    assert ctrl._trip is None or ctrl._trip.dest.label != "rest"


def test_green_parties_dont_chase_dragons(pygame_setup):
    """Batch 1c7525f: about 15 of 49 wipes were level 1-5 parties walking up
    to dragons while grinding. Below level 8 the grind leaves them alone
    (user OK 2026-11-22); from level 8 a dragon is a target like any other."""
    from py_exodus.autoplay.controller import AutoPlayController
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.state_machine import StateMachine

    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    for level, chased in ((5, False), (8, True)):
        party = _make_party(level=level)
        party.x, party.y = 42, 18
        ow = OverworldScreen(party=party, asset_mgr=am, start_x=42, start_y=18, random_encounters=False)
        ow.creatures = [{"tile_name": "dragon", "tile": "dragon", "x": 44, "y": 22}]
        sm = StateMachine(asset_mgr=am, audio=None)
        sm.set_screen(ow)
        ctrl = AutoPlayController(enabled=True)
        ctrl._grind_quiet = 5
        ctrl._grind_local(sm, ow, ow.game_map, party, 42, 18, list(party.members))
        assert (ctrl._grind_quiet == 0) is chased, level


def test_pirate_capture_escape_keeps_its_progress(pygame_setup, asset_mgr):
    """Batch 1c7525f seed 2: a pirate at (6, 28), the party four tiles south
    on the coast. A mountain at (7, 32) leaves (6, 31), in the lane, as the
    only way north. The capture stepped in, the lane escape broke a tie back
    to (6, 32), and in and out it went, a broadside each time, until the
    party died. The escape now keeps going (7, 31) toward the hunt target."""
    from py_exodus.autoplay.controller import _DIR_TO_KEY

    party = _make_party(level=5, x=6, y=32)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ow.creatures = [_pirate(6, 28)]
    th = compute_threats(gmap, party, ow.creatures)
    assert th.unsafe_end((6, 31)) and not th.unsafe_end((6, 32)) and not th.unsafe_end((7, 31))
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    ctrl._move_toward_off_lanes(sm, gmap, party, (6, 32), {(6, 29)}, th)
    assert keys[-1] == _DIR_TO_KEY[Direction.NORTH]  # the one way on
    party.x, party.y = 6, 31
    # Healthy in the lane: the escape leaves the party to the capture, which
    # goes on toward (6, 29) (user 2026-12-14: take the hit and move on).
    assert ctrl._threat_escape(sm, ow, party, 6, 31) is None
    assert keys[-1] == _DIR_TO_KEY[Direction.NORTH]


def test_buying_trip_keys_never_drops_a_capped_trip_back_to_raiding():
    """Batch ccd5f52 seeds 100, 101, 105, 108: stats costing more than one
    trip capped the target at 8,500; with 8,516 gold and 3 keys the party
    bought one key (8,466), fell under, raided (using keys), came back short
    of keys, and so on for ~100,000 steps."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay.planner import return_trip_cost, return_trip_gold

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = 25, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    assert return_trip_cost(party) > 9000  # capped
    party.members[0].keys = 3
    party.members[0].gold = return_trip_gold(party)
    for _ in range(5):
        assert evaluate_goal(party, 0) == Goal.BUY_KEYS
        party.members[0].keys += 1
        party.members[0].gold -= 50
        assert party.gold >= return_trip_gold(party)
    assert evaluate_goal(party, 0) != Goal.GRIND_AND_LEVEL


def test_lane_escape_leaves_a_frigate_about_to_be_boarded_to_the_trip(pygame_setup, asset_mgr):
    """Batch ccd5f52 seed 107: the frigate at (31, 3) beside the Exotic dig
    site sat in a dragon's lane. Each arrival the lane escape stepped back
    off it before the trip could board; off and on for ~1,000 steps, the
    party stranded on the island until it starved. Boarding is the way out."""
    party = _make_party(level=5, x=31, y=3)
    party.dynamic_objects = [{"tile": "frigate", "x": 31, "y": 3}]
    party.objects_map_id = 0
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ow.creatures = [{"tile_name": "dragon", "tile": "dragon", "x": 31, "y": 6}]
    th = compute_threats(gmap, party, ow.creatures)
    assert th.unsafe_end((31, 3))
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = th
    dest = Destination(frozenset({(30, 2)}), Transport.FOOT, "guild")
    ctrl._replan(gmap, party, ow, 0, (31, 3), Transport.FOOT, dest)
    assert ctrl._trip is not None and ctrl._trip.legs[0].action == "B"
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    assert ctrl._threat_escape(sm, ow, party, 31, 3) is None
    assert not keys


def test_bobbing_pirate_lanes_dont_keep_the_party_out_of_a_town_steps_away(pygame_setup, asset_mgr):
    """Batch ccd5f52 seed 103: three tiles from the town gate at (7, 44), a
    pirate bobbing between (5, 44) and (5, 43) lane-blocked each route in
    turn; the party swapped routes ~1,900 times and starved there."""
    from py_exodus.autoplay.controller import _DIR_TO_KEY

    key_to_step = {
        _DIR_TO_KEY[Direction.NORTH]: (0, -1),
        _DIR_TO_KEY[Direction.SOUTH]: (0, 1),
        _DIR_TO_KEY[Direction.EAST]: (1, 0),
        _DIR_TO_KEY[Direction.WEST]: (-1, 0),
    }
    party = _make_party(level=5, x=10, y=43)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    assert any((p.x, p.y) == (7, 44) for p in gmap.portals)
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    dest = Destination(frozenset({(7, 44)}), Transport.FOOT, "food")
    living = [m for m in party.members if not m.is_dead()]
    for turn in range(6):
        if (party.x, party.y) == (7, 44):
            break
        ow.creatures = [_pirate(5, 44 if turn % 2 == 0 else 43)]
        ctrl._threats = compute_threats(gmap, party, ow.creatures)
        ctrl._overworld_avoid = ctrl._monster_avoid(ow, party, party.x, party.y, Goal.BUY_FOOD, living)
        ctrl._ow_turn = turn
        ctrl._trip_drive(sm, ow, gmap, party, party.x, party.y, 0, dest)
        dx, dy = key_to_step[keys[-1]]
        party.x, party.y = party.x + dx, party.y + dy
    assert (party.x, party.y) == (7, 44)


def test_town_12_wants_what_its_gate_wants():
    """Batch 8d3aef0 seeds 113 and 119: at the gate (30, 2), beside the
    Exotic dig site, the island rule held resurrection back and the party
    went in for gems; inside town 12 the rule didn't apply, RESURRECT_DEAD
    walked it out, and in and out it went for ~28,000 steps."""
    from py_exodus.constants import Status

    party = _make_party(level=5, x=30, y=2)
    for m in party.members:
        m.food, m.gold = 255, 0
    party.members[0].gold = 537
    party.members[2].hp = 0
    party.members[2].status = Status.DEAD
    outside = evaluate_goal(party, 0)
    assert outside != Goal.RESURRECT_DEAD
    party.x, party.y = 1, 32  # inside town 12
    assert evaluate_goal(party, 12) == outside


def test_chest_detour_limit_is_a_walk_not_a_straight_line(pygame_setup, asset_mgr):
    """Batch 8d3aef0 seed 111: on the way to its frigate at (17, 11), a
    chest at (18, 9) four tiles off but ten to walk pulled the party west to
    (15, 11), one past the limit, where the trip led back east; ~11,000
    steps between the two."""
    party = _make_party(level=5, x=16, y=11)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25  # APPAR UNEM: chests are safe
    assert not AutoPlayController(enabled=True)._chest_too_risky(party)
    party.dynamic_objects = [{"tile": "chest", "x": 18, "y": 9}]
    party.objects_map_id = 0
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    called = []
    ctrl._move_toward = lambda _sm, _g, _p, _pos, goals: called.append(set(goals)) or 0
    ctrl._step_overworld(sm, ow, party, 16, 11, Goal.DIG_EXOTICS)
    assert {(18, 9)} not in called


def test_pirate_lanes_dont_keep_the_party_off_its_moongate(pygame_setup, asset_mgr):
    """Batch 0442fe7 seed 125: a pirate at (57, 48) had lanes over moongate
    1 at (57, 46) and over (57, 45), its one open neighbour from the north.
    The party waited two tiles off for ~2,500 steps and starved with 974
    gold. Through the gate the threat is gone."""
    from py_exodus.autoplay.controller import _DIR_TO_KEY
    from py_exodus.autoplay.trip import Leg

    party = _make_party(level=12, x=57, y=44)
    party.moon_phase = 2  # gate 1 -> 3 opens next phase
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    assert (gmap.moongates[1].x, gmap.moongates[1].y) == (57, 46)
    ow.creatures = [_pirate(57, 48)]
    living = list(party.members)
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(gmap, party, ow.creatures)
    assert ctrl._threats.unsafe_end((57, 45))
    ctrl._overworld_avoid = ctrl._monster_avoid(ow, party, 57, 44, Goal.BUY_FOOD, living)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    leg = Leg(Transport.FOOT, (57, 46), "GATE", gate_src=1, gate_dest=3)
    ctrl._drive_gate(sm, ow, gmap, party, (57, 44), leg)
    assert keys and keys[-1] == _DIR_TO_KEY[Direction.SOUTH]  # to (57, 45), beside the gate


def test_a_hurt_party_waits_a_little_at_the_gate_then_walks_in_under_fire(pygame_setup, asset_mgr):
    """User 2026-12-15 (discovery seed 99219's moment, played by hand): a
    hurt party stood a few steps from Castle British, out of a pirate's
    fire, until it starved with 959 gold. "Walking straight into the battle
    risks death, but standing in one place and starving guarantees it": it
    gives the ship a few turns to move off, then goes in."""
    from py_exodus.autoplay.controller import _GATE_LANE_WAIT, _KEY_TO_DIR

    party = _make_party(level=3, x=9, y=43)
    for m in party.members:
        m.hp = max(1, m.max_hp // 5)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(ctrl._lane_guard(_sm, key)) or 0
    dest = Destination(frozenset({(7, 44)}), Transport.FOOT, "food")
    living = list(party.members)
    ow.creatures = [_pirate(5, 44), _pirate(5, 43)]  # both rows to the gate
    for turn in range(_GATE_LANE_WAIT + 12):
        if (party.x, party.y) == (7, 44):
            break
        ctrl._threats = compute_threats(gmap, party, ow.creatures)
        ctrl._overworld_avoid = ctrl._monster_avoid(ow, party, party.x, party.y, Goal.BUY_FOOD, living)
        ctrl._trip_drive(sm, ow, gmap, party, party.x, party.y, 0, dest)
        d = _KEY_TO_DIR.get(keys[-1])
        if d is not None:
            party.x, party.y = party.x + d.dx, party.y + d.dy
    assert (party.x, party.y) == (7, 44)
    assert turn >= _GATE_LANE_WAIT  # not at once: the ship may move off


def test_lane_escape_leaves_the_last_steps_into_town_to_the_trip(pygame_setup, asset_mgr):
    """Batch 0442fe7 seed 128: beside the town gate at (7, 44), the escape
    stepped off a pirate's lane at (8, 44) to (8, 45) and the trip stepped
    back, ~2,600 steps, until the party starved with 884 gold."""
    party = _make_party(level=5, x=8, y=44)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ow.creatures = [_pirate(5, 44)]
    th = compute_threats(gmap, party, ow.creatures)
    assert th.unsafe_end((8, 44))
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = th
    dest = Destination(frozenset({(7, 44)}), Transport.FOOT, "food")
    ctrl._replan(gmap, party, ow, 0, (8, 44), Transport.FOOT, dest)
    assert ctrl._trip is not None and ctrl._trip.legs[0].action == "ARRIVE"
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    assert ctrl._threat_escape(sm, ow, party, 8, 44) is None
    assert not keys


def test_lane_escape_leaves_a_party_on_the_town_gate_to_enter(pygame_setup, asset_mgr):
    """Batch 5900eb7 seed 3: on Moon's gate in a pirate's lane the escape
    stepped off, the trip stepped back on, and the party never entered:
    wiped at step 13,963 under cannon fire."""
    party = _make_party(level=5, x=8, y=44)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ow.creatures = [_pirate(5, 44)]
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(gmap, party, ow.creatures)
    dest = Destination(frozenset({(7, 44)}), Transport.FOOT, "food")
    ctrl._replan(gmap, party, ow, 0, (8, 44), Transport.FOOT, dest)
    assert ctrl._trip is not None and ctrl._trip.legs[0].action == "ARRIVE"
    party.x = 7  # the trip's step onto the gate
    assert ctrl._threats.unsafe_end((7, 44))
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    assert ctrl._threat_escape(sm, ow, party, 7, 44) is None
    assert not keys


def test_town_gate_exception_doesnt_cut_off_a_pirate_hunt(pygame_setup, asset_mgr):
    """Batch 2eacc2d seeds 131-138: one step from Death Gulch's gate, the
    last-steps-into-town exception returned before a strong party's pirate
    hunt; at the gate the hunt stepped south, at (56, 32) the trip stepped
    north, thousands of times (seed 137 starved there with 822 gold)."""
    from py_exodus.autoplay.controller import _DIR_TO_KEY

    party = _make_party(level=25, x=56, y=32)
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    ow.creatures = [_pirate(55, 36)]
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._strong_vs_pirates(party)
    ctrl._threats = compute_threats(gmap, party, ow.creatures)
    dest = Destination(frozenset({(56, 31)}), Transport.FOOT, "death_gulch")
    ctrl._replan(gmap, party, ow, 0, (56, 32), Transport.FOOT, dest)
    assert ctrl._trip is not None and ctrl._trip.legs[0].action == "ARRIVE"
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    ctrl._threat_escape(sm, ow, party, 56, 32)
    assert keys and keys[-1] == _DIR_TO_KEY[Direction.SOUTH]


def test_a_ship_doesnt_sheer_off_from_land_monsters(pygame_setup, asset_mgr):
    """Batch db59b20 seed 145: a level-25 party sailing for food dodged an
    orc ashore three tiles off, back and forth by (5, 40)/(5, 41) for ~4,600
    steps, and starved with 5,781 gold. Nothing ashore can follow a ship."""
    from py_exodus.ui.renderer import can_move_to

    party = _make_party(level=25, x=5, y=41, transport=Transport.SHIP)
    party.wind_direction = Direction.NORTH
    sm, ow = _overworld(asset_mgr, party)
    gmap = ow.game_map
    assert can_move_to(gmap, 5, 41, transport=Transport.SHIP, party=party)
    land = next(
        (x, y)
        for x in range(0, 12)
        for y in range(36, 47)
        if abs(x - 5) + abs(y - 41) == 3 and can_move_to(gmap, x, y, transport=Transport.FOOT, party=party)
    )
    ow.creatures = [{"tile_name": "orc", "tile": "orc", "x": land[0], "y": land[1]}]
    ctrl = AutoPlayController(enabled=True)
    ctrl._threats = compute_threats(gmap, party, ow.creatures)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    ctrl._evade_or_rest(sm, ow, gmap, party, 5, 41, Goal.BUY_FOOD, list(party.members), 0)
    assert not keys


def test_a_strong_party_doesnt_dodge_dragon_breath(pygame_setup, asset_mgr):
    """Batch dbeb0c9 seed 159: a level-25 party at full strength hopped
    between (53, 29) and (53, 30) in a dragon's range, the escape unable to
    close on it, until it wiped. Strong parties fight dragons; weak ones
    still keep out of their lanes."""
    for level, dodges in ((25, False), (5, True)):
        party = _make_party(level=level, x=53, y=30)
        sm, ow = _overworld(asset_mgr, party)
        ow.creatures = [{"tile_name": "dragon", "tile": "dragon", "x": 53, "y": 27}]
        ctrl = AutoPlayController(enabled=True)
        keys: list[int] = []
        ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
        ctrl._threat_escape(sm, ow, party, 53, 30)
        assert bool(keys) is dodges, level


def test_chest_pickup_ignores_chests_it_cannot_route_to(pygame_setup, asset_mgr):
    """Batch 493f49a seed 164: grinding at (44, 20), a dropped chest at
    (14, 18) lay inside a firing lane (in the avoid set). A plain path check
    called it reachable, the move couldn't route to it and fell back east,
    from one tile west it could; the party paced (44..48, 20) for ~10,000
    steps without a fight and starved."""
    party = _make_party(level=10, x=44, y=20)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25
    party.dynamic_objects = [{"tile": "chest", "x": 14, "y": 18}]
    party.objects_map_id = 0
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    lane = {(11, 13), (11, 16), (11, 19), (12, 14), (12, 16), (12, 18), (14, 13), (14, 14),
            (14, 18), (14, 19), (16, 14), (16, 16), (16, 18), (17, 13), (17, 16), (17, 19)}
    ctrl._monster_avoid = lambda *_a, **_k: set(lane)
    called: list[set] = []
    ctrl._move_toward = lambda _sm, _g, _p, _pos, goals: called.append(set(goals)) or 0
    ctrl._step_overworld(sm, ow, party, 44, 20, Goal.GRIND_AND_LEVEL)
    assert not any((14, 18) in g for g in called)


def test_a_member_with_no_food_and_no_gold_grinds_instead_of_a_dungeon():
    """Batch cab7a2a seeds 170, 172: one member at 0 food, 7 gold (too
    little for food); inside dungeon 17 the starving exit turned the party
    round, outside the marks sent it back in, ~75,000 steps each."""
    from py_exodus.autoplay import batch

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.gold = 15, 86, 0
        m.max_hp = m.hp = 1550  # the deep-mark gate reads max HP too (item 3)
        m.marks, m.cards = [1, 0, 0, 0], [0, 0, 0, 0]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        m.gems, m.torches = 8, 4
    party.members[0].gold = 7
    assert evaluate_goal(party, 0) == Goal.GET_REMAINING_MARKS
    party.members[2].food = 0
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL


def test_a_broke_starving_party_grinds_instead_of_the_mark_of_kings():
    """Batch 70f6d9f seed 266: level 5, no Mark of Kings, 0 food and 0 gold;
    in and out of Dardin's Pit for 180,000 steps."""
    party = readied_party()
    for m in party.members:
        m.level, m.food, m.gold = 5, 86, 0
        m.marks, m.cards = [0, 0, 0, 0], [0, 0, 0, 0]
        m.torches = 4
    assert evaluate_goal(party, 0) == Goal.GET_MARK_KINGS
    party.members[2].food = 0
    assert evaluate_goal(party, 0) == Goal.GRIND_AND_LEVEL


def test_a_hurt_party_doesnt_cross_the_map_for_chests(pygame_setup, asset_mgr):
    """User run 2026-11-23: grinding, chests anywhere on the map came before
    resting; a level 9-16 party walked from chest to chest, fighting on the
    way, down from full HP to a wipe (skeletons finished it) with 1,500
    gold. Hurt, it takes only the chests a few steps off."""
    party = _make_party(level=10, x=44, y=20)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25
    party.dynamic_objects = [{"tile": "chest", "x": 44, "y": 12}]  # 8 steps north
    party.objects_map_id = 0
    sm, ow = _overworld(asset_mgr, party)
    ow.creatures = []
    for hurt, chased in ((False, True), (True, False)):
        for m in party.members:
            m.hp = m.max_hp // 2 if hurt else m.max_hp
        ctrl = AutoPlayController(enabled=True)
        called: list[set] = []
        ctrl._move_toward = lambda _sm, _g, _p, _pos, goals: called.append(set(goals)) or 0
        ctrl._step_overworld(sm, ow, party, 44, 20, Goal.GRIND_AND_LEVEL)
        assert any((44, 12) in g for g in called) is chased, hurt


def test_errands_pick_up_a_dropped_chest_unless_it_is_an_emergency(pygame_setup, asset_mgr):
    """User rule 2026-11-23: a dropped chest is two moves; take it unless
    that courts catastrophe. Errands take it; not a poisoned member near
    death on the way to the cure, nor a badly hurt party with a monster
    closing in."""
    from py_exodus.constants import Status

    def chases(goal, setup=None, creatures=()):
        party = _make_party(level=10, x=44, y=20)
        cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
        cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25
        party.dynamic_objects = [{"tile": "chest", "x": 44, "y": 17}]  # 3 steps north
        party.objects_map_id = 0
        if setup:
            setup(party)
        sm, ow = _overworld(asset_mgr, party)
        ow.creatures = list(creatures)
        ctrl = AutoPlayController(enabled=True)
        called: list[set] = []
        ctrl._move_toward = lambda _sm, _g, _p, _pos, goals: called.append(set(goals)) or 0
        ctrl._step_overworld(sm, ow, party, 44, 20, goal)
        return any((44, 17) in g for g in called)

    def poisoned_near_death(p):
        p.members[0].status = Status.POISONED
        p.members[0].hp = 20

    def badly_hurt(p):
        for m in p.members:
            m.hp = m.max_hp // 4

    assert chases(Goal.BUY_FOOD)
    assert chases(Goal.RESURRECT_DEAD)
    assert chases(Goal.CURE_POISON)
    assert not chases(Goal.CURE_POISON, poisoned_near_death)
    orc = {"tile_name": "orc", "tile": "orc", "x": 44, "y": 25}
    assert chases(Goal.BUY_FOOD, badly_hurt)  # nothing near: still two moves
    assert not chases(Goal.BUY_FOOD, badly_hurt, [orc])


def test_a_ship_goes_ashore_for_a_chest_its_fight_dropped(pygame_setup, asset_mgr):
    """User rule 2026-11-23: a chest dropped ashore by a fight from the
    ship is worth the turns to leave, open it and board again, unless sea
    monsters are about."""
    from py_exodus.ui.renderer import can_move_to

    for squid, lands in ((False, True), (True, False)):
        party = _make_party(level=10, x=5, y=41, transport=Transport.SHIP)
        party.wind_direction = Direction.NORTH
        cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
        cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25
        sm, ow = _overworld(asset_mgr, party)
        gmap = ow.game_map
        shore = next(
            (x, y)
            for x, y in ((4, 41), (6, 41), (5, 40), (5, 42), (3, 41), (7, 41), (5, 39), (5, 43))
            if can_move_to(gmap, x, y, transport=Transport.FOOT, party=party)
        )
        party.dynamic_objects = [{"tile": "chest", "x": shore[0], "y": shore[1]}]
        party.objects_map_id = 0
        ow.creatures = [{"tile_name": "squid", "tile": "squid", "x": 5, "y": 44}] if squid else []
        ctrl = AutoPlayController(enabled=True)
        keys: list[int] = []
        ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
        ctrl._step_overworld(sm, ow, party, 5, 41, Goal.GRIND_AND_LEVEL)
        heading = ctrl._trip is not None and ctrl._trip.dest.label == "chest"
        assert heading is lands, (squid, keys)
        if lands:
            assert ctrl._trip.dest.tiles == frozenset({shore})
            assert any(leg.action == "X" for leg in ctrl._trip.legs)


def _montor_east_armour(asset_mgr, monkeypatch, merchants):
    """Party at Montor East's armour stand (35,12) wanting an armour upgrade,
    with the shop's two merchants at ``merchants`` on the row behind the
    counter (they wander along it)."""
    from py_exodus.autoplay.equipment import ShopUpgrade
    from py_exodus.screens.town import TownScreen

    party = _make_party(level=3, gold=500)
    monkeypatch.setattr(controller_mod, "evaluate_goal", lambda *a, **k: Goal.OUTFIT)
    monkeypatch.setattr(
        controller_mod, "best_shop_upgrade",
        lambda *a, **k: ShopUpgrade(member_idx=1, kind="armor", item_letter="c",
                                    price=195, dawn_only=False, rank_gain=1),
    )
    monkeypatch.setattr(AutoPlayController, "_maybe_manage_gear", lambda *a, **k: None)
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ts = TownScreen(party=party, asset_mgr=asset_mgr, map_id=8, start_x=35, start_y=12)
    sm.set_screen(ts)
    shop = [n for n in ts.game_map.npcs if n.tile_name == "merchant" and n.y == 10 and n.x >= 33]
    assert len(shop) == 2
    # The town's people start where a roll puts them: a passer-by on the
    # counter's row would stand in the way, so only the merchants stay near.
    ts.game_map.npcs = [
        n for n in ts.game_map.npcs
        if n in shop or not (32 <= n.x <= 41 and 10 <= n.y <= 14)
    ]
    for n, (x, y) in zip(shop, merchants):
        n.x, n.y = x, y
    return sm, ts


def _clear_lane(ts) -> list:
    """Nobody on the shop floor in front of the counter; those taken off it."""
    lane = [n for n in ts.game_map.npcs if 34 <= n.x <= 39 and 11 <= n.y <= 13]
    for n in lane:
        ts.game_map.npcs.remove(n)
    return lane


@pytest.mark.parametrize("seed", range(5))
def test_shop_transacts_only_with_a_merchant_across_the_counter(
    pygame_setup, asset_mgr, monkeypatch, seed
):
    """User report (2026-11-23): Montor East's Ace Armour has two merchants
    who wander along their counter, and autoplay Transacted north across
    the fixed stand to nobody. It walks along the counter to the spot
    facing a merchant first, and Transacts only when one is there."""
    random.seed(seed)
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(37, 10), (38, 10)])
    _clear_lane(ts)
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._shop_spot(ts.game_map, (35, 12), (35, 12)) == (37, 12)
    for step in range(60):
        merchants = {(n.x, n.y) for n in ts.game_map.npcs if n.tile_name == "merchant"}
        x, y = ts.avatar_x, ts.avatar_y
        key = ctrl.step(sm)
        assert step > 0 or key == pygame.K_RIGHT
        if key == pygame.K_t:
            assert ctrl._talk_dir_key == pygame.K_UP and (x, y - 2) in merchants
            return
    pytest.fail("never reached a merchant")


def test_shop_walks_around_someone_in_the_way(pygame_setup, asset_mgr, monkeypatch):
    """A townsperson between the party and the spot facing the merchant:
    autoplay steps around, and does not Transact across the empty stand."""
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(37, 10), (38, 10)])
    _clear_lane(ts)
    walker = next(n for n in ts.game_map.npcs if n.tile_name != "merchant")
    walker.x, walker.y = 36, 12
    assert AutoPlayController(enabled=True).step(sm) == pygame.K_DOWN


def test_shop_waits_while_someone_stands_before_the_merchant(pygame_setup, asset_mgr, monkeypatch):
    """The one spot facing a merchant is taken: autoplay on the stand passes
    the turn, and does not Transact across the empty counter (user
    2026-12-21); once the merchant is across, it talks."""
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(36, 10), (39, 10)])
    _clear_lane(ts)
    walker = next(n for n in ts.game_map.npcs if n.tile_name != "merchant")
    walker.x, walker.y = 36, 12
    ctrl = AutoPlayController(enabled=True)
    assert ctrl.step(sm) == pygame.K_SPACE
    for n, (x, y) in zip([n for n in ts.game_map.npcs if n.tile_name == "merchant" and n.y == 10 and n.x >= 33],
                         [(35, 10), (39, 10)]):
        n.x, n.y = x, y
    assert ctrl.step(sm) == pygame.K_t


def test_shop_stops_waiting_for_a_merchant_who_is_gone(pygame_setup, asset_mgr, monkeypatch):
    """The wait is bounded: then it Transacts, and the errand's own count of
    failed talks ends the visit (Grey's weapon shop with no keeper)."""
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(37, 10), (38, 10)])
    ts.game_map.npcs = [n for n in ts.game_map.npcs if n.tile_name != "merchant"]
    _clear_lane(ts)
    ctrl = AutoPlayController(enabled=True)
    keys = [ctrl._shop_talk(sm, ts.game_map, 35, 12) for _ in range(ctrl._TOWN_WAIT_LIMIT + 2)]
    assert keys == [pygame.K_SPACE] * ctrl._TOWN_WAIT_LIMIT + [pygame.K_t] * 2


def test_discovery_deals_with_a_shopkeeper_over_the_counter_only(pygame_setup, asset_mgr):
    """Britain's pub can be walked into behind its counter; a talk from
    there buys nothing."""
    from py_exodus.screens.town import TownScreen

    ts = TownScreen(party=_make_party(level=3, gold=500), asset_mgr=asset_mgr, map_id=3)
    gm = ts.game_map
    keeper = next(n for n in gm.npcs if (n.x, n.y) == (17, 14))
    spots = AutoPlayController._disc_spots(gm, keeper.x, keeper.y, shop=True)
    assert spots and all(gm.get_tile(x + d.dx, y + d.dy).rule == "signs" for (x, y), d in spots.items())
    assert len(AutoPlayController._disc_spots(gm, keeper.x, keeper.y)) > len(spots)


def test_shop_transacts_at_once_when_the_merchant_is_across(pygame_setup, asset_mgr, monkeypatch):
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(35, 10), (38, 10)])
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._shop_spot(ts.game_map, (35, 12), (35, 12)) == (35, 12)
    assert ctrl.step(sm) == pygame.K_t
    assert ctrl._talk_dir_key == pygame.K_UP


def test_shop_spot_stays_on_its_own_counter(pygame_setup, asset_mgr, monkeypatch):
    """With both armour merchants gone from the counter, the stand doesn't
    reach for the weapon shop's merchants behind the next counter over:
    it keeps the stand (and waits for one to wander back)."""
    sm, ts = _montor_east_armour(asset_mgr, monkeypatch, [(50, 50), (51, 50)])
    ctrl = AutoPlayController(enabled=True)
    assert ctrl._shop_spot(ts.game_map, (35, 12), (35, 12)) == (35, 12)


def test_planner_guild_towns_match_the_controller():
    from py_exodus.autoplay.planner import GUILD_TOWN_IDS

    assert GUILD_TOWN_IDS == frozenset(controller_mod._GUILD_TOWNS)


def _spread_gold(party, total: int) -> None:
    """``total`` gold spread evenly over the members, as a return trip's
    budget (planner.RETURN_TRIP_MAX_GOLD) is held: one purse stops at 9999."""
    n = len(party.members)
    for i, m in enumerate(party.members):
        m.gold = total // n + (1 if i < total % n else 0)


def _all_cards_party(level=25, keys=4, gold=2000):
    from py_exodus.autoplay import batch

    party = readied_party()
    for m in party.members:
        m.level, m.food, m.keys, m.gold = level, 300, 0, 0
        m.marks, m.cards = [1, 1, 1, 1], [1, 1, 1, 1]
        m.weapon, m.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
    party.members[0].keys = keys
    party.members[0].gold = gold
    return party


def test_a_raid_for_a_return_trip_ends_clear_of_the_trip_line(pygame_setup):
    """User live trace 2026-11-23 (trace_20261123-060407, steps ~99,000-
    122,000): the raid stopped at exactly the trip's gold, which counts the
    food still to buy, so each step eaten put the party back under it: in
    and out of Death Gulch for ~100 gold and a key, then to Grey for that
    key (the raids are in dungeons since 2026-12-09; the margin stays). A raid ends far enough over that the walk to the guild, the shop
    and the whirlpool can't drop it back under."""
    from py_exodus.autoplay.planner import (
        RAID_GOLD_CAP, RETURN_TRIP_MAX_GOLD, raid_gold_target, return_trip_gold,
    )

    party = _all_cards_party(keys=7)
    for m in party.members:
        m.food = 200
    _spread_gold(party, raid_gold_target(party, RAID_GOLD_CAP))
    assert party.gold <= RETURN_TRIP_MAX_GOLD
    for m in party.members:
        m.food = 120  # a long walk later
    assert party.gold >= return_trip_gold(party)
    assert evaluate_goal(party, 0) == Goal.BUY_KEYS  # for the trip, then sail


def test_exodus_gate_waits_for_full_hp_and_mp(pygame_setup, asset_mgr):
    """User 2026-11-23: at Castle Exodus's gate, heal everyone to full HP
    and wait for every caster's MP to fill before going in (nothing rests
    inside the castle)."""
    from py_exodus.autoplay import batch

    party = readied_party()
    for m in party.members:
        m.level, m.food = 25, 300
        m.hp = m.max_hp = 1500
        m.max_mp, m.mp = 50, 50
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ow = OverworldScreen(party=party, asset_mgr=asset_mgr, random_encounters=False)
    sm.set_screen(ow)
    ctrl = AutoPlayController(enabled=True)
    _dest, enter = ctrl._portal_dest(sm, ow, {(10, 53)}, "exodus")

    party.members[1].hp = 1400  # hurt: the healer casts on them
    assert enter() == pygame.K_c
    healer = next(i + 1 for i, m in enumerate(party.members) if m.profession == Profession.CLERIC)
    assert "".join(chr(k) for k in ctrl._key_queue if k < 256).startswith(f"{healer}c2")
    ctrl._key_queue.clear()

    party.members[1].hp = 1500
    party.members[3].mp = 30  # full HP, a caster short of MP: wait
    assert enter() == pygame.K_SPACE

    party.members[3].mp = 50
    assert enter() == pygame.K_e  # topped up: in

    for m in party.members:  # no healer MP left: wait for it
        m.mp = 0 if m.max_mp else m.mp
    party.members[1].hp = 1400
    assert enter() == pygame.K_SPACE


def test_autoplay_answers_the_lairware_hand_prompts(pygame_setup, asset_mgr):
    """LW HandEquip (UltimaMain.c:1744-1944) asks F,G,E,W,A and the item
    letter after the two members; autoplay answers them for its transfer."""
    from py_exodus.autoplay.equipment import hand_offer

    p = _make_party(level=8)
    giver = p.members[0]
    giver.weapons.clear()
    giver.armors.clear()
    giver.armors[ArmorType.PLATE] = 1
    for m in p.members[1:]:
        m.armors.clear()
        m.armor = ArmorType.CLOTH
    t = hand_offer(p)
    assert t is not None
    assert t[2] == ("a", "e")
    sm, ow = _overworld(asset_mgr, p)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(6):
        ctrl.step(sm)
        if p.members[t[1] - 1].armors.get(ArmorType.PLATE, 0) or p.members[t[1] - 1].armor == ArmorType.PLATE:
            break
    taker = p.members[t[1] - 1]
    assert taker.armors.get(ArmorType.PLATE, 0) == 1 or taker.armor == ArmorType.PLATE


def test_a_kept_spare_bow_doesnt_block_the_members_armour_hand_off():
    """Review of 42a1142: hand_offer's spare-Bow skip ended the
    member's turn, so armour it carried spare was never handed on. The Bow
    stays; the pick goes on to the armour, and the H answers name it."""
    from py_exodus.autoplay.equipment import hand_offer

    p = _make_party(level=25, weapon=WeaponType.EXOTIC, armor=ArmorType.EXOTIC)
    fighter = p.members[1]
    assert fighter.profession == Profession.FIGHTER
    fighter.weapons[WeaponType.BOW] = 1
    fighter.armors[ArmorType.CHAIN] = 1
    for m in (p.members[0], p.members[2], p.members[3]):
        m.weapons.clear()
        m.weapons[WeaponType.DAGGER] = 1
        m.weapon = WeaponType.DAGGER
        m.armors.clear()
        m.armors[ArmorType.CLOTH] = 1
        m.armor = ArmorType.CLOTH
    t = hand_offer(p)
    assert t is not None and t[0] == 2
    assert t[2] == ("a", chr(ord("a") + list(ArmorType).index(ArmorType.CHAIN)))


def test_autoplay_answers_the_rod_for_each_member_without_s(pygame_setup, monkeypatch):
    """LairWare dungeonmech (UltimaDngn.c:300-318; user ruling 2026-11-25,
    ledger D-12): standing on a mark, every command asks "who will touch?"
    and marks one member. S is not a dungeon command (UltimaDngn.c:152).
    Autoplay answers the rod with each member still unmarked (passing a
    turn to be asked again) and never presses S."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay import controller as ctl
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m in party.members:
        m.food = 300
        m.hp = m.max_hp = 400
    ds, dmap = _room_dungeon(party, x=5, y=2)
    dmap.set_tile(5, 2, 0, DungeonTile.MARK_FIRE)  # 5 & 3 == 1: Fire
    ds.state.random_encounters_enabled = False
    monkeypatch.setattr(ctl, "evaluate_goal", lambda *_a, **_k: Goal.GET_REMAINING_MARKS)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    keys: list[int] = []
    real_emit = ctrl._emit_key
    ctrl._emit_key = lambda _sm, key, **kw: keys.append(key) or real_emit(_sm, key, **kw)
    for _ in range(16):
        if all(m.marks[1] for m in party.members):
            break
        ctrl.step(sm)
    assert all(m.marks[1] for m in party.members)
    assert pygame.K_s not in keys


def test_autoplay_leaves_a_fountain_prompt(pygame_setup):
    """UltimaDngn.c:228-234: the fountain asks again after each drink until
    a key that is not 1-4. Autoplay drinks nothing: it answers with Esc, so
    the walk goes on."""
    from py_exodus.autoplay import batch
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m in party.members:
        m.food = 300
    ds, dmap = _room_dungeon(party, x=4, y=2)
    dmap.set_tile(4, 2, 0, DungeonTile.FOUNTAIN_ACID)
    ds.state.random_encounters_enabled = False
    ds.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" "))
    assert "drink" in ds.text_log.current_prompt.lower()
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    hp = [m.hp for m in party.members]
    ctrl.step(sm)
    assert not ds.text_log.is_waiting_for_input
    assert [m.hp for m in party.members] == hp


def test_autoplay_does_not_light_a_torch_on_the_strange_wind(pygame_setup, monkeypatch):
    """UltimaDngn.c:280-283 (dungeonmech after every command, ledger D-12):
    on the strange wind every command puts the torch out (``gTorch = 0``).
    Lighting one there wastes it; autoplay steps off first."""
    from py_exodus.autoplay import batch
    from py_exodus.autoplay import controller as ctl
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m in party.members:
        m.food = 300
    party.members[0].torches = 5
    ds, dmap = _room_dungeon(party, x=4, y=2)
    dmap.set_tile(4, 2, 0, DungeonTile.WIND_TRAP)
    ds.state.random_encounters_enabled = False
    ds.state.torchtime = 0
    monkeypatch.setattr(ctl, "evaluate_goal", lambda *_a, **_k: Goal.GET_REMAINING_MARKS)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    torches = sum(m.torches for m in party.members)
    keys: list[int] = []
    ctrl._emit_key = lambda _sm, key, **_kw: keys.append(key) or 0
    ctrl._step_dungeon(sm, ds)
    assert keys and keys[-1] not in (pygame.K_i, pygame.K_c)
    assert sum(m.torches for m in party.members) == torches


# --- The red-hot rod only when it's safe (user 2026-11-25) -----------------------
#
# LairWare dungeonmech case 5 (UltimaDngn.c:300-318): the member who touches
# the rod gets the mark and ``HPSubtract(chnum, 50)``. Autoplay touches only
# with a member left at half health or better after the burn
# (hp - 50 >= max_hp // 2); a Cleric/Druid (or Paladin, for Sanctu) heals a
# member who falls short first; with no safe member and no heal it steps off
# and leaves the mark for later (rest first, then come back).


def _rod_setup(monkeypatch, hps, cleric_mp=0, cleric_max_mp=99, food=300, healer=None):
    from py_exodus.autoplay import batch
    from py_exodus.autoplay import controller as ctl
    from py_exodus.world.map import DungeonTile

    party = readied_party()
    for m, hp in zip(party.members, hps):
        m.food = food
        m.max_hp = 400
        m.hp = hp
        m.mp = 0
    if healer is not None:
        party.members[2].profession = healer
    party.members[2].max_mp = cleric_max_mp
    party.members[2].mp = cleric_mp
    ds, dmap = _room_dungeon(party, x=5, y=2)
    dmap.set_tile(5, 2, 0, DungeonTile.MARK_FIRE)  # 5 & 3 == 1: Fire
    ds.state.random_encounters_enabled = False
    monkeypatch.setattr(ctl, "evaluate_goal", lambda *_a, **_k: Goal.GET_REMAINING_MARKS)
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(ds)
    ctrl = AutoPlayController(enabled=True)
    return party, ds, sm, ctrl


def _run_rod(party, ds, sm, ctrl, steps, until_marked=False):
    """Step autoplay; return (positions, burns) where a burn records the
    member's HP just before the rod marked it."""
    positions, burns = [], []
    for _ in range(steps):
        if until_marked and all(m.marks[1] for m in party.members):
            break
        before = [(m.marks[1], m.hp) for m in party.members]
        ctrl.step(sm)
        positions.append((ds.state.x, ds.state.y, ds.state.z))
        for m, (mark, hp) in zip(party.members, before):
            if m.marks[1] and not mark:
                burns.append((m.name, hp, m.max_hp))
    return positions, burns


def test_autoplay_never_burns_a_member_below_half_health(pygame_setup, monkeypatch):
    """Safe members are touched; the one at 240/400 (190 after the burn,
    under half) is not, with no healer's MP to fix it."""
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 240])
    _, burns = _run_rod(party, ds, sm, ctrl, 40)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert [m.marks[1] > 0 for m in party.members] == [True, True, True, False]
    assert party.members[3].hp == 240


def test_autoplay_steps_off_an_unsafe_rod_and_does_not_come_back(pygame_setup, monkeypatch):
    """No safe member, no heal, and waiting can't help (no healer's MP
    to regain; 130 HP short is about 130 rations of regen, with 30): leave
    the rod and carry on, without stepping back on (no loop)."""
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [120, 120, 120, 120], cleric_max_mp=0, food=30)
    positions, burns = _run_rod(party, ds, sm, ctrl, 30)
    assert burns == []
    assert positions[-1] != (5, 2, 0)
    first_off = next(i for i, p in enumerate(positions) if p != (5, 2, 0))
    assert (5, 2, 0) not in positions[first_off:]
    assert [m.hp for m in party.members] == [120, 120, 120, 120]


def test_autoplay_heals_with_sanctu_then_touches(pygame_setup, monkeypatch):
    """A Cleric with the MP heals the short member first (Sanctu, C), then
    the member touches; nobody is ever burnt below half."""
    import random

    random.seed(7)
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 240], cleric_mp=40)
    _, burns = _run_rod(party, ds, sm, ctrl, 60)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert all(m.marks[1] for m in party.members)
    assert any("SANCTU" in line for line in ds.text_log.history)


def test_autoplay_uses_sanctu_mani_for_a_big_gap(pygame_setup, monkeypatch):
    """A big gap (over Sanctu's 30) with 50 MP: Sanctu Mani (K) first."""
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 100], cleric_mp=60)
    _, burns = _run_rod(party, ds, sm, ctrl, 60)
    assert any("SANCTU MANI" in line for line in ds.text_log.history)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns


# --- Fix round (review of 5d31f3f..6a80656): wait on the rod when it helps ------
#
# Party.age (LairWare Routine6E35 mana/heal ticks): off Sosaria every 4th
# turn is a tick: mana +1 (Druid +2) to the cap, and every 10th tick +1 HP.
# Standing on the rod rolls no encounter (dungeonmech acts instead), so a
# party that can recover in place waits there (Space, Esc the rod).


def test_autoplay_waits_on_the_rod_for_the_healers_mp(pygame_setup, monkeypatch):
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 230], cleric_mp=0)
    positions, burns = _run_rod(party, ds, sm, ctrl, 300, until_marked=True)
    assert set(positions) == {(5, 2, 0)}
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert all(m.marks[1] for m in party.members)


def test_autoplay_waits_on_the_rod_for_hp_regen(pygame_setup, monkeypatch):
    """No healer at all, 1 HP short and well fed: regen gets there."""
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 249], cleric_max_mp=0)
    positions, burns = _run_rod(party, ds, sm, ctrl, 300, until_marked=True)
    assert set(positions) == {(5, 2, 0)}
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert all(m.marks[1] for m in party.members)


def test_autoplay_druid_heals_through_wizard_or_cleric(pygame_setup, monkeypatch):
    """A Druid is asked "Wizard or Cleric?" (UltimaSpellCombat.c:73-76,
    125-136) and answers C, then Sanctu."""
    party, ds, sm, ctrl = _rod_setup(
        monkeypatch, [400, 400, 400, 240], cleric_mp=40, healer=Profession.DRUID
    )
    _, burns = _run_rod(party, ds, sm, ctrl, 60)
    assert any("SANCTU" in line for line in ds.text_log.history)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert all(m.marks[1] for m in party.members)


def test_autoplay_paladin_heals_with_sanctu(pygame_setup, monkeypatch):
    party, ds, sm, ctrl = _rod_setup(
        monkeypatch, [400, 400, 400, 240], cleric_mp=40, healer=Profession.PALADIN
    )
    _, burns = _run_rod(party, ds, sm, ctrl, 60)
    assert any("SANCTU" in line for line in ds.text_log.history)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert all(m.marks[1] for m in party.members)


def test_autoplay_does_not_wait_on_the_rod_while_starving(pygame_setup, monkeypatch):
    """A healer's MP would come back, but a member at 5 rations leaves."""
    party, ds, sm, ctrl = _rod_setup(monkeypatch, [400, 400, 400, 230], cleric_mp=0, food=5)
    positions, burns = _run_rod(party, ds, sm, ctrl, 24)
    assert all(hp - 50 >= mx // 2 for _n, hp, mx in burns), burns
    assert not party.members[3].marks[1]
    assert positions[-1] != (5, 2, 0)


def test_ambrosia_ship_sails_for_the_dexterity_shrine_through_the_water_door(
    pygame_setup, asset_mgr, monkeypatch
):
    """User live trace 2026-11-25 (trace_20261125-184644, steps 67,342-69,602
    and 97,618-98,243): on a captured ship at (17, 58), bound for the
    Dexterity shrine, autoplay passed ~2,260 and ~620 steps. The sea route
    east goes through the locked water door at (39, 61); the wind-free
    route was searched without keys, so it found no way, and the wind-legal
    one needs every heading but the wind's: with a north wind (the route
    ends going north) it had nothing and passed. With keys, the wind-free
    route goes east and the ship sails."""
    from py_exodus.autoplay import controller as C

    monkeypatch.setattr(C, "next_shrine_goal", lambda p, *a, **_k: (0, "dexterity", "dexterity", 99))
    party = _all_cards_party(keys=4, gold=3944)
    for m in party.members:
        m.max_hp = m.hp = 2550
    party.x, party.y = 17, 58
    party.transport = Transport.SHIP
    party.wind_direction = Direction.NORTH
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ow = OverworldScreen(party=party, map_id=13, asset_mgr=asset_mgr, start_x=17, start_y=58,
                         random_encounters=False)
    ow.creatures = []
    sm.set_screen(ow)
    assert evaluate_goal(party, 13) == Goal.AMBROSIA_CARDS_SHRINES
    ctrl = AutoPlayController(enabled=True)
    keys = [ctrl.step(sm) for _ in range(3)]
    assert (party.x, party.y) != (17, 58), keys
    # On to the door: under a west wind every heading the route takes is
    # allowed. The ship unlocks the door (a key goes) and sails through.
    keys_before = sum(m.keys for m in party.members)
    party.wind_direction = Direction.WEST
    for _ in range(120):
        party.wind_direction = Direction.WEST
        ctrl.step(sm)
        if party.x > 39:
            break
    assert party.x > 39, (party.x, party.y)
    assert str(ow.game_map.get_tile(39, 61).name).lower() != "locked_door"
    assert sum(m.keys for m in party.members) == keys_before - 1


def _ship_at(asset_mgr, xy, wind):
    party = _all_cards_party(keys=4, gold=3000)
    for m in party.members:
        m.max_hp = m.hp = 2550
    party.x, party.y = xy
    party.transport = Transport.SHIP
    party.wind_direction = wind
    sm, ow = _overworld(asset_mgr, party)
    return sm, ow, party


def test_headwind_hold_takes_an_allowed_step_that_gains_on_the_route(pygame_setup, asset_mgr):
    """User 2026-11-25 (around turn 87,500): the ship sat still while the
    wind changed although it could have gone some way meanwhile. From
    (19, 45) to (18, 53) the wind-free route's first heading is south,
    into a south wind, and no wind-legal route exists; but a step west
    is as short a way, so the ship takes it instead of passing."""
    sm, ow, party = _ship_at(asset_mgr, (19, 45), Direction.SOUTH)
    ctrl = AutoPlayController(enabled=True)
    key = ctrl._move_toward(sm, ow.game_map, party, (19, 45), {(18, 53)})
    assert key != pygame.K_SPACE
    assert (party.x, party.y) != (19, 45)


def _sail(sm, ow, party, ctrl, goal, wind, steps):
    keys = []
    for _ in range(steps):
        if (party.x, party.y) == goal:
            break
        party.wind_direction = wind  # the wind holds for the whole test
        keys.append(ctrl._move_toward(sm, ow.game_map, party, (party.x, party.y), {goal}))
    return keys


def test_headwind_hold_is_capped_then_sails_the_wind_legal_route(pygame_setup, asset_mgr):
    """Review of 35aa3cd (windsim): (17, 46) to (63, 29) under a west wind
    is 35 turns wind-free, 93 by the wind-legal route. After the hold
    (min(_WIND_HOLD_MAX, 58) = 20 turns) the ship stepped onto the detour,
    the wind-free heading there pointed back, and it stepped back: hold 20,
    out, back, for good. Once the cap fires under a wind the ship keeps to
    the wind-legal route while that wind holds, and arrives."""
    from py_exodus.autoplay import controller as C

    sm, ow, party = _ship_at(asset_mgr, (17, 46), Direction.WEST)
    ctrl = AutoPlayController(enabled=True)
    keys = _sail(sm, ow, party, ctrl, (63, 29), Direction.WEST, C._WIND_HOLD_MAX + 93 + 15)
    assert (party.x, party.y) == (63, 29)
    assert keys[: C._WIND_HOLD_MAX] == [pygame.K_SPACE] * C._WIND_HOLD_MAX
    assert pygame.K_SPACE not in keys[C._WIND_HOLD_MAX:]


def test_headwind_hold_never_takes_a_detour_round_the_world(pygame_setup, asset_mgr):
    """(33, 0) to (39, 0) against an east wind: 6 turns wind-free, 122 by
    the only wind-legal way, round the world. That detour adds more than
    _WIND_DETOUR_MAX, so the ship waits for the wind."""
    sm, ow, party = _ship_at(asset_mgr, (33, 0), Direction.EAST)
    ctrl = AutoPlayController(enabled=True)
    keys = _sail(sm, ow, party, ctrl, (39, 0), Direction.EAST, 40)
    assert keys == [pygame.K_SPACE] * 40 and (party.x, party.y) == (33, 0)


def test_headwind_commitment_survives_a_drifting_whirlpool(pygame_setup, asset_mgr):
    """Final review of 8e3b26c: the commitment to the wind-legal route was
    keyed on the exact goal tiles, and the SAIL_WHIRLPOOL goal drifts about
    every 4 steps: each drift cleared it and the hold count, and the
    hold-20, out-and-back pace came back. (17, 46) toward a goal drifting
    from (63, 29) under a west wind now arrives."""
    import random as _random

    sm, ow, party = _ship_at(asset_mgr, (17, 46), Direction.WEST)
    gm = ow.game_map
    ctrl = AutoPlayController(enabled=True)
    rng = _random.Random(0)
    goal = (63, 29)
    for n in range(400):
        party.wind_direction = Direction.WEST
        for m in party.members:
            m.food = 300
        if n % 4 == 3:  # the whirlpool's drift
            opts = [
                ((goal[0] + d.dx) % gm.width, (goal[1] + d.dy) % gm.height)
                for d in (Direction.NORTH, Direction.SOUTH, Direction.EAST, Direction.WEST)
            ]
            opts = [o for o in opts if can_move_to(gm, o[0], o[1], Transport.SHIP, party=party)]
            if opts:
                goal = rng.choice(opts)
        if (party.x, party.y) == goal:
            break
        ctrl._move_toward(sm, gm, party, (party.x, party.y), {goal})
    assert (party.x, party.y) == goal, ((party.x, party.y), goal)


def test_a_spare_weapon_nobody_takes_doesnt_block_the_armour_hand_off(pygame_setup, asset_mgr):
    """Review of 4458b6f (Minor 4): a spare weapon no member would take
    still ended its holder's turn in hand_offer, so the armour it
    carried spare was never handed on. Like the kept Bow, the pick goes on
    to the next item; the H answers name the armour, and it is handed."""
    from py_exodus.autoplay.equipment import hand_offer

    p = _make_party(level=25, weapon=WeaponType.EXOTIC, armor=ArmorType.EXOTIC)
    fighter = p.members[1]
    fighter.weapons[WeaponType.DAGGER] = 1  # everyone has better: no taker
    fighter.armors[ArmorType.CHAIN] = 1
    cleric = p.members[2]
    cleric.armors.clear()
    cleric.armors[ArmorType.CLOTH] = 1
    cleric.armor = ArmorType.CLOTH
    assert hand_offer(p) == (2, 3, ("a", chr(ord("a") + list(ArmorType).index(ArmorType.CHAIN))))
    sm, ow = _overworld(asset_mgr, p)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(8):
        ctrl.step(sm)
        if cleric.armors.get(ArmorType.CHAIN, 0) or cleric.armor == ArmorType.CHAIN:
            break
    assert cleric.armors.get(ArmorType.CHAIN, 0) == 1 or cleric.armor == ArmorType.CHAIN
    assert fighter.weapons.get(WeaponType.DAGGER, 0) == 1


def test_a_hurt_party_leaves_a_chest_it_would_open_by_hand(pygame_setup, asset_mgr):
    """Batch 1dabee2 discovery seed 27: the Thief opened chests with the
    party at 28-49 HP and the traps killed two. By hand, a chest waits until
    every living member could take the bomb; Appar Unem opens it any time."""
    party = _make_party(level=5)
    for m in party.members:
        m.mp = 0  # no Appar Unem
    ctrl = AutoPlayController(enabled=True)
    for m in party.members:
        m.hp = m.max_hp
    assert all(m.hp > 85 for m in party.members)
    party.members[0].hp = 40
    assert ctrl._chest_too_risky(party)
    cleric = next(m for m in party.members if m.profession == Profession.CLERIC)
    cleric.wisdom, cleric.max_mp, cleric.mp = 25, 25, 25
    assert not ctrl._chest_too_risky(party)


def test_a_grind_turn_ends_a_push_through_the_lanes(pygame_setup, asset_mgr):
    """Discovery seed 91 (1dabee2): the push's turns count on trip turns
    only, so a grind under one pushed for good, and the escape stood aside
    while a pirate paced the party along Moon's shore."""
    party = _make_party(level=3)
    sm, ow = _overworld(asset_mgr, party)
    ctrl = AutoPlayController(enabled=True)
    ctrl._emit_key = lambda _sm, key, **_kw: key
    ctrl._lane_push_until = ctrl._ow_turn + 6
    assert ctrl._lane_push()
    living = [m for m in party.members if not m.is_disabled()]
    ctrl._grind_local(sm, ow, ow.game_map, party, party.x, party.y, living)
    assert not ctrl._lane_push()


def _pingpong(ctrl, party, steps, escape_into=(53, 29), other=(53, 30), loss=5):
    """Alternate between two tiles, the escape's moves going into
    ``escape_into``, the party losing ``loss`` HP a move."""
    gmap = type("M", (), {"id": 0})()
    a = escape_into or (53, 29)
    pos = other
    for _ in range(steps):
        pos = a if pos == other else other
        ctrl._pp_last_escape = escape_into is not None and pos == escape_into
        for m in party.members:
            m.hp -= loss
        ctrl._pingpong_check(party, gmap, pos)


def test_a_healthy_party_in_a_two_tile_loop_takes_the_hits():
    """User 2026-12-14 ("take the hit and move on"); batch 4f98726 seed 62:
    a dash to its ship stepped into a wizard's fire, the dodge stepped
    back, ~40 turns until the party died. Healthy, it stops dodging."""
    from py_exodus.autoplay.batch import build_party
    from py_exodus.autoplay.controller import _PINGPONG_MOVES, AutoPlayController

    party = build_party()
    for m in party.members:
        m.max_hp = m.hp = 1500
    ctrl = AutoPlayController(enabled=True)
    _pingpong(ctrl, party, _PINGPONG_MOVES + 2)
    assert ctrl._pp_commit_until > ctrl._pp_calls
    assert not ctrl._blocked_tiles


def test_a_hurt_party_in_a_two_tile_loop_gets_clear():
    """Batch 4f98726 seed 64: a party low on HP between its walk to the ship
    and the dragon escape. It drops the walk; the tile the escape kept
    leaving is barred for the replan."""
    from py_exodus.autoplay.batch import build_party
    from py_exodus.autoplay.controller import _PINGPONG_MOVES, AutoPlayController

    party = build_party()
    for m in party.members:
        m.max_hp, m.hp = 1500, 300
    ctrl = AutoPlayController(enabled=True)
    _pingpong(ctrl, party, _PINGPONG_MOVES + 2, loss=1)
    assert ctrl._pp_commit_until <= ctrl._pp_calls
    assert set(ctrl._blocked_tiles) == {(53, 30)}
    assert ctrl._trip is None


def test_pacing_with_no_dodge_and_no_hunt_is_left_alone():
    """Poison takes HP from a party pacing by a moongate it waits for: no
    loop to break."""
    from py_exodus.autoplay.batch import build_party
    from py_exodus.autoplay.controller import _PINGPONG_MOVES, AutoPlayController

    party = build_party()
    for m in party.members:
        m.max_hp, m.hp = 1500, 300
    ctrl = AutoPlayController(enabled=True)
    _pingpong(ctrl, party, 2 * _PINGPONG_MOVES, escape_into=None, loss=1)
    assert ctrl._pp_commit_until <= ctrl._pp_calls
    assert not ctrl._blocked_tiles
