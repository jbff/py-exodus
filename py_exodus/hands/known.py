"""Who is where on the map the party is on, as far as it knows: the one home
of that. The eyes show who is in sight at this look; the hands keep, for the
visit, what the looks before it told of each, and every job and Go chooses
by the picture with that in it (``Sight.figures``). So a step that hides
someone, or that someone answers with a step of their own, unmakes no choice:
nothing was learnt by it.
"""
from __future__ import annotations

from dataclasses import replace

from py_exodus.hands import pursuit
from py_exodus.hands.chart import SIZE, SOSARIA, Chart
from py_exodus.hands.eyes import MAPS, Figure, Sight
from py_exodus.hands.town_jobs import GUARD

#: Not kept out of sight: the crafts and the whirlpool. The Book has the
#: ships, a pirate's too, and where the whirlpool is found.
_ELSEWHERE = frozenset({"frigate", "pirate", "horse", "whirlpool"})


def known(was: tuple[Figure, ...], last: Sight | None, sight: Sight, chart: Chart) -> tuple[Figure, ...]:
    """Everyone the party knows of on this map: those in sight, and after
    them those out of sight, where they were last seen. ``was``: the same at
    ``last``, the look before; a new map begins with those in sight.

    One out of sight is forgotten when his square is seen without him; a
    guard who hunts the party is where the game's rule has taken him by now
    (pursuit.moved_on). Of each in sight it says what the looks before
    showed, by the same figure a step on (a person's number; a monster's
    name, on a square beside its last):

    ``stands``: he is seen again where he was last seen, after being out of
    sight. Whoever is only remembered may have gone.

    ``follows``: he was seen to step nearer to the party. It stays for as
    long as he is known; out of sight he is not, as he is not where he was.
    Nor is anyone on Sosaria: whatever lives there comes at the party
    (world/monster_step.py), and the hunt has its own word of its prey."""
    if sight.place not in MAPS or last is None or last.map_id != sight.map_id:
        return sight.figures
    was, here = pursuit.moved_on(was, last, sight, chart), (sight.x, sight.y)
    now = []
    for f in sight.figures:
        same = [p for p in was if p.name == f.name and p.who == f.who and (f.who >= 0 or _far(chart, sight.map_id, p, (f.x, f.y), max) <= 1)]
        old = min(same, key=lambda p: _far(chart, sight.map_id, p, (f.x, f.y)), default=None)
        if old:
            stayed, seen = (old.x, old.y) == (f.x, f.y), (old.x, old.y) in last.seen
            nearer = seen and _far(chart, sight.map_id, f, here) < _far(chart, sight.map_id, old, here)
            f = replace(f, stands=stayed and (old.stands or not seen), follows=old.follows or nearer)
        now.append(f)
    whos = {f.who for f in now if f.who >= 0}
    kept = (p for p in was if p.name == GUARD or not (p.follows or p.name in _ELSEWHERE or sight.map_id == SOSARIA))
    return (*now, *(p for p in kept if (p.x, p.y) not in sight.seen and p.who not in whos))


def _far(chart: Chart, map_id: int, one: Figure, at: tuple[int, int], of=sum) -> int:
    """The steps from ``one`` to ``at`` with nothing in the way (``max``: with steps askew)."""
    round_ = SIZE if chart.wraps(map_id) else 0
    return of(min(abs(d), abs(round_ - abs(d))) for d in (one.x - at[0], one.y - at[1]))
