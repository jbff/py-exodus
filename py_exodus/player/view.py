"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from typing import Any

from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import to_a_chest
from py_exodus.hands.fire import in_reach
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View


def view(sight: Sight, party: Any, chart: Chart | None = None) -> View:
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``chest``, a chest lying on Sosaria in sight that the
    party can walk onto without shots that could kill (field_jobs.to_a_chest);
    and ``in_reach``, the party's square within a shot's reach (fire.py),
    where no turn is passed. A shooter is no emergency: the hunt fights it as
    any monster, and its reach is a cost on every walk."""
    surface = sight.place == "surface"
    chest = surface and chart is not None and to_a_chest(sight, chart) is not None
    reach = surface and in_reach(sight, (sight.x, sight.y), chart)
    signals = frozenset({"chest"} if chest else ()) | frozenset({"in_reach"} if reach else ())
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level), signals)
