"""The moongates: a way over the land that takes one, and when the party may
stand on its site. Pure: it remembers nothing and presses nothing.

What the moons say. The two moons on the panel fix the phase (world/moons).
They do not show how many turns of it have gone, so after the next turn it
is this phase or the one that follows. The party stands on a site only while
neither of the two would carry it anywhere but where it is going
(``may_stand``), and beside it else. So a gate is waited for on its site,
and a party that finds the site's gate open on a wrong moon waits beside it
until that has passed. A gate that is neither the first nor the last of its
site's in a round of the moons can't be told from its neighbours in time,
and is no way (``carried``).

The way takes one gate, on foot or on a horse, by land to it and by land
from where it leads. It is a route with that square after the site's.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence, Set
from itertools import pairwise
from types import MappingProxyType

from py_exodus.constants import SOSARIA, Transport, sosaria_offset
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.route import Route, Step, Ways
from py_exodus.hands.sea import lands
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot
from py_exodus.world import moons

Sites = Mapping[int, Square]  # by the number of the moon's phase
Hop = tuple[Square, Square]  # a gate's site, and where it leads
#: By where they start, the squares never to step on, and the ships (None: none is boarded).
Begun = dict[tuple[Square, Set[Square], Set[Square] | None], Ways]


def note(sight: Sight, book: Book, was: Sight | None = None) -> None:
    """A gate that stands open in sight is known from now on, with its
    number: Trammel's. And a party carried off by a gate since ``was``, the
    look before, stands on the site of the number Felucca shows. That the
    moons link the sites so, the party knows from the start (user,
    2026-12-21): of any two sites it knows, it knows the way between."""
    if sight.place != "surface" or sight.map_id != SOSARIA:
        return
    trammel, felucca = sight.moons
    for at in (at for at, name in sight.seen.items() if name == "moongate"):
        book.add_gate(trammel, Spot(SOSARIA, *at), sight.turn)
    if was is not None and (was.place, was.map_id) == ("surface", SOSARIA) and sight.turn - was.turn <= 1:
        gone = max(map(abs, sosaria_offset((was.x, was.y), (sight.x, sight.y))))
        if gone > 1 and sight.craft != Transport.SHIP:  # but for the yell past the serpent, aboard, nothing else does
            book.add_gate(felucca, Spot(SOSARIA, sight.x, sight.y), sight.turn)


def sites(book: Book, map_id: int) -> Sites:
    """The sites the party knows of: Sosaria's, by number."""
    return {n: (spot.x, spot.y) for n, spot in book.gates().items()} if map_id == SOSARIA else {}


def may_stand(table: Sites, hop: Hop, phase: int) -> bool:
    """Whether a party that is on the site when the next turn ends goes
    nowhere but where it wants to, by the ``phase`` the moons show. A site
    not known is somewhere else."""
    for trammel, felucca in (moons.phases(p % moons.PHASES) for p in (phase, phase + 1)):
        if table.get(trammel) == hop[0] and trammel != felucca and table.get(felucca) != hop[1]:
            return False
    return True


def carried(table: Sites, hop: Hop, phase: int, walk: int) -> int | None:
    """The turn, counted from now, on which the gate carries a party that has
    ``walk`` turns to its site: the latest, over the counts the moons don't
    show. None: it never may stand there when the gate opens."""
    turns = [_carried(table, hop, phase, count, walk) for count in range(moons.TURNS_PER_PHASE)]
    return None if None in turns else max(turns)


def _carried(table: Sites, hop: Hop, phase: int, count: int, walk: int) -> int | None:
    first = max(walk, 1)
    for turn in range(first, first + moons.CYCLE):
        shown, then = (moons.phase_after(phase, count, t) for t in (turn - 1, turn))
        if may_stand(table, hop, shown) and moons.gate(table, then) == hop:
            return turn
    return None


