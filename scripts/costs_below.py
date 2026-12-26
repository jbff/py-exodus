"""What the trips below ground do to the party, as Autoplay 2.0 itself makes
them: their one home.

Not run on its own. ``scripts/quest_costs.py`` puts these rows in the table
the planner reads (``--below``, and every time it measures). The
recordings it measures from are the old autoplay's, whose raids and Mark
trips went deep for a short raid's chests and raided on the way to a rod.
What the trips take, and a raid's gold, are with the whole games'
(scripts/costs_games.py), and what a fountain heals stays the script's HEALED.

Measured on 2026-12-20 with a party at the Mark of Kings' level (band
5-9). Each row says where it came from:

``rig``: the dungeon day's party (``scripts/watch_dungeon.py --raids
0-29``), not a real game. A raid
kept to the tree's top levels, in Perinian (the dungeon nearest the start:
five chests have a way within them), with the dice's fights. The planner's
part is played by the runner, which stands in for it with two of its calls
(a torch lit in the dark, each chest underfoot opened by the spell or by
hand); the real planner may choose otherwise.

``rods``: the trips to the rods, the planner and the hands both playing
(``scripts/watch_dungeon.py --rods 0-29``, 2026-12-21), a party of level 9 at
Fire, Force and the Snake for ``mark``, and one of level 5 at Perinian's rod
for ``mark_kings`` (``--kings``). What it does to the party is the whole
visit's; the turns in the table are only those the touch takes beyond the
way in, which the planner counts apart, by the hands' own route.

What the deep raid and the exploration of a dungeon's top do to the party,
beside the raid's gold and experience, is still the old autoplay's. That of
``explore_depths``, the exploration of the levels below the top, is the old
autoplay's trips to the rods of the depths, so every band of it stays a guess
(``GUESS``).
"""
from __future__ import annotations

MEASURED_IN = "5-9"  # the band of the party they were measured with
BELOW = {
    "mark_kings": {"n": 30, "from": "rods", "gold": 0, "food": -8, "hp": -197, "exp": 0, "poisoned": 0, "died": 0},
    "mark": {"n": 90, "from": "rods", "gold": 196, "food": -32, "hp": -465, "exp": 31, "poisoned": 611, "died": 11},
    "raid_short": {"n": 30, "from": "rig", "food": -20, "hp": -66, "exp": 6, "poisoned": 0, "died": 0},
}  # fmt: skip
#: What nobody has measured in full.
GUESS = {
    "explore_depths": {"gold": 335, "food": -60, "hp": -731, "exp": 49, "poisoned": 880, "died": 2, "healed": 0},
}
_NOT_OUTCOME = ("n", "from")


def below(data: dict, least: int) -> dict:
    """The table with BELOW's rows in. A row is measured in its own band
    only, with ``least`` samples or more; in the other bands, and with fewer,
    it is marked a guess where the table says how many outings it came from,
    in ``risk``. ``GUESS`` is one in every band."""
    labels = data["bands"]
    for key, row in BELOW.items():
        for label in labels:
            n = row["n"] if label == MEASURED_IN else 0
            guess = {"guess": True} if n < least else {}
            own = {f: x for f, x in row.items() if f not in _NOT_OUTCOME}
            kept = {f: x for f, x in data["outcome"][key][label].items() if f != "guess"}
            data["outcome"][key][label] = {**kept, **own}
            data["risk"].setdefault(key, {})[label] = {"n": n, **guess}
    for key, row in GUESS.items():
        for label in labels:
            data["outcome"].setdefault(key, {})[label] = dict(row)
            data["risk"].setdefault(key, {})[label] = {"n": 0, "guess": True}
    return data
