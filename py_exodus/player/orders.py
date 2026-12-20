"""An errand of the planner as an order for the hands, and the ways that
are closed to the planner for now."""

from __future__ import annotations

from dataclasses import replace

from py_exodus.hands.order import Order
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import Tree, Way

#: What the hands can't do yet, by ``does``: later stages build each. Ways
#: that do these are closed to the planner.
CLOSED = frozenset({
    "capture", "dig", "ambrosia",  # ships and moongates
    "set_out", "enter_castle", "dawn_wizard",  # the end of the game
    "talk", "pub_line", "oracle_line", "pray", "explore",  # finding out
    "wait", "fight",  # the ways out of a town the party is shut in
})  # fmt: skip
# Nothing sets the signal shut_in in a real game yet (player/view.py): its
# ways are closed.
#: Ways the hands could carry out, closed until their stage: of the rods,
#: stage 4 goes to the rod of Kings only. The stage of the depths (the
#: Marks of Fire, Force and the Snake) opens these.
LATER = frozenset({"touch_fire", "touch_force", "touch_snake"})
#: A way's ``near`` that no place is near enough for: the way is closed.
NOWHERE = -1


def order_for(errand: Errand, way: Way, tree: Tree) -> Order:
    """The errand's need and bar; the kind of place the way is done at names
    the shop. A hunt's spot is the square of Sosaria where its circuit
    begins (world/grounds.py). The tree's
    starving line and the need's spare go with every order, and the way's
    depth: with none, every level (the order's own)."""
    need = tree.needs.get(errand.need)
    order = Order(way.does, errand.need, errand.spot, errand.amount, way.spot or "", depth=way.depth or Order.depth)
    return replace(order, starving=tree.starving, spare=need.spare if need else 0)


def opened(tree: Tree) -> Tree:
    """The tree with every way the hands can't do yet closed, and those
    for later: no place is near enough for it."""
    ways = {i: replace(w, near=NOWHERE) if w.does in CLOSED or i in LATER else w for i, w in tree.ways.items()}
    return replace(tree, ways=ways)
