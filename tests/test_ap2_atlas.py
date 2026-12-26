"""How far the games of a batch got (scripts/ap2_atlas.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ap2_atlas  # noqa: E402

from py_exodus.quest.view import AMBROSIA  # noqa: E402


def game(seed, how, until, had, ship=None, level=5):
    """A game with a state every 100 turns: it hunts till turn 500, then raids."""
    states = [{"kind": "state", "turn": t, "way": "hunt" if t < 500 else "raid", "level": [1 if t < 300 else level] * 4}
              for t in range(0, until, 100)]
    sails = [{"kind": "place", "turn": 600, "at": [AMBROSIA, 1, 1, 0]}] * (until > 600)
    end = {"kind": "end", "seed": seed, "end": how, "turn": until, "had": had, "ship": ship, "level": [level] * 4, "gold": [10] * 4}
    return [*states, *sails, end]


WON = game(1, "reached", 1000, {"mark:kings": 400, "win": 1000}, ship=200)
LOST = game(2, "dead", 550, {}, level=4)


def test_a_games_milestones_come_in_the_order_it_had_them():
    assert ap2_atlas.milestones(WON) == {"ship": 200, "all at level 5": 300, "mark:kings": 400, "Ambrosia": 600, "win": 1000}
    assert ap2_atlas.milestones(LOST) == {}


def test_a_stretch_says_what_the_party_was_doing():
    slowest = max(ap2_atlas.stretches(WON), key=lambda s: s["turns"])
    assert (slowest["from"], slowest["to"], slowest["turns"]) == ("Ambrosia", "win", 400)
    assert slowest["ways"] == {"raid": 4}
    (whole,) = ap2_atlas.stretches(LOST)  # one that ends with the game, not at a milestone
    assert (whole["from"], whole["to"], whole["ways"]["hunt"]) == ("the start", "dead", 5)


def test_the_atlas_tells_of_the_batch():
    text = ap2_atlas.atlas([WON, LOST], slow=1, one_by_one=True)
    assert "2 games, 1 won, median turn 1,000" in text
    assert "seed 2: dead at 550, 550 after the start; hunt 83%, raid 17%" in text
    assert text.count("turns from") == 1 and "\n    1  reached" in text and "\n    2  dead" in text
