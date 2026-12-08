"""Stranded on Death Gulch's strip (55-58, 31-40), the commonest late loss.

Batch base-70e134b seed 7, replayed with every frigate change logged: on a
raid the party left its ship at (54, 34), the whirlpool two tiles off. Between
raids it passed turns on the gate (56, 31) for the Cleric's MP, and at step
42,724 the whirlpool moved onto the empty frigate. The strip has no other
way off (gate 7's site (58, 31) is in a mountain pocket); no pirate came in
~12,000 steps (the 32 monster slots full of land monsters across the
channel), the food runs into Death Gulch spent two keys each, and the party
starved with 21,548 gold.

Seed 75 of the same batch: a dragon across the channel, three tiles from
the gate, breathed on the party waiting there for MP; the Cleric's heals
spent the MP it waited for. Batch statplan-2b214d9 seed 20: a hurt party on
the strip fled an orc on the mainland 8 tiles off (it can't cross), its flee
trip a wait for a pirate, one step out of range ended it and the goal's trip
stepped back.

User 2026-12-02: Death Gulch is a refuge; the party steps just inside and
heals with the Cleric's spells there.
"""
from tests.kit_helpers import readied_party
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal
from py_exodus.autoplay.trip import Transition
from py_exodus.constants import ArmorType, Profession, Transport, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world import portal_entry

GATE = (56, 31)
SHIP = (54, 34)


def _party():
    p = readied_party()
    for m, lv, hp in zip(p.members, (25, 25, 17, 18), (2550, 2550, 1750, 1850)):
        m.level = lv
        m.max_hp = m.hp = hp
        m.food = 300
        m.keys = 5
        m.gold = 2000
        m.marks = [1, 1, 1, 1]
        m.cards = [1, 1, 1, 1]
        m.weapon = WeaponType.EXOTIC
        m.armor = ArmorType.EXOTIC
    return p


def _cleric(p):
    c = next(m for m in p.members if m.profession == Profession.CLERIC)
    c.max_mp = 70  # a level-17 Cleric's, as in seed 7
    return c


def _on_strip(p, pos=GATE, creatures=()):
    pygame.init()
    pygame.font.init()
    am = batch._assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    ow = OverworldScreen(party=p, asset_mgr=am)
    sm.set_screen(ow)
    p.x, p.y = pos
    p.transport = Transport.FOOT
    ow.creatures = [dict(c) for c in creatures]
    ctrl = AutoPlayController(enabled=True, raid_strategy="death-gulch")
    sm.autoplay_enabled = True
    return sm, ow, ctrl


def _whirl(x, y):
    return {"name": "Whirlpool", "tile_name": "whirlpool", "tile": "whirlpool", "x": x, "y": y, "dir": [0, 1]}


def _monster(kind, x, y):
    return {"name": kind.capitalize(), "tile_name": kind, "tile": kind, "x": x, "y": y}


def _park_ship(p, ctrl, pos=SHIP):
    p.dynamic_objects = [{"tile": "frigate", "x": pos[0], "y": pos[1]}]
    ctrl._last_transition = Transition("X", pos, 0)


def _gate_key(sm, ow, ctrl):
    _dest, enter = ctrl._portal_dest(sm, ow, {GATE}, "death_gulch")
    return enter()


# --- the gate's MP wait --------------------------------------------------


def test_gate_waits_for_mana_when_nothing_threatens():
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p, creatures=[_whirl(30, 10)])
    _park_ship(p, ctrl)
    assert _gate_key(sm, ow, ctrl) == pygame.K_SPACE


def test_gate_goes_in_when_the_whirlpool_nears_the_ship():
    """Seed 7: the whirlpool came to (54, 33), next to the ship at (54, 34)."""
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p, creatures=[_whirl(54, 31)])
    _park_ship(p, ctrl)
    assert _gate_key(sm, ow, ctrl) == pygame.K_e


def test_gate_waits_while_the_whirlpool_is_far_from_the_ship():
    """The wait is re-read every turn: a whirlpool nine tiles off is no
    reason to give up the gate's fast refill yet (batch dgstrip-a12540f:
    going in early made the raids longer)."""
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p, creatures=[_whirl(54, 25)])
    _park_ship(p, ctrl)
    assert _gate_key(sm, ow, ctrl) == pygame.K_SPACE


