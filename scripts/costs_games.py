"""What Autoplay 2.0's outings take in its own whole games: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures), over what the
old autoplay's recordings, a guess or a trial had.

The game's turns of one outing at its place, the walk there left out: the
median, by level band, with how many outings it is from. A turn is what the
party's MOVES counts, on Sosaria and off it, and a fight counts none. It is
not the keys: a sale takes 15 keys and one turn. The way out of a place is in
them. A band nobody was counted in has a figure near its neighbours', and like
every row from fewer than MIN_SAMPLES outings it is marked a guess.

What is done by a menu, with the towns' visits, the talking and the gold
(``MENU_TURNS``, ``GOLD_RATE``), is read from 600 games at 4a43f096 (2026-12-26: 100
seeds each of three kinds of party, in walkthrough and discovery). The rest
(``VISIT_TURNS``, ``RAID_SHORT_GOLD``) is still from the 100 games of the match of 2026-12-25
(seeds 1024 to 1073, in both, at ed5f11e8), and was counted in keys.
"""
from __future__ import annotations

#: By key and band: the turns, and how many outings they are from. ``here`` is
#: a visit to a shop by a party in the town already, less the walk the planner
#: counts.
MENU_TURNS = {
    "cast": {"1-4": (1, 0), "5-9": (1, 422), "10-17": (1, 4703), "18-25": (1, 25058)},
    "cast_heal": {"1-4": (1, 27001), "5-9": (1, 41556), "10-17": (1, 7428), "18-25": (1, 19325)},
    "dig": {"1-4": (21, 321), "5-9": (6, 110), "10-17": (2, 1358), "18-25": (2, 2417)},
    "fountain": {"1-4": (2, 13), "5-9": (3, 5301), "10-17": (2, 4817), "18-25": (2, 9810)},
    "here": {"1-4": (5, 1869), "5-9": (10, 2581), "10-17": (32, 1064), "18-25": (30, 3430)},
    "light_torch": {"1-4": (1, 31), "5-9": (1, 17013), "10-17": (1, 24594), "18-25": (1, 81695)},
    "open_cast": {"1-4": (1, 66494), "5-9": (2, 68901), "10-17": (2, 50799), "18-25": (2, 172199)},
    "open_hand": {"1-4": (2, 679), "5-9": (1, 51429), "10-17": (1, 131806), "18-25": (1, 535078)},
    "sell": {"1-4": (92, 911), "5-9": (92, 663), "10-17": (93, 161), "18-25": (93, 509)},
    "talk": {"1-4": (700, 654), "5-9": (669, 1992), "10-17": (646, 80), "18-25": (646, 8)},
    "town": {"1-4": (92, 14824), "5-9": (113, 15310), "10-17": (115, 12926), "18-25": (123, 26611)},
}
VISIT_TURNS = {
    "ambrosia": {"1-4": (385, 0), "5-9": (385, 47), "10-17": (510, 60), "18-25": (340, 745)},
    "explore": {"1-4": (52, 117), "5-9": (37, 394), "10-17": (37, 0), "18-25": (56, 31)},
    "explore_dungeon": {"1-4": (242, 0), "5-9": (242, 389), "10-17": (249, 124), "18-25": (249, 0)},
    "raid_short": {"1-4": (390, 0), "5-9": (390, 422), "10-17": (230, 312), "18-25": (210, 1800)},
}
OUTINGS = MENU_TURNS | VISIT_TURNS
#: The gold of a short raid, from the same raids. What else it brings is the
#: trial raids' (scripts/costs_below.py).
RAID_SHORT_GOLD = {"1-4": 610, "5-9": 610, "10-17": 380, "18-25": 325}
#: ``gold_per_1000_turns``: the most an outing earned there, all the gold over
#: all the turns. To level 4 that is a hunt, its walk and the chests of its own
#: fights counted in; to level 9 a short raid, and above it a long one, from
#: the dungeon's door in. In 1,000 turns the others earned: hunts 1,773, 3,104
#: and 2,546 from level 5 on, short raids 3,576 and 3,687 from level 10 on.
GOLD_RATE = {"1-4": 930, "5-9": 2969, "10-17": 4748, "18-25": 4776}


def games(data: dict, least: int) -> dict:
    """The table with OUTINGS, RAID_SHORT_GOLD and GOLD_RATE in; a figure from fewer than
    ``least`` outings is marked a guess."""
    for key, bands in OUTINGS.items():
        for label, (turns, n) in bands.items():
            guess = {"guess": True} if n < least else {}
            data["do"].setdefault(key, {})[label] = {"turns": turns, "n": n, "from": "ap2 games", **guess}
    for label, gold in RAID_SHORT_GOLD.items():
        data["outcome"]["raid_short"][label]["gold"] = gold
    data["gold_per_1000_turns"] = dict(GOLD_RATE)
    return data
