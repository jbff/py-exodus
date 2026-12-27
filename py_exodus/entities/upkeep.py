"""What keeping the party costs, said once for the planner, the hands and
the paper game: the healer's prices, the gold kept back for the dead, the
food bought at a grocer and eaten on the way, how a poisoned member counts
as hurt, and the gold a chest brings.

The prices are the game's own (data/shops.json). The planner and the hands
of Autoplay 2.0 each read these here, and neither asks the other for them.
"""
from __future__ import annotations

from collections.abc import Iterable
from functools import cache

from py_exodus.constants import MOST_FOOD, Status

#: The healer's services, as data/shops.json names them.
CURE, HEAL, RAISE, RECALL = "CURE", "FULLHEAL", "RESURRECT", "RECALL"

#: A member's status as Autoplay 2.0 words it, the healer's "dead" and "ashes" too.
STATUS_WORDS = {Status.GOOD: "good", Status.POISONED: "poisoned", Status.DEAD: "dead", Status.ASHES: "ashes"}

#: Food, as piece_prices and the cost table's outcomes name it.
FOOD = "food"

#: Points of the percentage a poisoned member may be short of it: the poison
#: takes a hit point again before the others are served.
POISON = 10


@cache
def _shops(kind: str) -> tuple[dict[str, tuple[int, int]], ...]:
    """Each shop of the kind: what it sells, by name, as how many at what price."""
    from py_exodus.assets import AssetManager

    assets = AssetManager()
    assets.load_definitions()
    return tuple(
        {i.heal_type or i.guild_item_type: (i.quantity or 1, i.price) for i in shop.items}
        for shop in assets.vendor_classes[kind].vendors
    )


def _one_price(kind: str) -> dict[str, tuple[int, int]]:
    first, *others = _shops(kind)
    if any(shop != first for shop in others):
        raise ValueError(f"the {kind} shops differ")
    return first


def healer_prices() -> dict[str, int]:
    """Each service, at its price: the same at every healer."""
    return {name: price for name, (_, price) in _one_price("HEALER").items()}


def guild_lots() -> dict[str, tuple[int, int]]:
    """What a guild sells at a time, by name: how many, at what price."""
    return _one_price("GUILDITEM")


#: Who sells lines, and the game's vendor type of each.
LINE_SELLERS = {"pub": "TAVERNINFO", "oracle": "ORACLEINFO"}


@cache
def lines_sold(seller: str) -> dict[int, str]:
    """The lines of a pub or an oracle by their price, the cheapest first:
    the same at every one of them. Each is had for its own price, whichever
    were bought before (screens/vendor_dialog), and none is sold by both."""
    from py_exodus.assets import AssetManager

    assets, kind = AssetManager(), LINE_SELLERS[seller]
    assets.load_definitions()
    items = (i for shop in assets.vendor_classes[kind].vendors for i in shop.items)
    return dict(sorted({i.price: i.description or "" for i in items if i.item_type == kind and i.price}.items()))


