"""The round of a town: the squares to stand on, in their order, that between
them bring all there is to see of it in sight, on the shortest walk that ends
by the way out. The party knows a town's streets as it comes in (the hands'
design, 3.1), so it can lay out the whole of its walk; what it does not know
is who is where. It goes in at the gate first, for what is ``inside``; what
is left is for a round after that (the user, 2026-12-24).

Squares are bits here, row after row: so a step in every direction at once is
four shifts, and what is in sight from a square is one number.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from functools import lru_cache
from heapq import heapify, heappop, heapreplace
from typing import Any

from py_exodus.hands.chart import BESIDE, SIZE, Chart, Square
from py_exodus.hands.eyes import REACH
from py_exodus.world.field_of_view import SIGHT_BLOCKERS, sight_mask

_WEST = sum(1 << y * SIZE for y in range(SIZE))  # column 0
_EAST = _WEST << SIZE - 1
_COUNTRY = frozenset(("grass", "brush", "water"))  # open country, with nothing built on it
_FAR = SIZE * SIZE  # steps to where there is no way


def inside(chart: Chart, map_id: int) -> frozenset[Square]:
    """What the gate leads to: all that is built, as the streets, the houses
    and the halls are, and the open country that walls, trees or mountains
    hide from the edge of the map on all four sides. The rest is the country
    round the place, and the woods."""
    return _inside(chart.land(map_id))


def showing(chart: Chart, map_id: int, stops: Iterable[Square], squares: Collection[Square]) -> set[Square]:
    """The ``stops`` on which something of the ``squares`` comes in sight."""
    views, wanted = _views(chart.land(map_id)), _bits(squares)
    return {at for at in stops if views[at] & wanted}


def plan(chart: Chart, map_id: int, here: Square, street: Collection[Square], squares: Collection[Square], seen: Collection[Square], taken: Collection[Square]) -> list[Square]:  # fmt: skip
    """The round from ``here`` over the ``street`` for the ``squares``: one
    of them that has been ``seen`` is stood on, any other only has to come in
    sight, from where nobody stands (``taken``) and a step does not lead out.
    Those with no way to them are left out. What is as good as each other falls by the chart's lots."""
    ground = _bits(street) | _bit(here)
    steps = _steps(ground, here, ground)
    stand = [at for at in sorted(squares) if at in seen and at in steps]
    free = {at: n for at, n in steps.items() if at not in taken and not chart.takes_away(map_id, *at)}
    views, unseen = _views(chart.land(map_id)), _bits(set(squares).difference(seen))
    stops = chart.lots.mixed([*stand, *_lookouts(views, unseen, stand, free, chart.lots.rank)])
    if not stops:
        return []
    outs = [at for at in street if any(chart.takes_away(map_id, at[0] + dx, at[1] + dy) for dx, dy in BESIDE)]
    points = [here, *stops]
    ends = _bits(points) | _bits(outs)
    apart = []
    for point in points:
        to = _steps(ground, point, ends)
        apart.append([to.get(other, _FAR) for other in points] + [min((to.get(out, _FAR) for out in outs), default=0)])
    return [stops[i - 1] for i in _shortest(apart)]


@lru_cache(maxsize=4)
def _inside(land: tuple[str | None, ...]) -> frozenset[Square]:
    lines = [[(x, y) for x in range(SIZE)] for y in range(SIZE)]
    ways = [way for line in (*lines, *map(list, zip(*lines))) for way in (line, line[::-1])]
    hidden = dict.fromkeys((at for line in lines for at in line), 0)
    for way in ways:
        behind = False
        for x, y in way:
            hidden[x, y] += behind
            behind = behind or land[y * SIZE + x] in SIGHT_BLOCKERS
    names = ((at, land[at[1] * SIZE + at[0]]) for at in hidden)
    return frozenset(at for at, name in names if name and name not in SIGHT_BLOCKERS and (name not in _COUNTRY or hidden[at] == 4))


def _bit(at: Square) -> int:
    return 1 << at[1] * SIZE + at[0]


def _bits(squares: Iterable[Square]) -> int:
    bits = 0
    for at in squares:
        bits |= _bit(at)
    return bits


