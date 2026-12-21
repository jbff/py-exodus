"""The trips below ground as Autoplay 2.0 itself makes them: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures). The
recordings it measures from are the old autoplay's, whose raids and Mark
trips went deep for a short raid's chests and raided on the way to a rod.

Measured on 2026-12-20 with a party at the Mark of Kings' level (band
5-9). Each row says where it came from:

``games``: real games of Autoplay 2.0, seeds 0-47 played to level 6
(``scripts/opening_figures.py --seeds 0-47 --level 6``), which replay by
seed. ``mark_kings``: a visit to a dungeon the party went into on the errand of
the Mark of Kings itself, from going in to coming out (the torch, the rod,
and what else was done before it came out): 46 visits. ``light_torch``,
``fountain``: the errand's own keys, for the fountain with the planner's
walk there taken off: 168 and 134 errands. What a fountain heals stays the
script's HEALED.

``rig``: the dungeon day's party (``scripts/watch_dungeon.py --raids
0-29``), not a real game: the 48 real games made four short raids in all,
too few to count (164 keys and 242 gold in the middle, much as here). A raid
kept to the tree's top levels, in Perinian (the dungeon nearest the start:
five chests have a way within them), with the dice's fights. The planner's
part is played by the runner, which stands in for it with two of its calls
(a torch lit in the dark, each chest underfoot opened by the spell or by
hand); the real planner may choose otherwise.

``trials``: the five walks out of the dungeon day (trials 7, 8, 9, 12 and
19: 29, 44, 20, 27 and 20 keys). No real game left a dungeon in the dark.

The deep raid, the exploration of a dungeon's top and ``mark`` (the trips to
the rods of the depths: Fire, Force and the Snake) are not here: no party of
Autoplay 2.0 has made any of them, and their rows are still the old
autoplay's. Nobody has measured ``explore_depths``, the exploration of the
levels below the top: it takes ``mark``'s figures, a walk into the same
depths, and every band of it is a guess (``LIKE``).
"""
from __future__ import annotations

MEASURED_IN = "5-9"  # the band of the party they were measured with
BELOW = {
    "mark_kings": {"steps": 69, "n": 46, "from": "games", "gold": 0, "food": -8, "hp": -193, "exp": 2, "poisoned": 0, "died": 0},
    "raid_short": {"steps": 174, "n": 30, "from": "rig", "gold": 280, "food": -20, "hp": -66, "exp": 6, "poisoned": 0, "died": 0},
    "light_torch": {"steps": 2, "n": 168, "from": "games"},
    "fountain": {"steps": 60, "n": 134, "from": "games"},
    "leave": {"steps": 27, "n": 5, "from": "trials"},
}  # fmt: skip
#: What nobody has measured, and the key whose figures it takes as a guess.
LIKE = {"explore_depths": "mark"}
_NOT_OUTCOME = ("steps", "n", "from")


def below(data: dict, least: int) -> dict:
    """The table with BELOW's rows in. A row is measured in its own band
    only, with ``least`` samples or more; in the other bands, where the
    walk is the same, and with fewer, it is marked a guess: what it takes
    in ``do``, and what it brings where the table says how many outings
    that came from, in ``risk``. What is ``LIKE`` another is a guess in
    every band."""
    labels = data["bands"]
    for key, row in BELOW.items():
        for label in labels:
            n = row["n"] if label == MEASURED_IN else 0
            guess = {"guess": True} if n < least else {}
            data["do"].setdefault(key, {})[label] = {"steps": row["steps"], "n": n, "from": f"ap2 {row['from']}", **guess}
            own = {f: x for f, x in row.items() if f not in _NOT_OUTCOME}
            if own:
                kept = {f: x for f, x in data["outcome"][key][label].items() if f != "guess"}
                data["outcome"][key][label] = {**kept, **own}
                data["risk"].setdefault(key, {})[label] = {"n": n, **guess}
    for key, other in LIKE.items():
        for label in labels:
            data["do"].setdefault(key, {})[label] = {"steps": data["do"][other][label]["steps"], "n": 0, "guess": True}
            data["outcome"].setdefault(key, {})[label] = dict(data["outcome"][other][label])
            data["risk"].setdefault(key, {})[label] = {"n": 0, "guess": True}
    return data
