"""A monster's step on the map toward the party: the game's own rule
(LairWare GetMonsterDir + MoveMonsters, ValidMonsterDir), as a pure move.
The game (screens/overworld.py) and the hands (hands/fire.py) both read it.
"""
from __future__ import annotations

from collections.abc import Callable

Square = tuple[int, int]

# LairWare ValidMonsterDir (UltimaMisc.c:263-272): map values 0x29..0x3F
# (serpent 0x34, Man-O-War 0x38, pirate 0x3C) move only onto water (0);
# every other monster only onto grass, brush, forest or floor (4, 8, 12,
# 32). Lava, snakes, shrines and the like are closed to them.
SEA_KINDS = frozenset({"serpent", "squid", "pirate"})
LAND_TERRAIN = frozenset({"grass", "brush", "forest", "floor"})


def terrain_ok(kind: str, tile: str | None) -> bool:
    """Whether a monster of ``kind`` may step onto ground of ``tile``."""
    return tile == "water" if kind in SEA_KINDS else tile in LAND_TERRAIN


def step(
    at: Square, party: Square, size: Square, wrap: bool, may_enter: Callable[[int, int], bool]
) -> Square | str | None:
    """The step toward the party (shortest way over the wrap seams, as LW's
    byte-wrapped delta * 4 sign gives), trying (dx, dy), then (0, dy), then
    (dx, 0). Returns "attack" when the first step lands on the party, the
    new square, or None (it stays put)."""
    width, height = size

    def heading(delta: int, span: int) -> int:
        if wrap:
            delta = ((delta + span // 2) % span) - span // 2
        return (delta > 0) - (delta < 0)

    cx, cy = at
    dx = heading(party[0] - cx, width)
    dy = heading(party[1] - cy, height)

    def norm(x: int, y: int) -> Square:
        if wrap:
            return x % width, y % height
        return max(0, min(width - 1, x)), max(0, min(height - 1, y))

    if norm(cx + dx, cy + dy) == party:
        return "attack"
    for sx, sy in ((dx, dy), (0, dy), (dx, 0)):
        if sx == 0 and sy == 0:
            continue
        to = norm(cx + sx, cy + sy)
        if to in (at, party):
            continue
        if may_enter(*to):
            return to
    return None
