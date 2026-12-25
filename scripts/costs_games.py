"""What Autoplay 2.0's outings take in its own whole games: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures), over what the
old autoplay's recordings, a guess or a trial had.

The turns of one outing at its place, the walk there left out: the median,
by level band, with how many outings it is from. Read from the 100 games of
the match of 2026-12-25 (seeds 1024 to 1073, walkthrough and discovery, at
ed5f11e8), where the two modes differ a round figure between them; the list
they were read from is docs/analysis/ap2-tunables.md. The way out of a place
is in them. A band nobody was counted in has a figure near its neighbours',
and like every row from fewer than MIN_SAMPLES outings it is marked a guess.

Taken together over the figures before them (the user, 2026-12-25: a measured
figure beats a guess unless it plays worse): 16 fresh discovery seeds, 15 won
with either, in about 3% fewer turns.
"""
from __future__ import annotations

#: By key and band: the turns, and how many outings they are from.
OUTINGS = {
    "ambrosia": {"1-4": (385, 0), "5-9": (385, 47), "10-17": (510, 60), "18-25": (340, 745)},
    "explore": {"1-4": (52, 117), "5-9": (37, 394), "10-17": (37, 0), "18-25": (56, 31)},
    "explore_dungeon": {"1-4": (242, 0), "5-9": (242, 389), "10-17": (249, 124), "18-25": (249, 0)},
    "fountain": {"1-4": (15, 0), "5-9": (14, 72), "10-17": (15, 117), "18-25": (16, 917)},
    "raid_short": {"1-4": (390, 0), "5-9": (390, 422), "10-17": (230, 312), "18-25": (210, 1800)},
    "sell": {"1-4": (98, 172), "5-9": (94, 107), "10-17": (101, 5), "18-25": (99, 65)},
    "talk": {"1-4": (694, 141), "5-9": (641, 326), "10-17": (641, 0), "18-25": (641, 0)},
    "town": {"1-4": (97, 2767), "5-9": (104, 3501), "10-17": (107, 2272), "18-25": (112, 9577)},
}
#: The gold of a short raid, from the same raids. What else it brings is the
#: trial raids' (scripts/costs_below.py).
RAID_SHORT_GOLD = {"1-4": 610, "5-9": 610, "10-17": 380, "18-25": 325}
#: ``gold_per_1000_steps``: the most an outing earned there, all the gold over
#: all the steps. To level 4 that is a hunt, its walk and the chests of its own
#: fights counted in (56 games at 780d43e5 and just before: 558 in discovery,
#: 650 in walkthrough); above it a raid, from the dungeon's door in (the same
#: 100 games as above).
GOLD_RATE = {"1-4": 600, "5-9": 1520, "10-17": 1700, "18-25": 1640}


def games(data: dict, least: int) -> dict:
    """The table with OUTINGS, RAID_SHORT_GOLD and GOLD_RATE in; a figure from fewer than
    ``least`` outings is marked a guess."""
    for key, bands in OUTINGS.items():
        for label, (steps, n) in bands.items():
            guess = {"guess": True} if n < least else {}
            data["do"].setdefault(key, {})[label] = {"steps": steps, "n": n, "from": "ap2 games", **guess}
    for label, gold in RAID_SHORT_GOLD.items():
        data["outcome"]["raid_short"][label]["gold"] = gold
    data["gold_per_1000_steps"] = dict(GOLD_RATE)
    return data