def way(
    chart: Chart, look: Callable[..., Route | None], start: Square, goals: Set[Square], *, aboard: bool,
    ships: Set[Square], table: Sites, phase: int,
) -> Route | None:  # fmt: skip
    """The way there: by land if there is any; else, and from aboard, the
    cheapest by ship or by gate, a turn of waiting for the gate counted as a
    step. ``look(start, goals, off, ships)`` finds the cheapest without a
    gate, never on ``off``; with no ``ships`` (None), in the craft it is in."""
    if aboard:
        return look(start, goals, frozenset(), ships)
    by_land = look(start, goals, frozenset(), None)
    if by_land:
        return by_land
    by_sea = look(start, goals, frozenset(), ships) if ships else None
    found = [by_sea, *(_by(hop, look, start, goals, table, phase) for hop in _hops(chart, table, start, goals))]
    return min(filter(None, found), key=lambda route: route.steps, default=None)


def way_over(
    sight: Sight, chart: Chart, start: Square, goals: Set[Square], fire: frozenset[Square] = frozenset(),
    ships: Set[Square] = frozenset(), sites: Sites = MappingProxyType({}), begun: Begun | None = None,
) -> Route | None:  # fmt: skip
    """The way over Sosaria from ``start`` to one of ``goals``, as the hands
    would go (``way``): by land if there is any way by land, else with one
    of ``ships`` or by a gate of ``sites``. ``fire``: ``under_fire(sight,
    chart)``, worked out once for all the walks from where the party stands;
    ``begun``: the ways looked for on those walks, for the next to go on with."""
    ships, begun = frozenset(ships), {} if begun is None else begun

    def look(start: Square, goals: Set[Square], off: Set[Square], ships: Set[Square] | None) -> Route | None:
        if ships is None and start in on and on[start] not in map(on.get, goals):
            return None  # known without walking all over that land
        if (start, off, ships) not in begun:
            terms = {"craft": sight.craft, "blocked": off, "fire": fire, "ships": ships, "marks": sight.marks}
            begun[start, off, ships] = Ways(chart, SOSARIA, start, **terms)
        return begun[start, off, ships].to(goals)

    on = lands(chart, SOSARIA)
    aboard, phase = sight.craft == Transport.SHIP, moons.celestial(*sight.moons)
    return way(chart, look, start, goals, aboard=aboard, ships=ships, table=sites, phase=phase)


def _by(
    hop: Hop, look: Callable[..., Route | None], start: Square, goals: Set[Square], table: Sites, phase: int
) -> Route | None:
    """The cheapest way by that gate. No other site is walked over on the way
    to it: a gate might open there."""
    site, there = hop
    beyond = look(there, goals, frozenset(), None)
    to = look(start, {site}, frozenset(table.values()) - {site}, None) if beyond else None
    turn = carried(table, hop, phase, len(to.squares)) if to else None
    if turn is None:
        return None
    return Route((*to.squares, there, *beyond.squares), to.steps + turn - len(to.squares) + beyond.steps)


def _hops(chart: Chart, table: Sites, start: Square, goals: Set[Square]) -> list[Hop]:
    """The gates of a round of the moons from the land ``start`` is on to
    one with a goal: no way is looked for by the others."""
    if not table:
        return []
    on = lands(chart, SOSARIA)
    ends = {on[at] for at in goals if at in on}
    hops = {gate for p in range(moons.PHASES) if (gate := moons.gate(table, p))}
    return sorted((a, b) for a, b in hops if start in on and on.get(a) == on[start] and on.get(b) in ends)


def taken(table: Sites, squares: Sequence[Step]) -> Hop | None:
    """The gate a way takes, with the square it starts from; None: it takes
    none. No two sites are a step apart."""
    known = set(table.values())
    return next(((a, b) for a, b in pairwise(squares) if a in known and b in known), None)


def wait(table: Sites, squares: Sequence[Step], phase: int) -> int:
    """The turns such a way takes beyond one for each square: those it waits."""
    hop = taken(table, squares)
    if hop is None:
        return 0
    walk = squares.index(hop[0])
    return carried(table, hop, phase, walk) - walk - 1


def early(table: Sites, squares: Sequence[Step], phase: int, more: int = 0) -> bool:
    """Whether the gate of such a way is not due yet: a party with ``more``
    steps to go than it has would catch the same gate if it set out as the
    next phase of the moons shows. False too for a way with no gate."""
    hop = taken(table, squares)
    if hop is None:
        return False
    walk = squares.index(hop[0]) + more
    now, then = (carried(table, hop, p % moons.PHASES, walk) for p in (phase, phase + 1))
    return None not in (now, then) and then < now
