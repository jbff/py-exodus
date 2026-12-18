"""Which piece of gear is best, and who hands which piece to whom. ``shop``
names the kind of gear: "weapons" or "armour"."""
from __future__ import annotations

from functools import cache

from py_exodus.constants import ArmorType, WeaponType
from py_exodus.entities.gear import BEST_ARMORS, BEST_WEAPONS, smith_prices
from py_exodus.hands.eyes import Member, Sight, letter
from py_exodus.hands.shops import SMITHS

#: By shop: the pieces by their letters, the best first.
BEST = {
    "weapons": "".join(letter(WeaponType, piece) for piece in BEST_WEAPONS),
    "armour": "".join(letter(ArmorType, piece) for piece in BEST_ARMORS),
}


_KINDS = {"weapons": WeaponType, "armour": ArmorType}


@cache
def prices(shop: str) -> dict[str, int]:
    """What every smith of the kind sells, by letter, at its price."""
    return {letter(_KINDS[shop], piece): price for piece, price in smith_prices(shop).items()}


def best(shop: str, pieces: str, allowed: str) -> str:
    """The best of the pieces that is allowed; "a" if there is none."""
    return next((piece for piece in BEST[shop] if piece in pieces and piece in allowed), "a")


def best_of(shop: str, m: Member) -> str:
    """The best they carry and may use, in use or in the pack."""
    smith = SMITHS[shop]
    return best(shop, smith.used(m) + smith.pack(m), smith.allowed(m))


def hand_on(sight: Sight, shop: str) -> tuple[int, int, str] | None:
    """The gift that helps most: giver, taker and the piece, out of the
    giver's pack. None: nobody is helped. Every gift gives the taker a better
    best and leaves the giver theirs, so none ever comes back."""
    smith, rank = SMITHS[shop], (BEST[shop] + "a").index
    own = {i: best_of(shop, m) for i, m in sight.living.items()}
    gifts = {}
    for giver, m in sight.living.items():
        pack = smith.pack(m)
        if smith.used(m) != own[giver]:
            pack = pack.replace(own[giver], "", 1)  # they will use it themselves
        for piece in pack:
            for taker, other in sight.living.items():
                if piece in smith.allowed(other) and rank(piece) < rank(own[taker]):
                    gifts[giver, taker, piece] = rank(own[taker]) - rank(piece)
    return max(gifts, key=gifts.__getitem__, default=None)
