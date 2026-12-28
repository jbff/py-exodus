"""What the party does where it stands (py_exodus/hands/field_jobs.py):
casting, resting and hunting, in the real game."""
import json
import random
from dataclasses import replace

import pytest

from py_exodus.combat import magic
from py_exodus.constants import MOST_GOLD, SOSARIA, Direction, Profession, Spell, Status, Transport, sosaria_steps
from py_exodus.entities import risk
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.entities.upkeep import chest_gold_spell
from py_exodus.hands import jobs, look_round
from py_exodus.hands.answers import Do, Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import SPELLS, to_a_shooter
from py_exodus.hands.field_jobs import engage as engaging
from py_exodus.hands.field_jobs import hunt as hunting
from py_exodus.hands.fire import aimed_at, in_reach, shot_in_sight, toll, under_fire
from py_exodus.hands.go import KEYS, Go
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order, Walk
from py_exodus.quest.costs import load as load_costs
from py_exodus.quest.fill import everything
from py_exodus.player.view import view as view_at
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import load
from py_exodus.player.player import Player
from py_exodus.quest.view import Spot, Test, measure
from py_exodus.world.chests import MOST_BOOTY, ROLLS, booty_gold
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
    names |= {("lasting", key): names["hp", key] for key in "ck"}  # the heal before a cure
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


def test_a_party_in_a_town_takes_its_rest_there(play, full):
    """The user, 2026-12-25: slow, but outside is a step more and a risk. It
    went out, 14 times a game, and in 7 games of 100 into a shooter's fire."""
    fed(play)
    magic_of(play, CLERIC, 5)
    castle(play)
    end, keys = run(play, ordered(full, rest("heal_mp", 20)))
    assert end == Done() and look(play.sm).place == "town" and member(play, CLERIC).mp == 20
    assert set(keys) == {"space"} and AGE_EVERY_OFF_SOSARIA * 14 <= len(keys) <= AGE_EVERY_OFF_SOSARIA * 15


def test_near_death_the_rest_is_taken_in_a_town_nearer_than_the_rest_is_long(play, full):
    """Proposed (the user, 2026-12-25, "try them all"): out on Sosaria the first fight finishes a party
    that weak; nobody attacks in a town it knows. A rest of a point is taken where it stands."""
    fed(play, 2000)
    hps(play, 120, 100, 100, 120)
    hands = Hands(full, everything())  # it knows the castle beside it
    hands.give(Order("rest_safe", "hp", None, 100))
    end, keys = run(play, hands)
    assert end == Done() and look(play.sm).place == "town" and all(m.hp == m.max_hp for m in play.party.members)


def test_a_short_rest_near_death_is_taken_where_it_stands(play, full):
    fed(play)
    hps(play, 149, 100, 100, 120)
    end, keys = run(play, ordered(full, Order("rest_safe", "hp", None, 100)))
    assert end == Done() and look(play.sm).place == "surface" and set(keys) == {"space"}


@pytest.mark.parametrize("does, need", [("rest_safe", "hp"), ("end_shooting", "hp")])
@pytest.mark.parametrize("ship", [True, False])
def test_a_town_across_the_water_counts_with_the_ship_beside_the_party(play, full, does, need, ship):
    """The walker would have gone aboard, but the job looked for a way on foot
    only, and rested in the open (review, 2026-12-28)."""
    at(play, 29, 4)
    fed(play, 2000)
    hps(play, 120, 100, 100, 120)
    if does == "end_shooting":
        monsters(play, ("pirate", 29, 7))
    play.party.dynamic_objects = [{"tile": "frigate", "x": 29, "y": 3}] if ship else []
    book = everything()
    order = Order(does, need, None, 100, towns=book.towns(), ships=frozenset({(29, 3)} if ship else ()))
    turn = jobs.JOBS[does](order, look(play.sm), full)
    assert (isinstance(turn, Walk) and set(turn.goals) == book.towns()) == ship, turn


@pytest.mark.parametrize("closed", [True, False])
def test_near_death_a_town_only_through_a_shooters_reach_is_no_town(play, full, closed):
    """The walker said "no way", and the rest where it stood was lost for that look (review, 2026-12-28)."""
    at(play, 46, 21)
    fed(play, 2000)
    monsters(play, ("dragon", 42, 23))
    hps(play, 120, 100, 100, 120)
    sight, towns = look(play.sm), frozenset({BRITAIN})
    order = Order("rest_safe", "hp", None, 100, towns=towns, closed=aimed_at(sight, full) if closed else frozenset())
    assert BRITAIN in aimed_at(sight, full)
    go = Go(towns, SOSARIA)
    go.closed = order.closed
    assert (go.step(sight, full) == Failed("no way")) == closed
    assert jobs.JOBS["rest_safe"](order, sight, full) == Do("space") if closed else isinstance(jobs.JOBS["rest_safe"](order, sight, full), Walk)


