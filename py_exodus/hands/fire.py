"""Shots on Sosaria: the squares a pirate or a dragon in sight can hit.

The game's rule (``OverworldScreen._lw_monster_shoot``): half the time, on
its turn, a shooter fires toward the party, a square at a time on each axis,
three squares at most, so only along a row, a column or a diagonal. The shot
stops at mountains, walls and the void, and at any square the party does not
see, but not at the shooter's own square: a pirate on water the party
can't see, behind a forest, still fires. So with a chart, any water it
knows of on the screen but out of sight counts as a pirate that may be
there: for where the party stands, and for where it steps out to. One
that reaches the party hurts every living member. It is a fact of the
world, as the map is: nobody here decides anything about it.
"""
from __future__ import annotations

from py_exodus.hands.chart import SIZE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.screens.overworld import OverworldScreen

SHOOTERS = frozenset(OverworldScreen.LW_SHOOTERS)
BLOCKERS = frozenset(OverworldScreen.LW_SHOT_BLOCKERS)
REACH = 3  # squares a shot flies
SCREEN = 5  # squares each way the screen shows, and a shooter fires within


def in_reach(sight: Sight, square: Square, chart: Chart | None = None) -> bool:
    """Whether a shooter in sight could hit ``square`` from where it is, or,
    with a chart, a pirate on water out of sight from here. Walks don't ask
    that (``under_fire``): from elsewhere the party sees other squares."""
    shooters = [(f.x, f.y) for f in sight.figures if f.name in SHOOTERS]
    if chart:
        shooters += _hidden_water(sight, square, chart)
    return any(_hits(sight, at, square) for at in shooters)


def under_fire(sight: Sight) -> frozenset[Square]:
    """The squares in sight a shot from a shooter in sight can reach. Only
    Sosaria's shooters fire."""
    if sight.place != "surface":
        return frozenset()
    return frozenset(at for at in sight.seen if in_reach(sight, at))


def _hidden_water(sight: Sight, square: Square, chart: Chart) -> list[Square]:
    """The squares on the screen but out of sight, along a shot's lines to
    ``square``, that the chart knows as water: where a pirate the party
    can't see may be. Off the screen it is as unknown as all else there."""
    lines = ((k * sx, k * sy) for k in range(1, REACH + 1) for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy)
    near = (((square[0] + dx) % SIZE, (square[1] + dy) % SIZE) for dx, dy in lines)
    return [at for at in near if _on_screen(sight, at) and at not in sight.seen and chart.tile(SOSARIA, *at) == "water"]


def _on_screen(sight: Sight, at: Square) -> bool:
    """Within the 11x11 squares around the party, where a shooter fires from."""
    return all(min(abs(a - b), SIZE - abs(a - b)) <= SCREEN for a, b in zip(at, (sight.x, sight.y)))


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

