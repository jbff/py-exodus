"""Which piece of gear is best, and who hands which piece to whom, as
entities/gear.py has it, by the letters the hands press. ``shop``
names the kind of gear: "weapons" or "armour"."""
from __future__ import annotations

from functools import cache

from py_exodus.entities.gear import SMITH_GEAR, Holder, best_first, best_held, gift, smith_prices
from py_exodus.hands.eyes import Member, Sight, letter
from py_exodus.hands.shops import SMITHS
from py_exodus.screens.final import EXODUS_MAP_ID


@cache
def ranked(shop: str, castle: bool = False) -> str:
    """The pieces by their letters, the best first, and last "a", nothing;
    ``castle``: as they rank in the Castle of Death."""
    return "".join(letter(SMITH_GEAR[shop].pieces, piece) for piece in best_first(shop, castle))


@cache
def prices(shop: str) -> dict[str, int]:
    """What every smith of the kind sells, by letter, at its price."""
    return {letter(SMITH_GEAR[shop].pieces, piece): price for piece, price in smith_prices(shop).items()}


def _holder(shop: str, m: Member) -> Holder:
    smith = SMITHS[shop]
    return Holder(smith.allowed(m), smith.used(m), tuple(smith.pack(m)))


def best_of(shop: str, m: Member, castle: bool = False) -> str:
    """The best they carry and may use, in use or in the pack; "a": nothing."""
    return best_held(ranked(shop, castle), _holder(shop, m))


def hand_on(sight: Sight, shop: str) -> tuple[int, int, str] | None:
    """The gift that helps most (entities/gear ``gift``), or None."""
    return gift(ranked(shop, sight.map_id == EXODUS_MAP_ID), {i: _holder(shop, m) for i, m in sight.living.items()})
