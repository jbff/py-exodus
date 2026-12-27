"""Who is where on the map the party is on, as far as it knows: the one home
of that. The hands keep it for the visit, and every job and Go chooses by
it (``Sight.figures``): so a step that hides someone, or that someone
answers with a step of their own, unmakes no choice.
"""
from __future__ import annotations

from dataclasses import replace
from functools import partial

from py_exodus.hands import pursuit
from py_exodus.hands.chart import SIZE, SOSARIA, Chart
from py_exodus.hands.eyes import MAPS, Figure, Sight
from py_exodus.hands.fire import stepped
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
    sight, till he is seen to step. Whoever is only remembered may have gone; what is seen while time
    stands still tells nothing of it; and a new order may go and see again
    (Hands.give).

    ``follows``: what his last step in sight showed: nearer to the party,
    after a step of its own, twice running (``came``: once; a wanderer's
    step may lead to it, and to one that stands anyone's).
    One who stepped elsewhere follows nobody (a wanderer), nor one who
    stayed when he could have come; one who stayed beside the party (in a town
    askew too: he never steps onto it), or out on the surface where the game's step holds him (the land, another
    monster), is as he was, and so is one out of sight. One who follows is not kept out of
    sight: he is not where he was. Nor is
    anyone on Sosaria: whatever lives there comes at the party
    (world/monster_step.py), and the hunt has its own word of its prey."""
    if sight.place not in MAPS or last is None or last.map_id != sight.map_id:
        return sight.figures
    was, here = pursuit.moved_on(was, last, sight, chart), (sight.x, sight.y)
    far, still = partial(_far, chart, sight.map_id), sight.turn != last.turn and not (sight.time_stopped or last.time_stopped)
    # Each in sight is one of those known, or new: who is where he was first, then the nearest left.
    left, olds = list(was), {}
    for exact in (True, False):
        for i, f in enumerate(sight.figures):
            same = [p for p in left if i not in olds and p.name == f.name and p.who == f.who
                    and far(p, (f.x, f.y), max) <= (0 if exact else 1 if f.who < 0 else SIZE)]  # fmt: skip
            if same:
                olds[i] = min(same, key=lambda p: far(p, (f.x, f.y)))
                left.remove(olds[i])
    now = []
    for i, f in enumerate(sight.figures):
        if old := olds.get(i):
            stayed, seen = (old.x, old.y) == (f.x, f.y), (old.x, old.y) in last.seen
            held = stayed and (far(old, here, max if sight.place == "town" else sum) <= 1 or sight.place == "surface" and stepped(last, old, here, chart) == (old.x, old.y))
            nearer = far(f, here) < far(old, here)
            came = nearer and here != (last.x, last.y)  # he answered the party's step
            kept = not (seen and still) or held or nearer
            follows = came and old.came or kept and old.follows  # twice running: a wanderer's step may lead to it once
            f = replace(f, stands=stayed and (old.stands or still and not seen), follows=follows, came=came or kept and old.came)
        now.append(f)
    whos = {f.who for f in now if f.who >= 0}
    kept = (p for p in left if p.name == GUARD or not (p.follows or p.name in _ELSEWHERE or sight.map_id == SOSARIA))
    return (*now, *(p for p in kept if (p.x, p.y) not in sight.seen and p.who not in whos))


def _far(chart: Chart, map_id: int, one: Figure, at: tuple[int, int], of=sum) -> int:
    """The steps from ``one`` to ``at`` with nothing in the way (``max``: with steps askew)."""
    round_ = SIZE if chart.wraps(map_id) else 0
    return of(min(abs(d), abs(round_ - abs(d))) for d in (one.x - at[0], one.y - at[1]))
