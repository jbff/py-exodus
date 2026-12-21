"""One visit to Ambrosia: from shrine to shrine, for the Cards and the stats.
The way to each, over land and sea, is Go's."""
from __future__ import annotations

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.entities.stat_targets import BUYING_ORDER
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.order import Next, Order, Walk, attempt
from py_exodus.hands.shops import join_gold
from py_exodus.special_commands import CARD_SQUARES
from py_exodus.world.shrine import POINT, shrine_stat

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
#: Each shrine's square and its stat, by the Card found there: the game's own.
_SQUARES = dict(zip(CARD_SLOTS, CARD_SQUARES))
_STATS = {card: shrine_stat(x) for card, (x, _) in _SQUARES.items()}
_DIGIT = 9  # the most a shrine takes at a time, in hundreds of gold


def visit(order: Order, sight: Sight, chart: Chart) -> Next:
    """For the need "stats", to the shrines where one of the living is short
    of points, in the buying order, while there is gold for one. For a Card,
    to each whose Card none of the living holds, the nearest first. At a
    shrine every living member without its Card searches, and then the gold
    is given. One with no way there is passed over. Done when nothing is left
    that it can do; if it did nothing, it says why."""
    if sight.map_id != AMBROSIA:
        return Failed("not built")
    here = next((card for card, at in _SQUARES.items() if at == (sight.x, sight.y)), None)
    todo = here and (_search(order, sight, here) or _give(order, sight, here))
    if todo:
        order.memory["served"] = True
        return todo
    wanted = _wanted(order, sight)
    passed = order.memory.get("passed", ())
    left = [card for card in wanted if card not in passed and chart.tile(sight.map_id, *_SQUARES[card])]
    if not wanted or order.memory.get("served") and not (left and _affords(order, sight)):
        return Done()
    if not _affords(order, sight):
        return Failed("no gold")
    if not left:
        return Failed("no way")
    goals = tuple(left[:1] if order.need == "stats" else left)
    return Walk(sight.map_id, tuple(_SQUARES[card] for card in goals), trip=" ".join(goals), skips=goals)


def _wanted(order: Order, sight: Sight) -> list[str]:
    """The shrines there is something to do at, in order, by their Cards."""
    if order.need == "stats":
        short = {stat for m in sight.living.values() for stat in m.short}
        return sorted((c for c in _STATS if _STATS[c] in short), key=lambda c: BUYING_ORDER.index(_STATS[c]))
    return [card for card in _SQUARES if not any(card in m.cards for m in sight.living.values())]


def _affords(order: Order, sight: Sight) -> bool:
    """There is gold for a point, if that is what it came for."""
    return order.need != "stats" or _points(sight) > 0


def _points(sight: Sight) -> int:
    return sum(m.gold for m in sight.members) // POINT


def _search(order: Order, sight: Sight, card: str) -> Do | Failed | None:
    """The first of the living without the Card searches; None: all have it."""
    who = next((str(i) for i, m in sight.living.items() if card not in m.cards), None)
    return who and attempt(order, Do("o", (("other:word", "search"), ("search:member", who)), f"{card} for {who}"))


def _give(order: Order, sight: Sight, card: str) -> Do | Failed | None:
    """All the gold to the one furthest short of the shrine's stat, who
    gives it in one visit: a digit at a time, as it asks again after each. No
    more than they are short: the shrine keeps what the race can't use.
    None: nobody is short, or there is no gold for a point."""
    if order.need != "stats":
        return None
    stat = _STATS[card]
    short = {i: m.short.get(stat, 0) for i, m in sight.living.items()}
    who = max(short, key=short.__getitem__)
    points = min(short[who], _points(sight))
    if not points:
        return None
    digits = [_DIGIT] * (points // _DIGIT) + [points % _DIGIT] * (points % _DIGIT > 0)
    answers = ("shrine:member", str(who)), *(("shrine:offer", str(n)) for n in digits)
    offering = Do("e", answers, f"{short[who]} {stat} for {who}")
    return join_gold(order, sight, who, points * POINT) or attempt(order, offering)
