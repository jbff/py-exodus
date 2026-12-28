"""What a party carries, as the planner sees it: is everyone's best in use, and
what is there to sell? The hands must say the same."""
import random
from collections import Counter
from types import SimpleNamespace

import pytest

from py_exodus.constants import ArmorType, Profession, Status, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.gear import SMITH_KINDS, SMITHS_ARMORS, SMITHS_WEAPONS, Holder, best_first, can_ready, can_wear, gift, settled
from py_exodus.entities.party import Party
from py_exodus.entities.upkeep import RAISE, RECALL, healer_prices
from py_exodus.hands.answers import Done
from py_exodus.hands.eyes import _letters, _member
from py_exodus.hands.order import Order
from py_exodus.hands.shops import SMITHS
from py_exodus.hands.town_jobs import ready
from py_exodus.quest.from_game import holders, view_of
from py_exodus.quest.view import Spot, Test, measure

W, A = WeaponType, ArmorType
AT = Spot(0, 1, 1)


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
    v = view_of(p, AT)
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
        members = tuple(_member(c, {}, {}) for c in p.members)
        sight = SimpleNamespace(map_id=AT.map_id, members=members, living={i: m for i, m in enumerate(members, 1) if m.alive})
        done = ready(Order("ready", "kitted", AT), sight, None) == Done()
        assert view_of(p, AT).kitted == done, members
        met += done
    assert 200 < met < 3800


# --- what the gold buys: the need "outfitted" ----------------------------------------


def buys(p):
    return view_of(p, AT).buys


def rich(p, gold):
    p.members[0].gold = gold
    for c in p.members[1:]:
        c.gold = 0
    return p


@pytest.mark.parametrize(
    "members, gold, smiths",
    (
        ([(FIGHTER, W.DAGGER, A.CLOTH)], 29, ()),
        ([(FIGHTER, W.DAGGER, A.CLOTH)], 30, ("weapons",)),  # a mace
        ([(FIGHTER, W.SLING, A.CLOTH)], 194, ()),
        ([(FIGHTER, W.SLING, A.CLOTH)], 195, ("armour",)),  # leather
        ([(FIGHTER, W.SLING, A.LEATHER)], 349, ()),  # a sword or an axe is worse than the sling
        ([(FIGHTER, W.SLING, A.LEATHER)], 350, ("weapons",)),  # a bow
        ([(WIZARD, W.DAGGER, A.CLOTH)], 9999, ()),  # nothing better for a Wizard
        ([(CLERIC, W.DAGGER, A.LEATHER)], 30, ("weapons",)),  # a mace
        ([(CLERIC, W.MACE, A.CHAIN)], 9999, ()),
        ([(FIGHTER, W.BOW, A.PLATE)], 9999, ()),
        ([(FIGHTER, W.SWORD, A.CLOTH, W.BOW)], 0, ()),  # what is carried is used first
    ),
)
def test_what_the_gold_buys(members, gold, smiths):
    assert buys(rich(party(*members), gold)) == frozenset(smiths)


@pytest.mark.parametrize("status, price", ((Status.DEAD, RAISE), (Status.ASHES, RECALL)))
def test_a_raising_is_kept_back_while_someone_is_dead(status, price):
    kept = healer_prices()[price]
    p = party((FIGHTER, W.DAGGER, A.CLOTH), (FIGHTER, W.DAGGER, A.CLOTH))
    p.members[1].status = status
    assert buys(rich(p, kept + 29)) == frozenset()
    assert buys(rich(p, kept + 30)) == {"weapons"}
    p.members[1].status = Status.GOOD
    assert buys(rich(p, 30)) == {"weapons"}  # nothing is kept while all live


def test_the_need_is_met_when_the_gold_buys_nothing_better():
    v = view_of(rich(party((FIGHTER, W.DAGGER, A.CLOTH)), 30), AT)
    assert not measure(v, Test("outfitted:weapons")) and measure(v, Test("outfitted:armour"))


# --- one rule for the planner and the hands: entities/gear -----------


def test_a_gift_that_helps_is_made_and_the_giver_keeps_their_best():
    ranked = "cba"  # c the best, a nothing
    held = {1: Holder("abc", "b", ("b", "c")), 2: Holder("ab", "a", ()), 3: Holder("abc", "a", ())}
    assert gift(ranked, held) == (1, 2, "b")  # as much for 3; the first in the party has it
    after = settled(ranked, held)
    assert [h.used for h in after.values()] == ["c", "b", "b"] and not any(h.pack for h in after.values())
    assert gift(ranked, after) is None


def test_a_party_settled_by_the_rule_has_nothing_left_for_the_hands_to_ready():
    r = random.Random(2)
    for _ in range(500):
        p = _random_party(r)
        living = [m for m in p.members if not m.is_disabled()]
        for smith in SMITH_KINDS:
            after = settled(best_first(smith), holders(living, smith))
            for i, h in after.items():
                used, pack = ("weapon", "weapons") if smith == SMITH_KINDS[0] else ("armor", "armors")
                setattr(living[i], used, h.used)
                setattr(living[i], pack, dict(Counter(h.pack)))
        assert view_of(p, AT).kitted
        members = tuple(_member(c, {}, {}) for c in p.members)
        sight = SimpleNamespace(map_id=AT.map_id, members=members, living={i: m for i, m in enumerate(members, 1) if m.alive})
        assert ready(Order("ready", "kitted", AT), sight, None) == Done()
