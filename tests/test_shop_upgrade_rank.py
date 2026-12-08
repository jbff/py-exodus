"""The weapon shop pick is the best-ranked affordable weapon: the ladder is
in price order and the Sling (60 gold) outranks both swords."""
from __future__ import annotations

from py_exodus.autoplay.batch import build_party
from py_exodus.autoplay.equipment import WEAPON_RANK, best_shop_upgrade
from py_exodus.constants import ArmorType, WeaponType


def test_fighter_with_300_gold_buys_the_sling_not_the_two_handed_sword():
    party = build_party()
    for m in party.members:  # nobody needs starter gear or armour
        m.level = 1
        m.gold = 0
        m.weapon = WeaponType.EXOTIC
        m.weapons[WeaponType.EXOTIC] = 1
        m.armor = ArmorType.EXOTIC
        m.armors[ArmorType.EXOTIC] = 1
    fighter = party.members[1]
    fighter.weapon = WeaponType.MACE
    fighter.weapons = {WeaponType.MACE: 1}
    fighter.gold = 300

    up = best_shop_upgrade(party)
    assert up is not None and up.kind == "weapon" and up.member_idx == 2
    assert (up.item_letter, up.price) == ("d", 60)  # the Sling
    assert up.rank_gain == WEAPON_RANK[WeaponType.SLING] - WEAPON_RANK[WeaponType.MACE]

    # With the Sling bought, neither sword is an upgrade.
    fighter.weapons[WeaponType.SLING] = 1
    fighter.weapon = WeaponType.SLING
    fighter.gold = 240
    assert best_shop_upgrade(party) is None
