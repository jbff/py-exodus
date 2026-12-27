"""Someone who follows the party in a town, and stands in its only way. He
steps toward it at every turn and never onto it (world/monster_step.py), so
he stays where he is as long as the party stands beside him. It gives way, he
comes after it, and it walks round him.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Sequence, Set
from functools import lru_cache

from py_exodus.constants import SIZE
from py_exodus.hands.chart import BESIDE, Chart, Square
from py_exodus.hands.eyes import GUARD, Sight
from py_exodus.world.monster_step import step, terrain_ok

Them = tuple[Square, ...]  # where each is, the last in the town's list first, as the game moves them


def after_it(sight: Sight) -> dict[Square, int]:
    """Where those in sight are who follow the party in a town, and mean no
    harm; each with his number there. Beside one, also at a corner, his last step to
    it is enough to go by: if he was a wanderer, he will not come after it."""
    if sight.place != "town" or sight.time_stopped:
        return {}
    return {
        (f.x, f.y): f.who for f in sight.figures if (f.x, f.y) in sight.seen and not f.hostile
        and (f.follows or f.came and max(abs(f.x - sight.x), abs(f.y - sight.y)) == 1)
    }  # fmt: skip


def round_them(sight: Sight, chart: Chart, route: Sequence[Square], shut: Set[Square], turns: int) -> Square | None:
    """The next square of the shortest walk that lets the party go on by
    ``route`` to its end with nobody who follows it in the way, not over
    ``shut``, nor lava that burns it, in no more than ``turns``. None: he will
    be out of the way by himself, or it is him the party goes to, or there is
    no such walk. Whoever else is in sight stands where he is: one who wanders
    is looked at again at the next step."""
    follow, end = after_it(sight), route[-1]
    them = tuple(at for at in sorted(follow, key=follow.__getitem__, reverse=True) if abs(at[0] - end[0]) + abs(at[1] - end[1]) > 1)
    if not them:
        return None
    here = sight.x, sight.y
    still = {(f.x, f.y) for f in sight.figures if (f.x, f.y) in sight.seen} - set(them)
    ground = walked(chart.land(sight.map_id)) - still
    if _free(route, them, ground):
        return None
    burning = set() if "fire" in sight.marks else set(chart.burning_squares(sight.map_id))
    shut = shut | still | burning
    after = {square: route[i + 1 :] for i, square in enumerate(route)}
    ahead, been = deque([(here, them, None, 0)]), {(here, them)}
    while ahead:
        at, them, first, taken = ahead.popleft()
        if at in after and _free(after[at], them, ground):
            return first
        if taken == turns:
            continue
        for dx, dy in BESIDE:
            to = at[0] + dx, at[1] + dy
            if to in shut or to in them or chart.takes_away(sight.map_id, *to) or not chart.open_to(sight.map_id, *to, sight.craft, sight.marks):
                continue
            then = to, _come(to, them, ground)
            if then not in been:
                been.add(then)
                ahead.append((*then, first or to, taken + 1))
    return None


def _free(route: Sequence[Square], them: Them, ground: Set[Square]) -> bool:
    """Whether the party can walk it, with each of them after it at every step."""
    for square in route:
        if square in them:
            return False
        them = _come(square, them, ground)
    return True


def _come(party: Square, them: Them, ground: Set[Square]) -> Them:
    """Where they are a turn later, one moving after the other."""
    now = list(them)
    for i, at in enumerate(them):
        to = step(at, party, (SIZE, SIZE), False, lambda x, y: (x, y) in ground and (x, y) not in now)
        if to and to != "attack":  # beside the party, he stays
            now[i] = to
    return tuple(now)


@lru_cache(maxsize=2)
def walked(land: tuple[str | None, ...]) -> frozenset[Square]:
    """The ground people walk on, as far as the map is known."""
    return frozenset((i % SIZE, i // SIZE) for i, name in enumerate(land) if terrain_ok(GUARD, name))
