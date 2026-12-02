"""Equipment ranking, chest-loot handoff, and shop-upgrade planning for Full Autoplay."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from py_exodus.constants import ArmorType, Profession, WeaponType

if TYPE_CHECKING:
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party

# Profession-allowed weapon sets (matching data/weapons.json)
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

# Profession-allowed armor sets (matching data/armors.json)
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

# Power ranking (higher is strictly better)
WEAPON_RANK: dict[WeaponType, int] = {
    WeaponType.NONE: 0,
    WeaponType.DAGGER: 1,
    WeaponType.MACE: 2,
    WeaponType.AXE: 3,
    WeaponType.SWORD: 4,
    WeaponType.SWORD_2H: 5,
    WeaponType.SLING: 6,
    WeaponType.BOW: 7,
    WeaponType.AXE_P2: 8,
    WeaponType.SWORD_P2: 9,
    WeaponType.BOW_P2: 10,
    WeaponType.GLOVES: 11,
    WeaponType.AXE_P4: 12,
    WeaponType.SWORD_P4: 13,
    WeaponType.BOW_P4: 14,
    WeaponType.EXOTIC: 15,
}

ARMOR_RANK: dict[ArmorType, int] = {
    ArmorType.NONE: 0,
    ArmorType.CLOTH: 1,
    ArmorType.LEATHER: 2,
    ArmorType.CHAIN: 3,
    ArmorType.PLATE: 4,
    ArmorType.CHAIN_P2: 5,
    ArmorType.PLATE_P2: 6,
    ArmorType.EXOTIC: 7,
}


@dataclass(frozen=True)
class ShopUpgrade:
    """Represents a concrete shop purchase for a specific party member."""

    member_idx: int  # 1-based
    kind: str  # "weapon" or "armor"
    item_letter: str
    price: int
    dawn_only: bool
    rank_gain: int


# Shop upgrade ladders: (type, vendor_letter, price, dawn_only)
_WEAPON_LADDER: tuple[tuple[WeaponType, str, int, bool], ...] = (
    (WeaponType.DAGGER, "b", 5, False),
    (WeaponType.MACE, "c", 30, False),
    (WeaponType.SLING, "d", 60, False),
    (WeaponType.SWORD, "g", 200, False),
    (WeaponType.SWORD_2H, "h", 250, False),
    (WeaponType.BOW, "f", 350, False),
    (WeaponType.AXE_P2, "i", 400, True),
    (WeaponType.SWORD_P2, "k", 800, True),
    (WeaponType.BOW_P2, "j", 1050, True),
    (WeaponType.AXE_P4, "m", 2700, True),
    (WeaponType.SWORD_P4, "o", 4550, True),
    (WeaponType.BOW_P4, "n", 6550, True),
)

_ARMOR_LADDER: tuple[tuple[ArmorType, str, int, bool], ...] = (
    (ArmorType.CLOTH, "b", 75, False),
    (ArmorType.LEATHER, "c", 195, False),
    (ArmorType.CHAIN, "d", 575, False),
    (ArmorType.PLATE, "e", 2500, False),
    (ArmorType.CHAIN_P2, "f", 6130, True),
    (ArmorType.PLATE_P2, "g", 8250, True),
)


def can_use_weapon(member: Character, wt: WeaponType) -> bool:
    """Return True if ``member``'s profession can ready ``wt``."""
    return wt in PROFESSION_WEAPONS.get(member.profession, _FIGHTER_WEAPONS)


def can_use_armor(member: Character, at: ArmorType) -> bool:
    """Return True if ``member``'s profession can wear ``at``."""
    return at in PROFESSION_ARMORS.get(member.profession, _FIGHTER_ARMORS)


_RANGED_BOWS: frozenset[WeaponType] = frozenset(
    {WeaponType.BOW, WeaponType.BOW_P2, WeaponType.BOW_P4}
)


def _weapon_score(wt: WeaponType, prefer_ranged: bool) -> int:
    rank = WEAPON_RANK.get(wt, 0)
    if prefer_ranged and wt in _RANGED_BOWS:
        return rank + 10
    return rank


# Brief item B (user ruling 2026-11-25): once a member's weapon is the
# Exotic, a plain Bow is its spare for fights where nothing can be reached
# (auto-combat readies it there and readies the Exotic again after).
SPARE_BOW = WeaponType.BOW
SPARE_BOW_PRICE = 350  # vendor.xml "f", every weapon shop


def owns_exotic_weapon(member: Character) -> bool:
    return member.weapon == WeaponType.EXOTIC or member.weapons.get(WeaponType.EXOTIC, 0) > 0


