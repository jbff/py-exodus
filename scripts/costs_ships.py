"""How often a hunt leaves the party a ship: its one home.

Not run on its own. ``scripts/quest_costs.py`` puts it in the table the
planner and the game on paper read (``--below``, and every time it
measures), as the figure ``ship`` of the hunt: of 1000 outings, how many
leave a frigate the party can walk to and step onto.

Measured on 2026-12-21 in 48 real games of Autoplay 2.0 (seeds 0-47 at
b12bc4bd, played to level 6): 122 fights with a pirate on foot in 376,857
turns, all won; each left a frigate, and 119 could be boarded. So a ship
comes about once in 3,170 turns of the whole game. 118 of the fights were at
levels 1 to 4. The four at level 5 are too few to count, and nobody has
counted at the higher levels.

What is a guess: that the turns of a hunt bring as many pirates as the
others do (the count did not tell them apart), a step of the table standing
for a turn; and, past level 4, that they come as often as below it.
"""
from __future__ import annotations

TURNS, BOARDED = 376_857, 119


def ships(data: dict) -> dict:
    """The table with the figure in the hunt's rows."""
    for row in data["errands"]["hunt"].values():
        row["ship"] = round(1000 * row["turns"] * BOARDED / TURNS)
    return data
