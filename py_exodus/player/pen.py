"""The pen: it alone writes the Book, after every look, from the picture, the
map in the head and two notes a job may leave in its order's memory.

What it writes (the stage 7 design, section 4):

- every line the log shows, read against the clue table: a new fact is kept
  with its line, where the party stood and the turn;
- on Sosaria, the places in sight, each with its open kinds: a town (and
  ``untalked``), a dungeon (``unexplored``, ``undelved``), a castle; the
  squares beside the silver snake; a moongate's site whose gates lead to a
  number whose site is not known (``unstepped``); once "dig on isles" is
  heard and a dig site is still to find, each square of a land seen whole
  that holds no place (``isle``);
- in a town of the Book, its shops that can be walked to, and Lord British
  once he has been talked to (and ``unasked``);
- in such a town, by their number there: who has been talked to, and who
  has come at the party to fight; and when all who stand round the Circle
  of Light have said so (``in_circle``), its middle (``circle``);
- at a pub or an oracle, the line heard, by its price;
- on Ambrosia, a shrine not yet known which;
- below ground, a rod whose Mark is known, a fountain whose kind is, and
  the Time Lord;
- from a fact: Dawn's square from the jester's line and the castle's; and
  the places the party was ``told`` to go to: the castle for its jester, a
  dungeon for the Time Lord or a Mark, till what it seeks there is known.

It crosses off what has no more to tell: a part of Sosaria known whole, a
site whose gates all lead to known sites, Lord British once the Mark of
Kings is known, the circle once its word is, and what a job says has no
more (``no_more``). It crosses off only what the Book holds, and adds
nothing the Book has: a walkthrough's Book never changes by it.
"""

from __future__ import annotations

import re

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SIZE, SOSARIA, Transport
from py_exodus.entities.upkeep import LINE_SELLERS, lines_sold
from py_exodus.hands import gates, look_round, sea, sea_jobs, shops, talk_jobs
from py_exodus.hands.chart import BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.order import Order
from py_exodus.quest import clues, fill
from py_exodus.quest.book import SPOT_KINDS, TOLD, TOWN, UNSEEN, UNSEEN_SEA, UNSTEPPED, Book
from py_exodus.quest.tree import Tree
from py_exodus.quest.view import AMBROSIA, Spot
from py_exodus.world.map import DungeonTile

#: The places' tiles on Sosaria, by the kind of spot each is.
_PLACES = {"towne": TOWN, "dungeon": "dungeon"}
CASTLE_TILE = "castle"
#: What a new spot of a kind has yet to tell.
_OPEN = {TOWN: ("untalked",), "dungeon": ("unexplored", "undelved")}
#: The square beside Lord British his spot is on, the first that is open (quest/fill).
_BESIDE_LB = ((0, 1), (0, -1), (1, 0), (-1, 0))
#: How many stand round the Circle of Light, the middle of whom is its square.
_CIRCLE = 4
_SHRINES = tuple(k for k in SPOT_KINDS if k.startswith("shrine:"))
_DIGS = tuple(k for k in SPOT_KINDS if k.startswith("dig:"))
#: Dawn from the castle, as the jester's line says it: read from the line.
_DAWN_LINE = next(frag for frag, facts in clues.CLUES if "dawn_where" in facts)
_WEST, _SOUTH = map(int, re.search(r"WEST-(\d+), SOUTH-(\d+)", _DAWN_LINE).groups())
_ISLE_PLACES = (*_PLACES, CASTLE_TILE)


