"""Stranded on Death Gulch's strip (55-58, 31-40), the commonest late loss.

Batch base-70e134b seed 7, replayed with every frigate change logged: on a
raid the party left its ship at (54, 34), the whirlpool two tiles off. Between
raids it passed turns on the gate (56, 31) for the Cleric's MP, and at step
42,724 the whirlpool moved onto the empty frigate. The strip has no other
way off (gate 7's site (58, 31) is in a mountain pocket); no pirate came in
~12,000 steps (the 32 monster slots full of land monsters across the
channel), the food runs into Death Gulch spent two keys each, and the party
starved with 21,548 gold.

Batch statplan-2b214d9 seed 20: a hurt party on
the strip fled an orc on the mainland 8 tiles off (it can't cross), its flee
trip a wait for a pirate, one step out of range ended it and the goal's trip
stepped back.

User 2026-12-02: Death Gulch is a refuge; the party steps just inside and
heals with the Cleric's spells there. The raid itself, and its wait at the
gate for MP, went with the raid mode (user 2026-12-09).
"""
from tests.kit_helpers import readied_party
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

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


@pytest.fixture(autouse=True)
def _the_same_dice():
    """From before the town is entered: where its people stand is rolled too."""
    import random

    state = random.getstate()
    random.seed(3)
    yield
    random.setstate(state)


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
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    return sm, ow, ctrl


def _monster(kind, x, y):
    return {"name": kind.capitalize(), "tile_name": kind, "tile": kind, "x": x, "y": y}


def _park_ship(p, ctrl, pos=SHIP):
    p.dynamic_objects = [{"tile": "frigate", "x": pos[0], "y": pos[1]}]
    ctrl._last_transition = Transition("X", pos, 0)


def _gate_key(sm, ow, ctrl):
    _dest, enter = ctrl._portal_dest(sm, ow, {GATE}, "death_gulch")
    return enter()


# --- the gate --------------------------------------------------------------


def test_gate_goes_straight_in_with_no_mana_wait():
    """The raid's wait at the gate for the Cleric's MP went with the raid
    mode (user 2026-12-09); the strip's party goes in at once."""
    p = _party()
    _cleric(p).mp = 10
    sm, ow, ctrl = _on_strip(p)
    _park_ship(p, ctrl)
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
    """Entering rolls the town's folk (placement, first moves): seeded, so
    no test depends on the dice or on what ran before it."""
    import random

    state = random.getstate()
    random.seed(3)
    try:
        sm, ow, ctrl = _on_strip(p)
        assert portal_entry.enter_portal(ow, *GATE)
        sm.update(batch.FRAME_DT)
    finally:
        random.setstate(state)
    return sm, sm.current_screen, ctrl


def test_hurt_party_rests_just_inside_death_gulch():
    p = _party()
    for m in p.members:
        m.hp = 90
    _cleric(p).mp = 0  # nothing to cast: the rest passes turns for MP
    sm, town, ctrl = _in_death_gulch(p)
    key = ctrl._step_town(sm, town, p, 1, 32, Goal.GRIND_AND_LEVEL)
    assert key == pygame.K_SPACE


def test_no_rest_deep_in_death_gulch():
    """Only the way in is the rest spot; elsewhere the town is unchanged."""
    ctrl = AutoPlayController(enabled=True)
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


# --- whole visits -----------------------------------------------------------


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


def test_a_visit_never_raids():
    """A refuge or rest visit spends no key and no gold: autoplay no longer
    raids Death Gulch (user 2026-12-09)."""
    p = _party()  # 5 keys and 2000 gold a member: all a raid could want
    keys, gold = sum(m.keys for m in p.members), p.gold
    sm, town, ctrl = _in_death_gulch(p)
    assert _run_visit(sm, ctrl, p)
    assert sum(m.keys for m in p.members) == keys and p.gold == gold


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


def test_hurt_party_still_flees_a_dragon_across_the_channel():
    """Its breath crosses water (LairWare moveshoot)."""
    p = _party()
    for m in p.members:
        m.hp = m.max_hp // 3
    sm, ow, ctrl = _on_strip(p, pos=(56, 33), creatures=[_monster("dragon", 53, 31)])
    living = [m for m in p.members if not m.is_dead()]
    key = ctrl._flee_plan(sm, ow, ow.game_map, p, 56, 33, living, 0)
    assert key is not None and ctrl._fleeing
