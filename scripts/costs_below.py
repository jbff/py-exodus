"""The trips below ground as Autoplay 2.0 itself makes them: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures). The
recordings it measures from are the old autoplay's, whose raids and Mark
trips went deep for a short raid's chests and raided on the way to a rod.

Measured on 2026-12-20 with a party at the Mark of Kings' level (band
5-9). Each row says where it came from:

``games``: real games of Autoplay 2.0, seeds 0-47 played to level 6
(``scripts/opening_figures.py --seeds 0-47 --level 6``), which replay by
seed. ``light_torch``, ``fountain``: the errand's own keys, for the fountain
with the planner's walk there taken off: 168 and 134 errands. The walk was
counted then at 20 steps a level: the fountain's figure was 60, and is
36 without the 24 keys by which the way in to the healing fountain most
drank at (Perinian's level 2, 44 keys) is longer than that. The dungeon day,
which walks from the door, gives 14 (``--drinks 0-9``, 30 visits). What a
fountain heals stays the script's HEALED.

``rig``: the dungeon day's party (``scripts/watch_dungeon.py --raids
0-29``), not a real game: the 48 real games made four short raids in all,
too few to count (164 keys and 242 gold in the middle, much as here). A raid
kept to the tree's top levels, in Perinian (the dungeon nearest the start:
five chests have a way within them), with the dice's fights. The planner's
part is played by the runner, which stands in for it with two of its calls
(a torch lit in the dark, each chest underfoot opened by the spell or by
hand); the real planner may choose otherwise.

``rods``: the trips to the rods, the planner and the hands both playing
(``scripts/watch_dungeon.py --rods 0-29``, 2026-12-21), a party of level 9 at
Fire, Force and the Snake for ``mark``, and one of level 5 at Perinian's rod
for ``mark_kings`` (``--kings``). The steps are what the touch takes beyond
the way in, which the planner counts apart, by the hands' own route: the
four at the rod, and the fights. What it does to the party is the whole
visit's.

``trials``: the five walks out of the dungeon day (trials 7, 8, 9, 12 and
19: 29, 44, 20, 27 and 20 keys). No real game left a dungeon in the dark.

The deep raid and the exploration of a dungeon's top are not here: no party
of Autoplay 2.0 has made either, and their rows are still the old
autoplay's. ``explore_depths``, the exploration of the levels below the top,
takes the steps of a whole dungeon's, all its visits, without what is fetched
between them: the median of 73 discovery games won by Autoplay 2.0 (seeds
908-1007, 2026-12-24). What it does to the party is still that of the old
autoplay's trips to the rods of the depths, so every band of it stays a guess
(``GUESS``).
"""
from __future__ import annotations

MEASURED_IN = "5-9"  # the band of the party they were measured with
BELOW = {
    "mark_kings": {"steps": 11, "n": 30, "from": "rods", "gold": 0, "food": -8, "hp": -197, "exp": 0, "poisoned": 0, "died": 0},
    "mark": {"steps": 11, "n": 90, "from": "rods", "gold": 196, "food": -32, "hp": -465, "exp": 31, "poisoned": 611, "died": 11},
    "raid_short": {"steps": 174, "n": 30, "from": "rig", "gold": 280, "food": -20, "hp": -66, "exp": 6, "poisoned": 0, "died": 0},
    "light_torch": {"steps": 2, "n": 168, "from": "games"},
    "fountain": {"steps": 36, "n": 134, "from": "games"},
    "leave": {"steps": 27, "n": 5, "from": "trials"},
}  # fmt: skip
#: What nobody has measured in full.
GUESS = {
    "explore_depths": {"steps": 1834, "gold": 335, "food": -60, "hp": -731, "exp": 49, "poisoned": 880, "died": 2, "healed": 0},
}
_NOT_OUTCOME = ("steps", "n", "from")


def below(data: dict, least: int) -> dict:
    """The table with BELOW's rows in. A row is measured in its own band
    only, with ``least`` samples or more; in the other bands, where the
    walk is the same, and with fewer, it is marked a guess: what it takes
    in ``do``, and what it brings where the table says how many outings
    that came from, in ``risk``. ``GUESS`` is one in every band."""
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
    for key, row in GUESS.items():
        for label in labels:
            data["do"].setdefault(key, {})[label] = {"steps": row["steps"], "n": 0, "guess": True}
            data["outcome"].setdefault(key, {})[label] = {f: x for f, x in row.items() if f != "steps"}
            data["risk"].setdefault(key, {})[label] = {"n": 0, "guess": True}
    return data
