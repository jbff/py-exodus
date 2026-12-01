"""Batch seeds replay the same game (README "Headless batches").

Autoplay used ``id()`` to tell town visits and maps apart. CPython hands a
freed object's address to the next object, so a re-entered town could pass
for the previous visit, and a second seed run in the same process inherited
the first's terrain cache: seed 1 after seed 2 split from seed 1 alone at a
sell choice (step 5,645)."""
from __future__ import annotations

import gc

from py_exodus.autoplay.equipment import excess_gear
from py_exodus.autoplay.trip import obj_serial


class _Thing:
    pass


def test_obj_serial_is_stable_for_one_object():
    a = _Thing()
    assert obj_serial(a) == obj_serial(a)


def test_obj_serial_never_reused_after_free():
    seen = set()
    for _ in range(200):
        t = _Thing()
        s = obj_serial(t)
        assert s not in seen  # a reused address still gets a new serial
        seen.add(s)
        del t
        gc.collect()


def test_excess_gear_order_ignores_set_order():
    from py_exodus.autoplay import batch
    from py_exodus.constants import ArmorType, WeaponType

    party = batch.build_party()
    for m in party.members:
        m.weapons[WeaponType.DAGGER] = 3
        m.weapons[WeaponType.MACE] = 2
        m.armors[ArmorType.CLOTH] = 2
        m.armors[ArmorType.LEATHER] = 2
    weapons = [WeaponType.MACE, WeaponType.DAGGER]
    armour = [ArmorType.LEATHER, ArmorType.CLOTH]
    # Lists in opposite orders stand in for two processes' set orders.
    one = excess_gear(party, weapons, armour)
    two = excess_gear(party, weapons[::-1], armour[::-1])
    assert one == two and one

