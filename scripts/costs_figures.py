"""The figures of the cost table that no recording gives, and its keys and
notes. For ``scripts/quest_costs.py``; not run on its own."""
from __future__ import annotations

import json

import costs_below
import costs_games
from costs_recordings import BANDS

from py_exodus.combat.magic import PRAYER_HEALS, healing_spells
from py_exodus.constants import MAX_PARTY_MEMBERS, VIEWPORT_TILES
from py_exodus.quest.costs import DEFAULT_PATH

MIN_SAMPLES = 10
#: By sea a guess: the turns the wind takes on a voyage of some 70 squares,
#: and the healing of its fights. The old autoplay's 100 recorded games, 46,985
#: squares sailed, had 1.3 fights in 100 squares, which cost the party 40 HP in
#: all, and shots 22 more.
#: ``fight_hp``: by dungeon level, what a fight there takes from the party in
#: hit points: 100 fights on each, a party of level 9 at full health
#: (scripts/fights_below.py, 2026-12-21). At levels 5 to 20 the same within a half.
#: ``whirlpool``: turns of searching the sea for it, the median as every other
#: figure (40 trials from Britain's bay, 2026-12-21; the longest took 1,229). A
#: party that runs short of food on a long one eats and goes back. The figures are
#: written in the table alone: change them there.
TRAVEL = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))["travel"]

#: Plain estimates, in steps, for what the recordings do not say. Searching,
#: capturing and the rest are not outings the walkthrough makes; a spell, a
#: rest or a step is a few keys, and so is ``here``, the counter of a shop in
#: the town the party is in already.
ESTIMATES = {
    "cast": 6, "dig": 150, "set_out": 400,
    "step": 1, "wait": 1, "castle": 400, "dawn": 150, "here": 10,
    "hunt": 150, "raid": 400,
    "fight": 12,
}
#: The rests: their length, and so what they heal, is the game's (quest/tree
#: rest_length, from quest/view rest_turns), never the table's. They keep an
#: outcome (what may happen meanwhile), and no steps.
RESTS = ("rest", "rest_heal", "rest_heal_town", "rest_town")
ESTIMATES |= {key: row["steps"] for key, row in costs_below.BELOW.items() if "steps" in row}  # as Autoplay 2.0 makes them
ESTIMATES |= {key: tuple(steps for steps, _n in bands.values()) for key, bands in costs_games.OUTINGS.items()}
ESTIMATES |= {key: row["steps"] for key, row in costs_below.GUESS.items()}
#: A chest in sight: the walk to it, at most half the screen across, and the
#: spell or the G.
_CHEST_WALK = VIEWPORT_TILES // 2
ESTIMATES |= {"open_cast": ESTIMATES["cast"] + _CHEST_WALK, "open_hand": ESTIMATES["step"] + _CHEST_WALK}
#: The healer the table assumes, by band: their magic, and a member's HP.
_HEALER = ((25, 300), (25, 750), (60, 1400), (99, 2200))


def _cast_heal(magic: int, hp: int) -> tuple[int, int]:
    """Casting until the magic is out: SANCTU MANI while it can be cast, then
    SANCTU, each healing its average. What it heals, in hundredths of a
    member's HP, and the steps of the spells. The turns that bring the magic
    back are the planner's (quest/tree ``refills``), not the table's."""
    left, casts, healed = magic, 0, 0.0
    for spell in healing_spells(hp):  # as badly hurt as can be
        while left >= spell.cost:
            left, casts, healed = left - spell.cost, casts + 1, healed + sum(PRAYER_HEALS[spell]) / 2
    return round(100 * healed / hp), casts * ESTIMATES["cast"]


