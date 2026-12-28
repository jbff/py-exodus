"""The jobs of the game's end: into the Castle of Death, and the four Cards
into its machine. The way there, past the serpent, and the way through the
Castle are Go's. Whoever dies in there, and whatever the ball takes, the
party goes on: the planner alone says otherwise."""
from __future__ import annotations

from collections.abc import Set
from dataclasses import replace

from py_exodus.constants import MACHINE_TILE, SIZE
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.hands import look_round, rounds
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.route import Ways
from py_exodus.hands.town_jobs import use_best
from py_exodus.screens.final import CARD_LETTER_TO_NAME, EXODUS_MAP_ID
from py_exodus.world.chests import floor_tile

#: The letter the game asks for, by Card.
_LETTERS = {card: letter for letter, card in CARD_LETTER_TO_NAME.items()}


def set_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Be inside the Castle, with the Exotic weapons in hand: at its door,
    before going in, each readies what is best in there."""
    way = enter(order, sight, chart, EXODUS_MAP_ID)
    if isinstance(way, Do):  # the E at the door
        return use_best(order, sight.living, "weapons", castle=True) or way
    return way or Done()


def machine(chart: Chart) -> tuple[Square, ...]:
    """The machine's squares as the Chart shows them, from the west: its
    tiles that are left, side by side, and west of them the floor where
    those were whose Cards went in (they go in from the west: the stage 7
    design, section 3). Empty: it is not seen whole."""
    left = [(i % SIZE, i // SIZE) for i, name in enumerate(chart.land(EXODUS_MAP_ID)) if name == MACHINE_TILE]
    if not left:
        return ()
    (x0, y), (x1, _) = left[0], left[-1]
    first = x1 + 1 - len(CARD_SLOTS)
    if left != [(x, y) for x in range(x0, x1 + 1)] or first > x0 or chart.tile(EXODUS_MAP_ID, x1 + 1, y) is None:
        return ()
    if any(chart.tile(EXODUS_MAP_ID, x, y) != floor_tile().name for x in range(first, x0)):
        return ()
    return tuple((x, y) for x in range(first, x1 + 1))


def plan_known(chart: Chart, marks: Set[str], keys: int = 0) -> bool:
    """The Chart shows the machine, and a way from the Castle's door to the
    panel under each of its tiles that is left (the need ``castle_plan``)."""
    found, doors = machine(chart), chart.doors(EXODUS_MAP_ID)
    if not (found and doors):
        return False
    ways = Ways(chart, EXODUS_MAP_ID, doors[0], keys=keys, marks=marks)
    return all(ways.to([(x, y + 1)]) for x, y in found if chart.tile(EXODUS_MAP_ID, x, y) == MACHINE_TILE)


def explore_castle(order: Order, sight: Sight, chart: Chart) -> Next:
    """Inside the Castle, look round until its plan is known: in at the gate
    first, as in a town (rounds.inside)."""
    way = enter(order, sight, chart, EXODUS_MAP_ID)
    if way:
        return way
    if plan_known(chart, sight.marks, sight.keys):
        return Done()
    look = look_round.about(order, sight, chart)
    inside = tuple(at for at in look.goals if at in rounds.inside(chart, EXODUS_MAP_ID)) if look else ()
    return replace(look, goals=inside, trip=f"{look.trip} in", instead=look) if inside else look or Failed("no way")


def insert_cards(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each Card into its panel, in the order the Time Lord told
    (``order.cards``), by a living member who holds it: the first under the
    westmost tile of the machine, and on east. A panel is done when the
    machine above it has turned to floor. The fourth is the end of the game:
    the hands stop there, and its ending plays by itself."""
    way = enter(order, sight, chart, EXODUS_MAP_ID)
    if way:
        return way
    found = machine(chart)
    if not found:
        return Failed("no plan")
    paired = zip(order.cards, found)
    left = ((card, x, y + 1) for card, (x, y) in paired if chart.tile(EXODUS_MAP_ID, x, y) == MACHINE_TILE)
    card, x, y = next(left, (None, 0, 0))
    if card is None:
        return Done()
    holder = next((i for i, m in sight.living.items() if card in m.cards), None)
    if holder is None:
        return Failed("nobody living")
    if (sight.x, sight.y) != (x, y):
        return Walk(EXODUS_MAP_ID, ((x, y),))
    asked = ("other:word", "insert"), ("insert:member", str(holder))
    answers = *asked, ("insert:direction", "up"), ("insert:card", _LETTERS[card])
    return attempt(order, Do("o", answers, card))
