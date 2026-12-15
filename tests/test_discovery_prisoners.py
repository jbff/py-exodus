"""Discovery mode and the people who follow the party (user 2026-12-14).

The followers that matter are prisoners behind locked doors (Lord British's
guard and thieves, Montor West's two thieves). Let out to be heard, they
trailed the party into dead ends and shut it in. Now: hear them, then
leave (towns reset on entry, so they are behind their doors again next
time); and if shut in for good anyway, fight rather than starve.
"""
from __future__ import annotations

import pygame
import pytest

from py_exodus.autoplay import batch, discovery
from py_exodus.autoplay.controller import _SHUT_IN_TURNS, AutoPlayController, obj_serial
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine
from tests.kit_helpers import readied_party

MONTOR_WEST = 9
LB_CASTLE = 1
CELL_DOOR = (28, 12)  # Montor West's prison: the cell of the thief at (26, 12)
THIEF = (26, 12)  # "<SEARCH> THE SHRINES!"


@pytest.fixture(scope="module")
def am():
    return batch._assets()


def _town(am, map_id, at):
    party = readied_party()
    for m in party.members:
        m.food, m.gold = 300, 0
    party.discovery_active = True
    nb = discovery.notebook(party)
    nb["places"] = list(discovery.PLACES)
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=map_id, start_x=at[0], start_y=at[1])
    sm.set_screen(ts)
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    return ctrl, sm, ts, party, nb


def _open_cell(ts):
    gm = ts.game_map
    gm.set_tile(*CELL_DOOR, gm.get_tile(30, 12))  # the floor beside it
    thief = next(n for n in gm.npcs if (n.start_x, n.start_y) == THIEF)
    thief.x, thief.y = 29, 12  # out into the hall
    return thief


def test_a_prisoner_let_out_and_heard_sends_the_party_out(pygame_setup, am):
    ctrl, sm, ts, party, nb = _town(am, MONTOR_WEST, (30, 12))
    gm = ts.game_map
    assert ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST) is None  # notes the doors
    _open_cell(ts)
    discovery.talked(nb, MONTOR_WEST).append(list(THIEF))
    key = ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST)
    assert key is not None
    assert ctrl._disc_sub is not None and ctrl._disc_sub.label.startswith("LEAVING")


def test_a_prisoner_let_out_is_heard_first(pygame_setup, am):
    ctrl, sm, ts, party, nb = _town(am, MONTOR_WEST, (30, 12))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST)
    _open_cell(ts)
    assert ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST) is None
    assert ctrl._disc_target == THIEF


def test_prisoners_shuffling_behind_a_shut_door_change_nothing(pygame_setup, am):
    ctrl, sm, ts, party, nb = _town(am, MONTOR_WEST, (30, 12))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST)
    thief = next(n for n in gm.npcs if (n.start_x, n.start_y) == THIEF)
    thief.x, thief.y = 27, 12  # still in his cell
    discovery.talked(nb, MONTOR_WEST).append(list(THIEF))
    assert ctrl._disc_released(sm, ts, gm, party, 30, 12, MONTOR_WEST) is None


def test_shut_in_for_good_the_party_fights(pygame_setup, am):
    """Seed 5's trap: the dead-end corridor off Lord British's gate room,
    a guard and a thief abreast across it. No gold for the bribe."""
    ctrl, sm, ts, party, nb = _town(am, LB_CASTLE, (21, 52))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 21, 52, LB_CASTLE)  # entering: each one's pen
    gm.set_tile(28, 18, gm.get_tile(29, 18))  # the wing's door, opened on the way in
    guard = next(n for n in gm.npcs if (n.start_x, n.start_y) == (27, 20))
    thief = next(n for n in gm.npcs if (n.start_x, n.start_y) == (38, 40))
    guard.x, guard.y = 20, 52
    thief.x, thief.y = 21, 51
    npc_tiles = {(n.x, n.y) for n in gm.npcs}
    keys = [ctrl._walk_out_of_town(sm, gm, party, 21, 52, npc_tiles) for _ in range(_SHUT_IN_TURNS)]
    assert all(k == pygame.K_SPACE for k in keys[:-1])  # waiting a while first
    assert keys[-1] == pygame.K_a


