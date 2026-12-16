"""Builders for Autoplay 2.0 tests: a View written as plain numbers."""
from __future__ import annotations

from py_exodus.quest.view import Member, Spot, View


def member(**kw) -> Member:
    base = dict(level=1, hp=150, max_hp=150, mp=0, max_mp=0, food=150)
    base.update(kw)
    return Member(**base)


def view(*, levels=None, dead=(), food=None, hp=None, mp=None, max_mp=None, **kw) -> View:
    """Four living, unpoisoned members at level 1 with 150 HP, no MP and 150
    food; ``levels``, ``food``, ``hp``, ``mp``, ``max_mp`` are per member,
    ``dead`` is member indexes, and other keywords go to View."""
    def pick(seq, i, default):
        return default if seq is None else seq[i]

    members = tuple(
        member(
            level=pick(levels, i, 1),
            food=pick(food, i, 150),
            hp=pick(hp, i, 150),
            mp=pick(mp, i, 0),
            max_mp=pick(max_mp, i, 0),
            alive=i not in dead,
        )
        for i in range(4)
    )
    kw.setdefault("at", Spot(0, 42, 20))
    return View(members=members, **kw)
