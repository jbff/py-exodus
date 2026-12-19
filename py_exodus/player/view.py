"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from typing import Any

from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import to_a_chest, to_a_shooter
from py_exodus.hands.fire import in_reach
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View

#: The signals of what is in sight: each is on while its way to it is.
_IN_SIGHT = {"shooter": to_a_shooter, "chest": to_a_chest}


def view(sight: Sight, party: Any, chart: Chart | None = None) -> View:
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``shooter``, a pirate or a dragon in sight the party can
    walk up to without shots that could kill (field_jobs.to_a_shooter);
    ``chest``, a chest lying on Sosaria in sight that it can walk onto
    the same way (field_jobs.to_a_chest); and ``in_reach``, the party's
    square within a shot's reach (fire.py), where nobody rests. Reach is
    a cost on every way, not an emergency."""
    surface = sight.place == "surface"
    seen = {s for s, way in _IN_SIGHT.items() if surface and chart is not None and way(sight, chart) is not None}
    reach = surface and in_reach(sight, (sight.x, sight.y), chart)
    signals = frozenset(seen) | frozenset({"in_reach"} if reach else ())
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level), signals)
