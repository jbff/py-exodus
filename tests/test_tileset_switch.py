"""Changing the look in the middle of a session (Settings) redraws every
picture from the new tile set: none kept from the old one is shown.

Seen on 1.0: a game won in the C64 look showed three fighters in EGA on the
victory page, kept from the party screen before the switch.
"""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.constants import Profession
from py_exodus.ui import gem_view, roster_view
from py_exodus.world.map import GameMap


@pytest.fixture
def display():
    pygame.init()
    pygame.display.set_mode((960, 720))


def _bytes(surf: pygame.Surface) -> bytes:
    return pygame.image.tobytes(surf, "RGB")


def _assets(tileset: str) -> AssetManager:
    am = AssetManager()
    am.set_tileset(tileset)
    return am


@pytest.mark.parametrize("old, new", [("ega", "c64"), ("c64", "ega")])
def test_class_pictures_follow_a_change_of_tile_set(display, old, new):
    am, fresh = _assets(old), _assets(new)
    before = _bytes(roster_view.sprite(am, Profession.PALADIN, 48))  # a party card
    am.set_tileset(new)
    for prof in (Profession.PALADIN, Profession.BARBARIAN, Profession.RANGER):  # the victory page
        shown = _bytes(roster_view.sprite(am, prof, 48))
        assert shown == _bytes(roster_view.sprite(fresh, prof, 48)), prof
    assert _bytes(roster_view.sprite(am, Profession.PALADIN, 48)) != before


def test_the_peer_map_follows_a_change_of_tile_set(display):
    am, fresh = _assets("ega"), _assets("c64")
    grass = next(t for t in am.tile_defs.values() if t.name == "grass")
    game_map = GameMap(name="Test", width=8, height=8, tiles=[grass] * 64)
    before = _bytes(gem_view._terrain(game_map, am, 16))
    am.set_tileset("c64")
    after = _bytes(gem_view._terrain(game_map, am, 16))
    assert after != before
    assert after == _bytes(gem_view._terrain(game_map, fresh, 16))
