"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from py_exodus.entities import risk
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import opener_of, to_a_chest
from py_exodus.hands.fire import in_reach, toll
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View, no_trips
from py_exodus.world.map import DungeonTile


def view(
    sight: Sight, party: Any, chart: Chart | None = None, trips: Callable[[str, Spot | None], float] = no_trips
) -> View:  # fmt: skip
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``chest``, a chest lying on Sosaria in sight with a way to
    it, or seen under the party below ground (field_jobs.to_a_chest);
    ``in_reach``, the party's square within a shot's reach (fire.py), where
    no turn is passed; and ``dark``, the party below ground with no light,
    on a square where a light would last: on a strange wind the dark is the
    wind's, and ends a step on. A shooter is no emergency: the hunt fights
    it as any monster, and its reach is a cost on every walk. The tolls,
    for the planner to weigh (entities/risk.py): what the shots on the way
    to that chest may cost, and its trap, opened by hand by whoever the
    hands would have open it, with the bomb of the level the party is on.
    ``trips``: what a way's trip may cost, its walk over Sosaria and its
    way below ground (trips.py)."""
    surface, below = sight.place == "surface", sight.place == "dungeon"
    route = to_a_chest(sight, chart) if (surface or below) and chart is not None else None
    reach = surface and in_reach(sight, (sight.x, sight.y), chart)
    here = chart.levels.tile(sight.map_id, sight.level, sight.x, sight.y) if below and chart is not None else None
    said = {"chest": route, "in_reach": reach, "dark": below and not sight.lit and here != DungeonTile.WIND_TRAP}
    tolls, living = {}, sight.living
    if route and living:
        opener = opener_of(sight)
        hps = [m.hp for m in living.values()]
        tolls = {
            "chest_walk": toll(sight, route.squares, chart),
            "chest_trap": risk.trap(hps, list(living).index(opener), living[opener].disarm, sight.level),
        }
    signals = frozenset(name for name, up in said.items() if up)
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level), signals, tolls=tolls, trips=trips)
