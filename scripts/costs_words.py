"""The words of the cost table (assets/data/quest_costs.toml): what each
errand is, and where its figures come from; and how the file is written.

Not run on its own. ``scripts/quest_costs.py`` writes the file with it. A
figure measured anew may need its words here changed too.
"""
from __future__ import annotations

from typing import Any

from py_exodus.quest.costs import EFFECTS

HEADER = """\
What Autoplay 2.0's errands cost and bring. The program that reads it is py_exodus/quest/costs.py,
and docs/autoplay-2-data.md explains it too.

To change a price, change its number. Play only reads this file. scripts/quest_costs.py, which
measures the prices, writes it anew, comments and all, so running that replaces what was changed
here; the comments are in scripts/costs_words.py.

A slip in a name, or one left out, stops the program with an error that says where.
"""

ERRANDS = """\
Each line is one trip, by the party's level: that of its second-lowest living member.

  turns      the game's turns it takes, once there: the walk is added from the map. A step is
             a turn, a sale at a counter is one too, and the rounds of a fight are none
  counted    how many trips "turns" was measured from; with fewer than 10 it is a guess
  packed     for long visits: the turns to pack food for, on Sosaria and off it. Off it the
             party eats a quarter as much. More than most visits take, so that few run short
  gold       gold gained, or spent if below 0
  exp        experience for each member: 100 make a level
  food, hp   food and hit points gained or lost, all four members together
  healed     hit points healed, in percent of one member's: 400 is all four made whole
  ship       trips in 1,000 that leave the party a ship
  poisoned   trips in 1,000 in which somebody was poisoned
  died       trips in 1,000 in which somebody died

What is left out is 0. Food matters to the planner on shopping trips only. It doesn't look at hp,
poisoned or died: they are for the game on paper (scripts/quest_paper.py).

"Its own games" are 600 whole games of Autoplay 2.0 (2026-12-26), 100 each of three kinds of party,
in Walkthrough and in Discovery. "Autoplay 1.0's" are 300 recorded games of the old one
(2026-12-15), which played otherwise. Turns are the median trip's, and so is what a trip brings,
but for exp, which is the mean.
"""

