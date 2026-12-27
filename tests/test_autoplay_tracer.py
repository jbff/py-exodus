"""Autoplay tracer, headless batch runner and atlas."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay.party_gen import STANDARD_PARTIES
from py_exodus.autoplay.tracer import RunTracer

_ATLAS = Path(__file__).resolve().parent.parent / "scripts" / "autoplay_atlas.py"


def _atlas():
    spec = importlib.util.spec_from_file_location("autoplay_atlas", _ATLAS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_batch_run_seed_writes_a_readable_trace(tmp_path):
    res = batch.run_seed(3, tmp_path, max_steps=400)
    assert res["outcome"] == "STEP_CAP@400"
    rows = _atlas().read_rows(tmp_path / "trace_3.jsonl.gz")
    assert rows[0]["t"] == "start" and rows[0]["seed"] == 3
    assert rows[-1]["t"] == "end" and rows[-1]["outcome"] == "STEP_CAP@400"
    states = [r for r in rows if r["t"] == "s"]
    assert states and all(r["goal"] for r in states)
    assert {"hp", "st", "food", "marks", "cards", "exo", "transport"} <= set(states[0])


def test_trace_names_the_party(tmp_path):
    """User 2026-12-07: a trace says who played it (and, until the Death
    Gulch raid mode went on 2026-12-09, how)."""
    batch.run_seed(3, tmp_path, max_steps=50)
    rows = _atlas().read_rows(tmp_path / "trace_3.jsonl.gz")
    parties = [r for r in rows if r["t"] == "party"]
    assert len(parties) == 1 and rows[1] is parties[0]
    row = parties[0]
    assert "raid" not in row
    assert [(m["name"], m["race"], m["class"]) for m in row["members"]] == [
        (name, race.lower(), prof.lower()) for name, _s, race, prof, *_ in STANDARD_PARTIES["1.0"]
    ]
    assert {"sex", "lv", "str", "dex", "int", "wis"} <= set(row["members"][0])


def test_batch_is_seed_reproducible(tmp_path):
    a = batch.run_seed(5, tmp_path / "a", max_steps=600)
    b = batch.run_seed(5, tmp_path / "b", max_steps=600)
    assert (a["lv"], a["gold"]) == (b["lv"], b["gold"])


def test_tracer_is_inert_until_activated(tmp_path):
    t = RunTracer(enabled=False, seed=1, out_dir=tmp_path)
    t.record_step(None, None)  # never touches the state machine while inert
    t.end("QUIT")
    assert t.path is None and not list(tmp_path.iterdir())


def test_a_trace_that_cannot_be_written_leaves_the_tracer_inert(tmp_path, capsys):
    """A file where the trace folder should be: activate() must not raise,
    the tracer stays off with no path, and it says so once."""
    blocker = tmp_path / "traces"
    blocker.write_text("not a folder")
    t = RunTracer(enabled=True, seed=1, out_dir=blocker)
    assert not t.enabled and t.path is None
    t.activate()  # F9 again
    t.record_step(None, None)
    t.end("QUIT")
    assert capsys.readouterr().err.count("no trace") == 1


def test_batch_seed_without_a_writable_trace_is_reported_not_played(tmp_path):
    blocker = tmp_path / "out"
    blocker.write_text("not a folder")
    assert batch.run_seed(1, blocker, max_steps=50)["outcome"] == "CRASHED@0"


def test_atlas_classifies_wipe_in_combat_and_oscillation():
    atlas = _atlas()
    base = {"lv": [5, 5, 5, 5], "marks": "K---", "cards": "----", "exo": 0, "st": "GGGG",
            "food": [100] * 4, "scr": "Overworld", "map": 0, "x": 1, "y": 1, "goal": "GRIND_AND_LEVEL"}
    rows = [{"t": "start", "seed": 9}]
    for i, tr in enumerate(["foot", "ship", "foot", "ship", "foot", "ship", "foot", "ship"]):
        rows.append({**base, "t": "s", "step": 10 + i, "transport": tr})
    rows.append({**base, "t": "combat_start", "step": 30, "creatures": ["pirate"], "transport": "ship"})
    rows.append({"t": "end", "outcome": "WIPED@40", **base})
    a = atlas.analyze(rows)
    assert a["kind"] == "WIPED"
    assert a["cause"] == "combat:pirate@sea"
    assert a["flips"] >= 5
    assert a["furthest"] == "on a ship"


def test_snapshot_logs_each_members_marks():
    from py_exodus.autoplay.tracer import party_snapshot

    p = batch.build_party()
    for m in p.members:
        m.marks = [1, 1, 0, 1]
    p.members[2].marks = [1, 0, 0, 1]
    snap = party_snapshot(p)
    assert snap["marks"] == "KF-O"
    assert snap["mk"] == ["KF-O", "KF-O", "K--O", "KF-O"]


def test_combat_start_logs_the_map_fought_on(tmp_path):
    from types import SimpleNamespace

    p = batch.build_party()
    t = RunTracer(enabled=True, seed=1, out_dir=tmp_path)
    rows = []
    t._emit = rows.append
    dungeon = type("DungeonScreen", (), {})()
    dungeon.party, dungeon.state = p, SimpleNamespace(x=3, y=4, z=2, dmap=SimpleNamespace(id=17))
    combat = type("CombatScreen", (), {})()
    combat.party, combat.game_map, combat.arena = p, SimpleNamespace(id=0), SimpleNamespace(monsters=[])
    for scr in (dungeon, combat):
        t.record_step(SimpleNamespace(current_screen=scr), key=None, goal="X")
    assert [r["map"] for r in rows if r["t"] == "combat_start"] == [17]


def test_standing_still_writes_repeat_rows(tmp_path):
    """A stall is visible: on the same tile, an 'r' row with the key and
    why whenever they change, then every 100 repeats."""
    from types import SimpleNamespace

    p = batch.build_party()
    t = RunTracer(enabled=True, seed=1, out_dir=tmp_path)
    rows = []
    t._emit = rows.append
    ow = type("OverworldScreen", (), {})()
    ow.party, ow.game_map = p, SimpleNamespace(id=13)
    sm = SimpleNamespace(current_screen=ow)
    for _ in range(201):
        t.record_step(sm, key=32, goal="X", why="pass")
    t.record_step(sm, key=1, goal="X", why="other")
    reps = [(r["n"], r["key"]) for r in rows if r["t"] == "r"]
    assert reps == [(1, 32), (100, 32), (200, 32), (1, 1)]


def test_state_and_still_rows_carry_the_game_turn(tmp_path):
    """User reports name turns (party.moves); trace_20261125-184644 had no
    turn field, so its stalls could only be matched by estimate. Every 's'
    and 'r' row carries ``moves``."""
    res = batch.run_seed(3, tmp_path, max_steps=400)
    assert res["outcome"] == "STEP_CAP@400"
    rows = _atlas().read_rows(tmp_path / "trace_3.jsonl.gz")
    for kind in ("s", "r"):
        sel = [r for r in rows if r["t"] == kind]
        assert sel, kind
        assert all(isinstance(r.get("moves"), int) for r in sel), kind
    moves = [r["moves"] for r in rows if r["t"] in ("s", "r")]
    assert moves == sorted(moves) and moves[-1] > moves[0]


def test_note_is_inert_while_tracing_is_off(tmp_path):
    """The controller notes every trip it plans; with tracing off nothing
    is written and nothing is opened."""
    t = RunTracer(enabled=False, seed=1, out_dir=tmp_path)
    t.note("trip", {"dest": "town", "cost": 3.0, "legs": []})
    assert t.path is None and not list(tmp_path.iterdir())


def test_note_writes_its_own_row(tmp_path):
    out = tmp_path / "t.jsonl.gz"
    t = RunTracer(enabled=True, seed=1, out_path=out)
    t.note("trip", {"dest": "shrine", "cost": 12.5, "legs": [("FOOT", (4, 7), "ARRIVE")]})
    t.note("trip", {"dest": "exodus", "found": False})
    t.end("QUIT")
    rows = _atlas().read_rows(out)
    assert [r for r in rows if r["t"] == "trip"] == [
        {"t": "trip", "step": 0, "moves": 0, "dest": "shrine", "cost": 12.5,
         "legs": [["FOOT", [4, 7], "ARRIVE"]]},
        {"t": "trip", "step": 0, "moves": 0, "dest": "exodus", "found": False},
    ]
    assert rows[-1]["t"] == "end"


def test_batch_trace_records_the_trips_autoplay_plans(tmp_path):
    """The batch tracer (and --trace, which hands the controller the same
    RunTracer) gets a ``trip`` row for each trip autoplay plans."""
    batch.run_seed(1, tmp_path, max_steps=400)
    rows = _atlas().read_rows(tmp_path / "trace_1.jsonl.gz")
    trips = [r for r in rows if r["t"] == "trip"]
    assert trips, "no trip rows"
    assert all({"dest", "step", "moves"} <= set(r) for r in trips)
    assert any("legs" in r for r in trips)


def test_random_party_batch_smoke(tmp_path):
    res = batch.run_seed(seed=7, out_dir=tmp_path, max_steps=400, random_party=True)
    assert res["outcome"] == "STEP_CAP@400"
