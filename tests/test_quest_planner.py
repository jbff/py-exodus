"""The planner: one rule that chooses what the party does (design, 4.5-4.8)."""
import json
import math
import random
from dataclasses import replace
from itertools import product
from types import SimpleNamespace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.autoplay import batch, discovery, services
from py_exodus.constants import MARK_LEVEL, SOSARIA, TOP_LEVEL, Spell
from py_exodus.entities import risk
from py_exodus.entities.character import max_hp_at
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, HEAL_EVERY
from py_exodus.entities.upkeep import (
    LINE_SELLERS,
    CURE, HEAL, RAISE, RECALL, bill, chest_gold_hand, guild_lots, healer_prices, piece_prices, rations_eaten, rations_to_buy,
)
from py_exodus.hands.shops import hurt
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import DIG_SITES, Book
from py_exodus.quest.clues import FACTS
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import ASIDE_GOLD, ASIDE_TIMES, BUDGET_LEAST, Errand, Planner
from py_exodus.quest.tree import Ask, Need, Tree, Way
from py_exodus.quest.view import CARDS, MARKS, SIGNALS, Spot, Test, kept, measure, rest_turns, shortfall, unmet
from py_exodus.special_commands import BRIBE
from py_exodus.world.grounds import circuits
from py_exodus.world.shots import SURFACE_HITS
from tests.quest_helpers import (
    AMBROSIA_GOLD, ARMS, BRITAIN_GATE, BRITISH_GATE, DEPTHS_LEVEL, DEPTHS_TORCHES, FED, KEYS, STARVING, TORCHES, YEW_GATE,
    capturing, discovery_book, eaten, everyone, gate, nearest_ground, outcome, play, view,
)

#: PERINIAN has rods of Kings on its first level; FIRE a rod of Fire, and a
#: healing fountain on its second level.
YEW, DEVIL, AMBROSIA, PERINIAN, FIRE = (MAP_NAME_TO_ID[name] for name in ("YEW", "DEVIL", "AMBROSIA", "PERINIAN", "FIRE"))


@pytest.fixture(scope="module")
def t():
    return tree.load()


@pytest.fixture(scope="module")
def c():
    return costs.load()


@pytest.fixture(scope="module")
def full():
    return fill.everything()


@pytest.fixture
def p(t, c):
    return Planner(t, c)


SPARE = frozenset({"weapons"})
#: The levels at which the tree's gates change: the Mark of Kings', the
#: depths', the top.
GATES = (MARK_LEVEL, tree.load().depths_level, TOP_LEVEL)
PRICE, PIECE = healer_prices(), piece_prices()
FEE = PRICE[HEAL]  # the healer's, for one member
RAISING = PRICE[RAISE]


def ways(p):
    return [e.way for e in p.errands]


def grown(level=DEPTHS_LEVEL, marks=("kings",), **kw):
    """A geared party at ``level`` with the marks named and a full pack."""
    kw = {"gold": 0, "torches": DEPTHS_TORCHES, "keys": KEYS, **kw}
    return everyone(view(levels=(level,) * 4, **kw), armed=True, armoured=True, marks=frozenset(marks))


def seafarer(**kw):
    """Wants only Ambrosia next: the stats."""
    v = grown(level=12, marks=MARKS, ship=True, **kw)
    return everyone(v, max_hp=1200, hp=1200, exotics=ARMS, stats_short=10)


def short_of_a_ship():
    """Wants only the stats next, over the sea."""
    return everyone(grown(marks=MARKS), max_hp=1200, hp=1200, stats_short=10)


def poisoned(v):
    return replace(v, members=(replace(v.members[0], poisoned=True), *v.members[1:]))


def far_from_the_healer(hp, mp, gold):
    """Poisoned, a walk from a healer; the third can cast the small heal."""
    v = view(gold=gold, at=Spot(0, 46, 19), mp=(0, 0, mp, 0), max_mp=(0, 0, 25, 0))
    v = everyone(v, armed=True, armoured=True)
    sick = replace(v.members[2], hp=hp, poisoned=True, can_heal=True)
    return replace(v, members=(*v.members[:2], sick, v.members[3]))


@pytest.mark.parametrize("hp, mp, gold, first", [
    (14, 25, 395, ("heal_to_last", "poisoned")),  # seed 28, turn 5,527: dead 51 turns on, with the magic for two heals
    (60, 25, 0, ("heal_to_last", "poisoned")),  # and before the gold for the cure is earned
    (14, 25, 0, ("cast_heal", "dying")),  # nobody hunts near death for the gold: as before
    (14, 9, 395, ("pay_cure", "poisoned")),  # no magic for it: straight to the cure, and no rest while poisoned
    (150, 25, 395, ("pay_cure", "poisoned")),  # lives to get there
])
def test_who_would_not_live_to_the_cure_is_healed_first(p, full, hp, mp, gold, first):
    """The user, 2026-12-23: heal first so nobody dies on the way to a cure."""
    e = p.now(far_from_the_healer(hp, mp, gold), full)
    assert (e.way, e.emergency) == first, ways(p)


def test_only_the_poisoned_are_healed_for_the_way_to_the_cure(p, full):
    v = far_from_the_healer(150, 25, 395)
    v = replace(v, members=(replace(v.members[0], hp=20), *v.members[1:]))
    assert p.now(v, full).way == "pay_cure"


# --- which need, and which way ------------------------------------------------


def test_a_bare_party_buys_gear_then_hunts(p, full):
    v = view(gold=600)
    for way, need, left in (("buy_weapons", "armed", 580), ("buy_armour", "armoured", 280)):
        e = p.now(v, full)
        assert (e.way, e.need, e.out) == (way, need, True)
        v = outcome(e, v, p.tree, p.costs)
        p.over("done", v, full, 100)
        assert v.gold == left
    e = p.now(v, full)
    assert (e.way, e.need) == ("hunt", "level_earned")
    assert [(x.way, x.need) for x in p.errands[:-1]] == [("see_lord_british", "level")]


def test_the_tree_picks_the_need_not_the_cost(p, full):
    """A dig a few steps away, with a ship, is no reason to dig before the
    party is armed."""
    v = view(gold=600, ship=True, at=Spot(0, 33, 4))
    v, taken = play(p, v, full, 8)
    assert taken == ["buy_weapons", "buy_armour", "dig_weapon", "dig_armour"] + ["hunt", "rise_early"] * 2


@pytest.mark.parametrize("level, marks", ((1, ()), (MARK_LEVEL, ()), (DEPTHS_LEVEL, ("kings",))))
def test_it_digs_as_soon_as_it_has_a_ship_and_looks_for_none(p, full, level, marks):
    """The user, 2026-12-21. With a ship both digs come before the levels
    and every Mark; with none it goes on as if there were none to do. A ship
    a hunt brings is noticed when the hunt is over."""
    v = grown(level, marks=marks)
    _, taken = play(p, replace(v, ship=True), full, 2)
    assert taken == ["dig_weapon", "dig_armour"]
    p.errands.clear()
    _, had = play(p, everyone(v, exotics=ARMS), full, 4)  # as with nothing to dig for
    p.errands.clear()
    _, without = play(p, v, full, 4)
    assert without == had and "ship" not in {e.need for e in p.errands}
    p.errands.clear()
    while (e := p.now(v, full)).way != "hunt":
        v = outcome(e, v, p.tree, p.costs)
        p.over("done", v, full, 100)
    v = replace(v, ship=True)
    assert p.now(v, full) is e  # what is out is finished
    p.over("done", v, full, 100)
    assert (p.now(v, full).way, len(p.errands)) == ("dig_weapon", 1)


def test_the_last_mark_takes_no_ship(p, full):
    """A moongate leads to the Snake's island. Where whoever walks knows no
    way there, it goes on to the next need."""
    v = grown(marks=("kings", "fire", "force"))
    p.now(v, full)
    assert p.errands[0].way == "touch_snake" and "ship" not in {e.need for e in p.errands}
    p.errands.clear()
    p.now(replace(v, trips=lambda way, spot: math.inf if way == "touch_snake" else 0), full)
    assert "touch_snake" not in ways(p)


def test_a_way_over_by_gate_is_as_long_as_it_takes(p, full):
    """In the place of the distance and the charge for the sea."""
    v, rod = grown(marks=("kings", "fire", "force")), full.spots("rod:snake")[0]
    p._look(replace(v, over=lambda spot, kind: 77, below=lambda spot: 148), full)
    assert p._travel(rod) == 77 + 148
    p._look(replace(v, below=lambda spot: 148), full)
    assert p._travel(rod) == p.costs.travel(v.at, rod, 148) != 77 + 148


def test_ambrosias_ship_is_hunted_for(p, full):
    """The whirlpool takes a ship: the party hunts, at the price of as
    many hunts as a ship takes, and goes when it has one, by way of the digs."""
    v = short_of_a_ship()
    e = p.now(v, full)
    assert (e.way, e.need, p.errands[0].way) == ("hunt", "ship", "ambrosia_stats")
    plan = p._choose(Ask("ship"), frozenset(), 0, None)
    a_thousand = p.costs.outcome("hunt", DEPTHS_LEVEL)["ship"]
    assert plan.cost == math.ceil(1000 / a_thousand) * p._steps(p.tree.ways["hunt"], plan.spot)
    v = replace(v, ship=True)
    p.over("done", v, full, 100)
    v, taken = play(p, v, full, 2)
    p.now(v, full)
    assert taken == ["dig_weapon", "dig_armour"] and p.errands[0].way == "ambrosia_stats"


def test_with_all_else_done_it_hunts_on_till_there_is_a_ship_to_dig_with(p, full):
    v = replace(grown(TOP_LEVEL, marks=MARKS, hp=(150,) * 4), cards=frozenset(CARDS))
    assert play(p, v, full, 5, after=lambda v: everyone(v, ready_to_rise=False))[1] == ["hunt"] * 5
    p.errands.clear()
    assert p.now(replace(v, ship=True), full).way == "dig_weapon"


#: Eight west and thirty-five south of Lord British's castle, as the jester says.
DAWN_SPOT = Spot(0, *gate("DAWN"))


def test_a_ship_without_the_clues_is_a_reason_to_ask(p, full):
    """Discovery: no dig until the party has heard where and how."""
    book = Book.from_dict(full.to_dict())
    book.facts -= {"dig"}
    book.add("untalked", full.spots("town")[1])
    p.now(grown(ship=True), book)
    assert (p.errands[0].way, p.errands[1].need) == ("dig_weapon", "learn")
    p.errands.clear()
    p.now(grown(), book)
    assert p.errands[0].way == "touch_fire"  # and with no ship it does not even ask


def test_a_dig_site_not_passed_by_leaves_the_other_open(p, full):
    """A dig that failed is set aside; the party goes to the other isle."""
    v = grown(ship=True)
    assert p.now(v, full).way == "dig_weapon"
    p.over("failed", v, full, 10)
    assert p.now(v, full).way == "dig_armour"


def test_a_near_fountain_beats_the_healer(p, t, c):
    def choice(*fountains):
        book = Book()
        for fact in FACTS:
            book.learn(fact)
        book.add("town", Spot(0, *YEW_GATE))
        book.add("healer", Spot(YEW, 48, 10))
        book.add("rod:fire", Spot(FIRE, 5, 14, 7))
        for s in fountains:
            book.add("fountain:heal", s)
        q = Planner(t, c)
        e = q.now(hurt, book)
        assert ways(q) == ["touch_fire", e.way]
        return e

    hurt = grown(marks=("kings", "force", "snake"), hp=(90,) * 4, gold=1000, at=Spot(FIRE, 13, 5, 1))
    hurt = replace(everyone(hurt, exotics=ARMS), cards=frozenset(CARDS))
    near, far = Spot(FIRE, 8, 10, 1), Spot(FIRE, 1, 1, 5)
    assert (choice(near).way, choice(near).spot) == ("fountain", near)  # 10 steps
    assert choice().way in ("rest", "rest_heal", "pay_heal")  # none known
    assert c.travel(hurt.at, far) > t.fountain_near  # 96 steps
    assert choice(far).way in ("rest", "rest_heal", "pay_heal")
    assert choice(far, near).spot == near


def test_the_planner_never_goes_to_dawn_to_shop(full):
    """Dawn is a town only at dawn: its shops are in no walkthrough's book."""
    for kind in ("grocer", "healer", "guild", "weapons", "armour", "pub", "oracle"):
        assert full.spots(kind) and discovery.DAWN_MAP not in {s.map_id for s in full.spots(kind)}, kind


def test_a_starving_party_at_dawns_gate_goes_elsewhere_for_food(p, full):
    e = p.now(view(food=(10,) * 4, gold=1000, at=Spot(0, 37, 53)), full)
    assert (e.way, e.emergency) == ("grocer", "starving")
    assert e.spot.map_id in set(services.GROCERS) - {discovery.DAWN_MAP}


# --- someone has died ---------------------------------------------------------


def test_no_gold_for_the_dead_means_a_hunt_by_the_healer(p, full):
    v = view(dead=(0,), gold=120)
    e = p.now(v, full)
    assert e.way == "hunt" and p.errands[-2].spot.map_id in services.HEALERS
    assert p.errands[-2].reserved == RAISING
    assert e.spot == nearest_ground(p, full, p.errands[-2].spot)  # the hunting ground nearest that healer


def test_a_death_closes_dungeon_and_sea(p, t, full):
    closed = {w.id for w in t.ways.values() if Ask("alive") in w.pack}
    assert {"raid", "dig_weapon", "dig_armour", "touch_kings", "ambrosia_cards", "ambrosia_stats"} <= closed
    v = replace(grown(dead=(0,), ship=True), at=Spot(0, 56, 7))
    _, taken = play(p, v, full, 50, after=lambda v: replace(v, gold=0))
    assert len(taken) == 50 and set(taken) == {"hunt"}


def test_a_death_overseas_can_come_home(p):
    book = Book()
    book.add("town", Spot(0, 18, 31))
    book.add("town", Spot(0, *YEW_GATE))
    book.add("healer", Spot(YEW, 48, 10))
    e = p.now(view(dead=(1,), gold=RAISING, at=Spot(DEVIL, 42, 33)), book)
    assert (e.way, e.spot.map_id, e.out) == ("pay_raise", YEW, True)


# --- the door: one list, one total --------------------------------------------


def test_one_total_at_the_door(p, full):
    v = seafarer(gold=AMBROSIA_GOLD + 1500, keys=0)
    e = p.now(v, full)
    assert (ways(p), e.reserved) == (["ambrosia_stats", "buy_keys"], 400)
    v = outcome(e, v, p.tree, p.costs)
    p.over("done", v, full, 100)
    assert (v.gold, v.keys) == (AMBROSIA_GOLD + 1100, 8)
    e = p.now(v, full)
    assert (e.way, e.out, e.reserved) == ("ambrosia_stats", True, AMBROSIA_GOLD)


def test_the_total_is_what_is_carried_and_what_is_bought(p, full):
    """100 over the shrines' gold would do for them, not for the keys as well."""
    e = p.now(seafarer(gold=AMBROSIA_GOLD + 100, keys=0), full)
    assert (e.need, p.errands[-2].way, p.errands[-2].reserved) == ("gold", "ambrosia_stats", AMBROSIA_GOLD + 400)
    p.errands.clear()
    assert p.now(seafarer(gold=AMBROSIA_GOLD + 400, keys=0), full).way == "buy_keys"


def test_three_things_are_bought_one_after_another(t, c, full):
    """With the exact price in hand, down to the last coin; food last, as its
    counter takes the whole purse."""
    fire = t.ways["touch_fire"]
    t = replace(t, ways={**t.ways, "touch_fire": replace(fire, pack=(Ask("keys", KEYS), *fire.pack))})
    p = Planner(t, c)
    v = grown(marks=("kings", "force", "snake"), torches=0, keys=0, food=(87, 87, 87, 88), gold=DEPTHS_TORCHES * PIECE["torch"] + 51 + KEYS * PIECE["key"])
    # In the guild's town: what it eats on the way to a grocer depends on where it stands.
    v = replace(everyone(v, exotics=ARMS), cards=frozenset(CARDS), at=full.spots("guild")[0])
    extra = grocers_extra(p, v, full)  # the food it uses up till it has bought is paid for too
    v = replace(v, gold=v.gold + extra)
    short = play(Planner(t, c), replace(v, gold=v.gold - 1), full, 1)[1]
    assert short[0] in t.needs["gold"].ways  # one coin less, and gold comes first
    v, taken = play(p, v, full, 3)
    assert taken == ["buy_keys", "buy_torches", "grocer"] and v.gold == extra  # here nothing was eaten on the way
    assert p.now(v, full).way == "touch_fire" and p.errands[-1].out


def costing(c, **do):
    """The cost table with the steps of some outings changed."""
    return replace(c, do_={**c.do_, **{way: (steps,) * 4 for way, steps in do.items()}})


def test_a_waiting_errands_gold_is_not_spent_by_another(t, c, full):
    """The keys' 400 are in hand. The rest before the trip, made to want
    torches here, turns out dearer than it was: it may not have them."""
    fire, rest = t.ways["touch_fire"], t.ways["rest_heal"]
    more = {
        "touch_fire": replace(fire, pack=(*fire.pack, Ask("keys", KEYS))),
        "rest_heal": replace(rest, pack=(*rest.pack, Ask("torches", 40))),
        "pay_heal": replace(t.ways["pay_heal"], cost="ambrosia"),  # the dearer way
    }
    p = Planner(replace(t, ways={**t.ways, **more}), costing(c, town=1000, ambrosia=9000))
    v = replace(hurt_by_a_fountain(1), at=Spot(0, 49, 34), gold=460, keys=0)
    book = fill.everything()
    for s in book.spots("fountain:heal"):
        book.cross_off("fountain:heal", s)
    p.now(v, book)
    assert ways(p) == ["touch_fire", "rest_heal", "buy_torches"] and p.errands[0].reserved == 400
    v = replace(v, torches=20)
    p.over("done", v, book, 100)
    p.now(v, book)
    assert ways(p)[:2] == ["touch_fire", "rest_heal"] and p.errands[2].need == "gold"
    # An emergency may spend it.
    e = p.now(everyone(v, food=10), book)
    assert (e.way, e.out, e.emergency) == ("grocer", True, "starving")


# --- as many outings as it takes ----------------------------------------------


def test_much_gold_is_raided_for_and_a_little_hunted(p, full):
    """One raid, a short one, brings 288 at level 6 and one hunt 63."""
    v = everyone(seafarer(torches=TORCHES), level=6)
    e = p.now(v, full)
    assert (ways(p), e.amount) == (["ambrosia_stats", "raid_short"], AMBROSIA_GOLD)
    assert e.budget == max(200, 4 * (p.costs.travel(v.at, e.spot) + p.costs.do("raid_short", 6)))  # one outing's
    p.errands.clear()
    assert p.now(replace(v, gold=AMBROSIA_GOLD - 60), full).way == "hunt" and ways(p) == ["ambrosia_stats", "hunt"]


def test_gold_is_spent_to_earn_more(t, c, full):
    """180 of the gold in hand go on 30 torches, the guild's stock, if raiding is the way."""
    p = Planner(t, costing(c, hunt=5000))
    v = seafarer(gold=AMBROSIA_GOLD - 100, torches=0)
    e = p.now(v, full)
    assert (ways(p), e.amount) == (["ambrosia_stats", "raid_short", "buy_torches"], 30)
    v = outcome(e, v, t, c)
    p.over("done", v, full, 100)
    assert v.gold == AMBROSIA_GOLD - 100 - 30 * 6
    assert p.now(v, full).way == "raid_short" and p.errands[0].reserved == AMBROSIA_GOLD


def test_torches_are_not_bought_to_earn_one_hunts_worth(p, full):
    p.now(seafarer(gold=AMBROSIA_GOLD - 60, torches=0), full)
    assert ways(p) == ["ambrosia_stats", "hunt"]


@pytest.mark.parametrize("earned, way", ((121, "buy_torches"), (120, "hunt")))
def test_a_way_to_gold_must_bring_more_than_it_spends(t, c, full, earned, way):
    """Or a party could go round for ever, buying torches with what the
    torches had earned."""
    c = costing(c, hunt=1000, sell=60000)
    raid = tuple({**band, "gold": earned} for band in c.outcomes["raid"])
    t = replace(t, needs={**t.needs, "gold": replace(t.needs["gold"], ways=("raid", "hunt", "sell_weapons"))})
    p = Planner(t, replace(c, outcomes={**c.outcomes, "raid": raid}))
    assert p.now(seafarer(gold=4400, torches=0), full).way == way


def test_experience_is_counted_in_outings_too(t, c, full):
    """A level's worth is 100. At level 12 that is 3 raids (48 each) or 8
    hunts (13 each)."""
    v = everyone(grown(level=12, marks=MARKS), exotics=ARMS, max_hp=1200, hp=1200)
    v = replace(v, cards=frozenset(CARDS))
    p = Planner(t, costing(c, raid=2000, hunt=100))
    assert p.now(v, full).way == "hunt" and p.errands[-1].need == "level_earned"
    p = Planner(t, costing(c, raid=200, hunt=100))
    assert p.now(v, full).way == "raid" and p.errands[-1].need == "level_earned"
    # And so does a short raid, where it brings the most for its steps.
    short = tuple({**band, "exp": 48} for band in c.outcomes["raid_short"])
    c = costing(c, raid=2000, raid_short=200, hunt=2000)
    p = Planner(t, replace(c, outcomes={**c.outcomes, "raid_short": short}))
    assert p.now(v, full).way == "raid_short" and p.errands[-1].need == "level_earned"


def test_nobody_walks_to_him_before_the_level_asked_for_is_earned(p, full):
    """One visit for all the levels to the one that is asked for, of those
    it is asked for: experience isn't lost by waiting (user, 2026-12-28)."""
    v = grown(level=5, marks=("kings",))
    for asked, due, way in (
        (Ask("level", 9, "living"), (4, 4, 4, 3), "level_earned"), (Ask("level", 9, "living"), (4, 4, 4, 4), None),
        (Ask("level", 9, "all_but_two"), (4, 4, 3, 0), None), (Ask("level", 12, "all_but_two"), (4, 4, 4, 4), "level_earned"),
    ):
        p._look(replace(v, members=tuple(replace(m, ready_to_rise=n) for m, n in zip(v.members, due))), full)
        plan = p._choose(asked, frozenset(), v.gold, None)
        assert plan.way == "see_lord_british"
        lacks = [a for a, _ in plan.needs]
        assert lacks == ([Ask("level_earned", asked.at_least, asked.who, "asked")] if way else [])


def test_a_way_that_earns_nothing_is_dear_but_open(t, c, full):
    """Selling is recorded as bringing no gold at all."""
    p = Planner(t, c)
    p.now(replace(seafarer(), spares=SPARE), full)
    plan = p._plan(t.ways["sell_weapons"], Ask("gold", 50), frozenset(), 0, None)
    assert plan.cost == 50 * p._steps(t.ways["sell_weapons"], plan.spot)


