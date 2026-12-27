"""The figures of the cost table that no recording gives, and its keys.
For ``scripts/quest_costs.py``; not run on its own."""
from __future__ import annotations

import costs_below
import costs_games
from costs_recordings import BANDS

from py_exodus.combat.magic import PRAYER_HEALS, healing_spells
from py_exodus.constants import MAX_PARTY_MEMBERS
from py_exodus.quest import costs

MIN_SAMPLES = 10
#: By sea a guess: the turns the wind takes on a voyage of some 70 squares,
#: and the healing of its fights. The old autoplay's 100 recorded games, 46,985
#: squares sailed, had 1.3 fights in 100 squares, which cost the party 40 HP in
#: all, and shots 22 more.
#: ``fight_hp``: by dungeon level, what a fight there takes from the party in
#: hit points: 100 fights on each, a party of level 9 at full health
#: (scripts/fights_below.py, 2026-12-21). At levels 5 to 20 the same within a half.
#: Levels 6 to 8, which only strong parties come to, are the means of 726,000
#: fights in the tournament (2026-12-27): the trials had 150, 145 and 157.
#: ``whirlpool``: turns of searching the sea for it. Not the median, 170, but
#: what some 85 to 90 in 100 searches keep within (user, 2026-12-22): 370 to
#: 457 in 47,918 of the tournament's (2026-12-27; 500 in the first 400). The
#: figures are written in the table alone: change them there.
TRAVEL = costs.read()["travel"]

#: The rests: their length, and so what they heal, is the game's (quest/tree
#: rest_length, from quest/view rest_turns), never the table's. They keep an
#: outcome (what may happen meanwhile), and no steps.
RESTS = ("rest", "rest_heal")
#: The turns by band, for what the recordings do not say.
ESTIMATES = {key: tuple(turns for turns, _n in bands.values()) for key, bands in costs_games.OUTINGS.items()}
#: The healer the table assumes, by band: their magic, and a member's HP.
_HEALER = ((25, 300), (25, 750), (60, 1400), (99, 2200))


def _cast_heal(magic: int, hp: int) -> int:
    """Casting until the magic is out: SANCTU MANI while it can be cast, then
    SANCTU, each healing its average. What it heals, in hundredths of a
    member's HP. The turns that bring the magic
    back are the planner's (quest/tree ``refills``), not the table's."""
    left, healed = magic, 0.0
    for spell in healing_spells(hp):  # as badly hurt as can be
        while left >= spell.cost:
            left, healed = left - spell.cost, healed + sum(PRAYER_HEALS[spell]) / 2
    return round(100 * healed / hp)


#: What one outing heals, in hundredths of a member's HP, added up over the
#: members, by band: worked out from the game's rules, not measured.
#: cast_heal: as ``_cast_heal``. A healer's heal makes one member whole, a
#: fountain every member. A rest heals all it is asked for (RESTS).
HEALED = {
    "cast_heal": tuple(_cast_heal(magic, hp) for magic, hp in _HEALER),
    "town": (100,) * len(BANDS),
    "fountain": (100 * MAX_PARTY_MEMBERS,) * len(BANDS),
}
#: A record, not applied (the user, 2026-12-18): the planner stays on the
#: guessed table until it has the pieces these figures need (food against a
#: plan's length, getting well when poor and hurt, the risk of death,
#: outfitting). ``--apply`` prints the table with them in.
#: Measured in Autoplay 2.0's own games (scripts/opening_figures.py, seeds
#: 0-99 at 0a4caed), at levels 1-4 only, over what the recordings or the
#: guesses gave: every outing, one an emergency broke into with what
#: happened while it was its own order; its keys with the walk there taken
#: off; means, leaving out what is paid at a counter and bought there (the
#: price and the need met are counted apart); gold and experience only
#: where CREDITED (a fight on the way to a town, or in a rest, is not the
#: town's or the rest's); ``poisoned`` and ``died`` outings in 1000; ``healed``
#: where it is given (the rest keep the rule in HEALED). ``hurt`` (someone
#: fell to a quarter of the HP or less) and ``died`` go to the game on
#: paper too, for every key here. ``rate``: the hunt's gold a thousand
#: steps, all its gold over all its steps; it is the band's
#: ``gold_per_1000_turns``. Fewer than MIN_SAMPLES outings and the guess
#: stays. A rest's length is the game's (RESTS): what a measured rest did
#: (579 turns: 17 hundredths healed, 50 rations eaten, 7 poisoned and 27
#: died in 1000) is a record here, not its length.
#: A sale brought a mean 84 gold, but it stays at none: the View says that
#: there is spare gear, not what it brings. The hunt's row
#: has no turns here: their one home is scripts/costs_games.py.
PAPER_OPENING = ("hunt", "town", "rest", "rest_heal", "cast_heal", "sell")
OPENING = {
    "hunt": {"n": 4808, "gold": 33, "food": -23, "hp": -24, "exp": 4, "poisoned": 38, "died": 27,
             "hurt": 95, "rate": 495},
    "town": {"n": 1764, "turns": 70, "gold": 0, "food": -9, "hp": -21, "exp": 0, "poisoned": 20, "died": 47,
             "hurt": 79},
    "rest": {"n": 60, "turns": 13, "gold": 0, "food": -2, "hp": -7, "exp": 0, "poisoned": 0, "died": 17, "hurt": 0},
    "rest_heal": {"n": 150, "turns": 160, "gold": 0, "food": -14, "hp": 10, "exp": 0, "poisoned": 2, "died": 7,
                  "hurt": 0, "healed": 5},
    "cast_heal": {"n": 629, "turns": 7, "gold": 0, "food": 0, "hp": 33, "exp": 0, "poisoned": 2, "died": 6, "hurt": 0,
                  "healed": 15},
    "sell": {"n": 49, "turns": 58, "gold": 0, "food": -4, "hp": -76, "exp": 0, "poisoned": 0, "died": 286, "hurt": 0},
}
#: For the game on paper (py_exodus/quest/sim.py) only. ``hurt`` and ``died``
#: are by band, per 1000 outings of a ``risky`` key; the rest per 1000 tries.
PAPER = {
    "risky": ["ambrosia", "castle", "dawn", "explore", "hunt", "mark", "mark_kings", "raid", "raid_short",
              "explore_dungeon", "explore_depths"],
    "hurt": [10, 10, 30, 30],
    "died": [4, 3, 2, 2],
    "road_hurt": 5,
    "road_died": 0.5,
    "weakened": 3,
    "follows": 250,
    "fails": {
        "ambrosia": 100, "castle": 250, "dawn": 250, "dawn_found": 900, "dig": 100,
        "explore": 400, "mark": 100, "raid": 100, "set_out": 150, "talk": 300,
    },
    "castle": {"hurt": 500, "died": 200, "wiped": 50},
}
KEYS = tuple(sorted({*ESTIMATES, *RESTS}))
OUTCOME_FIELDS = ("gold", "food", "hp", "exp", "poisoned", "died")
OPENING_NOTE = """\
This is not the table that is played with. In it the errands of OPENING (scripts/costs_figures.py)
have, at levels 1-4, what was measured in Autoplay 2.0's own opening games (seeds 0-99).
"""
