"""The mini-map: the map the party is on, as far as it knows it.

Sosaria, Ambrosia, a town or a castle at two pixels a tile; a dungeon level
at eight a cell, in the Peer view's pieces. What the party has not seen stays
black; a map a gem has shown is whole (user 2026-12-21, autoplay/map_memory.py).
Only the place itself: people, monsters and ships are the gem's alone.
"""
from __future__ import annotations

from typing import Any, NamedTuple

import pygame

from py_exodus.autoplay import dungeon_knowledge, map_memory
from py_exodus.autoplay.discovery import is_seen
from py_exodus.ui import gem_view

CELL = 2
DUNGEON_CELL = 8
UNSEEN = (0, 0, 0)
UNLIT_TILE = (24, 24, 24)  # a tile with no lit pixel, still told from the unseen
FRAME = (51, 51, 51)
HERE = (255, 255, 255)
#: A dungeon fixture learned by use, by the start of its name; the gem's own
#: "something here" piece until then.
LEARNED = {"FOUNTAIN": (90, 170, 255), "MARK": (255, 90, 60)}
LEARNED_DANGER = (200, 90, 220)  # a trap, gremlins or a strange wind

#: One of each kept: the land's colours, the land as known, the level as known.
_kept: dict[str, tuple[Any, pygame.Surface]] = {}


class Place(NamedTuple):
    """Where the party is: a map, its id, and a cell (``z`` in a dungeon)."""

    map_id: int
    game_map: Any
    x: int
    y: int
    z: int | None = None


def _keep(name: str, key: tuple, draw) -> pygame.Surface:
    """The picture ``name`` while ``key`` holds, else drawn anew. The keys
    hold the maps themselves: an id could pass to a new map."""
    old = _kept.get(name)
    if old is None or len(old[0]) != len(key) or any(
        a is not b and (hasattr(a, "tiles") or a != b) for a, b in zip(old[0], key)
    ):
        _kept[name] = old = (key, draw())
    return old[1]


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


def _terrain(asset_mgr: Any, gmap: Any) -> pygame.Surface:
    """All of a 64x64 map, each tile in one colour (``_colour``)."""

    def draw() -> pygame.Surface:
        out = pygame.Surface((gmap.width * CELL, gmap.height * CELL))
        colours: dict[str, tuple[int, int, int]] = {}
        for y in range(gmap.height):
            for x in range(gmap.width):
                name = getattr(gmap.get_tile(x, y), "name", "")
                if name not in colours:
                    colours[name] = _colour(asset_mgr.get_tile_surface(name))
                out.fill(colours[name], (x * CELL, y * CELL, CELL, CELL))
        return out

    return _keep("terrain", (id(asset_mgr), getattr(asset_mgr, "tileset", None), gmap, gmap.revision), draw)


def land_map(asset_mgr: Any, notebook: dict | None, map_id: int, gmap: Any) -> pygame.Surface:
    """A 64x64 map with every tile the party does not know left black."""
    terrain = _terrain(asset_mgr, gmap)
    if map_memory.is_mapped(notebook, map_id):
        return terrain
    seen = map_memory.seen_hex(notebook, map_id)

    def draw() -> pygame.Surface:
        out = pygame.Surface(terrain.get_size())
        out.fill(UNSEEN)
        bits = map_memory.bits(seen)
        for y in range(gmap.height):
            for x in range(gmap.width):
                if is_seen(bits, x, y):
                    cell = (x * CELL, y * CELL, CELL, CELL)
                    out.blit(terrain, cell[:2], cell)
        return out

    return _keep("land", (id(asset_mgr), getattr(asset_mgr, "tileset", None), gmap, gmap.revision, map_id, seen), draw)


def level_map(notebook: dict | None, map_id: int, dmap: Any, z: int) -> pygame.Surface:
    """A dungeon level with every cell the party does not know left black."""
    cells = tuple(dungeon_knowledge.level_known(dmap, notebook or {}, map_id, z))

    def draw() -> pygame.Surface:
        c = DUNGEON_CELL
        out = pygame.Surface((dmap.width * c, dmap.height * c))
        out.fill(UNSEEN)
        for x, y, tile, learned in cells:
            piece = gem_view.dungeon_piece(tile)
            out.blit(gem_view.dungeon_piece_surface(piece, c), (x * c, y * c))
            if learned and piece == gem_view.PIECE_OTHER:
                colour = LEARNED.get(tile.name.split("_")[0], LEARNED_DANGER)
                out.fill(colour, (x * c + 2, y * c + 2, c - 4, c - 4))
        return out

    return _keep("level", (cells,), draw)


def render_minimap(surface: pygame.Surface, rect: pygame.Rect, asset_mgr: Any,
                   party: Any, place: Place) -> None:
    """The map of ``place`` framed in ``rect``, the party in white."""
    nb = getattr(party, "discovery", None)
    if place.z is None:
        cell, picture = CELL, land_map(asset_mgr, nb, place.map_id, place.game_map)
    else:
        cell, picture = DUNGEON_CELL, level_map(nb, place.map_id, place.game_map, place.z)
    pygame.draw.rect(surface, FRAME, rect, width=1, border_radius=2)
    x0 = rect.x + (rect.width - picture.get_width()) // 2
    y0 = rect.y + (rect.height - picture.get_height()) // 2
    surface.blit(picture, (x0, y0))
    old = surface.get_clip()
    surface.set_clip(rect)
    here = pygame.Rect(x0 + place.x * cell, y0 + place.y * cell, cell, cell)
    pygame.draw.rect(surface, HERE, here.inflate(2, 2) if place.z is None else here.inflate(-2, -2))
    surface.set_clip(old)