@pytest.mark.parametrize("whirl, boards", [((30, 3), False), ((31, 0), True)])
def test_a_ship_beside_the_whirlpool_takes_nobody_to_a_town(play, full, whirl, boards):
    """The walker only passes turns before such a ship (go.may_board)."""
    at(play, 29, 4)
    fed(play, 2000)
    hps(play, 120, 100, 100, 120)
    play.party.dynamic_objects = [{"tile": "frigate", "x": 29, "y": 3}]
    play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
    towns = everything().towns()
    turn = jobs.JOBS["rest_safe"](Order("rest_safe", "hp", None, 100, towns=towns, ships=frozenset({(29, 3)})), look(play.sm), full)
    assert isinstance(turn, Walk) == boards, turn


def test_a_rest_in_a_town_stays_there(play, full):
    fed(play)
    magic_of(play, CLERIC, 5)
    castle(play)
    end, keys = run(play, ordered(full, Order("rest", "heal_mp", None, 20)))
    assert end == Done() and look(play.sm).place == "town" and member(play, CLERIC).mp == 20
    assert set(keys) == {"space"} and AGE_EVERY_OFF_SOSARIA * 14 <= len(keys) <= AGE_EVERY_OFF_SOSARIA * 15  # a point every 4th turn, 15 outside


@pytest.mark.parametrize("job", ["rest", "rest_here"])
def test_no_rest_passes_a_turn_in_a_shots_reach(play, full, job):
    """On a shore a pirate's shots reach: no turn passed."""
    fed(play)
    magic_of(play, CLERIC, 5)
    monsters(play, ("pirate", 52, 38))
    at(play, 48, 37)
    assert in_reach(look(play.sm), (48, 37), full)
    assert run(play, ordered(full, Order(job, "heal_mp", None, 20))) == (Failed("in reach"), [])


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
    "hp": ("hp_pct", "living"), "mp_pct": ("mp_pct", "living"), "full_mp": ("full_mp", "living"),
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


def test_a_rest_in_a_town_needs_no_way_out(play, assets):  # noqa: F811
    """Where none is known yet it used to look round for one."""
    in_town(play, BRITISH, SOUTH_GATE)
    for m in play.party.members:
        m.hp, m.max_hp, m.food = 500, 1000, 50
    chart, sight = Chart.blank(assets), look(play.sm)
    chart.enter(BRITISH)
    chart.note(sight)
    assert jobs.JOBS["rest"](rest("hp", 100), sight, chart) == Do("space")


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


