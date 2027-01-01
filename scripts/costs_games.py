"""What Autoplay 2.0's outings take in its own whole games: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures), over what the
old autoplay's recordings, a guess or a trial had.

The game's turns of one outing at its place, the walk there left out: the
median, by level band, with how many outings it is from. A turn is what the
party's MOVES counts, on Sosaria and off it, and a fight counts none. It is
not the keys: a sale takes 15 keys and one turn. The way out of a place is in
them. A band nobody was counted in has a figure near its neighbours', and like
every row from fewer than MIN_SAMPLES outings it is a guess.

Most of it is read from 600 games at 4a43f096 (2026-12-26: 100 seeds each of
three kinds of party, in walkthrough and discovery). Rows of those that were
clearly off in the party tournament are from its 5,850 games at 399ee17b
(2026-12-27, all discovery): hunt, sell to level 4, talk_locked from level 18,
explore from level 10, dig at 5 to 9, castle and set_out. ``explore_depths``, the
levels below a dungeon's top, is a whole dungeon's, all its visits together, in
the discovery games that were won: 1,587 dungeons, one figure for every band,
as a dungeon is seldom begun and done in one. ``castle`` and ``set_out`` are
only made at the top levels.
"""
from __future__ import annotations

#: By key and band: the turns, and how many outings they are from. ``here`` is
#: a visit to a shop by a party in the town already, less the walk the planner
#: counts.
MENU_TURNS = {
    "cast": {"1-4": (1, 0), "5-9": (1, 422), "10-17": (1, 4703), "18-25": (1, 25058)},
    "cast_heal": {"1-4": (1, 27001), "5-9": (1, 41556), "10-17": (1, 7428), "18-25": (1, 19325)},
    "dig": {"1-4": (21, 321), "5-9": (2, 599), "10-17": (2, 1358), "18-25": (2, 2417)},
    "fountain": {"1-4": (2, 13), "5-9": (3, 5301), "10-17": (2, 4817), "18-25": (2, 9810)},
    "here": {"1-4": (5, 1869), "5-9": (10, 2581), "10-17": (32, 1064), "18-25": (30, 3430)},
    "light_torch": {"1-4": (1, 31), "5-9": (1, 17013), "10-17": (1, 24594), "18-25": (1, 81695)},
    "open_cast": {"1-4": (1, 66494), "5-9": (2, 68901), "10-17": (2, 50799), "18-25": (2, 172199)},
    "open_hand": {"1-4": (2, 679), "5-9": (1, 51429), "10-17": (1, 131806), "18-25": (1, 535078)},
    "sell": {"1-4": (133, 12445), "5-9": (92, 663), "10-17": (93, 161), "18-25": (93, 509)},
    "talk": {"1-4": (700, 654), "5-9": (669, 1992), "10-17": (646, 80), "18-25": (646, 8)},
    "town": {"1-4": (92, 14824), "5-9": (113, 15310), "10-17": (115, 12926), "18-25": (123, 26611)},
}
VISIT_TURNS = {
    "ambrosia": {"1-4": (179, 0), "5-9": (179, 282), "10-17": (184, 686), "18-25": (172, 3798)},
    "castle": {"1-4": (57, 0), "5-9": (57, 0), "10-17": (57, 0), "18-25": (57, 5469)},
    "dawn": {"1-4": (725, 0), "5-9": (725, 0), "10-17": (725, 101), "18-25": (718, 144)},
    "explore": {"1-4": (52, 1027), "5-9": (32, 2169), "10-17": (32, 531), "18-25": (67, 3864)},
    "explore_depths": {"1-4": (1128, 0), "5-9": (1128, 0), "10-17": (1128, 59), "18-25": (1128, 1528)},
    "explore_dungeon": {"1-4": (225, 9), "5-9": (225, 2132), "10-17": (231, 825), "18-25": (250, 71)},
    "fight": {"1-4": (4, 1075), "5-9": (4, 2484), "10-17": (3, 2296), "18-25": (2, 7748)},
    "hunt": {"1-4": (57, 299505), "5-9": (46, 29605), "10-17": (56, 13266), "18-25": (41, 22500)},
    "leave": {"1-4": (92, 8), "5-9": (92, 297), "10-17": (56, 21), "18-25": (83, 37)},
    "mark": {"1-4": (5, 0), "5-9": (5, 33), "10-17": (5, 128), "18-25": (3, 76)},
    "mark_kings": {"1-4": (4, 0), "5-9": (4, 90), "10-17": (4, 0), "18-25": (4, 0)},
    "raid": {"1-4": (394, 0), "5-9": (394, 13), "10-17": (602, 1022), "18-25": (840, 3927)},
    "raid_short": {"1-4": (210, 0), "5-9": (210, 2786), "10-17": (211, 2405), "18-25": (211, 6695)},
    "shrines": {"1-4": (1500, 0), "5-9": (1500, 0), "10-17": (1500, 0), "18-25": (1500, 0)},
    "set_out": {"1-4": (69, 0), "5-9": (69, 0), "10-17": (69, 0), "18-25": (69, 6489)},
    "talk_locked": {"1-4": (918, 0), "5-9": (918, 11), "10-17": (916, 173), "18-25": (507, 588)},
}
OUTINGS = MENU_TURNS | VISIT_TURNS
#: What the food for a visit is packed for: its turns on Sosaria, and those off
#: it with the rounds of its fights, which eat a quarter as much. They are those of a
#: visit at the 90th percentile of what it ate, not the median's, by which one
#: party in two would come under the starving line far from a grocer.
PACKED = {
    "ambrosia": {"1-4": (0, 367), "5-9": (0, 367), "10-17": (0, 397), "18-25": (0, 516)},
    "shrines": {"1-4": (0, 3000), "5-9": (0, 3000), "10-17": (0, 3000), "18-25": (0, 3000)},
    "dawn": {"1-4": (141, 658), "5-9": (141, 658), "10-17": (141, 658), "18-25": (121, 709)},
    "explore": {"1-4": (132, 23), "5-9": (112, 17), "10-17": (141, 36), "18-25": (123, 12)},
    "raid_short": {"1-4": (0, 368), "5-9": (0, 368), "10-17": (0, 310), "18-25": (0, 337)},
    "talk_locked": {"1-4": (73, 882), "5-9": (73, 882), "10-17": (74, 892), "18-25": (71, 860)},
}
#: What a hunt brings: a mean, as its turns are, for the party takes one after
#: the other until it has enough, and all of it over all the turns is what
#: counts. The chests of its own fight are in both, with a fight that breaks in
#: while one is opened and what that leaves; the walk to it is not.
#: Of the hunts for gold or experience: one for a ship, or while the party waits
#: to set out for the castle, ends for other reasons. The food is the share of
#: those turns: the walk eats too, and is counted by itself.
HUNT_BRINGS = {
    "1-4": {"exp": 5, "gold": 39, "food": -20, "hp": -2, "poisoned": 2, "died": 0},
    "5-9": {"exp": 6, "gold": 34, "food": -15, "hp": -24, "poisoned": 7, "died": 1},
    "10-17": {"exp": 6, "gold": 34, "food": -16, "hp": -44, "poisoned": 32, "died": 0},
    "18-25": {"exp": 7, "gold": 34, "food": -11, "hp": -30, "poisoned": 30, "died": 0},
}
#: What a raid brings, from the same visits, the median: its gold, and of a long one
#: the experience. A short one's is the trial raids' (scripts/costs_below.py).
BRINGS = {
    "raid": {
        "1-4": {"gold": 1182, "exp": 100}, "5-9": {"gold": 1182, "exp": 100}, "10-17": {"gold": 2982, "exp": 67}, "18-25": {"gold": 3877, "exp": 98},
    },
    "raid_short": {"1-4": {"gold": 628}, "5-9": {"gold": 628}, "10-17": {"gold": 875}, "18-25": {"gold": 923}},
    "hunt": HUNT_BRINGS,
}  # fmt: skip
#: ``gold_per_1000_turns``: the most an outing earned there, all the gold over
#: all the turns. To level 4 that is a hunt, its walk and the chests of its own
#: fight counted in, with a fight that breaks in while one is opened and what
#: that leaves; to level 9 a short raid, and above it a long one, from the
#: dungeon's door in. In 1,000 turns the others earned: hunts 414, 476 and 231
#: from level 5 on, short raids 3,576 and 3,687 from level 10 on.
GOLD_RATE = {"1-4": 678, "5-9": 2969, "10-17": 4748, "18-25": 4776}


def games(data: dict) -> dict:
    """The table with OUTINGS, PACKED, BRINGS and GOLD_RATE in."""
    for key, bands in OUTINGS.items():
        for label, (turns, n) in bands.items():
            packed = {"packed": list(PACKED[key][label])} if key in PACKED else {}
            data["errands"].setdefault(key, {}).setdefault(label, {}).update({"turns": turns, "counted": n, **packed})
    for key, bands in BRINGS.items():
        for label, brings in bands.items():
            data["errands"][key][label].update(brings)
    data["gold_per_1000_turns"] = dict(GOLD_RATE)
    return data
