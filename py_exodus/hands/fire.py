"""Shots on Sosaria: the squares a pirate or a dragon in sight can hit.

The game's rule (``OverworldScreen._lw_monster_shoot``): half the time, on
its turn, a shooter fires toward the party, a square at a time on each axis,
three squares at most, so only along a row, a column or a diagonal. The shot
stops at mountains, walls and the void, and at any square the party does not
see. One that reaches the party hurts every living member. It is a fact of
the world, as the map is: nobody here decides anything about it.
"""
from __future__ import annotations

from py_exodus.hands.chart import SIZE, Square
from py_exodus.hands.eyes import Sight
from py_exodus.screens.overworld import OverworldScreen

SHOOTERS = frozenset(OverworldScreen.LW_SHOOTERS)
BLOCKERS = frozenset(OverworldScreen.LW_SHOT_BLOCKERS)
REACH = 3  # squares a shot flies


def in_reach(sight: Sight, square: Square) -> bool:
    """Whether a shooter in sight could hit ``square`` from where it is."""
    return any(_hits(sight, (f.x, f.y), square) for f in sight.figures if f.name in SHOOTERS)


def under_fire(sight: Sight) -> frozenset[Square]:
    """The squares in sight a shot can reach. Only Sosaria's shooters fire."""
    if sight.place != "surface":
        return frozenset()
    return frozenset(at for at in sight.seen if in_reach(sight, at))


def _hits(sight: Sight, shooter: Square, target: Square) -> bool:
    dx, dy = target[0] - shooter[0], target[1] - shooter[1]  # the game does not go round
    far = max(abs(dx), abs(dy))
    if not 0 < far <= REACH or (dx and dy and abs(dx) != abs(dy)):
        return False
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    for k in range(1, far + 1):
        tile = sight.seen.get(((shooter[0] + k * sx) % SIZE, (shooter[1] + k * sy) % SIZE))
        if tile is None or tile in BLOCKERS:
            return False
    return True

