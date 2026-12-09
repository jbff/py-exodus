"""Autoplay in Death Gulch, its guards and its people.

Autoplay no longer raids Death Gulch (user 2026-12-09: the raid mode was
removed); a party comes in only stranded on its strip, to rest or buy food.
These hold what any visit needs: a parked ship opens no counter, hunting
guards are bribed or fled, and the grocer's route round the front door.
"""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.constants import ArmorType, Transport, WeaponType
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world import portal_entry


def _late_party():
    p = batch.build_party()
    for m, lv, hp in zip(p.members, (23, 22, 13, 16), (2350, 2250, 1350, 1650)):
        m.level = lv
        m.max_hp = m.hp = hp
        m.food = 398
        m.keys = 9
        m.gold = 1870
        m.marks = [1, 1, 1, 1]
        m.cards = [1, 1, 1, 1]
        m.weapon = WeaponType.EXOTIC
        m.armor = ArmorType.EXOTIC
        m.dex = 40
    return p


def _in_death_gulch(p):
    am = batch._assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
    p.x, p.y = 56, 31
    assert portal_entry.enter_portal(sm.current_screen, 56, 31)
    sm.update(batch.FRAME_DT)
    town = sm.current_screen
    # Mid-raid: the guards have been bribed away (the FIXED guard at
    # (33,56) closes the gold room's corridor until then).
    town.game_map.npcs = [n for n in town.game_map.npcs if n.tile_name != "guard"]
    return sm, town


def test_ship_parked_on_sosaria_does_not_open_the_pub_counter():
    """Live traces 2026-11-22: the frigate left on Sosaria at (54,31) made
    the counter's G at (54,31) in Death Gulch walkable; the party stepped
    onto the counter, the merchant attacked, and it looted behind it."""
    from py_exodus.constants import Direction
    from py_exodus.ui.renderer import can_move_to

    pygame.init()
    p = _late_party()
    sm, town = _in_death_gulch(p)
    p.dynamic_objects = [{"tile": "frigate", "x": 54, "y": 31}]
    assert p.objects_map_id == 0
    assert not can_move_to(town.game_map, 54, 31, Transport.FOOT, party=p)
    town.avatar_x, town.avatar_y = 54, 32
    town._try_move(Direction.NORTH)
    assert (town.avatar_x, town.avatar_y) == (54, 32)


# --- B-15: a town fight turns the guards and Lord British into hunters -----
# (LairWare Combat, UltimaSpellCombat.c:873-876; user ruling 2026-11-25).
# Eight guards come to that fight (B-09) and Lord British can't be hurt
# (B-11), so a hunting guard reaching the party is a hard fight at best:
# autoplay keeps out of reach of hostile people and, once the guards hunt,
# bribes or walks out.


def _all_guards_hunt(town):
    for n in town.game_map.npcs:
        if n.tile_index in (18, 19):
            n.movement = "ATTACK_AVATAR"


def _in_death_gulch_with_guards(p):
    am = batch._assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=p, asset_mgr=am))
    p.x, p.y = 56, 31
    assert portal_entry.enter_portal(sm.current_screen, 56, 31)
    sm.update(batch.FRAME_DT)
    return sm, sm.current_screen


def test_hunting_guard_next_to_the_party_is_bribed():
    """LairWare Bribe (UltimaMisc.c:2446-2464) sends any guard away for 100
    gold, a hunting one too; a cardinal neighbour is bribed before its
    MoveMonsters step starts a fight the party cannot win."""
    pygame.init()
    pygame.font.init()
    p = _late_party()
    sm, town = _in_death_gulch_with_guards(p)
    _all_guards_hunt(town)
    guard = next(n for n in town.game_map.npcs if n.tile_index == 18)
    town.avatar_x, town.avatar_y = 6, 30
    guard.x, guard.y = 5, 30  # between the party and the west gate
    town.game_map.npcs = [guard]
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    for _ in range(10):
        if guard not in town.game_map.npcs:
            break
        ctrl.step(sm)
        sm.update(0.1)
        assert type(sm.current_screen).__name__ != "CombatScreen", "the guard attacked"
    assert guard not in town.game_map.npcs