@cache
def lots_sold() -> dict[str, tuple[int, int]]:
    """What is counted by the piece, as a shop sells it: how many at a time,
    at what price. Food, torch, key, gem, powder, and the cheapest weapon
    and armour (dagger, cloth)."""
    from py_exodus.constants import ArmorType, WeaponType
    from py_exodus.entities.gear import smith_prices

    food = {price // quantity for shop in _shops("FOOD") for quantity, price in shop.values()}
    if len(food) != 1:
        raise ValueError(f"the grocers differ: {sorted(food)}")
    for name, (quantity, price) in guild_lots().items():
        if price % quantity:
            raise ValueError(f"{name}: {price} gold for {quantity} does not divide")
    return {
        FOOD: (1, food.pop()), **guild_lots(),
        "dagger": (1, smith_prices("weapons")[WeaponType.DAGGER]), "cloth": (1, smith_prices("armour")[ArmorType.CLOTH]),
    }


@cache
def piece_prices() -> dict[str, int]:
    """Gold for one of each of ``lots_sold``."""
    return {item: price // quantity for item, (quantity, price) in lots_sold().items()}


def pieces_for(item: str, gold: int) -> int:
    """How many of ``item`` that much gold buys, in the lots it is sold in."""
    quantity, price = lots_sold()[item]
    return gold // price * quantity


def fee(status: str) -> int:
    """What bringing a member back costs at a healer: a raising for one who is
    "dead", a recall for one in "ashes"; nothing for the living."""
    prices = {STATUS_WORDS[Status.DEAD]: healer_prices()[RAISE], STATUS_WORDS[Status.ASHES]: healer_prices()[RECALL]}
    return prices.get(status, 0)


def kept_for_the_dead(statuses: Iterable[str]) -> int:
    """The gold not spent on anything else: the fee of each member's status.
    Nothing while all live."""
    return sum(map(fee, statuses))


def with_spare(amount: int, spare: int) -> int:
    """``amount`` and ``spare`` percent more, to be eaten on the way."""
    return amount * (100 + spare) // 100


def time_stops(powders: Iterable[int], casters: Iterable[bool]) -> int:
    """How often a party can count on stopping time: once by each powder of
    its members, and once by the spell, however many have the magic for it
    and however much: it may go in a fight first."""
    return sum(powders) + any(casters)


def bill(item: str, short: int, used: int) -> int:
    """Gold for ``short`` of ``item``, bought by a party that uses up ``used``
    of it before it holds what it bought: those are paid for too, or it comes
    home short. A shop sells whole lots only."""
    quantity, price = lots_sold()[item]
    return -(-(short + used) // quantity) * price


def hp_at(percent: int, max_hp: int, poisoned: int = 0) -> int:
    """The hit points that make ``percent`` of ``max_hp``, the poison's share
    (``POISON``) taken off the bar: what a heal must bring a member to."""
    return -(-(percent - POISON * poisoned) * max_hp // 100)


def lacking(held: int, each: int) -> int:
    """What one member lacks of a bar of their own: each eats, starves and
    heals on what they hold (the planner sums it, quest/view ``gap``; the
    hands' grocer asks it member by member)."""
    return max(0, each - held)


def equal_share(foods: Iterable[int], eaters: int) -> int:
    """What each of ``eaters`` holds once ``foods``, all the party carries,
    is shared out evenly among them: whole rations, and no more than a member
    can carry."""
    return min(MOST_FOOD, sum(foods) // eaters)


def spare_rations(living: int) -> int:
    """Rations asked for beyond what is lacking: one for each of the living,
    who eat on, and whom sharing may leave a ration short."""
    return living


def spare_for_each(short: int) -> int:
    """Rations asked for one member who lacks ``short``: what is lacking, and
    their spare (``spare_rations`` of one)."""
    return rations_to_buy(short, 0, 1)


def rations_to_buy(wanted: int, held: int, living: int) -> int:
    """Rations the grocer is asked for, for ``wanted`` in all: what is
    lacking, and the spare ones."""
    return wanted + spare_rations(living) - held


def rations_eaten(outside: int, inside: int = 0) -> int:
    """Rations a living member eats in ``outside`` turns on Sosaria and
    ``inside`` turns anywhere else, rounded up: the game's rates
    (Party.age_chars), a tenth of a ration a turn on Sosaria and on every
    4th turn off it."""
    # Read here, not at the top: entities.party reads this module as it loads.
    from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, FOOD_TENTHS_PER_RATION

    tenths = outside * AGE_EVERY_OFF_SOSARIA + inside
    return -(-tenths // (FOOD_TENTHS_PER_RATION * AGE_EVERY_OFF_SOSARIA))


@cache
def _booty() -> float:
    """A chest's gold as the game rolls it (world/chests.booty_gold), on
    average over its rolls."""
    from py_exodus.world.chests import ROLLS, booty_gold

    rolls = range(ROLLS)
    return sum(booty_gold(r) for r in rolls) / len(rolls)


@cache
def chest_gold_spell() -> int:
    """The gold a chest opened by the chest spell brings, expected: all its
    booty, as the spell springs no trap."""
    return round(_booty())


@cache
def chest_gold_hand() -> int:
    """The gold a chest opened by hand brings, expected: its booty, less
    what a bomb leaves none of (world/chests.py's trap odds). The dodge is
    not counted."""
    from py_exodus.world.chests import BOMB, trap_odds

    return round(_booty() * (1 - trap_odds()[BOMB]))
