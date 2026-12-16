"""Builders for Autoplay 2.0 tests: a View written as plain numbers, and a
game that answers the planner's errands."""
from __future__ import annotations

from dataclasses import replace

from py_exodus.quest.book import Book
from py_exodus.quest.costs import Costs
from py_exodus.quest.planner import Errand, Planner
from py_exodus.quest.tree import Ask, Tree
from py_exodus.quest.view import CARDS, Member, Spot, View, shortfall

POINT = 100  # gold for one point of a stat at a shrine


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


def everyone(v: View, **kw) -> View:
    """The same party with ``kw`` changed for every living member."""
    return replace(v, members=tuple(replace(m, **kw) if m.alive else m for m in v.members))


def outcome(e: Errand, v: View, tree: Tree, costs: Costs) -> View:
    """The party after errand ``e`` has gone well, as the game would leave it:
    it stands where the errand was, what was paid is gone and what the way
    yields is had. What is sold by the piece is bought up to the errand's
    ``amount`` as counted at the counter, as far as the gold goes. A trip
    for stats buys what the gold allows and visits two shrines, those not
    yet visited first, whose Cards it brings back; a trip for Cards brings
    all that are missing."""
    way = tree.ways[e.way]
    v = replace(v, at=e.spot or v.at)
    if way.buys:
        price = costs.price(way.buys)
        short = shortfall(v, tree.test_of(Ask(e.need, e.amount)))
        units = min(short, v.gold // price)
        v = replace(v, gold=v.gold - units * price)
        if e.need != "food":
            bought = tree.needs[e.need].test.measure
            return replace(v, **{bought: getattr(v, bought) + units})
        food = [m.food for m in v.members]
        living = [i for i, m in enumerate(v.members) if m.alive]
        for _ in range(units):
            food[min(living, key=food.__getitem__)] += 1
        return replace(v, members=tuple(replace(m, food=f) for m, f in zip(v.members, food)))
    if way.does in ("pay_healer", "buy"):
        v = replace(v, gold=v.gold - e.set_aside)
    if way.does in ("hunt", "raid"):
        earned = costs.outcome(way.cost, min(m.level for m in v.members))["gold"]
        return everyone(replace(v, gold=v.gold + earned), ready_to_rise=True)
    if "stats" in way.yields:
        points = v.gold // POINT
        members = []
        for m in v.members:
            bought = min(m.stats_short, points)
            points -= bought
            members.append(replace(m, stats_short=m.stats_short - bought))
        spent = v.gold - v.gold % POINT - points * POINT
        found = [card for card in CARDS if card not in v.cards][:2]
        return replace(v, members=tuple(members), gold=v.gold - spent, cards=v.cards | set(found))
    if "alive" in way.yields:
        return replace(v, members=tuple(m if m.alive else replace(m, alive=True, hp=1) for m in v.members))
    if "level" in way.yields:
        members = (replace(m, level=m.level + 1, ready_to_rise=False) if m.ready_to_rise else m for m in v.members)
        return replace(v, members=tuple(members))
    if way.id == "rest" or "hp" in way.yields:
        mp = way.id == "rest"
        return replace(
            v, members=tuple(replace(m, hp=m.max_hp, mp=m.max_mp if mp else m.mp) if m.alive else m for m in v.members)
        )
    gains = {"geared": {"geared": True}, "cured": {"poisoned": False}, "exotics": {"exotics": True}}
    for need in way.yields:
        if need in gains:
            v = everyone(v, **gains[need])
        elif need.startswith("mark:"):
            v = replace(v, members=tuple(replace(m, marks=m.marks | {need[5:]}) for m in v.members))
        elif need.startswith("card:"):
            v = replace(v, cards=v.cards | {need[5:]})
        elif need == "ship":
            v = replace(v, ship=True)
    return v


def play(p: Planner, v: View, book: Book, errands: int, *, after=lambda v: v) -> tuple[View, list[str]]:
    """Carry out ``errands`` errands that all go well; ``after`` may change
    the party after each. The party at the end, and the ways taken."""
    ways = []
    for _ in range(errands):
        e = p.now(v, book)
        ways.append(e.way)
        v = after(outcome(e, v, p.tree, p.costs))
        p.over("done", v, book, 100)
    return v, ways
