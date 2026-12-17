"""The jobs done in towns: buying food, and sharing it."""
from __future__ import annotations

from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.order import Next, Order, attempt
from py_exodus.hands.shops import visit

_MOST_FOOD = 9999  # that one member can carry


def buy(order: Order, sight: Sight, chart: Chart) -> Next:
    """``order.need`` from the shop at ``order.spot``."""
    if order.need != "food":
        return Failed("not built")
    return _buy_food(order, sight, chart)


def _buy_food(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living has ``order.amount``. A ration costs one gold."""
    living = _living(sight)
    if all(m.food >= order.amount for m in living.values()):
        return Done()
    gold = sum(m.gold for m in sight.members)
    if _equal_share(sight) >= order.amount or not gold:
        sharing = share_food(order, sight, chart)
        if sharing != Done():
            return sharing
        if not gold:
            return Failed("no gold")
    # One more each: they eat on, and sharing may leave one a ration short.
    lacking = (order.amount + 1) * len(living) - sum(m.food for m in sight.members)
    rations = min(lacking, gold)
    speaker = max(living, key=lambda i: living[i].gold)
    return visit(order, sight, chart, speaker, rations, (("shop:rations", str(rations)),), f"{rations} food")


def share_food(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living is more than one ration short of an equal share of all
    the party carries. The dead need none."""
    share, living = _equal_share(sight), _living(sight)
    hungriest = min(living, key=lambda i: living[i].food)
    short = share - living[hungriest].food
    if short <= 1:
        return Done()
    over = {i: m.food - (share if m.alive else 0) for i, m in enumerate(sight.members, 1)}
    giver = max(over, key=over.__getitem__)
    food = str(min(short, over[giver]))
    answers = ("hand:from", str(giver)), ("hand:to", str(hungriest)), ("hand:what", "f"), ("hand:amount", food)
    return attempt(order, Do("h", answers, f"{food} food from {giver} to {hungriest}"))


def _living(sight: Sight) -> dict[int, Member]:
    """By their number in the party."""
    return {i: m for i, m in enumerate(sight.members, 1) if m.alive}


def _equal_share(sight: Sight) -> int:
    return min(_MOST_FOOD, sum(m.food for m in sight.members) // len(_living(sight)))
