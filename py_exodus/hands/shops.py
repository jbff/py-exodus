"""At a shop's counter: what each shop has, as tables, and the visit. That is
the same for every shop; what to say there comes from the job.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from py_exodus.hands.answers import Do, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Order, Walk, attempt, enter
from py_exodus.hands.route import find


@dataclass(frozen=True)
class Lot:
    """What the guild sells at a time."""

    letter: str
    size: int
    price: int


#: By shop and need.
SUPPLIES = {
    ("guild", "torches"): Lot("t", 5, 30),
    ("guild", "keys"): Lot("k", 1, 50),
    ("guild", "gems"): Lot("g", 1, 75),
}


@dataclass(frozen=True)
class Smith:
    """A smith's kind of gear: the pieces dealt in, by their letters, and how
    a member comes to use one, or hands one on."""

    deals_in: str
    price: int  # of piece "b", which every class may use
    key: str  # the command to use another piece, and its two questions
    who: str
    which: str
    kind: str  # what to hand on, as H names it, and its question which
    hand_which: str
    used: Callable[[Member], str]
    pack: Callable[[Member], str]
    allowed: Callable[[Member], str]


SMITHS = {
    "weapons": Smith(
        "bcdefgh", 5, "r", "ready:member", "ready:weapon", "w", "hand:weapon",
        lambda m: m.weapon, lambda m: m.weapons, lambda m: m.may_ready,
    ),
    "armour": Smith(
        "bcde", 75, "w", "wear:member", "wear:armour", "a", "hand:armour",
        lambda m: m.armour, lambda m: m.armours, lambda m: m.may_wear,
    ),
}


@dataclass(frozen=True)
class Service:
    """What the healer does for one member."""

    number: str
    price: int
    #: How badly a member needs it, with the order's amount; 0: not at all.
    lack: Callable[[Member, int], float]


#: Points of the percentage a poisoned member may be short of it: the poison
#: takes a hit point again before the others are served.
_POISON = 10


def hurt(m: Member, percent: int) -> float:
    """The share of hit points gone; 0 for one who has enough."""
    enough = percent - _POISON * (m.status == "poisoned")
    return (1 - m.hp / m.max_hp) * (m.alive and 100 * m.hp < enough * m.max_hp)


def poisoned(m: Member, _: int) -> float:
    """The poison takes a hit point from each at the same time, so it kills
    the one with the fewest first: they need the cure most."""
    return (m.status == "poisoned") / (1 + m.hp)


#: By shop and need. For "hp" the amount is the percentage wanted.
SERVICES = {
    ("healer", "cured"): (Service("1", 100, poisoned),),
    ("healer", "hp"): (Service("2", 200, hurt),),
    ("healer", "alive"): (
        Service("3", 500, lambda m, _: m.status == "dead"),
        Service("4", 900, lambda m, _: m.status == "ashes"),
    ),
}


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
