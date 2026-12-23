"""Shots on the surface: the squares a pirate or a dragon can hit, on
Sosaria and on Ambrosia.

The game's rule (``OverworldScreen._update_creatures``): at every turn of
the monsters, a pass included, each one first steps toward the party
(world/monster_step.py); one whose step meets the party fights instead.
Then, half the time, a shooter fires toward the party (world/shots.py), a square at a time on each axis,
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
through where it is not, or where there is no other way. There is no way
around a shooter the walk goes up to, to fight it: it turns with the party
at every step, so its reach is no cost on that walk (``under_fire``). What
the shots of a walk may cost in all, deaths counted, is ``toll``: whoever
sends the walk weighs it (entities/risk.py).
"""
from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import replace
from functools import lru_cache

from py_exodus.constants import Transport
from py_exodus.entities import risk
from py_exodus.hands.chart import SIZE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Figure, Sight
from py_exodus.world.field_of_view import SIGHT_BLOCKERS
from py_exodus.world.monster_step import step, terrain_ok
from py_exodus.world.shots import BLOCKERS, FIRES, ROLLS, SHOOTERS, SHOT_RANGE, SURFACE_HITS

#: What a square in reach costs a walk: what a member may expect to lose
#: there, a turn's shot on average, as steps (risk.STEPS_A_HIT_POINT).
SHOT_COST = round(sum(SURFACE_HITS) / ROLLS * FIRES / ROLLS * risk.STEPS_A_HIT_POINT)


def toll(sight: Sight, route: tuple[Square, ...], chart: Chart) -> int:
    """What the shots of walking ``route`` may cost the living, in gold
    (risk.shots): a turn for each square of it in reach."""
    turns = sum(in_reach(sight, at, chart) for at in route)
    return risk.shots([m.hp for m in sight.living.values()], turns)


def in_reach(sight: Sight, square: Square, chart: Chart) -> bool:
    """Whether a shooter in sight could hit the party on ``square``, from
    where it will stand once it has stepped toward it; or a pirate out of
    sight behind a forest. A square out of sight is judged by the map, as
    the party will see it when it stands there."""
    return _shot_at(sight, square, chart) or square in unseen_reach(chart, sight.map_id)


def _shot_at(sight: Sight, square: Square, chart: Chart, but: Collection[Square] = ()) -> bool:
    """``in_reach``, of the shooters in sight alone, but those on ``but``."""
    shooters = (f for f in sight.figures if f.name in SHOOTERS and (f.x, f.y) not in but)
    stood = (stepped(sight, f, square, chart) for f in shooters)
    return any(at and _hits(sight, at, square, chart) for at in stood)


def stepped(
    sight: Sight, shooter: Figure, party: Square, chart: Chart, taken: Collection[Square] | None = None
) -> Square | None:
    """Where ``shooter`` stands when it may fire at the party on ``party``:
    after its step toward it, onto ground it may enter that nobody holds.
    None: its step meets the party, and it fights instead. It errs toward
    caution twice: the game skips the monsters' turn every other turn while
    the party is mounted or at sea, and it refuses moon tiles, ships and
    chests too, which are not known here. ``taken``: the squares it may
    not step on (all the figures' by default)."""
    taken = {(f.x, f.y) for f in sight.figures} if taken is None else taken

    def may_enter(x: int, y: int) -> bool:
        tile = sight.seen.get((x, y)) or chart.tile(sight.map_id, x, y)
        return (x, y) not in taken and terrain_ok(shooter.name, tile)

    at = (shooter.x, shooter.y)
    to = step(at, party, (SIZE, SIZE), True, may_enter)
    return None if to == "attack" else to or at


def under_fire(sight: Sight, chart: Chart, prey: Collection[Square] = ()) -> frozenset[Square]:
    """The squares a shot can reach, as a walk up to the monsters on
    ``prey`` counts them: but for the shots of those, which follow the walk
    whichever way it goes. Those of a shooter in sight count whether the
    party sees them or not, and those behind a forest on all the land known,
    or a way would cost more or less as its squares come into sight and go
    out of it. Shooters fire on the surface: Sosaria's and Ambrosia's."""
    if sight.place != "surface":
        return frozenset()
    near = range(-SHOT_RANGE - 1, SHOT_RANGE + 2)  # it steps, and then it fires
    shooters = [f for f in sight.figures if f.name in SHOOTERS]
    around = {((f.x + dx) % SIZE, (f.y + dy) % SIZE) for f in shooters for dx in near for dy in near}
    return frozenset(at for at in around if _shot_at(sight, at, chart, prey)) | unseen_reach(chart, sight.map_id)


def foes(sight: Sight) -> list[Figure]:
    """The monsters in sight that the party may begin a fight with out on the
    surface: on Sosaria any; elsewhere, on Ambrosia, pirates only, and a
    dragon there is a wall, its reach a cost (the user, 2026-12-22)."""
    return [f for f in sight.figures if f.hostile and (sight.map_id == SOSARIA or f.name == "pirate")]


def chasers(sight: Sight, chart: Chart) -> frozenset[Square]:
    """Where the shooters in sight stand that are near enough to fire at the
    party, in line with it or not, whose step toward it moves them or meets
    it, and that can walk up to it over the ground in sight. Each steps toward it at every turn, so it follows the party
    wherever it goes, and fires: it is prey on any walk (the user,
    2026-12-21). One whose step leaves it where it stands, land or another
    monster in its way, follows nobody: its reach is a cost (seed 30). Of
    ``foes`` alone."""
    here = (sight.x, sight.y)
    if sight.place != "surface":
        return frozenset()
    shooters = (f for f in foes(sight) if f.name in SHOOTERS)
    moving = _moving(sight, here, chart)
    return frozenset(
        (f.x, f.y) for f in shooters
        if (f.x, f.y) in moving and _apart(stepped(sight, f, here, chart) or here, here) <= SHOT_RANGE
        and _walks_up(sight, f, here)
    )  # fmt: skip