@pytest.mark.parametrize("does, opener", [("open_hand", THIEF), ("open_cast", CLERIC)])
@pytest.mark.parametrize("purse, handed", [(MOST_GOLD, True), (MOST_GOLD - MOST_BOOTY + 1, True), (MOST_GOLD - MOST_BOOTY, False)])
def test_who_opens_a_chest_has_room_for_its_gold(play, full, monkeypatch, does, opener, purse, handed):
    """The user, 2026-12-28: at 9999 the opener kept opening chests, and the
    gold went nowhere. Half of what they have more goes to the poorest."""
    monkeypatch.setattr(magic, "random", Rolls(1))
    at(play, 44, 21)
    chests(play, (44, 21))
    magic_of(play, PALADIN, 0)
    magic_of(play, CLERIC, 20)
    for i, m in enumerate(play.party.members):
        m.gold = purse if i == opener else 1000 if i == WIZARD else 2000
    before = sum(m.gold for m in play.party.members)
    end, keys, _ = outing(play, full, order=Order(does, "opened", None))
    golds = [m.gold for m in play.party.members]
    assert end == Done() and (keys[0] == "h") == handed and not lying(play)
    assert before + min(map(booty_gold, range(ROLLS))) <= sum(golds) <= before + MOST_BOOTY
    assert golds[WIZARD] == (1000 + (purse - 1000) // 2 if handed else 1000)


def test_with_nobody_left_who_has_room_the_chest_is_opened_all_the_same(play, full):
    at(play, 44, 21)
    chests(play, (44, 21))
    for m in play.party.members:
        m.gold = MOST_GOLD
    end, keys, _ = outing(play, full, order=Order("open_hand", "opened", None))
    assert end == Done() and keys == ["g", str(THIEF + 1)] and not lying(play)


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


def test_a_chest_the_way_hides_stays_among_those_it_chooses_from(play, full):
    """From (43,36) the chest at (48,40) is in sight, and the way to it is
    cheaper than the short one to (45,36), where a pirate behind the forest
    may hit the party. The first step of the way hides it, and the party
    turned back for the other, saw it again and turned round, until it had
    starved (discovery seed 939)."""
    at(play, 43, 36)
    chests(play, (45, 36), (48, 40))
    end, _, squares = outing(play, full, order=Order("open_hand", "opened", None))
    assert end == Done() and lying(play) == {(45, 36)} and squares.count((43, 36)) == 1


def test_a_cheaper_chest_in_sight_goes_before_the_one_it_set_out_for(play, full):
    at(play, 42, 36)
    chests(play, (40, 36), (48, 40))
    order = Order("open_hand", "opened", None, memory={"chest": [48, 40]})
    assert outing(play, full, order=order)[0] == Done() and lying(play) == {(48, 40)}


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


def test_prey_passed_by_in_sight_is_not_gone_back_to_when_a_step_hides_it(play, full):
    """Discovery seed 49 (2026-12-23): the hunt went for a pirate, turned it
    down once its shots were not worth it, and walked on; a step hid it, and
    the hunt went back to where it had seen it, for 200 turns, while the
    party starved. What it passes by in sight is not its prey any more."""
    order = hunt(INLET)
    at(play, *BY_THE_INLET)
    monsters(play, ("dragon", *GIANT[1:]))
    assert hunting(order, look(play.sm), full).trip == "prey"
    assert hunting(replace(order, prey=0), look(play.sm), full).trip != "prey"  # its shots aren't worth it
    at(play, 37, 37)
    sight = look(play.sm)
    assert not any(f.hostile for f in sight.figures)
    assert hunting(order, sight, full).trip != "prey"


def test_a_shooter_a_step_hides_is_gone_for_where_it_was_seen(play, full):
    """Discovery seeds 3, 34, 35 and 38 (2026-12-23): a step of the way hid
    the pirate, the engagement was over, the errand before it stepped back and
    saw it again, for hundreds of turns. As the hunt, it keeps going there."""
    order = Order("engage", "shooter", None)
    at(play, *BY_THE_INLET)
    monsters(play, ("dragon", *GIANT[1:]))
    walk = engaging(order, look(play.sm), full)
    assert isinstance(walk, Walk) and walk.trip == "shooter"
    at(play, 37, 37)
    sight = look(play.sm)
    assert not any(f.hostile for f in sight.figures)
    again = engaging(order, sight, full)
    assert isinstance(again, Walk) and (again.trip, again.goals) == ("shooter", walk.goals)


def test_the_engagement_ends_where_it_was_seen_is_seen_empty(play, full):
    order = Order("engage", "shooter", None)
    at(play, *BY_THE_INLET)
    monsters(play, ("dragon", *GIANT[1:]))
    engaging(order, look(play.sm), full)
    monsters(play)
    assert engaging(order, look(play.sm), full) == Done()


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
    assert keys.count("b") + keys.count("x") <= 1 and "a" in keys, keys


# --- the shooter in sight (the user, 2026-12-23) ------------------------------
# "Reachable, firing monster in sight, ENGAGE [if no emergency]": it is no
# hazard, and once it is fought nobody has to think of it again. Which errands
# it interrupts is the quest tree's (tests/test_quest_planner.py).


@pytest.mark.parametrize("stand, them", [
    ((38, 34), ("dragon", 38, 32)),  # discovery seed 10: it followed the party south, firing, till all were dead
    ((38, 34), ("dragon", 38, 30)),  # not in reach yet: in sight is enough
    ((53, 60), ("pirate", 52, 60)),  # beside the party
    ((56, 60), ("pirate", 52, 60)),  # by the coast: reached from the shore
])  # fmt: skip
def test_a_shooter_it_can_get_at_is_fought(play, full, stand, them):
    at(play, *stand)
    monsters(play, them)
    assert "shooter" in view_at(look(play.sm), play.party, full).signals
    run(play, ordered(full, Order("engage", "shooter", None)), upto=16)
    assert not any(c["name"] == them[0] for c in play.screen.creatures)


def test_whoever_stands_beside_the_party_is_fought_on_the_way_to_the_shooter(play, full):
    """Discovery seeds 10 and 17: a dragon behind an orc in the lane behind the
    party, which went to get round the orc and led them on for 14 squares, shot at at
    every other. As the hunt does, it fights the one beside it."""
    at(play, 38, 34)
    monsters(play, ("dragon", 38, 32), ("orc", 38, 33))
    turn = jobs.JOBS["engage"](Order("engage", "shooter", None), look(play.sm), full)
    assert turn == Do("a", (("attack:direction", "up"),))


@pytest.mark.parametrize("stand, them", [
    ((38, 34), ("orc", 38, 33)),  # no shooter, though it stands beside the party
    ((38, 34), ("orc", 38, 32)),  # no shooter: the errand goes on
    ((56, 60), ("pirate", 52, 62)),  # out on the water, no land beside it
])  # fmt: skip
def test_no_other_monster_is_gone_for(play, full, stand, them):
    at(play, *stand)
    monsters(play, them)
    sight = look(play.sm)
    assert "shooter" not in view_at(sight, play.party, full).signals
    assert jobs.JOBS["engage"](Order("engage", "shooter", None), sight, full) == Done()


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


# A shot that hits counts as seeing who fired it, for that turn (the user,
# 2026-12-23): on squares the land known says nothing of.
HIDDEN = [
    ((38, 59), (40, 59), True),  # discovery seed 35: the party rested on under a pirate behind the forest, and four died
    ((24, 54), (22, 52), False),  # no square to fight it from: it is no reason to go anywhere
]


def fires(play, them):
    """``them``, who stays put, fires at every turn of the monsters."""
    monsters(play, them)
    screen, name = play.screen, them[0]
    screen.random_encounters_enabled = False

    def turn():
        screen.struck_from = None
        for c in screen.creatures:
            screen._lw_monster_shoot({**c, "tile_name": name})

    screen._update_creatures = turn


@pytest.mark.parametrize("stand, pirate, reached", HIDDEN)
def test_a_shot_that_hits_shows_who_fired_it(play, assets, monkeypatch, stand, pirate, reached):
    monkeypatch.setattr("py_exodus.screens.overworld.random.randint", lambda low, high: low)
    chart = Chart.blank(assets)
    at(play, *stand)
    fires(play, ("pirate", *pirate))
    sight = look(play.sm)
    chart.note(sight)
    assert pirate not in sight.seen and not sight.figures and not in_reach(sight, stand, chart)
    play.screen._update_creatures()
    sight = look(play.sm)
    assert [(f.name, f.x, f.y, f.hostile) for f in sight.figures] == [("pirate", *pirate, True)]
    assert in_reach(sight, stand, chart)  # no turn is passed there
    assert ("shooter" in view_at(sight, play.party, chart).signals) == reached
    order = Order("engage", "shooter", None)
    walk = engaging(order, sight, chart)
    assert isinstance(walk, Walk) if reached else walk == Done()
    play.screen._update_creatures = lambda: None
    play.screen.struck_from = None  # the next turn has no shot: it still goes where the shot came from
    assert isinstance(engaging(order, look(play.sm), chart), Walk) == reached


def test_a_shot_that_misses_shows_nobody(play, monkeypatch):
    at(play, 38, 59)
    fires(play, ("pirate", 42, 59))
    play.screen._update_creatures()
    assert look(play.sm).figures == ()


@pytest.mark.parametrize("stand, pirate", [
    ((38, 59), (40, 59)),
    ((31, 57), (31, 59)),  # it went to and fro between two squares, each hit from other water, till all were dead
    ((42, 5), (42, 3)),
])
@pytest.mark.parametrize("hp", (80, 330))
def test_no_pacing_under_a_pirate_the_party_cannot_see(play, assets, monkeypatch, stand, pirate, hp):
    """The user, 2026-12-23: "we don't want to get in a loop engaging
    something that is behind a mountain". Near death it engages nobody: hit
    where it rests it steps out of reach, not beside the pirate, and the map
    has learnt the water the shot came from. Fit, it engages it once or twice, or
    goes on. The monsters' turns are the game's own."""
    monkeypatch.setattr("py_exodus.screens.overworld.OverworldScreen._spawn_wandering_creature", lambda self: None)
    at(play, *stand)
    monsters(play, ("pirate", *pirate))
    for m in play.party.members:
        m.character.max_hp = 350
        m.hp, m.mp, m.gold, m.food = hp, 0, 0, 140
    player, screen, hits, ways = Player.new(assets, discovery=True), play.screen, 0, [""]
    while play.party.moves < 100 and len(ways) < 2500:
        turn = play.party.moves
        player.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen:
            break  # a fight: it was got at
        ways.append(player.planner.errands[-1].way if player.planner.errands else "")
        hits += play.party.moves != turn and screen.struck_from is not None
    begun = sum(now == "engage" != was for was, now in zip(ways, ways[1:]))
    assert hits <= 3 and begun <= 2 and any(m.hp > 0 for m in play.party.members)


def test_no_step_out_of_a_shot_onto_the_square_beside_the_shooter(play, full):
    """No shot flies there: the shooter steps onto the party, and it is a fight."""
    at(play, 38, 34)
    monsters(play, ("dragon", 38, 32))
    walk = jobs.JOBS["step_out"](Order("step_out", "out_of_reach", None), look(play.sm), full)
    assert isinstance(walk, Walk) and all(max(abs(x - 38), abs(y - 32)) > 1 for x, y in walk.goals)


def test_the_heal_before_a_cure_goes_to_the_poisoned_alone(play, full):
    """The worst off is not poisoned: the magic in hand is for who would not live to the cure."""
    for i, hp in enumerate((100, 20, 100, 100)):
        member(play, i).character.max_hp = 150
        member(play, i).hp = hp
    struck(play, Status.GOOD, Status.GOOD, Status.GOOD, Status.POISONED)
    member(play, 3).hp = 30
    magic_of(play, CLERIC, Spell.SANCTU.cost)
    turn = jobs.JOBS["cast"](Order("cast", "lasting", None, 80), look(play.sm), full)
    assert isinstance(turn, Do) and ("cast:target", "4") in turn.answers


# --- near death under fire (the user, 2026-12-24) -----------------------------


@pytest.mark.parametrize("stand, them, reachable", [
    ((38, 34), ("dragon", 38, 31), True),  # though one step aside is out of its reach
    ((38, 34), ("dragon", 40, 32), True),
    ((56, 60), ("pirate", 53, 60), True),  # by the coast
    ((56, 60), ("pirate", 53, 63), False),  # out at sea
    ((56, 60), ("pirate", 56, 63), False),
])  # fmt: skip
def test_near_death_under_fire_it_fights_the_shooter_it_can_reach_or_gets_out_of_its_reach(play, full, stand, them, reachable):
    at(play, *stand)
    monsters(play, them)
    sight = look(play.sm)
    turn = jobs.JOBS["end_shooting"](Order("end_shooting", "under_fire", None), sight, full)
    assert isinstance(turn, Walk) and turn.goals and (turn.trip == "shooter") == reachable
    assert reachable or not any(in_reach(sight, g, full) for g in turn.goals)


BRITAIN, CASTLE = (46, 19), (45, 18)  # where each is entered


@pytest.mark.parametrize("stand, them, goes_in", [
    ((46, 21), ("pirate", 46, 18), True),  # Britain's gate is two steps off, the pirate a square further
    ((46, 19), ("dragon", 46, 22), True),  # on the gate: in
    ((46, 21), ("dragon", 46, 23), True),  # as near as the town: the town
    ((46, 22), ("dragon", 46, 24), False),  # a square nearer than the town
    ((38, 34), ("dragon", 38, 31), False),
])  # fmt: skip
def test_near_death_under_fire_it_goes_into_a_town_that_is_nearer_than_the_shooter(play, full, stand, them, goes_in):
    at(play, *stand)
    monsters(play, them)
    order = Order("end_shooting", "under_fire", None, towns=frozenset({BRITAIN, CASTLE}))
    turn = jobs.JOBS["end_shooting"](order, look(play.sm), full)
    if stand == BRITAIN:
        assert turn == Do("e", trial="enter")
    else:
        assert isinstance(turn, Walk) and (set(turn.goals) == order.towns) == goes_in and (turn.trip == "shooter") != goes_in


@pytest.mark.parametrize("stand, them, goes_in", [
    (BRITAIN, ("pirate", 46, 16), True),  # on the gate: in (discovery seed 964 stepped off it and back, four volleys)
    ((46, 20), ("pirate", 46, 17), True),  # the gate is a step off, as the nearest square out of reach is at best
    ((56, 60), ("pirate", 56, 63), False),  # out of reach is nearer
])  # fmt: skip
def test_near_death_under_fire_from_a_shooter_it_cant_get_at_a_town_as_near_as_out_of_reach_is_gone_into(play, full, stand, them, goes_in):
    at(play, *stand)
    monsters(play, them)
    sight = look(play.sm)
    assert in_reach(sight, stand, full) and to_a_shooter(sight, full, frozenset()) is None
    order = Order("end_shooting", "under_fire", None, towns=frozenset({BRITAIN, CASTLE}))
    turn = jobs.JOBS["end_shooting"](order, sight, full)
    if stand == BRITAIN:
        assert turn == Do("e", trial="enter")
    else:
        assert isinstance(turn, Walk) and (set(turn.goals) == order.towns) == goes_in


def test_near_death_under_fire_with_no_way_to_a_square_out_of_reach_it_goes_to_the_town(play, full, monkeypatch):
    """Such a square is picked by sight: there may be no way to it, as across water."""
    from py_exodus.hands import field_jobs

    at(play, 56, 60)
    monsters(play, ("pirate", 56, 63))
    order, sight, way = Order("end_shooting", "under_fire", None, towns=frozenset({BRITAIN, CASTLE})), look(play.sm), field_jobs._way
    monkeypatch.setattr(field_jobs, "_way", lambda walk, *a: way(walk, *a) if set(walk.goals) == order.towns else None)
    turn = jobs.JOBS["end_shooting"](order, sight, full)
    assert isinstance(turn, Walk) and set(turn.goals) == order.towns


@pytest.mark.parametrize("seed", range(4))
def test_with_a_monster_on_one_side_and_a_town_on_the_other_it_gets_into_the_town(play, full, seed):
    """The monster only steps after the party, and can't go in (the user, 2026-12-24)."""
    at(play, 45, 19)
    monsters(play, ("orc", 44, 19), ("dragon", 42, 19))
    for m in play.party.members:
        m.character.max_hp, m.hp = 2000, 400
    random.seed(seed)
    order, screen = Order("end_shooting", "under_fire", None), play.screen
    hands = Hands(full, everything())
    hands.give(order)
    for _ in range(2000):
        answer = hands.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or isinstance(answer, (Done, Failed)):
            break
    assert look(play.sm).place == "town" and look(play.sm).map_id == 3, answer


@pytest.mark.parametrize("seed", range(4))
def test_with_the_monster_alongside_it_is_fought_at_the_towns_gate(play, full, seed):
    """After the step it is diagonal to the party, and so attacks: the party
    stands at the gate then."""
    at(play, 46, 20)
    monsters(play, ("orc", 47, 20), ("dragon", 49, 20))
    for m in play.party.members:
        m.character.max_hp, m.hp = 2000, 400
    random.seed(seed)
    hands, screen = Hands(full, everything()), play.screen
    hands.give(Order("end_shooting", "under_fire", None))
    for _ in range(2000):
        answer = hands.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or isinstance(answer, (Done, Failed)):
            break
    assert look(play.sm).place == "fight" and (play.party.x, play.party.y) == BRITAIN, answer


def test_out_of_the_fire_on_the_way_to_the_town_it_goes_on_in(play, full):
    """Discovery seed 918: a step towards the town was out of the shooter's
    reach, so the errand was over, and the next one went back into it, 16 times."""
    at(play, 46, 21)
    monsters(play, ("pirate", 46, 18))
    order = Order("end_shooting", "hp", None, towns=frozenset({BRITAIN, CASTLE}))
    job = jobs.JOBS["end_shooting"]
    assert set(job(order, look(play.sm), full).goals) == order.towns
    at(play, 45, 21)
    sight = look(play.sm)
    assert not shot_in_sight(sight, full)
    assert set(job(order, sight, full).goals) == order.towns  # on to the town
    assert job(Order("end_shooting", "hp", None, towns=order.towns), sight, full) == Done()  # it had not chosen it
    at(play, *BRITAIN)
    monsters(play)
    assert job(order, look(play.sm), full) == Do("e", trial="enter")


def _flees_into_britain(play, assets, **party) -> list[tuple]:
    """A party near death at Britain's gate, a dragon in sight of it: the
    turn, the HP and the food at each look the player has in the town."""
    at(play, *BRITAIN)
    monsters(play, ("dragon", 46, 22))
    for m in play.party.members:
        m.character.max_hp = 350
        m.hp, m.mp, m.gold, m.food = 80, 0, 0, 140
        for name, value in party.items():
            setattr(m, name, value)
    player, seen = Player.new(assets), []
    for _ in range(60_000):
        player.step(play.sm)
        play.sm.update(1 / 60)
        sight = look(play.sm)
        seen.append((sight.place, sight.turn, [m.hp for m in sight.members], [m.food for m in sight.members]))
        if any(s[0] == "town" for s in seen) and sight.place != "town":
            break
    return [s for s in seen if s[0] == "town"]


def test_in_the_town_it_flees_into_it_rests_until_nobody_is_near_death(play, assets):
    """Going in and resting are one errand (the user, 2026-12-24)."""
    inside = _flees_into_britain(play, assets)
    assert inside and min(inside[0][2]) < 350 / 4 <= min(inside[-1][2])


def test_a_party_without_the_food_for_the_rest_does_not_flee_into_the_town(play, assets):
    """It went in, broke the rest off at the starving line, came out for a
    grocer into the same fire and went in again (1126, 17 times, to its death)."""
    at(play, *BRITAIN)
    monsters(play, ("dragon", 46, 22))
    for m in play.party.members:
        m.character.max_hp = 350
        m.hp, m.mp, m.gold, m.food = 80, 0, 0, load().starving + 1
    player = Player.new(assets)
    player.step(play.sm)
    assert player.planner.errands and player.planner.errands[-1].way != "end_shooting"


def test_in_the_town_it_casts_the_heals_it_has_the_magic_for(play, full):
    """The magic a rest gives back heals sooner than the rest."""
    castle(play)
    magic_of(play, CLERIC, 20, pool=20)
    for m in play.party.members:
        m.max_hp, m.hp = 350, 300
    member(play, THIEF).hp = 30
    percent = load().near_death
    end, keys = run(play, ordered(full, Order("end_shooting", "hp", None, percent, starving=load().starving)))
    assert end == Done() and casts(keys[:4]) == ["2c4"] and 100 * member(play, THIEF).hp >= percent * 350


def test_the_hands_give_an_order_the_towns_the_book_has(play, full):
    """Never the Castle of Death, nor Dawn's forest: they are no shelter."""
    at(play, 46, 21)
    hands, order = Hands(full, everything()), Order("engage", "shooter", None)
    hands.give(order)
    hands.step(play.sm)
    assert {BRITAIN, CASTLE} <= order.towns and not {(10, 53), (37, 53)} & order.towns
    assert "towns" not in order.to_dict()


def test_with_no_shooter_that_can_hit_it_there_is_no_shooting_to_end(play, full):
    at(play, 38, 34)
    monsters(play, ("orc", 38, 32))
    sight = look(play.sm)
    assert "under_fire" not in view_at(sight, play.party, full).signals
    assert jobs.JOBS["end_shooting"](Order("end_shooting", "under_fire", None), sight, full) == Done()


@pytest.mark.parametrize("stand, them", [
    ((38, 34), ("dragon", 38, 31)),
    ((38, 34), ("dragon", 40, 32)),
    ((56, 60), ("pirate", 53, 60)),
    ((56, 60), ("pirate", 53, 63)),
    ((42, 5), ("pirate", 42, 3)),
])  # fmt: skip
def test_it_does_not_go_to_and_fro_under_fire(play, assets, monkeypatch, stand, them):
    """The choice is made afresh as the shooter moves, and nothing holds it:
    so the party must not turn from the one way to the other and back."""
    monkeypatch.setattr("py_exodus.screens.overworld.OverworldScreen._spawn_wandering_creature", lambda self: None)
    at(play, *stand)
    monsters(play, them)
    for m in play.party.members:
        m.character.max_hp = 350
        m.hp, m.mp, m.gold, m.food = 80, 0, 0, 140
    player, screen, picks = Player.new(assets, discovery=True), play.screen, []
    job = jobs.JOBS["end_shooting"]

    def spy(order, sight, chart):
        turn = job(order, sight, chart)
        if turn != Done() and (not picks or picks[-1][0] != sight.turn):
            picks.append((sight.turn, "fight" if isinstance(turn, Do) or getattr(turn, "trip", "") == "shooter" else "out"))
        return turn

    monkeypatch.setitem(jobs.JOBS, "end_shooting", spy)
    for _ in range(2500):
        player.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or play.party.moves >= 100:
            break
    ways = [way for _, way in picks]
    turned = sum(a != b for a, b in zip(ways, ways[1:]))
    assert picks and turned <= 1, picks


@pytest.mark.parametrize("seed", range(3))
def test_whoever_stands_between_it_and_the_shooter_is_fought_not_gone_round(play, full, seed):
    """Two chests hold the monsters off: they step along with the party, up
    and down, for as long as it looks for a way round the wizard."""
    at(play, 21, 39)
    monsters(play, ("wizard", 19, 39), ("dragon", 18, 39))
    chests(play, (20, 38), (20, 39))
    for m in play.party.members:
        m.character.max_hp = m.hp = 2000
    random.seed(seed)
    hands, screen, start = Hands(full), play.screen, play.party.moves
    hands.give(Order("engage", "shooter", None))
    for _ in range(2000):
        answer = hands.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or isinstance(answer, (Done, Failed)):
            break
    assert play.screen is not screen and play.party.moves - start <= 3, answer


@pytest.mark.parametrize("seed", range(4))
def test_it_changes_ships_to_get_at_a_pirate_and_does_not_think_better_of_it(play, full, seed):
    """Walkthrough seed 742 (2026-12-24): an empty ship lay between the
    party's and the pirate. Off its own on the way to the other, the party saw no way
    to him, and went aboard again for its errand, till he had shot it dead."""
    at(play, 55, 41)
    monsters(play, ("pirate", 57, 41))
    play.party.dynamic_objects = [{"tile": "frigate", "x": 56, "y": 41}]
    play.party.transport = Transport.SHIP
    for m in play.party.members:
        m.character.max_hp = m.hp = 2000
    random.seed(seed)
    hands, screen = Hands(full), play.screen
    hands.give(Order("engage", "shooter", None))
    keys = []
    for _ in range(2000):
        answer = hands.step(play.sm)
        if isinstance(answer, Press):
            keys.append(answer.key)
        play.sm.update(1 / 60)
        if play.screen is not screen or isinstance(answer, (Done, Failed)):
            break
    assert play.screen is not screen, (answer, keys)


# Walkthrough seeds 3411 and 3448 (2026-12-28): the party on foot, the pirate, the ships in sight.
ASHORE = [((55, 26), (59, 26), [(57, 27), (54, 26), (53, 25)]), ((56, 42), (59, 42), [(58, 42)])]


@pytest.mark.parametrize("stand, pirate, ships", ASHORE)
def test_ashore_a_pirate_it_can_get_at_with_a_ship_in_sight_is_gone_for(play, full, stand, pirate, ships):
    """The walk to the pirate left the ship for another one, and a step ashore
    he could not be got at any more: to and fro, a thousand turns long."""
    at(play, *stand)
    monsters(play, ("pirate", *pirate))
    assert "shooter" not in view_at(look(play.sm), play.party, full).signals
    play.party.dynamic_objects = [{"tile": "frigate", "x": x, "y": y} for x, y in ships]
    sight = look(play.sm)
    assert "shooter" in view_at(sight, play.party, full).signals
    walk = engaging(Order("engage", "shooter", None), sight, full)
    assert walk.ships == frozenset(ships)
    for m in play.party.members:
        m.character.max_hp = m.hp = 2000
    hands, screen = Hands(full), play.screen
    hands.give(Order("engage", "shooter", None))
    for _ in range(2000):
        answer = hands.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or isinstance(answer, (Done, Failed)):
            break
    assert play.screen is not screen, answer


@pytest.mark.parametrize("stand, pirate, ships", ASHORE)
def test_a_hunt_counts_the_shots_of_a_way_aboard(play, full, stand, pirate, ships):
    """Going aboard is a turn where the party stands, and no square of its
    own (discovery seed 5111, 2026-12-28: the game broke down)."""
    at(play, *stand)
    monsters(play, ("pirate", *pirate))
    play.party.dynamic_objects = [{"tile": "frigate", "x": x, "y": y} for x, y in ships]
    walk = hunting(hunt(), look(play.sm), full)
    assert (walk.trip, walk.prey, walk.ships) == ("prey", {pirate}, frozenset(ships))


def test_the_walk_to_a_shooter_boards_only_the_ships_it_was_judged_by(play, full):
    """One the party knows of, far off, is no way to the pirate in sight."""
    at(play, 56, 42)
    monsters(play, ("pirate", 59, 42))
    book = everything()
    book.note_ships(SOSARIA, (), {(20, 20)})
    assert "shooter" not in view_at(look(play.sm), play.party, full, book=book).signals

# --- near death out of a shooter's reach: it does not walk into it (the user, 2026-12-24) ---


def weak(play, hp=80, food=140):
    for m in play.party.members:
        m.character.max_hp = 350
        m.hp, m.mp, m.gold, m.food = hp, 0, 500, food


@pytest.mark.parametrize("trouble, closes", [
    ("near death", True), ("hurt", False), ("poisoned", False), ("starving", False), ("in reach", False),
    ("fed for the rest", True), ("short for the rest", False),
])  # fmt: skip
def test_what_a_shooter_can_hit_is_closed_to_who_had_better_rest_first(play, assets, full, trouble, closes):
    """Not to a party that is well enough to engage; nor to one that can't
    rest, as it is poisoned or starves; nor to one that stands in it. The
    food is what this rest eats and the starving line (1133 had 75 each for
    a rest that eats four, and walked back in for a chest)."""
    at(play, 38, 35 - (trouble == "in reach"))
    monsters(play, ("dragon", 38, 30 + (trouble == "in reach")))
    food = {"starving": 0, "fed for the rest": 40, "short for the rest": 26}.get(trouble, 140)
    weak(play, hp=200 if trouble == "hurt" else 80, food=food)
    if trouble == "short for the rest":
        for m in play.party.members:
            m.hp = 20  # 68 short of the line: 680 turns, 68 rations
    if trouble == "poisoned":
        struck(play, Status.POISONED)
    sight, player = look(play.sm), Player.new(assets)
    player._view(play.sm, sight)
    reach = aimed_at(sight, full)
    assert reach and ((sight.x, sight.y) in reach) == (trouble == "in reach")
    assert player.hands.closed == player.trips.closed == (reach if closes else frozenset())


def test_aboard_a_shooter_out_of_reach_is_searched_for_once(play, full, monkeypatch):
    at(play, *next((x, y) for x in range(64) for y in range(64) if full.tile(SOSARIA, x, y) == "water"))
    play.party.transport = Transport.SHIP
    sight, tried = look(play.sm), []
    monkeypatch.setattr("py_exodus.hands.field_jobs._way", lambda walk, *a: tried.append(walk.trip))
    assert to_a_shooter(sight, full, frozenset(), frozenset({(38, 30)})) is None
    assert tried == ["shooter"]


def test_a_walk_goes_round_what_is_closed_or_not_at_all(play, full):
    """Through it, were it only a cost: there is no other way to a square in it."""
    at(play, 38, 35)
    monsters(play, ("dragon", 38, 30))
    sight = look(play.sm)
    reach = aimed_at(sight, full)
    inside = min(reach, key=lambda s: (abs(s[0] - 38) + abs(s[1] - 35), s))
    for closed in (frozenset(), reach):
        go = Go([inside], SOSARIA)
        go.closed = closed
        assert (go.step(sight, full) == Failed("no way")) == bool(closed)
    beyond = [s for s in sight.seen if s not in reach and s[1] < 34 and full.open_to(SOSARIA, *s, Transport.FOOT)]
    ways = 0
    for goal in beyond:
        go = Go([goal], SOSARIA)
        go.closed = reach
        if go.step(sight, full) != Failed("no way"):
            ways += 1
            assert reach.isdisjoint(go._route)
    assert ways


def test_one_who_walks_when_a_shooter_comes_in_sight_turns_off_before_its_reach(play, full):
    """The way it is on is taken anew, though every square of it is open."""
    at(play, 38, 35)
    go = Go([(38, 31)], SOSARIA)
    clear = look(play.sm)
    go.step(clear, full)
    monsters(play, ("dragon", 38, 30))
    sight = look(play.sm)
    go.closed = aimed_at(sight, full)
    assert not go.closed.isdisjoint(go._route)
    go.step(sight, full)
    assert go.closed.isdisjoint(go._route) or go.step(sight, full) == Failed("no way")


@pytest.mark.parametrize("seed", range(2))
@pytest.mark.parametrize("stand, them", [((35, 20), (38, 18)), ((40, 15), (42, 18)), ((23, 13), (25, 16)), ((29, 13), (31, 16))])
def test_near_death_no_step_goes_into_a_shooters_reach(play, assets, full, monkeypatch, stand, them, seed):
    """On its way to a healer, with a dragon in between that comes at it.
    It goes round, or waits for him where it stands. Only one that is in reach
    already may step within it, to end the shooting."""
    monkeypatch.setattr("py_exodus.screens.overworld.OverworldScreen._spawn_wandering_creature", lambda self: None)
    at(play, *stand)
    monsters(play, ("dragon", *them))
    weak(play)
    for m in play.party.members:
        m.character.max_hp, m.hp, m.gold = 2000, 480, 2500
    random.seed(seed)
    player, screen, steps = Player.new(assets), play.screen, 0
    for _ in range(2000):
        sight = look(play.sm)
        answer = player.step(play.sm)
        play.sm.update(1 / 60)
        if play.screen is not screen or play.party.moves >= 60:
            break
        if isinstance(answer, Press) and answer.key in KEYS.values() and not in_reach(sight, (sight.x, sight.y), full):
            dx, dy = next(way for way, key in KEYS.items() if key == answer.key)
            steps += 1
            assert (sight.x + dx, sight.y + dy) not in aimed_at(sight, full), (sight.turn, sight.x, sight.y, answer.key)
    assert steps
