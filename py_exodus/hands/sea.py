"""The party's ships: which it knows of, whether it has one to go to, and how
it wins one from a pirate where nothing else gets it over the water.

That is a door which opens by a fight, and only on a map for which the
notebook holds pirates: Ambrosia. There no ship waits and none comes along,
and none of its monsters is ever new. Sosaria's pirates are not kept: there
the hunt brings a ship. A pirate walks at the party as every monster does,
but never leaves its water: so it is gone up to where it is while it is
seen, and where it last was while it is not.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Set
from functools import lru_cache

from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands.chart import AROUND, BESIDE, SIZE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.route import CHANGES, DOOR, PIRATE, Route
from py_exodus.quest.book import Book


def note(sight: Sight, book: Book) -> None:
    """The empty frigates in sight are known from now on, and one that is
    not where it was is known no more. Back on Sosaria, the ships and the
    pirates of elsewhere are forgotten, as the game does."""
    if sight.place == "surface":
        book.note_ships(sight.map_id, sight.seen.keys(), _in_sight(sight, "frigate"))
        if sight.map_id == SOSARIA:
            book.leave_all_but(SOSARIA)


def note_pirates(sight: Sight, book: Book, chart: Chart, was: Sight | None = None) -> None:
    """The pirates in sight, off Sosaria, are known where they are now. One
    not in sight is struck out when something else in sight is in its water:
    itself, or the ship it left. Else only when it was in sight at ``was``,
    the look before, and is on none of the squares it could have got to since:
    it was sunk. That its square is empty says nothing else: it has moved, and
    may be stuck behind land, out of sight."""
    if sight.place != "surface" or sight.map_id == SOSARIA:
        return
    there, frigates = _in_sight(sight, "pirate"), _in_sight(sight, "frigate")
    before = was is not None and was.map_id == sight.map_id and sight.turn - was.turn <= 1
    seen = _in_sight(was, "pirate") if before else set()

    def sunk(at: Square) -> bool:
        near = (chart.on_map(sight.map_id, at[0] + dx, at[1] + dy) for dx, dy in AROUND)
        return at in seen and all(to in sight.seen for to in near if chart.open_to(sight.map_id, *to, Transport.SHIP))

    gone = {
        at for at in pirates(book, sight.map_id) - there
        if not (there | frigates).isdisjoint(chart.walks(sight.map_id, {at}, Transport.SHIP)) or sunk(at)
    }  # fmt: skip
    book.note_pirates(sight.map_id, gone, there)


def _in_sight(sight: Sight, name: str) -> set[Square]:
    return {(f.x, f.y) for f in sight.figures if f.name == name}


def ships(book: Book, map_id: int) -> frozenset[Square]:
    """The squares of the map where the party knows of an empty one."""
    return frozenset((s.x, s.y) for s in book.ships(map_id))


def pirates(book: Book, map_id: int) -> frozenset[Square]:
    """The squares of the map where the party knows of a pirate."""
    return frozenset((s.x, s.y) for s in book.pirates(map_id))


def by_pirate(
    chart: Chart, map_id: int, look: Callable[..., Route | None], start: Square, goals: Set[Square], *,
    ships: Set[Square], pirates: Set[Square], keys: int,
) -> Route | None:  # fmt: skip
    """The cheapest way there with a pirate's ship: to the shore, on foot at
    its end; the pirate's own square, where its frigate will lie; aboard, and
    on. ``look`` is gates.way's, with the craft it sets out in."""
    found = []
    for pirate in pirates:
        beyond = look(pirate, goals, frozenset(), ships, craft=Transport.SHIP)
        to = _to_shore(chart, map_id, look, start, pirate, ships) if beyond else None
        if to and to.steps // DOOR + beyond.steps // DOOR <= keys:
            squares = (*to.squares, pirate, CHANGES[Transport.FOOT], *beyond.squares)
            found.append(Route(squares, to.steps + PIRATE + 1 + beyond.steps))
    return min(found, key=lambda route: route.steps, default=None)


def _to_shore(
    chart: Chart, map_id: int, look: Callable[..., Route | None], start: Square, pirate: Square, ships: Set[Square]
) -> Route | None:
    """The way to the shore of the pirate's water, as near to it as the party
    can get. A party there already, with the pirate not beside it, goes to
    the next nearest: it never passes a turn, and the pirate comes on."""
    shore = _shore(chart, map_id, pirate)
    ways = (look(start, shore[far] - ({start} if far > 1 else set()), frozenset(), ships) for far in sorted(shore))
    return next(filter(None, ways), None)


