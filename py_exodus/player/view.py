"""The planner's view of the party, from the hands' picture and the party."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Transport
from py_exodus.entities import risk
from py_exodus.hands import gates, sea
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import opener_of, to_a_chest, to_a_shooter
from py_exodus.hands.fire import in_reach, shot_in_sight, toll
from py_exodus.hands.go import adrift
from py_exodus.hands.route import find
from py_exodus.player.orders import word
from py_exodus.quest.book import TOWN, Book
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import SIGNALS, TOLLS, Spot, View, no_trips


def view(
    sight: Sight, party: Any, chart: Chart, trips: Callable[[str, Spot | None], float] = no_trips,
    below: Callable[[Spot | None], int | None] = View.below, book: Book | None = None,
    over: Callable[[Spot | None, str | None], int | None] = View.over, isle: bool = False,
    known: frozenset[str] = frozenset(), fed_for_gate: Callable[[], bool] = View.fed_for_gate,
) -> View:  # fmt: skip
    """Where the party is comes from the picture; the rest from the party.
    The signals: ``chest``, a chest lying out of doors in sight with a way to
    it, or seen under the party below ground (field_jobs.to_a_chest);
    ``in_reach``, the party's square within a shot's reach (fire.py), where
    no turn is passed; ``at_gate``, the party on Sosaria where a town or a
    castle of the ``book`` is entered (the Castle of Death is no shelter, nor
    is Dawn's forest); ``on_isle``, no way by land to the hunting grounds, but
    one by ship or gate (``isle``, trips.on_isle); and ``dark``, the party below ground with no light,
    on a square where a light would last: on a strange wind the dark is the
    wind's, and ends a step on; ``shooter``, a pirate or a dragon in sight
    that it can get at, to be fought (field_jobs.to_a_shooter); ``under_fire``, one that could hit it where it stands. The tolls,
    for the planner to weigh (entities/risk.py): what the shots on the way
    to that chest and while it is opened may cost, and its trap, opened by hand by whoever the
    hands would have open it, with the bomb of the level the party is on.
    ``trips``: what a way's trip may cost, its walk over Sosaria and its
    way below ground, ``below``: the turns of that way, and ``over``: those
    of a walk over Sosaria by moongate (trips.py). ``fed_for_gate``: whether
    the living hold the food for a step through one and the way home.
    ``book``: the ships the party knows of (hands/sea.py). ``known``: what
    the party has done that only the map in the head tells (trips.known).
    ``shut_in``: the party in a town, on a square from which the Chart knows
    no way out with the keys it has (people are no walls: they move, and
    the walk waits for them). ``hunted``: the town has turned on the party
    (Sight.hunted), but for the Castle of Death, which is fought through. ``gate``: a moongate open in sight that may
    carry the party, if it goes there now, to a number whose site the
    ``book`` has not (gates.in_sight); read at every look, and remembered nowhere."""
    surface, dungeon = sight.place == "surface", sight.place == "dungeon"
    sites = gates.sites(book, SOSARIA) if book is not None else {}
    grounds = book.grounds() if book is not None else frozenset()
    route = to_a_chest(sight, chart, sites=sites, grounds=grounds) if surface or dungeon else None
    reach = surface and (in_reach(sight, (sight.x, sight.y), chart) or adrift(sight))
    windy = dungeon and chart.levels.windy(sight.map_id, sight.level, sight.x, sight.y)
    town = book is not None and Spot(sight.map_id, sight.x, sight.y) in book.spots(TOWN)
    chest, in_reach_, shut_in, hunted, dark, at_gate, on_isle, moongate, shooter, under_fire = SIGNALS
    news = book is not None and gates.in_sight(
        sight, chart, sites, sea.ships(book, SOSARIA), word(book)
    )
    off = frozenset(sites.values()) if sight.map_id == SOSARIA else frozenset()
    said = {shooter: to_a_shooter(sight, chart, off), under_fire: shot_in_sight(sight, chart), on_isle: isle, moongate: news, chest: route, in_reach_: reach, dark: dungeon and not sight.lit and not windy, at_gate: town,
            shut_in: _shut_in(sight, chart), hunted: sight.hunted and sight.map_id != MAP_NAME_TO_ID["EXODUS"]}  # fmt: skip
    tolls, living = {}, sight.living
    if route and living:
        opener = opener_of(sight)
        hps = [m.hp for m in living.values()]
        walk, trap = TOLLS
        here = (sight.x, sight.y)
        turns = (*route.turns(here), (here, *route.squares)[-1])  # the walk, and the turn that opens it
        tolls = {
            walk: toll(sight, turns, chart) if surface else 0,
            trap: risk.trap(hps, list(living).index(opener), living[opener].disarm, sight.level),
        }
    signals = frozenset(name for name, up in said.items() if up)
    at = Spot(sight.map_id, sight.x, sight.y, sight.level)
    ship = book is not None and sea.has_ship(sight, chart, book)
    return view_of(
        party, at, signals, moored=ship, tolls=tolls, trips=trips, below=below, over=over, known=known,
        fed_for_gate=fed_for_gate,
    )  # fmt: skip


def _shut_in(sight: Sight, chart: Chart) -> bool:
    """In a town (not the Castle of Death, where the party is never let out
    by a door), with no way out that the keys open."""
    if sight.place != "town" or sight.map_id == MAP_NAME_TO_ID["EXODUS"]:
        return False
    return not _way_out(chart, sight.map_id, (sight.x, sight.y), sight.craft, sight.keys, chart.changes)


@lru_cache(maxsize=64)
def _way_out(chart: Chart, map_id: int, here: tuple[int, int], craft: str, keys: int, _changes: int) -> bool:
    """Worked out once for the chart as it is (``_changes``, its count). A
    way with no door on it needs no search: the walks have it."""
    if not chart.walks(map_id, {here}, Transport(craft)).isdisjoint(chart.ways_out(map_id)):
        return True
    return find(chart, map_id, here, chart.ways_out(map_id), craft=craft, keys=keys) is not None
