"""The hunting circuits of Sosaria (world/grounds.py, assets/data/hunting_circuits.json)."""
from __future__ import annotations

import pytest

from py_exodus.constants import START
from py_exodus.hands.chart import Chart
from py_exodus.world import grounds
from tests.quest_helpers import BRITAIN_GATE, BRITISH_GATE, YEW_GATE



@pytest.fixture(scope="module")
def full() -> Chart:
    return Chart.full()


def test_every_ground_has_a_way(full):
    """Every waypoint of every circuit is land the party can walk to from
    where it begins, and no gate. (A hunt by Fawn once walked to the one
    square of its "ground", across the water from the town, and failed
    there: no way.)"""
    mass = grounds.landmass(full, START)
    gates = set(grounds.gates(full, mass))
    for ground in grounds.circuits():
        assert len(set(ground.waypoints)) > 1, ground.name
        assert set(ground.waypoints) <= mass - gates, ground.name


def test_the_default_circuit_is_the_one_by_britain_and_yew():
    """The first, and the nearest to Lord British's castle, Britain and Yew."""
    default = grounds.circuits()[0]
    assert default.kind == "ground"
    assert {"Britain", "Yew"} <= set(default.towns)
    for gate in (BRITISH_GATE, BRITAIN_GATE, YEW_GATE):
        assert grounds.circuit(gate) == default


def test_every_circuit_is_the_nearest_to_some_town():
    """Grey's plains to Grey; the inlet to Death Gulch, the town the planner
    comes to once it has set the hunt aside by the three nearer ones. The one
    along the coast is no town's: a party that needs a ship walks it."""
    by = {gate: grounds.circuit(gate).name for gate in ((7, 44), (56, 31), BRITISH_GATE)}
    assert by[7, 44] == "Grey's plains" and by[56, 31] == "The inlet"
    assert set(by.values()) == {ground.name for ground in grounds.circuits() if ground.kind == "ground"}
    assert [ground.name for ground in grounds.circuits() if ground.kind == "coast"] == ["The north and east coasts"]