def test_a_shopkeeper_beside_the_party_is_never_fought(pygame_setup, am):
    """Shopkeepers follow the party too, along their counters: never a
    prisoner let out, however long the party waits beside one."""
    ctrl, sm, ts, party, nb = _town(am, LB_CASTLE, (21, 52))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 21, 52, LB_CASTLE)
    guard = next(n for n in gm.npcs if (n.start_x, n.start_y) == (27, 20))
    thief = next(n for n in gm.npcs if (n.start_x, n.start_y) == (38, 40))
    guard.x, guard.y = 20, 52
    thief.x, thief.y = 20, 51
    ctrl._rel_pens = {k: None for k in ctrl._rel_pens}  # as if none were penned
    npc_tiles = {(n.x, n.y) for n in gm.npcs}
    keys = [ctrl._walk_out_of_town(sm, gm, party, 21, 52, npc_tiles) for _ in range(2 * _SHUT_IN_TURNS)]
    assert pygame.K_a not in keys


def test_in_a_cell_with_its_prisoner_the_party_hears_him_and_goes(pygame_setup, am):
    """Seed 9: in a cell with a thief let in on it. Heard, he sends it out."""
    ctrl, sm, ts, party, nb = _town(am, MONTOR_WEST, (25, 11))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 25, 11, MONTOR_WEST)
    discovery.talked(nb, MONTOR_WEST).append(list(THIEF))
    assert ctrl._disc_released(sm, ts, gm, party, 25, 11, MONTOR_WEST) is not None


def test_a_guard_free_in_his_wing_is_not_a_prisoner(pygame_setup, am):
    """Lord British's wing guard roams half the castle, its gate included:
    the party walking in is not shut in with him."""
    ctrl, sm, ts, party, nb = _town(am, LB_CASTLE, (21, 52))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 21, 52, LB_CASTLE)
    discovery.talked(nb, LB_CASTLE).append([27, 20])
    assert ctrl._disc_released(sm, ts, gm, party, 21, 52, LB_CASTLE) is None


def test_no_guard_says_a_clue():
    """Why the canvass leaves guards out: no guard in a canvassed town
    says a line the notebook learns from."""
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(batch._assets())
    for map_id in discovery.TOWNS:
        if map_id in (2, 10):  # the Castle of Death and Death Gulch: never canvassed
            continue
        for n in loader.load_map(map_id).npcs:
            if discovery.is_guard(n) and n.conversation:
                nb = discovery.new_notebook()
                assert not discovery.learn(nb, n.conversation, "here"), (map_id, n.conversation)


def test_the_canvass_passes_the_guards_by(pygame_setup, am):
    ctrl, sm, ts, party, nb = _town(am, LB_CASTLE, (32, 59))
    for _ in range(300):
        ctrl.step(sm)
        if ctrl._disc_target is not None:
            n = next(n for n in ts.game_map.npcs if (n.start_x, n.start_y) == ctrl._disc_target)
            assert not discovery.is_guard(n)


# --- Dawn: the guards bribed from a pocket (user 2026-12-14) ---------------------


def _dawn_alarm(am, at, guard_at):
    ctrl, sm, ts, party, nb = _town(am, discovery.DAWN_MAP, at)
    party.members[0].gold = discovery.DAWN_BRIBE_GOLD
    guards = [n for n in ts.game_map.npcs if getattr(n, "tile_index", -1) == 18]
    for n in guards:
        n.movement = "ATTACK_AVATAR"
    guards[0].x, guards[0].y = guard_at
    ctrl._emit_key = lambda _sm, key, **_kw: key
    return ctrl, sm, ts, party, guards


def test_dawn_the_pocket_is_a_dead_end_with_no_open_diagonal(am):
    """Dawn's only gate is 77 steps west of the wizard's corner, with all
    eight guards at it. The nearest pocket (four diagonals blocked) is the
    shop room at [41,43], one side open."""
    ctrl, sm, ts, party, guards = _dawn_alarm(am, (56, 56), (6, 25))
    g = ts.game_map
    npc_tiles = {(n.x, n.y) for n in g.npcs}
    assert ctrl._pocket_tile(g, party, (56, 56), npc_tiles) == (42, 43)


def test_dawn_walks_to_the_pocket_then_lets_the_guards_come(am):
    ctrl, sm, ts, party, guards = _dawn_alarm(am, (56, 56), (6, 25))
    key = ctrl._flee_town(sm, ts.game_map, party, 56, 56, set())
    assert key in (pygame.K_LEFT, pygame.K_UP, pygame.K_DOWN)  # on its way, not west at the guards
    ctrl._pocket[1] = (42, 43)
    assert ctrl._flee_town(sm, ts.game_map, party, 42, 43, set()) == pygame.K_SPACE


