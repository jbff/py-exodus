"""What the long visits do to the party, as Autoplay 2.0 itself makes them:
their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures). The old
autoplay's visits, which the recordings show, were other ones: it opened no
cell but on its way, and left Dawn by another way. The turns they take, and those their
food is packed for, are with the whole games' (scripts/costs_games.py).

From the place's own square on Sosaria to the errand's end,
played by the player with no budget (2026-12-22): a party of level 6, 12 and
20, one for each band; the level made no difference. The medians.

``talk_locked``: a trip behind a town's locked doors, with every time the
party goes in again for the next prisoner: the five towns that have such
doors to try, seeds 0-3 each.

``dawn``: the wait for the town to appear, the wizard and the way out, seeds
0-9 at other moons.
"""
from __future__ import annotations

LONG_VISITS: dict[str, dict[str, dict[str, int]]] = {
    "talk_locked": {
        "5-9": {"n": 20, "gold": -100, "food": -110, "hp": 0, "died": 0},
        "10-17": {"n": 20, "gold": -100, "food": -110, "hp": 0, "died": 0},
        "18-25": {"n": 20, "gold": -100, "food": -110, "hp": 0, "died": 0},
    },
    "dawn": {
        "10-17": {"n": 10, "gold": 0, "food": -84, "hp": -42, "died": 0},
        "18-25": {"n": 10, "gold": 0, "food": -84, "hp": -34, "died": 0},
    },
}
_OUTCOME = ("gold", "food", "hp", "died")


def towns(data: dict, least: int) -> dict:
    """The table with LONG_VISITS in. A band with fewer than ``least`` visits, or
    none, takes the row of the nearest measured band and is marked a guess."""
    labels = data["bands"]
    for key, rows in LONG_VISITS.items():
        for i, label in enumerate(labels):
            near = min(rows, key=lambda other: (abs(labels.index(other) - i), labels.index(other)))
            row, n = rows[near], rows.get(label, {"n": 0})["n"]
            guess = {"guess": True} if n < least else {}
            brings = {f: row[f] for f in _OUTCOME}
            data["outcome"].setdefault(key, {})[label] = {"exp": 0, "healed": 0, "poisoned": 0, "ship": 0, **brings}
            data["risk"].setdefault(key, {})[label] = {"n": n, **guess}
    return data