#: Every errand, in the order of the file, under its heading.
WORDS: dict[str, dict[str, str]] = {
    "Gold and experience": {
        "hunt": """\
Fighting on Sosaria, one round of it, with the chests its fights leave. All means, not medians:
the party hunts again and again until it has enough.
Measured in its own games, all but "ship": that was counted at levels 1 to 4 (118 pirates fought
on foot in 48 games), and is a guess above.""",
        "raid": """\
A raid on a whole dungeon for its gold, from going in to coming out. Where the party knows the
dungeon, the planner works the turns and the gold out from the chests it knows, scaled to these.
Turns, gold and exp: measured in its own games. The rest: Autoplay 1.0's raids.""",
        "raid_short": """\
A raid on the top levels of a dungeon only.
Turns, packed and gold: measured in its own games. The rest: 30 trial raids at levels 5 to 9, and a
guess from them at the others.""",
        "open_cast": """\
Opening a chest with the spell. The turns its magic takes to come back are added by the planner.
Measured in its own games.""",
        "open_hand": """\
Opening a chest by hand. The gold in it is the game's rule, not a figure here.
Measured in its own games.""",
        "fight": """\
Going for a pirate or dragon in sight and fighting it.
Turns: measured in its own games. The rest: Autoplay 1.0's fights.""",
    },
    "In town": {
        "town": """\
A visit to a town, from its gate and back: to a shop, a healer or Lord British. What is paid at the
counter is added by the planner, from the shop's own prices.
Turns: measured in its own games. Healed: the game's rule, one member made whole. The rest:
Autoplay 1.0's visits.""",
        "here": """\
The same for a party that is in the town already: what the counter takes, beside the walk to it.
Measured in its own games.""",
        "sell": """\
A visit to a town to sell spare gear. What it brings in gold is not known beforehand, so it is 0.
Turns: measured in its own games. The rest: a guess.""",
        "talk": """\
Going round a town to hear what its people know.
Turns: measured in its own games. The rest: Autoplay 1.0's.""",
        "talk_locked": """\
Talking to those behind a town's locked doors, all the visits it takes together.
Turns and packed: measured in its own games. The rest: 20 trials for each line from level 5 on, and
a guess below.""",
        "dawn": """\
The trip to Dawn: the wait for the town to appear, the wizard, and the way out.
Turns and packed: measured in its own games. The rest: 10 trials for each line from level 10 on,
and a guess below.""",
    },
    "Getting well": {
        "cast_heal": """\
Casting healing spells. The turns for the magic to come back are added by the planner.
Turns: measured in its own games. Healed: worked out from the game's spells.""",
        "cast": """\
Casting a cure, or raising the dead.
Measured in its own games.""",
        "fountain": """\
Drinking at a dungeon's fountain, besides the way to it.
Turns: measured in its own games. Healed: the game's rule, everybody made whole.""",
        "rest": """\
Resting until the magic is back. It has no turns here: how long it takes, and what it heals, is the
game's rule. That nothing happens meanwhile is a guess.""",
        "rest_heal": """\
Resting until healed. The same.""",
    },
    "Below ground": {
        "explore_dungeon": """\
Looking over the top levels of a dungeon, from going in to coming out.
Turns: measured in its own games. The rest: Autoplay 1.0's.""",
        "explore_depths": """\
Looking over the levels below the top, all the visits to one dungeon together.
Turns: measured in its own won games of Discovery, one figure for all levels (1,587 dungeons). The
rest: a guess, from Autoplay 1.0's trips to the rods.""",
        "mark": """\
Touching the rod of Fire, of Force or of the Snake. The turns are those besides the way in and out,
which the planner counts itself.
Turns: measured in its own games. The rest, for the whole visit: 90 trials at levels 5 to 9, and a
guess from them at the others.""",
        "mark_kings": """\
The same for the rod of Kings, which is near the top.
Turns: measured in its own games. The rest: 30 trials at levels 5 to 9, and a guess from them at the
others.""",
        "leave": """\
Walking out of a dungeon.
Measured in its own games.""",
        "light_torch": """\
Lighting a torch.
Measured in its own games.""",
    },
    "Finding out, and the end of the quest": {
        "explore": """\
Looking for new land, on foot or by ship, one stretch of it.
Turns and packed: measured in its own games. The rest: Autoplay 1.0's.""",
        "dig": """\
Digging for the Exotics, once at the place.
Measured in its own games.""",
        "ambrosia": """\
A visit to Ambrosia, for the stats or for the Cards. The gold is what it gives at the shrines.
Turns and packed: measured in its own games. The rest: Autoplay 1.0's visits.""",
        "set_out": """\
Sailing up to the Castle of Death, once by it.
Measured in its own games.""",
        "castle": """\
The Castle of Death, inside.
Measured in its own games.""",
    },
    "The game's own rules": {
        "step": """\
What takes a turn where the party stands: readying gear, sharing out food, a step aside, a bribe.""",
        "gate": """\
The wait for a moongate to a place the party knows: the turns one stands open, three phases of the
moons.""",
        "explore_gate": """\
The wait for a moongate to a place not known yet, and the step through: half a round of the moons.""",
    },
}
#: The notes of the other parts: of each as a whole, and of its lines.
GOLD = """\
What gold is worth: the most a party earns in 1,000 turns, by its level. A price in gold is turned
into turns by it. To level 4 that is a hunt, to level 9 a short raid, and above it a long one.
Measured in its own games.
"""
GATES = """\
Where each map opens on Sosaria, by the map's number, and whether the way there is by sea: "sea" is
true where nobody can walk to it from the start, but goes by ship or moongate. Read from the game's
maps. Ambrosia's is where the whirlpool is first looked for.
"""
TRAVEL = {
    "": "What is added to the walk on the map.\n",
    "sea": "Turns for a place by sea. A guess: the wind, and healing after the fights.",
    "whirlpool": "Turns to find the whirlpool, on a trip to Ambrosia. Measured in 47,918 searches: some 85\nto 90 in 100 took no longer, and the median was 170.",
    "way_out": "Turns from inside Ambrosia to Sosaria, while no way out is known. Measured: the middle\nof 8 such visits in 200 games of Discovery.",
    "level": "Turns for each dungeon level, where the way down is not known. A guess.",
    "fight_hp": "Hit points a fight takes from the party, on dungeon levels 1 to 8. Measured: 100 fights on\neach, at level 9 (scripts/fights_below.py), and for levels 6 to 8 whole games.",
}
PAPER = {
    "": """\
Guesses for the game on paper only (scripts/quest_paper.py, py_exodus/quest/sim.py). The planner
never reads them. All but "weakened" are chances in 1,000.
""",
    "risky": "The errands that are dangerous.",
    "hurt": "On one of them, a member is left with a quarter of the HP or much less: for each of the four\nranges of levels. In 60 recorded games it was 0 to 31.",
    "died": "On one of them, a member dies. It is the least: an errand's own \"died\" counts if it is more.\nIn 60 recorded games it was 0 to 2.",
    "road_hurt": "The same two for 100 steps of walking. Recorded: 0 to 2, and 0 to 0.5.",
    "weakened": "Times as likely with someone dead.",
    "follows": "Each of the others dies with the first.",
    "fails": "Tries that come to nothing. For \"talk\": one person not reached. For \"explore\": that part of\nSosaria not looked over.",
    "castle": "The last visit, besides its fails, which drive the party back.",
    "opening": "Measured in the real game at levels 1 to 4 (OPENING in scripts/costs_figures.py): an errand of\nthese is risky there with these chances, the way there included.",
}
_RULE = "# " + "=" * 96


