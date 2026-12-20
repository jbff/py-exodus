"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from typing import Any

from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.entities import risk
from py_exodus.hands.field_jobs import opener_of, to_a_chest
from py_exodus.hands.fire import in_reach, toll
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View


def view(sight: Sight, party: Any, chart: Chart | None = None) -> View:
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``chest``, a chest lying on Sosaria in sight with a way to
    it (field_jobs.to_a_chest); and ``in_reach``, the party's square within a
    shot's reach (fire.py), where no turn is passed. A shooter is no
    emergency: the hunt fights it as any monster, and its reach is a cost on
    every walk. The tolls, for the planner to weigh (entities/risk.py): what
    the shots on the way to that chest may cost, and its trap, opened by
    hand by whoever the hands would have open it."""
    surface = sight.place == "surface"
    route = to_a_chest(sight, chart) if surface and chart is not None else None
    reach = surface and in_reach(sight, (sight.x, sight.y), chart)
    signals = frozenset({"chest"} if route else ()) | frozenset({"in_reach"} if reach else ())
    tolls, living = {}, sight.living
    if route and living:
        opener = opener_of(sight)
        hps = [m.hp for m in living.values()]
        tolls = {
            "chest_walk": toll(sight, route.squares, chart),
            "chest_trap": risk.trap(hps, list(living).index(opener), living[opener].disarm),
        }
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level), signals, tolls=tolls)
