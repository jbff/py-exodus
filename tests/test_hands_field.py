"""What the party does where it stands (py_exodus/hands/field_jobs.py):
casting and resting, in the real game."""
import json
import random

import pytest

from py_exodus.combat import magic
from py_exodus.constants import Profession, Spell, Status
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import SPELLS
from py_exodus.hands.order import Order
from py_exodus.quest.from_game import view_of
from py_exodus.quest.view import Spot, Test, measure
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game, run
from tests.test_hands_shops import (
    CLERIC, PALADIN, THIEF, WIZARD,
    foods, member, ordered, party, struck, town,
)

NO_MAGIC = Failed("no magic")


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def play(assets):
    return new_game(assets, exp=0)


def cast(need, amount=0):
    return Order("cast", need, None, amount)


def rest(need, amount):
    return Order("rest", need, None, amount)


def magic_of(play, i, mp, pool=99, profession=None):
    c = member(play, i).character
    c.max_mp, c.mp = pool, mp
    if profession:
        c.profession = profession


def hps(play, *hp):
    for m, points in zip(play.party.members, hp):
        m.hp = points


def statuses(play):
    return [m.status for m in play.party.members]


def casts(keys):
    """The caster, the letter and the target of each, by someone with one book."""
    assert keys[::4] == ["c"] * (len(keys) // 4)
    return ["".join(keys[i + 1:i + 4]) for i in range(0, len(keys), 4)]


# --- casting -------------------------------------------------------------------


def test_two_heals_on_the_two_worst_off(play, full):
    magic_of(play, CLERIC, 25, pool=25)
    hps(play, 75, 100, 30, 30)  # of 150, 100, 100 and 120
    end, keys = run(play, ordered(full, cast("hp", 80)))
    assert end == NO_MAGIC and casts(keys) == ["2c4", "2c3"] and len(keys) == 8
    assert member(play, WIZARD).hp > 40 and member(play, THIEF).hp > 40 and member(play, PALADIN).hp == 75


def test_healed_until_everyone_has_enough(play, full):
    magic_of(play, CLERIC, 99)
    hps(play, 100, 100, 40, 120)
    end, keys = run(play, ordered(full, cast("hp", 60)))
    assert end == Done() and member(play, WIZARD).hp >= 60 and member(play, PALADIN).hp == 100
    assert all(c.endswith("3") for c in casts(keys))


def test_the_big_heal_is_for_who_lacks_more_than_the_small_one_gives(play, full):
    magic_of(play, CLERIC, 99)
    hps(play, 150, 100, 69, 120)
    end, keys = run(play, ordered(full, cast("hp", 70)))
    assert end == Done() and casts(keys) == ["2k3"]
    magic_of(play, CLERIC, 99)
    hps(play, 150, 100, 70, 120)
    end, keys = run(play, ordered(full, cast("hp", 71)))
    assert end == Done() and casts(keys) == ["2c3"]


def test_the_poisoned_are_healed_with_the_healers_grace(play, full):
    magic_of(play, CLERIC, 99)
    struck(play, Status.GOOD, Status.GOOD, Status.POISONED)
    hps(play, 150, 100, 91, 120)
    assert run(play, ordered(full, cast("hp", 100))) == (Done(), [])


def test_the_dead_are_not_healed(play, full):
    magic_of(play, CLERIC, 99)
    struck(play, Status.GOOD, Status.GOOD, Status.DEAD)
    assert run(play, ordered(full, cast("hp", 100))) == (Done(), [])


def test_a_cure_by_who_has_the_most_magic(play, full):
    magic_of(play, CLERIC, 40)
    magic_of(play, PALADIN, 45)
    struck(play, Status.GOOD, Status.GOOD, Status.POISONED, Status.GOOD)
    end, keys = run(play, ordered(full, cast("cured")))
    assert end == Done() and keys == ["c", "1", "h", "3"] and statuses(play) == [Status.GOOD] * 4


def test_a_cure_for_one_of_two(play, full):
    magic_of(play, CLERIC, 40, pool=40)
    struck(play, Status.POISONED, Status.GOOD, Status.POISONED, Status.GOOD)
    end, keys = run(play, ordered(full, cast("cured")))
    assert end == NO_MAGIC and casts(keys) == ["2h1"] and statuses(play).count(Status.POISONED) == 1


def test_the_dead_cast_nothing(play, full):
    magic_of(play, CLERIC, 99)
    struck(play, Status.POISONED, Status.DEAD)
    assert run(play, ordered(full, cast("cured"))) == (NO_MAGIC, [])


def test_a_raising_works_or_leaves_ashes(assets, full):
    """Ashes are past a raising: nothing more is cast at them, whatever magic is left."""
    ends = set()
    for seed in range(12):
        play = new_game(assets, seed, exp=0)
        magic_of(play, CLERIC, 999, pool=999)
        struck(play, Status.DEAD)
        end, keys = run(play, ordered(full, cast("alive")))
        assert keys == ["c", "2", "n", "1"]
        assert (end, statuses(play)[0]) in ((Done(), Status.GOOD), (Failed("ashes"), Status.ASHES))
        ends.add(end)
    assert ends == {Done(), Failed("ashes")}


def test_only_ashes_are_left(play, full):
    magic_of(play, CLERIC, 99)
    struck(play, Status.ASHES)
    assert run(play, ordered(full, cast("alive"))) == (Failed("ashes"), [])


@pytest.mark.parametrize("mp, end, raisings", [(99, Failed("ashes"), ["2n4"]), (64, NO_MAGIC, [])])
def test_one_dead_and_one_in_ashes(play, full, mp, end, raisings):
    magic_of(play, CLERIC, mp, pool=mp)
    struck(play, Status.ASHES, Status.GOOD, Status.GOOD, Status.DEAD)
    ended, keys = run(play, ordered(full, cast("alive")))
    assert (ended, casts(keys)) == (end, raisings)


@pytest.mark.parametrize("need, letter", [("cured", "h"), ("hp", "c")])
def test_what_worked_is_not_counted_though_it_is_lacking_again(play, full, need, letter):
    """Two are struck in turn: whoever was served, once the next cast is on."""
    magic_of(play, CLERIC, 999, pool=999)
    two, again = (member(play, PALADIN), member(play, THIEF)), [1] * 6

    def strike(m):
        if need == "cured":
            m.character.status = Status.POISONED
        else:
            m.hp = m.max_hp - 10

    def strike_again(_):
        if look(play.sm).question == "cast:member":
            for m in two:
                if again and m.status == Status.GOOD and (need == "cured" or m.hp == m.max_hp):
                    again.pop()
                    strike(m)

    for m in two:
        strike(m)
    end, keys = run(play, ordered(full, cast(need, 100)), strike_again)
    assert end == Done() and not again and sorted(casts(keys)) == [f"2{letter}1"] * 4 + [f"2{letter}4"] * 4


@pytest.mark.parametrize("profession", [Profession.DRUID, Profession.RANGER])
def test_who_has_two_books_is_asked_which(play, full, profession):
    magic_of(play, WIZARD, 49, pool=49, profession=profession)
    magic_of(play, CLERIC, 0)
    struck(play, Status.POISONED)
    end, keys = run(play, ordered(full, cast("cured")))
    assert end == Done() and keys == ["c", "3", "c", "h", "1"]


@pytest.mark.parametrize("at", ["cast:member", "cast:letter", "cast:target"])
def test_a_fight_in_the_middle_of_a_cast(play, full, at):
    magic_of(play, CLERIC, 99)
    struck(play, Status.POISONED)
    fought = []

    def attack(_):
        if not fought and look(play.sm).question == at:
            fought.append(1)
            play.enter_combat("orc", monster_count=1)

    end, _ = run(play, ordered(full, cast("cured")), attack)
    assert fought and end == Done() and Status.POISONED not in statuses(play)


def test_in_a_town_too(play, full):
    magic_of(play, CLERIC, 99)
    struck(play, Status.POISONED)
    town(play)
    assert run(play, ordered(full, cast("cured")))[0] == Done()


@pytest.mark.parametrize("need, states", [("hp", []), ("cured", [Status.POISONED]), ("alive", [Status.DEAD])])
def test_a_spell_without_effect(play, full, monkeypatch, need, states):
    monkeypatch.setattr(magic, "_apply_spell_effect", lambda **_: magic.SpellResult(success=False, message="FAILED!"))
    magic_of(play, CLERIC, 999, pool=999)
    hps(play, 150, 100, 80, 120)
    struck(play, *states)
    end, keys = run(play, ordered(full, cast(need, 100)))
    assert end == Failed("refused") and len(casts(keys)) == 2


def test_the_spells_are_the_games():
    names = {("hp", "c"): Spell.SANCTU, ("hp", "k"): Spell.SANCTU_MANI, ("cured", "h"): Spell.ALCORT,
             ("alive", "n"): Spell.SURMANDUM}
    table = {(need, s.letter): s.cost for need, spells in SPELLS.items() for s in spells}
    assert table == {key: spell.cost for key, spell in names.items()}
    assert all(s.code.lower() == letter and s.spell_type == "cleric" for (_, letter), s in names.items())


# --- resting -------------------------------------------------------------------


def fed(play, food=100):
    party(play, (food,) * 4, (0,) * 4)


def test_a_rest_until_the_magic_is_there(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    end, keys = run(play, ordered(full, rest("heal_mp", 20)))
    assert end == Done() and member(play, CLERIC).mp == 20 and keys == ["space"] * 15


def test_a_rest_until_they_are_healed(play, full):
    fed(play)
    hps(play, 149, 99, 98, 120)
    end, keys = run(play, ordered(full, rest("hp", 100)))
    assert end == Done() and all(m.hp == m.max_hp for m in play.party.members) and set(keys) == {"space"}


def test_a_rest_that_runs_out_of_food(play, full):
    party(play, (9, 1, 9, 9), (0,) * 4)
    magic_of(play, CLERIC, 0)
    end, keys = run(play, ordered(full, rest("heal_mp", 90)))
    assert end == Failed("hungry") and foods(play)[CLERIC] == 0 and set(keys) == {"space"} and len(keys) <= 20


def test_the_dead_need_no_food_for_a_rest(play, full):
    party(play, (9, 9, 9, 0), (0,) * 4, dead=[THIEF])
    magic_of(play, CLERIC, 5)
    assert run(play, ordered(full, rest("heal_mp", 10)))[0] == Done()


def test_no_rest_for_the_poisoned(play, full):
    fed(play)
    magic_of(play, CLERIC, 0)
    struck(play, Status.POISONED)
    assert run(play, ordered(full, rest("heal_mp", 20))) == (Failed("poisoned"), [])


@pytest.mark.parametrize("need, amount", [("heal_mp", 25), ("cure_mp", 20), ("raise_mp", 65)])
def test_a_rest_that_can_never_be_met(play, full, need, amount):
    """The Cleric's pool is 24, and the Paladin's 7."""
    fed(play)
    assert run(play, ordered(full, rest(need, amount))) == (NO_MAGIC, [])


def test_a_fight_in_the_middle_of_a_rest(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    fought = []

    def attack(n):
        if not fought and member(play, CLERIC).mp == 10:
            fought.append(1)
            play.enter_combat("orc", monster_count=1)

    end, _ = run(play, ordered(full, rest("heal_mp", 20)), attack)
    assert fought and end == Done() and member(play, CLERIC).mp >= 20


#: What the planner asks, by the need of a rest.
MEASURES = {
    "hp": ("hp_pct", "living"), "mp_pct": ("mp_pct", "living"), "healers_mp": ("healers_mp", "living"),
    "heal_mp": ("heal_mp", "any"), "cure_mp": ("cure_mp", "any"), "raise_mp": ("raise_mp", "any"),
}


@pytest.mark.parametrize("need", MEASURES)
def test_a_rest_is_over_when_the_planner_says_so(play, full, need):
    """quest/view.py's measures and the hands' needs mean the same."""
    name, who = MEASURES[need]
    dice, over = random.Random(1), set()
    fed(play)
    for _ in range(50):
        for i, m in enumerate(play.party.members):
            pool = dice.choice((0, 5, 30, 50, 99))
            magic_of(play, i, dice.randint(0, pool), pool, dice.choice(list(Profession)))
            m.character.status = dice.choice((Status.GOOD, Status.GOOD, Status.DEAD)) if i else Status.GOOD
            m.hp = dice.randint(m.max_hp // 2, m.max_hp)
        amount = dice.choice((10, 20, 35, 65, 90))
        met = measure(view_of(play.party, Spot(0, 0, 0)), Test(name, amount, who))
        assert (ordered(full, rest(need, amount)).step(play.sm) == Done()) == met
        over.add(met)
    assert over == {True, False}


# --- every order ---------------------------------------------------------------


@pytest.mark.parametrize("order", [cast("food"), rest("cured", 10)])
def test_what_they_cannot_do(play, full, order):
    assert run(play, ordered(full, order)) == (Failed("not built"), [])


def test_an_order_for_where_the_party_stands_is_saved_and_loaded():
    order = rest("heal_mp", 20)
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order
