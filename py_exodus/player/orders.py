"""An errand of the planner as an order for the hands, and the ways the hands
can't carry out yet."""

from __future__ import annotations

from dataclasses import replace

from py_exodus.hands.order import Order
from py_exodus.quest.book import Book
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import Tree, Way

#: What the hands can't do yet, by ``does``: later stages build each. Ways
#: that do these are closed to the planner.
CLOSED = frozenset({
    "raid", "search_dungeon", "touch", "drink",  # dungeons
    "capture", "dig", "ambrosia",  # ships and moongates
    "set_out", "enter_castle", "dawn_wizard",  # the end of the game
    "talk", "pub_line", "oracle_line", "pray", "explore",  # finding out
    "leave", "wait", "fight",  # the signals' ways
})  # fmt: skip
# Nothing sets the signals shut_in and dark in a real game yet (player/view.py):
# their ways are closed, and dungeons are not built.
#: A way's ``near`` that no place is near enough for: the way is closed.
NOWHERE = -1


def order_for(errand: Errand, way: Way, tree: Tree, book: Book) -> Order:
    """The errand's need and bar; the kind of place the way is done at names
    the shop, and the book's places of that kind go with it. A town's spot is
    a square of Sosaria at its gate, where the hunt's ground begins. The
    tree's starving line, the need's spare and the way's stock go with
    every order."""
    need = tree.needs.get(errand.need)
    spare = need.spare if need else 0
    return Order(way.does, errand.need, errand.spot, errand.amount, way.spot or "", starving=tree.starving,
                 spare=spare, stock=way.stock or 0,
                 places=book.spots(way.spot) if way.spot else ())


def opened(tree: Tree) -> Tree:
    """The tree with every way the hands can't do yet closed: no place is
    near enough for it."""
    ways = {i: replace(w, near=NOWHERE) if w.does in CLOSED else w for i, w in tree.ways.items()}
    return replace(tree, ways=ways)
