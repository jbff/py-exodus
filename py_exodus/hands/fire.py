"""Shots on Sosaria: the squares a pirate or a dragon can hit.

The game's rule (``OverworldScreen._lw_monster_shoot``): half the time, on
its turn, a shooter fires toward the party, a square at a time on each axis,
three squares at most, so only along a row, a column or a diagonal. The shot
stops at mountains, walls and the void, and at any square the party does not
see, but not at the shooter's own square. So a pirate the party can't see
still fires: on water behind a forest beside the party's line, as the forest
hides what lies beyond it (field_of_view.py) and lets a shot through. The
map says where that is, wherever the party stands, so every walk and step
out judges it the same; the game's monsters out of sight are never read.
One that reaches the party hurts every living member. The land out of every
pirate's reach is in world/grounds.py. These are facts of the world, as the
map is: nobody here decides anything about them.

A shot is no wall. A square in reach costs a walk what a member may expect
to lose there (``SHOT_COST``): ways go around where that is cheaper, and
through where it is not, or where there is no other way.
"""
from __future__ import annotations

from py_exodus.hands.chart import SIZE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.world.chests import c64_bomb_damage
from py_exodus.world.field_of_view import SIGHT_BLOCKERS
from py_exodus.world.grounds import REACH

SHOOTERS = frozenset(OverworldScreen.LW_SHOOTERS)
BLOCKERS = frozenset(OverworldScreen.LW_SHOT_BLOCKERS)


class _Roll:
    def __init__(self, n: int) -> None:
        self.n = n

    def randint(self, a: int, b: int) -> int:
        return self.n


#: The most a shot takes from each living member (the C64 bomb), and a
#: shooter fires half its turns.
SHOT_MOST = max(c64_bomb_damage(0, _Roll(n)) for n in range(256))
#: What a square in reach costs a walk: a step for each hit point a member
#: may expect to lose there, half a turn's shot on average.
SHOT_COST = round(sum(c64_bomb_damage(0, _Roll(n)) for n in range(256)) / 256 / 2)


def kills(sight: Sight, route: tuple[Square, ...], chart: Chart | None = None) -> bool:
    """Whether the shots of walking ``route`` could kill one of the living:
    a turn for each square of it in reach, a hit half of them, each the most
    a shot takes."""
    turns = sum(in_reach(sight, at, chart) for at in route)
    worst = (turns + 1) // 2 * SHOT_MOST
    return any(m.hp <= worst for m in sight.living.values())


def in_reach(sight: Sight, square: Square, chart: Chart | None = None) -> bool:
    """Whether a shooter in sight could hit ``square`` from where it is, or,
    with a chart, a pirate out of sight behind a forest. With a chart, a
    square out of sight is judged by the map, as the party will see it
    when it stands there."""
    seen = any(_hits(sight, (f.x, f.y), square, chart) for f in sight.figures if f.name in SHOOTERS)
    return seen or bool(chart and _behind_a_forest(square, chart))


def under_fire(sight: Sight, chart: Chart | None = None) -> frozenset[Square]:
    """The squares in sight a shot can reach. Only Sosaria's shooters fire."""
    if sight.place != "surface":
        return frozenset()
    return frozenset(at for at in sight.seen if in_reach(sight, at, chart))


def _behind_a_forest(square: Square, chart: Chart) -> bool:
    """Water two or three squares off on a line, with a forest just before it
    and nothing before that to hide the forest: from ``square`` the party
    sees the forest and every square the shot crosses, but not the water."""
    for sx, sy in ((sx, sy) for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy):
        line = [chart.tile(SOSARIA, square[0] + k * sx, square[1] + k * sy) for k in range(1, REACH + 1)]
        for k in range(2, REACH + 1):  # the water at k, the forest at k - 1
            if line[k - 1] == "water" and line[k - 2] == "forest" and not SIGHT_BLOCKERS & set(line[: k - 2]):
                return True
    return False


def _hits(sight: Sight, shooter: Square, target: Square, chart: Chart | None = None) -> bool:
    dx, dy = target[0] - shooter[0], target[1] - shooter[1]  # the game does not go round
    far = max(abs(dx), abs(dy))
    if not 0 < far <= REACH or (dx and dy and abs(dx) != abs(dy)):
        return False
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    for k in range(1, far + 1):
        at = ((shooter[0] + k * sx) % SIZE, (shooter[1] + k * sy) % SIZE)
        tile = sight.seen.get(at) or (chart.tile(SOSARIA, *at) if chart else None)
        if tile is None or tile in BLOCKERS:
            return False
    return True