_CAST_HEAL = [_cast_heal(magic, hp) for magic, hp in _HEALER]
ESTIMATES["cast_heal"] = tuple(steps for _healed, steps in _CAST_HEAL)
#: What one outing heals, in hundredths of a member's HP, added up over the
#: members, by band: worked out from the game's rules, not measured.
#: cast_heal: as ``_cast_heal``. A healer's heal makes one member whole, a
#: fountain every member. A rest heals all it is asked for (RESTS).
HEALED = {
    "cast_heal": tuple(healed for healed, _steps in _CAST_HEAL),
    "town": (100,) * len(BANDS),
    "fountain": (100 * MAX_PARTY_MEMBERS,) * len(BANDS),
}
#: The hunt's outing at levels 1-4, its one home, in the table the planner
#: reads and in the record (``--apply``) alike: the steps
#: from a hunt's start to its first fight, the walk there taken off, the
#: median of those that ended in one (2,173 of 2,232 hunts), measured in
#: Autoplay 2.0's own games (scripts/opening_figures.py, its ``done``, seeds
#: 0-31 at 471209c). The hunt has no patience of its own (list B, 2026-12-19):
#: its budget, a few times this, ends one where nothing comes. The band's
#: gold a step stays as the recordings give it. A median, where the other
#: rows of band 1-4 are medians of all outings (the recordings) or means
#: (OPENING).
HUNT_FIRST_FIGHT = {"steps": 48, "n": 2173}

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
#: ``gold_per_1000_steps``. Fewer than MIN_SAMPLES outings and the guess
#: stays. A rest's length is the game's (RESTS): what a measured rest did
#: (579 turns: 17 hundredths healed, 50 rations eaten, 7 poisoned and 27
#: died in 1000) is a record here, not its length.
#: A sale brought a mean 84 gold, but it stays at none: the View says that
#: there is spare gear, not what it brings. The hunt's row
#: has no steps here: its one home is HUNT_FIRST_FIGHT (a median of the
#: hunts that found a fight, where these rows are means of all outings).
PAPER_OPENING = ("hunt", "town", "rest", "rest_heal", "cast_heal", "sell")
OPENING = {
    "hunt": {"n": 4808, "gold": 33, "food": -23, "hp": -24, "exp": 4, "poisoned": 38, "died": 27,
             "hurt": 95, "rate": 495},
    "town": {"n": 1764, "steps": 70, "gold": 0, "food": -9, "hp": -21, "exp": 0, "poisoned": 20, "died": 47,
             "hurt": 79},
    "rest": {"n": 60, "steps": 13, "gold": 0, "food": -2, "hp": -7, "exp": 0, "poisoned": 0, "died": 17, "hurt": 0},
    "rest_heal": {"n": 150, "steps": 160, "gold": 0, "food": -14, "hp": 10, "exp": 0, "poisoned": 2, "died": 7,
                  "hurt": 0, "healed": 5},
    "cast_heal": {"n": 629, "steps": 7, "gold": 0, "food": 0, "hp": 33, "exp": 0, "poisoned": 2, "died": 6, "hurt": 0,
                  "healed": 15},
    "sell": {"n": 49, "steps": 58, "gold": 0, "food": -4, "hp": -76, "exp": 0, "poisoned": 0, "died": 286, "hurt": 0},
}
#: For the game on paper (py_exodus/quest/sim.py) only. ``hurt`` and ``died``
#: are by band, per 1000 outings of a ``risky`` key; the rest per 1000 tries.
PAPER = {
    "note": "Guesses for the game on paper (py_exodus/quest/sim.py); the planner never reads them. All are "
    "in 1000. hurt and died, by band: risky outings in which one member is left with a quarter of the HP or "
    "much less, or dies; died is the least, where the outcome above says less. In 60 recorded walkthrough games "
    "(2026-12-09) someone fell below a quarter in 0 to 31 outings in 1000, and died in 0 to 2. road: the same "
    "for 100 steps of walking (recorded: 0 to 2, and 0 to 0.5). weakened: times as likely with someone dead. follows: each of the others "
    "dies with the first. fails: tries that come to nothing (talk: one person not reached; explore: that part of "
    "Sosaria not looked over). castle: the "
    "last visit, besides its fails, which drive the party back.",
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
NOTE = (
    "Autoplay 2.0's cost table (py_exodus/quest/costs.py), written by "
    "scripts/quest_costs.py from the 2026-12-15 walkthrough set (100 games) "
    "and two sets of discovery games (200). Costs are steps. do: the median "
    "steps of one outing by level band (the second-lowest living member's), n "
    "the outings measured; a band with fewer than 10 takes the nearest band's "
    "figure, or a plain estimate where the recordings say nothing, and is "
    "marked guess; from: discovery marks a figure measured in discovery games "
    "(for the keys only they show, and in band 1-4 where the walkthrough has under 10). "
    "raid_short: the raids that set out for levels 1 to 3 only, which count as raids too; "
    "outcome: the median change in gold, food (all four members) and hp per "
    "outing; exp a member's mean points per outing, 100 a level, the levels "
    "of each stretch between two gains shared among the fights in it and "
    "credited to the outing each was fought in (raid, mark, mark_kings, hunt, explore, "
    "explore_dungeon, and the fight itself; towns and the rest get 0); "
    "healed what one brings to a party that is there to be healed, in "
    "hundredths of a member's HP summed over the members, worked out from the "
    "game's rules (HEALED in the script); "
    "poisoned and died are outings in 1000 in which someone was newly "
    "poisoned or died, for hunt, raid and mark taken from discovery games "
    "(risk: how many outings that is, by band). gold_per_1000_steps: the best "
    "a raid or hunt earned in the band, in Autoplay 2.0's own games. gates: where a map opens on Sosaria; sea: no walk "
    "there from the start, so a ship or a moongate. travel: way_out is the steps added for a place on Sosaria "
    "from inside Ambrosia while the hands know no way to its way out, the middle of the 8 such visits in 200 "
    "discovery games of Autoplay 2.0 from which the party came home, landing to leaving (1,498 to 1,997 turns; "
    "two more never left); the steps added "
    "for a place by sea and, where the way below ground is not known (on paper, or in "
    "a dungeon not yet seen), for each dungeon level; where it is, the planner counts "
    "the hands' own way in place of that, and its fights: fight_hp, by dungeon level, is "
    "the hit points one takes from the party (scripts/fights_below.py). from: ap2 marks the hunt "
    "at levels 1-4, the steps to its first fight in Autoplay 2.0's own games "
    "(HUNT_FIRST_FIGHT in the script). from: ap2 games marks what its outings took in 100 whole games of its own, "
    "by band (Ambrosia, exploring, talking, a fountain, a town, selling, the short raid and its gold: "
    "scripts/costs_games.py), and lighting a torch. from: ap2 games, ap2 rig, ap2 rods and ap2 trials "
    "mark the trips below ground as Autoplay 2.0 makes them (the Marks, "
    "what else a short raid brings, lighting a torch, leaving), measured in band "
    "5-9 in its real games, with the dungeon day's party, or in the day's "
    "trials, and a guess from there in the other bands (scripts/costs_below.py); "
    "what such a row brings is marked in risk, with how many outings it is from. "
    "mark is the trips to the rods of the depths, mark_kings the one to the rod of "
    "Kings: the steps they take beyond the way in, which is counted apart, as a "
    "fountain's are. A raid's and an exploration's are the whole visit's. Nobody has "
    "measured explore_depths, the levels below a dungeon's top: it has the old autoplay's "
    "whole trips to the rods of the depths, a guess in every band. "
    "from: ap2 visits marks the trip behind a town's locked doors (talk_locked, all its visits together) "
    "and the one to Dawn, played by Autoplay 2.0 from the place's own square (scripts/costs_towns.py). "
    "gate, explore_gate and dawn_gate are written from the moons' rule (world/moons), a guess in every band: "
    "the turns a gate stands open, three phases, half a round of the moons, and a whole one. "
    "ship: of 1000 outings, how many leave a ship the party can "
    "walk to and board: a hunt's from the 122 pirates fought in 48 real games of Autoplay 2.0, with ships saying how many "
    "fights that is by band (at levels 1-4 measured, with a guess in it: that a hunt's turns bring as "
    "many pirates as any others; past them the same rate, a guess) (scripts/costs_ships.py)."
)
OPENING_NOTE = (
    " from: opening marks a row measured in Autoplay 2.0's own games at "
    "levels 1-4 (OPENING in the script)."
)