def has_spare_bow(member: Character) -> bool:
    return member.weapon == SPARE_BOW or member.weapons.get(SPARE_BOW, 0) > 0


def wants_spare_bow(member: Character) -> bool:
    """The member's weapon is the Exotic (readied, or in the pack while the
    spare Bow is readied) and it can use a plain Bow."""
    return (
        can_use_weapon(member, SPARE_BOW)
        and owns_exotic_weapon(member)
        and member.weapon in (WeaponType.EXOTIC, SPARE_BOW)
    )


def _member_weapon_score(member: Character, wt: WeaponType, prefer_ranged: bool) -> int:
    """``_weapon_score`` for ``member``: a plain Bow never outranks an Exotic
    the member owns, in either mode, so the Exotic stays its weapon and the
    Bow its spare (item B)."""
    if wt == SPARE_BOW and owns_exotic_weapon(member):
        return WEAPON_RANK[SPARE_BOW]
    return _weapon_score(wt, prefer_ranged)


def best_owned_weapon(member: Character, prefer_ranged: bool = True) -> WeaponType | None:
    """Return the best usable weapon in ``member.weapons`` strictly better than equipped."""
    cur_rank = _member_weapon_score(member, member.weapon, prefer_ranged)
    best: WeaponType | None = None
    best_rank = cur_rank
    for wt, cnt in member.weapons.items():
        if cnt <= 0 or wt == WeaponType.NONE or not can_use_weapon(member, wt):
            continue
        r = _member_weapon_score(member, wt, prefer_ranged)
        if r > best_rank:
            best = wt
            best_rank = r
    return best


def best_owned_armor(member: Character) -> ArmorType | None:
    """Return the best usable armor in ``member.armors`` strictly better than equipped."""
    cur_rank = ARMOR_RANK.get(member.armor, 0)
    best: ArmorType | None = None
    best_rank = cur_rank
    for at, cnt in member.armors.items():
        if cnt <= 0 or at == ArmorType.NONE or not can_use_armor(member, at):
            continue
        r = ARMOR_RANK.get(at, 0)
        if r > best_rank:
            best = at
            best_rank = r
    return best


def _keeps_spare_bow(member, wt: WeaponType) -> bool:
    """``wt`` is the member's one spare Bow (item B): never handed on."""
    return wt == SPARE_BOW and wants_spare_bow(member) and member.weapons.get(SPARE_BOW, 0) <= 1


def best_hand_transfer(party: Party, prefer_ranged: bool = True) -> tuple[int, int] | None:
    """Find a useful ``H`` (Hand Equipment) transfer from one member to another.

    ``(from, to)`` of ``hand_offer``; see there."""
    offer = hand_offer(party, prefer_ranged)
    return None if offer is None else (offer[0], offer[1])


def hand_offer(
    party: Party, prefer_ranged: bool = True
) -> tuple[int, int, tuple[str, str]] | None:
    """``(from, to, (kind, letter))`` for a useful ``H``: the giver's spare
    weapons (``cnt > 0 and w != m1.weapon``) in order, then its spare
    armour, the first one some other member can use and that strictly
    upgrades their gear (and the giver doesn't itself prefer to equip
    anything). ``kind``/``letter`` are the LairWare HandEquip answers
    (W/A, B-P / B-H, UltimaMain.c:1886-1939).

    A spare nobody takes doesn't end the giver's turn: the pick goes on to
    its next item, armour included. A member's one spare Bow (item B) is
    never offered (review of 42a1142); a spare weapon without a taker used
    to block the armour the same way (review of 4458b6f, Minor 4).
    """
    for i, m1 in enumerate(party.members):
        if m1.is_dead():
            continue
        # If m1 wants to equip something they already hold, let R/W run first.
        if best_owned_weapon(m1, prefer_ranged) is not None or best_owned_armor(m1) is not None:
            continue

        for picked_w, cnt in m1.weapons.items():
            if cnt <= 0 or picked_w == m1.weapon or _keeps_spare_bow(m1, picked_w):
                continue
            # Scored the way the receiver will choose what to ready: by raw
            # rank, a spare Exotic went to a bow-armed Fighter on a ship,
            # who kept the bow, so it went back, every step (batch 1c7525f
            # seed 17: 16,500 steps parked handing it to and fro, starved).
            for j, m2 in enumerate(party.members):
                if j == i or m2.is_dead():
                    continue
                # Never hand over a duplicate: a member who already owns one
                # (equipped or not) gains nothing, and the sender loses it
                # (the dig-site loop: dig exotic, hand it on, dig again...).
                if m2.weapons.get(picked_w, 0) > 0 or m2.weapon == picked_w:
                    continue
                if (picked_w == SPARE_BOW and wants_spare_bow(m2)) or (
                    can_use_weapon(m2, picked_w)
                    and _member_weapon_score(m2, picked_w, prefer_ranged)
                    > _member_weapon_score(m2, m2.weapon, prefer_ranged)
                ):
                    return (i + 1, j + 1, ("w", chr(ord("a") + list(WeaponType).index(picked_w))))

        for picked_a, cnt in m1.armors.items():
            if cnt <= 0 or picked_a == m1.armor:
                continue
            a_rank = ARMOR_RANK.get(picked_a, 0)
            for j, m2 in enumerate(party.members):
                if j == i or m2.is_dead():
                    continue
                if m2.armors.get(picked_a, 0) > 0 or m2.armor == picked_a:
                    continue
                if can_use_armor(m2, picked_a) and a_rank > ARMOR_RANK.get(m2.armor, 0):
                    return (i + 1, j + 1, ("a", chr(ord("a") + list(ArmorType).index(picked_a))))

    return None


