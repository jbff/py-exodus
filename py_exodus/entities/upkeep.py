"""What keeping the party costs, said once for the planner, the hands and
the paper game: the healer's prices, the gold kept back for the dead, the
food bought at a grocer, and how a poisoned member counts as hurt.

The prices are the game's own (data/shops.json). Neither half of Autoplay
2.0 imports the other; both read these.
"""
from __future__ import annotations

from functools import cache

#: The healer's services, as data/shops.json names them.
CURE, HEAL, RAISE, RECALL = "CURE", "FULLHEAL", "RESURRECT", "RECALL"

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


def kept_for_the_dead(dead: int, ashes: int) -> int:
    """The gold not spent on anything else: a raising for each of the dead,
    a recall for each in ashes. Nothing while all live."""
    prices = healer_prices()
    return dead * prices[RAISE] + ashes * prices[RECALL]


def with_spare(amount: int, spare: int) -> int:
    """``amount`` and ``spare`` percent more, to be eaten on the way."""
    return amount * (100 + spare) // 100


def rations_to_buy(wanted: int, held: int, living: int) -> int:
    """Rations the grocer is asked for, for ``wanted`` in all: what is
    lacking, and one more for each of the living, who eat on, and whom
    sharing may leave a ration short."""
    return wanted + living - held
