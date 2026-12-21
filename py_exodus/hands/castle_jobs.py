"""The jobs of the game's end: into the Castle of Death, and the four Cards
into its machine. The way there, past the serpent, and the way through the
Castle are Go's. Whoever dies in there, and whatever the ball takes, the
party goes on: the planner alone says otherwise."""
from __future__ import annotations

from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.screens.final import CARD_LETTER_TO_NAME, CARD_PANELS, EXODUS_MAP_ID, PANEL_Y
from py_exodus.world.chests import floor_tile

#: By Card, in the order the machine takes them (their bits): the letter the
#: game asks for, and the column of its panel.
_PANELS = {card: (letter, CARD_PANELS[card][0]) for letter, card in
           sorted(CARD_LETTER_TO_NAME.items(), key=lambda named: CARD_PANELS[named[1]][1])}  # fmt: skip


def set_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Be inside the Castle."""
    return enter(order, sight, chart, EXODUS_MAP_ID) or Done()


def insert_cards(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each Card into its panel, in the machine's order, by a living member
    who holds it. A panel is done when the machine behind it has turned to
    floor. The fourth is the end of the game: the hands stop there, and its
    ending plays by itself."""
    way = enter(order, sight, chart, EXODUS_MAP_ID)
    if way:
        return way
    done = floor_tile().name
    left = (card for card, (_, x) in _PANELS.items() if chart.tile(EXODUS_MAP_ID, x, PANEL_Y - 1) != done)
    card = next(left, None)
    if card is None:
        return Done()
    letter, x = _PANELS[card]
    holder = next((i for i, m in sight.living.items() if card in m.cards), None)
    if holder is None:
        return Failed("nobody living")
    if (sight.x, sight.y) != (x, PANEL_Y):
        return Walk(EXODUS_MAP_ID, ((x, PANEL_Y),))
    return attempt(order, Do("o", (("other:word", "insert"), ("insert:member", str(holder)), ("insert:card", letter)), card))
