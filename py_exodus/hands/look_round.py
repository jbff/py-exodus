"""Looking round (the stage 7 design, section 7). A square the party can
stand on, beside one not on the Chart, is a frontier square. The party
walks to the nearest; standing there it sees every square around it, so the
frontier always shrinks. The Chart is the record: what is kept here is only
a table of the Chart as it is, by ``Chart.land``.

A part of Sosaria (a region of the Book, its middle the spot) is looked
over until no square of it is unknown, or no frontier square beside one
of its unknown squares has a way: then it fails "no way".
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Set
from dataclasses import replace
from functools import lru_cache

from py_exodus.constants import SIZE, SOSARIA, Transport, sosaria_steps
from py_exodus.hands import sea
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import AROUND, Chart, Square, nexts
from py_exodus.hands.eyes import Sight
from py_exodus.hands.fire import foes
from py_exodus.hands.go import KEYS, in_the_way
from py_exodus.hands.order import Next, Order, Walk, enter
from py_exodus.hands.route import find
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot

#: The craft a region of each of the Book's two kinds is looked over in.
CRAFTS = {Book.UNSEEN: Transport.FOOT, Book.UNSEEN_SEA: Transport.SHIP}


def frontier(
    chart: Chart, map_id: int, craft: Transport, seen: Collection[Square] = (), marks: frozenset[str] = frozenset(),
    doors: bool = False,
) -> frozenset[Square]:  # fmt: skip
    """Every known square open to ``craft`` (with the ``marks``: a force
    field; with ``doors``, the keys to open one: a locked door), but one
    that takes the party elsewhere, with a square beside it neither on the
    Chart nor in ``seen`` (``Sight.seen``: a chest or an open moongate hides
    a square from the Chart, not from the eyes)."""
    edge = _edge(chart, map_id, Transport(craft), chart.land(map_id), frozenset(marks), doors)
    return frozenset(at for at, unknown in edge.items() if not unknown.issubset(seen))


@lru_cache(maxsize=4)
def _edge(
    chart: Chart, map_id: int, craft: Transport, land: tuple[str | None, ...], marks: frozenset[str], doors: bool
) -> dict[Square, frozenset[Square]]:
    """Each frontier square, with the squares beside it not known: worked
    out once for ``land``, the map as it is known."""
    edge, ground, near = {}, chart.open_squares(map_id, craft), nexts(chart.wraps(map_id), AROUND)
    hidden = {(i % SIZE, i // SIZE) for i, name in enumerate(land) if name is None}
    for i, name in enumerate(land):
        at = (i % SIZE, i // SIZE)
        if name is None or hidden.isdisjoint(near[at]):
            continue
        standing = at in ground or marks and chart.open_to(map_id, *at, craft, marks) or doors and chart.locked(map_id, *at)
        if standing and not chart.takes_away(map_id, *at):
            edge[at] = frozenset(n for n in near[at] if n in hidden)
    return edge


def _around(chart: Chart, map_id: int, at: Square) -> list[Square]:
    """The squares around ``at`` that are on the map."""
    near = (chart.on_map(map_id, at[0] + dx, at[1] + dy) for dx, dy in AROUND)
    return [(x, y) for x, y in near if 0 <= x < SIZE and 0 <= y < SIZE]


def region(spot: Spot, size: int) -> Callable[[Square], bool]:
    """Whether a square is in the part of Sosaria whose middle is ``spot``."""
    x0, y0 = spot.x // size * size, spot.y // size * size
    return lambda at: x0 <= at[0] < x0 + size and y0 <= at[1] < y0 + size


def seen_whole(chart: Chart, spot: Spot, size: int) -> bool:
    """No square of that part of Sosaria is unknown."""
    land, x0, y0 = chart.land(SOSARIA), spot.x // size * size, spot.y // size * size
    return bool(land) and all(land[y * SIZE + x] is not None for y in range(y0, y0 + size) for x in range(x0, x0 + size))


def of(squares: Set[Square], chart: Chart, map_id: int, within: Callable[[Square], bool]) -> frozenset[Square]:
    """Those of a frontier beside an unknown square ``within``: so a
    region's frontier may stand a step outside it."""
    return frozenset(
        at for at in squares if any(within(n) and chart.tile(map_id, *n) is None for n in _around(chart, map_id, at))
    )


def walk(sight: Sight, chart: Chart, squares: Set[Square], towards: Square | None = None, **terms: object) -> Walk | None:
    """The walk to one of the frontier ``squares``: the nearest by the way
    on foot, with its keys; with no such way to any, and aboard, all of them, for Go to
    find one by ship or gate: it chooses among them once, ashore and aboard. With ``towards``: the one nearest that square,
    of those on the land the party stands on if any is. Its trip is named
    after its goal, so each has a Go of its own. ``terms``: Walk's own
    (``off``, ``wary``, ``instead``). None: no square."""
    if not squares:
        return None
    here = (sight.x, sight.y)
    if towards is None:
        keys = sight.keys
        aboard = sight.craft == Transport.SHIP
        found = None if aboard else find(chart, sight.map_id, here, squares, craft=sight.craft, marks=sight.marks, keys=keys)
        goals = ((here, *found.squares)[-1],) if found else tuple(sorted(squares))
    else:
        on = sea.lands(chart, sight.map_id)
        mine = [at for at in squares if here in on and on.get(at) == on[here]]
        goals = (min(mine or squares, key=lambda at: (sosaria_steps(at, towards), chart.lots.rank(at))),)
    trip = f"look {goals[0][0]},{goals[0][1]}" if len(goals) == 1 else "look"
    return Walk(sight.map_id, goals, trip=trip, **terms)  # type: ignore[arg-type]


