"""What the party does where it stands (py_exodus/hands/field_jobs.py):
casting, resting and hunting, in the real game."""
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
from py_exodus.quest.fill import everything
from py_exodus.quest.from_game import view_of
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot, Test, measure
from py_exodus.world.grounds import ashore
from tests.play_driver import PlaySession
from tests.test_hands_go import monsters
from tests.test_hands_lord_british import GATE, castle, new_game, run
from tests.test_hands_shops import (
    CLERIC, PALADIN, THIEF, WIZARD,
    foods, member, ordered, party, run_loading, struck, town,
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
    return Order("cast", need, None, amount, starving=load().starving)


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


def test_the_dead_are_fed_before_the_cast(play, full):
    magic_of(play, CLERIC, 65)
    party(play, (0, 120, 0, 0), (0,) * 4, dead=[2])
    end, keys = run(play, ordered(full, cast("alive")))
    said = "".join(key if len(key) == 1 else f"<{key}>" for key in keys)
    assert said == "h21f30<return>h23f29<return>h24f29<return>c2n3"


@pytest.mark.parametrize("food", [(0, 99, 0, 0), (0,) * 4, (33, 33, 0, 33)])
def test_the_hungry_cast_no_raising(play, full, food):
    """A share with the dead would leave the living starving."""
    magic_of(play, CLERIC, 65)
    party(play, food, (0,) * 4, dead=[2])
    assert run(play, ordered(full, cast("alive"))) == (Failed("too little food"), [])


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


def test_a_rest_outside_leaves_the_town_first(play, full):
    """On Sosaria the game ages the party at every turn, in a town at every
    4th: the magic comes four times as fast outside."""
    fed(play)
    magic_of(play, CLERIC, 5)
    castle(play)
    end, keys = run(play, ordered(full, rest("heal_mp", 60)))
    assert end == Done() and look(play.sm).place == "surface" and member(play, CLERIC).mp == 60
    passed = keys.index("space")  # out of the castle, then the turns
    assert passed > 20 and set(keys[passed:]) == {"space"} and len(keys) - passed < 55 - passed // 4


def test_a_rest_in_a_town_stays_there(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    castle(play)
    end, keys = run(play, ordered(full, Order("rest_in", "heal_mp", None, 20)))
    assert end == Done() and look(play.sm).place == "town" and member(play, CLERIC).mp == 20
    assert set(keys) == {"space"} and 4 * 14 <= len(keys) <= 4 * 15  # a point every 4th turn, 15 outside


def test_a_rest_in_a_town_is_not_taken_outside(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    assert run(play, ordered(full, Order("rest_in", "heal_mp", None, 20))) == (Failed("not in a town"), [])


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


# --- hunting -------------------------------------------------------------------

NOTHING = Failed("nothing came")
BRITAIN, YEW = (46, 19), (34, 16)  # their gates


def hunt(gate=GATE):
    return Order("hunt", "gold", Spot(0, *gate))


def at(play, x, y):
    play.party.x, play.party.y = x, y


def outing(play, full, *them, order=None, before_each=lambda n: None):
    """With these monsters and no others: the end, the keys, and the squares stood on."""
    monsters(play, *them)
    squares = []

    def watch(n):
        before_each(n)
        squares.append((play.party.x, play.party.y))

    return *run(play, ordered(full, order or hunt()), watch), squares


def steps_off(x, y, gate=GATE):
    return abs(x - gate[0]) + abs(y - gate[1])


def test_one_beside_the_party_is_attacked_and_its_chest_fetched(play, full):
    at(play, 44, 21)
    end, keys, _ = outing(play, full, ("orc", 44, 22))
    assert end == Done() and not play.screen.creatures and not play.party.dynamic_objects
    assert keys == ["a", "down", "down", "g", str(THIEF + 1)]


def test_one_in_sight_is_met(play, full):
    at(play, 44, 20)
    end, keys, _ = outing(play, full, ("orc", 39, 19))
    assert end == Done() and keys[0] == "left" and "space" not in keys


def test_over_the_edge_of_sosaria_too(play, full):
    """West of the gate is the map's other side."""
    at(play, 1, 1)
    end, keys, _ = outing(play, full, ("orc", 62, 1), order=hunt((2, 4)))
    assert end == Done() and keys[0] == "left" and "space" not in keys


def test_one_across_the_water_is_not_chased(play, full):
    """By the western gate of two with water between them. Its ground out of
    the pirates' reach is one square: there the round can go no further."""
    at(play, 46, 57)
    end, keys, _ = outing(play, full, ("orc", 49, 57), order=hunt((47, 58)))
    assert end == Failed("no way") and "space" not in keys and play.screen.creatures
    assert (play.party.x, play.party.y) == (42, 55)


def test_a_sea_monster_is_attacked_from_the_shore(play, full):
    at(play, 53, 38)
    end, keys, _ = outing(play, full, ("squid", 52, 38), order=hunt((53, 41)))
    assert end == Done() and keys == ["a", "left"]


def test_a_pirate_ship_is_never_attacked(play, full):
    """On a small isle that is all in a pirate's reach, wherever one comes:
    with nothing else to go up to, the hunt has no ground."""
    at(play, 53, 38)
    end, keys, _ = outing(play, full, ("pirate", 52, 38), order=hunt((53, 41)))
    assert (end, keys) == (Failed("no ground"), [])


@pytest.mark.parametrize("ship", ["pirate", "squid"])
def test_it_does_not_walk_into_a_shots_reach(play, full, ship):
    """On a small isle, the only way to the orc lies in a pirate's reach: the
    hunt fails, and says why. A squid does not shoot."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, (ship, 52, 38), ("orc", 54, 37), order=hunt((53, 41)))
    if ship == "pirate":
        assert (end, keys) == (Failed("under fire"), [])
    else:
        assert end == Done() and keys[0] == "up"


def test_nor_what_is_harmless_by_its_looks(play, full):
    at(play, 44, 21)
    play.party.dynamic_objects = [{"tile": "horse", "x": 44, "y": 22}]
    end, keys, _ = outing(play, full)
    assert end == NOTHING and len(keys) == 150 and "a" not in keys


@pytest.mark.parametrize("away", [(4, 0), (-4, 0), (0, 4)])
def test_one_that_goes_away_is_not_followed_out_of_range(play, full, away):
    at(play, 44, 20)

    def flee(_):
        for orc in play.screen.creatures:
            orc["x"], orc["y"] = play.party.x + away[0], play.party.y + away[1]

    end, keys, squares = outing(play, full, ("orc", 44, 24), before_each=flee)
    assert end == NOTHING and keys[0] != "space" and max(steps_off(*square) for square in squares) <= 8


def test_nor_is_one_met_that_stays_out_of_range(play, full):
    """It comes by itself, as they all do, while the party walks its round."""
    at(play, 42, 21)
    end, keys, squares = outing(play, full, ("orc", 37, 21))
    assert end == Done() and "space" not in keys and max(steps_off(*square) for square in squares) <= 8


TOWNS = (GATE, BRITAIN, YEW)


def test_the_ground_is_out_of_every_pirates_reach(full):
    """No water within three squares on any line. Britain's and the castle's
    gates touch the sea; a few steps inland is out of reach, and all round Yew."""
    assert not any(ashore(full, gate) for gate in (GATE, BRITAIN))
    assert ashore(full, (46, 23)) and not ashore(full, (47, 22)) and ashore(full, (41, 18))
    assert all(ashore(full, at) for at in ((30, 16), (34, 20), (38, 12), (34, 11)))


def test_with_nothing_in_sight_it_walks_a_round_between_towns(play, full):
    """Never in place: every monster on Sosaria walks at the party, and one
    that stands still meets only those with a clear way, all at once. Its
    ground is the land near Lord British's castle, Britain and Yew that no
    pirate can reach; it walks the edge of it north, east, south and west of
    the three, never out of range of a town."""
    at(play, 44, 21)
    order = Order("hunt", "gold", Spot(0, *GATE), places=everything().spots("town"))
    end, keys, squares = outing(play, full, order=order)
    assert end == NOTHING and len(keys) == 150 and "space" not in keys
    assert all(min(steps_off(*square, gate=town) for town in TOWNS) <= 8 for square in squares)
    assert not set(TOWNS) & set(squares)
    on = squares[next(i for i, square in enumerate(squares) if ashore(full, square)):]
    assert all(ashore(full, square) for square in on)  # once on its ground, it stays there
    assert min(x for x, y in on) <= 28 and max(x for x, y in on) >= 47  # west of Yew, east of Britain's gate
    assert min(y for x, y in on) <= 10 and max(y for x, y in on) >= 24


def test_with_a_shooter_in_sight_the_round_keeps_out_of_its_reach(play, full):
    at(play, 44, 21)
    end, keys, squares = outing(play, full, ("pirate", 40, 25))
    reach = {(40 + k * dx, 25 + k * dy) for k in (1, 2, 3) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    assert "space" not in keys and not reach & set(squares[1:])


def test_the_gate_is_walked_around(play, full):
    at(play, 43, 18)
    end, _, squares = outing(play, full, ("orc", 46, 20), order=hunt((44, 18)))
    assert end == Done() and (44, 18) not in squares


@pytest.mark.parametrize("inside", [True, False])
def test_from_inside_the_castle_or_far_off_it_walks_there_first(play, full, inside):
    at(play, *(GATE if inside else (30, 20)))
    monsters(play)
    if inside:
        castle(play, at=(32, 60))
    end, keys = run(play, ordered(full, hunt()))
    assert end == NOTHING and "space" not in keys and steps_off(play.party.x, play.party.y) <= 8


def test_where_the_party_stands_will_do(play, full):
    at(play, 30, 20)
    end, keys, squares = outing(play, full, order=hunt((30, 20)))
    assert end == NOTHING and "space" not in keys and max(steps_off(*q, gate=(30, 20)) for q in squares) <= 8


def test_a_fight_on_the_way_there_is_the_outings(play, full):
    at(play, 20, 20)
    end, keys, _ = outing(play, full, ("orc", 23, 21))
    assert end == Done() and "a" not in keys and steps_off(play.party.x, play.party.y) > 8


def test_interrupted_by_another_order_and_given_again(play, full):
    """Only its own turns count."""
    at(play, 44, 21)
    fed(play)
    monsters(play)
    order = hunt()
    hands = ordered(full, order)
    for _ in range(100):
        hands.step(play.sm)
        play.sm.update(1 / 60)
    magic_of(play, CLERIC, 0)
    hands.give(rest("heal_mp", 90))
    assert run(play, hands)[0] == Done()
    hands.give(order)
    end, keys = run(play, hands)
    assert end == NOTHING and 48 <= len(keys) <= 52


def test_interrupted_in_its_fight(play, full):
    """It is over once the other order is."""
    at(play, 44, 21)
    monsters(play, ("orc", 44, 22))
    order = hunt()
    hands = ordered(full, order)
    while look(play.sm).place != "fight" or "fought" not in order.memory:
        hands.step(play.sm)
        play.sm.update(1 / 60)
    hands.give(cast("cured"))
    assert run(play, hands)[0] == Done()
    hands.give(order)
    assert run(play, hands) == (Done(), [])


def test_a_saved_and_loaded_hunt_goes_on(play, full):
    at(play, 44, 21)
    monsters(play)
    loaded = run_loading(play, full, hunt())
    at(play, 44, 21)
    assert loaded == run(play, ordered(full, hunt())) and loaded[0] == NOTHING  # the round goes on as it was


# --- every order ---------------------------------------------------------------


@pytest.mark.parametrize("order", [cast("food"), rest("cured", 10)])
def test_what_they_cannot_do(play, full, order):
    assert run(play, ordered(full, order)) == (Failed("not built"), [])


def test_an_order_for_where_the_party_stands_is_saved_and_loaded():
    order = rest("heal_mp", 20)
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order


# --- pinned: walking through a reach, and fighting the shooter -----------------


ISLE_PIRATE = ("pirate", 52, 38)


def through(spot):
    return Order("walk_through", "pinned", Spot(0, *spot))


def health(play, *hp):
    """As the walk begins: monsters() gives everyone 1000."""
    def set_them(n):
        if n == 0:
            for m, points in zip(play.party.members, hp):
                m.max_hp, m.hp = 150, points
    return set_them


def test_through_a_reach_that_bars_every_other_way(play, full):
    """The isle's only way north lies in the pirate's reach: a fresh party
    (150 each) takes the shots of a short walk and gets there."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, ISLE_PIRATE, order=through((53, 39)), before_each=health(play, *(150,) * 4))
    assert end == Done() and keys and (play.party.x, play.party.y) == (53, 39)


def test_not_through_shots_that_could_kill(play, full):
    """Half the turns in reach a hit, each up to 85: a member at 80 would not
    live through one."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, ISLE_PIRATE, order=through((53, 39)), before_each=health(play, 150, 150, 80, 150))
    assert (end, keys) == (Failed("would kill"), [])


def test_nothing_to_walk_through_where_no_reach_bars_the_way(play, full):
    at(play, 44, 21)
    end, keys, _ = outing(play, full, order=through((42, 21)))
    assert (end, keys) == (Failed("no reach on the way"), [])
    end, keys, _ = outing(play, full, order=through((44, 21)))
    assert (end, keys) == (Failed("no reach on the way"), [])


def test_the_pirate_is_fought(play, full):
    """The party goes beside the ship, through its reach, and attacks it."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, ISLE_PIRATE, order=Order("engage", "pinned", None))
    assert end == Done() and keys


def test_not_to_a_pirate_through_shots_that_could_kill(play, full):
    """The same check as the walk through: a member at 80 would not live
    through a hit on the way to the ship."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, ISLE_PIRATE, order=Order("engage", "pinned", None),
                          before_each=health(play, 150, 150, 80, 150))
    assert (end, keys) == (Failed("would kill"), [])


def test_nobody_to_fight(play, full):
    at(play, 44, 21)
    end, keys, _ = outing(play, full, order=Order("engage", "pinned", None))
    assert (end, keys) == (Failed("nobody to fight"), [])
