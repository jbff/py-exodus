"""What the party does where it stands (py_exodus/hands/field_jobs.py):
casting, resting and hunting, in the real game."""
import json
import random

import pytest

from py_exodus.combat import magic
from py_exodus.constants import SOSARIA, Direction, Profession, Spell, Status, Transport, sosaria_steps
from py_exodus.entities import risk
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.entities.upkeep import chest_gold_spell
from py_exodus.hands import jobs, look_round
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import SPELLS, chase, open_hand
from py_exodus.hands.field_jobs import hunt as hunting
from py_exodus.hands.fire import chasers, in_reach, meeting, toll, under_fire
from py_exodus.hands.order import Order, Walk
from py_exodus.quest.costs import load as load_costs
from py_exodus.quest.fill import everything
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import load
from py_exodus.player.player import Player
from py_exodus.quest.view import Spot, Test, measure
from py_exodus.world.grounds import ashore, circuit, circuits
from tests.play_driver import PlaySession
from tests.test_hands_go import BRITISH, SOUTH as SOUTH_GATE, monsters, town as in_town
from tests.test_player import opening
from tests.test_player import play as played
from tests.test_hands_lord_british import GATE, castle, new_game, run
from tests.quest_helpers import BRITAIN_GATE, YEW_GATE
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


def hps_of(play):
    return [m.hp for m in play.party.members]


def statuses(play):
    return [m.status for m in play.party.members]


def casts(keys):
    """The caster, the letter and the target of each, by someone with one book."""
    assert keys[::4] == ["c"] * (len(keys) // 4)
    return ["".join(keys[i + 1:i + 4]) for i in range(0, len(keys), 4)]


# --- casting -------------------------------------------------------------------


def test_two_heals_on_the_two_worst_off(play, full):
    """The magic in hand spent, the order is done: the planner looks again."""
    magic_of(play, CLERIC, 25, pool=25)
    hps(play, 75, 100, 30, 30)  # of 150, 100, 100 and 120
    end, keys = run(play, ordered(full, cast("hp", 80)))
    assert end == Done() and casts(keys) == ["2c4", "2c3"] and len(keys) == 8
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
    assert end == Done() and casts(keys) == ["2h1"] and statuses(play).count(Status.POISONED) == 1


def test_no_magic_to_spend_at_all_fails(play, full):
    magic_of(play, CLERIC, 9, pool=25)
    hps(play, 75, 100, 30, 30)
    assert run(play, ordered(full, cast("hp", 80))) == (NO_MAGIC, [])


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
             ("alive", "n"): Spell.SURMANDUM, ("opened", "b"): Spell.APPAR_UNEM}
    table = {(need, s.letter): s.spell.cost for need, spells in SPELLS.items() for s in spells}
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


@pytest.mark.parametrize("hp", (96, 100))
def test_the_poisoned_are_not_rested_with_the_healers_grace(play, full, hp):
    """A healer may leave them the poison's share; a rest for their health
    never ends well while they are poisoned."""
    fed(play)
    struck(play, Status.GOOD, Status.GOOD, Status.POISONED)
    hps(play, 150, 100, hp, 120)
    assert run(play, ordered(full, rest("hp", 100))) == (Failed("poisoned"), [])


def test_a_rest_for_magic_goes_on_poisoned(play, full):
    """Only a rest to heal never ends well under poison: the cure's magic
    is rested for with it (the tree says who rests when)."""
    fed(play)
    magic_of(play, CLERIC, 0)
    struck(play, Status.POISONED)
    assert run(play, ordered(full, rest("cure_mp", 20)))[1][:1] == ["space"]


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
    assert passed > 20 and set(keys[passed:]) == {"space"} and len(keys) - passed < 55 - passed // AGE_EVERY_OFF_SOSARIA