def way_outs_water(chart: Chart, map_id: int) -> set[Square]:
    """The water the map's way out lies in (Ambrosia's whirlpool), as far as
    it is known; empty: it lies in none."""
    sides = {chart.on_map(map_id, x + dx, y + dy) for x, y in chart.exits(map_id) for dx, dy in BESIDE}
    return chart.walks(map_id, {at for at in sides if chart.open_to(map_id, *at, Transport.SHIP)}, Transport.SHIP)


def waters_to(chart: Chart, map_id: int, goals: frozenset[Square], doors: bool) -> frozenset[Square]:
    """The waters that lead to one of the ``goals``, or to the land it is
    part of, as far as is known; with ``doors`` (a key), those behind a
    locked door in them, and those of the land before a locked door, too."""
    return _waters_to(chart, map_id, goals, doors, chart.land(map_id))


@lru_cache(maxsize=4)
def _waters_to(
    chart: Chart, map_id: int, goals: frozenset[Square], doors: bool, land: tuple[str | None, ...]
) -> frozenset[Square]:
    """Worked out once for ``land``, the map as it is known."""

    def joined(squares: Iterable[Square], steps: Iterable[Square]) -> set[Square]:
        near = {chart.on_map(map_id, x + dx, y + dy) for x, y in squares for dx, dy in steps}
        return chart.walks(map_id, {at for at in near if chart.open_to(map_id, *at, Transport.SHIP)}, Transport.SHIP)

    def through(reached: set[Square], sides: list[set[Square]]) -> set[Square]:
        """And what lies on the other side of a door of theirs, and of the next."""
        while more := [side for side in sides if side & reached and not side <= reached]:
            reached = reached.union(*more)
        return reached

    known = ((i % SIZE, i // SIZE) for i, name in enumerate(land) if name and doors)
    locked = [at for at in known if chart.locked(map_id, *at)]
    # A door is opened from its west or its east (route.Ways).
    on = lands(chart, map_id)
    part = on | {at: at for at in locked}
    ashore = through(
        {part[at] for at in goals if at in part},
        [{part[near] for near in ((x - 1, y), (x, y), (x + 1, y)) if near in part} for x, y in locked],
    )
    water = joined(goals | {at for at, its in on.items() if its in ashore}, ((0, 0), *BESIDE))
    return frozenset(through(water, [joined({at}, ((-1, 0), (1, 0))) for at in locked]))


def beside(chart: Chart, map_id: int, water: Set[Square]) -> set[Square]:
    """The land beside those squares."""
    near = {chart.on_map(map_id, x + dx, y + dy) for x, y in water for dx, dy in BESIDE}
    return {at for at in near if chart.open_to(map_id, *at, Transport.FOOT)}


def _shore(chart: Chart, map_id: int, pirate: Square) -> dict[int, set[Square]]:
    """The land around the pirate's water, by how far it is from the pirate."""
    shore: dict[int, set[Square]] = {}
    for x, y in chart.beside(map_id, chart.walks(map_id, {pirate}, Transport.SHIP)):
        shore.setdefault(abs(x - pirate[0]) + abs(y - pirate[1]), set()).add((x, y))
    return shore


def has_ship(sight: Sight, chart: Chart, book: Book) -> bool:
    """The party is aboard, or knows of a ship it can walk to, without a key,
    and step onto. From a town or a dungeon the walk begins at its gate. For
    the planner (player/view.py); asked at every look."""
    if sight.craft != Transport.FOOT:
        return sight.craft == Transport.SHIP
    gates = chart.ways_in(sight.map_id)
    map_id, start = (SOSARIA, gates) if gates else (sight.map_id, ((sight.x, sight.y),))
    known = ships(book, map_id)
    if not known:
        return False
    on = lands(chart, map_id)

    def ashore(squares: Iterable[Square]) -> set[Square]:
        """The lands those squares are part of, or a step from."""
        around = {chart.on_map(map_id, x + dx, y + dy) for x, y in squares for dx, dy in ((0, 0), *BESIDE)}
        return {on[at] for at in around if at in on}

    return not known.isdisjoint(start) or not ashore(start).isdisjoint(ashore(known))


def lands(chart: Chart, map_id: int) -> dict[Square, Square]:
    """Each square that can be walked on, as far as is known, and one square
    that stands for all that can be walked to from it."""
    return _lands(chart, map_id, chart.land(map_id))


@lru_cache(maxsize=4)
def _lands(chart: Chart, map_id: int, land: tuple[str | None, ...]) -> dict[Square, Square]:
    """Worked out once for ``land``, the map as it is known."""
    on: dict[Square, Square] = {}
    for at in ((i % SIZE, i // SIZE) for i, name in enumerate(land) if name):
        if at not in on and chart.open_to(map_id, *at, Transport.FOOT):
            on |= dict.fromkeys(chart.walks(map_id, {at}), at)
    return on
