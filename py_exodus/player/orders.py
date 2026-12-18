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
    "move_on", "leave", "wait", "fight",  # the signals' ways
})  # fmt: skip


def order_for(errand: Errand, way: Way, tree: Tree, book: Book, waiting: list[Errand] = ()) -> Order:
    """The errand's need and bar; the kind of place the way is done at names
    the shop, and the book's places of that kind go with it. A town's spot is
    a square of Sosaria at its gate, where the hunt's ground begins. A way
    done "toward" has the place of the nearest of the ``waiting`` errands
    that has one. The
    tree's starving and near-death lines, the need's spare and the way's
    stock go with every order."""
    need = tree.needs.get(errand.need)
    spare = need.spare if need else 0
    spot = next((e.spot for e in reversed(waiting) if e.spot), None) if way.toward else errand.spot
    return Order(way.does, errand.need, spot, errand.amount, way.spot or "", starving=tree.starving,
                 spare=spare, near_death=tree.near_death, stock=way.stock or 0,
                 places=book.spots(way.spot) if way.spot else ())


def opened(tree: Tree) -> Tree:
    """The tree with every way the hands can't do yet closed: no place is
    near enough for it."""
    ways = {i: replace(w, near=-1) if w.does in CLOSED else w for i, w in tree.ways.items()}
    return replace(tree, ways=ways)
