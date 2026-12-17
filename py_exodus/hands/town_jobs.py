"""The jobs done in towns: buying, selling, the healer, and what the party
does with its own food and gear."""
from __future__ import annotations

from collections.abc import Iterable

from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.order import Next, Order, attempt
from py_exodus.hands.shops import SERVICES, SMITHS, SUPPLIES, Smith, visit

_MOST_FOOD = 9999  # that one member can carry


def buy(order: Order, sight: Sight, chart: Chart) -> Next:
    """``order.need`` from the shop at ``order.spot``."""
    row = _BUYING.get((order.shop, order.need))
    return row(order, sight, chart) if row else Failed("not built")


def _buy_food(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living has ``order.amount``. A ration costs one gold."""
    living = _living(sight)
    if all(m.food >= order.amount for m in living.values()):
        return Done()
    gold = _gold(sight)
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


def _buy_supplies(order: Order, sight: Sight, chart: Chart) -> Next:
    """The party holds ``order.amount`` in all, the dead included."""
    lot = SUPPLIES[order.shop, order.need]
    held = {i: getattr(m, order.need) for i, m in enumerate(sight.members, 1)}
    lacking = order.amount - sum(held.values())
    if lacking <= 0:
        return Done()
    lots = min(-(-lacking // lot.size), _gold(sight) // lot.price)
    if not lots:
        return Failed("no gold")
    living = _living(sight)
    speaker = min(living, key=lambda i: (held[i], -living[i].gold))  # who has room for it
    asked = (("shop:item", lot.letter), ("shop:more", "y")) * lots
    return visit(order, sight, chart, speaker, lots * lot.price, asked[:-1], f"{lacking} {order.need}")


def _buy_gear(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living uses something: the best in their pack, or else the
    cheapest piece there is."""
    smith = SMITHS[order.shop]
    bare = {i: m for i, m in _living(sight).items() if smith.used(m) == "a"}
    if not bare:
        return Done()
    better = _use_best(order, bare, [smith])
    if better:
        return better
    if _gold(sight) < smith.price:
        return Failed("no gold")
    wearer = min(bare)
    asked = ("shop:list", "n"), ("shop:buy_sell", "b"), ("shop:item", "b")
    return visit(order, sight, chart, wearer, smith.price, asked, f"{order.shop} for {wearer}")


_BUYING = {
    ("grocer", "food"): _buy_food,
    **dict.fromkeys(SUPPLIES, _buy_supplies),
    **{(shop, "geared"): _buy_gear for shop in SMITHS},
}


def sell(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living has a piece to spare that the smith deals in: they use
    their best, and sell the others."""
    smith = SMITHS.get(order.shop)
    if not smith or order.need != "gold":
        return Failed("not built")
    living = _living(sight)
    better = _use_best(order, living, [smith])
    if better:
        return better
    for i, m in living.items():
        spare = [piece for piece in smith.pack(m) if piece in smith.deals_in]
        if spare:
            first, *others = spare
            asked = ("shop:list", "n"), ("shop:buy_sell", "s"), ("shop:sell_item", first)
            asked += tuple(("shop:sell_again", piece) for piece in others)
            return visit(order, sight, chart, i, 0, asked, f"{''.join(spare)} of {i}")
    return Done()


def pay_healer(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody lacks ``order.need``. One is served at a visit: who needs it
    most of those there is gold for, or else the first in the party."""
    services = SERVICES.get((order.shop, order.need))
    if not services:
        return Failed("not built")
    lacks = {
        (i, s): lack
        for i, m in enumerate(sight.members, 1) for s in services if (lack := s.lack(m, order.amount))
    }
    if not lacks:
        return Done()
    paid = [(i, s) for i, s in lacks if s.price <= _gold(sight)]
    if not paid:
        return Failed("no gold")
    who, service = max(paid, key=lacks.__getitem__)
    living = _living(sight)
    speaker = max(living, key=lambda i: living[i].gold)
    asked = ("shop:item", service.number), ("shop:who", str(who)), ("shop:confirm", "y")
    return visit(order, sight, chart, speaker, service.price, asked, f"{service.number} for {who}")


def ready(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living uses the best they carry."""
    return _use_best(order, _living(sight), SMITHS.values()) or Done()


def _use_best(order: Order, members: dict[int, Member], smiths: Iterable[Smith]) -> Do | Failed | None:
    """The first of the members who has a better piece than the one in use
    takes it. None: nobody has."""
    for smith in smiths:
        for i, m in members.items():
            best = smith.best(m)
            if best != smith.used(m):
                asked = (smith.who, str(i)), (smith.which, best)
                return attempt(order, Do(smith.key, asked, f"{smith.which} {best} for {i}"))
    return None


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


def _gold(sight: Sight) -> int:
    """All the party has, the dead included."""
    return sum(m.gold for m in sight.members)


def _equal_share(sight: Sight) -> int:
    return min(_MOST_FOOD, sum(m.food for m in sight.members) // len(_living(sight)))
