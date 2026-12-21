"""The party's ships: which it knows of, and whether it has one to go to."""
from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache

from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands.chart import BESIDE, SIZE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.quest.book import Book


def note(sight: Sight, book: Book) -> None:
    """The empty frigates in sight are known from now on, and one that is
    not where it was is known no more."""
    if sight.place == "surface":
        book.note_ships(sight.map_id, sight.seen.keys(), {(f.x, f.y) for f in sight.figures if f.name == "frigate"})


def ships(book: Book, map_id: int) -> frozenset[Square]:
    """The squares of the map where the party knows of an empty one."""
    return frozenset((s.x, s.y) for s in book.ships(map_id))


def has_ship(sight: Sight, chart: Chart, book: Book) -> bool:
    """The party is aboard, or knows of a ship it can walk to, without a key,
    and step onto. From a town or a dungeon the walk begins at its gate. The
    one answer, for the hands and the planner both; asked at every look."""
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
