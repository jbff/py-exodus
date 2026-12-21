"""The mini-map: Sosaria, two pixels a tile, only what the party has seen.

Sosaria alone (user 2026-12-20): never Ambrosia, a town or a dungeon level,
which stay the Peer gem's. What has been seen comes from the notebook
(``party.discovery``), kept in every game.
"""
from __future__ import annotations

from typing import Any

import pygame

from py_exodus.autoplay import discovery

CELL = 2
UNSEEN = (0, 0, 0)
UNLIT_TILE = (24, 24, 24)  # a tile with no lit pixel, still told from the unseen
FRAME = (51, 51, 51)
HERE = (255, 255, 255)
#: One picture kept: (asset manager, tile set, seen tiles) -> surface.
_drawn: dict[str, Any] = {"key": None, "map": None, "terrain": None, "terrain_key": None}


def _colour(tile: pygame.Surface) -> tuple[int, int, int]:
    """A tile's colour at this size: the average of its lit pixels, dimmer
    the fewer it has (grass under forest), never too dark to see. A plain
    average is nearly black: most of a tile's pixels are."""
    w, h = tile.get_size()
    lit = [c for x in range(w) for y in range(h) if sum(c := tile.get_at((x, y))[:3]) > 0]
    if not lit:
        return UNLIT_TILE
    share = max(0.35, min(1.0, 1.6 * len(lit) / (w * h)))
    return tuple(int(share * sum(c[i] for c in lit) / len(lit)) for i in range(3))


def _terrain(asset_mgr: Any) -> pygame.Surface:
    """All of Sosaria, each tile in one colour (``_colour``)."""
    from py_exodus.world.loader import load_map

    key = (id(asset_mgr), getattr(asset_mgr, "tileset", None))
    if _drawn["terrain_key"] == key:
        return _drawn["terrain"]
    gmap = load_map(0, asset_mgr)
    out = pygame.Surface((gmap.width * CELL, gmap.height * CELL))
    colours: dict[str, tuple[int, int, int]] = {}
    for y in range(gmap.height):
        for x in range(gmap.width):
            name = getattr(gmap.get_tile(x, y), "name", "")
            if name not in colours:
                colours[name] = _colour(asset_mgr.get_tile_surface(name))
            out.fill(colours[name], (x * CELL, y * CELL, CELL, CELL))
    _drawn["terrain"], _drawn["terrain_key"] = out, key
    return out


def seen_map(asset_mgr: Any, notebook: dict | None) -> pygame.Surface:
    """Sosaria with every tile the party has not seen left black."""
    terrain = _terrain(asset_mgr)
    seen = (notebook or {}).get("seen") or ""
    key = (_drawn["terrain_key"], seen)
    if _drawn["key"] != key:
        out = pygame.Surface(terrain.get_size())
        out.fill(UNSEEN)
        bits = discovery.seen_bits(notebook or {})
        for y in range(discovery.SOSARIA_SIZE):
            for x in range(discovery.SOSARIA_SIZE):
                if discovery.is_seen(bits, x, y):
                    cell = (x * CELL, y * CELL, CELL, CELL)
                    out.blit(terrain, cell[:2], cell)
        _drawn["key"], _drawn["map"] = key, out
    return _drawn["map"]


def render_minimap(surface: pygame.Surface, rect: pygame.Rect, asset_mgr: Any,
                   party: Any, at: tuple[int, int]) -> None:
    """The mini-map framed in ``rect``, the party a white dot at ``at``."""
    picture = seen_map(asset_mgr, getattr(party, "discovery", None))
    pygame.draw.rect(surface, FRAME, rect, width=1, border_radius=2)
    x0 = rect.x + (rect.width - picture.get_width()) // 2
    y0 = rect.y + (rect.height - picture.get_height()) // 2
    surface.blit(picture, (x0, y0))
    old = surface.get_clip()
    surface.set_clip(rect)
    pygame.draw.rect(surface, HERE, (x0 + at[0] * CELL - 1, y0 + at[1] * CELL - 1, CELL + 2, CELL + 2))
    surface.set_clip(old)
