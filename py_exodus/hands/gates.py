"""The moongates a player can use: which passage, from where to where, and
how many turns from now, from what the panel shows and the sites on the chart.
Pure: it remembers nothing and presses nothing.

What the moons say. The two moons on the panel fix the phase 0..23 exactly
(``world.moons.celestial``; all 24 pairs differ). What they do not show is
the count within the phase: the phase goes up every fourth Sosaria turn, so
the next change is 1 to 4 turns away and the count is 0 to 3. A player who
has seen the phase change knows it: that turn, and the three after, are 0 to
3. ``age`` is that, the turns since the change; without it every count is
possible, and the answer is the range over all four.

The sites. The game's eight sites are data (``MapDef.moongates``). A party
that has not learnt the notebook's ``moongates`` fact knows no table: the
caller then gives ``sites={}`` and gets no passage, and gives the table
itself once the fact is learnt. Nothing here reads the notebook.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from py_exodus.constants import SOSARIA
from py_exodus.hands import route
from py_exodus.hands.chart import BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.world import moons

#: A passage is taken when the party is on the site at the end of a turn in
#: the phase that opens it; stepping on takes a turn like any step.
_SEARCH = moons.CYCLE + 8  # turns to look ahead: more than one round


@dataclass(frozen=True)
class Passage:
    src: Square  # the site it is taken from
    dst: Square  # where it leads
    phase: int  # the celestial phase (0-23) in which it is open
    #: "on": stand on ``src`` and the first moon that moves the party is this
    #: one, whatever the count. "beside": that is not so, so wait on
    #: ``beside`` and step onto ``src`` in the turns after the phase comes.
    wait: Literal["on", "beside"]
    beside: Square | None  # a square from which one step reaches ``src``
    walk: int  # turns to stand on ``src`` ("on") or on ``beside`` ("beside")
    #: The turn, counted from now, on which the party is carried: the
    #: earliest and the latest over the counts the moons leave possible.
    earliest: int
    latest: int


def passages(
    chart: Chart,
    sight: Sight,
    *,
    sites: Mapping[int, Square] | None = None,
    age: int | None = None,
) -> tuple[Passage, ...]:
    """Every passage that can be taken from here, soonest first. Only on
    Sosaria's surface on foot (the moons stand still elsewhere and a ship
    does not stand on a site); none where a site can't be walked to. ``sites``
    are the gates by number, the game's own when None; ``age`` is the turns
    since the phase last changed, when the player has seen it (0 to 3)."""
    if sight.place != "surface" or sight.map_id != SOSARIA or sight.craft not in ("foot", "horse"):
        return ()
    if sites is None:
        sites = {g.phase: (g.x, g.y) for g in chart._assets.map_defs[SOSARIA].moongates}
    now = moons.celestial(*sight.moons)
    if now is None or not sites:
        return ()
    counts = range(moons.TURNS_PER_PHASE) if age is None else (age % moons.TURNS_PER_PHASE,)
    found = []
    for phase in range(moons.PHASES):
        ways = moons.gate(sites, phase)
        if ways is None:
            continue
        src, dst = ways
        way = _walks(chart, sight, src, sites)
        if way is None:
            continue
        walk, beside, walk_beside = way
        on = [_on(now, c, phase, moons.phases(phase)[0], walk) for c in counts]
        if all(t is not None for t in on):
            found.append(Passage(src, dst, phase, "on", beside, walk, min(on), max(on)))
        elif beside is not None:
            by = [_beside(now, c, phase, walk_beside, age is not None) for c in counts]
            found.append(Passage(src, dst, phase, "beside", beside, walk_beside, min(by), max(by)))
    return tuple(sorted(found, key=lambda p: (p.latest, p.earliest, p.phase)))


def _walks(chart: Chart, sight: Sight, src: Square, sites: Mapping[int, Square]) -> tuple[int, Square | None, int] | None:
    """Turns to stand on ``src``, a square beside it, and turns to stand there;
    None: no way. The other sites are not walked over: a gate would carry the
    party off."""
    start = (sight.x, sight.y)
    others = {at for at in sites.values() if at != src}
    way = route.find(chart, sight.map_id, start, {src}, craft=sight.craft, blocked=others)
    if way is None:
        return None
    squares = way.squares
    if len(squares) >= 2:
        return len(squares), squares[-2], len(squares) - 1
    if len(squares) == 1:
        return 1, start, 0
    for dx, dy in BESIDE:  # on it already: one step off
        at = chart.on_map(sight.map_id, src[0] + dx, src[1] + dy)
        if at not in others and chart.open_to(sight.map_id, *at, route.Transport(sight.craft)):
            return 0, at, 1
    return 0, None, 0


def _moves(site: int, phase: int) -> bool:
    """The gate of this phase, if the party is on site ``site``, carries it."""
    trammel, felucca = moons.phases(phase)
    return trammel == site and felucca != site


def _on(now: int, count: int, phase: int, site: int, walk: int) -> int | None:
    """On the site from turn ``walk`` on: the turn it is carried, if by this
    passage's gate; None when another moon moves it first."""
    for turn in range(max(walk, 1), max(walk, 1) + _SEARCH):
        here = moons.phase_after(now, count, turn)
        if _moves(site, here):
            return turn if here == phase else None
    return None


def _beside(now: int, count: int, phase: int, walk: int, counted: bool) -> int:
    """Watching from beside: the party steps on in the turn after it sees the
    phase come, so the phase holds for the turn of the step. With the count
    known (``counted``) a phase that is now here counts too."""
    ahead = (phase - now) % moons.PHASES
    first = moons.TURNS_PER_PHASE - count % moons.TURNS_PER_PHASE  # turn of the next change
    change = first + moons.TURNS_PER_PHASE * (ahead - 1) if ahead else (-count if counted else first + moons.CYCLE - moons.TURNS_PER_PHASE)
    while True:
        step = max(walk + 1, change + 1)
        if step <= change + moons.TURNS_PER_PHASE - 1:
            return step
        change += moons.CYCLE
