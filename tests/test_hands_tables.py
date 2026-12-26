"""What the map in the head keeps worked out, for speed (Chart.table,
levels.Tables): after any change it is what a new map would work out."""
from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SIZE, SOSARIA, Transport
from py_exodus.hands import below, route
from py_exodus.hands.chart import Chart
from py_exodus.hands.levels import Levels
from py_exodus.world.map import DungeonTile
from tests.play_driver import PlaySession

BRITISH, PERINIAN = MAP_NAME_TO_ID["BRITISH"], MAP_NAME_TO_ID["PERINIAN"]
BEGINS = (1, 1, 0, "east")
MEMBERS = tuple(SimpleNamespace(alive=True, disarm=40) for _ in range(4))


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def _tables(chart, map_id):
    crafts = [chart.open_squares(map_id, craft) for craft in Transport]
    ground = [route._ground(chart, map_id, Transport.FOOT, marks) for marks in (set(), {"fire", "force"})]
    return crafts, ground, chart.locked_squares(map_id), chart.burning_squares(map_id), chart._steps(map_id, {(30, 30)})


@pytest.mark.parametrize("map_id", [SOSARIA, BRITISH])
def test_the_charts_tables_stay_true(assets, map_id):
    rng, chart = random.Random(5), Chart.full(assets)
    kinds = [t for t in assets.tile_defs_by_name.values() if t.burns or t.throws or t.rule in ("energy", "locked_door")]
    names = [t.name for t in kinds] + ["grass", "water"] * len(kinds)
    assert {"energy", "locked_door"} <= {t.rule for t in kinds} and any(t.burns for t in kinds)
    _tables(chart, map_id)
    for _ in range(8):
        for _ in range(40):
            chart._put(map_id, rng.randrange(SIZE), rng.randrange(SIZE), rng.choice(names))
        assert _tables(chart, map_id) == _tables(Chart.from_dict(chart.to_dict(), assets), map_id)


def test_the_levels_tables_stay_true(assets):
    def ways(levels):
        costs = {at: cost for cost, at, _ in below.spread(levels, PERINIAN, BEGINS, MEMBERS)}
        return costs, levels.known(PERINIAN)

    rng, levels = random.Random(5), Levels(assets)
    levels.fill()
    tiles = [DungeonTile.NOTHING, DungeonTile.WALL, DungeonTile.PIT_TRAP, DungeonTile.WIND_TRAP, DungeonTile.LADDER_DOWN]
    for turn in range(12):
        ways(levels), ways(levels.anew())
        for _ in range(20):
            levels._learn((PERINIAN, rng.randrange(8), rng.randrange(16), rng.randrange(16)), rng.choice(tiles))
        if turn == 6:
            levels.enter()
        new = Levels(assets)
        new._tiles = dict(levels._tiles)
        assert ways(levels.anew()) == ways(new)
        new._visit = dict(levels._visit)
        assert ways(levels) == ways(new)