def way_out(order: Order, sight: Sight, chart: Chart) -> Walk | Failed:
    """The walk out of the map, off Sosaria. With no way out known
    (Ambrosia's, till its whirlpool is seen), or none known to it (the
    whirlpool in a water no ship or pirate is known of that it can get to):
    along that water for a pirate, as far as it is known, and else to look
    round, which may show more of it. All looked over, there is no way."""
    along = along_the_water(order, sight, chart, sea.way_outs_water(chart, sight.map_id), "shore")
    on = _in_turn(along, about(order, sight, chart))
    out = chart.ways_out(sight.map_id)
    return Walk(sight.map_id, out, instead=on) if out else on or Failed("no way")


def _standing(sight: Sight, chart: Chart) -> frozenset[Square]:
    """Whom a look round is kept off: everyone in sight; and one out of sight who
    stands (known.py: another may have gone, so the walk goes to see). One who
    follows the party and does not attack stands elsewhere by the time it gets
    to him: he is in the way only beside it, and then so is every
    square he is nearer to than it is, as no way leads past him. And not off
    those it may fight indoors (fire.foes): the monsters of the Castle of Death."""
    here = (sight.x, sight.y)
    off = in_the_way(sight) | {(f.x, f.y) for f in sight.figures if f.stands}
    if sight.place != "surface":
        off -= {(f.x, f.y) for f in foes(sight)}
    follow = {(f.x, f.y) for f in sight.figures if f.follows and not f.hostile}
    beside = {(x, y) for x, y in follow if (x - here[0], y - here[1]) in KEYS}
    off -= follow - beside
    for his in beside:
        ours, theirs = (chart._steps(sight.map_id, {at}) for at in (here, his))
        off |= {at for at, steps in theirs.items() if steps < ours.get(at, steps + 1)}
    return frozenset(off)


def _in_turn(first: Walk | None, then: Walk | None) -> Walk | None:
    """The first walk, and with no way there the other (which may have one of its own)."""
    return replace(first, instead=then) if first else then


def along_the_water(order: Order, sight: Sight, chart: Chart, water: Set[Square], trip: str) -> Walk | None:
    """To the shore of the ``water``, beside a square of it this order
    has not had in sight: so all along it, once. A pirate never leaves his
    water, but comes at the party: once he is seen, Go wins his ship. The
    order remembers the squares seen (``water``). None: no square."""
    if not water:
        return None
    seen = {tuple(at) for at in order.memory.get("water", ())} | water.intersection(sight.seen)
    order.memory["water"] = sorted(map(list, seen))
    standing = _standing(sight, chart)
    shore = chart.beside(sight.map_id, water - seen) - standing
    return Walk(sight.map_id, tuple(sorted(shore)), off=standing, trip=trip) if shore else None


def about(order: Order, sight: Sight, chart: Chart) -> Walk | None:
    """The walk to look round the whole map the party is on, off Sosaria: to
    any frontier square on its land and water, through doors while it has
    keys and fields with the Marks. Go takes the cheapest by its own price,
    and keeps to it while nothing new is known (a trip of its own for each
    state of the Chart): so a monster that never moves is not gone round
    one way and then the other, and each new sight gives a new headway.
    Whoever stands in the way (``_standing``: not an empty ship, which it
    goes aboard) is never stepped on: in a town, a castle or on
    Ambrosia the party fights nobody who does not attack it, nor waits for
    them (user, 2026-12-22), so what lies only past them is not looked at;
    but for the Castle of Death's monsters, whom it fights (Go).
    With no way to any, on Ambrosia (the one map off Sosaria of the place
    "surface", and the one with pirates: in towns and castles there is no
    more to do) it goes along the waters that lead on to one, for a pirate:
    his ship is the way. None: no square."""
    doors = bool(sight.keys)
    crafts = (Transport.FOOT, Transport.SHIP)
    standing = _standing(sight, chart)
    edge = frozenset().union(*(frontier(chart, sight.map_id, c, sight.seen, sight.marks, doors) for c in crafts))
    edge -= standing
    if not edge:
        return None
    look = Walk(sight.map_id, tuple(sorted(edge)), off=standing, trip=f"look {chart.changes}")
    if sight.place != "surface":
        return look
    return _in_turn(look, along_the_water(order, sight, chart, sea.waters_to(chart, sight.map_id, edge, doors), "shore on"))


def explore(order: Order, sight: Sight, chart: Chart) -> Next:
    """Looks over the region ``order.spot`` is the middle of, ``order.region``
    squares across, in the craft of its kind (``order.shop``): out to
    Sosaria first. Done once no square of it is unknown."""
    if way := enter(order, sight, chart, SOSARIA):
        return way
    if seen_whole(chart, order.spot, order.region):
        return Done()
    edge = frontier(chart, SOSARIA, CRAFTS[order.shop], sight.seen)
    return walk(sight, chart, of(edge, chart, SOSARIA, region(order.spot, order.region))) or Failed("no way")
