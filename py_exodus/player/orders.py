"""An errand of the planner as an order for the hands, and the ways that
are closed to the planner for now."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from py_exodus.entities.character import CARD_SLOTS
from py_exodus.hands.jobs import JOBS, NOT_BUILT
from py_exodus.hands.order import Order
from py_exodus.quest import clues
from py_exodus.quest import tree as quest_tree
from py_exodus.quest.book import Book
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import NOWHERE, Tree, Way

#: What the hands can't do yet, by ``does``: every routine the tree names
#: that has no job among the hands' (hands/jobs.py). Later stages build each.
#: Ways that do these are closed to the planner.
CLOSED = frozenset(w.does for w in quest_tree.load().ways.values()) - JOBS.keys()
# The signal shut_in is set in player/view.py. Of its ways, bribe has a job;
# wait and fight have none, so they are closed.


#: The Time Lord's line, as the clue table has it; and the word to yell, from
#: the line heard in the Circle of Light.
_CARD_ORDER = next(frag for frag, facts in clues.CLUES if "card_order" in facts)
_WORD = re.search(r"'(\w+)'", next(frag for frag, facts in clues.CLUES if "evocare" in facts))[1].lower()


def word(book: Book) -> str:
    """What the party yells past the Great Earth Serpent; empty: it has not heard it."""
    return _WORD if book.knows("evocare") else ""


def from_the_book(book: Book) -> dict[str, Any]:
    """What the jobs read of the Book, for an order (``Order.shrines``,
    ``cards`` and ``word``): each shrine of Ambrosia known which, by its Card;
    the Cards in the order the Time Lord's line names them, once it is heard;
    and the word to yell."""
    line = book.heard.get("card_order", (_CARD_ORDER,))[0].upper() if book.knows("card_order") else ""
    told = sorted((c for c in CARD_SLOTS if c.upper() in line), key=lambda c: line.index(c.upper()))
    shrines = {card: [s.x, s.y] for card in CARD_SLOTS for s in book.spots(f"shrine:{card}")[:1]}
    return {"shrines": shrines, "cards": told, "word": word(book)}


def order_for(errand: Errand, way: Way, tree: Tree, book: Book | None = None) -> Order:
    """The errand's need and bar; the kind of place the way is done at names
    the shop. A hunt's spot is the square of Sosaria where its circuit
    begins (world/grounds.py). The tree's
    starving line, its region, its taster's percent and the need's spare go with every order, and the way's
    prey and depth: with none, every level (the order's own); and what the
    jobs read of the Book (``from_the_book``)."""
    need = tree.needs.get(errand.need)
    order = Order(way.does, errand.need, errand.spot, errand.amount, way.spot or "", depth=way.depth or Order.depth)
    spare = need.spare if need else 0
    return replace(
        order, starving=tree.starving, spare=spare, prey=way.prey, region=tree.region, taster=tree.taster_pct,
        **from_the_book(book or Book()),
    )


def opened(tree: Tree) -> Tree:
    """The tree with every way the hands can't do yet closed: no place is
    near enough for it."""
    ways = {i: replace(w, near=NOWHERE) if _closed(w) else w for i, w in tree.ways.items()}
    return replace(tree, ways=ways)


def _closed(way: Way) -> bool:
    """The hands have no job for it, or none for anything it yields."""
    asked = {(way.does, need) for need in way.yields}
    return way.does in CLOSED or bool(asked) and asked <= NOT_BUILT