def test_gate_waits_with_land_monsters_across_the_channel():
    """Orcs and their kind on the mainland can't reach the gate; going in
    for each one in view made the raids ~14% longer (dgstrip-a12540f)."""
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p, creatures=[_monster("orc", 53, 31), _monster("skeleton", 52, 30)])
    assert _gate_key(sm, ow, ctrl) == pygame.K_SPACE


def test_gate_goes_in_with_a_dragon_across_the_channel():
    """Seed 75: a dragon three tiles off on the mainland."""
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p, creatures=[_monster("dragon", 53, 31)])
    assert _gate_key(sm, ow, ctrl) == pygame.K_e


def test_gate_goes_in_when_hurt():
    p = _party()
    _cleric(p).mp = 10
    for m in p.members:
        m.hp = m.max_hp // 3
    sm, ow, ctrl = _on_strip(p)
    assert _gate_key(sm, ow, ctrl) == pygame.K_e


# --- Death Gulch as a refuge ------------------------------------------------


def test_death_gulch_is_a_dragon_refuge():
    p = _party()
    sm, ow, ctrl = _on_strip(p, pos=(56, 33))
    route = ctrl._refuge_route(ow, ow.game_map, p, (56, 33))
    assert route is not None and route[-1] == GATE


def test_rest_destination_on_the_strip_is_death_gulch():
    p = _party()
    sm, ow, ctrl = _on_strip(p, pos=(57, 35))
    dest, _ = ctrl._rest_destination(sm, ow, ow.game_map)
    assert dest is not None and dest.tiles == frozenset({GATE})


def _in_death_gulch(p):
    sm, ow, ctrl = _on_strip(p)
    assert portal_entry.enter_portal(ow, *GATE)
    sm.update(batch.FRAME_DT)
    return sm, sm.current_screen, ctrl


def test_hurt_party_walks_on_to_the_chests_in_death_gulch():
    """Walk-while-healing holds in Death Gulch too (user 2026-12-07): a
    raiding party heals and regains MP on its way to the chest room and
    does not stop at the gate for it. (The gate is still where a party too
    hurt to raid rests: _dg_rest_spot.)"""
    p = _party()
    for m in p.members:
        m.hp = m.max_hp // 2
    _cleric(p).mp = 0  # nothing to cast yet: the MP comes in on the walk
    sm, town, ctrl = _in_death_gulch(p)
    assert (town.avatar_x, town.avatar_y) == (1, 32)
    key = ctrl._step_town(sm, town, p, 1, 32, Goal.GRIND_AND_LEVEL)
    assert key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)


def test_party_too_hurt_to_raid_rests_just_inside_death_gulch():
    p = _party()
    for m in p.members:
        m.hp = 90  # under the raid's 100 HP bar
    _cleric(p).mp = 0  # nothing to cast: the rest passes turns for MP
    sm, town, ctrl = _in_death_gulch(p)
    key = ctrl._step_town(sm, town, p, 1, 32, Goal.GRIND_AND_LEVEL)
    assert key == pygame.K_SPACE


def test_no_rest_deep_in_death_gulch():
    """Only the way in is the rest spot; elsewhere the town is unchanged."""
    ctrl = AutoPlayController(enabled=True, raid_strategy="death-gulch")
    assert ctrl._dg_rest_spot(10, 1, 32) and ctrl._dg_rest_spot(10, 3, 32)
    assert not ctrl._dg_rest_spot(10, 24, 56)
    assert not ctrl._dg_rest_spot(3, 1, 32)


# --- the hurt party's flee -------------------------------------------------


def test_hurt_party_does_not_flee_a_monster_across_the_channel():
    """statplan seed 20: an orc on the mainland, 8 tiles from (57, 36)."""
    p = _party()
    for m in p.members:
        m.hp = m.max_hp // 3
    sm, ow, ctrl = _on_strip(p, pos=(57, 36), creatures=[_monster("orc", 49, 36)])
    living = [m for m in p.members if not m.is_dead()]
    key = ctrl._flee_plan(sm, ow, ow.game_map, p, 57, 36, living, 0)
    assert key is None and not ctrl._fleeing


# --- the stranded party's food run ---------------------------------------


def test_stranded_food_run_stocks_up():
    p = _party()
    for m in p.members:
        m.food = 60
        m.gold = 4000
    sm, town, ctrl = _in_death_gulch(p)
    town.game_map.npcs = [n for n in town.game_map.npcs if n.tile_name != "guard"]
    ctrl._step_town(sm, town, p, town.avatar_x, town.avatar_y, Goal.BUY_FOOD)
    assert ctrl._food_shop_target == 2000


