"""What a party carries, as the planner sees it: is everyone's best in use, and
what is there to sell? The hands must say the same."""
import random
from types import SimpleNamespace

import pytest

from py_exodus.constants import ArmorType, Profession, Status, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.gear import SMITHS_ARMORS, SMITHS_WEAPONS, can_ready, can_wear
from py_exodus.entities.party import Party
from py_exodus.hands.answers import Done
from py_exodus.hands.eyes import _letters, _member
from py_exodus.hands.order import Order
from py_exodus.hands.shops import SMITHS
from py_exodus.hands.town_jobs import ready
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot

W, A = WeaponType, ArmorType
HERE = Spot(0, 1, 1)


def party(*members):
    """Each: profession, weapon, armour, and what is in the pack."""
    made = []
    for n, (profession, weapon, armour, *pack) in enumerate(members):
        c = Character(name="ABCD"[n])
        c.profession, c.weapon, c.armor, c.weapons, c.armors = profession, weapon, armour, {}, {}
        for piece in pack:
            stack = c.weapons if isinstance(piece, WeaponType) else c.armors
            stack[piece] = stack.get(piece, 0) + 1
        made.append(c)
    return Party(made)


def seen(p):
    v = view_of(p, HERE)
    return v.kitted, v.spares


FIGHTER, WIZARD, CLERIC = Profession.FIGHTER, Profession.WIZARD, Profession.CLERIC


@pytest.mark.parametrize(
    "members, kitted, spares",
    (
        ([(FIGHTER, W.DAGGER, A.CLOTH)], True, ()),
        ([(FIGHTER, W.NONE, A.NONE, W.DAGGER, A.CLOTH)], False, ()),  # a new member
        ([(FIGHTER, W.SWORD, A.CLOTH, W.DAGGER)], True, ("weapons",)),
        ([(FIGHTER, W.SWORD, A.CLOTH, A.CLOTH)], True, ("armour",)),
        ([(FIGHTER, W.BOW, A.CLOTH, W.SWORD_P2, A.PLATE_P2)], False, ("armour",)),  # the plate is worn, the cloth left
        ([(FIGHTER, W.BOW, A.PLATE_P2, W.SWORD_P2, A.CHAIN_P2)], True, ()),  # no smith buys +2
        ([(FIGHTER, W.BOW, A.PLATE, W.EXOTIC, W.GLOVES)], True, ()),
        ([(FIGHTER, W.SWORD, A.PLATE, W.NONE)], True, ()),
        # What another can use better is theirs, and no spare; what that frees may be one.
        ([(FIGHTER, W.SWORD, A.CLOTH, W.MACE), (CLERIC, W.NONE, A.CLOTH)], False, ()),
        ([(FIGHTER, W.SWORD, A.CLOTH, W.MACE), (CLERIC, W.DAGGER, A.CLOTH)], False, ("weapons",)),
        ([(FIGHTER, W.SWORD, A.CLOTH, W.MACE), (WIZARD, W.DAGGER, A.CLOTH)], True, ("weapons",)),
        ([(FIGHTER, W.SWORD, A.CLOTH), (WIZARD, W.DAGGER, A.CLOTH, W.BOW)], False, ("weapons",)),
    ),
)
def test_what_is_in_use_and_what_is_to_spare(members, kitted, spares):
    assert seen(party(*members)) == (kitted, frozenset(spares))


def test_the_dead_neither_give_nor_take_nor_sell():
    p = party((FIGHTER, W.NONE, A.CLOTH, W.BOW, A.PLATE), (FIGHTER, W.DAGGER, A.CLOTH))
    p.members[0].status = Status.DEAD
    assert seen(p) == (True, frozenset())
    p = party((FIGHTER, W.NONE, A.NONE), (FIGHTER, W.SWORD, A.CLOTH, W.DAGGER))
    p.members[0].status = Status.DEAD
    assert seen(p) == (True, frozenset({"weapons"}))


def test_the_smiths_deal_in_what_the_hands_say():
    assert SMITHS["weapons"].deals_in == _letters(WeaponType, SMITHS_WEAPONS)
    assert SMITHS["armour"].deals_in == _letters(ArmorType, SMITHS_ARMORS)


def _random_party(r):
    members = []
    for _ in range(4):
        profession = r.choice(list(Profession))
        pack = r.choices([*list(WeaponType)[1:], *list(ArmorType)[1:]], k=r.choice((0, 0, 1, 2, 3)))
        members.append((
            profession,
            r.choice([w for w in WeaponType if can_ready(profession, w)]),
            r.choice([a for a in ArmorType if can_wear(profession, a)]),
            *pack,
        ))  # fmt: skip
    p = party(*members)
    for m in p.members[1:]:
        m.status = r.choice((Status.GOOD, Status.GOOD, Status.GOOD, Status.DEAD))
    return p


def test_kitted_is_when_the_hands_have_nothing_to_do():
    """The planner orders "ready" until it is so: were they to differ, it would
    order it for good, or never."""
    r, met = random.Random(1), 0
    for _ in range(4000):
        p = _random_party(r)
        members = tuple(map(_member, p.members))
        sight = SimpleNamespace(members=members, living={i: m for i, m in enumerate(members, 1) if m.alive})
        done = ready(Order("ready", "kitted", HERE), sight, None) == Done()
        assert view_of(p, HERE).kitted == done, members
        met += done
    assert 200 < met < 3800
