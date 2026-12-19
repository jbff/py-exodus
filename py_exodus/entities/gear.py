"""Weapons and armour: which class may use each, and which weapons shoot.

py-exodus's own tables (they replaced gdx-exodus's weapons.xml and
armors.xml, 2026-12-09). Hands and skin are open to every class.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from functools import cache
from typing import Any, NamedTuple

from py_exodus.constants import ArmorType, Profession, WeaponType

# What each class may ready (Book of Lore, LairWare ReadyWeapon).
_CLERIC_WEAPONS: frozenset[WeaponType] = frozenset({WeaponType.DAGGER, WeaponType.MACE, WeaponType.EXOTIC})
_WIZARD_WEAPONS: frozenset[WeaponType] = frozenset({WeaponType.DAGGER, WeaponType.EXOTIC})
_THIEF_WEAPONS: frozenset[WeaponType] = frozenset(
    {
        WeaponType.DAGGER,
        WeaponType.MACE,
        WeaponType.SLING,
        WeaponType.AXE,
        WeaponType.BOW,
        WeaponType.SWORD,
        WeaponType.EXOTIC,
    }
)
_FIGHTER_WEAPONS: frozenset[WeaponType] = frozenset(wt for wt in WeaponType if wt != WeaponType.NONE)
_RANGER_WEAPONS: frozenset[WeaponType] = _FIGHTER_WEAPONS - frozenset(
    {WeaponType.GLOVES, WeaponType.AXE_P4, WeaponType.BOW_P4, WeaponType.SWORD_P4}
)

PROFESSION_WEAPONS: dict[Profession, frozenset[WeaponType]] = {
    Profession.FIGHTER: _FIGHTER_WEAPONS,
    Profession.PALADIN: _FIGHTER_WEAPONS,
    Profession.BARBARIAN: _FIGHTER_WEAPONS,
    Profession.LARK: _FIGHTER_WEAPONS,
    Profession.RANGER: _RANGER_WEAPONS,
    Profession.THIEF: _THIEF_WEAPONS,
    Profession.CLERIC: _CLERIC_WEAPONS,
    Profession.DRUID: _CLERIC_WEAPONS,
    Profession.ILLUSIONIST: _CLERIC_WEAPONS,
    Profession.WIZARD: _WIZARD_WEAPONS,
    Profession.ALCHEMIST: _WIZARD_WEAPONS,
}

# What each class may wear (Book of Lore, LairWare WearArmour).
_WIZARD_ARMORS: frozenset[ArmorType] = frozenset({ArmorType.CLOTH, ArmorType.EXOTIC})
_THIEF_ARMORS: frozenset[ArmorType] = frozenset({ArmorType.CLOTH, ArmorType.LEATHER, ArmorType.EXOTIC})
_CLERIC_ARMORS: frozenset[ArmorType] = frozenset(
    {ArmorType.CLOTH, ArmorType.LEATHER, ArmorType.CHAIN, ArmorType.EXOTIC}
)
_PALADIN_ARMORS: frozenset[ArmorType] = frozenset(
    {ArmorType.CLOTH, ArmorType.LEATHER, ArmorType.CHAIN, ArmorType.PLATE, ArmorType.EXOTIC}
)
_FIGHTER_ARMORS: frozenset[ArmorType] = frozenset(at for at in ArmorType if at != ArmorType.NONE)

PROFESSION_ARMORS: dict[Profession, frozenset[ArmorType]] = {
    Profession.FIGHTER: _FIGHTER_ARMORS,
    Profession.RANGER: _FIGHTER_ARMORS,
    Profession.PALADIN: _PALADIN_ARMORS,
    Profession.CLERIC: _CLERIC_ARMORS,
    Profession.THIEF: _THIEF_ARMORS,
    Profession.BARBARIAN: _THIEF_ARMORS,
    Profession.ILLUSIONIST: _THIEF_ARMORS,
    Profession.WIZARD: _WIZARD_ARMORS,
    Profession.ALCHEMIST: _WIZARD_ARMORS,
    Profession.DRUID: _WIZARD_ARMORS,
    Profession.LARK: _WIZARD_ARMORS,
}

#: Missile weapons reach 16 squares (LairWare Shoot, UltimaSpellCombat.c:
#: 708-731); the rest strike the next square.
RANGED_WEAPONS: frozenset[WeaponType] = frozenset(
    {WeaponType.DAGGER, WeaponType.SLING, WeaponType.BOW, WeaponType.BOW_P2, WeaponType.BOW_P4}
)
#: A thrown dagger is lost when it lands past the next square or misses.
LOST_WHEN_THROWN: frozenset[WeaponType] = frozenset({WeaponType.DAGGER})
MISSILE_RANGE = 16

#: The best first: the old autoplay's order (user, 2026-12-18). A bow
#: strikes from afar, so every bow comes first, the plain one before the
#: Exotic; then the +4 blades, the gloves and the +2 blades; then the sling,
#: which strikes from afar too (user, 2026-12-18), before the plain blades.
#: A Thief, a Fighter, a Paladin, a Barbarian, a Lark and a Ranger may ready
#: a sling.
BEST_WEAPONS: tuple[WeaponType, ...] = (
    WeaponType.BOW_P4,
    WeaponType.BOW_P2,
    WeaponType.BOW,
    WeaponType.EXOTIC,
    WeaponType.SWORD_P4,
    WeaponType.AXE_P4,
    WeaponType.GLOVES,
    WeaponType.SWORD_P2,
    WeaponType.AXE_P2,
    WeaponType.SLING,
    WeaponType.SWORD_2H,
    WeaponType.SWORD,
    WeaponType.AXE,
    WeaponType.MACE,
    WeaponType.DAGGER,
)
BEST_ARMORS: tuple[ArmorType, ...] = (
    ArmorType.EXOTIC,
    ArmorType.PLATE_P2,
    ArmorType.CHAIN_P2,
    ArmorType.PLATE,
    ArmorType.CHAIN,
    ArmorType.LEATHER,
    ArmorType.CLOTH,
)
#: What the smiths buy and sell.
SMITHS_WEAPONS: frozenset[WeaponType] = frozenset(
    {
        WeaponType.DAGGER,
        WeaponType.MACE,
        WeaponType.SLING,
        WeaponType.AXE,
        WeaponType.BOW,
        WeaponType.SWORD,
        WeaponType.SWORD_2H,
    }
)
SMITHS_ARMORS: frozenset[ArmorType] = frozenset({ArmorType.CLOTH, ArmorType.LEATHER, ArmorType.CHAIN, ArmorType.PLATE})


#: The smiths' kinds of gear, as their shops are named.
SMITH_KINDS = ("weapons", "armour")


class Gear(NamedTuple):
    """One kind of gear: its pieces, the best first, what the smiths deal
    in, and its class and an item's field in data/shops.json."""

    pieces: type[WeaponType] | type[ArmorType]
    best: tuple[Any, ...]
    sold: frozenset[Any]
    vendor: str
    field: str


