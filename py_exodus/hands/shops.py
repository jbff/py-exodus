"""At a shop's counter. The visit is the same for every shop; what to say
there comes from the job.
"""
from __future__ import annotations

from py_exodus.hands.answers import Do, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Order, Walk, attempt, enter
from py_exodus.hands.route import find


def join_gold(order: Order, sight: Sight, speaker: int, cost: int) -> Do | Failed | None:
    """Everyone's gold to the speaker, a member's number. None: they have
    ``cost``, or all there is."""
    purse, gold = sight.members[speaker - 1].gold, sum(m.gold for m in sight.members)
    if purse >= min(cost, gold):
        return None
    trial = f"{cost} of {gold} gold to {speaker}"
    return attempt(order, Do("j", (("join:member", str(speaker)),), trial))


def visit(
    order: Order,
    sight: Sight,
    chart: Chart,
    speaker: int,
    cost: int,
    answers: tuple[tuple[str, str], ...],
    trial: str,
) -> Walk | Do | Failed:
    """The way to the keeper across the counter from ``order.spot``, and what
    the speaker says there. ``trial`` names what is still lacking, so that
    only a visit without effect is counted twice."""
    first = enter(order, sight, chart) or join_gold(order, sight, speaker, cost)
    if first:
        return first
    here, spot = (sight.x, sight.y), (order.spot.x, order.spot.y)
    pen = chart.pen(sight.map_id, spot)
    taken, stands = {(f.x, f.y) for f in sight.figures}, []
    for keeper in ((f.x, f.y) for f in sight.figures if f.shop and (f.x, f.y) in pen):
        for stand in chart.stands(sight.map_id, keeper):
            if stand == here:
                direction = KEYS[(keeper[0] - here[0]) // 2, (keeper[1] - here[1]) // 2]
                asked = ("talk:member", str(speaker)), ("talk:direction", direction), *answers
                return attempt(order, Do("t", asked, trial))
            # A stand from which no way leads to the spot is in another keeper's pen.
            if stand not in taken and find(chart, sight.map_id, stand, [spot]):
                stands.append(stand)
    if stands:
        return Walk(sight.map_id, tuple(stands))
    return Walk(sight.map_id, (spot,), meet=True)