def meeting(sight: Sight, chart: Chart, prey: Collection[Square], off: Collection[Square] = ()) -> tuple[Square, int] | None:
    """Where the party can stand for one of the shooters on ``prey`` to come
    up to it, a pirate from the water most of all, and the turns till it is
    there: the square, no more than ``SHOT_RANGE`` steps off, where that is
    soonest, by the step the game gives it at each of them. None: the land
    keeps it off everywhere near."""
    here, craft = (sight.x, sight.y), Transport(sight.craft)
    shut = {(f.x, f.y) for f in sight.figures} | set(off)
    ways, todo = {here: (here,)}, [here]  # by square: where the party is at the end of each turn, from now on
    for at in todo:
        if len(ways[at]) <= SHOT_RANGE:
            new = sorted(n for n in chart.beside(sight.map_id, {at}, craft) if n not in shut and n not in ways)
            ways |= {n: (*ways[at], n) for n in new}
            todo += new
    shooters = [f for f in sight.figures if (f.x, f.y) in prey]
    found = (
        (turns, len(way), at) for at, way in ways.items() for f in shooters
        if (turns := _comes_up(sight, chart, f, way[1:] or way))
    )  # fmt: skip
    turns, _, at = min(found, default=(0, 0, None))
    return at and (at, turns)


def _comes_up(sight: Sight, chart: Chart, shooter: Figure, way: tuple[Square, ...]) -> int:
    """The turns till ``shooter`` meets a party that walks ``way`` and stays
    at its end, or lies on a side of it there; 0: it never does."""
    for turn in range(1, len(way) + SHOT_RANGE + 1):
        party = way[min(turn, len(way)) - 1]
        at = stepped(sight, shooter, party, chart, () if turn > 1 else None)
        if at is None or (turn >= len(way) and _apart(at, party, sum) == 1):
            return turn
        if at == (shooter.x, shooter.y) and turn > len(way):
            return 0
        shooter = replace(shooter, x=at[0], y=at[1])
    return 0


def _apart(one: Square, other: Square, of: Callable = max) -> int:
    """The steps from one to the other on a map that goes round (``sum``: with none askew)."""
    return of(min((a - b) % SIZE, (b - a) % SIZE) for a, b in zip(one, other))


def _moving(sight: Sight, party: Square, chart: Chart) -> set[Square]:
    """Where the monsters stand whose step toward the party moves them, now
    or once those in their way have moved: one held only by monsters that
    can never move is held for good."""
    moving: set[Square] = set()
    while True:
        held = {(f.x, f.y) for f in sight.figures} - moving
        new = {
            (f.x, f.y) for f in sight.figures
            if f.hostile and (f.x, f.y) in held and stepped(sight, f, party, chart, held - {(f.x, f.y)}) != (f.x, f.y)
        }  # fmt: skip
        if not new:
            return moving
        moving |= new


def _walks_up(sight: Sight, shooter: Figure, party: Square) -> bool:
    """Whether ``shooter`` has a way, over ground in sight it may enter, to a
    square beside the party: whoever stands in it now moves too."""

    def around(x: int, y: int) -> set[Square]:
        return {((x + dx) % SIZE, (y + dy) % SIZE) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    beside, todo = around(*party), [(shooter.x, shooter.y)]
    been = set(todo)
    while todo:
        at = todo.pop()
        if at in beside:
            return True
        ahead = {n for n in around(*at) - been if terrain_ok(shooter.name, sight.seen.get(n))}
        been |= ahead
        todo.extend(ahead)
    return False


def unseen_reach(chart: Chart, map_id: int) -> frozenset[Square]:
    """Where a pirate the party can't see may hit it on the map ``map_id``,
    by the map alone: it stays the same, whoever is about."""
    return _behind_forests(chart.land(map_id))


@lru_cache(maxsize=2)
def _behind_forests(land: tuple[str | None, ...]) -> frozenset[Square]:
    """The squares with water two or three squares off on a line, with a
    forest just before it and nothing before that to hide the forest: from
    there the party sees the forest and every square the shot crosses, but
    not the water. Worked out once for the land as it is known."""

    def tile(x: int, y: int) -> str | None:
        return land[y % SIZE * SIZE + x % SIZE]

    found = set()
    for x, y in ((i % SIZE, i // SIZE) for i, name in enumerate(land) if name == "forest"):
        for sx, sy in ((sx, sy) for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy):
            if tile(x + sx, y + sy) != "water":
                continue
            for k in range(1, SHOT_RANGE):  # the party k squares before the forest
                if any(tile(x - n * sx, y - n * sy) in SIGHT_BLOCKERS for n in range(1, k)):
                    break
                found.add(((x - k * sx) % SIZE, (y - k * sy) % SIZE))
    return frozenset(found)


def _hits(sight: Sight, shooter: Square, target: Square, chart: Chart) -> bool:
    dx, dy = target[0] - shooter[0], target[1] - shooter[1]  # the game does not go round
    far = max(abs(dx), abs(dy))
    if not 0 < far <= SHOT_RANGE or (dx and dy and abs(dx) != abs(dy)):
        return False
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    for k in range(1, far + 1):
        at = ((shooter[0] + k * sx) % SIZE, (shooter[1] + k * sy) % SIZE)
        tile = sight.seen.get(at) or chart.tile(sight.map_id, *at)
        if tile is None or tile in BLOCKERS:
            return False
    return True