def test_hunting_guards_send_the_party_out_of_town():
    """After a town fight the guards hunt for the rest of the visit: no
    chest is opened and the party walks for the exit."""
    from py_exodus.autoplay.nav import find_2d_step_and_cost

    pygame.init()
    pygame.font.init()
    p = _late_party()
    for m in p.members:
        m.gold = 1000
        m.mp = 50
    sm, town = _in_death_gulch_with_guards(p)
    gm = town.game_map
    _all_guards_hunt(town)
    gm.npcs = [n for n in gm.npcs if (n.x, n.y) == (40, 29)]  # one far hunter
    town.avatar_x, town.avatar_y = 23, 56
    assert gm.get_tile(23, 56).name == "chest"
    exits = {(0, y) for y in range(gm.height)}

    def cost():
        return find_2d_step_and_cost(gm, (town.avatar_x, town.avatar_y), exits,
                                     Transport.FOOT, party=p, allow_locked_doors=True)[1]

    start = cost()
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    for _ in range(4):
        key = ctrl.step(sm)
        assert key not in (pygame.K_c, pygame.K_g), "opened a chest"
        sm.update(0.1)
    assert gm.get_tile(23, 56).name == "chest"
    assert cost() < start


def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _flee_setup(member_gold):
    pygame.init()
    pygame.font.init()
    p = _late_party()
    for m in p.members:
        m.gold = member_gold
    sm, town = _in_death_gulch_with_guards(p)
    gm = town.game_map
    _all_guards_hunt(town)
    guards = [n for n in gm.npcs if n.tile_index == 18]
    town._move_people = lambda: None  # look at the party's step alone
    town.avatar_x, town.avatar_y = 30, 32
    return sm, town, guards


def test_flee_fallback_steps_out_of_reach_of_every_hunter():
    """Every exit route crosses a hunter's reach (15 hunting guards), so the
    flee falls back to a route around people. Its step must still end at
    least 2 from every hunter: a 0xC0 person attacks from any of the 8
    neighbours (MoveMonsters, UltimaMisc.c:1197-1203), diagonals too."""
    sm, town, guards = _flee_setup(member_gold=1000)
    gm = town.game_map
    spots = [(31, 31), (28, 32), (33, 33)]  # NE diagonal, 2 west, far SE
    for g, xy in zip(guards, spots):
        g.x, g.y = xy
    gm.npcs = guards[: len(spots)]
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    ctrl.step(sm)
    pos = (town.avatar_x, town.avatar_y)
    assert pos != (30, 32)
    assert min(_cheb(pos, (n.x, n.y)) for n in gm.npcs) >= 2, pos


def test_no_join_gold_with_a_guard_at_hand():
    """Join Gold takes a turn, and a guard next to the party attacks on it.
    With nobody holding the 100 gold, step away instead."""
    sm, town, guards = _flee_setup(member_gold=60)
    gm = town.game_map
    guards[0].x, guards[0].y = 31, 32  # east, bribable but nobody has 100
    gm.npcs = guards[:1]
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    key = ctrl.step(sm)
    assert key != pygame.K_j
    pos = (town.avatar_x, town.avatar_y)
    assert _cheb(pos, (31, 32)) >= 2, pos


def _with_guards_at(p, at):
    pygame.init()
    pygame.font.init()
    for m in p.members:
        m.gold = 1000
        m.mp = 50
    sm, town = _in_death_gulch_with_guards(p)
    town.avatar_x, town.avatar_y = at
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    return sm, town, ctrl


def test_grocer_route_goes_round_the_front_door():
    """From the west gate the grocer route takes the south path: no key on
    the front door (12,32) and no bribe for the guards beside it."""
    from py_exodus.autoplay.controller import _DIR_TO_KEY

    p = _late_party()
    sm, town, ctrl = _with_guards_at(p, (1, 32))
    gm = town.game_map
    gm.npcs = [n for n in gm.npcs if n.tile_name == "guard"]  # no passers-by
    key_dir = {k: d for d, k in _DIR_TO_KEY.items()}
    x, y = 1, 32
    went_south = False
    for _ in range(80):
        npc_tiles = {(n.x, n.y) for n in gm.npcs}
        key = ctrl._death_gulch_way(sm, gm, p, x, y, (51, 32), npc_tiles)
        assert key in key_dir, (key, (x, y))  # a step: no bribe, no unlock
        d = key_dir[key]
        x, y = x + d.dx, y + d.dy
        went_south |= y >= 39
        if x >= 14:
            break
    assert x >= 14 and went_south
    assert gm.get_tile(12, 32).name == "locked_door"
