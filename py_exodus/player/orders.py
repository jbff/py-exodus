"""An errand of the planner as an order for the hands, and the ways that
are closed to the planner for now."""

from __future__ import annotations

from dataclasses import replace

from py_exodus.hands.jobs import JOBS, NOT_BUILT
from py_exodus.hands.order import Order
from py_exodus.quest import tree as quest_tree
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import NOWHERE, Tree, Way

#: What the hands can't do yet, by ``does``: every routine the tree names
#: that has no job among the hands' (hands/jobs.py). Later stages build each.
#: Ways that do these are closed to the planner.
CLOSED = frozenset(w.does for w in quest_tree.load().ways.values()) - JOBS.keys()
# Nothing sets the signal shut_in in a real game yet (player/view.py): its
# ways are closed.
#: Ways the hands could carry out, closed until their stage: of the rods,
#: stage 4 goes to the rod of Kings only. The stage of the depths (the
#: Marks of Fire, Force and the Snake) opens these. The ways to capture a
#: ship, and to a healer by one, are closed in the tree itself, for the
#: paper game too (its "nowhere").
LATER = frozenset({"touch_fire", "touch_force", "touch_snake"})


def order_for(errand: Errand, way: Way, tree: Tree) -> Order:
    """The errand's need and bar; the kind of place the way is done at names
    the shop. A hunt's spot is the square of Sosaria where its circuit
    begins (world/grounds.py). The tree's
    starving line and the need's spare go with every order, and the way's
    prey and depth: with none, every level (the order's own)."""
    need = tree.needs.get(errand.need)
    order = Order(way.does, errand.need, errand.spot, errand.amount, way.spot or "", depth=way.depth or Order.depth)
    return replace(order, starving=tree.starving, spare=need.spare if need else 0, prey=way.prey)


def opened(tree: Tree) -> Tree:
    """The tree with every way the hands can't do yet closed, and those
    for later: no place is near enough for it."""
    ways = {i: replace(w, near=NOWHERE) if _closed(w) else w for i, w in tree.ways.items()}
    return replace(tree, ways=ways)


def _closed(way: Way) -> bool:
    """The hands have no job for it, or none for anything it yields."""
    asked = {(way.does, need) for need in way.yields}
    return way.does in CLOSED or way.id in LATER or bool(asked) and asked <= NOT_BUILT