#: By the smiths' kind.
SMITH_GEAR = dict(
    zip(
        SMITH_KINDS,
        (
            Gear(WeaponType, BEST_WEAPONS, SMITHS_WEAPONS, "WEAPON", "weapon_type"),
            Gear(ArmorType, BEST_ARMORS, SMITHS_ARMORS, "ARMOR", "armor_type"),
        ),
    )
)


@cache
def smith_prices(kind: str) -> dict[WeaponType | ArmorType, int]:
    """Each piece every smith sells, at its price, for ``kind``, "weapons" or
    "armour": the game's own shops (data/shops.json), but Dawn's, which is
    there only at dawn."""
    from py_exodus.assets import AssetManager

    assets = AssetManager()
    assets.load_definitions()
    gear = SMITH_GEAR[kind]
    shops = [
        {gear.pieces[getattr(item, gear.field)]: item.price for item in shop.items}
        for shop in assets.vendor_classes[gear.vendor].vendors if shop.id != "DAWN"
    ]  # fmt: skip
    return {piece: price for piece, price in shops[0].items() if all(s.get(piece) == price for s in shops)}


def to_buy(
    rank: Callable[[Any], int], prices: Mapping[Any, int], members: Mapping[Any, tuple[Collection, Any]], gold: int
) -> tuple[Any, Any] | None:
    """The best piece ``gold`` buys that betters what one of the ``members``
    has, and for whom: the one with the worst. ``members``: what each may
    use, and the best they have; ``rank``: 0 is the best piece. None: the
    gold buys nobody anything better."""
    options = [
        (rank(piece), -rank(own), who, piece)
        for who, (allowed, own) in members.items()
        for piece, price in prices.items()
        if price <= gold and piece in allowed and rank(piece) < rank(own)
    ]
    return min(options, key=lambda o: o[:2])[2:] if options else None


def can_ready(profession: Profession | str, weapon: WeaponType) -> bool:
    if weapon == WeaponType.NONE:
        return True
    prof = _profession(profession)
    return prof is None or weapon in PROFESSION_WEAPONS.get(prof, _FIGHTER_WEAPONS)


def can_wear(profession: Profession | str, armor: ArmorType) -> bool:
    if armor == ArmorType.NONE:
        return True
    prof = _profession(profession)
    return prof is None or armor in PROFESSION_ARMORS.get(prof, _FIGHTER_ARMORS)


def _profession(profession: Profession | str) -> Profession | None:
    if isinstance(profession, Profession):
        return profession
    text = str(profession).strip()
    for p in Profession:
        if text.upper() in (p.name, str(p.value).upper()):
            return p
    return None


def _title(c64: str) -> str:
    """A C64 gear name in title case for py-exodus's own screens (user
    2026-12-09: capitals stand out too much there; the messages keep the
    C64's): "SWD" spelled out, so "2-H-SWD" is "2-H Sword", "+2 SWD"
    "+2 Sword"."""
    words = c64.replace("2-H-SWD", "2-H SWD").split()
    return " ".join("Sword" if w == "SWD" else w if w[0].isdigit() else w.capitalize()
                    for w in words)


def _titles(names: dict) -> dict[str, str]:
    return {kind.name: _title(name) for kind, name in names.items()}


#: Title-case names by enum name, for the panel, Ztats and the roster.
def weapon_titles() -> dict[str, str]:
    from py_exodus.c64_text import WEAPON_NAMES

    return _titles(WEAPON_NAMES)


def armour_titles() -> dict[str, str]:
    from py_exodus.c64_text import ARMOUR_NAMES

    return _titles(ARMOUR_NAMES)
