"""The clue table's one home (py_exodus/quest/clues.py, assets/data/clues.json):
the same table as the old autoplay's but for what is only noted, read the same way, and every fact told
somewhere in the game."""
from functools import cache

import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import discovery
from py_exodus.quest import clues
from py_exodus.screens.town import _LB_REFUSALS
from py_exodus.special_commands import VISION
from py_exodus.world.dungeon import TIME_LORD_VISION
from py_exodus.world.loader import load_map


@cache
def every_line_of_the_game() -> tuple[str, ...]:
    """Each person's, each pub's and oracle's, each writing, Lord British's,
    the Time Lord's and the circle's vision: from the game's own data."""
    assets = AssetManager()
    assets.load_definitions()
    lines = []
    for map_id, land in sorted(assets.map_defs.items()):
        if land.map_type == "city":
            lines += [n.conversation for n in load_map(map_id, assets).npcs if n.conversation]
        elif land.map_type == "dungeon":
            lines += [text for text in load_map(map_id, assets).level_texts if text]
    for name in ("TAVERNINFO", "ORACLEINFO"):
        lines += [i.description for i in assets.vendor_classes[name].vendors[0].items if i.description]
    lines += [_LB_REFUSALS["mark"], TIME_LORD_VISION, VISION]
    return tuple(dict.fromkeys(lines))


def test_the_clue_table_is_the_old_autoplays():
    """But for the clues of the notebook alone, which nothing is done about."""
    notes = {f: note for f, note in discovery.FACT_NOTES.items() if f not in discovery.NOTED}
    assert clues.NOTES == notes and list(clues.NOTES) == list(notes)
    assert clues.FACTS == tuple(notes)
    acted_on = tuple(c for c in discovery.CLUES if not discovery.NOTED.keys() >= set(c[1]))
    assert tuple((f, tuple(facts)) for f, facts in clues.CLUES) == acted_on


@pytest.mark.parametrize("line", every_line_of_the_game())
def test_every_line_gives_its_facts(line):
    told = list(dict.fromkeys(f for _, facts in clues.read(line) for f in facts))  # each once, in the table's order
    assert told == [f for f in discovery.learn(discovery.new_notebook(), line, "") if f not in discovery.NOTED]


def test_a_line_the_log_broke_is_still_read():
    assert clues.read("THE ONE WAY IS LOVE, SOL,\n  MOONS & DEATH, ALL ELSE FAILS.") == [
        ("WAY IS LOVE, SOL, MOONS & DEATH", ("card_order",))
    ]


def test_all_the_lines_together_tell_every_fact():
    told = {f for line in every_line_of_the_game() for _, facts in clues.read(line) for f in facts}
    assert sorted(set(clues.FACTS) - told) == []
