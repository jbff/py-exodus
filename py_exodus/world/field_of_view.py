"""What the party sees on the map view: the original's bent-ray sight.

USER RULING 2026-12-04: the map view's line of sight follows the original
game, which the C64 (UPDT $CA99-$CAFF) and LairWare (DrawMap,
UltimaGraphics.c:567-640) share. It replaced the recursive shadowcasting
taken from gdx-exodus.

Every cell of the 11x11 view walks toward the party, one step at a time,
diagonally until it is level with the party in one axis and then straight
(a "queen's move"). If any cell on that walk, before the party, is forest,
mountains, wall or a cell already hidden, the cell is hidden (LairWare sets
it to void, 0x48). The cell itself is never tested, so the near face of a
forest, a mountain or a wall is always seen.

The original keeps monsters, people, ships and chests in the map grid, so a
cell holding one has that thing's byte, not the terrain under it: a monster
standing in forest does not block. Callers pass those cells as ``occupied``.
"""
from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from typing import TYPE_CHECKING, Any

from py_exodus.constants import VIEWPORT_TILES
from py_exodus.entities.party import objects_on

if TYPE_CHECKING:
    from py_exodus.entities.party import Party
    from py_exodus.world.map import GameMap

# The tiles DrawMap treats as blocking, by shifted tile value
# (UltimaGraphics.c:609): 6 = forest (raw 0x0C), 8 = mountains (raw 0x10),
# 0x46 = wall (raw 0x8C), 0x48 = void (raw 0x90, tile 36 "blank" here; it
# lies on no playable map, only on the vignettes).
SIGHT_BLOCKERS: frozenset[str] = frozenset({"forest", "mountains", "wall", "blank"})


def sight_mask(blocks: list[bool], half: int = VIEWPORT_TILES // 2) -> list[bool]:
    """Return which view cells are hidden, given which cells block.

    ``blocks`` is the view row-major (index = vy * size + vx, size =
    2 * half + 1, party at the middle cell). LairWare DrawMap's hiding loop
    (UltimaGraphics.c:599-632): cells run from the last index down to 0,
    and a cell hidden earlier blocks the rays that pass through it
    afterwards.
    """
    walks = _walks(half)
    hidden = [False] * len(walks)
    for offset in range(len(walks) - 1, -1, -1):
        for cell in walks[offset]:
            if blocks[cell] or hidden[cell]:
                hidden[offset] = True
                break
    return hidden


@cache
def _walks(half: int) -> tuple[tuple[int, ...], ...]:
    """For each cell of the view, the cells its walk toward the party passes,
    in order, the party's own left out: a straight transcription of
    DrawMap's walk. It hangs on the view's size alone."""
    size = 2 * half + 1
    centre = half * size + half
    xhide = [1] * half + [0] + [-1] * half
    yhide = [size] * half + [0] + [-size] * half
    walks = []
    for offset in range(size * size):
        xt, yt = offset % size, offset // size
        o2, walk = offset, []
        while (o2 := o2 + xhide[xt] + yhide[yt]) != centre:
            walk.append(o2)
            xt += xhide[xt]
            # DrawMap steps the row with xhide[yt] (one row toward the party).
            yt += xhide[yt]
        walks.append(tuple(walk))
    return tuple(walks)


def compute_fov(
    game_map: GameMap,
    origin_x: int,
    origin_y: int,
    radius: int = VIEWPORT_TILES // 2,
    occupied: Iterable[tuple[int, int]] | None = None,
) -> set[tuple[int, int]]:
    """Return the map cells the party at (origin_x, origin_y) can see.

    The view is the square of ``radius`` cells each way (the 11x11 map
    view by default). When ``game_map.no_line_of_sight`` is True (combat
    maps) every cell of it is visible. Otherwise the original's bent-ray
    sight decides (``sight_mask``). ``occupied`` lists the cells that hold
    a monster, person or object; their terrain does not block.

    On wrapping maps both the normalized (x % W, y % H) and the raw
    coordinates are returned; on others only cells inside the map. A cell
    off the edge of a town reads as grass in the original (GetXYVal,
    UltimaMisc.c:987-990), so it never blocks.
    """
    visible: set[tuple[int, int]] = set()
    is_wrap = game_map.border_behavior == "wrap"
    width = game_map.width
    height = game_map.height

    def add_tile(x: int, y: int) -> None:
        if is_wrap:
            visible.add((x % width, y % height))
            visible.add((x, y))
        elif 0 <= x < width and 0 <= y < height:
            visible.add((x, y))

    half = max(0, radius)
    size = 2 * half + 1
    cells = [
        (origin_x + vx - half, origin_y + vy - half)
        for vy in range(size)
        for vx in range(size)
    ]

    if game_map.no_line_of_sight:
        for x, y in cells:
            add_tile(x, y)
        return visible

    if is_wrap:
        taken = {(x % width, y % height) for x, y in occupied or ()}
    else:
        taken = set(occupied or ())

    def blocks(x: int, y: int) -> bool:
        key = (x % width, y % height) if is_wrap else (x, y)
        if key in taken:
            return False
        tile = game_map.get_tile(x, y)
        return tile is not None and tile.name in SIGHT_BLOCKERS

    hidden = sight_mask([blocks(x, y) for x, y in cells], half)
    for (x, y), is_hidden in zip(cells, hidden):
        if not is_hidden:
            add_tile(x, y)
    return visible


def occupied_cells(
    game_map: GameMap, party: Party | None, monsters: Iterable[dict[str, Any]]
) -> set[tuple[int, int]]:
    """Cells holding a monster, person or object that the view draws."""
    return {
        *((t["x"], t["y"]) for t in (*objects_on(party, game_map), *monsters)),
        *((p.x, p.y) for p in game_map.npcs),
    }


def in_sight(
    game_map: GameMap, x: int, y: int, party: Party | None, monsters: Iterable[dict[str, Any]] = ()
) -> set[tuple[int, int]]:
    """What the party at (x, y) sees of the map, as it is drawn and as
    autoplay's eyes read it (``compute_fov``'s cells)."""
    return compute_fov(game_map, x, y, occupied=occupied_cells(game_map, party, monsters))