class Pen:
    def __init__(self, book: Book, chart: Chart, tree: Tree) -> None:
        self._book, self._chart, self._tree = book, chart, tree
        self._mapped: tuple = ()  # the map, the chart's and the Book's changes at the last writing of a map
        self._below = -1  # the levels' changes at the last writing from them
        self._sent = -1  # the Book's changes before the last writing of where the clues send the party

    def answered(self, sight: Sight, asked: Order) -> None:
        """What is said in answer to ``asked``, whose key was the last: before
        its job goes on, whose notes are then of the next one it talks to."""
        if asked.does == "talk" and (at := talk_jobs.in_the_circle(asked, sight)):
            self._book.add("in_circle", Spot(sight.map_id, *at), sight.turn)
            self._circle(sight.map_id, sight.turn)
        for price, line in lines_sold(asked.shop).items() if asked.shop in LINE_SELLERS else ():
            if talk_jobs.said(sight, " ".join(line.split()).upper()):
                self._book.note_line(asked.shop, price)

    def write(self, sight: Sight, order: Order | None = None) -> None:
        """What is new in this look, and in the order's notes."""
        here = Spot(sight.map_id, sight.x, sight.y, sight.level)
        self._hear(sight, here)
        if order is not None:
            self._notes(order, sight.turn)
        if sight.foe is not None and self._in_a_town(sight.map_id):
            self._book.note_foe(sight.map_id, sight.foe)
        if self._chart.levels.changes != self._below:
            self._below = self._chart.levels.changes
            self._found(sight.turn)
        if sight.over or sight.place not in ("surface", "town"):
            return
        if sight.map_id == SOSARIA:
            self._sosaria(sight)
        elif sight.map_id == AMBROSIA:
            self._ambrosia(sight)
        elif self._in_a_town(sight.map_id):
            self._town(sight)
        self._dawn(sight.turn)
        self._told(sight.turn)

    # --- what is heard ----------------------------------------------------------

    def _hear(self, sight: Sight, here: Spot) -> None:
        for frag, facts in clues.read(" ".join(sight.said)):
            for fact in facts:
                if self._book.learn(fact, frag, here, sight.turn):
                    self._heard(fact)

    def _heard(self, fact: str) -> None:
        """A new fact that ends something: the Mark of Kings is what Lord
        British has to tell, the word what is heard in the circle."""
        if fact == "mark_kings":
            self._cross_off_all("unasked")
        if fact == "evocare":
            self._cross_off_all("circle")

    def _dawn(self, turn: int) -> None:
        """Dawn's square, west and south of the castle by the jester's line."""
        castle = self._castle_town()
        if self._book.knows("dawn_where") and castle:
            self._book.add("dawn", Spot(SOSARIA, (castle.x - _WEST) % SIZE, (castle.y + _SOUTH) % SIZE), turn)

    def _told(self, turn: int) -> None:
        """Where the clues send the party (clues.SENDS), of the places it has
        seen, and so knows by name; no more once what it is to find out about
        there is known, wherever that was. All of it is in the Book: with
        nothing new there, there is nothing to write."""
        book = self._book
        if book.changes == self._sent:
            return
        self._sent = book.changes
        for facts, name, kind in clues.SENDS:
            if not book.knows(*facts):
                continue
            known = book.spots(kind) or book.crossed(kind)
            for at in book.spots(TOLD) if known else (*book.spots(TOWN), *book.spots("dungeon")):
                if self._chart.leads_to(at.x, at.y) == MAP_NAME_TO_ID[name]:
                    book.cross_off(TOLD, at) if known else book.add(TOLD, at, turn)

    # --- a job's notes -----------------------------------------------------------

    def _notes(self, order: Order, turn: int) -> None:
        if order.does in ("talk", "visit_dawn") and (heard := talk_jobs.heard(order)):
            self._book.note_heard(self._chart.leads_to(order.spot.x, order.spot.y), heard)
        if order.memory.get("no_more") and order.shop:
            if order.shop in LINE_SELLERS:
                self._cross_off_all(order.shop)
            elif order.spot in self._book.spots(order.shop):
                self._book.cross_off(order.shop, order.spot)
        for kind, map_id, x, y, z in order.memory.get("found", ()):
            self._book.add(kind, Spot(map_id, x, y, z), turn)
            if kind in _SHRINES and Spot(map_id, x, y, z) in self._book.spots("shrine"):
                self._book.cross_off("shrine", Spot(map_id, x, y, z))  # it is known which

    def _circle(self, map_id: int, turn: int) -> None:
        """The middle of those who stand round the circle, once all are found."""
        around = [s for s in self._book.spots("in_circle") if s.map_id == map_id]
        if len(around) == _CIRCLE:
            middle = (sum(at) // _CIRCLE for at in ([s.x for s in around], [s.y for s in around]))
            self._book.add("circle", Spot(map_id, *middle), turn)

    # --- places ---------------------------------------------------------------

    def _sosaria(self, sight: Sight) -> None:
        for (x, y), name in sight.seen.items():
            spot = Spot(SOSARIA, x, y)
            if name in _PLACES:
                self._place(_PLACES[name], spot, sight.turn)
            elif name == CASTLE_TILE:
                self._place(self._castle_kind(spot), spot, sight.turn)
        if self._dug_out(sight):
            self._cross_off_all("isle")
        if not self._new_on_map(SOSARIA):
            return
        for x, y in self._chart.yells(SOSARIA):
            self._book.add("serpent", Spot(SOSARIA, x, y), sight.turn)
        self._sites(sight.turn)
        self._isles(sight)
        for spot in (*self._book.spots(UNSEEN), *self._book.spots(UNSEEN_SEA)):
            if self._seen_whole(spot):
                for kind in (UNSEEN, UNSEEN_SEA):
                    if spot in self._book.spots(kind):
                        self._book.cross_off(kind, spot)

    def _place(self, kind: str, spot: Spot, turn: int) -> None:
        if self._book.add(kind, spot, turn):
            for still in _OPEN.get(kind, ()):
                self._book.add(still, spot, turn)

    def _castle_kind(self, spot: Spot) -> str:
        """Lord British's castle and the Castle of Death have one tile: the
        first castle written is his, a town; any other is the Castle of Death
        (the user may rule otherwise: Open for the user, 2)."""
        if spot in self._book.spots(TOWN):
            return TOWN
        return TOWN if self._castle_town() is None else "castle"

    def _castle_town(self) -> Spot | None:
        """The Book's town on a castle's tile: Lord British's."""
        return next((s for s in self._book.spots(TOWN) if self._chart.tile(SOSARIA, s.x, s.y) == CASTLE_TILE), None)

    def _seen_whole(self, spot: Spot) -> bool:
        """The part of Sosaria the spot is the middle of is crossed off only
        when every square of it is known (the user may rule otherwise: Open
        for the user, 3)."""
        return look_round.seen_whole(self._chart, spot, self._tree.region)

    def _sites(self, turn: int) -> None:
        """A site with a gate to a number whose site is not known."""
        known = self._book.gates()
        for site, spot in known.items():
            if not known.keys() >= set(gates.web()[site]):
                self._book.add(UNSTEPPED, spot, turn)
            elif spot in self._book.spots(UNSTEPPED):
                self._book.cross_off(UNSTEPPED, spot)

    def _dug_out(self, sight: Sight) -> bool:
        """Digging on the isles has no more to tell: both dig sites are
        known, or everybody has both Exotics."""
        book, everybody = self._book, sight.members
        return all(book.spots(k) or book.crossed(k) for k in _DIGS) or bool(everybody) and not any(map(sea_jobs.lacks, everybody))

    def _isles(self, sight: Sight) -> None:
        """Once "dig on isles" is heard, and while it has something to tell:
        each square of a land seen whole that holds no place."""
        book = self._book
        if not book.knows("dig_isles") or self._dug_out(sight):
            return
        groups: dict[Square, list[Square]] = {}
        for at, one in sea.lands(self._chart, SOSARIA).items():
            groups.setdefault(one, []).append(at)
        sites = {(s.x, s.y) for s in book.gates().values()}
        for squares in groups.values():
            near = {self._chart.on_map(SOSARIA, x + dx, y + dy) for x, y in squares for dx, dy in ((0, 0), *BESIDE)}
            if any(self._chart.tile(SOSARIA, *at) is None for at in near):
                continue  # not seen whole
            if sites & near or any(self._chart.tile(SOSARIA, *at) in _ISLE_PLACES for at in near):
                continue
            for x, y in sorted(squares, key=lambda at: (at[1], at[0])):
                book.add("isle", Spot(SOSARIA, x, y), sight.turn)

    def _ambrosia(self, sight: Sight) -> None:
        for (x, y), name in sight.seen.items():
            spot = Spot(AMBROSIA, x, y)
            if name == "shrine" and not any(spot in (*self._book.spots(k), *self._book.crossed(k)) for k in _SHRINES):
                self._book.add("shrine", spot, sight.turn)

    def _in_a_town(self, map_id: int) -> bool:
        """The map is entered from a town of the Book (so never Dawn, nor the
        Castle of Death)."""
        return any(self._chart.leads_to(s.x, s.y) == map_id for s in self._book.spots(TOWN))

    def _town(self, sight: Sight) -> None:
        map_id = sight.map_id
        if self._new_on_map(map_id):
            for vendor, stand in self._chart.shops(map_id).items():
                kind = shops.KINDS.get(vendor)
                if kind and not (kind in LINE_SELLERS and self._book.crossed(kind)):
                    self._book.add(kind, Spot(map_id, *stand), sight.turn)
        for lb in (f for f in sight.figures if f.lord_british and f.who in self._book.heard_in(map_id)):  # greeted: "EXPERIENCE MORE!"
            beside = (Spot(map_id, lb.x + dx, lb.y + dy) for dx, dy in _BESIDE_LB)
            spot = next((s for s in beside if self._chart.open_to(map_id, s.x, s.y, Transport.FOOT)), None)
            if spot and self._book.add("lord_british", spot, sight.turn) and not self._book.knows("mark_kings"):
                self._book.add("unasked", spot, sight.turn)

    def _found(self, turn: int) -> None:
        """Below ground: what the levels know of what there is to find."""
        for (map_id, z, x, y), tile in self._chart.levels.found():
            kind = "time_lord" if tile == DungeonTile.TIME_LORD else fill.BY_TILE[tile]
            self._book.add(kind, Spot(map_id, x, y, z), turn)

    # --- small things ----------------------------------------------------------

    def _new_on_map(self, map_id: int) -> bool:
        """Whether the map, or the Book, has changed since the last writing of a map."""
        now = (map_id, self._chart.changes, self._book.changes)
        if now == self._mapped:
            return False
        self._mapped = now
        return True

    def _cross_off_all(self, kind: str) -> None:
        for spot in self._book.spots(kind):
            self._book.cross_off(kind, spot)
