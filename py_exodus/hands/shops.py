"""At a shop's counter: what each shop has, as tables, and the visit. That is
the same for every shop; what to say there comes from the job.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from py_exodus.constants import MOST_GOLD
from py_exodus.entities.gear import SMITH_GEAR, SMITH_KINDS
from py_exodus.entities.upkeep import CURE, HEAL, LINE_SELLERS, RAISE, RECALL, guild_lots, healer_prices, hp_at
from py_exodus.hands.answers import Do, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Member, Sight, letter
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Order, Walk, attempt, enter
from py_exodus.hands.route import find
from py_exodus.screens.vendor_dialog import GuildVendorDialog, HealerVendorDialog
from py_exodus.world.chests import MOST_BOOTY


#: The Book's kind of shop for each of the game's vendor types: its one home.
KINDS = {
    "FOOD": "grocer", "HEALER": "healer", "GUILDITEM": "guild", "WEAPON": "weapons", "ARMOR": "armour",
    **{vendor: seller for seller, vendor in LINE_SELLERS.items()},
}


@dataclass(frozen=True)
class Lot:
    """What the guild sells at a time."""

    letter: str
    size: int
    price: int
    held: str  # what a Member's own are called


#: By shop and need; the lots and their keys are the game's.
SUPPLIES = {
    ("guild", need): Lot(GuildVendorDialog.LIST_NAMES[name][0].lower(), *guild_lots()[name], held)
    for need, name, held in (
        ("torches", "torch", "torches"), ("keys", "key", "keys"), ("gems", "gem", "gems"),
        ("time_stops", "powder", "powders"),
    )
}


@dataclass(frozen=True)
class Smith:
    """A smith's kind of gear: the pieces dealt in, by their letters
    (entities/gear.py), and how a member comes to use one, or hands one on."""

    deals_in: str
    key: str  # the command to use another piece, and its two questions
    who: str
    which: str
    kind: str  # what to hand on, as H names it, and its question which
    hand_which: str
    used: Callable[[Member], str]
    pack: Callable[[Member], str]
    allowed: Callable[[Member], str]


SMITHS = {
    kind: Smith("".join(sorted(letter(SMITH_GEAR[kind].pieces, piece) for piece in SMITH_GEAR[kind].sold)), *how)
    for kind, how in zip(
        SMITH_KINDS,
        (
            (
                "r", "ready:member", "ready:weapon", "w", "hand:weapon",
                lambda m: m.weapon, lambda m: m.weapons, lambda m: m.may_ready,
            ),
            (
                "w", "wear:member", "wear:armour", "a", "hand:armour",
                lambda m: m.armour, lambda m: m.armours, lambda m: m.may_wear,
            ),
        ),
    )
}  # fmt: skip


@dataclass(frozen=True)
class Service:
    """What the healer does for one member."""

    number: str
    price: int
    #: How badly a member needs it, with the order's amount; 0: not at all.
    lack: Callable[[Member, int], float]


def poisoned(m: Member, _: int = 0) -> bool:
    return m.status == "poisoned"


def hurt(m: Member, percent: int) -> float:
    """The share of hit points gone; 0 for one who has enough."""
    return (1 - m.hp / m.max_hp) * (m.alive and m.hp < hp_at(percent, m.max_hp, poisoned(m)))


def dead(m: Member, _: int = 0) -> bool:
    return m.status == "dead"


def ashes(m: Member, _: int = 0) -> bool:
    return m.status == "ashes"


#: By need: how badly a member lacks it, with the order's amount; 0: not at
#: all. For "hp" the amount is the percentage wanted. The healer, the
#: spells and the fountains all ask it here.
LACKS: dict[str, Callable[[Member, int], float]] = {"hp": hurt, "cured": poisoned, "alive": dead}


#: By shop and need. For "hp" the amount is the percentage wanted. The
#: numbers and prices are the game's.
_PRICE, _NUMBER = healer_prices(), HealerVendorDialog.NUMBERS
SERVICES = {
    ("healer", "cured"): (Service(_NUMBER[CURE], _PRICE[CURE], LACKS["cured"]),),
    ("healer", "hp"): (Service(_NUMBER[HEAL], _PRICE[HEAL], LACKS["hp"]),),
    ("healer", "alive"): (
        Service(_NUMBER[RAISE], _PRICE[RAISE], LACKS["alive"]),
        Service(_NUMBER[RECALL], _PRICE[RECALL], ashes),
    ),
}


def join_gold(order: Order, sight: Sight, speaker: int, cost: int) -> Do | Failed | None:
    """Everyone's gold to the speaker, a member's number. None: they have
    ``cost``, or all there is, or all one purse holds."""
    purse, gold = sight.members[speaker - 1].gold, sight.gold
    if purse >= min(cost, gold, MOST_GOLD):
        return None
    trial = f"{cost} of {gold} gold to {speaker}"
    return attempt(order, Do("j", (("join:member", str(speaker)),), trial))


def make_room(order: Order, sight: Sight, opener: int) -> Do | Failed | None:
    """Room in the purse of who opens a chest, a member's number, for the
    most it may hold: what they have more than the poorest of the living is
    shared between the two (user, 2026-12-28). None: they have it, or nobody
    could give it them."""
    living = sight.living
    poorest = min(living, key=lambda i: living[i].gold)
    more = (living[opener].gold - living[poorest].gold) // 2
    room = MOST_GOLD - living[opener].gold
    if room >= MOST_BOOTY or room + more < MOST_BOOTY:
        return None
    asked = ("hand:from", str(opener)), ("hand:to", str(poorest)), ("hand:what", "g"), ("hand:amount", str(more))
    return attempt(order, Do("h", asked, f"{more} gold from {opener} to {poorest}"))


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
