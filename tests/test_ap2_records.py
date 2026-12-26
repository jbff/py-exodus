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
        self.map_id, self.state = 17, SimpleNamespace(torchtime=0, is_torch_on=False, z=0)


def _visit(monkeypatch, *steps):
    """A visit of one turn for each of ``steps``: (torches held, lit) after it."""
    party = SimpleNamespace(moves=100, torches=steps[0][0])
    monkeypatch.setattr(ap2_records, "_party", lambda p: {
        "turn": p.moves, "level": 5, "gold": 0, "food": 0, "hp": [1], "max": [1], "exp": [0], "poisoned": [False], "alive": [True]})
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


class _Land(ap2_records.OverworldScreen):
    def __init__(self, party):  # only what the record reads
        self.party, self.game_map, self.text_log = party, SimpleNamespace(id=0), SimpleNamespace(lines=["East"])
        self.creatures = [{"tile_name": "Pirate", "x": 3, "y": 5}]


def test_a_new_map_and_a_blow_are_told_but_not_hunger_or_a_fight(monkeypatch):
    member = SimpleNamespace(hp=100, food=40, is_disabled=lambda: False)
    party = SimpleNamespace(moves=7, x=5, y=5, members=[member])
    land, marches = _Land(party), ap2_records.Marches(party)
    sm = SimpleNamespace(screen_stack=[land])
    assert [(kind, row["at"], row["food"]) for kind, row in marches.look(sm)] == [("place", (0, 5, 5, 0), 40)]
    member.hp -= ap2_records.STARVING_HURT + ap2_records.POISON_HURT
    assert marches.look(sm) == []
    member.hp -= 30
    (kind, row), = marches.look(sm)
    assert (kind, row["lost"], row["said"], row["shooters"]) == ("blow", [30], "East", ["pirate"])
    fight = object.__new__(ap2_records.CombatScreen)
    sm.screen_stack = [land, fight]
    member.hp -= 30
    assert marches.look(sm) == []
    sm.screen_stack = [land]
    assert marches.look(sm) == []


def test_a_drink_is_told_once_by_what_the_fountain_says():
    party = SimpleNamespace(moves=7, x=5, y=5, members=[])
    land, marches = _Land(party), ap2_records.Marches(party)
    sm = SimpleNamespace(screen_stack=[land])
    marches.look(sm)
    land.text_log.lines.append("HOW WONDERFUL!")
    assert [(kind, row["fountain"]) for kind, row in marches.look(sm)] == [("drink", "fountain_heal")]
    assert marches.look(sm) == []