# --- review of 674e932 ----------------------------------------------------


def _run_visit(sm, ctrl, p, limit=6000):
    """Autoplay from Death Gulch's way in until the party is back outside."""
    import random

    state = random.getstate()
    random.seed(3)
    try:
        for _ in range(limit):
            ctrl.update(batch.FRAME_DT, sm)
            sm.update(batch.FRAME_DT)
            if type(sm.current_screen).__name__ == "OverworldScreen":
                return True
    finally:
        random.setstate(state)
    return False


def test_a_visit_below_the_raid_floor_never_raids():
    """A refuge or rest visit comes in without the raid trip's check of the
    floor (2 keys AND 200 gold; user 2026-11-22, lowered 2026-12-02): it
    must not raid."""
    p = _party()
    for i, m in enumerate(p.members):
        m.keys = 1 if i == 0 else 0
        m.gold = 300 if i == 0 else 0
    sm, town, ctrl = _in_death_gulch(p)
    assert _run_visit(sm, ctrl, p)
    assert sum(m.keys for m in p.members) == 1 and p.gold == 300


def test_raid_floor_is_read_when_the_visit_begins():
    p = _party()
    for i, m in enumerate(p.members):
        m.keys = 4 if i == 0 else 0
        m.gold = 400 if i == 0 else 0
    sm, town, ctrl = _in_death_gulch(p)
    assert ctrl._dg_raid_floor_met(town, p)
    p.members[0].keys = 1  # spent on a door mid-raid: the raid goes on
    assert ctrl._dg_raid_floor_met(town, p)


def test_stranded_food_run_buys_to_its_target():
    """BUY_FOOD ends at 75 a member, after one talk each; the run goes on
    to its target that visit. One key (the inner door, round the front
    door by the south path) and no bribe: the gold all goes on food."""
    p = _party()
    for i, m in enumerate(p.members):
        m.food = 60
        m.keys = 1 if i == 0 else 0
        m.gold = 4000 if i == 0 else 0
    food0 = sum(m.food for m in p.members)
    sm, town, ctrl = _in_death_gulch(p)
    # The visit's first wait rolls the wind, as LairWare's first poll did
    # when this test was written. The seeded walk depends on it: with no
    # roll in the visit's first two calls (C64 timing, 2026-12-05) the
    # townsfolk move otherwise and the party walks out at (1, 35) unfed.
    p.wind_ctr = 0
    assert _run_visit(sm, ctrl, p)
    assert all(m.food >= 900 for m in p.members)  # (4000 - 400) / 4
    assert p.gold >= 400
    assert sum(m.keys for m in p.members) == 0
    eaten = 4 * 60  # a generous bound on meals on the walk
    assert 4000 - p.gold <= sum(m.food for m in p.members) - food0 + eaten  # no bribe


def test_stranded_food_run_gate_is_one_key_and_a_pack_a_member():
    p = _party()
    for i, m in enumerate(p.members):
        m.keys = 1 if i == 0 else 0
        m.gold = 100 if i == 0 else 0
    assert AutoPlayController._can_shop_death_gulch(p)  # 25 a member
    p.members[0].gold = 99
    assert not AutoPlayController._can_shop_death_gulch(p)
    p.members[0].gold = 100
    p.members[0].keys = 0
    assert not AutoPlayController._can_shop_death_gulch(p)


def test_gate_waits_for_mana_above_the_town_rest_line():
    """75%: under needs_heal's 85% but above the town rest's 70%, so the
    rest just inside would never start: wait at the gate as before."""
    p = _party()
    _cleric(p).mp = 5
    for m in p.members:
        m.hp = m.max_hp * 3 // 4
    sm, ow, ctrl = _on_strip(p)
    assert _gate_key(sm, ow, ctrl) == pygame.K_SPACE


def test_hurt_party_still_flees_a_dragon_across_the_channel():
    """Its breath crosses water (LairWare moveshoot)."""
    p = _party()
    for m in p.members:
        m.hp = m.max_hp // 3
    sm, ow, ctrl = _on_strip(p, pos=(56, 33), creatures=[_monster("dragon", 53, 31)])
    living = [m for m in p.members if not m.is_dead()]
    key = ctrl._flee_plan(sm, ow, ow.game_map, p, 56, 33, living, 0)
    assert key is not None and ctrl._fleeing
