"""Handing a weapon or armour to a member whose stack is full keeps it."""
from py_exodus.constants import ArmorType, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.member_prompts import prompt_hand
from py_exodus.ui.text_log import TextLog


def _hand(party, *answers):
    log = TextLog()
    prompt_hand(log, party)
    for ch in answers:
        log.handle_char(ch)
    return log


def _pair():
    party = Party(members=[])
    giver, taker = Character(name="A", hp=100, max_hp=100), Character(name="B", hp=100, max_hp=100)
    party.add_member(giver)
    party.add_member(taker)
    return party, giver, taker


def test_a_weapon_handed_to_a_full_stack_stays_with_the_giver(pygame_setup):
    party, giver, taker = _pair()
    giver.weapons[WeaponType.DAGGER] = 1
    taker.weapons[WeaponType.DAGGER] = 99
    log = _hand(party, "1", "2", "W", "B")
    assert giver.weapons[WeaponType.DAGGER] == 1
    assert taker.weapons[WeaponType.DAGGER] == 99
    assert any("TOO MUCH!" in str(m) for m in log.history)
    assert not any("DONE!" in str(m) for m in log.history)


def test_an_armour_handed_to_a_full_stack_stays_with_the_giver(pygame_setup):
    party, giver, taker = _pair()
    giver.armors[ArmorType.CLOTH] = 1
    taker.armors[ArmorType.CLOTH] = 99
    log = _hand(party, "1", "2", "A", "B")
    assert giver.armors[ArmorType.CLOTH] == 1
    assert any("TOO MUCH!" in str(m) for m in log.history)


def test_a_weapon_still_changes_hands_when_there_is_room(pygame_setup):
    party, giver, taker = _pair()
    giver.weapons[WeaponType.DAGGER] = 1
    log = _hand(party, "1", "2", "W", "B")
    assert giver.weapons[WeaponType.DAGGER] == 0
    assert taker.weapons[WeaponType.DAGGER] == 1
    assert any("DONE!" in str(m) for m in log.history)


def test_unreadying_onto_a_full_stack_stays_at_99():
    from py_exodus.constants import ArmorType, WeaponType
    from py_exodus.entities.character import Character

    c = Character("FULL", "M")
    c.weapon, c.weapons[WeaponType.DAGGER] = WeaponType.DAGGER, 99
    c.armor, c.armors[ArmorType.CLOTH] = ArmorType.CLOTH, 99
    assert c.ready_weapon(WeaponType.NONE) and c.wear_armor(ArmorType.NONE)
    assert c.weapons[WeaponType.DAGGER] == c.armors[ArmorType.CLOTH] == 99
