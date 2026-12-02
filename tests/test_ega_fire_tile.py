"""The EGA sheet's 'fire' tile is a bare white dot; the port draws combat's
red orb in its place everywhere (user 2026-12-02): attack and cannon balls,
bursts and fire fields alike. Other sheets keep their own art."""
from __future__ import annotations

import pygame

from py_exodus.assets import AssetManager
from py_exodus.ui.hit_orb import HIT_ORB_COLOURS


def _fire(pygame_setup, tileset):
    a = AssetManager(assets_dir="assets", tileset=tileset)
    a.load_tiles()
    return a.get_tile_surface("fire")


def test_ega_fire_is_the_red_orb(pygame_setup):
    for sheet in (None, "ega"):
        s = _fire(pygame_setup, sheet)
        w, h = s.get_size()
        # the red ring round the white core
        ring = s.get_at((w // 2 + round(3 * w / 16), h // 2))[:3]
        assert ring == HIT_ORB_COLOURS["fire"], (sheet, ring)
        assert s.get_at((w // 2, h // 2))[:3] == (255, 255, 255)
        assert s.get_at((0, 0))[:3] == (0, 0, 0)


def test_other_sheets_keep_their_fire_art(pygame_setup):
    orb = pygame.image.tobytes(_fire(pygame_setup, "ega"), "RGB")
    for sheet in ("lairware", "c64", "apple2"):
        art = pygame.image.tobytes(_fire(pygame_setup, sheet), "RGB")
        assert art != orb, sheet