#: A member under this much food is fed from the fullest member at once.
FEED_BELOW = 10


def food_hand_off(party: Party) -> tuple[int, int, int] | None:
    """``(from, to, amount)`` (1-based) for an ``H``-``F`` that feeds a member
    under ``FEED_BELOW`` food from the fullest other member, or ``None``.

    LairWare HandEquip 'F' (UltimaMain.c:1791-1814) moves food between any
    two members; it checks only that both slots hold a character
    (``Player[..][17]``, UltimaMain.c:1757-1783), so the dead give and take
    too. Seed 3 at bdbd73a: the Fighter sat at 0 food while two others had
    100, died, and was raised at 0 HP and 0 food again and again, dying on
    the next food tick (EatFood, UltimaMisc.c:1468-1486), until the gold ran
    out. Living members are fed first, then a dead one (fed before the
    healer raises it). The giver keeps at least what the taker gets, and
    the taker ends at ``FEED_BELOW`` or more, so it never hands back.
    """
    members = list(enumerate(party.members))
    hungry = sorted(
        (im for im in members if im[1].food < FEED_BELOW),
        key=lambda im: (im[1].is_disabled(), im[1].food),
    )
    for t, taker in hungry:
        g, giver = max(
            ((i, m) for i, m in members if i != t),
            key=lambda im: im[1].food,
            default=(None, None),
        )
        if giver is None or giver.food - taker.food < 2 * FEED_BELOW:
            continue
        amount = min((giver.food - taker.food) // 2, 9999 - taker.food)
        return g + 1, t + 1, amount
    return None


#: A member over this much gold hands the excess on (gold_hand_off): a
#: chest pays at most 63 (chests.chest_booty, the C64's rand(100) | $30) and a
#: purse stops at 9,999, the excess lost (AddGold).
GOLD_SPREAD_ABOVE = 9000
#: The giver keeps this much and the taker ends at most this much. It is
#: over the dearest purchase the autoplay pools a purse for (Plate+2,
#: 8,250), so a hand-off never undoes a J to the buyer (no J/H loop), and
#: under GOLD_SPREAD_ABOVE, so a taker never hands it back.
GOLD_SPREAD_KEEP = 8300


def gold_hand_off(party: Party) -> tuple[int, int, int] | None:
    """``(from, to, amount)`` (1-based) for an ``H``-``G`` that moves gold
    from a member over ``GOLD_SPREAD_ABOVE`` to the poorest other member,
    or ``None``.

    Return trips raid for up to planner.RETURN_TRIP_MAX_GOLD, more than one
    purse holds (user 2026-12-01: "distribute gold so we each member held
    several thousand ... H-and or P-ool to move it around"). LairWare
    HandEquip 'G' (UltimaMain.c:1818-1840) moves gold between any two
    members, the taker capped at 9999. The poorest living member takes
    first, the dead only when nobody living has room.
    """
    members = list(enumerate(party.members))
    for g, giver in members:
        if giver.gold <= GOLD_SPREAD_ABOVE:
            continue
        others = sorted(
            ((i, m) for i, m in members if i != g),
            key=lambda im: (im[1].is_dead(), im[1].gold),
        )
        for t, taker in others:
            amount = min(giver.gold - GOLD_SPREAD_KEEP, GOLD_SPREAD_KEEP - taker.gold)
            if amount > 0:
                return g + 1, t + 1, amount
    return None


def hand_item(member) -> tuple[str, str] | None:
    """The ``H`` answers for ``member``'s first spare item, weapons before
    armour: ``("w", letter)`` or ``("a", letter)`` (LairWare HandEquip
    letters, B-P / B-H, UltimaMain.c:1886-1939). The controller answers
    with ``hand_offer``'s item, which skips spares nobody takes."""
    for w, cnt in member.weapons.items():
        if cnt > 0 and w != member.weapon and not _keeps_spare_bow(member, w):
            return "w", chr(ord("a") + list(WeaponType).index(w))
    for a, cnt in member.armors.items():
        if cnt > 0 and a != member.armor:
            return "a", chr(ord("a") + list(ArmorType).index(a))
    return None


def best_shop_upgrade(
    party: Party, *, include_wizard_dagger: bool = False, include_dawn: bool = False
) -> ShopUpgrade | None:
    """Return the best affordable shop upgrade for any living party member.

    Starter phase: if any living member is still missing starter gear
    (non-Wizard with ``WeaponType.NONE``, or ``ArmorType.NONE``), restrict to
    non-Dawn shops so the party outfits at the nearest town first without
    pooling all gold into one expensive Dawn item.

    Upgrade phase: once everyone has starter gear, pools living members' gold
    and targets the highest-tier affordable upgrade (including Dawn's +2/+4
    magic weapons and armor).

    Dawn's items count only with ``include_dawn`` (user rule 2026-11-21:
    Dawn is a rare double-new-moon town; shop there only opportunistically,
    never as a goal).
    """
    # Dead or ashes can't Transact (LairWare UltimaMain.c:2302-2305).
    living = [(i + 1, m) for i, m in enumerate(party.members) if not m.is_disabled()]
    if not living:
        return None
    total_gold = party.gold

    needs_starter = any(
        (m.weapon == WeaponType.NONE and m.profession not in (Profession.WIZARD, Profession.ALCHEMIST) and total_gold >= 5)
        or (m.armor == ArmorType.NONE and total_gold >= 75)
        for _, m in living
    )

    # At level 3+ (when Giants/stronger monsters spawn), keep a 500g resurrection reserve
    spendable_gold = (
        max(0, total_gold - 500)
        if (not needs_starter and max(m.level for _, m in living) >= 3)
        else total_gold
    )

    candidates: list[ShopUpgrade] = []
    for idx, m in living:
        cur_w_rank = WEAPON_RANK.get(m.weapon, 0)
        best_w: ShopUpgrade | None = None
        for wt, letter, price, dawn_only in _WEAPON_LADDER:
            if not can_use_weapon(m, wt):
                continue
            if needs_starter and (dawn_only or price > 150):
                continue
            if dawn_only and not include_dawn:
                continue
            if wt == WeaponType.DAGGER and m.profession in (Profession.WIZARD, Profession.ALCHEMIST) and not include_wizard_dagger:
                continue
            r = WEAPON_RANK.get(wt, 0)
            if r > cur_w_rank and spendable_gold >= price:
                if any(cnt > 0 and WEAPON_RANK.get(ow, 0) >= r for ow, cnt in m.weapons.items()):
                    continue
                best_w = ShopUpgrade(
                    member_idx=idx,
                    kind="weapon",
                    item_letter=letter,
                    price=price,
                    dawn_only=dawn_only,
                    rank_gain=r - cur_w_rank,
                )
        if best_w is not None and (not needs_starter or m.weapon == WeaponType.NONE):
            candidates.append(best_w)

        cur_a_rank = ARMOR_RANK.get(m.armor, 0)
        best_a: ShopUpgrade | None = None
        for at, letter, price, dawn_only in _ARMOR_LADDER:
            if not can_use_armor(m, at):
                continue
            if needs_starter and (dawn_only or price > 150):
                continue
            if dawn_only and not include_dawn:
                continue
            r = ARMOR_RANK.get(at, 0)
            if r > cur_a_rank and spendable_gold >= price:
                if any(cnt > 0 and ARMOR_RANK.get(oa, 0) >= r for oa, cnt in m.armors.items()):
                    continue
                best_a = ShopUpgrade(
                    member_idx=idx,
                    kind="armor",
                    item_letter=letter,
                    price=price,
                    dawn_only=dawn_only,
                    rank_gain=r - cur_a_rank,
                )
        if best_a is not None and (not needs_starter or m.armor == ArmorType.NONE):
            candidates.append(best_a)

    if not candidates:
        return None

    def _priority(up: ShopUpgrade) -> tuple[int, int, int, int]:
        m = party.members[up.member_idx - 1]
        is_empty = (
            (up.kind == "weapon" and m.weapon == WeaponType.NONE)
            or (up.kind == "armor" and m.armor == ArmorType.NONE)
        )
        can_self_pay = 1 if m.gold >= up.price else 0
        # Armor tiers are coarser (8 ranks vs 16 weapon ranks); weight Chain/Plate+
        # upgrades so fighters/paladins actually upgrade Leather -> Chain/Plate.
        effective_gain = up.rank_gain * 4 if (up.kind == "armor" and up.price >= 500) else up.rank_gain
        return (1 if is_empty else 0, can_self_pay if needs_starter else 0, effective_gain, -up.price)

    return max(candidates, key=_priority)


def spare_bow_purchase(party: Party) -> ShopUpgrade | None:
    """Item B (user ruling 2026-11-25): the first living member whose
    weapon is the Exotic, who can use a plain Bow and has none, buys one
    ("f", 350, every weapon shop). Gold is the caller's test; the planner
    never makes a trip of it (``best_shop_upgrade`` doesn't offer it)."""
    for i, m in enumerate(party.members):
        if (
            not m.is_disabled()
            and m.weapon == WeaponType.EXOTIC
            and wants_spare_bow(m)
            and not has_spare_bow(m)
        ):
            return ShopUpgrade(
                member_idx=i + 1,
                kind="weapon",
                item_letter="f",
                price=SPARE_BOW_PRICE,
                dawn_only=False,
                rank_gain=0,
            )
    return None


@dataclass(frozen=True)
class SpareGear:
    """One sale: ``count`` of ``item`` from member ``member_idx`` (1-based)."""

    member_idx: int
    kind: str  # "weapon" or "armor"
    item: WeaponType | ArmorType
    count: int


def excess_gear(
    party: Party,
    weapon_stock: frozenset[WeaponType] | set[WeaponType],
    armor_stock: frozenset[ArmorType] | set[ArmorType],
    *,
    prefer_ranged: bool = True,
) -> list[SpareGear]:
    """Spare weapons and armour the party can sell at a shop stocking
    ``weapon_stock`` / ``armor_stock`` (user 2026-11-23: sell excess gear in
    shop towns, never travel to sell).

    Never the readied weapon or worn armour, and never a dead member's gear
    (it waits for the resurrection). Of each type, the party keeps one per
    living member who can use it and would rate it above what they have
    readied: in either weapon mode while the party still prefers ranged
    weapons (``prefer_ranged``), in melee only after (that flip is final:
    cards, marks and exotics). That is the same test ``best_shop_upgrade``
    buys by, so nothing sold is bought back. Spares come off members who
    don't want them first."""
    # Dead or ashes can't Transact (LairWare UltimaMain.c:2302-2305).
    living = [(i + 1, m) for i, m in enumerate(party.members) if not m.is_disabled()]
    modes = (True, False) if prefer_ranged else (False,)
    sales: list[SpareGear] = []

    def wants_weapon(m: Character, wt: WeaponType) -> bool:
        # A member's one spare Bow (item B) is kept, never sold.
        if wt == SPARE_BOW and wants_spare_bow(m) and m.weapon != SPARE_BOW:
            return True
        return can_use_weapon(m, wt) and any(
            _member_weapon_score(m, wt, mode) > _member_weapon_score(m, m.weapon, mode)
            for mode in modes
        )

    def wants_armor(m: Character, at: ArmorType) -> bool:
        return can_use_armor(m, at) and ARMOR_RANK.get(at, 0) > ARMOR_RANK.get(m.armor, 0)

    for kind, stock, bucket_of, wants in (
        ("weapon", weapon_stock, lambda m: m.weapons, wants_weapon),
        ("armor", armor_stock, lambda m: m.armors, wants_armor),
    ):
        # Sorted: a set of str enums iterates in string-hash order, which
        # changes from one Python process to the next.
        for item in sorted(stock, key=lambda it: it.value):
            if item in (WeaponType.NONE, ArmorType.NONE):
                continue
            holders = [(idx, m, bucket_of(m).get(item, 0)) for idx, m in living]
            supply = sum(c for _, _, c in holders)
            if supply <= 0:
                continue
            demand = sum(1 for _, m in living if wants(m, item))
            to_sell = supply - demand
            if to_sell <= 0:
                continue
            # Keep spares on members who want them; sell from the rest first.
            for idx, m, cnt in sorted(holders, key=lambda h: (wants(h[1], item), -h[2])):
                if to_sell <= 0:
                    break
                if cnt <= 0:
                    continue
                n = min(cnt, to_sell)
                if wants(m, item):
                    n = min(n, cnt - 1)  # this member keeps one
                if n > 0:
                    sales.append(SpareGear(idx, kind, item, n))
                    to_sell -= n
    return sales