def test_a_rest_in_a_town_stays_there(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    castle(play)
    end, keys = run(play, ordered(full, Order("rest_in", "heal_mp", None, 20)))
    assert end == Done() and look(play.sm).place == "town" and member(play, CLERIC).mp == 20
    assert set(keys) == {"space"} and AGE_EVERY_OFF_SOSARIA * 14 <= len(keys) <= AGE_EVERY_OFF_SOSARIA * 15  # a point every 4th turn, 15 outside


def test_a_rest_in_a_town_is_not_taken_outside(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    assert run(play, ordered(full, Order("rest_in", "heal_mp", None, 20))) == (Failed("not in a town"), [])


@pytest.mark.parametrize("job, end", [("rest", Failed("in reach")), ("rest_here", Failed("in reach")), ("rest_in", Failed("not in a town"))])
def test_no_rest_passes_a_turn_in_a_shots_reach(play, full, job, end):
    """On a shore a pirate's shots reach: no turn passed."""
    fed(play)
    magic_of(play, CLERIC, 5)
    monsters(play, ("pirate", 52, 38))
    at(play, 48, 37)
    assert in_reach(look(play.sm), (48, 37), full)
    assert run(play, ordered(full, Order(job, "heal_mp", None, 20))) == (end, [])


@pytest.mark.parametrize("need, status", [("hp", Status.GOOD), ("cured", Status.POISONED), ("alive", Status.DEAD)])
def test_no_spell_is_cast_in_a_shots_reach(play, full, need, status):
    """A cast is a turn where the party stands, as a pass is: none in a
    shot's reach, whoever lacks it (seeds 78 and 96: a heal cast there, and
    the next shot killed)."""
    magic_of(play, CLERIC, 99)
    monsters(play, ("pirate", 52, 38))  # everyone at 1000 HP
    hps(play, 1000, 1000, 40, 1000)
    struck(play, Status.GOOD, Status.GOOD, status)
    at(play, 48, 37)
    assert in_reach(look(play.sm), (48, 37), full)
    assert run(play, ordered(full, cast(need, 60))) == (Failed("in reach"), [])


def test_back_into_town_takes_no_turn_on_sosaria(play, full):
    """Seed 23: just out of the town at (7,44), a pirate at (7,46). Every
    walk out of reach is a turn in it; going back in is none."""
    at(play, 7, 44)
    monsters(play, ("pirate", 7, 46))
    sight = look(play.sm)
    assert in_reach(sight, (7, 44), full)
    was = hps_of(play)
    back = Order("go_back_in", "in_shelter", None)
    end, keys = run(play, ordered(full, back))
    assert end == Done() and keys == ["e"] and look(play.sm).place == "town" and hps_of(play) == was
    assert run(play, ordered(full, back)) == (Done(), [])
    assert run(play, ordered(full, Order("step_out", "in_shelter", None))) == (Done(), [])  # no shot flies here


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

WALKS = 150  # keys a hunt with nothing coming is watched for: it never ends by itself
BRITAIN, YEW = BRITAIN_GATE, YEW_GATE  # their gates


def hunt(gate=GATE):
    return Order("hunt", "gold", Spot(0, *gate), prey=chest_gold_spell())


def at(play, x, y):
    play.party.x, play.party.y = x, y


def outing(play, full, *them, order=None, before_each=lambda n: None, upto=None):
    """With these monsters and no others: the end, the keys, and the squares
    stood on. ``upto``: so many keys at most (no end yet: None)."""
    monsters(play, *them)
    squares = []

    def watch(n):
        before_each(n)
        squares.append((play.party.x, play.party.y))

    return *run(play, ordered(full, order or hunt()), watch, upto=upto), squares


def steps_off(x, y, gate=GATE):
    return abs(x - gate[0]) + abs(y - gate[1])


def test_one_beside_the_party_is_attacked_and_its_chest_left_to_the_planner(play, full):
    at(play, 44, 21)
    end, keys, _ = outing(play, full, ("orc", 44, 22))
    assert end == Done() and not play.screen.creatures and lying(play)
    assert keys == ["a", "down"]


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
    """An orc by Death Gulch, which no walk leads to, two squares off across
    the water: the party walks on, round its circuit."""
    at(play, 53, 31)
    monsters(play, ("orc", 55, 31))
    walk = hunting(hunt(), look(play.sm), full)
    assert isinstance(walk, Walk) and walk.trip.startswith("leg")


def test_a_sea_monster_is_attacked_from_the_shore(play, full):
    at(play, 53, 38)
    end, keys, _ = outing(play, full, ("squid", 52, 38), order=hunt((53, 41)))
    assert end == Done() and keys == ["a", "left"]


def test_a_pirate_ship_beside_is_attacked_as_any_monster(play, full):
    """Pirates and dragons are monsters like any other (the user,
    2026-12-19): one beside the party is attacked, even in the water."""
    at(play, 53, 38)
    end, keys, _ = outing(play, full, ("pirate", 52, 38), order=hunt((53, 41)))
    assert end == Done() and keys[0] == "a"


@pytest.mark.parametrize("ship", ["pirate", "squid"])
def test_a_shots_reach_is_walked_through_where_no_other_way_is(play, full, ship):
    """On a small isle, the only way to the orc lies in a pirate's reach: the
    reach is a cost, not a wall, so the hunt goes through it as it does past
    a squid, which does not shoot (user redesign 2026-12-18)."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, (ship, 52, 38), ("orc", 54, 37), order=hunt((53, 41)))
    assert end == Done() and keys[0] == "up"


def test_nor_what_is_harmless_by_its_looks(play, full):
    at(play, 44, 21)
    play.party.dynamic_objects = [{"tile": "horse", "x": 44, "y": 22}]
    end, keys, _ = outing(play, full, upto=WALKS)
    assert end is None and "a" not in keys


def test_one_at_the_edge_of_sight_is_met(play, full):
    at(play, 42, 21)
    end, keys, _ = outing(play, full, ("orc", 37, 21))
    assert end == Done() and "space" not in keys


ROUND = 200  # keys: the default circuit is 74 steps, and the walk to it


def test_the_land_out_of_every_pirates_reach(full):
    """No water within three squares on any line. Britain's and the castle's
    gates touch the sea; a few steps inland is out of reach, and all round Yew."""
    assert not any(ashore(full, gate) for gate in (GATE, BRITAIN))
    assert ashore(full, (46, 23)) and not ashore(full, (47, 22)) and ashore(full, (41, 18))
    assert all(ashore(full, at) for at in ((30, 16), (34, 20), (38, 12), (34, 11)))


def test_with_nothing_in_sight_it_walks_its_circuit(play, full):
    """Never in place: every monster on Sosaria walks at the party and stops
    at the first water or mountains. A circuit goes by where they stop: from
    Lord British's castle the default one, round Yew's mountains, from a
    waypoint to the next, and round again; never onto a gate."""
    at(play, 44, 21)
    default = circuits()[0]
    end, keys, squares = outing(play, full, upto=ROUND)
    assert end is None and "space" not in keys
    assert not {(town.x, town.y) for town in everything().spots("town")} & set(squares)
    first = [squares.index(waypoint) for waypoint in default.waypoints]
    assert first == sorted(first)  # each in its turn
    assert default.start in squares[first[-1] :]  # and round again


@pytest.mark.parametrize("gate", [GATE, (56, 31), (7, 44)], ids=["Lord British", "Death Gulch", "Grey"])
def test_the_circuit_is_the_one_nearest_the_spot(play, full, gate):
    waypoints = circuit(gate).waypoints
    at(play, *waypoints[-1])
    monsters(play)
    order = hunt(gate)
    walk = hunting(order, look(play.sm), full)
    assert isinstance(walk, Walk) and walk.goals == (waypoints[0],)
    order.memory["leg"] = len(waypoints) - 1  # on the last: round again
    walk = hunting(order, look(play.sm), full)
    assert isinstance(walk, Walk) and walk.goals == (waypoints[0],) and order.memory["leg"] == 0


#: Seed 25 at turn 10,000, the party at (47, 23) after 10,000 turns of hunting
#: by Britain: every one of the game's 32 monsters, none of which could step.
STUCK = (
    ("thief", 20, 7), ("orc", 55, 31), ("orc", 50, 59), ("orc", 23, 28), ("orc", 7, 26), ("giant", 49, 56),
    ("skeleton", 46, 59), ("orc", 19, 8), ("orc", 58, 57), ("orc", 35, 59), ("pirate", 32, 41), ("orc", 21, 27),
    ("skeleton", 49, 57), ("daemon", 45, 59), ("pirate", 14, 16), ("skeleton", 59, 57), ("skeleton", 38, 59),
    ("thief", 55, 32), ("thief", 39, 59), ("skeleton", 46, 58), ("orc", 44, 59), ("giant", 36, 59),
    ("skeleton", 5, 8), ("fighter", 25, 29), ("orc", 37, 59), ("fighter", 56, 32), ("pincher", 55, 33),
    ("orc", 7, 27), ("orc", 6, 8), ("orc", 27, 30), ("orc", 43, 41), ("orc", 47, 40),
)  # fmt: skip


def test_a_hunt_on_a_full_board_meets_stuck_monsters(play, full):
    """The game keeps its 32 monsters until they die, and each walks straight
    at the party until water or mountains stop it. With every slot taken by
    one that is stuck, nothing new comes: the circuit goes by where they
    stand, and meets them, within what the planner gives a hunt."""
    at(play, 47, 23)
    order = hunt()
    budget = Errand("hunt", "gold", order.spot, load_costs().do("hunt", 1)).budget
    end, keys, _ = outing(play, full, *STUCK, order=order, upto=budget)
    assert end == Done() and "space" not in keys


def test_every_prey_in_sight_is_a_goal_of_one_walk(play, full):
    """So that two prey can't send it to and fro: Go keeps the way it
    chose while they move (the user, 2026-12-19)."""
    at(play, 44, 21)
    monsters(play, ("orc", 41, 21), ("orc", 47, 21))
    walk = hunting(hunt(), look(play.sm), full)
    assert isinstance(walk, Walk) and walk.trip == "prey"
    assert {(42, 21), (46, 21)} <= set(walk.goals)


def test_a_pirate_in_sight_is_hunted(play, full):
    """The party goes beside the ship, through its reach, and fights it."""
    at(play, 53, 41)
    end, keys, _ = outing(play, full, ISLE_PIRATE, order=hunt((53, 41)))
    assert end == Done() and keys


def test_stranded_it_waits_for_a_pirate_and_leaves_in_its_ship(play, full):
    """Seed 3 (2026-12-21): the whirlpool took the ship from the isle of the
    Exotic armour, and every hunt failed on the same turn, for ever."""
    at(play, 19, 44)
    play.party.dynamic_objects = []
    come, field = 8, play.screen

    def pirate(n):
        if play.screen is field and play.party.moves - began >= come and not field.creatures:
            monsters(play, ("pirate", 19, 42))

    began = play.party.moves
    end, keys, squares = outing(play, full, before_each=pirate, order=hunt())
    assert end == Done() and keys[:come] == ["space"] * come and set(squares) <= {(19, 44), (20, 44), (18, 44)}


#: The bay north of Yew's mountains: a pirate that comes at the party stops
#: at (26, 6), and the shore under it is three squares deep.
BAY_PIRATE, UNDER_THE_BAY = ("pirate", 26, 6), (26, 10)


def test_a_walk_to_a_pirate_goes_straight_at_it(play, full):
    """No way goes round a shooter the walk goes up to: it turns with the
    party at every step. Its reach is no cost on that walk, so the party
    walks up the shore and fights; it used to step left and right under the
    bay until it had made no headway (117 times in 100 games)."""
    at(play, *UNDER_THE_BAY)
    end, keys, squares = outing(play, full, BAY_PIRATE, order=hunt())
    assert end == Done() and keys == ["up", "up", "up"] and squares[-1] == (26, 7)


def test_a_weak_party_does_not_walk_a_line_that_likely_kills(play, full):
    """Two turns in the pirate's reach, and members a second hit would
    kill: the shots may cost more than the chest a fight leaves
    (entities/risk.py). The pirate is passed by, and the hunt walks its
    circuit."""
    at(play, *UNDER_THE_BAY)
    monsters(play, BAY_PIRATE)
    hps(play, 117, 106, 144, 131)  # seed 17, turn 1364: two of them died on this line
    sight = look(play.sm)
    way = [(26, 9), (26, 8), (26, 7)]
    assert [in_reach(sight, square, full) for square in way] == [True, True, False]
    assert not risk.worth(toll(sight, tuple(way), full), chest_gold_spell())
    walk = hunting(hunt(), sight, full)
    assert isinstance(walk, Walk) and walk.trip.startswith("leg")


@pytest.mark.parametrize("hp", (150, 300))
def test_a_strong_party_walks_through_fire_to_its_goal(play, full, hp):
    """A new party's 150 each stand two turns of shots well enough for a
    fight's chest; at 300 the line costs nothing at all."""
    at(play, *UNDER_THE_BAY)
    monsters(play, BAY_PIRATE)
    hps(play, hp, hp, hp, hp)
    sight = look(play.sm)
    cost = toll(sight, ((26, 9), (26, 8), (26, 7)), full)
    assert risk.worth(cost, chest_gold_spell()) and (cost == 0) == (hp == 300)
    walk = hunting(hunt(), sight, full)
    assert isinstance(walk, Walk) and (walk.trip, walk.goals) == ("prey", ((26, 7),))


def test_other_shooters_on_the_way_are_still_a_cost(play, full):
    """Only the shooters the walk goes up to are left out of its reach."""
    at(play, *UNDER_THE_BAY)
    monsters(play, BAY_PIRATE)
    sight = look(play.sm)
    assert (26, 8) in under_fire(sight, full) and (26, 8) not in under_fire(sight, full, {(26, 6)})
    assert (26, 8) in under_fire(sight, full, {(30, 6)})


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
    squares = []
    end, keys = run(play, ordered(full, hunt()), lambda n: squares.append((play.party.x, play.party.y)), upto=WALKS)
    assert end is None and "space" not in keys and circuits()[0].start in squares


def test_a_fight_on_the_way_there_is_the_outings(play, full):
    at(play, 20, 20)
    end, keys, _ = outing(play, full, ("orc", 23, 21))
    assert end == Done() and "a" not in keys and steps_off(play.party.x, play.party.y) > 8


def test_interrupted_by_another_order_and_given_again(play, full):
    """It goes on walking its round."""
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
    end, keys = run(play, hands, upto=WALKS)
    assert end is None and "space" not in keys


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
    loaded = run_loading(play, full, hunt(), upto=WALKS)
    at(play, 44, 21)
    assert loaded == run(play, ordered(full, hunt()), upto=WALKS)  # the round goes on as it was


def test_a_rest_in_a_town_with_no_way_out_known_looks_round_for_one(play, assets):  # noqa: F811
    """As every job that has to be outside does (order.enter)."""
    in_town(play, BRITISH, SOUTH_GATE)
    for m in play.party.members:
        m.hp, m.max_hp, m.food = 500, 1000, 50
    chart, sight = Chart.blank(assets), look(play.sm)
    chart.enter(BRITISH)
    chart.note(sight)
    walk = jobs.JOBS["rest"](rest("hp", 100), sight, chart)
    assert walk.goals == chart.ways_out(BRITISH) and walk.instead.trip.startswith("look")


# --- every order ---------------------------------------------------------------


@pytest.mark.parametrize("order", [cast("food"), rest("cured", 10)])
def test_what_they_cannot_do(play, full, order):
    assert run(play, ordered(full, order)) == (Failed("not built"), [])


def test_an_order_for_where_the_party_stands_is_saved_and_loaded():
    order = rest("heal_mp", 20)
    saved = order.to_dict()
    # The Book's, given anew at each look: never saved with it.
    order.sites, order.no_talk, order.guards = [[0, 8, 8]], [3], [[1, "guard", 2, 2]]
    order.looked = order.looked_now = frozenset({(1, 1)})
    order.unheard = {4: ((1, 1), None)}
    assert order.to_dict() == saved and not {"sites", "no_talk", "looked", "looked_now", "unheard", "guards"} & set(saved)
    order = rest("heal_mp", 20)
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order


# --- a shooter in sight: fighting it ---------------------------------------------


ISLE_PIRATE = ("pirate", 52, 38)


def health(play, *hp):
    """As the walk begins: monsters() gives everyone 1000."""
    def set_them(n):
        if n == 0:
            for m, points in zip(play.party.members, hp):
                m.max_hp, m.hp = 150, points
    return set_them


# --- opening a chest ---------------------------------------------------------


def chests(play, *squares):
    play.party.dynamic_objects[:] = [{"tile": "chest", "x": x, "y": y} for x, y in squares]


def lying(play):
    return {(o["x"], o["y"]) for o in play.party.dynamic_objects if o.get("tile") == "chest"}


class Rolls:
    """The spell's own roll, fixed: 0 fails it (one time in four)."""

    def __init__(self, roll):
        self.roll = roll

    def randrange(self, n):
        return self.roll


@pytest.mark.parametrize("roll, left", [(1, set()), (0, {(42, 21)})])
def test_the_spell_on_the_nearest_chest_once(play, full, monkeypatch, roll, left):
    """Two steps west, then C, the caster, B: one cast, whatever came of it.
    A failed one leaves the chest, for the planner to order again."""
    at(play, 44, 21)
    chests(play, (42, 21), (47, 21))
    magic_of(play, PALADIN, 0)
    magic_of(play, CLERIC, 20)
    monkeypatch.setattr(magic, "random", Rolls(roll))
    end, keys, _ = outing(play, full, order=Order("open_cast", "opened", None))
    assert end == Done() and keys == ["left", "left", "c", str(CLERIC + 1), "b"]
    assert lying(play) == left | {(47, 21)} and play.screen.text_log.lines.count("APPAR UNEM") == 1


def test_no_spell_without_its_magic(play, full):
    at(play, 44, 21)
    chests(play, (42, 21))
    magic_of(play, PALADIN, 0)
    magic_of(play, CLERIC, Spell.APPAR_UNEM.cost - 1)
    assert outing(play, full, order=Order("open_cast", "opened", None))[:2] == (NO_MAGIC, [])


@pytest.mark.parametrize("dead, dexterity, opener", [
    ((), 99, THIEF),  # the Thief's bonus is more than any dexterity
    ((THIEF,), 99, CLERIC),
    ((THIEF,), 0, PALADIN),  # of the others, the most dexterous
])
def test_by_hand_by_who_best_dodges_a_trap(play, full, monkeypatch, dead, dexterity, opener):
    """The game's own measure, world/chests.disarm_factor."""
    at(play, 44, 21)
    chests(play, (44, 22))
    struck(play, *(Status.DEAD if i in dead else Status.GOOD for i in range(4)))
    member(play, CLERIC).character.dexterity = dexterity
    end, keys, _ = outing(play, full, order=Order("open_hand", "opened", None))
    assert end == Done() and keys == ["down", "g", str(opener + 1)] and not lying(play)


def test_a_chest_in_a_town_is_the_towns(play, full):
    screen = castle(play)
    screen.game_map.set_tile(33, 17, play.asset_mgr.tile_defs_by_name["chest"])
    assert run(play, ordered(full, Order("open_hand", "opened", None))) == (Done(), [])


def test_a_chest_out_of_sight_on_the_way_is_still_the_one_opened(play, full):
    """From (33,16) the chest at (35,15) is in sight; the first step of the
    way to it, onto (33,15), hides it. The order is to open the chest that
    was seen: the hands walk on to it, and do not end the order on the
    way, with nothing changed (seed 11 at level 6 did so for 87 orders)."""
    at(play, 33, 16)
    chests(play, (35, 15))
    play.party.x, play.party.y = 33, 15
    assert look(play.sm).seen.get((35, 15)) != "chest"  # the walk's first square hides it
    at(play, 33, 16)
    end, keys, squares = outing(play, full, order=Order("open_hand", "opened", None))
    assert end == Done() and keys[-2] == "g" and not lying(play)
    assert (33, 15) in squares and (play.party.x, play.party.y) == (35, 15)


def test_between_two_chests_under_fire_it_keeps_to_the_one_it_set_out_for(play, full):
    """Discovery seed 32 (2026-12-23): a pirate held by the shore kept level
    with the party, and from each of two squares the other chest was the
    cheaper by its fire: 20 turns to and fro, till everyone was dead."""
    order, been = Order("open_hand", "opened", None), []
    chests(play, (7, 12), (12, 10))
    for y in (10, 11, 10, 11):
        at(play, 7, y)
        monsters(play, ("pirate", 4, y))
        been.append(open_hand(order, look(play.sm), full).goals)
    assert len(set(been)) == 1


def test_a_chest_in_a_shooters_reach_is_walked_to_when_ordered(play, full):
    """Whether its shots are worth the chest is the planner's to weigh
    (tests/test_player.py); the hands walk where they are sent."""
    at(play, *UNDER_THE_BAY)
    chests(play, (26, 8))
    end, keys, _ = outing(play, full, BAY_PIRATE, order=Order("open_hand", "opened", None))
    assert end == Done() and keys[:3] == ["up", "up", "g"] and not lying(play)


#: Seed 43: by the inlet, a giant five squares off across the water; the
#: way round it begins with a step west, from which it is out of sight.
INLET, BY_THE_INLET, GIANT = (46, 28), (38, 37), ("giant", 43, 41)


def test_prey_seen_is_kept_after_when_a_step_hides_it(play, full):
    """Seed 43 paced (38, 37) to (37, 37) and back for thousands of turns:
    one step west hid the giant, and the hunt went back to its circuit. It
    keeps going to where it saw its prey."""
    order = hunt(INLET)
    at(play, *BY_THE_INLET)
    monsters(play, GIANT)
    walk = hunting(order, look(play.sm), full)
    assert isinstance(walk, Walk) and walk.trip == "prey"
    at(play, 37, 37)
    sight = look(play.sm)
    assert not any(f.hostile for f in sight.figures)
    again = hunting(order, sight, full)
    assert isinstance(again, Walk) and (again.trip, again.goals) == ("prey", walk.goals)


def test_where_prey_was_seen_is_forgotten_once_seen_empty(play, full):
    order = hunt(INLET)
    at(play, *BY_THE_INLET)
    monsters(play, GIANT)
    hunting(order, look(play.sm), full)
    monsters(play)  # it went: the square is in sight, and nobody on it
    walk = hunting(order, look(play.sm), full)
    assert isinstance(walk, Walk) and walk.trip.startswith("leg")


def test_where_another_ship_lies_is_no_place_to_fight_from(play, full):
    """Discovery seed 36 (2026-12-23): aboard, orcs on the shore, an empty
    frigate beside them: the party left its ship to step over to that one,
    on foot saw no place to fight from, went aboard again, and so on for 640
    turns. Its own ship lies beside them as well."""
    play.party.dynamic_objects = [{"tile": "frigate", "x": x, "y": 49} for x in (58, 59)]
    at(play, 59, 49)
    monsters(play, ("giant", 55, 49), ("orc", 56, 49), ("orc", 57, 49))
    play.screen._update_creatures = lambda: None
    fair = lambda n: setattr(play.party, "wind_direction", Direction.EAST)  # noqa: E731
    end, keys = run(play, ordered(full, hunt()), before_each=fair, upto=12)
    assert keys.count("x") == 0 and "a" in keys, keys


def test_one_it_cannot_get_at_does_not_hide_the_prey_it_was_after(play, full):
    """Discovery seed 37 (2026-12-23): on its way to a skeleton out of sight,
    a step brought an orc across the water into sight, and the hunt turned
    back to its circuit; a step back the orc was gone and the skeleton
    remembered: to and fro for 530 turns, till the party starved."""
    order, seen = hunt(), (49, 56)
    at(play, 49, 50)
    monsters(play, ("orc", 54, 45))
    order.memory["prey_seen"] = [list(seen)]
    sight = look(play.sm)
    assert seen not in sight.seen
    walk = hunting(order, sight, full)
    assert isinstance(walk, Walk) and walk.trip == "prey" and walk.prey == {seen}
    assert order.memory["prey_seen"] == [list(seen)]


#: Seed 10 (2026-12-21): walking south down (38, y) on an errand, a dragon
#: two squares behind and an orc between, the dragon firing most turns; the
#: party never turned, and died.
ON_THE_ERRAND, SOUTH = (38, 34), Walk(0, ((38, 50),))


def errand(monkeypatch, walk=SOUTH):
    """An order whose job is a walk: the planner's errand, as the hands get it."""
    monkeypatch.setitem(jobs.JOBS, "errand", lambda order, sight, chart: walk)
    return Order("errand", "test", None)


@pytest.mark.parametrize("them", [[("dragon", 38, 32)], [("dragon", 38, 32), ("orc", 38, 33)]])
def test_a_shooter_that_follows_the_party_is_turned_on(play, full, monkeypatch, them):
    """A shooter that can walk up to the party and has it in reach follows
    it wherever it goes, firing: it is prey on any walk (the user,
    2026-12-21). The party turns on it, and it is fought within a few
    keys; an orc beside the party first, whose chest then holds the dragon."""
    at(play, *ON_THE_ERRAND)
    monsters(play, *them)
    sight = look(play.sm)
    assert chasers(sight, full) == {(38, 32)}
    walk = chase(SOUTH, sight, full)
    if len(them) == 1:
        assert isinstance(walk, Walk) and walk.prey == {(38, 32)}
    else:
        assert walk == Do("a", (("attack:direction", "up"),))
    run(play, ordered(full, errand(monkeypatch)), upto=6)
    assert not any(c["name"] == them[-1][0] for c in play.screen.creatures)


#: Discovery seed 52 (2026-12-23): on the coast road, a pirate four squares
#: off. The party stepped to and fro before it, shot at till all were dead.
COAST, ONE_PIRATE, ALONG = (54, 60), (50, 60), Walk(0, ((56, 40),))


def test_a_pirate_that_follows_along_the_shore_is_met_there(play, full, monkeypatch):
    """No land lies beside it out on the water, but it comes up to the party:
    that goes to the shore, stands there for it, and fights."""
    at(play, *COAST)
    monsters(play, ("pirate", *ONE_PIRATE))
    play.party.members[2].hp = 130
    sight = look(play.sm)
    assert chasers(sight, full) == {ONE_PIRATE}
    square, turns = meeting(sight, full, {ONE_PIRATE})
    assert square == (53, 60) and turns == 2
    run(play, ordered(full, errand(monkeypatch, ALONG)), upto=6)
    assert not any(c["name"] == "pirate" for c in play.screen.creatures)


def test_a_shooter_beside_the_party_is_attacked_not_walked_away_from(play, full):
    at(play, 53, 60)
    monsters(play, ("pirate", 52, 60))
    turn = chase(ALONG, look(play.sm), full)
    assert isinstance(turn, Do) and turn.key == "a"


def test_a_shooter_that_cannot_walk_up_is_no_prey_of_an_errand(play, full):
    """A pirate on the water three squares off has the party in reach, but
    can come no closer: the walk goes on, its reach a cost (fire.py)."""
    at(play, 39, 40)
    monsters(play, ("pirate", 42, 40))
    sight = look(play.sm)
    assert in_reach(sight, (39, 40), full) and not chasers(sight, full)
    assert chase(Walk(0, ((38, 50),)), sight, full) is None


def test_a_shooter_whose_step_leaves_it_in_place_is_no_prey_of_an_errand(play, full):
    """Seed 30, by Grey: pirates on the water, one with the party in reach,
    and water round to the party, but land or another pirate in the way of
    the one step the game gives each toward the party. It never follows, so the party does not
    turn on it, to swing in and out of its reach (the walk prices it)."""
    at(play, 9, 44)
    monsters(play, ("pirate", 7, 40), ("pirate", 6, 41), ("pirate", 6, 42))
    sight = look(play.sm)
    assert in_reach(sight, (9, 44), full) and not chasers(sight, full)
    assert chase(Walk(0, ((6, 13),)), sight, full) is None


def test_a_shooter_out_of_reach_is_no_prey_of_an_errand(play, full):
    at(play, *ON_THE_ERRAND)
    monsters(play, ("dragon", 33, 28))
    sight = look(play.sm)
    assert not chasers(sight, full) and chase(SOUTH, sight, full) is None


def test_a_walk_up_to_prey_is_left_as_it_is(play, full):
    at(play, *ON_THE_ERRAND)
    monsters(play, ("dragon", 38, 32))
    hunting_walk = Walk(0, ((40, 40),), prey=frozenset({(40, 41)}))
    assert chase(hunting_walk, look(play.sm), full) is None


# --- the hunt on a map that grows (stage 7) -----------------------------------


def test_a_hunt_with_no_way_to_its_circuit_walks_towards_it(assets, play):
    """Discovery: the waypoint is not on the chart, so there is no way to
    it; the hunt walks to the frontier square nearest it, and passes no turn."""
    chart = Chart.blank(assets)
    for _ in range(3):
        chart.note(look(play.sm))
    sight = look(play.sm)
    part = hunting(hunt(circuits()[-1].start), sight, chart)  # the circuit in the west
    waypoint = part.goals[0]
    assert chart.tile(SOSARIA, *waypoint) is None
    assert isinstance(part.instead, Walk) and part.instead.trip.startswith("look ")
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT, sight.seen)
    assert sosaria_steps(part.instead.goals[0], waypoint) == min(sosaria_steps(at, waypoint) for at in edge)
    assert part.instead.instead == Do("space")  # and with no way to that, the wait for prey


def test_on_a_full_chart_the_hunt_waits_as_it_did(play, full):
    """On the isle of seed 3's stranded party a full chart has no frontier:
    with no way to the circuit the hunt waits for prey to come."""
    at(play, 19, 44)
    play.party.dynamic_objects = []
    part = hunting(hunt(), look(play.sm), full)
    assert isinstance(part, Walk) and part.instead == Do("space")


def test_a_new_party_in_discovery_passes_no_turn_hunting(assets):
    sm, _ = opening(assets, 0)
    keys = played(sm, Player.new(assets, discovery=True), 100)
    assert len(keys) == 100 and "space" not in keys  # the hunt's first walk had no way, and it passed


def test_set_down_on_land_never_seen_it_has_a_goal_after_one_look(assets, play):
    """A gate's far site (the one to the Snake's isle), a blank chart, one
    look: the hunt walks towards its circuit, and the region can be explored."""
    at(play, 57, 46)
    chart, sight = Chart.blank(assets), look(play.sm)
    chart.note(sight)
    assert isinstance(hunting(hunt(), sight, chart).instead, Walk)
    order = Order("explore", "learn", Spot(SOSARIA, 56, 40), shop="unseen", region=16)
    assert isinstance(look_round.explore(order, sight, chart), Walk)
