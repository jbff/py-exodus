"""The C64 original's event scenes (``--vignettes c64``).

The C64 shows the fountain, the Mark (the red-hot rod), the Time Lord and a
shrine as an 11x11 grid of map tiles in the map pane: the disk files FNTN,
BRND, TIME and SHRN, one tile byte per cell (tile index = byte / 2). The
grids live in ``assets/maps/vignette_<code>.json`` with the indexes as ours
(0-63, LairWare's order, the original's), and are drawn here with the
active tile set, so the scene follows ``--tiles``. Each tile's first frame
is drawn: the scene is still, as in the research renders.
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pygame

from py_exodus.constants import TILE_SIZE, VIEWPORT_TILES

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager

#: Picture name (the dungeon close-up kinds, and "shrine") -> C64 file code.
VIGNETTE_CODES: dict[str, str] = {
    "fountain": "FNTN",
    "rod": "BRND",
    "timelord": "TIME",
    "shrine": "SHRN",
}


def uses_c64(asset_mgr: AssetManager | None) -> bool:
    """True when ``--vignettes c64`` is chosen."""
    return getattr(asset_mgr, "vignettes", None) == "c64"


def load_grid(asset_mgr: AssetManager, kind: str) -> list[list[int]]:
    """The 11x11 tile-index grid for picture ``kind``."""
    code = VIGNETTE_CODES[kind]
    path = asset_mgr.resolve_path("maps", f"vignette_{code.lower()}.json")
    with open(path, encoding="utf-8") as fh:
        grid = json.load(fh)["tiles"]
    if len(grid) != VIEWPORT_TILES or any(len(row) != VIEWPORT_TILES for row in grid):
        raise ValueError(f"{path.name}: not an 11x11 grid")
    return grid


def render_vignette(asset_mgr: AssetManager, kind: str) -> pygame.Surface:
    """Picture ``kind`` as a 176x176 surface in the active tile set."""
    if not asset_mgr.tile_defs or not asset_mgr.tiles:
        asset_mgr.load_tiles()
    grid = load_grid(asset_mgr, kind)
    size = VIEWPORT_TILES * TILE_SIZE
    surf = pygame.Surface((size, size))
    surf.fill((0, 0, 0))
    for y, row in enumerate(grid):
        for x, index in enumerate(row):
            name = asset_mgr.get_tile_by_index(index).name
            surf.blit(asset_mgr.get_tile_surface(name, 0), (x * TILE_SIZE, y * TILE_SIZE))
    return surf
