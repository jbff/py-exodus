"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from typing import Any

from py_exodus.hands.eyes import Sight
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, View


def view(sight: Sight, party: Any) -> View:
    """Where the party is comes from the picture; the rest from the party.
    No signal is on yet: they come with stage 3's seventh task."""
    return view_of(party, Spot(sight.map_id, sight.x, sight.y, sight.level))