def test_an_errand_says_how_much_is_wanted(p, full):
    v = seafarer(gold=AMBROSIA_GOLD + 3500, food=(30,) * 4)
    short = trip_food(p, "ambrosia_stats", v, True) - 30
    e = p.now(v, full)
    assert (e.way, e.amount, e.reserved) == ("grocer", 800, 4 * short + grocers_extra(p, v, full))
    v = outcome(e, everyone(v, food=137), p.tree, p.costs)  # the walk there was hungry work
    assert {m.food for m in v.members} == {800} and v.gold == AMBROSIA_GOLD + 3500 - 4 * (800 - 137)
    assert saved(p).errands[-1].amount == 800


def rough_walkthrough(t, c, full, stats_short):
    """A whole game in which every errand goes well: walking eats food as
    recorded, and a dungeon burns ten torches. The ways, in order."""
    p, v, taken = Planner(t, c), everyone(view(gold=600), stats_short=stats_short), []
    while len(taken) < 500:
        e = p.now(v, full)
        if e is None:
            return taken
        taken.append(e.way)
        way = t.ways[e.way]
        eaten = -c.outcome(way.cost, v.members[0].level)["food"] // 4
        v = replace(v, members=tuple(replace(m, food=max(0, m.food - eaten)) for m in v.members))
        v = outcome(e, v, t, c)
        v = replace(v, members=tuple(replace(m, max_hp=100 + 50 * m.level) for m in v.members))
        if way.does in ("raid", "touch"):
            v = replace(v, torches=max(0, v.torches - 10))
        v = replace(v, done=v.done | {n for n in way.yields if t.needs[n].test.measure.startswith("done:")})
        p.over("done", v, full, e.budget // 4)
    raise AssertionError(f"not won in 500 errands: ...{taken[-12:]}")


@pytest.mark.parametrize("stats_short, trips, for_cards", ((10, 1, 1), (90, 4, 0)))
def test_a_rough_walkthrough_is_won_with_raids(t, c, full, stats_short, trips, for_cards):
    """One trip buys 90 points and sees one shrine. The last Cards take a
    trip of their own only when no stats are left to buy: four trips for
    stats see all four shrines."""
    taken = rough_walkthrough(t, c, full, stats_short)
    assert taken[-1] == "enter_castle"
    assert {"raid", "raid_short"} & set(taken) and {"touch_kings", "dig_weapon", "dig_armour", "set_out"} <= set(taken)
    assert (taken.count("ambrosia_stats"), taken.count("ambrosia_cards")) == (trips, for_cards)


# --- Ambrosia -------------------------------------------------------------------


def test_the_first_trip_to_ambrosia_is_for_the_stats(p, full):
    """No Card yet, and everything that comes before the stats is done."""
    v = seafarer(gold=AMBROSIA_GOLD)
    assert not v.cards
    e = p.now(v, full)
    assert (e.way, e.need, e.out) == ("ambrosia_stats", "stats", True)
    v = outcome(e, v, p.tree, p.costs)
    assert v.gold == AMBROSIA_GOLD - 40 * 100 and v.cards == {"love"} and not any(m.stats_short for m in v.members)


def test_shrines_not_known_are_tried_before_any_gold_is_saved_for_them(p, full):
    """With no gold, and before the cure (the user, 2027-01-01)."""
    v = seafarer(gold=0, keys=8, food=(400,) * 4)
    e = p.now(replace(v, done=v.done - {"shrines", "cure_shrine", "cure_learnt"}), full)
    assert (e.way, e.need, e.out, e.reserved) == ("try_shrines", "cure_shrine", True, 0)


@pytest.mark.parametrize("unknown", ((), ("shrines",)))
def test_the_shrine_of_the_cure_once_known_is_saved_up_for(p, full, unknown):
    """As in every walkthrough; and though another is still to be tried."""
    v = seafarer(gold=0, keys=8, food=(400,) * 4)
    e = p.now(replace(v, done=v.done - {"cure_learnt", *unknown}), full)
    assert (p.errands[0].way, e.need) == ("ambrosia_cure", "gold")


def test_the_last_cards_need_no_gold(p, full):
    v = replace(everyone(seafarer(gold=0), level=TOP_LEVEL, stats_short=0), cards=frozenset({"love", "moons"}))
    e = p.now(v, full)
    assert (e.way, e.need, e.out, e.reserved) == ("ambrosia_cards", "card:sol", True, 0)
    v = outcome(e, v, p.tree, p.costs)
    assert v.cards == set(CARDS)
    p.over("done", v, full, 100)
    p.now(v, full)
    # 200 food each, to be earned: a short raid, since the hunting ground
    # nearest the Castle of Death is farther off than a town's gate was.
    assert ways(p) == ["set_out", "raid_short"] and p.errands[1].need == "gold"


def test_the_last_cards_wait_for_level_25(p, full):
    v = replace(everyone(seafarer(), stats_short=0), cards=frozenset({"love"}))
    p.now(v, full)
    assert p.errands[0].need == "top_level"


def test_what_is_packed_is_checked_once(p, full):
    """Once through the door, nothing used up brings the party back."""
    v = seafarer(gold=AMBROSIA_GOLD + 1500)
    e = p.now(v, full)
    assert e.way == "ambrosia_stats"
    used = replace(everyone(v, hp=400, food=40), gold=0, keys=0, at=Spot(AMBROSIA, 30, 30))
    p.tick(50)
    assert p.now(used, full) is e and e.spent == 50


def ashes(v, *who):
    return replace(v, members=tuple(replace(m, ashes=i in who) for i, m in enumerate(v.members)))


def test_ashes_are_recalled_and_the_dead_raised_first(p, t, c, full):
    """With a raising's price, the heal's in it, and no more a body is raised; ashes wait for a recall's."""
    at = dict(at=Spot(0, *c.gate(full.spots("healer")[0])))
    assert p.now(view(dead=(0,), gold=RAISING, **at), full).way == "pay_raise"
    both = ashes(view(dead=(0, 1), gold=1000, **at), 1)
    assert Planner(t, c).now(both, full).way == "pay_raise"
    q = Planner(t, c)
    q.now(ashes(view(dead=(1,), gold=RAISING, **at), 1), full)
    assert ways(q) == ["pay_recall", "hunt"]
    assert Planner(t, c).now(ashes(view(dead=(1,), gold=PRICE[RECALL] + FEE, **at), 1), full).way == "pay_recall"


# --- the quest looked at again --------------------------------------------------


def ready(v):
    return everyone(v, ready_to_rise=True)


def searching(level=10):
    """A discovery party on the way to the Exotics, hunting for the gold to
    buy a line with. Its notebook has no dig site."""
    book = fill.everything()
    for kind in DIG_SITES:
        for s in book.spots(kind):
            book.cross_off(kind, s)
    return replace(grown(level, ship=True), at=Spot(0, *BRITAIN_GATE)), book


def test_a_need_earlier_in_the_quest_is_seen_when_an_errand_ends(t, c):
    """A party stayed at level 10 for 118,000 steps, with experience for
    level 60, because the Exotics still waited."""
    v, book = searching()
    p = Planner(t, c)
    e = p.now(v, book)
    assert p.errands[0].need == "exotic:weapon" and len(p.errands) > 1 and e.out
    assert p.now(ready(v), book) is e  # what is out is finished
    p.over("done", ready(v), book, 50)
    e = p.now(ready(v), book)
    assert (e.way, e.need, len(p.errands)) == ("rise_early", "risen", 1)


def test_a_level_due_is_fetched_when_the_hp_it_adds_is_worth_the_walk(t, c):
    """The user, 2026-12-23: no patrol goes on with 67% more max HP to be
    had, and no walk across the land is made for 4%. It pays for the whole
    visit, not the walk alone (2026-12-28)."""

    def goes(at, level, due):
        v, book = searching(level)
        cleric = replace(v.members[2], hp=level * 100 + 50, max_hp=level * 100 + 50, ready_to_rise=due)
        v = replace(v, at=at, members=(*v.members[:2], cleric, v.members[3]))
        return Planner(t, c).now(v, book).way == "rise_early"

    gate, far = Spot(0, *BRITAIN_GATE), Spot(0, 8, 56)
    assert goes(gate, 1, 1) and goes(far, 1, 1)
    assert goes(gate, 10, 2) and not goes(gate, 10, 1) and not goes(far, 24, 2)
    assert goes(far, 10, 15)  # one member alone, far behind
    assert not goes(gate, 10, 0)


def test_a_need_later_in_the_quest_drops_nothing(t, c):
    v, book = searching()
    p = Planner(t, c)
    p.now(v, book)
    waiting = p.errands[0]
    v = everyone(v, stats_short=10)
    p.over("done", v, book, 50)
    p.now(v, book)
    assert p.errands[0] is waiting


def test_an_earlier_need_with_no_open_way_drops_nothing(t, c):
    v, book = searching()
    p = Planner(t, c)
    p.now(v, book)
    waiting = p.errands[0]
    for s in book.spots("lord_british"):
        p._aside["rise_early", s, False] = (book.changes, 10, 0, 5000)
    p.over("done", ready(v), book, 50)
    p.now(ready(v), book)
    assert p.errands[0] is waiting


def test_the_quest_is_looked_at_when_an_emergency_is_over(t, c):
    """Under one, it is not; after it, the errand that was out goes on, and
    those that only waited give way."""
    v, book = searching()
    for out in (True, False):
        p = Planner(t, c)
        e = p.now(v, book)
        hungry = everyone(ready(v), food=10)
        if not out:  # the one below it is the last when hunger sets in
            p.errands.pop()
            p._look(v, book)
            p._alarm()
            assert not p.errands[-1].out
        food = p.now(replace(hungry, gold=900), book)
        assert food.emergency == "starving"
        fed = replace(ready(v), gold=700)
        p.over("done", fed, book, 50)
        after = p.now(fed, book)
        assert (after is e) if out else (after.need == "risen")


def test_a_way_to_learn_that_waited_is_dropped_when_it_has_to_learn_first(t, c):
    """Lord British is asked by one he turns down, so the party hunts. Then
    the Mark is heard of elsewhere and he is crossed off. Without the rule
    the errand stayed, behind a search for a place to ask: [touch_kings,
    ask_lord_british, explore]."""
    book = discovery_book()
    for s in book.spots("untalked"):
        book.cross_off("untalked", s)
    v = everyone(view(levels=(MARK_LEVEL,) * 4, torches=t.depths_torches), armed=True, armoured=True)
    p = Planner(t, c)
    p.now(v, book)
    while ways(p) != ["touch_kings", "ask_lord_british", "hunt"]:
        p.over("failed", v, book, 10)
        p.now(v, book)
    book.learn("mark_kings")
    for s in book.spots("unasked"):
        book.cross_off("unasked", s)
    p.over("done", v, book, 50)
    p.now(v, book)
    assert ways(p) == ["touch_kings", "explore"]


def test_food_is_evened_out_before_any_is_bought(p, t, c, full):
    v = view(food=(120, 0, 0, 0), gold=500)
    e = p.now(v, full)
    assert (e.way, e.spot, e.emergency) == ("share_food", None, "starving")
    v, ways_ = play(p, v, full, 1)
    assert [m.food for m in v.members] == [30] * 4
    assert p.now(v, full) is None or p.errands[-1].way != "share_food"
    hungry = view(food=(20,) * 4, gold=500)
    assert Planner(t, c).now(hungry, full).way == "grocer"
    dead = view(food=(10, 90, 0, 0), dead=(1,), gold=0)
    assert Planner(t, c).now(dead, full).way == "share_food"


def raised_without_food(v):
    """The first member just raised, at 0 HP with no food; the others have 40."""
    raised = replace(v.members[0], hp=0, food=0)
    return replace(v, members=(raised, *(replace(m, food=40) for m in v.members[1:])))


def fed_first(t, c, full, v):
    """Food first: starving ranks before dying. The planner, after the share."""
    p = Planner(t, c)
    e = p.now(v, full)
    assert (e.way, e.emergency, p._served[-1][0].id) == ("share_food", "starving", "starving")
    v, _ = play(p, v, full, 1)
    assert [m.food for m in v.members] == [30] * 4
    return p, v


def test_nobody_is_walked_to_be_healed_without_food(t, c, full):
    """666 raised in 200 games died again at once, all but a few of them of
    hunger: at 0 HP and with no food they were taken to a fountain, or hunting
    for the healer's fee, and the others had food."""
    p, v = fed_first(t, c, full, raised_without_food(hurt_by_a_fountain()))
    assert p.now(v, full).emergency == "dying" and p.errands[-1].way not in ("share_food", "grocer")


def test_sharing_out_the_food_costs_what_is_still_to_be_bought_after_it(p, full):
    """Match seed 1040: near death with 61 food each, the dead cleric's too.
    Shared out it reached for the short rest and not for the full one, but
    was priced as if it reached for both. The party set out on the full one,
    lacked the food and the gold for it, and went hunting near death."""
    v = view(levels=(3, 2, 2, 3), hp=(28, 32, 0, 27), dead=(2,), food=(61,) * 4, gold=12)
    v = replace(v, members=tuple(replace(m, max_hp=top) for m, top in zip(v.members, (350, 250, 250, 350))))
    assert p.now(v, full).emergency == "dying" and ways(p) == ["rest_near_death", "share_food"], ways(p)
    share, few, many = (p.tree.ways["share_food"], Ask("food", 70), Ask("food", 200))
    p._look(replace(v, gold=0), full)
    cheap, dear = (p._plan(share, ask, frozenset(), 0, None).cost for ask in (few, many))
    assert dear - cheap == pytest.approx(p.costs.gold_turns(p._left_to_buy(share, many), 2)) and dear > cheap


def test_in_an_emergency_what_waits_gives_place_to_a_cheaper_way_that_lacks_nothing(t, c, full):
    """Match seeds 1045 and 1064. Near death with no gold the party hunts for
    what its way out lacks, and gets to know a fountain. It finishes the hunt,
    then drinks: it went on earning gold for the first way."""
    dry = fill.everything()
    for spot in list(dry.spots("fountain:heal")):
        dry.cross_off("fountain:heal", spot)
    v = everyone(replace(hurt_by_a_fountain(), at=Spot(SOSARIA, *BRITAIN_GATE)), hp=20, food=STARVING + 5)
    p = Planner(t, c)
    hunt = p.now(v, dry)
    assert (len(p.errands), hunt.way, hunt.emergency) == (2, "hunt_hurt", "dying"), ways(p)
    assert p.now(v, full) is hunt  # it has set out: it is finished
    p.over("done", v, full, 50)
    assert p.now(v, full).way == "fountain" and ways(p) == ["fountain"]


def test_in_an_emergency_what_waits_stays_for_a_cheaper_way_that_lacks_something(t, c, full):
    """With a member who can heal by now the party's own magic is the cheapest,
    but the rest before it is still to be taken: the party goes on earning
    the healer's price."""
    def hurt(gold, heals=True):
        v = everyone(view(levels=(3,) * 4, gold=gold, at=Spot(SOSARIA, *BRITAIN_GATE), max_mp=(0, 0, 25, 0)), hp=10, food=STARVING + 6)
        return replace(v, members=(*v.members[:2], replace(v.members[2], can_heal=heals), v.members[3]))
    p = Planner(t, c)
    p.now(hurt(0, heals=False), full)
    assert ways(p) == ["pay_heal", "hunt_hurt"]
    p.over("done", hurt(100), full, 50)
    p.now(hurt(100), full)
    afresh = Planner(t, c)
    afresh.now(hurt(100), full)
    assert ways(p) == ["pay_heal", "hunt_hurt"] and ways(afresh) == ["cast_heal", "rest"]


def test_the_raised_one_is_fed_before_a_healer_is_paid(t, c, full):
    """The same with 54 gold and no fountain: shared out, each has 30 food,
    over the starving line but not fed. The gold buys food first, what it
    reaches, with no way to earn the rest of the bill."""
    p, v = fed_first(t, c, full, raised_without_food(view(gold=54, hp=(150, 150, 150, 150))))
    assert (p.now(v, full).emergency, p.errands[-1].way) == ("starving", "grocer")


@pytest.mark.parametrize("food, gold", ((STARVING, 0), (STARVING + 5, 100), (STARVING + 5, 1000)))
def test_a_dying_party_goes_straight_to_the_fountain_beside_it(t, c, full, food, gold):
    """Four steps off, and nothing to share. It left the dungeon to hunt for
    4 gold, or went to a grocer, and came back. (Under the starving line the
    food comes first.)"""
    v = everyone(hurt_by_a_fountain(), hp=25, food=food)
    p = Planner(t, c)
    e = p.now(replace(v, gold=gold), full)
    assert (e.way, e.emergency, len(p.errands)) == ("fountain", "dying", 1)


def test_a_dying_party_with_the_fee_pays_the_healer(t, c):
    """The grocer took all 462, and it hunted for the fee at 12% HP."""
    book = fill.everything()
    for s in book.spots("fountain:heal"):
        book.cross_off("fountain:heal", s)
    v = everyone(view(levels=(MARK_LEVEL,) * 4, gold=462), hp=100, max_hp=850, food=30, armed=True, armoured=True)
    v = replace(v, at=book.spots("healer")[0])
    assert Planner(t, c).now(v, book).way == "pay_heal"


def test_a_poor_party_raids_rather_than_hunts_for_ever(t, c, full):
    """At level 25 it hunted for 30,000 steps, as it never held enough to
    pack for a full raid: 400 food and the torches. It may hunt for the price
    of the torches, and then it goes."""
    v = everyone(view(levels=(TOP_LEVEL,) * 4, torches=0, gold=70), food=50, armed=True, armoured=True, marks=frozenset(MARKS), stats_short=10)
    book = fill.everything()
    for s in book.spots("pub"):
        book.cross_off("pub", s)
    p = Planner(t, c)
    v = replace(v, at=Spot(0, *BRITISH_GATE), ship=True)
    v = everyone(v, exotics=ARMS, max_hp=2500, hp=2500)
    done = []
    while not done or done[-1] not in ("raid", "raid_short"):
        e = p.now(v, book)
        assert ways(p)[1] in ("raid", "raid_short") and len(done) < 8, done
        v = outcome(e, v, t, c)
        p.over("done", v, book, 100)
        done.append(e.way)
    assert done.count("hunt") <= 2, done


def grocers_extra(p, v, book):
    """What a party seen as ``v`` uses up till it holds what it buys at the
    nearest grocer, which its bill counts. Worked out apart from the
    planner: the rations the walk eats, by playing its turns; the town
    visit's food in the cost table; and the one each the hands ask for."""
    living = [m for m in v.members if m.alive]
    walk, spot = min(((p.costs.travel(v.at, s), s) for s in book.spots("grocer")), default=(0, None))
    if spot and spot.map_id == v.at.map_id:  # in the grocer's town: no visit to a town, and its turns count one in four
        return len(living) * (eaten(0, walk) + 1)
    level = sorted(m.level for m in living)[min(1, len(living) - 1)]
    return len(living) * (eaten(walk) + 1) - p.costs.outcome("town", level)["food"]


def near_death(level, food, gold, poisoned=False, dead=(1, 3), mp=0, cures=False, spares=frozenset()):
    """Who lives has 1 HP; the first is the Cleric, with ``mp``. The dead
    carry nothing."""
    v = view(levels=(level,) * 4, dead=dead, gold=gold, at=Spot(0, *BRITISH_GATE))
    v = everyone(v, max_hp=max_hp_at(level), food=food, armed=True, armoured=True, max_mp=40)
    members = [replace(m, hp=1 if m.alive else 0, poisoned=poisoned and m.alive, mp=0, food=food * m.alive) for m in v.members]
    healer = replace(members[0], mp=mp, can_heal=True, can_cure=cures)
    return replace(v, members=(healer, *members[1:]), spares=spares)


@pytest.mark.parametrize("level", GATES)
def test_the_healing_in_hand_goes_before_a_hunt(t, c, level):
    """With 40 MP, no food and no gold the Cleric casts; it hunted at 1 HP,
    as that was fewer steps. With the magic out there is only the hunt."""
    v, book = near_death(level, food=0, gold=0, mp=40), no_fountains()
    p = Planner(t, c)
    assert p.now(v, book).way == "cast_heal"
    v = replace(v, members=(replace(v.members[0], mp=9), *v.members[1:]))
    p.over("done", v, book, 30)
    assert p.now(v, book).way == "hunt_hurt"


@pytest.mark.parametrize("level", GATES)
def test_a_chest_in_sight_is_gold_before_a_hunt(t, c, level):
    """User 2026-12-18: "What are they hunting for? Gold." Near death,
    starving and broke, the chest in sight is opened for its gold, with no
    fight; with none in sight it is the hunt again."""
    v, book = near_death(level, food=0, gold=0, mp=9), no_fountains()
    v = replace(v, members=(replace(v.members[0], can_open=True), *v.members[1:]))
    chest = replace(v, signals=frozenset({"chest"}))
    p = Planner(t, c)
    e = p.now(chest, book)
    assert (e.way, e.need) == ("cast_open", "gold") and e.emergency != "chest"
    p.over("done", v, book, 6)
    assert p.now(v, book).way == "hunt_hurt"


@pytest.mark.parametrize("level", GATES)
@pytest.mark.parametrize(
    "food, heals, first, then",
    (
        (40, True, ("cast_cure", "cast_heal"), "rest"),  # for the magic of a heal: ten turns, where a rest to heal is thousands
        (0, True, ("cast_cure", "cast_heal"), "hunt_hurt"),
        (40, False, ("cast_cure",), "hunt_hurt"),  # no class of the game; its food ends no rest to heal
    ),
)
def test_the_cure_in_hand_goes_before_a_hunt(t, c, level, food, heals, first, then):
    """With food for a rest it rests once cured."""
    v, book = near_death(level, food, gold=0, poisoned=True, mp=40, cures=True), no_fountains()
    v = replace(v, members=(replace(v.members[0], can_heal=heals), *v.members[1:]))
    p = Planner(t, c)
    assert p.now(v, book).way in first
    v = everyone(v, poisoned=False)
    v = replace(v, members=(replace(v.members[0], mp=5), *v.members[1:]))
    p.over("done", v, book, 10)
    assert p.now(v, book).way == then


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize("cures", (True, False))
def test_who_can_cast_does_not_hunt_near_death(t, c, walkthrough, cures):
    """Not for a ration or so either. Gear it can sell, for food or a cure."""
    for level, food, gold, dead, poisoned, spares in product(
        (1, 5, 9, 25), (0, 24, 40), (0, 10, 99, 200), ((), (1, 3), (1, 2, 3)), (True, False), (SPARE, frozenset())
    ):
        e = Planner(t, c).now(
            near_death(level, food, gold, poisoned, dead, mp=40, cures=cures, spares=spares),
            no_fountains() if walkthrough else discovery_book(),
        )
        # Food first, where something can be done for it.
        served = ("dying", "poisoned", *(("starving",) if food < t.starving else ()))
        assert e.emergency in served and e.out, (level, food, gold, dead)
        assert e.way not in ("hunt", "hunt_hurt"), (level, food, gold, dead)


@pytest.mark.parametrize("level", (1, *GATES))
@pytest.mark.parametrize("food, gold", ((STARVING - 1, 0), (0, 0)))
@pytest.mark.parametrize("poisoned", (True, False))
def test_the_broke_sell_what_they_can_before_they_hunt(t, c, level, food, gold, poisoned):
    """No magic, not the gold for a rest, and gear to sell. The gear gone, or
    none to begin with, there is the hunt."""
    v, book = near_death(level, food, gold, poisoned, spares=SPARE), no_fountains()
    p = Planner(t, c)
    # Poison first, then food.
    assert p.now(v, book).way == "sell_weapons"
    assert p.errands[0].emergency == ("poisoned" if poisoned else "starving")
    sold = replace(v, spares=frozenset())
    p.over("done", sold, book, 100)
    assert p.now(sold, book).way == Planner(t, c).now(sold, book).way == "hunt_hurt"


def test_what_is_staked_must_be_worth_the_danger(t, c):
    """A hunt near death stakes the game: for a party that starves whole,
    not for one member who does, nor to raise the dead. It is weighed by the
    risk rule (entities/risk), as a chest's trap is."""
    hunt, gold = t.ways["hunt_hurt"], Ask("gold", 100)
    assert hunt.stakes == risk.lost_game()
    danger = {e.id: e for e in t.emergencies}
    v = near_death(5, 0, 0, dead=())
    one = replace(v, members=(v.members[0], *(replace(m, food=60) for m in v.members[1:])))
    even = everyone(v, food=60)
    for party, urgent, is_open in (
        (v, "starving", True), (one, "starving", False), (even, "starving", False),
        (near_death(5, 0, 0), "death", False), (v, None, False),
    ):  # fmt: skip
        p = Planner(t, c)
        p._look(party, no_fountains())
        plan = p._plan(hunt, gold, frozenset(), 0, danger.get(urgent))
        assert (plan is not None) == is_open, (urgent, is_open)


def test_near_death_and_starving_it_buys_what_its_gold_reaches(t, c):
    """Food for its last 40 gold before the game is staked; gear nobody uses it sells first."""
    assert Planner(t, c).now(near_death(5, 0, 40, spares=SPARE), no_fountains()).way == "sell_weapons"
    e = Planner(t, c).now(near_death(5, 0, 40), no_fountains())
    assert (e.way, e.emergency) == ("grocer", "starving") and 0 < e.amount < t.starving


def test_a_sale_that_fails_near_death_leaves_the_hunt(t, c):
    v, book, p, done = near_death(5, 0, 0, spares=SPARE), no_fountains(), Planner(t, c), []
    while "hunt" not in done:
        e = p.now(v, book)
        assert e.way in ("sell_weapons", "hunt") and len(done) < 20, done
        done.append(e.way)
        v = replace(v, at=e.spot or v.at)
        p.over("failed", v, book, 10)


def test_gear_is_sold_near_death_or_not(t, c, full):
    """Dear, and never shut to a party with something to sell."""
    for hp, spares, is_open in ((38, SPARE, True), (150, SPARE, True), (37, SPARE, True), (150, frozenset(), False)):
        v = view(hp=(hp,) * 4, spares=spares)
        p = Planner(t, c)
        p.now(v, full)
        plan = p._plan(t.ways["sell_weapons"], Ask("gold", 50), frozenset(), 0, None)
        assert (plan is not None and not plan.needs) == is_open, (hp, spares)
        if is_open:
            assert plan.cost == 50 * p._steps(t.ways["sell_weapons"], plan.spot)


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize("cures", (True, False))
@pytest.mark.parametrize("level", (MARK_LEVEL, TOP_LEVEL))
def test_a_cast_that_fails_leaves_something_to_do(t, c, walkthrough, cures, level):
    """It fails with the magic still there, so no gate opens for that;
    and whatever else it tries fails as well, until it hunts."""
    v = near_death(level, food=0, gold=0, poisoned=cures, mp=40, cures=cures)
    book, p, done = no_fountains() if walkthrough else discovery_book(), Planner(t, c), []
    while "hunt" not in done:
        e = p.now(v, book)
        assert e is not None and e.out and len(done) < 20, done
        done.append(e.way)
        v = replace(v, at=e.spot or v.at)
        p.over("failed", v, book, 10)
    assert {"cast_cure", "cast_heal"} & set(done)


@pytest.mark.parametrize("level", (MARK_LEVEL, TOP_LEVEL))
def test_a_party_near_death_heals_before_it_hunts(t, c, level):
    """It hunted for the healer's 200 at 1 HP, as that was 11 steps cheaper.
    A rest for the Cleric's magic, to cast, is far shorter than a rest to heal."""
    v = near_death(level, food=40, gold=10)
    for hurt in (v, replace(v, members=(v.members[0], *(replace(m, hp=m.max_hp) for m in v.members[1:])))):
        p = Planner(t, c)
        assert p.now(hurt, no_fountains()).way == "rest" and ways(p)[-2:] == ["cast_heal", "rest"]
        assert p.errands[-1].emergency == "dying"


def scratched(hp, mp, gold=0):
    """A geared party at level 1, nobody near death, the first a Cleric with
    ``mp`` of 25; ``hp`` each, of 150."""
    v = everyone(view(gold=gold, hp=hp, at=Spot(0, *BRITISH_GATE)), armed=True, armoured=True, max_mp=25)
    return replace(v, members=(replace(v.members[0], mp=mp, can_heal=True), *v.members[1:]))


def test_the_hunt_sets_out_healed_by_the_clerics_magic(t, c, full):
    """Round 5: hurt below the fit line, the party heals by spell before it
    hunts, up to the fit line and no further; then it hunts."""
    hurt = scratched(hp=(150, 90, 150, 150), mp=20)
    p = Planner(t, c)
    e = p.now(hurt, full)
    assert (e.way, e.need, e.amount, e.emergency) == ("cast_heal", "hp", t.fit, None)
    assert ways(p)[-2:] == ["hunt", "cast_heal"]
    healed = replace(hurt, members=(replace(hurt.members[0], mp=10), replace(hurt.members[1], hp=110), *hurt.members[2:]))
    p.over("done", healed, full, 2)
    assert p.now(healed, full).way == "hunt"


def test_a_party_at_the_fit_line_hunts_at_once(t, c, full):
    p = Planner(t, c)
    fit = 150 * t.fit // 100
    assert p.now(scratched(hp=(150, fit, fit, 150), mp=25), full).way == "hunt"


def test_with_the_magic_out_the_cleric_rests_for_one_heal(t, c, full):
    """A rest for the small heal's magic, and no longer; then the cast."""
    hurt = scratched(hp=(150, 90, 150, 150), mp=0)
    p = Planner(t, c)
    e = p.now(hurt, full)
    assert (e.way, e.need, e.amount) == ("rest", "heal_mp", Spell.SANCTU.cost)
    assert ways(p)[-3:] == ["hunt", "cast_heal", "rest"]
    rested = replace(hurt, members=(replace(hurt.members[0], mp=Spell.SANCTU.cost), *hurt.members[1:]))
    p.over("done", rested, full, Spell.SANCTU.cost)
    assert p.now(rested, full).way == "cast_heal"


def test_in_a_town_on_an_isle_the_party_rests_where_it_is(t, c):
    """No turn of Sosaria goes by there: its whirlpool takes no ship. Out on
    the isle it goes home first."""
    v, book = near_death(5, food=500, gold=10), no_fountains()
    v = replace(v, members=(replace(v.members[0], can_heal=False), *v.members[1:]), signals=frozenset({"on_isle"}))
    for at, way in ((Spot(MAP_NAME_TO_ID["FAWN"], 5, 5), "rest_heal"), (Spot(0, 30, 2), "go_home")):
        assert Planner(t, c).now(replace(v, at=at), book).way == way


def _cut(food, gold):
    """One member at 30 of 150 HP, near death; nobody can heal."""
    return view(hp=(30, 150, 150, 150), food=(food,) * 4, gold=gold, at=Spot(0, *BRITISH_GATE))


def test_a_rest_packs_the_food_it_eats(t):
    """Seed 65, level 6: a rest set out with 50 food each, as the pack asked
    only the starving line; its 260 turns ate it down to 24, and the starving
    emergency walked the party through shots. A rest packs what its own
    turns eat, at the game's rates (a point of HP every 10 turns, a ration
    every 10), and the starving line, to end over it."""
    fit = Ask("hp", t.fit, "living")
    turns = HEAL_EVERY * (150 * t.fit // 100 - 30)
    food = next(a for a in t.ways["rest_heal"].pack if a.outing)
    assert t.rested(food, _cut(50, 0), fit, t.ways["rest_heal"]) == Ask("food", t.starving + rations_eaten(turns), "living", food.outing)
    assert t.starving + rations_eaten(turns) == 100


def test_a_party_without_the_food_for_its_rest_buys_it_or_heals_another_way(t, c):
    """With 30 food each no rest is set out (it was, before): with 150
    gold, less than a healer's fee, the grocer first, for what the gold
    reaches of a rest's own food, one till nobody is near death; with 1,000
    the healer. With the food it
    rests at once."""
    book = no_fountains()
    p = Planner(t, c)
    e = p.now(_cut(30, 150), book)
    assert (ways(p), e.need, e.emergency) == (["rest_near_death", "grocer"], "food", "dying") and e.amount > 30
    p = Planner(t, c)
    assert p.now(_cut(50, 1000), book).way == "pay_heal"
    p = Planner(t, c)
    assert p.now(_cut(100, 0), book).way == "rest_heal"


def test_with_no_way_to_its_food_there_is_no_rest(t, c):
    """No gold, nothing to sell, nobody fit to hunt: a rest on the food there
    is would end in hunger, unfinished, and be chosen again (seeds 48 and 99
    of level 6 rested and bought food in turns for 13,000 turns). The party
    hunts for the gold instead."""
    p = Planner(t, c)
    e = p.now(_cut(30, 0), no_fountains())
    assert (p.tree.ways[e.way].does, e.out) == ("hunt", True)


def test_a_rest_has_four_times_the_turns_in_a_town(t, c, full):
    """The same choice at the same price as at its gate, and time to end it."""
    yew = Spot(MAP_NAME_TO_ID["YEW"], 20, 20)
    steps = []
    for at in (Spot(SOSARIA, *c.gate(yew)), yew):
        v = everyone(view(at=at, gold=0), hp=100, max_hp=450, food=140)
        p = Planner(t, c)
        e = p.now(v, no_fountains())
        assert t.ways[e.way].does in ("rest", "rest_safe"), ways(p)  # near death: the same rest, in a town when one is nearer
        steps.append(e.steps)
    assert steps[1] == AGE_EVERY_OFF_SOSARIA * steps[0] > 0


def test_short_of_a_whole_rests_food_it_rests_till_nobody_is_near_death(t, c):
    """50 food each end that rest over the starving line, and not the whole
    one. It is priced as the whole rest, for what it leaves is still to be
    healed: so it is chosen for want of food, and never for being short."""
    fit = Ask("hp", t.fit, "living")
    p = Planner(t, c)
    e = p.now(_cut(50, 0), no_fountains())
    assert (e.way, e.amount, e.emergency) == ("rest_near_death", t.near_death, "dying")
    short, whole = t.ways["rest_near_death"], t.ways["rest_heal"]
    assert t.rest_length(short, _cut(50, 0), fit) == t.rest_length(whole, _cut(50, 0), fit) == 750
    food = next(a for a in short.pack if a.outing)
    line = math.ceil(150 * t.near_death / 100)
    assert t.rested(food, _cut(50, 0), fit, short).at_least == t.starving + rations_eaten(HEAL_EVERY * (line - 30))
    p = Planner(t, c)
    assert p.now(_cut(100, 0), no_fountains()).way == "rest_heal"
    p = Planner(t, c)
    assert p.now(_cut(t.starving - 1, 0), no_fountains()).emergency == "starving"


@pytest.mark.parametrize("hurt", (1, 2, 3, 4))
def test_the_healer_is_one_visit_and_a_fee_for_each(t, c, hurt):
    """Two members hurt were two visits and one fee. It sets out with the fee
    of everyone it heals: with one, the hands paid for one and failed, "no
    gold", at the next (seed 0, round 3b: 400 gold gone, the dead never
    raised)."""
    v = near_death(TOP_LEVEL, food=40, gold=FEE, dead=())  # but not so near that it is an emergency
    v = replace(v, members=tuple(replace(m, hp=m.max_hp // 2 if i < hurt else m.max_hp) for i, m in enumerate(v.members)))
    p, book = Planner(t, c), no_fountains()
    p.now(v, book)
    plan = p._plan(t.ways["pay_heal"], Ask("hp", t.fit, "living"), frozenset(), FEE, None)
    visit = min(c.travel(v.at, s) for s in book.spots("healer")) + c.do("town", TOP_LEVEL)
    assert plan.gold == FEE * hurt
    if hurt == 1:
        assert plan.cost == visit + c.gold_turns(FEE, TOP_LEVEL) and plan.shop == []
    else:  # the gold for the others first
        assert [a for a, _ in plan.shop] == [Ask("gold", FEE * hurt)]
        assert plan.cost == visit + c.gold_turns(FEE * hurt, TOP_LEVEL) + plan.shop[0][1].cost


def no_fountains(book=None):
    book = book or fill.everything()
    for kind in ("fountain:heal", "fountain:cure"):
        for s in book.spots(kind):
            book.cross_off(kind, s)
    return book


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize("poisoned", (True, False))
@pytest.mark.parametrize("dead", ((), (1, 3), (0,), (0, 1, 2)))
def test_a_party_near_death_always_has_something_to_do(t, c, walkthrough, poisoned, dead):
    """Hurt, so no hunt; no rest, for want of food and a cure; no food and no
    cure for want of gold; and gold is hunted for. The way out is the tree's,
    for the emergency, and not the last resort. Nothing to sell, no fountain,
    no magic left."""
    for level in (1, MARK_LEVEL, TOP_LEVEL):
        for food in (0, 10, STARVING - 1, STARVING, 40):
            for gold in (0, 10, PRICE[CURE] - 1, PRICE[CURE], PRICE[HEAL] - 1, PRICE[HEAL], 2 * PRICE[HEAL]):
                p = Planner(t, c)
                v = near_death(level, food, gold, poisoned, dead)
                book = no_fountains() if walkthrough else discovery_book()
                e = p.now(v, book)
                # Poison first; then food, if it can be had.
                served = ("poisoned",) if poisoned else ("dying", *(("starving",) if food < t.starving else ()))
                assert e.emergency in served and e.out, (level, food, gold)
                assert e.way != "hunt", (level, food, gold)
                if e.way == "hunt_hurt":  # it stakes the game: only with the gold for nothing better
                    assert gold < (PRICE[CURE] if poisoned else PRICE[HEAL]), (level, food, gold)


def test_it_hunts_near_death_for_no_more_than_it_takes_to_rest(t, c):
    v = near_death(TOP_LEVEL, food=20, gold=0)
    p = Planner(t, c)
    assert p.now(v, no_fountains()).way == "hunt_hurt"
    v = replace(v, gold=60)
    p.over("done", v, no_fountains(), 100)
    e = p.now(v, no_fountains())
    # Food first: under the starving line the grocer is the starving
    # emergency's errand, not a rest's packing (the user, 2026-12-18).
    assert ways(p)[-1:] == ["grocer"] and e.emergency == "starving"


def test_a_party_with_nothing_left_to_find_out_has_the_last_resort(t, c):
    """It knows no healer, fountain or grocer and has nowhere to ask."""
    book = Book()
    for kind in ("town", "lord_british"):
        book.add(kind, fill.everything().spots(kind)[0])
    for poisoned in (True, False):
        assert Planner(t, c).now(near_death(TOP_LEVEL, 0, 0, poisoned), book) is not None


# --- failing --------------------------------------------------------------------


def hurt_by_a_fountain(hurt=4):
    """On the way to the Mark of Fire, four steps from a fountain; ``hurt``
    of them at 90 HP. One hurt: a healer's visit is one fee (each head pays)."""
    v = grown(marks=("kings", "force", "snake"), hp=(90,) * hurt + (150,) * (4 - hurt), at=Spot(FIRE, 13, 9, 1))
    return replace(everyone(v, exotics=ARMS), cards=frozenset(CARDS))


def test_a_failed_way_is_set_aside_until_something_changes(t, c):
    """Ten times the estimate: the fountain is 4 steps off, and takes what
    the cost table says a fountain takes."""
    v = hurt_by_a_fountain(1)
    aside = ASIDE_TIMES * (4 + c.do("fountain", v.members[0].level))

    def after(view=v, steps=0, learned=None):
        """The choice after the fountain has failed and then this: the only one near."""
        book = fill.everything()
        for spot in book.spots("fountain:heal"):
            if spot != Spot(FIRE, 13, 5, 1):
                book.cross_off("fountain:heal", spot)
        p = Planner(t, c)
        assert p.now(v, book).way == "fountain"
        p.over("failed", v, book, 10)
        assert p.now(v, book).way == "rest_heal"
        p.tick(steps)
        if learned:
            book.add("town", learned)
        p.errands.clear()
        return p.now(view, book).way

    assert after() == "rest_heal"
    assert after(steps=aside - 1) == "rest_heal"
    assert after(steps=aside) == "fountain"
    assert after(learned=Spot(0, 1, 1)) == "fountain"
    assert after(replace(v, gold=499)) == "pay_heal"
    assert after(replace(v, gold=500)) == "fountain"
    assert after(everyone(v, level=10)) == "fountain"


def test_a_long_errand_is_set_aside_two_thousand_steps(p, full):
    v = seafarer(gold=AMBROSIA_GOLD)
    assert p.now(v, full).way == "ambrosia_stats"
    p.over("failed", v, full, 10)
    p.tick(1999)
    assert p.now(v, full).way != "ambrosia_stats"
    p.errands.clear()
    p.tick(1)
    assert p.now(v, full).way == "ambrosia_stats"


@pytest.mark.parametrize(
    "at, walk",
    [(Spot(0, 19, 44), 0), (Spot(0, 19, 14), 30), (Spot(18, 1, 1, 7), 153)],
    ids=("there", "a walk away", "deep in a dungeon"),
)
def test_a_place_far_off_is_set_aside_the_longer(p, full, at, walk):
    """Ten times the errand's estimate, the walk there included. The weapons
    are had."""
    isle = Spot(0, 19, 44)
    v = everyone(grown(ship=True, at=at), exotics=frozenset({"weapon"}))
    e = p.now(v, full)
    assert (e.way, e.spot, p.costs.travel(at, isle)) == ("dig_armour", isle, walk)
    rest = 10 * (walk + p.costs.do("dig", p._level))
    p.over("failed", v, full, 0)
    p.tick(rest - 1)
    assert p.now(v, full).way != "dig_armour"
    p.errands.clear()
    p.tick(1)
    assert p.now(v, full).way == "dig_armour"


def test_an_errand_that_failed_again_is_set_aside_again(t, c, full):
    """It had set out elsewhere, and failed where it once failed before."""
    p, here = Planner(capturing(t), c), short_of_a_ship()
    there = replace(here, at=Spot(0, 30, 20))
    assert p.now(here, full).way == "capture"
    p.over("failed", here, full, 10)
    assert p.now(there, full).way == "capture"
    p.over("failed", here, full, 700)
    p.errands.clear()
    p.tick(min(2000, 10 * c.do("dig", DEPTHS_LEVEL)) - 1)
    assert p.now(here, full).way != "capture"
    p.errands.clear()
    p.tick(1)
    assert p.now(here, full).way == "capture"


def test_only_the_failed_spot_is_set_aside(p, full):
    v = view(gold=600)
    e = p.now(v, full)
    first = e.spot
    p.over("failed", v, full, 10)
    e = p.now(v, full)
    assert e.way == "buy_weapons" and e.spot != first


def test_a_failure_where_the_party_stands_sets_no_spot_aside(p, full):
    """Seeds 8 and 12: "in the way" is about the party's square (a monster
    on the next one, in a shot's reach), not the goal. The way is set aside
    while the party stands there, and every spot is open once it has moved."""
    v = view(gold=600)
    first = p.now(v, full)
    p.over("failed", v, full, 10, here=True)
    e = p.now(v, full)
    assert e.way != "buy_weapons"  # not again from the same square
    p.errands.clear()
    moved = p.now(replace(v, at=Spot(0, v.at.x + 1, v.at.y)), full)
    assert (moved.way, moved.spot) == ("buy_weapons", first.spot)


def test_a_hunt_that_failed_beside_a_healer_is_set_aside_there(p, full):
    """It was done at the healer's square; the book holds the town's gate."""
    v = view(dead=(0,), gold=120)
    first = p.now(v, full)
    p.over("failed", v, full, 10)
    e = p.now(v, full)
    assert e.way == "hunt"
    assert p.costs.gate(e.spot) != p.costs.gate(first.spot)


def test_an_errand_over_its_budget_fails(p, full):
    v = view(gold=600)
    e = p.now(v, full)
    travel = p.costs.travel(v.at, e.spot)
    assert e.budget == max(200, 4 * (travel + p.costs.do("town", 1)))
    p.tick(e.budget)
    assert p.now(v, full) is e
    p.tick(1)
    later = p.now(v, full)
    assert later is not e and (later.way, later.spot) != (e.way, e.spot)


def test_a_small_errand_has_two_hundred_steps(t, c, full):
    e = Planner(t, costing(c, fountain=12)).now(hurt_by_a_fountain(), full)
    assert (e.way, e.steps, e.budget) == ("fountain", 16, BUDGET_LEAST)


def test_a_waiting_errand_whose_way_has_closed_fails(t, c, full):
    """Gold only by raids: when one dies on it, the buying has no way left,
    and the party does not stay behind it."""
    gold = replace(t.needs["gold"], ways=("raid_short",))
    p = Planner(replace(t, needs={**t.needs, "gold": gold}), c)
    v = replace(grown(level=6, marks=(), torches=TORCHES), members=view(levels=(6,) * 4).members)
    p.now(v, full)
    assert ways(p) == ["buy_weapons", "raid_short"]
    p.over("failed", v, full, 10)
    for _ in range(6):  # the other dungeons
        assert p.now(v, full).way == "raid_short"
        p.over("failed", v, full, 10)
    e = p.now(v, full)
    assert "buy_weapons" not in ways(p) and e.way == "hunt"


def test_with_every_way_set_aside_there_is_still_a_hunt(p):
    """A new game's book at level 1: nothing is open, not even finding out.
    A ship to look over the sea with is hunted for along the coast; then each
    hunting ground once, the nearest first; then on the spot."""
    v, book = view(), fill.new()
    grounds = sorted(book.spots("ground"), key=lambda ground: p.costs.travel(v.at, ground))
    for spot in (*book.spots("coast"), *grounds, v.at, v.at):
        e = p.now(v, book)
        assert (e.way, e.spot, e.out) == ("hunt", spot, True)
        p.over("failed", v, book, 10)


@pytest.mark.parametrize("result", ("doen", "", None))
def test_an_errand_ends_done_or_failed_and_nothing_else(p, full, result):
    v = view(gold=600)
    e = p.now(v, full)
    with pytest.raises(ValueError, match="done or failed"):
        p.over(result, v, full, 100)
    assert p.errands == [e] and e.spent == 0


def test_nothing_is_over_before_it_is_begun(p, full):
    with pytest.raises(ValueError, match="no errand"):
        p.over("done", view(), full, 100)
    assert p.to_dict()["clock"] == 0


def test_a_way_with_no_place_is_set_aside_where_the_party_stood(t, c, full):
    """Ships are captured anywhere."""
    p, v = Planner(capturing(t), c), short_of_a_ship()
    assert p.now(v, full).way == "capture"
    p.over("failed", v, full, 10)
    assert p.now(v, full).way != "capture"
    p.errands.clear()
    assert p.now(replace(v, at=Spot(0, 30, 20)), full).way == "capture"


def test_a_closed_way_does_not_shut_what_waited_for_it(t, c, full):
    """No ship to be had here, so no Ambrosia; but the whirlpool did
    nothing wrong, and a little farther on both are asked for again."""
    p, v = Planner(capturing(t), c), replace(short_of_a_ship(), gold=5000)
    for step in range(12):
        v = replace(v, at=Spot(0, 20 + 3 * step, 20))
        assert p.now(v, full).way == "capture" and ways(p)[0] == "ambrosia_stats", step
        p.over("failed", v, full, 20)
        assert "ambrosia_stats" not in (p.now(v, full).way, *ways(p))  # not on this square
        p.errands.clear()


@pytest.mark.parametrize(
    "place, gold, first",
    [(None, 460, "buy_torches"), ("healer", 460, "buy_torches"), ("oracle", 610, "pub_line")],
    ids=("no place", "a place", "a place not known"),
)
def test_a_waiting_way_that_closed_is_not_offered_again_on_the_spot(t, c, full, place, gold, first):
    """The rest before the trip, made to want torches here, costs more than
    it was given, and no gold can be earned. The trip goes on without it, but
    it is open again a step away."""
    fire, rest = t.ways["touch_fire"], t.ways["rest_heal"]
    more = {
        "touch_fire": replace(fire, pack=(Ask("hp"), Ask("keys", KEYS))),
        "rest_heal": replace(rest, spot=place, pack=(*rest.pack, Ask("torches", 40))),
        "pay_heal": replace(t.ways["pay_heal"], cost="ambrosia"),  # the dearer way
    }
    needs = {
        **t.needs,
        "gold": replace(t.needs["gold"], ways=()),
        "learn": replace(t.needs["learn"], ways=("pub_line",)),
        "hp": replace(t.needs["hp"], ways=("rest_heal", "pay_heal")),
    }
    book = Book()
    for fact in FACTS:
        book.learn(fact)
    for kind in ("town", "rod:fire", "healer", "guild", "pub"):
        book.add(kind, full.spots(kind)[0])
    p = Planner(replace(t, needs=needs, ways={**t.ways, **more}), costing(c, ambrosia=9000))
    v = replace(hurt_by_a_fountain(1), at=Spot(0, 49, 34), gold=gold, keys=0)
    p.now(v, book)
    assert ways(p) == ["touch_fire", "rest_heal", first]
    v = replace(v, torches=0, keys=5)
    p.over("done", v, book, 100)
    p.now(v, book)
    assert ways(p) == ["touch_fire", "pay_heal"]
    p.errands.clear()
    p.now(replace(v, at=Spot(0, 49, 35)), book)
    assert ways(p) == ["touch_fire", "rest_heal", first]


def test_gates_come_before_the_shopping(t, c, full):
    """The ship before the food for the voyage, though food is short too."""
    p = Planner(capturing(t), c)
    p.now(everyone(short_of_a_ship(), food=90), full)
    assert ways(p) == ["ambrosia_stats", "capture"]


def test_an_errand_keeps_the_place_it_was_given(p, full):
    """A nearer shop is no reason to change it."""
    v = view(gold=0)
    p.now(v, full)
    assert ways(p) == ["buy_weapons", "hunt"]
    shop = p.errands[0].spot
    far = replace(v, gold=400, at=Spot(0, *p.costs.gate(Spot(8, 0, 0))))
    p.over("done", far, full, 100)
    e = p.now(far, full)
    assert (e.way, e.spot) == ("buy_weapons", shop)
    assert Planner(p.tree, p.costs).now(far, full).spot != shop


def test_the_budget_is_for_the_place_it_is_done_at(p, full):
    """The hunt on the ground nearest the healer, from the far side of the
    land: not the ground nearest the party."""
    book = fill.new()
    book.add("town", Spot(0, 49, 58))
    book.add("town", Spot(0, *YEW_GATE))
    book.add("healer", Spot(YEW, 48, 10))
    v = view(dead=(0,), at=Spot(0, 49, 50))
    e = p.now(v, book)
    assert (e.way, e.spot) == ("hunt", nearest_ground(p, book, Spot(0, *YEW_GATE)))  # by Yew's gate
    assert e.spot != min(book.spots("ground"), key=lambda ground: p.costs.travel(v.at, ground))
    assert e.budget == 4 * (p.costs.travel(v.at, e.spot) + p.costs.do("hunt", 1))


def test_an_emergency_looks_for_no_place_among_the_errands_it_interrupted(p, full):
    """Gear was to be bought in a town with a grocer; the party is at Yew's."""
    p.now(view(), full)
    town = p.errands[0].spot.map_id
    assert ways(p) == ["buy_weapons", "hunt"] and town in services.GROCERS and town != YEW
    e = p.now(view(food=(10,) * 4, gold=1000, at=Spot(0, *YEW_GATE)), full)
    assert (e.way, e.spot.map_id) == ("grocer", YEW)


def test_old_set_asides_are_forgotten(p, full):
    v = view(gold=600)
    p.now(v, full)
    p.over("failed", v, full, 10)
    p.now(v, full)
    assert len(p.to_dict()["aside"]) == 1
    p.tick(2000)
    p.over("failed", v, full, 0)
    assert len(p.to_dict()["aside"]) == 1


def test_steps_counted_on_an_errand_that_waits_cannot_hold_the_party_up(t, c, full):
    """Ticks between two errands go to the one now on top. Here they are
    within what it had from afar, and over what it has at its door."""
    p, v = Capped(t, c), view()
    p.now(v, full)
    assert ways(p) == ["buy_weapons", "hunt"]
    waiting = p.errands[0]
    first = waiting.spot
    near = replace(v, gold=400, at=Spot(0, *c.gate(first)))
    p.over("done", near, full, 100)
    p.tick(waiting.budget)
    e = p.now(near, full)
    assert waiting.out and waiting.spent > waiting.budget
    assert (e.way, e.spent) == ("buy_weapons", 0) and e.spot != first


# --- emergencies ------------------------------------------------------------------


def test_a_way_out_that_failed_is_open_again_once_the_party_has_moved(p, full):
    dark = view(signals=frozenset({"dark"}), at=Spot(FIRE, 3, 3, 4))
    assert p.now(dark, full).way == "leave"
    p.over("failed", dark, full, 10)
    assert p.now(dark, full).emergency is None  # not offered again on the spot
    for at in (Spot(FIRE, 3, 3, 3), Spot(FIRE + 1, 3, 3, 4)):
        p.errands.clear()
        e = p.now(replace(dark, at=at), full)
        assert (e.way, e.emergency) == ("leave", "no_light")


def chest_in_sight(tolls=None, **kw):
    """A chest in sight on Sosaria, out of every shot's reach unless
    ``tolls`` say what it may cost."""
    return everyone(view(signals=frozenset({"chest"}), at=Spot(0, 30, 30), tolls=tolls or {}), **kw)


def trap(v, disarm=20):
    """The chest's trap as the game's odds price it for the living of ``v``,
    opened by the first of them, who dodges ``disarm`` times in 256."""
    return {"chest_trap": risk.trap([m.hp for m in v.members if m.alive], 0, disarm)}


SHOOTER = frozenset({"shooter"})
TWO_SHOTS = risk.two_shots()  # more hit points than two shots can take


def sound(**kw):
    """A party two shots can't kill: at level 2 or more, with all its hit points."""
    v = view(**kw)
    full = (max_hp_at(max(2, m.level)) for m in v.members)
    return replace(v, members=tuple(replace(m, level=max(2, m.level), max_hp=hp, hp=hp) if m.alive else m for m, hp in zip(v.members, full)))


@pytest.mark.parametrize("kw", [{}, {"gold": 600}, {"levels": (20,) * 4, "gold": 3000}])
def test_a_shooter_it_can_get_at_is_engaged_whatever_the_errand(p, full, kw):
    """THE USER'S RULE (2026-12-23): "reachable, firing monster in sight,
    ENGAGE [if no emergency]". It is prey, no hazard: never go back to
    walking round it, or to looking ahead at its shots. The errand goes on after."""
    p.now(sound(**kw), full)
    were = ways(p)
    e = p.now(sound(**kw, signals=SHOOTER), full)
    assert (e.way, e.emergency) == ("engage", "shooter") and ways(p) == [*were, "engage"]
    p.over("done", sound(**kw), full, 5)
    p.now(sound(**kw), full)
    assert ways(p) == were


@pytest.mark.parametrize("hp, engaged", [(TWO_SHOTS, True), (TWO_SHOTS - 1, False), (max_hp_at(1), False)])
def test_healthy_for_a_shooter_is_more_hit_points_than_two_shots_can_take(p, full, hp, engaged):
    """Measured (the user, 2026-12-25: "seems like something we could
    simulate/measure"): a shot takes the same from a member of any level, so
    a quarter of one's own hit points is 38 for a new Cleric and no health at
    all. In 2,887 walks up to a shooter, 8 of the 9 with a death began with a
    member under 150, and no walk drew more than two volleys but 26. So the
    line is in hit points, from the game's own shots: everyone living with
    more than two can take. A new party has 150 each: it is not sent. Below
    the line the party does what it did when it was not healthy: its errand."""
    assert p.tree.needs["shot_proof"].test == Test("hp", TWO_SHOTS, "living") and TWO_SHOTS == 2 * max(SURFACE_HITS) + 1
    weak = replace(sound(), members=tuple(replace(m, hp=hp if i == 2 else m.hp) for i, m in enumerate(sound().members)))
    p.now(weak, full)
    were = ways(p)
    e = p.now(replace(weak, signals=SHOOTER), full)
    assert (e.emergency == "shooter") == engaged and ways(p) == [*were, *(["engage"] if engaged else [])]


def test_the_line_for_a_shooter_is_for_the_living(p, full):
    """A death is an emergency of its own, above the shooter."""
    assert measure(sound(dead=(2,)), p.tree.needs["shot_proof"].test)


@pytest.mark.parametrize("other", ["chest", "gate"])
def test_the_shooter_comes_before_the_chest_and_the_gate(p, full, other):
    v = replace(chest_in_sight(can_open=True, mp=5, max_mp=20, level=2, max_hp=max_hp_at(2), hp=TWO_SHOTS), signals=frozenset({other, "shooter"}))
    assert p.now(v, full).way == "engage"


@pytest.mark.parametrize("kw, emergency", [
    ({"hp": (150, 10, 150, 150)}, "dying"), ({"dead": (1,)}, "death"),
])  # fmt: skip
def test_an_emergency_comes_before_the_shooter(p, full, kw, emergency):
    p.now(view(**kw, gold=2000, signals=SHOOTER), full)
    assert "engage" not in ways(p) and p.errands[0].emergency == emergency


def test_a_starving_party_two_shots_cant_kill_goes_for_the_shooter_first(p, full):
    """Random-ish 39 (proposed, 2026-12-26): hunger waits a thousand steps, the shooter fires now."""
    hungry = replace(sound(), members=tuple(replace(m, food=5) for m in sound().members), signals=SHOOTER)
    e = p.now(hungry, full)
    assert (e.way, e.emergency) == ("engage", "shooter")


@pytest.mark.parametrize("mp", (0, 50, None))
def test_a_poisoned_party_goes_for_the_shooter_first_and_is_cured_after(p, full, mp):
    """The user, 2026-12-29: "they need to eliminate a worse threat than the
    slow poison". Waiting for the cure's magic, about to cast it or on the
    way to a healer; but not with somebody near death, nor whom two shots could kill."""
    calm = poisoned(sound(gold=600))
    cures = dict(can_cure=True, mp=mp, max_mp=50, poisoned=False) if mp is not None else {}
    calm = replace(calm, members=(*calm.members[:3], replace(calm.members[3], **cures)))
    e = p.now(calm, full)
    assert e.emergency == (None if mp == 0 else "poisoned"), e  # without the magic it goes on, till that is back
    were = ways(p)
    seen = replace(calm, signals=SHOOTER)
    e = p.now(seen, full)
    assert (e.way, e.emergency) == ("engage", "shooter") and ways(p) == [*were, "engage"]
    p.over("done", calm, full, 5)
    p.now(calm, full)
    assert ways(p) == were
    for hp, max_hp in ((TWO_SHOTS - 1, TWO_SHOTS), (TWO_SHOTS, 9 * TWO_SHOTS)):
        weak = replace(seen, members=(replace(seen.members[0], hp=hp, max_hp=max_hp), *seen.members[1:]))
        q = Planner(p.tree, p.costs)
        q.now(weak, full)
        assert "engage" not in ways(q)


@pytest.mark.parametrize("poisoned, food", [((1, 2), 150), ((1, 2), 30), ((), 30)])
def test_nor_is_it_engaged_in_one_the_party_can_do_nothing_about(p, full, poisoned, food):
    """Discovery seed 28: poisoned, two near death, no gold and no magic: it
    went for the pirate all the same, and was shot. The user: "ENGAGE [if no emergency]"."""
    v = view(hp=(150, 10, 150, 150), food=(food,) * 4, gold=0, signals=SHOOTER)
    v = replace(v, members=tuple(replace(m, poisoned=i in poisoned) for i, m in enumerate(v.members)))
    p.now(v, full)
    assert "engage" not in ways(p)


def test_a_chest_in_sight_is_opened_with_the_spell(p, full):
    v = chest_in_sight(can_open=True, mp=5, max_mp=20)
    e = p.now(v, full)
    assert (e.way, e.emergency) == ("cast_open", "chest")


def test_for_the_spell_the_party_rests_first(p, full):
    """A pass with a named end: the spell's magic."""
    v = chest_in_sight(can_open=True, mp=0, max_mp=20)
    e = p.now(v, full)
    assert (e.way, e.need, e.emergency, ways(p)) == ("rest_by_chest", "open_mp", "chest", ["cast_open", "rest_by_chest"])
    assert e.amount == Spell.APPAR_UNEM.cost


def test_never_a_rest_for_it_in_a_shots_reach(p, full):
    """The shooter can't be got at (it would be fought first): the rest for the spell steps out of
    reach first."""
    v = replace(chest_in_sight(can_open=True, mp=0, max_mp=20), signals=frozenset({"chest", "in_reach"}))
    p.now(v, full)
    assert ways(p) == ["cast_open", "rest_by_chest", "step_out"]


@pytest.mark.parametrize("hp, opened", [(150, True), (86, True), (80, True), (60, False), (40, False)])
def test_by_hand_with_no_caster_when_the_trap_may_cost_less_than_the_chest_brings(p, full, hp, opened):
    """Weighed, not walled: the trap's toll by the game's odds, against the
    gold a chest opened by hand brings."""
    v = chest_in_sight(hp=hp)
    v = replace(v, tolls=trap(v))
    e = p.now(v, full)
    assert (v.tolls["chest_trap"] < chest_gold_hand()) == opened and (e.way == "open_by_hand") == opened
    if not opened:
        assert e.emergency is None  # not opened, and nothing waits for it


def test_a_fed_hurt_party_leaves_the_chest(p, full):
    """No need of its gold: the bomb's chance is not worth it."""
    v = chest_in_sight(hp=40)
    e = p.now(replace(v, tolls=trap(v)), full)
    assert e.emergency is None and "open_by_hand" not in ways(p)


def test_a_starving_party_opens_a_chest_by_hand_though_hurt(p, full):
    """Opening it could kill everybody; not opening it will, by starvation
    (the user). Nobody is above the bomb's most, and there is no gold for food."""
    v = chest_in_sight(hp=40, food=0)
    v = replace(v, tolls=trap(v))
    assert not risk.worth(v.tolls["chest_trap"], chest_gold_hand())
    e = p.now(v, full)
    assert (e.way, e.need, e.emergency) == ("open_by_hand", "gold", "starving")


def test_a_starving_party_with_a_spent_caster_opens_by_hand(p, full):
    """The spell wants a rest for its magic and a rest wants food: with
    neither, nor the gold for the food, the best at it opens the chest by
    hand (the user, watching seed 1080: "the best g-etter should be taking
    the risk since we're starving to death"). Fed, or with the magic, or
    with the gold for the food, it is the spell's."""
    spent = chest_in_sight(hp=40, food=0, can_open=True, mp=0, max_mp=20)
    spent = replace(spent, tolls=trap(spent))
    e = p.now(spent, full)
    assert (e.way, e.need, e.emergency) == ("open_by_hand", "gold", "starving")
    for other in (everyone(spent, food=150), everyone(spent, mp=20), replace(spent, gold=600)):
        q = Planner(p.tree, p.costs)
        q.now(other, full)
        assert "open_by_hand" not in ways(q), ways(q)


def test_too_poor_to_raise_its_dead_a_party_with_a_spent_caster_opens_by_hand(p, full):
    """With someone dead, no gold and no magic, it goes for the chest in sight
    (the user, 2026-12-26). With the magic it is the spell's, and with nobody
    dead it rests for it."""
    spent = replace(chest_in_sight(can_open=True, mp=0, max_mp=20), gold=0)
    spent = replace(spent, tolls=trap(spent))
    dead = replace(spent, members=(*spent.members[:3], replace(spent.members[3], alive=False, hp=0)))
    e = p.now(dead, full)
    assert (e.way, e.need, e.emergency) == ("open_by_hand", "gold", "death")
    for other in (spent, replace(dead, members=(replace(dead.members[0], mp=20), *dead.members[1:]))):
        q = Planner(p.tree, p.costs)
        q.now(other, full)
        assert "cast_open" in ways(q) and "open_by_hand" not in ways(q), ways(q)


@pytest.mark.parametrize("danger", ("starving", "poisoned", "death"))
@pytest.mark.parametrize("way, caster", [("open_by_hand", False), ("cast_open", True)])
def test_a_chest_gold_needed_by_a_danger_is_not_left(p, full, danger, way, caster):
    """A chest waits only for real danger, and not even then when its gold
    is what the danger needs (the user, 2026-12-19): here it lies across a
    shooter's line, which a party in no danger does not walk for it."""
    calm = chest_in_sight(tolls={"chest_walk": 400}, can_open=caster, mp=20, max_mp=20)
    assert not {"cast_open", "open_by_hand"} & {p.now(calm, full).way, *ways(p)}
    plights = {
        "starving": everyone(calm, food=0),
        "poisoned": poisoned(calm),
        "death": replace(calm, members=(*calm.members[:3], replace(calm.members[3], alive=False))),
    }
    q = Planner(p.tree, p.costs)
    e = q.now(plights[danger], full)
    assert (e.way, e.need, e.emergency) == (way, "gold", danger)
    assert healer_prices()[CURE] > calm.gold


@pytest.mark.parametrize("danger, toll, taken", [
    ("poisoned", 400, True),  # one poisoned: their death would cost a raising, 500
    ("poisoned", 600, False),  # the walk may cost more than the poison would
    ("death", 600, False),  # the dead member's raising is 500 whether it waits or not
    ("starving", 600, True),  # all four would die, and the game with them
    ("starving", 6999, True),
    ("starving", 7000, False),  # four raisings and the game: nothing is worth more
])
def test_a_danger_is_worth_what_it_costs_unmet(p, full, danger, toll, taken):
    """In an emergency that needs the chest's gold, the toll is weighed
    against what the emergency costs if it is not met, by the same prices:
    a raising for each member who would die or stays dead, and the game if
    nobody is left. A near-certain wipe is never walked into for a cure."""
    calm = chest_in_sight(tolls={"chest_walk": toll})
    plights = {
        "starving": everyone(calm, food=0),
        "poisoned": poisoned(calm),
        "death": replace(calm, members=(*calm.members[:3], replace(calm.members[3], alive=False))),
    }
    v = plights[danger]
    stakes = {"poisoned": healer_prices()[RAISE], "death": healer_prices()[RAISE]}
    stakes["starving"] = (4 + risk.LOST_IN_RAISINGS) * healer_prices()[RAISE]
    off = next(e.off for e in p.tree.emergencies if e.id == danger)
    assert unmet(v, off) == stakes[danger]
    p.now(v, full)
    assert ("open_by_hand" in ways(p)) == taken, ways(p)


@pytest.mark.parametrize("toll, way", [(0, "cast_open"), (400, "grocer")])
def test_a_few_gold_short_of_the_food_it_leaves_a_chest_that_risks_more_than_it_brings(p, full, toll, way):
    """Seed 176 at level 6 (2026-12-21): 8 gold short of the grocer's bill,
    it left a safe square for a chest in a pirate's line, and two died. It
    buys what its gold reaches."""
    v = chest_in_sight(tolls={"chest_walk": toll}, can_open=True, mp=20, max_mp=20, food=24)
    v = replace(v, gold=100)
    e = p.now(v, full)
    assert (e.way, e.emergency) == (way, "starving"), ways(p)


def test_a_danger_that_does_not_need_its_gold_leaves_a_dear_chest(p, full):
    """Poisoned, with the gold for the cure: the chest across the line waits."""
    v = replace(poisoned(chest_in_sight(tolls={"chest_walk": 400})), gold=healer_prices()[CURE])
    e = p.now(v, full)
    assert e.emergency == "poisoned" and not {"cast_open", "open_by_hand"} & set(ways(p))


@pytest.mark.parametrize("at, hp, can, first", [
    (Spot(17, 5, 5, 3), 26, True, None),  # carried through the chests
    (Spot(17, 5, 5, 3), 24, True, "dying"),  # near death: healed, like anybody
    (Spot(17, 5, 5, 3), 100, False, "poisoned"),  # nobody has the magic for the cure: it can't wait for the way out
    (Spot(0, 30, 30), 100, True, "poisoned"),  # out again: whoever is left poisoned is cured
])
def test_below_ground_poison_waits_for_the_way_out(p, at, hp, can, first):
    """The user, 2026-12-25: \"blow through them chests and cure anybody
    who's left poisoned at the end\". Near death there, the magic goes to
    heals: spent on the cure of one member of four, five died."""
    v = poisoned(view(at=at, gold=600))
    v = replace(v, members=tuple(replace(m, hp=hp if m.poisoned else 100, max_hp=100) for m in v.members))
    healer = replace(v.members[3], can_cure=can, can_heal=True, mp=35, max_mp=50)
    e = p.now(replace(v, members=(*v.members[:3], healer)), no_fountains())
    assert e.emergency == first and (first != "dying" or e.way == "cast_heal"), e


@pytest.mark.parametrize("mp, drinks", [(35, False), (0, True)])
def test_below_ground_a_known_cure_fountain_is_gone_to_when_it_is_the_cheapest_cure(p, full, mp, drinks):
    """The user, 2026-12-25: \"don't forget them cure fountains when they're
    known\". With the magic in hand the cast on the way out costs less."""
    near = min(full.spots("fountain:cure"), key=lambda s: s.z)
    v = poisoned(view(at=near, gold=600, torches=9))
    v = replace(v, members=(*v.members[:3], replace(v.members[3], can_cure=True, mp=mp, max_mp=50, poisoned=False)))
    e = p.now(v, full)
    assert (e.way == "cure_fountain" and e.emergency == "poisoned_by_fountain") == drinks, e


@pytest.mark.parametrize("across, looked", [(8, False), (0, True)])
def test_a_way_to_a_cure_fountain_is_worked_out_only_if_it_may_cost_less_than_the_cast(p, across, looked):
    """Asked at every step while the poison is carried. Here the magic for
    the cast is back in a few turns: more than a drink takes, and fewer than
    the crow flies to a fountain on the level's other side."""
    book, walked = no_fountains(), []
    book.add("fountain:cure", near := Spot(14, 5, 5, 3))
    at = Spot(near.map_id, (near.x + across) % 16, (near.y + across) % 16, near.z)
    v = poisoned(view(at=at, gold=600, torches=9, below=lambda s: walked.append(s) or 30))
    v = replace(v, members=(*v.members[:3], replace(v.members[3], can_cure=True, mp=33, max_mp=50, poisoned=False)))
    e, cast = next(e for e in p.tree.emergencies if e.best), p.tree.ways["cast_cure"]
    p._look(v, book)
    assert p.costs.do("fountain", 1) < p._plan(cast, Ask("cured"), frozenset(), 600, e).cost < 16
    assert not walked  # the price of a rest asks for no way either
    assert p._relief(e) is None and bool(walked) == looked


@pytest.mark.parametrize("mp", (0, 20))
@pytest.mark.parametrize("trap, way", [(5, "open_by_hand"), (5000, "cast_open")])
def test_below_ground_by_hand_while_the_trap_may_cost_less_than_the_chest_brings(p, full, trap, way, mp):
    """The user, 2026-12-25: the Thief opens a dungeon's chests, and the
    Cleric's magic is kept. One too dangerous by hand is still the spell's."""
    v = replace(chest_in_sight(tolls={"chest_trap": trap}, can_open=True, mp=mp, max_mp=20), at=Spot(17, 5, 5, 1))
    p.now(v, full)
    assert ways(p)[0] == way


def test_never_by_hand_outside_while_someone_living_can_cast_it(p, full):
    v = chest_in_sight()
    v = replace(v, members=(replace(v.members[0], can_open=True, max_mp=20), *v.members[1:]))
    assert p.now(v, full).way != "open_by_hand"
    dead = replace(v, members=(replace(v.members[0], alive=False), *v.members[1:]))
    assert p.now(dead, full).way != "cast_open"


def test_a_chest_spell_that_failed_is_cast_again(p, full):
    """One time in four the spell fails and the chest stays: the same need
    is met again, the cast or a rest for it, with nothing counted."""
    v = chest_in_sight(can_open=True, mp=10, max_mp=20)
    assert p.now(v, full).way == "cast_open"
    v = everyone(v, mp=5)
    p.over("done", v, full, 1)
    assert p.now(v, full).way == "cast_open"
    v = everyone(v, mp=0)
    p.over("done", v, full, 1)
    p.now(v, full)
    assert ways(p) == ["cast_open", "rest_by_chest"]


def test_emergencies_do_not_take_turns(p, full):
    v = replace(poisoned(view(food=(10,) * 4)), at=Spot(0, *YEW_GATE))
    served, taken = [], []
    for _ in range(20):
        e = p.now(v, full)
        if not e.emergency:
            break
        served.append(e.emergency)
        taken.append(e.way)
        v = outcome(e, v, p.tree, p.costs)
        p.over("done", v, full, 100)
    n = served.count("poisoned")  # poison first, then food
    assert served == ["poisoned"] * n + ["starving"] * (len(served) - n)
    assert 0 < n < len(served) < 20
    assert taken[n - 1] in p.tree.needs["cured"].ways and taken[-1] == "grocer"


def test_only_a_higher_emergency_interrupts(p, full):
    v = view(food=(10,) * 4, dead=(3,))
    p.now(v, full)
    assert {e.emergency for e in p.errands} == {"starving"}
    p.now(poisoned(v), full)  # poison first: the higher
    # The cure is to be paid for: no fountain is open with someone dead.
    assert [e.emergency for e in p.errands] == ["starving", "starving", "poisoned", "poisoned"]
    p2 = Planner(p.tree, p.costs)
    p2.now(poisoned(v), full)
    p2.now(v, full)  # cured in between: the food is lower, and waits
    assert {e.emergency for e in p2.errands} == {"poisoned"}


@pytest.mark.parametrize("carried", (1, 24, 60, 150))
def test_the_living_go_for_food_whatever_the_dead_carry(p, full, carried):
    """Someone died with their rations, or a scrap of them: under 25 the
    living starve all the same."""
    v = view(food=(STARVING - 1,) * 3 + (carried,), dead=(3,), gold=600)
    errand = p.now(v, full)
    assert errand.emergency == "starving" and "food" in p.tree.ways[errand.way].yields, errand


def test_a_dry_party_at_level_six_goes_to_the_fountain_then_back(p, full):
    v = replace(grown(level=6, marks=(), mp=(0,) * 4, max_mp=(30,) * 4), at=Spot(PERINIAN, 4, 3, 1))
    v = everyone(v, can_heal=True)
    mark = p.now(v, full)
    assert (mark.way, mark.out) == ("touch_kings", True)
    hurt = replace(v, members=(*v.members[:3], replace(v.members[3], hp=30)))
    e = p.now(hurt, full)
    assert (e.way, e.spot, e.emergency) == ("fountain", Spot(PERINIAN, 1, 1, 1), "dying")
    healed = outcome(e, hurt, p.tree, p.costs)
    p.over("done", healed, full, 20)
    assert p.now(healed, full) is mark


def test_an_interrupted_errand_is_not_weighed_again(p, full):
    """The emergency, met where it set in, leaves it with no gold, torches or
    food for the trip; it goes on all the same, with the steps it had spent."""
    v = grown(level=6, marks=(), gold=300)
    mark = p.now(v, full)
    p.tick(40)
    sick = poisoned(v)
    e = p.now(sick, full)
    assert (e.emergency, ways(p)) == ("poisoned", ["touch_kings", e.way])
    v = replace(outcome(e, sick, p.tree, p.costs), gold=0, torches=0, at=v.at)
    v = everyone(v, food=30, hp=60)
    p.over("done", v, full, 100)
    assert p.now(v, full) is mark and mark.spent == 40


@pytest.mark.parametrize("kind, way", [
    ("untalked", "talk"), ("locked", "talk_locked"), ("unexplored", "explore_dungeon"), ("undelved", "explore_depths"),
])
def test_where_a_clue_sends_the_party_comes_before_what_is_nearer(p, kind, way):
    """The user, 2026-12-28: to the castle for the jester, to the dungeon of
    its name for a Mark or the Time Lord. It only says which of them is the
    first: finding out costs what it costs, and the other ways stay open."""
    near, far = Spot(0, 46, 7), Spot(0, 58, 30)
    book = discovery_book()
    for spot in (near, far):
        book.add(kind, spot)
    v = grown(marks=("kings",), gold=3000, at=near)
    p._look(v, book)
    assert p._look_at(p.tree.ways[way], "learn").spot == near
    other = p._choose(Ask("learn"), frozenset(), v.gold, None)
    book.add("told", far)
    p._look(v, book)
    look = p._look_at(p.tree.ways[way], "learn")
    assert look.spot == far and near in look.free
    if other.way != way:
        assert p._choose(Ask("learn"), frozenset(), v.gold, None)[:2] == other[:2]


@pytest.mark.parametrize("marks, level", [(("kings",), 14), ((), 3)])
def test_told_where_dawn_is_the_party_goes_there_before_it_asks_on(p, full, marks, level):
    """The user, 2026-12-30: it went on buying lines from the oracles to find
    out about the Exotics, when the jester had told it where Dawn was. And
    2026-12-31: it knows of nobody there, so it goes as it is, at any level.
    Only with the wizard seen there does it get ready for him."""
    book = discovery_book()
    book.facts |= {"exotics", "dawn", "mark_kings"}
    book.add("oracle", full.spots("oracle")[0])
    book.add("dawn", DAWN_SPOT)
    v = grown(level=level, marks=marks, gold=400, ship=True)
    p.now(v, book)
    assert p.errands[0].way == "dig_weapon" and p.errands[1].way != "visit_dawn"  # heard of, no more
    p.errands.clear()
    book.learn("dawn_where")
    p.now(v, book)
    assert ways(p) == ["dig_weapon", "visit_dawn"]
    p.errands.clear()
    book.cross_off("dawn", DAWN_SPOT)
    book.add("walled_in", DAWN_SPOT)
    p.now(v, book)
    assert ways(p)[:2] == ["dig_weapon", "dawn_wizard"] and len(p.errands) > 2  # the powders, or its gates first
    p.errands.clear()
    book.cross_off("walled_in", DAWN_SPOT)  # there is no more to hear there
    p.now(v, book)
    assert not {"visit_dawn", "dawn_wizard"} & set(ways(p)) and p.errands[1].need == "learn"


def test_with_no_way_to_dawn_the_party_finds_out_elsewhere(p, full):
    """Set aside there, as after a failure, it is a way like the others."""
    book = discovery_book()
    book.facts |= {"exotics", "dawn", "dawn_where", "mark_kings"}
    book.add("dawn", DAWN_SPOT)
    v = grown(level=14, gold=3000, powders=3, ship=True)
    assert p.now(v, book).way == "visit_dawn"
    p.over("failed", v, book, 100)
    p.now(v, book)
    assert "visit_dawn" not in ways(p) and p.errands[1].need == "learn"


@pytest.mark.parametrize("way, kind, crossed", [
    ("talk_locked", "locked", False), ("dawn_wizard", "walled_in", True),
])  # fmt: skip
def test_an_errand_interrupted_in_the_open_is_packed_again_from_another_map(p, full, way, kind, crossed):
    """One rule for every map, Sosaria too: from the healer's in a town it is
    at its door again. Round 1's finding: a visit behind locked doors, called
    off between two of them, went on with the keys it had left. And one whose
    spot is crossed off by then, as Dawn's is when the wizard is heard, is over."""
    book, v = discovery_book(), grown(level=6, marks=(), gold=3000, keys=1, powders=0)
    spot = book.spots("town")[0]
    book.add(kind, spot)
    book.add("healer", full.spots("healer")[0])
    book.add("guild", full.spots("guild")[0])
    assert p.now(v, book).need == "learn" and len(p.errands) > 1
    parent = p.errands[-2]
    visit = p.errands[-1] = Errand(way, "learn", spot, 1653, spent=40, out=True)
    assert p.now(v, book) is visit
    e = p.now(poisoned(v), book)
    assert (visit.inside, e.way, e.emergency) == (0, "pay_cure", "poisoned") and e.spot.map_id != 0
    if crossed:
        book.cross_off(kind, spot)
    healed = replace(v, at=e.spot)
    p.over("done", healed, book, 100)
    e = p.now(healed, book)
    assert p.errands[0].way == parent.way
    if crossed:
        assert way not in ways(p)
    else:
        again = p.errands[1]
        assert (again.way, again.spot, again.spent, again.out) == (way, spot, 40, False) and again is not visit
        assert e.way == "buy_keys"


def test_an_errand_interrupted_in_the_open_is_not_packed_again(p, full):
    """A chest in sight on the way to Ambrosia, with food and keys already
    used. The old autoplay turned back for them when it was shot at, set
    out, and was shot at again."""
    v = seafarer(gold=AMBROSIA_GOLD)
    trip = p.now(v, full)
    v = replace(everyone(v, food=120), keys=5, gold=4000, at=Spot(0, 50, 40))
    chest = replace(v, signals=frozenset({"chest"}))
    for _ in range(3):
        assert p.now(chest, full).emergency == "chest"
        p.over("done", v, full, 1)
        assert p.now(v, full) is trip and trip.out


def test_an_errand_interrupted_in_its_place_goes_on_there(p, full):
    """Half the gold is spent; a member is poisoned and cured on the spot.
    And later the party comes out, its errand not yet over."""
    v = seafarer(gold=AMBROSIA_GOLD)
    trip = p.now(v, full)
    there = replace(everyone(v, food=90, can_cure=True, mp=50, max_mp=50), gold=2000, at=Spot(AMBROSIA, 30, 30))
    assert p.now(poisoned(there), full).way == "cast_cure"
    p.over("done", there, full, 6)
    assert p.now(there, full) is trip and trip.out
    assert p.now(replace(there, at=Spot(0, 47, 17)), full) is trip and trip.out


@pytest.mark.parametrize("load", (False, True))
def test_an_errand_is_packed_again_when_the_party_has_left_the_place(p, full, load):
    """Starving in a dungeon, then, at the grocer's, poisoned as well: it is
    still the dungeon that it was interrupted in."""
    v = grown(level=6, marks=(), gold=1000)
    mark = p.now(v, full)
    p.tick(40)
    inside = replace(v, torches=0, at=Spot(PERINIAN, 4, 3, 1))
    e = p.now(everyone(inside, food=10), full)
    assert (e.way, e.emergency) == ("grocer", "starving")
    if load:
        p = saved(p)
    town = replace(everyone(inside, food=60), at=e.spot)
    p.over("done", town, full, 100)
    assert p.now(poisoned(town), full).emergency == "poisoned"
    p.over("done", town, full, 100)
    e = p.now(town, full)
    assert ways(p) == ["touch_kings", e.way] and e.way in ("buy_torches", "grocer")
    assert (p.errands[0].spot, p.errands[0].spent, p.errands[0].out) == (mark.spot, 40, False)


@pytest.mark.parametrize("gold, dead, amount", [
    (4000, (), 800),  # each to the stock
    (4500, (3,), 800),  # and the raising kept
    (700, (3,), 70),  # as far as the gold beyond the raising, what the walk and the visit eat and one each goes
    (100, (), 30),  # short of the emergency's bar: what the gold reaches, and no hunt first (the user, 2026-12-23)
    (20, (), 50),  # next to nothing: the emergency's own bar, and gold first
])
def test_the_planner_says_how_much_food_the_grocer_sells(p, full, gold, dead, amount):
    """The hands spend no gold of their own choosing (the user, 2026-12-19):
    as the errand sets out, its amount is the need's bar, and up to the
    stock as far as the gold goes, the dead's raising kept."""
    p.now(everyone(view(food=(10,) * 4, gold=gold, dead=dead), armed=True, armoured=True), full)
    assert (p.errands[0].way, p.errands[0].amount) == ("grocer", amount)


def test_what_earns_a_trips_gold_is_stocked_from_the_gold_in_hand(p, full):
    """While the raid earns the gold for Ambrosia, its food is bought past
    its bar of 100 with all the gold in hand (the user, 2026-12-24)."""
    v = seafarer(gold=400, food=(30,) * 4)
    e = p.now(v, full)
    assert ways(p) == ["ambrosia_stats", "raid", "grocer"] and p.errands[0].reserved > AMBROSIA_GOLD
    assert (e.amount, e.out) == (125, True) and 4 * (e.amount - 30) <= v.gold < 4 * (e.amount - 30) + 40


def test_food_is_bought_from_the_whole_purse(p, full):
    """Up to the stock, from the gold saved for a trip too (the user, 2026-12-28)."""
    v = seafarer(gold=AMBROSIA_GOLD + 300, food=(30,) * 4)
    e = p.now(v, full)
    assert (ways(p), e.out, p.errands[0].reserved) == (["ambrosia_stats", "grocer"], True, AMBROSIA_GOLD)
    assert e.amount == 800


def test_an_emergency_is_served_up_to_its_fill_line(p, full):
    """Set off under 25 food, over at 50: what is had in between is not
    enough, and the same 40 alone sets nothing off."""
    v = view(food=(10,) * 4, gold=4000)
    e = p.now(v, full)
    assert (e.way, e.amount, e.reserved) == ("grocer", 800, 160 + grocers_extra(p, v, full))  # stocked up as it sets out
    some = everyone(v, food=40)
    p.over("done", some, full, 100)
    assert p.now(some, full).emergency == "starving"
    enough = everyone(v, food=FED)
    p.over("done", enough, full, 100)
    assert p.now(enough, full).emergency is None
    assert Planner(p.tree, p.costs).now(some, full).emergency is None


def test_an_emergency_with_no_way_open_is_passed_over(t, c, full):
    """The party carries on rather than stand there."""
    p = Planner(replace(t, needs={**t.needs, "cured": replace(t.needs["cured"], ways=("cast_cure",))}), c)
    e = p.now(poisoned(view(gold=600)), full)
    assert (e.way, e.emergency) == ("buy_weapons", None)


# --- saving -------------------------------------------------------------------------


def saved(p):
    q = Planner(p.tree, p.costs)
    q.from_dict(json.loads(json.dumps(p.to_dict())))
    assert q.to_dict() == p.to_dict()
    return q


def test_a_loaded_game_goes_on_with_its_errand(p, full):
    v = seafarer(gold=AMBROSIA_GOLD + 1500)
    e = p.now(v, full)
    p.tick(300)
    q = saved(p)
    half = replace(v, gold=2000, keys=3, at=Spot(AMBROSIA, 45, 50))
    assert q.now(half, full) == e
    assert (e.way, e.spent) == ("ambrosia_stats", 300)
    assert Planner(p.tree, p.costs).now(half, full).way != "ambrosia_stats"


def test_a_game_saved_in_an_emergency_goes_on_serving_it(p, full):
    """Saved between two of its errands, when only the planner remembers it."""
    v = grown(level=6, marks=(), gold=300)
    mark = p.now(v, full)
    hungry = everyone(replace(v, gold=1000), food=10)
    assert p.now(hungry, full).emergency == "starving"
    some = everyone(hungry, food=40)
    p.over("done", some, full, 100)
    q = saved(p)
    e = q.now(some, full)
    assert (e.way, e.emergency) == ("grocer", "starving")
    fed = everyone(hungry, food=100)
    q.over("done", fed, full, 100)
    assert q.now(fed, full) == replace(mark, inside=None)  # where it was interrupted


def test_what_is_set_aside_is_saved(p, full):
    v = view(gold=600)
    first = p.now(v, full).spot
    p.over("failed", v, full, 10)
    assert saved(p).now(v, full).spot != first


# --- finding out ------------------------------------------------------------------------


def test_nothing_known_means_finding_out(p, t):
    book = Book()
    book.add("unseen", Spot(0, 40, 24))
    e = p.now(view(levels=(3,) * 4, gold=600), book)
    assert (e.need, e.way) == ("learn", "explore")  # the others are at places not known either


def test_what_is_found_out_is_used_at_once(p):
    v, book = view(levels=(3,) * 4, gold=600), discovery_book()
    assert p.now(v, book).need == "learn" and ways(p)[0] == "buy_weapons"
    assert p.errands[0].spot is None
    shop = Spot(3, 39, 19)
    book.add("weapons", shop)
    p.over("done", v, book, 100)
    e = p.now(v, book)
    assert (ways(p), e.spot, e.out) == (["buy_weapons"], shop, True)


# --- what the hands taught -----------------------------------------------------------------
# The positions are from docs/analysis/hands-what-was-forgotten.md.


@pytest.mark.parametrize("level", (1, 5, 12, 20))
@pytest.mark.parametrize("torches", (0, 10))
@pytest.mark.parametrize("hurt", (1, 2))
def test_at_the_healers_counter_the_party_is_cured_then_healed_there(p, full, level, torches, hurt):
    """It walked off to a fountain, or to the guild for torches, with someone
    at 20 percent and 6,000 gold in hand."""
    healer = next(s for s in full.spots("healer") if s.map_id == YEW)
    whole = max_hp_at(level)
    v = view(levels=(level,) * 4, hp=(whole,) * 4, gold=6000, torches=torches, at=healer)
    v = everyone(v, max_hp=whole, armed=True, armoured=True)
    low = [replace(m, hp=whole // 5) for m in v.members[:hurt]]
    v = replace(v, members=(*low, *v.members[hurt:3], replace(v.members[3], poisoned=True)))
    for way, emergency in (("pay_cure", "poisoned"), ("pay_heal", "dying")):
        e = p.now(v, full)
        assert (e.way, e.spot, e.out, e.emergency) == (way, healer, True, emergency)
        v = outcome(e, v, p.tree, p.costs)
        p.over("done", v, full, 10)
    assert p.now(v, full).emergency is None


@pytest.mark.parametrize("level", (1, 3, 5, 12, 20))
@pytest.mark.parametrize("torches", (0, 10))
@pytest.mark.parametrize("hurt", (2, 3, 4))
@pytest.mark.parametrize("gold", (200, 300, 400, 600))
def test_at_the_counter_the_worst_off_is_healed_with_the_gold_there_is(p, full, level, torches, hurt, gold):
    """With one fee in hand and two hurt it walked off to a fountain."""
    healer = next(s for s in full.spots("healer") if s.map_id == YEW)
    whole = max_hp_at(level)
    v = view(levels=(level,) * 4, hp=(whole,) * 4, gold=gold, torches=torches, at=healer)
    v = everyone(v, max_hp=whole, armed=True, armoured=True)
    v = replace(v, members=(*(replace(m, hp=whole // 5) for m in v.members[:hurt]), *v.members[hurt:]))
    e = p.now(v, full)
    assert (e.way, e.spot, e.out, e.reserved, e.emergency) == ("pay_heal", healer, True, FEE, "dying")


def test_gold_in_hand_is_free_to_an_emergency_and_to_nothing_else(p, t, c):
    """As far as it goes, and the first fee beyond it."""
    for gold, fees in ((0, FEE), (FEE - FEE // 4, FEE // 4), (FEE, 0), (2 * FEE, 0), (4 * FEE, 0)):
        p = Planner(t, c)
        v, book = near_death(TOP_LEVEL, food=40, gold=gold, dead=()), no_fountains()
        p.now(v, book)
        dying = next(e for e in t.emergencies if e.id == "dying")
        plan = p._plan(t.ways["pay_heal"], Ask("hp", p.tree.fit, "living"), frozenset(), 1000, dying)
        assert plan.cost == p._steps(t.ways["pay_heal"], plan.spot) + c.gold_turns(fees, TOP_LEVEL)
    p = Planner(t, c)
    v = grown(level=TOP_LEVEL, gold=500, torches=0)
    p.now(v, book)
    plan = p._plan(t.ways["buy_torches"], Ask("torches", TORCHES), frozenset(), 500, None)
    assert plan.cost == p._steps(t.ways["buy_torches"], plan.spot) + c.gold_turns(TORCHES * PIECE["torch"], TOP_LEVEL)


def test_no_second_visit_to_the_town_the_party_is_in(p, t, c, full):
    healer = full.spots("healer")[0]
    for at, key in ((healer, "here"), (Spot(0, *c.gate(healer)), "town")):
        p.now(view(at=at), full)
        assert p._steps(t.ways["pay_heal"], healer) == c.travel(at, healer) + c.do(key, 1)
    inside = Spot(PERINIAN, 1, 1)  # a raid from inside a dungeon is a raid
    p.now(view(at=inside), full)
    assert p._steps(t.ways["touch_kings"], inside) == c.do(t.ways["touch_kings"].cost, 1)


def test_lord_british_has_no_counter(p, t, c, full):
    """He raises who has earned it, and the next level takes a hunt. With his
    visits cheap, hungry parties sought the third level, to go exploring for a
    grocer, and starved beside Britain with 1,700 gold. A party knows a grocer
    from the moment it enters his town, as each new one does to buy its first
    gear (the user, 2026-12-25), so a starving one goes there, not to him."""
    throne = full.spots("lord_british")[0]
    p.now(view(at=throne), full)
    assert p._steps(t.ways["see_lord_british"], throne) == c.do("town", 1)
    v = everyone(view(levels=(1, 1, 1, 2), food=(STARVING - 1,) * 4, gold=1504, at=throne), armed=True, armoured=True)
    v = replace(v, members=(*v.members[:2], replace(v.members[2], ready_to_rise=True), v.members[3]))
    book = discovery_book()
    grocer = min(full.spots("grocer"), key=lambda s: p.costs.travel(throne, s))
    book.add("untalked", book.spots("town")[0])
    book.add("grocer", grocer)
    e = p.now(v, book)
    assert (e.way, e.spot) == ("grocer", grocer) and p.errands[-1].emergency == "starving"


def test_a_new_party_readies_its_gear_before_anything(p, full):
    """Then its 600 gold buys better weapons, before armour and before it
    hunts."""
    v = view_of(batch.build_party(), Spot(0, 44, 20))
    assert not v.kitted and v.gold == 600 and v.buys == {"weapons", "armour"}
    e = p.now(v, full)
    assert (e.way, e.spot, e.out) == ("ready", None, True)
    v = replace(outcome(e, v, p.tree, p.costs), members=everyone(v, armed=True, armoured=True).members)
    p.over("done", v, full, 1)
    e = p.now(v, full)
    assert (e.way, e.need) == ("buy_weapons", "outfitted:weapons")
    p.over("done", replace(v, buys=frozenset({"armour"})), full, 1)
    e = p.now(replace(v, buys=frozenset({"armour"})), full)
    assert (e.way, e.need) == ("buy_armour", "outfitted:armour")
    p.over("done", replace(v, buys=frozenset()), full, 1)
    assert p.now(replace(v, buys=frozenset()), full).way == "hunt"


def test_a_shop_errand_packs_no_food(p, t, full):
    """Food is packed for outings that leave a town for a while, never for a
    shop (the user, 2026-12-19): short of it, the party buys better gear."""
    assert not any(a.need == "food" for w in ("buy_weapons", "buy_armour") for a in t.ways[w].pack)
    v = everyone(view(gold=600, food=(30,) * 4, buys=frozenset({"weapons"})), armed=True, armoured=True)
    assert p.now(v, full).way == "buy_weapons"


def test_better_gear_is_readied_before_any_is_bought_or_sold(p, t, full):
    v = view(kitted=False, gold=600, spares=frozenset({"weapons", "armour"}))
    p.now(v, full)
    for way, ask in (
        ("buy_weapons", Ask("armed")), ("buy_armour", Ask("armoured")),
        ("sell_weapons", Ask("gold", 1000)), ("sell_armour", Ask("gold", 1000)),
    ):  # fmt: skip
        assert [plan.way for _, plan in p._plan(t.ways[way], ask, frozenset(), 600, None).needs] == ["ready"]


@pytest.mark.parametrize("gold, way", ((PRICE[RAISE] - 1, "pay_heal_poor"), (PRICE[RAISE] + FEE, "pay_raise")))
def test_at_the_healers_the_dead_are_raised_before_the_hurt_are_healed(p, full, gold, way):
    """The raised have no hit points. But who cannot pay for a raising is not
    kept from being healed."""
    healer = next(s for s in full.spots("healer") if s.map_id == YEW)
    v = everyone(view(dead=(1,), hp=(150, 0, 150, 30), gold=gold, food=(STARVING,) * 4, at=healer), armed=True, armoured=True)
    e = p.now(v, full)
    assert (e.way, e.spot, e.emergency) == (way, healer, "dying")


def test_too_poor_to_raise_the_dead_it_heals_only_the_nearly_dead(p, t, full):
    """The user, 2026-12-20: one raising's price is held back from healing,
    but the nearly dead are still healed (seed 63: 259 gold went on healing)."""
    healer = next(s for s in full.spots("healer") if s.map_id == YEW)
    v = view(dead=(1,), hp=(60, 0, 60, 30), gold=2 * FEE, food=(STARVING,) * 4, at=healer)
    v = everyone(v, armed=True, armoured=True)
    e = p.now(v, full)
    assert (e.way, e.amount) == ("pay_heal_poor", t.near_death)
    plan = p._plan(t.ways["pay_heal_poor"], Ask("hp", t.fit, "living"), frozenset(), 2 * FEE, None)
    assert plan.gold == FEE  # one head's, not three
    v = replace(v, gold=FEE, members=(*v.members[:3], replace(v.members[3], hp=150)))
    p.over("done", v, full, 10)
    p.now(v, full)
    assert "pay_heal_poor" not in ways(p)


@pytest.mark.parametrize("gold, way, amount", ((PIECE["cloth"] - 1, "hunt", PIECE["cloth"]), (PIECE["cloth"], "buy_armour", 1)))
def test_one_cloth_short_asks_for_the_price_of_one(p, full, gold, way, amount):
    v = everyone(view(gold=gold), armed=True, armoured=True)
    v = replace(v, members=(replace(v.members[0], armoured=False), *v.members[1:]))
    e = p.now(v, full)
    assert (p.errands[0].way, e.way, e.amount) == ("buy_armour", way, amount)
    assert p.errands[0].reserved == PIECE["cloth"]


def test_the_dead_are_bought_no_gear(p, full):
    """They cannot put it on, and the party would be back for it for good."""
    v = everyone(view(dead=(0,), gold=0), armed=True, armoured=True)
    p.now(v, full)
    assert not {"buy_weapons", "buy_armour"} & set(ways(p))


def test_near_death_a_spare_cloth_is_sold_once_to_who_buys_it(t, c):
    v, book, p = near_death(5, 0, 0, spares=frozenset({"armour"})), no_fountains(), Planner(t, c)
    e = p.now(v, book)
    assert (e.way, e.emergency) == ("sell_armour", "starving") and e.spot in book.spots("armour")
    v = outcome(e, v, t, c)
    p.over("done", v, book, 100)
    assert p.now(v, book).way == "hunt_hurt"


def test_the_dead_are_fed_as_they_are_raised(p, full):
    v = everyone(view(dead=(1,), gold=RAISING + 100), armed=True, armoured=True)
    v = replace(v, members=tuple(replace(m, food=150 * m.alive) for m in v.members))
    v, taken = play(p, v, full, 1)
    assert taken == ["pay_raise"] and [m.food for m in v.members] == [113, 113, 112, 112]


def test_the_gold_comes_before_the_food_for_the_dead(p, full):
    """The living eat on while they earn it."""
    v = everyone(view(dead=(1,), gold=PRICE[RAISE] - 1), armed=True, armoured=True)
    v = replace(v, members=tuple(replace(m, food=150 * m.alive) for m in v.members))
    assert p.now(v, full).way == "hunt"


@pytest.mark.parametrize("gold", (500, 520, 900, 3000))
@pytest.mark.parametrize("dead", ((1,), (1, 2), (1, 2, 3)))
@pytest.mark.parametrize("food", (0, 12, STARVING, 33, 45, 60, 90))
@pytest.mark.parametrize("eaten", (0, 3))
@pytest.mark.parametrize("caster", (False, True))
def test_there_is_food_for_the_dead_when_they_are_raised(p, full, gold, dead, food, eaten, caster):
    """If there is too little for all, food is bought first. The living eat a
    little during each errand."""
    v = everyone(view(dead=dead, gold=gold), armed=True, armoured=True, food=food)
    v = replace(v, members=tuple(m if m.alive else replace(m, food=0) for m in v.members))
    if caster:
        v = replace(v, members=(replace(v.members[0], mp=99, max_mp=99, can_raise=True), *v.members[1:]))
    seen = []
    while not all(m.alive for m in v.members):
        e = p.now(v, full)
        assert len(seen) < 30 and (e.way, v) not in seen, [way for way, _ in seen]
        seen.append((e.way, v))
        if "alive" in p.tree.ways[e.way].yields:
            assert sum(m.food for m in v.members) >= 100
        if p.tree.ways[e.way].cost != "step":  # on the way
            v = replace(v, members=tuple(replace(m, food=max(0, m.food - eaten)) if m.alive else m for m in v.members))
        v = everyone(outcome(e, v, p.tree, p.costs), ready_to_rise=False, hp=150)
        p.over("done", v, full, 30)
    if gold == 3000:
        taken = [way for way, _ in seen if way != "share_food"]
        assert len(taken) <= 3, taken  # to the grocer, for the living and for the dead too, and the raising


def test_the_fee_and_no_gold_for_the_food(p, full):
    """It earns the price of both, then buys, and pays."""
    v = everyone(view(dead=(1, 2), gold=RAISING), armed=True, armoured=True, food=45)
    v = replace(v, members=tuple(m if m.alive else replace(m, food=0) for m in v.members))
    v, taken = play(p, v, full, 3, after=lambda v: everyone(v, ready_to_rise=False))
    assert taken == ["hunt", "grocer", "pay_raise"]


@pytest.mark.parametrize("gold", (0, 500, 3000))
@pytest.mark.parametrize("food", (0, STARVING - 1, 45))
def test_with_no_grocer_known_there_is_something_to_do(p, gold, food):
    v = everyone(view(dead=(1, 2), gold=gold), armed=True, armoured=True, food=food)
    v = replace(v, members=tuple(m if m.alive else replace(m, food=0) for m in v.members))
    book = discovery_book()
    book.add("healer", Spot(YEW, 48, 10))
    earns = food == 45 and gold < 510  # not starving, so the fee and the food's price come first
    assert p.now(v, book).way == ("hunt" if earns else "talk")
    for kind in ("town", "untalked", "unasked", "unseen"):  # and nobody left to ask
        for s in book.spots(kind):
            book.cross_off(kind, s)
    assert p.now(v, book).out


def test_the_poisoned_need_ten_points_less(p, t, full):
    """The poison takes a hit point again before the others are served, so the
    hands heal no one for less."""
    hp = t.needs["hp"].test
    for percent, ill, enough in ((91, True, True), (90, True, True), (89, True, False), (91, False, False), (100, False, True)):
        v = everyone(view(hp=(percent,) * 4), max_hp=100, poisoned=ill)
        assert measure(v, hp) == enough, (percent, ill)
        patient = SimpleNamespace(hp=percent, max_hp=100, alive=True, status="poisoned" if ill else "good")
        assert (not hurt(patient, 100)) == enough, (percent, ill)  # the hands say the same
    # But no nearer to death for it.
    for percent, near in ((20, True), (30, False)):
        v = everyone(view(hp=(percent,) * 4, gold=1000), max_hp=100, poisoned=True)
        assert measure(v, t.needs["not_dying"].test) != near, percent


# --- saying why ----------------------------------------------------------------------------


def test_why_reads_as_a_sentence(p, full):
    assert p.now(hurt_by_a_fountain(), full).way == "fountain"
    assert p.why() == "Walking to the fountain, to heal, for the Mark of Fire"


def test_why_names_every_errand_that_waits(p, full):
    v = view(dead=(0,), gold=120)
    p.now(v, full)
    assert p.why() == "Hunting near a town, to earn gold, to raise the dead"
    p = Planner(p.tree, p.costs)
    p.now(everyone(view(), armed=True, armoured=True), full)
    assert p.why() == "Hunting near a town, for experience, for a higher level"


# --- always the same, never stuck ------------------------------------------------------------


POSITIONS = {
    "new": view(gold=600),
    "broke": view(),
    "level 3": view(levels=(3,) * 4, gold=100),
    "level 6": grown(level=6, marks=(), torches=0, gold=40),
    "one dead": grown(level=DEPTHS_LEVEL, dead=(2,), torches=0),
    "all dead": view(dead=(0, 1, 2, 3)),
    "poisoned, hungry, broke": poisoned(view(levels=(5,) * 4, food=(0,) * 4, hp=(20,) * 4)),
    "level 12, poor": grown(level=12, torches=0, keys=0, hp=(60,) * 4, food=(40,) * 4),
    "at sea": seafarer(gold=3000, keys=0, torches=0),
    "done but for strength": everyone(seafarer(), marks=frozenset(MARKS), stats_short=20),
    "every signal": view(signals=frozenset({"chest", "in_reach", "hunted", "dark"})),
}


def books():
    facts = Book()
    for fact in FACTS:
        facts.learn(fact)
    return {"walkthrough": fill.everything(), "discovery": discovery_book(), "empty": Book(), "facts only": facts}


@pytest.mark.parametrize("which", ("walkthrough", "discovery", "empty", "facts only"))
@pytest.mark.parametrize("position", POSITIONS)
@pytest.mark.parametrize("result", ("done", "failed"))
def test_there_is_always_an_errand(t, c, position, which, result):
    """Forty errands that change nothing at all, each with a reason; and a
    second planner, shown the same, chooses the same."""
    v, book = POSITIONS[position], books()[which]
    p, q = Planner(t, c), Planner(t, c)
    for _ in range(40):
        e = p.now(v, book)
        assert e is p.errands[-1] and e.out and p.why()
        assert q.now(v, book) == e and q.errands == p.errands
        p.over(result, v, book, 30)
        q.over(result, v, book, 30)


class Capped(Planner):
    """Fails, where the planner would go round for ever."""

    def now(self, view, book):
        self.passes = 0
        return super().now(view, book)

    def _alarm(self):
        self.passes += 1
        assert self.passes < 60, [e.way for e in self.errands]
        return super()._alarm()


@pytest.mark.parametrize("gold, food", [(160, 90), (180, 90), (220, 60), (240, 60), (260, 60), (280, 60)])
def test_a_shop_not_known_is_not_paid_for_with_the_food_money(t, c, full, gold, food):
    """No guild is known, and a pub sells the line that might tell of one."""
    book = Book()
    book.learn("mark_kings")
    book.add("town", Spot(0, *BRITISH_GATE))
    book.add("lord_british", Spot(1, 32, 15))
    book.add("pub", Spot(3, 17, 16))
    for kind in ("rod:kings", "grocer"):
        book.add(kind, full.spots(kind)[0])
    v = everyone(view(levels=(5,) * 4, gold=gold, food=(food,) * 4), armed=True, armoured=True)
    p = Capped(t, c)
    for _ in range(12):
        assert p.now(v, book).out
        p.over("failed", v, book, 20)


def test_the_price_of_finding_the_shop_is_on_the_list(p, full):
    """Torches 24 (four, for the top of a dungeon), food 40 and what the
    party uses up till it has bought it, and 10 for a pub's first line."""
    book = fill.new()
    book.learn("mark_kings")
    book.add("town", Spot(0, *BRITISH_GATE))
    book.add("pub", Spot(3, 17, 16))
    for kind in ("rod:kings", "grocer"):
        book.add(kind, full.spots(kind)[0])
    v = everyone(view(levels=(5,) * 4, gold=73, food=(90,) * 4), armed=True, armoured=True)
    p.tree = replace(p.tree, needs={**p.tree.needs, "learn": replace(p.tree.needs["learn"], ways=("pub_line",))})
    e = p.now(v, book)
    extra = grocers_extra(p, v, book)
    torches = bill("torch", p.tree.top_torches, 0)
    assert (e.need, e.amount, ways(p)[0]) == ("gold", 50 + torches + extra, "touch_kings")
    p.errands.clear()
    p.now(replace(v, gold=50 + torches + extra), book)
    assert ways(p) == ["touch_kings", "buy_torches", "pub_line"]
    assert [e.reserved for e in p.errands] == [40 + extra, torches, 10]  # each errand's gold, the waiting one's too


def _random_start(r, full):
    """A party early in a discovery game, and a notebook with a few things in
    it; pubs and oracles, which sell lines, more often than the rest."""
    book = Book()
    for kind in ("town", "lord_british"):
        book.add(kind, full.spots(kind)[0])
    for kind in full.to_dict()["spots"]:
        if r.random() < (0.7 if kind in ("pub", "oracle", "rod:kings") else 0.3):
            book.add(kind, r.choice(full.spots(kind)))
    for fact in FACTS:
        if r.random() < (0.8 if fact == "mark_kings" else 0.3):
            book.learn(fact)
    level = r.choice((3, 5, 5, 5, 6, 9, 12))
    v = view(levels=(level,) * 4, gold=r.randrange(0, 1000, 20), food=(r.choice((40, 60, 90, 120)),) * 4)
    v = replace(v, torches=r.choice((0, 0, 5, DEPTHS_TORCHES)), ship=r.random() < 0.3)
    return everyone(v, armed=r.random() < 0.8, armoured=r.random() < 0.8, marks=frozenset({"kings"} if level > 5 else ())), book


@pytest.mark.parametrize("seeds", [range(n, n + 100) for n in range(100, 500, 100)], ids=lambda s: str(s[0]))
def test_random_discovery_games_never_go_round(t, c, full, seeds):
    """Errands done and failed, teaching something or nothing. And at every
    step, of errands chosen afresh, one that ends having changed nothing is
    chosen again behind the same others: a way is judged alike when it is
    chosen and when it is looked at again."""
    for seed in seeds:
        r = random.Random(seed)
        v, book = _random_start(r, full)
        p, fails = Capped(t, c), r.choice((0.1, 0.5, 0.9))
        for _ in range(25):
            e = p.now(v, book)
            if e is None:
                break
            q = Capped(t, c)
            q.from_dict({**p.to_dict(), "errands": [], "served": []})
            q.now(v, book)
            chosen = ways(q)
            q.over("done", v, book, 0)
            q.now(v, book)
            assert ways(q) == chosen, (seed, q.why())
            if r.random() < fails:
                p.over("failed", v, book, r.choice((5, 20, e.budget)))
                continue
            v = outcome(e, v, t, c)
            if e.need == "learn" and r.random() < 0.7:
                kind = r.choice(list(full.to_dict()["spots"]))
                book.add(kind, r.choice(full.spots(kind)))
                book.learn(r.choice(FACTS))
            p.over("done", v, book, r.randint(5, 200))


def test_random_trouble_never_goes_round(t, c, full):
    """Emergencies setting in at any step and any place, errands put back at
    their doors, and the game saved and loaded between."""
    for seed in range(150):
        r = random.Random(seed)
        v, book = _random_start(r, full)
        p = Capped(t, c)
        for _ in range(60):
            members = tuple(
                replace(m, poisoned=r.random() < 0.05, hp=r.choice((10, 60, 150)), alive=r.random() < 0.98)
                for m in v.members
            )
            signals = frozenset(s for s in SIGNALS if r.random() < 0.08)
            v = replace(v, members=members, signals=signals, torches=r.choice((0, DEPTHS_TORCHES)))
            if r.random() < 0.3:
                v = replace(v, at=r.choice((Spot(0, r.randrange(64), r.randrange(64)), Spot(r.randint(1, 20), 3, 3))))
            e = p.now(v, book)
            assert e is p.errands[-1] and e.out
            q = Capped(t, c)
            q.from_dict(json.loads(json.dumps(p.to_dict())))
            assert q.now(v, book) == e
            if r.random() < 0.5:
                p.tick(r.choice((1, 10, 50)))
            else:
                p.over(r.choice(("done", "failed")), v, book, r.choice((1, 20)))


def test_a_won_quest_has_no_errand(p, full):
    assert p.now(view(done=frozenset({"win"})), full) is None


# --- remembering results within one choice ------------------------------------------------------


def _small_tree():
    """C's only way goes through A. Looked at from inside A (A, w, B, x, C)
    it is closed, as A's way is already on the path; by itself it is open."""
    def need(name, *ways):
        return Need(name, name, "earned", ways, Test(f"done:{name}"))

    def way(name, yields, *needs):
        return Way(name, name, name, "step", needs=tuple(Ask(n) for n in needs), yields=(yields,))

    needs = [need("win", "end"), need("q", "both"), need("A", "w"), need("B", "x", "y"), need("C", "z")]
    ways = [
        way("end", "win", "q"), way("both", "q", "A", "C"), way("w", "A", "B"), way("x", "B", "C"),
        replace(way("y", "B"), cost="castle"), way("z", "C", "A"), way("hunt", "win"),
    ]  # fmt: skip
    return Tree({n.id: n for n in needs}, {w.id: w for w in ways}, (), "win")


def test_a_way_closed_on_one_path_may_be_open_on_another(c):
    """Remembering "C is closed" by name alone would close ``both``."""
    p = Planner(_small_tree(), c)
    p.now(view(), Book())
    assert ways(p) == ["both", "w", "y"]
    v = view(done=frozenset({"A", "B"}))
    p = Planner(_small_tree(), c)
    p.now(v, Book())
    assert ways(p) == ["both", "z"]


def _by_hand(p, v, book, ask, path, gold, seen):
    """(cost, gold to spend, way) of the cheapest open way, but one a clue sends
    the party to before all others: the rule as it is written, walking every path. ``seen`` spares it only the very same
    question, asked with the whole of the same path and the same gold."""
    key = (ask, path, gold)
    if key not in seen:
        seen[key] = _work_out(p, v, book, ask, path, gold, seen)
    return seen[key]


def _work_out(p, v, book, ask, path, gold, seen):
    level = sorted(m.level for m in v.members if m.alive)[1]
    best = None
    counted = p.tree.needs[ask.need].counted
    short_of = counted and shortfall(v, p.tree.test_of(ask)) * p.tree.needs[ask.need].piece
    for name in p.tree.needs[ask.need].ways:
        way = p.tree.ways[name]
        spots = book.spots(way.place(ask.need)) if way.spot else ()
        spots = spots or ((v.at,) if name == "hunt" else ())
        near = [p.costs.travel(v.at, s) for s in spots]
        most = way.near if way.gain_steps is None else way.gain_steps * v.hp_gain - p.costs.do(way.cost, level)
        near = [n for n in near if most is None or n <= most]
        if name in path or (way.near is not None and not near) or (spots and not near):
            continue
        if way.stakes:
            continue  # not urgent: there is no danger that would cost more than it stakes
        if way.risks and sum(v.tolls.get(r, 0) for r in way.risks) >= way.brings["gold"]:
            continue  # not urgent: its risks are weighed against the gold it brings
        length = p.tree.rest_length(way, v, ask) if way.rests else p.costs.do(way.cost, level)  # a rest's: its own
        pack = tuple(p.tree.packed(a, min(near, default=0), length, v, line=book.next_line(way.spot) if way.spot in LINE_SELLERS else 0,
                                    visit=p.costs.packed(way.cost, level)) for a in way.pack)
        pack = tuple(p.tree.rested(a, v, ask, way) for a in pack)  # a rest's food: for what it is asked
        needs = tuple(p.tree.rested(a, v, ask, way) for a in way.needs)  # a gate for as much as it is asked
        short = [a for a in needs + pack if a.need != "gold" and not measure(v, p.tree.test_of(a))]
        if (way.spot and not spots) or not book.knows(*way.knows):
            if ask.need == "learn":
                continue  # what it would have to learn first would do by itself
            short.insert(0, Ask("learn"))
        price = 0
        for a in pack:
            if a.need == "gold":
                living = sum(m.alive for m in v.members)
                nearest = min(spots, key=lambda spot: p.costs.travel(v.at, spot), default=None)
                used = p.costs.used(way.cost, way.buys, level, living, v.at, nearest)
                units = a.at_least is None and bill(way.buys, shortfall(v, p.tree.test_of(ask)), used)
                price += units or a.at_least or 0
        found = []
        for a in short:  # one that is closed closes the way: look no further
            found.append((a, _by_hand(p, v, book, a, path | {name}, gold, seen)))
            if found[-1][1] is None and a.may_lack:
                found.pop()  # with no way to it at all, it goes without
            elif found[-1][1] is None:
                break
        if found and found[-1][1] is None:
            continue
        bar = p.tree.test_of(ask, way).at_least if way.each else None  # one visit, and so much for everyone it heals
        heads = sum(m.alive and 100 * m.hp // m.max_hp < bar for m in v.members) if way.each else 1
        total = price * heads + sum(f[1] for a, f in found if f and a in pack)
        if total > gold:
            more = Ask("gold", v.gold + total - gold)
            found.append((more, _by_hand(p, v, book, more, path | {name}, v.gold, seen)))
        if any(f is None for _, f in found):
            continue
        piece = counted and not way.rests  # a rest goes on till it is met
        brings = max(1, (way.brings or {}).get(ask.need) or p.costs.outcome(way.cost, level)[counted]) if piece else 1
        if ask.need == "gold" and total >= brings:
            continue
        outings = max(1, math.ceil(short_of / brings)) if piece else 1
        fee = price * heads  # not urgent: the gold in hand is not free
        outings = 1 if way.each else outings
        own = outings * (min(near, default=0) + length) + p.costs.gold_turns(fee, level)
        own += p.tree.refills(way, v, ask)
        cost = own + sum(f[0] for _, f in found)
        if cost == math.inf:
            continue  # a rest that never meets it (view.rest_turns)
        unsent = not (way.sent_by and book.knows(*way.sent_by))
        if best is None or (unsent, cost) < best[:2]:
            gates = sum(f[1] for a, f in found if a == Ask("learn") or a in needs)
            best = (unsent, cost, total + gates, name)
    return best and best[1:]


@pytest.mark.parametrize(
    "position, which",
    [(name, "walkthrough") for name in POSITIONS if name != "all dead"]
    # By hand, the earlier positions of a discovery game take minutes.
    + [("at sea", "discovery"), ("done but for strength", "discovery")],
)
def test_remembering_and_cutting_short_change_no_choice(t, c, position, which):
    v, book = POSITIONS[position], books()[which]
    p = Planner(t, c)
    p.now(v, book)  # leaves behind what it remembered
    seen = {}
    for need in t.needs.values():
        plan = p._choose(Ask(need.id), frozenset(), v.gold, None)
        hand = _by_hand(p, v, book, Ask(need.id), frozenset(), v.gold, seen)
        assert (plan and (plan.cost, plan.spends, plan.way)) == hand, need.id


# --- an errand is done at a place of its own kind ------------------------------------------


def test_a_dry_hunt_is_set_aside_on_its_circuit_and_the_next_is_taken(p, full):
    """The default first, by Britain and Yew; nobody showing up there, the
    inlet south of Britain; then Grey's plains."""
    v = everyone(view(), armed=True, armoured=True)
    went = []
    inland = [Spot(0, *ground.start) for ground in circuits() if ground.kind == "ground"]
    for _ in inland:
        e = p.now(v, full)
        assert e.way == "hunt"
        went.append(e.spot)
        p.over("failed", v, full, e.budget)  # nothing came
    assert went == inland


def test_a_hunt_goes_where_what_it_is_after_is_found(p, t, full):
    """The user, 2026-12-25: a ship is hunted for along the coast, where the
    pirates are, and by no errand of its own. Every other hunt stays inland,
    also once each round there is set aside: the coast is no place for a
    party that needs no ship."""
    coast, hunt = full.spots("coast"), t.ways["hunt"]
    p.now(short_of_a_ship(), full)
    assert set(p._look_at(hunt, "ship").free) == set(coast) and not set(coast) & set(full.spots("ground"))
    for need in set(hunt.yields) - {"ship"}:
        assert set(p._look_at(hunt, need).free) == set(full.spots("ground")), need
    v = everyone(view(), armed=True, armoured=True)
    p = Planner(t, p.costs)
    for _ in range(len(full.spots("ground")) + 2):
        e = p.now(v, full)
        assert e.way == "hunt" and e.need != "ship" and e.spot not in coast
        p.over("failed", v, full, e.budget)


def test_a_way_taken_up_again_is_no_longer_set_aside(p, full):
    """More gold lifts a way that was set aside. Once it is taken up again
    there and waits for another errand, the gold may be spent (a grocer's
    bill): the old failure does not close it a second time. (It did, and it
    was then set aside where the party stood: a paper game went between the
    grocer and a hunt for ever.)"""
    v = everyone(view(at=full.spots("lord_british")[0]), armed=True, armoured=True)
    p.now(v, full)
    assert ways(p) == ["see_lord_british", "hunt"]
    p.errands.clear()
    p._aside["see_lord_british", v.at, False] = (full.changes, p._level, v.gold, 10**6)  # it failed there
    p.now(v, full)
    assert "see_lord_british" not in ways(p)
    p.errands.clear()
    p.now(replace(v, gold=v.gold + ASIDE_GOLD), full)
    assert ways(p) == ["see_lord_british", "hunt"]
    p.over("done", v, full, 10)  # the errand it waited for is over, and the gold spent
    p.now(v, full)
    assert ways(p) == ["see_lord_british", "hunt"]


def test_a_hunt_for_lord_british_is_outside_his_castle(p, full):
    v = everyone(view(at=full.spots("lord_british")[0]), armed=True, armoured=True)
    e = p.now(v, full)
    assert ways(p) == ["see_lord_british", "hunt"]
    assert p.errands[0].spot.map_id != 0 and e.spot.map_id == 0
    assert e.spot == nearest_ground(p, full, p.errands[0].spot)  # the ground nearest his castle's gate


def test_a_raid_for_a_rod_begins_at_the_dungeons_gate(p, full):
    rod = full.spots("rod:fire")[0]
    p.now(grown(at=rod), full)
    p.errands = [Errand("touch_fire", "mark:fire", rod, 100), Errand("raid", "gold", None, 100)]
    spot = p._at_a_post(p.tree.ways["raid"])
    assert spot in full.spots("dungeon") and p.costs.gate(spot) == p.costs.gate(rod)


# --- cut off -----------------------------------------------------------------------------


def grounds_only() -> Book:
    """A new game's book with nothing to find out: the hunting grounds alone."""
    book = Book()
    for ground in fill.new().spots("ground"):
        book.add("ground", ground)
    return book


def cut_off(p, v, book, reach, turns=60):
    """Every hunt away from where the party stands fails at once."""
    spots = []
    for _ in range(turns):
        e = p.now(v, book)
        spots.append(e.spot)
        p.over("done" if reach(e) else "failed", v, book, 0)
    return spots


def test_the_last_resort_passes_over_towns_set_aside(p, full):
    """Stranded on an isle, nothing else open: each hunting ground once, then on the spot."""
    isle, book = Spot(0, 33, 3), grounds_only()
    spots = cut_off(p, replace(near_death(DEPTHS_LEVEL, 0, 0), at=isle), book, lambda e: e.spot == isle, 12)
    assert isle in spots[:9]
    tried = spots[: spots.index(isle)]
    assert set(tried) <= set(book.spots("ground"))
    assert all(tried.count(s) <= 2 for s in tried)  # once for the emergency's hunt, once as the last resort


def test_on_the_spot_is_never_inside_a_town(p, full):
    """With the hunt set aside on every ground, the party in a town goes out to its gate."""
    gate = full.spots("town")[0]
    book = grounds_only()
    book.add("town", gate)
    inside = full.spots("lord_british")[0]
    assert p.costs.gate(inside) == (gate.x, gate.y)
    v = replace(near_death(DEPTHS_LEVEL, 0, 0), at=inside)
    spots = []
    for _ in range(12):
        e = p.now(v, book)
        assert e.way in ("hunt", "hunt_hurt") and e.spot.map_id == 0
        spots.append(e.spot)
        p.over("failed", v, book, 0)
    assert set(spots) == {gate, *book.spots("ground")} and spots[-1] == gate


def test_a_failure_takes_a_step_at_least(p, full):
    """Or what is set aside would never open again for who is refused at the door."""
    v = view(gold=600)
    p.now(v, full)
    p.over("failed", v, full, 0)
    assert p.to_dict()["clock"] == 1
    p.now(v, full)
    p.tick(30)
    p.over("failed", v, full, 0)
    assert p.to_dict()["clock"] == 31


@pytest.mark.parametrize("ashes", (True, False))
def test_on_ambrosia_with_someone_dead_it_goes_to_a_healer_of_sosaria(p, full, ashes):
    """With no ship and no gold. It earns the gold on Sosaria first; no
    errand is for a ship, as the walk there wins one (hands/sea)."""
    v = view(levels=(DEPTHS_LEVEL,) * 4, dead=(0,), at=Spot(AMBROSIA, 32, 32))
    v = everyone(v, armed=True, armoured=True, marks=frozenset(("kings",)))
    v = replace(v, members=(replace(v.members[0], ashes=ashes), *v.members[1:]))
    done = []
    while not (done and done[-1].way.startswith("pay_")):
        e = p.now(v, full)
        done.append(e)
        assert e.emergency == "death" and e.need != "ship" and e.spot.map_id != AMBROSIA and len(done) < 100
        v = replace(v, at=e.spot, gold=v.gold + 60 * (e.way == "hunt"))
        p.over("done", v, full, 100)
    assert done[-1].way == ("pay_recall" if ashes else "pay_raise")


def test_with_nothing_else_open_a_party_that_does_not_know_the_end_finds_out(p, full):
    """It has someone dead, no gold, and nothing to sell; every way to earn
    is set aside. A walkthrough knows all there is, and hunts."""
    v = view(at=Spot(0, 45, 18), levels=(3,) * 4)
    for book, needs in ((full, {"win"}), (discovery_book(), {"learn"})):
        q = Planner(p.tree, p.costs)
        q._choose = lambda ask, *a, **k: Planner._choose(q, ask, *a, **k) if ask.need == "learn" else None
        assert q.now(v, book).need in needs


# --- in the last castle ------------------------------------------------------------------


THRONE = Spot(2, 32, 62)


def at_the_end(p, full, **kw):
    """Inside the last castle, on the errand to end it all."""
    v = grown(level=25, marks=MARKS, ship=True, at=THRONE, torches=5, gold=3000)
    v = everyone(v, exotics=ARMS, hp=2550, max_hp=2550)
    v = replace(v, cards=frozenset(CARDS), done=v.done | {"at_castle"})
    e = p.now(v, full)
    assert (e.way, e.out) == ("enter_castle", True)
    return e, v


def test_a_death_in_the_last_castle_does_not_call_the_party_out(p, full):
    e, v = at_the_end(p, full)
    dead = replace(v, members=(replace(v.members[0], alive=False, hp=0), *v.members[1:]))
    assert p.now(dead, full) is e
    beaten = replace(dead, at=full.spots("castle")[0])
    p.over("failed", beaten, full, 100)
    assert p.now(beaten, full).emergency == "death"


def test_a_death_calls_the_party_out_while_it_does_not_know_the_way_to_exodus(p, full):
    """The user, 2026-12-24. It raises by spell where it stands if it can,
    and once all are alive it sets out again, with all that asks for. Near
    death it stays."""
    _, v = at_the_end(p, full)
    lost = replace(v, done=v.done - {"castle_plan"})
    p = Planner(p.tree, p.costs)
    assert p.now(lost, full).way == "explore_castle"
    hurt = replace(lost, members=(replace(v.members[0], hp=100), *v.members[1:]))
    assert p.now(hurt, full).way == "explore_castle"
    dead = replace(lost, members=(replace(v.members[0], alive=False, hp=0), *v.members[1:]))
    raising = p.now(dead, full)
    assert (raising.emergency, raising.way) == ("death", "pay_raise") and raising.spot.map_id != THRONE.map_id
    caster = replace(dead.members[3], can_raise=True, mp=99, max_mp=99)
    assert Planner(p.tree, p.costs).now(replace(dead, members=(*dead.members[:3], caster)), full).way == "cast_raise"
    out = replace(lost, at=full.spots("castle")[0], done=lost.done - {"at_castle"})
    assert Planner(p.tree, p.costs).now(everyone(out, food=250), full).need == "at_castle"


def test_the_badly_hurt_are_healed_by_spells_alone_in_the_last_castle(p, full):
    """The user, 2026-12-21. A rest there loses more than it heals: with no
    magic in hand the party carries on, whatever its food."""
    e, v = at_the_end(p, full)
    hurt = replace(v, members=(replace(v.members[0], hp=100), *v.members[1:]))
    assert p.now(everyone(hurt, food=9999), full) is e
    caster = replace(hurt.members[3], can_heal=True, mp=40, max_mp=40)
    assert p.now(replace(hurt, members=(*hurt.members[:3], caster)), full).way == "cast_heal"
    spent = replace(caster, mp=0)
    p.over("done", replace(hurt, members=(*hurt.members[:3], spent)), full, 10)
    assert p.now(replace(hurt, members=(*hurt.members[:3], spent)), full) is e


def test_a_party_in_the_last_castle_wants_nothing_from_outside(p, full):
    """Set out with full HP and magic, it is worn on the way in, and has eaten:
    on arriving it goes on, and buys and rests for nothing."""
    e, v = at_the_end(p, full)
    p.errands.clear()
    caster = replace(v.members[3], can_heal=True, mp=5, max_mp=99, hp=1500)
    worn = everyone(replace(v, members=(*v.members[:3], caster), gold=0), food=60)
    assert (p.now(worn, full).way, p.now(worn, full).out) == ("enter_castle", True)


@pytest.mark.parametrize("ill", (dict(hp=100, food=0), dict(hp=100, poisoned=True), dict(poisoned=True), dict(food=0)))
def test_with_nothing_to_heal_by_the_party_carries_on_in_the_last_castle(p, full, ill):
    e, v = at_the_end(p, full)
    assert p.now(everyone(v, **ill), full) is e


def test_poison_in_the_last_castle_is_cured_by_magic_or_not_at_all(p, full):
    e, v = at_the_end(p, full)
    v = replace(v, members=(replace(v.members[0], can_cure=True, mp=40, max_mp=40), *v.members[1:]))
    assert p.now(everyone(v, poisoned=True), full).way == "cast_cure"


# --- saves from another version, and nothing to say ----------------------------------------


@pytest.mark.parametrize("slip", (("errands", 0, "way"), ("errands", 1, "way"), ("errands", 1, "need"), ("served", 0, 0)))
def test_what_the_tree_no_longer_has_is_dropped_on_load(p, full, slip):
    """The errand and all that was for it; the party then chooses again."""
    v = grown(level=6, marks=(), gold=300)
    p.now(v, full)
    hungry = everyone(replace(v, gold=0), food=10)
    p.now(hungry, full)
    d = json.loads(json.dumps(p.to_dict()))
    assert len(d["served"]) == 1 and d["served"][0][1] == 1 and len(d["errands"]) > 2
    part, i, key = slip
    d[part][i][key] = "gone"
    q = Planner(p.tree, p.costs)
    q.from_dict(d)
    left = 0 if slip[:2] == ("errands", 0) else 1
    assert ways(q) == ways(p)[:left]
    assert len(q._served) == (left == 1 and part == "errands")
    assert q.now(hungry, full).emergency == "starving"


def test_there_is_nothing_to_say_before_the_first_errand_or_after_the_last(p, full):
    assert p.why() == ""
    _, v = at_the_end(p, full)
    won = replace(v, done=frozenset(("win",)))
    assert p.now(won, full) is None
    assert p.why() == "" and p.errands == []




# --- food for the trip --------------------------------------------------------


def trip_food(p, way, v, over_the_line):
    """The food each that ``way`` should pack for a party seen as ``v``,
    counted by playing the turns of its estimate in the game (the walk on
    Sosaria; a raid's own steps in the dungeon, a hunt's on Sosaria);
    ``over_the_line``, on top of the starving line."""
    p._look(v, fill.everything())
    w = p.tree.ways[way]
    walk, steps = p._travel(p._look_at(w).spot), p.costs.do(w.cost, p._level)
    on, off = p.costs.packed(w.cost, p._level) or ((steps, 0) if way == "hunt" else (0, steps))
    return p.tree.starving * over_the_line + eaten(walk + on, off)


@pytest.mark.parametrize("way, v", [("hunt", view(gold=0)), ("raid_short", grown(level=6))])
def test_an_outing_packs_food_for_its_length(p, full, way, v):
    """A hunt or a short raid asks each of the living for the food its estimated
    steps eat: with one ration less it is the grocer's turn first, with
    that much it sets out. All on top of the starving line."""
    fit = everyone(replace(v, gold=1000), armed=True, armoured=True)
    bar = trip_food(p, way, fit, True)
    assert bar > p.tree.starving + 1
    p._look(everyone(fit, food=bar - 1), full)
    ask = next(a for a in p._look_at(p.tree.ways[way]).items if a.need == "food")
    assert (ask.at_least, ask.who) == (bar, "living")
    plan = p._plan(p.tree.ways[way], Ask("gold"), frozenset(), 1000, None)
    assert [a.need for a, _ in plan.shop] == ["food"]
    p._look(everyone(fit, food=bar), full)
    assert not p._plan(p.tree.ways[way], Ask("gold"), frozenset(), 1000, None).shop


def test_no_last_gold_on_food_past_the_outing(p, full):
    """A poor party whose food lasts the hunt, and brings it back over the
    starving line, hunts: its 60 gold stay in its purse, though the grocer
    would take them. One ration short of that, the grocer comes first, at
    the door, and sells the hunt's food and no more."""
    v = everyone(view(gold=60, food=(STARVING + 1,) * 4), armed=True, armoured=True)
    bar = trip_food(p, "hunt", v, True)
    e = p.now(everyone(v, food=bar), full)
    assert (ways(p), e.out) == (["see_lord_british", "hunt"], True)
    p.errands.clear()
    e = p.now(everyone(v, food=bar - 1), full)
    assert (ways(p), e.out) == (["see_lord_british", "hunt", "grocer"], True)


def test_a_party_in_a_shots_reach_steps_out_to_cast_or_rest(p, full):
    v = view(at=Spot(0, 7, 44), signals=frozenset({"in_reach"}), hp=(150, 150, 30, 150), gold=0)
    v = everyone(v, max_mp=25, mp=20, can_heal=True, armed=True, armoured=True)
    e = p.now(v, full)
    assert (ways(p)[-2:], e.emergency) == (["cast_heal", "step_out"], "dying")
    p.errands.clear()
    p.now(everyone(v, mp=0), full)
    assert ways(p)[-1] == "step_out"


def test_a_poor_hungry_party_earns_before_it_starves(p, full):
    """Seeds 9 and 25: almost no gold and the food low. Under the starving
    line it hunts for the grocer's bill while its food lasts a hunt. When
    it does not, 3 gold buy none of the food the hunt packs and nothing
    else leads to it: the pack does not close the hunt that earns its
    price, and the party hunts with the food it has (the controller,
    2026-12-19)."""
    hungry = everyone(view(gold=3, food=(20,) * 4), armed=True, armoured=True)
    e = p.now(hungry, full)
    assert (ways(p), e.out, e.emergency) == (["grocer", "hunt"], True, "starving")
    assert p.errands[0].amount == p.tree.fed
    out = everyone(hungry, food=trip_food(p, "hunt", hungry, False) - 1)
    p.over("failed", out, full, 150)  # nothing came
    e = p.now(out, full)  # the nearest ground set aside, the next too far for its food: it hunts all the same
    assert (ways(p), p.tree.ways[e.way].does, e.out, e.emergency) == (["grocer", "hunt"], "hunt", True, "starving")


@pytest.mark.parametrize("gold, food, way", [
    (99, 24, "grocer"),  # 21 gold short of the bill: it has gold for food, so it buys (the user, 2026-12-23)
    (30, 24, "hunt"),  # under share_gain each: not worth the walk, and the food lasts a hunt
    (99, 4, "grocer"),  # seed 9, turn 8,788 and on: it starved with 99 gold in its purse
    (147, 0, "grocer"),  # seed 9, turn 3,111: at no food it hunted on for the whole bill
    (60, 0, "grocer"),  # not the gold for the starving line each, but for the food to last a hunt: that is bought
    (15, 0, "hunt"),  # 15 gold do not buy the food a hunt packs: it hunts with what it has
])
def test_a_starving_party_buys_what_its_gold_reaches(p, full, gold, food, way):
    """Never nothing for want of the whole bill (the controller, 2026-12-19).
    The emergency's bar is the fed line. With too little gold for it the
    grocer sells what the gold reaches, to a bar the party then holds; with
    next to none the party hunts while its food lasts the hunt."""
    v = everyone(view(gold=gold, food=(food,) * 4), armed=True, armoured=True)
    e = p.now(v, full)
    assert (e.way, e.out) == (way, True)
    if way == "grocer":
        assert e.emergency == "starving" and food < e.amount < p.tree.fed
        after = outcome(e, v, p.tree, p.costs)
        assert all(m.food >= e.amount for m in after.members) and after.gold >= 0


def test_torches_are_paid_for_in_the_lots_the_guild_sells(p, full):
    """Five for 30 gold. Priced singly, a party with 14 gold set out for one,
    was sent away by every guild in the same turn, and took the dearest way
    of all, as nothing else was open (822 of the tournament's 5,850 games)."""
    lot, price = guild_lots()["torch"]
    way, spot = p.tree.ways["buy_torches"], full.spots("guild")[0]
    assert (lot, price) == (5, 30)
    for short, lots in ((1, 1), (4, 1), (5, 1), (6, 2)):
        v = grown(torches=0, gold=4 * price)
        p.now(v, full)
        plan = p._plan(way, Ask("torches", short), frozenset(), v.gold, None)
        assert plan.spends == lots * price
    v = grown(torches=0, gold=price - 1)
    p.now(v, full)
    plan = p._plan(way, Ask("torches", 1), frozenset(), v.gold, None)
    assert plan is None or [lack.need for lack, _ in plan.shop] == ["gold"]  # it earns the rest first
    assert p._stocked(way, Ask("torches", 4), spot, 2 * price + price // 2, price) == 2 * lot  # no part of a lot


def test_the_grocers_bill_counts_what_is_eaten_till_the_purchase(p, full):
    """Seed 9, turn 1,701: with 179 gold for the 176 rations it was short of
    it walked to the grocer, ate 16 on the way, and failed, as the hands now
    wanted 196. What it sets out to buy leaves room for what it uses up till
    it has bought: the hands' own count at the counter comes to no more than
    its gold, whether that reaches the emergency's bar or less."""
    v = everyone(view(gold=179, food=(6,) * 4), armed=True, armoured=True)
    extra = grocers_extra(p, v, full)
    assert extra > 3
    for gold, reaches in ((179, False), (176 + extra, True)):
        p.errands.clear()
        paid = replace(v, gold=gold)
        e = p.now(paid, full)
        assert (e.way, e.out, e.amount == p.tree.fed) == ("grocer", True, reaches)
        held = sum(m.food for m in paid.members) - (extra - len(paid.members))  # at the counter
        assert rations_to_buy(e.amount * len(paid.members), held, len(paid.members)) <= gold


def test_a_party_that_earned_its_gold_buys_at_the_grocer_nearest_it_then(p, full):
    """Discovery 909, turn 21,360: starving at a dungeon it chose the grocer
    nearest there, sold its weapons in Grey for the gold, and walked past
    Grey's own to the one it had chosen, 123 steps off."""
    near, grey = Spot(0, 58, 30), Spot(6, 31, 43)
    v = everyone(view(gold=0, food=(5,) * 4, at=near), armed=True, armoured=True)
    p.now(v, full)
    chosen = p.errands[0].spot
    assert p.errands[0].way == "grocer" and not p.errands[0].out and chosen.map_id != grey.map_id
    paid = replace(v, gold=1000, at=grey)
    p.over("done", paid, full, 100)
    e = p.now(paid, full)
    assert (e.way, e.out, e.spot.map_id) == ("grocer", True, grey.map_id)


def test_an_outing_that_runs_long_starves_into_the_emergency(p, full):
    """The hunt set out with food for its estimate and found nothing for
    four times as long. Nothing in the hands turns it back: at the
    planner's next look the party is under the starving line, and that is
    the emergency."""
    v = everyone(view(gold=200, food=(40,) * 4), armed=True, armoured=True)
    hunt = p.now(v, full)
    assert (hunt.way, hunt.out) == ("hunt", True)
    p.tick(hunt.budget - 1)
    late = everyone(v, food=p.tree.starving - 1)
    e = p.now(late, full)
    assert (e.way, e.emergency) == ("grocer", "starving")
    assert hunt in p.errands  # it waits, and is gone back to


# --- trips below ground (stage 4b) -------------------------------------------------


def unmarked(**kw):
    """At level 5, geared, fit and packed: the Mark of Kings is all its next rise wants."""
    v = view(levels=(MARK_LEVEL,) * 4, gold=0, torches=4, **kw)
    return everyone(v, armed=True, armoured=True, hp=550, max_hp=550)


def test_kings_picked_cheapest_at_perinian(p, full):
    """Of the eleven rods of Kings, the nearest: on Perinian's first level,
    behind the door at (56, 6)."""
    e = p.now(unmarked(), full)
    assert (e.way, e.need, e.spot) == ("touch_kings", "mark:kings", Spot(PERINIAN, 15, 11, 0))
    assert p.costs.gate(e.spot) == (56, 6)
    assert e.spot == min(full.spots("rod:kings"), key=lambda rod: p.costs.travel(unmarked().at, rod))


def test_a_trips_risk_is_part_of_its_cost(p, full):
    """What the way to a rod may take (View.trips, in gold) counts as the
    steps that gold takes to earn: a rod behind a trap that could kill is
    passed over for one a little farther. With no trip priced, nothing changes."""
    first = p.now(unmarked(), full)
    again = Planner(p.tree, p.costs).now(unmarked(trips=lambda way, spot: 0), full)
    assert (again.spot, again.steps) == (first.spot, first.steps)
    behind_a_trap = lambda way, spot: 5000 if way == "touch_kings" and spot == first.spot else 0  # noqa: E731
    other = Planner(p.tree, p.costs).now(unmarked(trips=behind_a_trap), full)
    assert other.way == "touch_kings" and other.spot == Spot(PERINIAN, 11, 15, 0)  # the level's other rod
    whole_dungeon = lambda way, spot: 5000 if spot and spot.map_id == PERINIAN else 0  # noqa: E731
    e = Planner(p.tree, p.costs).now(unmarked(trips=whole_dungeon), full)
    assert e.way == "touch_kings" and e.spot.map_id != PERINIAN


def test_a_trip_with_no_way_is_not_a_way_there(t, c, full):
    """Gold only by short raids. A dungeon whose top holds no chest the party
    knows a way to (a trip of no end of gold) is no place for one: the next
    dungeon is; with none left the raid is no way at all."""
    gold = replace(t.needs["gold"], ways=("raid_short",))

    def planned(trips):
        p = Planner(replace(t, needs={**t.needs, "gold": gold}), c)
        v = replace(grown(level=6, marks=(), torches=TORCHES, trips=trips), members=view(levels=(6,) * 4).members)
        return p.now(v, full), ways(p)

    e, chain = planned(lambda way, spot: 0)
    assert chain == ["buy_weapons", "raid_short"]
    nearest = e.spot
    e, chain = planned(lambda way, spot: math.inf if (way, spot) == ("raid_short", nearest) else 0)
    assert chain == ["buy_weapons", "raid_short"] and e.spot in full.spots("dungeon") and e.spot != nearest
    e, chain = planned(lambda way, spot: math.inf if way == "raid_short" else 0)
    assert "raid_short" not in chain and e.way == "hunt"


@pytest.mark.parametrize("limit", (math.inf, 10**6))
def test_a_rest_that_could_never_meet_its_ask_is_never_chosen(t, c, full, limit):
    """Nobody can heal, so no rest brings the healer's magic: it costs no end
    of steps (view.rest_turns), and no limit, finite or not, lets it through."""
    only = {**t.needs, "heal_mp": replace(t.needs["heal_mp"], ways=("rest",))}
    p = Planner(replace(t, needs=only), c)
    p.now(view(), full)  # the planner looks at this party
    assert rest_turns(p._view, p.tree.test_of(Ask("heal_mp", Spell.SANCTU.cost))) == math.inf
    ask = Ask("heal_mp", Spell.SANCTU.cost)
    assert p._choose(ask, frozenset(), 0, None, limit) is None


def test_the_food_bought_by_the_healer_is_what_the_plan_wants(p, full):
    """Seed 3 (2026-12-21): its food was priced at the grocer nearest the
    party and bought at the one in the healer's town, further off. The longer
    walk ate the gold set aside, on paper: the bar was the 28 rations each
    had already, and the errand was done, and sent again, for ever."""
    v = view(at=Spot(0, 7, 43), hp=(189, 175, 0, 234), gold=66)
    dead = v.members[2]
    foods, golds = (28, 28, 2, 28), (49, 0, 0, 17)
    members = tuple(
        replace(m, food=f, gold=g, max_hp=150 if m is dead else 250, alive=m is not dead, level=1 if m is dead else 2)
        for m, f, g in zip(v.members, foods, golds)
    )
    e = p.now(replace(v, members=members), full)
    assert e.way == "grocer" and e.spot.map_id == next(x for x in p.errands if x.way == "pay_raise").spot.map_id
    assert e.amount > 28


@pytest.mark.parametrize("hp", ((174, 128, 50, 88), (180, 70, 37, 106)))
def test_nobody_rests_for_a_heal_with_the_poison_on(t, c, hp):
    """Discovery seed 28 (2026-12-23): three poisoned, 48 gold, nobody who
    can cure: fourteen rests for the magic of a heal, each of which cost more
    to the poison than the heals brought, till they died of it. Magic comes
    back as well while the party earns the healer's gold."""
    v = view(levels=(2,) * 4, dead=(), gold=12, at=Spot(0, 45, 18))
    v = everyone(v, max_hp=max_hp_at(2), food=80, armed=True, armoured=True, max_mp=0, mp=0)
    members = [replace(m, hp=h, poisoned=i > 0) for i, (m, h) in enumerate(zip(v.members, hp))]
    members[2] = replace(members[2], max_mp=25, mp=7, can_heal=True)
    e = Planner(t, c).now(replace(v, members=tuple(members)), no_fountains())
    assert e.way in ("hunt", "hunt_hurt"), (e.way, e.need, e.emergency)


def short_of_the_cure(level, hp=100, mp=5):
    """Out of doors, one of four poisoned, at ``hp`` percent; who can cure holds ``mp``."""
    v = view(levels=(level,) * 4, dead=(), gold=3000, at=Spot(0, 40, 30))
    v = everyone(v, max_hp=max_hp_at(level), hp=max_hp_at(level), food=400, armed=True, armoured=True, max_mp=99)
    sick = replace(v.members[0], hp=max_hp_at(level) * hp // 100, poisoned=True)
    return replace(v, members=(sick, *v.members[1:3], replace(v.members[3], mp=mp, can_heal=True, can_cure=True)))


@pytest.mark.parametrize("level", (12, 25))
def test_the_cure_is_cast_when_the_magic_is_there_and_not_rested_for(t, c, level):
    """The user, 2026-12-28: the party goes on, poisoned, while the magic for
    the cure comes back on the way; once it is in hand the cure comes first."""
    p = Planner(t, c)
    e = p.now(short_of_the_cure(level), no_fountains())
    assert e.emergency is None and "rest_to_cure" not in ways(p), e
    e = p.now(short_of_the_cure(level, mp=Spell.ALCORT.cost), no_fountains())
    assert (e.way, e.emergency) == ("cast_cure", "poisoned")


@pytest.mark.parametrize("level", (12, 25))
def test_who_would_not_live_till_the_magic_is_back_is_seen_to_first(t, c, level):
    """The poison would bring them near death before that: the cure's magic
    is rested for with the poison on, as a rest for magic needs nobody cured
    first (only a rest to heal does), so it is not priced as the healer's
    visit and a rest after it (seeds 0 and 1, 2026-12-21)."""
    e = Planner(t, c).now(short_of_the_cure(level, hp=t.near_death), no_fountains())
    assert (e.way, e.need) == ("rest_to_cure", "cure_mp")


# --- powders, when at the guild anyway ----------------------------------------------------------


def at_the_guild(p, full, gold, need="torches", waits=(), **kw):
    """What else is bought by a party sent to a guild for ``need``, with ``waits`` below it on the stack."""
    v = everyone(view(gold=gold, **kw), armed=True, armoured=True)
    p.now(v, full)
    p.errands[:] = [Errand(way, need_, None, 10, reserved=reserved) for way, need_, reserved in waits]
    p._served.clear()
    p._look(v, full)
    ask = Ask(need)
    p._send(ask, p._choose(ask, frozenset(), gold, None))
    assert p.errands[-1].out and p.tree.ways[p.errands[-1].way].spot == "guild"
    return p.errands[-1]


@pytest.mark.parametrize("spare, powders, bought", [
    (5, 0, []), (89, 0, [["torches", 10]]), (90, 0, [["time_stops", 1]]), (180, 0, [["time_stops", 2]]),
    (240, 0, [["time_stops", 2], ["torches", 10]]), (900, 0, [["time_stops", 2], ["torches", 30]]),
    (900, 1, [["time_stops", 2], ["torches", 30]]), (900, 2, [["torches", 30]]), (900, 3, [["torches", 30]]),
])
def test_a_party_at_a_guild_tops_up_its_powders_with_gold_to_spare(p, c, full, spare, powders, bought):
    """The user, 2026-12-23: "do i have extra money? great, let me pick up a powder or two".
    Torches are topped up with what the powders leave."""
    bill = p.tree.needs["gems"].test.at_least * c.price("gem")
    e = at_the_guild(p, full, bill + spare, need="gems", powders=powders)
    assert (e.way, e.reserved, e.also) == ("buy_gems", bill, bought)
    assert saved(p).errands[-1] == e


@pytest.mark.parametrize("level, marks, wanted", [(2, (), 0), (6, (), 3), (DEPTHS_LEVEL, ("kings",), 5)])
def test_the_gems_stocked_are_those_of_the_visit_that_wants_the_most(p, level, marks, wanted):
    """The user, 2026-12-28. Of the visits the party is ready for: at level 2
    it is for none, at 6 for the top of a dungeon, with the Mark for the depths."""
    book, door = discovery_book(), Spot(0, 58, 30)
    book.add("unexplored", door)
    book.add("undelved", door)
    p._look(grown(level, marks, unmapped=lambda spot, depth: (spot == door) * (3 if depth else 5)), book)
    assert p._stock(p.tree.ways["buy_gems"]) == wanted


def test_no_gems_are_stocked_where_every_plan_is_known(p, full):
    assert "gems" not in dict(at_the_guild(p, full, 3000, powders=2).also)


def test_powders_are_not_paid_from_another_errands_gold(p, c, full):
    """A trip to Ambrosia that is chosen keeps its gold; what is beyond it is to spare."""
    bill, trip = p.tree.needs["gems"].test.at_least * c.price("gem"), [("ambrosia_stats", "stats", AMBROSIA_GOLD)]
    assert not at_the_guild(p, full, AMBROSIA_GOLD + bill + 5, need="gems", waits=trip).also
    assert at_the_guild(p, full, AMBROSIA_GOLD + bill + 90, need="gems", waits=trip).also == [["time_stops", 1]]


def test_no_powders_in_an_emergency_nor_from_the_gold_for_a_raising(p, full):
    e = at_the_guild(p, full, 1000, need="gems")
    p._served.append((p.tree.emergencies[0], 0))
    assert e.also and not p._beside(p.tree.ways[e.way], 1000)
    p._served.clear()
    mourning = view(dead=(0,), gold=0)
    p._view = mourning
    assert not p._beside(p.tree.ways[e.way], kept(mourning.members) + 5)
    assert p._beside(p.tree.ways[e.way], kept(mourning.members) + 90)


@pytest.mark.parametrize("gold, left", [(457, 0), (RAISING, 0), (RAISING + 200, 200)])
def test_the_quests_errands_leave_a_raising_for_each_of_the_dead_in_the_purse(p, full, gold, left):
    """Discovery seed 914: one dead, 457 gold, 43 short of the raising; with
    no plan for it just then, a quest errand took 447 of it to a grocer
    (design 4.8). An emergency has all there is."""
    v = view(at=Spot(0, 45, 18), hp=(189, 175, 0, 234), gold=gold)
    members = tuple(replace(m, alive=m.hp > 0) for m in v.members)
    p.now(replace(v, members=members), full)
    urgent = p._served[-1][0] if p._served else p.tree.emergencies[0]
    assert p._purse(urgent) == gold
    p._served.clear()
    assert p._purse() == left


def test_a_rest_on_ambrosia_ends_with_the_food_to_leave_it(t, c):
    """Seed 1023 (2026-12-25): near death after the shrines, the party rested
    and cast on Ambrosia till its food was at the starving line, then took
    1,160 turns to a grocer and came to it with none. The line is no food
    for a grocer that far off: a rest there packs the way out's too
    (Costs.leaving, a turn in four). With less, no rest is open, and the
    party sets out for the mainland at once, which is all that food is for."""
    food = next(a for a in t.ways["rest_heal"].pack if a.outing)
    fit, way_out = Ask("hp", t.fit, "living"), rations_eaten(0, c.way_out)

    def there(food, gold=0):
        return replace(_cut(food, gold), at=Spot(AMBROSIA, 32, 54))

    whole = t.rested(food, there(200), fit, t.ways["rest_heal"]).at_least
    assert t.rested(food, there(200), fit, t.ways["rest_heal"], c.way_out).at_least == whole + way_out
    book = no_fountains()
    for held, way in ((whole + way_out, "rest_heal"), (whole + way_out - 1, "rest_near_death")):
        assert Planner(t, c).now(there(held), book).way == way
    # Too little for any rest: not every way is closed. To a healer with the gold; with none, the last resort.
    for gold, way, emergency in ((500, "pay_heal", "dying"), (0, "hunt", None)):
        e = Planner(t, c).now(there(t.starving + way_out, gold), book)
        assert (e.way, e.emergency) == (way, emergency) and e.spot.map_id != AMBROSIA


def test_no_rest_for_a_hunt_for_gold_whose_food_costs_more_than_the_hunt_brings(p, full):
    """Trial (seed 1043, 2026-12-25): the cleric dead, three living under the
    fit line, no gold. A rest to the line by ten turns a point eats more
    food, at the grocer's price, than the hunt it is for brings: the hunt
    sets out as it is. A short rest, which eats less, is still taken."""
    hurt = view(levels=(5,) * 4, dead=(2,), hp=(405, 325, 0, 343), food=(93,) * 4, at=Spot(0, 45, 18))
    hurt = everyone(hurt, armed=True, armoured=True, max_hp=550)
    p.now(hurt, full)
    assert p.errands[0].emergency == "death" and "hunt" in ways(p) and "rest_heal" not in ways(p)
    nearly = replace(hurt, members=tuple(replace(m, hp=max(m.hp, 380)) if m.alive else m for m in hurt.members))
    q = Planner(p.tree, p.costs)
    q.now(nearly, full)
    assert ways(q)[-2:] == ["hunt", "rest_heal"]  # 5 points: 50 turns, 15 rations for three


def test_the_rest_before_a_raid_for_gold_is_never_gone_without(t, c, full):
    """Only a way whose own needs keep a near-death party home may set out
    without its rest (the hunt: "a party not near death"). A raid has no such
    line of its own: the health it packs is its only guard, so it rests,
    whatever the rest eats."""
    hp = Ask("hp")
    p = Planner(replace(t, needs={**t.needs, "hp": replace(t.needs["hp"], ways=("rest_heal",))}), c)  # no other healing
    assert {w.id for w in p.tree.ways.values() if p._kept_home(w, hp)} >= {"hunt"}
    assert not any(p._kept_home(p.tree.ways[w], hp) for w in ("raid", "raid_short"))
    v = everyone(seafarer(torches=TORCHES), level=6)
    v = replace(v, members=tuple(replace(m, hp=m.max_hp * 13 // 20) for m in v.members))  # under the fit line
    p.now(v, full)
    assert ways(p) == ["ambrosia_stats", "raid_short", "rest_heal"]


def test_full_magic_is_asked_at_the_door_by_the_walk_over_sosaria(p, full):
    """The turns below ground on the way are no turns of Sosaria, and a party
    in the dungeon already is not sent out to rest (2026-12-25)."""
    way, door = p.tree.ways["raid"], Spot(17, 1, 1)
    gate = Spot(SOSARIA, *p.costs.gate(door))
    ten_off = Spot(SOSARIA, (gate.x + 10) % 64, gate.y)
    for at, walk in ((gate, 0), (ten_off, 10), (Spot(17, 5, 5, 3), 0)):
        p._look(view(at=at, below=lambda _: 50), full)
        assert p._overland(door, way.spot) == walk, at


def test_a_raid_goes_where_the_chests_known_pay_its_gold_soonest(t, c, full):
    """The nearest dungeon, known at its top alone, brings little: for a lot
    of gold the party goes to one it knows further down, and for a little to the near one."""
    v = seafarer(gold=AMBROSIA_GOLD - 100, torches=30)
    near, far = sorted(full.spots("dungeon"), key=lambda s: c.travel(v.at, s))[:2]
    hauls = {near: (150, 5), far: (900, 80)}
    v = replace(v, haul=lambda does, spot, depth: hauls.get(spot, (2000, 1)) if does == "raid" else None)
    p = Planner(t, c)
    e = p.now(v, full)
    assert (e.need, e.spot) == ("gold", near)
    poor = replace(v, gold=1500)
    e = Planner(t, c).now(poor, full)
    assert e.need == "gold" and e.spot == far and e.way in ("raid", "raid_short")
    assert e.steps == c.travel(poor.at, far) + 900 + 80 * c.do("open_hand", 12)


def raiding(p, level=8):
    """A poisoned party with nobody to cure it and too little gold for a
    healer, on a raid for that gold, as it stands on a chest below ground."""
    v, book = poisoned(grown(level=level, gold=0, at=Spot(0, 56, 6))), no_fountains()
    e = p.now(v, book)
    assert (e.way, p.errands[0].emergency) == ("raid_short", "poisoned")
    return replace(v, at=Spot(FIRE, 5, 5, 0)), e, book


def test_a_raid_opens_its_chests_whatever_it_is_for(p):
    """Discovery 3475 and three like it (2026-12-28): the chest in sight is a
    lower emergency than the poison, and a poisoned party walked over the
    chests it raided for, 30 visits long."""
    v, raid, book = raiding(p)
    assert p.now(v, book) is raid
    chest = replace(v, signals=frozenset({"chest"}))
    e = p.now(replace(chest, tolls=trap(chest)), book)
    assert (e.way, e.need, p.errands[-2]) == ("open_by_hand", "opened", raid)
    p.over("done", v, book, 2)
    assert p.now(v, book) is raid  # and it goes on with the same visit


def test_but_none_whose_trap_may_cost_more_than_its_gold(p):
    v, raid, book = raiding(p)
    chest = replace(v, signals=frozenset({"chest"}), members=tuple(replace(m, hp=40) for m in v.members))
    assert p.now(replace(chest, tolls=trap(chest)), book).way != "open_by_hand"


def test_a_chest_it_could_not_open_is_passed_by(p):
    v, raid, book = raiding(p)
    chest = replace(v, signals=frozenset({"chest"}))
    assert p.now(chest, book).way == "open_by_hand"
    p.over("failed", chest, book, 1)
    assert p.now(chest, book) is raid
