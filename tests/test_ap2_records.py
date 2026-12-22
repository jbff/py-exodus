"""What watch_ap2.py records of the light on a visit to a dungeon."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ap2_records  # noqa: E402
from py_exodus.screens.dungeon_screen import DungeonScreen  # noqa: E402


class _Inside(DungeonScreen):
    def __init__(self):  # only what the record reads
        self.map_id, self.state = 17, SimpleNamespace(torchtime=0, is_torch_on=False)


def _visit(monkeypatch, *steps):
    """A visit of one turn for each of ``steps``: (torches held, lit) after it."""
    party = SimpleNamespace(moves=100, torches=steps[0][0])
    monkeypatch.setattr(ap2_records, "_party", lambda p: {
        "turn": p.moves, "level": 5, "gold": 0, "food": 0, "hp": [1], "exp": [0], "poisoned": [False], "alive": [True]})
    player = SimpleNamespace(planner=SimpleNamespace(errands=[SimpleNamespace(way="raid")]))
    inside, visits = _Inside(), ap2_records.Visits(party, player)
    inside.state.is_torch_on = steps[0][1]
    sm = SimpleNamespace(screen_stack=[inside])
    visits.look(sm, 0)
    for torches, lit in steps[1:]:
        visits.look(sm, 0)  # frames with no turn count nothing
        party.moves += 1
        party.torches, inside.state.is_torch_on = torches, lit
        visits.look(sm, 0)
    sm.screen_stack = []
    visits.look(sm, 0)
    return visits.done[0]


def test_a_visit_with_light_enough(monkeypatch):
    v = _visit(monkeypatch, (3, True), (3, True), (2, True))
    assert (v["torches"], v["torches_left"], v["turns"], v["dark"], v["dark_none"], v["none_at"]) == (3, 2, 2, 0, 0, None)


def test_dark_turns_with_a_torch_held_and_with_none_are_told_apart(monkeypatch):
    v = _visit(monkeypatch, (1, False), (1, False), (0, True), (0, False), (0, False))
    assert (v["dark"], v["dark_none"], v["none_at"]) == (3, 2, 2)


def test_the_light_by_way(monkeypatch):
    visits = [_visit(monkeypatch, (1, True), (0, False)), _visit(monkeypatch, (2, True), (2, True))]
    assert ap2_records.light(visits) == [
        "raid: 2 visits, 1 out of torches; torches in 1.5, burnt 0.5 (most 1); "
        "turns 1, dark 0.5 (50%), 0.5 of them with no torch"]
