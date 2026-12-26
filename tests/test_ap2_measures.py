"""The report on Autoplay 2.0's settings (scripts/ap2_measures.py): what an
outing's own turns are, and that every setting is in its list."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ap2_measures  # noqa: E402

from py_exodus.quest import tree  # noqa: E402

DOC = (ROOT / "docs" / "analysis" / "ap2-tunables.md").read_text(encoding="utf-8")


def outing(way, **what):
    return {"kind": "outing", "way": way, "level": 1, "result": "done", "at": [0, 44, 20, 0], "until": 90, "keys": 70, "turns": 50, **what}


def batch(folder, *rows, end="reached", seed=1):
    last = {"kind": "end", "seed": seed, "end": end, "turn": 1000, "trips": []}
    (folder / f"seed{seed:03}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (*rows, last)))
    return ap2_measures.Games([folder])


def test_an_outings_own_turns_are_without_the_way_there(tmp_path):
    town = outing("grocer", spot=[5, 9, 9, 0], walk=30, door=45, door_turns=35)
    counter = outing("grocer", spot=[5, 9, 9, 0], at=[5, 1, 1, 0], walk=10)
    hunt = outing("hunt", spot=[0, 48, 23, 0], walk=20)
    never = outing("grocer", spot=[5, 9, 9, 0], walk=30)
    rest = outing("rest")
    shrine = outing("ambrosia_cards", spot=[0, 12, 5, 0], turn=0)
    landing = {"kind": "place", "turn": 60, "at": [ap2_measures.AMBROSIA, 6, 6, 0]}
    games = batch(tmp_path, town, counter, hunt, never, rest, shrine, landing)
    assert [ap2_measures.own_turns(o) for o in games.outings] == [15, 40, 30, None, 50, 30]


def test_the_report_sets_the_measure_beside_the_setting(tmp_path):
    games = batch(tmp_path, *[outing("hunt", spot=[0, 48, 23, 0], walk=20, estimate=68, gold=100, exp=2) for _ in range(30)])
    text = ap2_measures.report(games, "walk")
    now = ap2_measures.COSTS.do("hunt", 1)
    assert "walk: 1 games, 1 won, 0 wiped" in text
    assert f"| hunt, to level 4 | {now} | 30 | 30 | 30 |" in text


def test_older_batches_and_unended_games_do_not_break_it(tmp_path):
    (tmp_path / "seed002.jsonl").write_text('{"kind": "state", "turn": 0}\n{"kind": "en')
    games = batch(tmp_path)
    assert games.n == 1 and "written down before" in ap2_measures.report(games, "old")


def test_every_line_of_the_tree_and_number_of_the_planner_is_in_the_list():
    source = (ROOT / "py_exodus" / "quest" / "planner.py").read_text(encoding="utf-8")
    numbers = re.findall(r"[A-Z_]{4,}", " ".join(re.findall(r"^([A-Z_, ]+) = [\d(]", source, re.M)))
    assert numbers and not [name for name in (*tree.LINES, *numbers) if f"`{name}`" not in DOC]


def test_the_game_reads_none_of_it():
    """The records only look: nothing of the game or its player knows them."""
    for path in (ROOT / "py_exodus").rglob("*.py"):
        assert not re.search(r"import ap2_|from ap2_|scripts\.ap2", path.read_text(encoding="utf-8")), path
