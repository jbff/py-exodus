"""Transact with someone who has no talk line (ctrl & 0x0F == 0, e.g. a
guard): the C64's GOOD DAY! ($672D) and LairWare's message 89 (Transact,
UltimaMain.c:2333-2344). User report 2026-12-02: it said NOT HERE!."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from py_exodus.autoplay import batch
from py_exodus.constants import Direction
from py_exodus.screens.town import TownScreen
from py_exodus.world.map import MapNpc


def _screen():
    pygame.init()
    return TownScreen(party=batch.build_party(), asset_mgr=batch._assets(), map_id=2, start_x=32, start_y=62)


def _place(scr, npc):
    scr.game_map.npcs = [n for n in scr.game_map.npcs if (n.x, n.y) != (npc.x, npc.y)] + [npc]


def test_no_talk_line_says_good_day():
    scr = _screen()
    x, y = scr.avatar_x, scr.avatar_y - 1
    guard = scr.game_map.npcs[0]
    guard.x, guard.y = x, y
    guard.conversation = None
    _place(scr, guard)
    scr._talk_to_direction(Direction.NORTH)
    lines = list(scr.text_log.history)
    assert lines[-1] == "GOOD DAY!", lines[-3:]


def test_nobody_there_is_not_here():
    scr = _screen()
    x, y = scr.avatar_x, scr.avatar_y - 1
    scr.game_map.npcs = [n for n in scr.game_map.npcs if (n.x, n.y) != (x, y)]
    scr._talk_to_direction(Direction.NORTH)
    assert any("NOT HERE!" in ln for ln in scr.text_log.history)


def test_a_shop_sells_over_its_counter_only():
    """C64 $66AF-$66D3: a counter tile, then the merchant behind it. Beside
    the merchant there is only talk (user ruling 2026-12-21)."""
    pygame.init()
    scr = TownScreen(party=batch.build_party(), asset_mgr=batch._assets(), map_id=8, start_x=35, start_y=12)
    keeper = next(n for n in scr.game_map.npcs if scr._find_vendor_at(n) is not None and n.y == 10)
    keeper.x, keeper.y = 35, 10
    _place(scr, keeper)
    scr.avatar_x, scr.avatar_y = 34, 10  # behind the counter, beside the keeper
    scr._talk_to_direction(Direction.EAST)
    assert scr.text_log.history[-1] == "GOOD DAY!" and not scr.text_log.is_waiting_for_input
    scr.avatar_x, scr.avatar_y = 35, 12
    scr._talk_to_direction(Direction.NORTH)
    assert scr.text_log.is_waiting_for_input