def test_dawn_bribes_the_guard_that_steps_up(am):
    ctrl, sm, ts, party, guards = _dawn_alarm(am, (42, 43), (43, 43))
    assert ctrl._flee_town(sm, ts.game_map, party, 42, 43, set()) == pygame.K_o


def test_dawn_without_bribe_gold_walks_out_as_before(am):
    ctrl, sm, ts, party, guards = _dawn_alarm(am, (56, 56), (6, 25))
    party.members[0].gold = 300
    ctrl._flee_town(sm, ts.game_map, party, 56, 56, set())
    assert ctrl.__dict__.get("_pocket") is None


def test_dawn_no_fight_without_the_bribe_gold_in_one_purse(am):
    ctrl, sm, ts, party, nb = _town(am, discovery.DAWN_MAP, (50, 56))
    for m in party.members:
        m.level = discovery.DAWN_FIGHT_LEVEL
    discovery.learn(nb, "<DIG> UP EXOTICS", "DAWN")
    nb["talked"][str(discovery.DAWN_MAP)] = [list(f) for f in discovery.DAWN_WIZARD_FLANKS]
    ctrl._emit_key = lambda _sm, key, **_kw: key
    g = ts.game_map
    assert ctrl._disc_dawn(sm, ts, g, party, 50, 56) is None  # no gold: no fight
    party.members[1].gold = discovery.DAWN_BRIBE_GOLD // 2
    party.members[2].gold = discovery.DAWN_BRIBE_GOLD // 2
    assert ctrl._disc_dawn(sm, ts, g, party, 50, 56) == pygame.K_j  # pooled first
    party.members[1].gold = discovery.DAWN_BRIBE_GOLD
    assert ctrl._disc_dawn(sm, ts, g, party, 50, 56) not in (None, pygame.K_j)


def test_a_free_follower_in_the_only_doorway_is_bribed(pygame_setup, am):
    """Batch 4f98726 seed 59: a guard free in Lord British's castle followed
    the party into a dead-end room and stood in its one doorway, [45,32];
    the party waited there until it starved. Alone in the way, he counts
    as shutting the party in: bribed (the party has the gold)."""
    ctrl, sm, ts, party, nb = _town(am, LB_CASTLE, (46, 32))
    gm = ts.game_map
    ctrl._disc_released(sm, ts, gm, party, 46, 32, LB_CASTLE)
    party.members[0].gold = 500
    gm.set_tile(45, 32, gm.get_tile(44, 32))  # the room's door, opened on the way in
    guard = next(n for n in gm.npcs if getattr(n, "movement", "") == "FOLLOW_AVATAR" and n.tile_index == 18)
    ctrl._rel_pens[id(guard)] = None  # free in the town
    for n in gm.npcs:
        if n is not guard and max(abs(n.x - 46), abs(n.y - 32)) <= 2:
            n.x, n.y = n.start_x, n.start_y = 2, 2
    guard.x, guard.y = 45, 32
    npc_tiles = {(n.x, n.y) for n in gm.npcs}
    keys = [ctrl._walk_out_of_town(sm, gm, party, 46, 32, npc_tiles) for _ in range(3)]
    assert pygame.K_o in keys, keys


def test_a_means_gained_during_the_visit_gives_the_given_up_another_try(pygame_setup, am):
    """Batch 1ef9999 seed 79: Montor West's prisoners were given up with 67
    gold (no bribe), the party sold gear up to 417, and the town was noted
    canvassed with the bribe in hand; "<SEARCH>" was never heard and the
    party never sailed. With the gold come, they are tried again."""
    ctrl, sm, ts, party, nb = _town(am, MONTOR_WEST, (30, 12))
    gm = ts.game_map
    nb["facts"].append("bribe")
    ctrl._disc_visit = obj_serial(ts)
    ctrl._disc_given_up = {THIEF}
    ctrl._disc_given_means = discovery.means_key(party, nb)  # no gold for a bribe
    party.members[0].gold = 500
    party.members[0].keys = 3  # and a key for the cell door
    npc_tiles = {(n.x, n.y) for n in gm.npcs}
    key = ctrl._disc_canvass(sm, ts, gm, party, 30, 12, MONTOR_WEST, npc_tiles, nb, "Montor West")
    assert key is not None
    assert THIEF not in ctrl._disc_given_up