def _steps(ground: int, start: Square, ends: int) -> dict[Square, int]:
    """By each of the ``ends`` with a way over the ``ground`` from ``start``, the steps to it."""
    edge, n = _bit(start), 0
    left, steps = ground & ~edge, {start: 0}
    while edge:
        n += 1
        edge = ((edge & ~_EAST) << 1 | (edge & ~_WEST) >> 1 | edge << SIZE | edge >> SIZE) & left
        left &= ~edge
        rest = edge & ends
        while rest:
            i = rest.bit_length() - 1
            steps[i % SIZE, i // SIZE] = n
            rest ^= 1 << i
    return steps


class _Views(dict[Square, int]):
    """What is in sight on each square of the map as it is known, worked out
    when first asked for: with people about it is never less. A square not
    known hides what is behind it."""

    def __init__(self, land: tuple[str | None, ...]) -> None:
        super().__init__()
        self._hides = _hiding(land)

    def __missing__(self, at: Square) -> int:
        self[at] = bits = _in_sight(self._hides, at)
        return bits


_views = lru_cache(maxsize=4)(_Views)


def _hiding(land: tuple[str | None, ...]) -> tuple[int, ...]:
    """Row by row, with a margin as wide as the view on every side, the squares that hide what is behind them."""
    rows = [0] * (SIZE + 2 * REACH)
    for i, name in enumerate(land):
        if name is None or name in SIGHT_BLOCKERS:
            rows[i // SIZE + REACH] |= 1 << i % SIZE + REACH
    return tuple(rows)


_ROW = (1 << 2 * REACH + 1) - 1  # the squares of a row of the view


def _in_sight(hides: tuple[int, ...], at: Square) -> int:
    x, y = at
    bits = 0
    for dy, row in enumerate(_shown(tuple(hides[y + dy] >> x & _ROW for dy in range(2 * REACH + 1))), y - REACH):
        if 0 <= dy < SIZE:
            bits |= (row << x >> REACH & (1 << SIZE) - 1) << dy * SIZE
    return bits


@lru_cache(maxsize=8192)
def _shown(hiding: tuple[int, ...]) -> tuple[int, ...]:
    """Row by row, what of the view is not hidden, by what in it hides."""
    across = range(2 * REACH + 1)
    hidden = sight_mask([bool(row >> i & 1) for row in hiding for i in across], REACH)
    return tuple(sum(1 << i for i in across if not hidden[j * len(across) + i]) for j in across)


def _lookouts(
    views: _Views, unseen: int, stand: Iterable[Square], steps: dict[Square, int], rank: Callable[[Square], Any]
) -> list[Square]:
    """Squares that between them show the ``unseen``, with those the party
    is to ``stand`` on anyway: each the one that shows the most of the rest,
    then the nearest, then the first by ``rank``."""
    for at in stand:
        unseen &= ~views[at]
    if not unseen:
        return []
    found = []
    heap = [(-new, n, rank(at), at) for at, n in steps.items() if (new := (views[at] & unseen).bit_count())]
    heapify(heap)
    while unseen and heap:
        most, n, place, at = heap[0]
        new = (views[at] & unseen).bit_count()
        if not new:
            heappop(heap)
        elif new < -most:  # it showed more before
            heapreplace(heap, (-new, n, place, at))
        else:
            heappop(heap)
            found.append(at)
            unseen &= ~views[at]
    return found


def _shortest(apart: list[list[int]]) -> list[int]:
    """The order to go to the points 1 and on in, from point 0: the steps
    between them are ``apart``, and last in each row those to the way out.
    First always to the nearest; then as long as it gets shorter by it, a
    part of the round is walked the other way about, or at another time. But
    the nearest of all stays the first: the party goes in where the way leads."""
    n = len(apart)
    apart = [*apart, [row[n] for row in apart] + [0]]
    order, rest = [0], set(range(1, n))
    while rest:
        order.append(min(rest, key=lambda i: (apart[order[-1]][i], i)))
        rest.remove(order[-1])
    order.append(n)
    shorter = True
    while shorter:
        shorter = _turn(order, apart) or _shift(order, apart)
    return order[1:-1]


def _turn(order: list[int], apart: list[list[int]]) -> bool:
    turned = False
    for i in range(2, len(order) - 2):
        before, first = apart[order[i - 1]], apart[order[i]]
        for j in range(i + 1, len(order) - 1):
            last, after = order[j], order[j + 1]
            if before[last] + first[after] < before[order[i]] + apart[last][after]:
                order[i : j + 1] = order[i : j + 1][::-1]
                first = apart[order[i]]
                turned = True
    return turned


def _shift(order: list[int], apart: list[list[int]]) -> bool:
    for size in (1, 2, 3):
        for i in range(2, len(order) - size):
            before, part, after = order[i - 1], order[i : i + size], order[i + size]
            first, last = apart[part[0]], apart[part[-1]]
            saved = first[before] + last[after] - apart[before][after]
            if not saved:
                continue
            rest = order[:i] + order[i + size :]
            for j, (a, b) in enumerate(zip(rest[1:], rest[2:]), 2):
                least = saved + apart[a][b]
                if first[a] + last[b] < least or last[a] + first[b] < least:
                    order[:] = rest[:j] + (part if first[a] + last[b] < least else part[::-1]) + rest[j:]
                    return True
    return False
