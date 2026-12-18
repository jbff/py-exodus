"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from typing import Any

from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.fire import in_reach
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View


def view(sight: Sight, party: Any, chart: Chart | None = None, *, pinned: bool = False) -> View:
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``under_fire``, on Sosaria within the reach of a shot from
    a pirate or a dragon in sight, or from water out of sight the chart
    knows of (fire.py); and ``pinned``, given by whoever heard the hands
    answer that every way on goes through such a reach."""
    fire = sight.place == "surface" and in_reach(sight, (sight.x, sight.y), chart)
    signals = frozenset({"under_fire"} if fire else ()) | frozenset({"pinned"} if pinned else ())
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level), signals)