def _comment(text: str) -> str:
    return "".join(f"# {line}".rstrip() + "\n" for line in text.strip("\n").split("\n"))


def _heading(title: str) -> str:
    return f"\n\n{_RULE}\n# {title}\n{_RULE}\n"


def _value(x: Any) -> str:
    if isinstance(x, dict):
        return "{ " + ", ".join(f"{k} = {_value(v)}" for k, v in x.items()) + " }"
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(map(_value, x)) + "]"
    if isinstance(x, bool):
        return str(x).lower()
    return f'"{x}"' if isinstance(x, str) else str(x)


def _lines(rows: dict[str, dict]) -> str:
    """One line to a band, each figure under its like. One that is 0 in
    every band is left out."""
    fields = [f for f in ("turns", "counted", "packed", *EFFECTS) if any(row.get(f) for row in rows.values()) or f == "counted" and f in next(iter(rows.values()))]
    said = {label: [f"{f} = {_value(row.get(f, 0))}" for f in fields] for label, row in rows.items()}
    wide = [max(len(row[i]) for row in said.values()) for i in range(len(fields))]
    name = max(len(label) for label in rows) + 2
    out = ""
    for label, row in said.items():
        cells = " ".join(f"{cell + ',':{w + 1}}" for cell, w in zip(row[:-1], wide)) + (" " if row[1:] else "")
        body = f"{{ {cells}{row[-1]:{wide[-1]}} }}" if row else "{}"
        guess = "  # turns: a guess" if rows[label].get("counted", 10) < 10 else ""
        out += f'{_value(label):{name}} = {body}{guess}\n'
    return out


def _part(name: str, rows: dict[str, Any], words: dict[str, str]) -> str:
    """A part of plain lines, each with its note over it."""
    out = _comment(words[""]) + f"[{name}]\n"
    for key, x in rows.items():
        out += (_comment(words[key]) if key in words else "") + f"{key} = {_value(x)}\n"
    return out


def write(data: dict[str, Any], more: str = "", names: dict[str, str] | None = None) -> str:
    """The file of ``data``. ``more``: a note under the header. ``names``:
    each map's, by its number."""
    listed = [key for group in WORDS.values() for key in group]
    if sorted(listed) != sorted(data["errands"]):
        raise ValueError(f"errands with no words, or words with no errand: {sorted({*listed} ^ {*data['errands']})}")
    out = _comment(HEADER) + (("#\n" + _comment(more)) if more else "")
    out += "\n# The ranges of levels the figures are given for.\n" + f"bands = {_value(data['bands'])}\n"
    out += _heading("The errands") + _comment(ERRANDS)
    for title, group in WORDS.items():
        out += f"\n\n# ---- {title} ----\n"
        for key, words in group.items():
            out += "\n" + _comment(words) + f"[errands.{key}]\n" + _lines(data["errands"][key])
    out += _heading("Gold in turns") + _comment(GOLD) + "[gold_per_1000_turns]\n"
    out += "".join(f"{_value(label):7} = {rate}\n" for label, rate in data["gold_per_1000_turns"].items())
    out += _heading("The way there") + "\n" + _part("travel", data["travel"], TRAVEL)
    out += "\n" + _comment(GATES) + "[gates]\n"
    for number, gate in data["gates"].items():
        out += f"{number:2} = {_value(gate)}" + (f"  # {names[number]}" if names else "") + "\n"
    return out + _heading("The game on paper") + _part("paper", data["paper"], PAPER)
