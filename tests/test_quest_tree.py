"""The quest tree file: what it holds, and what the loader refuses."""
import math
import re
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import discovery
from py_exodus.constants import MARK_LEVEL, STAT_MOST, TOP_LEVEL, Profession, Spell
from py_exodus.entities import risk
from py_exodus.entities.character import max_hp_at
from py_exodus.entities.gear import SMITH_KINDS
from py_exodus.hands.jobs import JOBS
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import OPEN_KINDS, SPOT_KINDS
from py_exodus.quest.planner import Errand
from py_exodus.quest.tree import REST, Ask
from py_exodus.entities.upkeep import (
    CURE, RAISE, RECALL, chest_gold_hand, chest_gold_spell, healer_prices, piece_prices, rations_eaten,
)
from py_exodus.quest.view import (
    _MEMBER, _PARTY, CARDS, EXOTIC_KINDS, MARKS, SIGNALS, Member, Spot, Test, kept, measure, too_poor,
)  # fmt: skip
from py_exodus.special_commands import BRIBE
from py_exodus.world.dungeon import ROD_HURT
from py_exodus.world.shots import SURFACE_MOST
from tests.quest_helpers import discovery_book, eaten, everyone, view

ROOT = Path(__file__).resolve().parents[1]

FILE = AssetManager().resolve_path("data", "quest_tree.toml")


def _file():
    return tomllib.loads(FILE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def t():
    return tree.load()


@pytest.fixture(scope="module")
def c():
    return costs.load()


@pytest.fixture(scope="module")
def full():
    return fill.everything()


# --- what the file holds ------------------------------------------------------


def test_the_tree_loads_and_reaches_the_end(t):
    assert t.root == "win" and "hunt" in t.ways
    assert t.ways["hunt"].needs == (Ask("not_dying"),) and t.ways["hunt"].pack == (Ask("hp", t.fit, "living"), STEPS_FOOD)
    assert t.needs["win"].ways == ("enter_castle",)


def test_the_quest_goes_in_this_order(t):
    assert t.ways["enter_castle"].needs == (
        Ask("kitted"),
        Ask("risen"),
        Ask("armed"),
        Ask("armoured"),
        Ask("outfitted:weapons"),
        Ask("outfitted:armour"),
        Ask("exotic:weapon"),
        Ask("exotic:armour"),
        Ask("level", MARK_LEVEL, "all_but_one"),
        Ask("mark:kings"),
        Ask("cure_shrine"),
        Ask("cure_learnt"),
        Ask("mark:fire"),
        Ask("mark:force"),
        Ask("mark:snake"),
        Ask("shrines"),
        Ask("stats"),
        Ask("top_level"),
        Ask("card:love"),
        Ask("card:sol"),
        Ask("card:moons"),
        Ask("card:death"),
        Ask("at_castle"),
        Ask("castle_plan"),
    )
    assert t.ways["enter_castle"].pack == ()  # a party in the Castle is never sent out of it for something


T = tree.load()
ALIVE = Ask("alive")
#: Food for an outing: its bar is what the outing's steps eat; a trip into a dungeon's, over the starving line.
STEPS_FOOD, TRIP_FOOD = (Ask("food", None, "living", outing=word) for word in (tree.STEPS, tree.TRIP))
RISEN = Ask("risen")
FIT = Ask("hp", T.fit, "living")
FULL = Ask("full_mp", None, outing=tree.FULL)  # of magic at the door, by the walk there
GEMS = Ask("gems", None, outing=tree.UNMAPPED)  # one for each level of the visit not mapped
FED = Ask("food", None, outing=tree.ROBBED)  # the need's own, and what the gremlins known on the way take
LEVEL_5 = Ask("level", MARK_LEVEL, "all_but_one")
DEEP = (
    ("marks_dungeons",),
    (Ask("mark:kings"), Ask("level", T.depths_level, "living")),
    (ALIVE, Ask("torches", T.depths_torches), Ask("hp"), FULL, Ask("food")),
)
#: The walk to the rod of Kings: torches for the top of a dungeon, and fit for its fights.
TOUCH_PACK = (ALIVE, Ask("torches", T.top_torches), Ask("hp", T.fit, "living"), FULL, Ask("food"))
AMBROSIA = (
    ("ambrosia", "whirlpool", "shrines", "search"),
    (Ask("mark:kings"), Ask("max_hp"), Ask("ship")),
    (ALIVE, Ask("keys"), Ask("hp", T.fit, "living"), TRIP_FOOD),
)
FOR_CURE, FOR_STATS = (
    (AMBROSIA[0], (Ask(known), *AMBROSIA[1]), (ALIVE, Ask("gold", gold), Ask("keys"), Ask("hp", T.fit, "living"), TRIP_FOOD)) for known, gold in (("cure_shrine", 4500), ("shrines", 9000))
)


@pytest.mark.parametrize(
    "way, gates",
    [
        ("raid", ((), DEEP[1][1:], (ALIVE, Ask("torches"), Ask("hp", T.fit, "living"), FULL, FED))),
        ("raid_short", ((), (LEVEL_5,), (ALIVE, Ask("torches", T.top_torches), Ask("hp", T.fit, "living"), FULL, TRIP_FOOD))),
        ("touch_kings", (("mark_kings",), (Ask("armed"), Ask("armoured"), LEVEL_5), TOUCH_PACK)),
        ("touch_fire", DEEP),
        ("touch_force", DEEP),
        ("touch_snake", DEEP),  # its island by moongate, or by a ship the party has
        ("dig_weapon", (("exotics", "dig", "dig_isles"), (Ask("ship_at_hand"),), (ALIVE, Ask("food")))),
        ("dig_armour", (("exotics", "dig", "dig_isles"), (Ask("ship_at_hand"),), (ALIVE, Ask("food")))),
        ("ambrosia_cards", AMBROSIA),
        ("try_shrines", AMBROSIA),  # no gold: the party has heard of none (the user, 2027-01-01)
        ("ambrosia_cure", FOR_CURE),
        ("ambrosia_stats", FOR_STATS),
        ("visit_dawn", (("dawn",), (), (TRIP_FOOD,))),
        ("dawn_wizard", (("dawn",), (Ask("mark:kings"), Ask("level", 12, "all_but_two")), (ALIVE, Ask("time_stops", 3), Ask("gold", 2 * BRIBE), TRIP_FOOD))),
        ("ask_lord_british", ((), (Ask("level", MARK_LEVEL, "any"), Ask("held_back")), ())),
        ("see_lord_british", ((), (Ask("level_earned", outing=tree.ASKED),), ())),
        ("rise_for_hp", ((), (Ask("experience"),), ())),
        ("rise", ((), (Ask("mark:kings"), Ask("level_earned")), ())),
        ("talk", ((), (), ())),
        ("talk_locked", ((), (Ask("level", MARK_LEVEL, "all_but_two"),), (Ask("gold", 6 * BRIBE), Ask("keys"), TRIP_FOOD))),
        ("oracle_line", ((), (), (Ask("gold", outing=tree.LINE), Ask("keys", 1)))),
        ("pray", (("pray", "circle"), (), ())),
        ("explore", ((), (Ask("level", 3, "all_but_two"),), (ALIVE, FIT, STEPS_FOOD))),
        ("explore_sea", ((), (Ask("ship"),), (ALIVE, Ask("food")))),
        ("explore_depths", ((), DEEP[1], (*DEEP[2][:1], Ask("torches"), *DEEP[2][2:-1], GEMS, FED))),
        ("explore_dungeon", ((), (Ask("level", 3, "all_but_two"),), (ALIVE, FIT, Ask("torches", T.top_torches), FULL, GEMS, FED))),
    ],
)
def test_the_gates(t, way, gates):
    w = t.ways[way]
    assert (w.knows, w.needs, w.pack) == gates


def test_setting_out_wants_everything(t):
    w = t.ways["set_out"]
    assert w.knows == ("snake", "invoke", "evocare", "insert", "card_order") and w.yields == ("at_castle",)
    quest = [a for a in t.ways["enter_castle"].needs if a.need not in ("kitted", "risen", "armed", "armoured", "outfitted:weapons", "outfitted:armour", "at_castle", "castle_plan") and a != LEVEL_5]
    assert list(w.needs) == quest + [Ask("ship")]
    food = w.pack[-1]
    assert w.pack == (ALIVE, Ask("hp"), Ask("mp_pct"), Ask("food", food.at_least, "living")) and food.at_least > t.fed


def test_the_cards_come_with_the_stats(t):
    """The trip for Cards alone is for those the stats trips left behind."""
    cards = tuple(f"card:{c}" for c in CARDS)
    assert t.ways["ambrosia_cure"].yields == ("cure_learnt", "stats", *cards)
    assert t.ways["ambrosia_stats"].yields == ("stats", *cards)
    assert t.ways["ambrosia_cards"].yields == cards
    assert {t.needs[c].ways for c in cards} == {("ambrosia_cards",)}
    assert (t.needs["cure_learnt"].ways, t.needs["stats"].ways) == (("ambrosia_cure",), ("ambrosia_stats",))


def test_near_death_a_hunt_has_its_price_and_a_sale_is_a_sale(t):
    """25% is where "dying" begins. Past it a hunt stakes the game, and is
    not open with the magic for a heal in hand. Gear is sold one way."""
    dying = next(e for e in t.emergencies if e.id == "dying")
    assert t.ways["hunt"].needs == (Ask("not_dying"),) and t.needs["not_dying"].test == dying.off
    assert t.ways["hunt_hurt"].needs == (Ask("no_heal"), Ask("shared"), Ask("sold_out"))
    for smith in ("weapons", "armour"):
        spare = Ask(f"spare_{smith}")
        assert t.ways[f"sell_{smith}"].needs == (Ask("kitted"), spare) and t.ways[f"sell_{smith}"].spot == smith
        assert not t.needs[spare.need].ways
    assert not any(t.needs[n].ways for n in ("not_dying", "near_death", "no_heal", "sold_out"))
    assert {i: w.stakes for i, w in t.ways.items() if w.stakes} == {"hunt_hurt": risk.lost_game()}
    uneven = view(food=(0, 60, 60, 60))
    assert not measure(uneven, t.needs["shared"].test)  # it shares first
    assert t.needs["shared"].test.at_least == t.needs["uneven_food"].test.at_least == t.share_gain


def test_no_heal_in_hand_is_nobody_living_with_its_magic(t):
    heal = Spell.SANCTU.cost
    for can, mp, alive, is_so in ((True, heal, True, False), (True, heal - 1, True, True), (True, 99, False, True), (False, 99, True, True)):
        v = view()
        v = replace(v, members=(replace(v.members[0], mp=mp, max_mp=99, alive=alive, can_heal=can), *v.members[1:]))
        assert measure(v, t.needs["no_heal"].test) == is_so, (can, mp, alive)


def test_a_chest_is_the_spells_while_someone_can_cast_it_or_rest_for_it(t):
    """By hand with no caster living, or with the casters spent and someone
    poisoned or starving: a rest passes its turns in that. Or with someone
    dead whom the gold can't raise (the user, 2026-12-26)."""
    test, cost, line = t.needs["by_hand"].test, Spell.APPAR_UNEM.cost, t.starving
    assert test.at_least == line
    for can, mp, alive, food, poisoned, is_so in (
        (False, 99, True, line, False, True), (True, cost, True, 0, True, False), (True, cost - 1, True, line, False, False),
        (True, cost - 1, True, line - 1, False, True), (True, cost - 1, True, line, True, True), (True, cost, False, line, False, True),
    ):  # fmt: skip
        v = view(food=(food,) * 4)
        first = replace(v.members[0], mp=mp, max_mp=99, alive=alive, can_open=can)
        v = replace(v, members=(first, replace(v.members[1], poisoned=poisoned), *v.members[2:]))
        assert measure(v, test) == is_so, (can, mp, alive, food, poisoned)
        assert measure(replace(v, at=Spot(17, 5, 5, 1)), test)  # below ground always: its toll decides
    price = healer_prices()[RAISE]
    for mp, dead, gold, is_so in ((cost - 1, (3,), 0, True), (cost, (3,), 0, False), (cost - 1, (3,), 9 * price, False), (cost - 1, (), 0, False)):
        v = view(dead=dead, gold=gold)
        v = replace(v, members=(replace(v.members[0], mp=mp, max_mp=99, can_open=True), *v.members[1:]))
        assert measure(v, test) == is_so, (mp, dead, gold)


def test_whoever_can_cure_can_heal_for_less():
    """So a party with the magic for a cure has a heal in hand."""
    assert Spell.SANCTU.cost < Spell.ALCORT.cost
    assert all(Spell.SANCTU.can_cast(p) for p in Profession if Spell.ALCORT.can_cast(p))


def test_every_dungeon_and_sea_errand_wants_everyone_alive(t):
    for w in (
        "raid", "raid_short", "touch_kings", "touch_fire", "touch_force", "touch_snake", "dig_weapon", "dig_armour", "ambrosia_cards", "try_shrines",
        "ambrosia_cure", "ambrosia_stats", "explore_dungeon", "explore_depths", "explore_sea", "set_out", "dawn_wizard",
    ):
        assert ALIVE in t.ways[w].pack, w
    for w in ("hunt", "pay_raise", "cast_raise", "grocer", "fountain", "rest"):
        assert "alive" not in [a.need for a in t.ways[w].pack], w


def test_nobody_goes_to_be_healed_without_food(t):
    """Whoever has food shares it first. That is all: an even but hungry party
    walks straight to the cure, and only a rest, which eats, wants more."""
    for w in ("fountain", "pay_heal"):
        assert Ask("shared") in t.ways[w].needs
        assert "food" not in {a.need for a in t.ways[w].needs + t.ways[w].pack}
    assert Ask("food", t.starving, "living") in t.ways["rest_heal"].pack
    assert Ask("food", None, "living", REST) in t.ways["rest_heal"].pack  # and the food the rest eats
    assert t.needs["shared"].ways == ("share_food",)


def test_shared_is_met_just_when_there_is_nothing_to_share(t):
    for food in ((t.starving - 1,) * 4, (33, 33, 32, 32), (0, 40, 40, 40), (0, 13, 13, 13), (0, 14, 14, 14), (9, 0, 0, 0)):
        v = view(food=food)
        assert measure(v, t.needs["shared"].test) != measure(v, t.needs["uneven_food"].test), food


def test_nobody_sails_for_the_castle_without_its_clues(t):
    """It went there, and all the way back to ask what the Cards are for."""
    assert set(t.ways["enter_castle"].knows) < set(t.ways["set_out"].knows)


def test_only_the_quest_asks_for_earned_levels(t):
    """The planner looks at the quest from the top whenever an errand ends."""
    assert [w.id for w in t.ways.values() if RISEN in w.needs] == ["enter_castle"]


def test_a_short_raid_packs_what_it_uses(t, c):
    """Recorded (1,861 short raids): 19 food a member at most in 95 of 100,
    and 903 steps, which is four torches. The food is the food for the trip:
    what its steps eat, a dungeon's turns counting one in four, over the
    line at which starving would call it off. Autoplay 2.0's own short raid
    is shorter (scripts/quest_costs.py, BELOW): its food is no more than the
    19 recorded, and no less than the visit itself was seen to eat."""
    w, full = t.ways["raid_short"], t.ways["raid"]
    starving = next(e for e in t.emergencies if e.id == "starving")
    assert (w.does, w.cost, w.spot, w.yields) == ("raid", "raid_short", full.spot, full.yields)
    assert (w.needs, full.needs) == ((LEVEL_5,), DEEP[1][1:])  # the raid to the bottom opens with the depths
    assert (w.depth, full.depth) == (t.top_levels, None)  # with none: every level
    packed = {a.need: a.at_least for a in w.pack}
    assert packed["torches"] == t.top_torches and TRIP_FOOD in w.pack and FED in full.pack
    for level in (MARK_LEVEL, 12, TOP_LEVEL):
        walk, inside = 40, c.do("raid_short", level)  # a walk of 40 steps to the dungeon
        food = t.packed(TRIP_FOOD, walk, inside, view()).at_least
        assert food == starving.off.at_least + eaten(walk, inside) and -c.outcome("raid_short", level)["food"] // 4 <= food - t.starving <= 19
    assert {a.need for a in w.pack} == {a.need for a in full.pack}


def test_what_is_bought_to_stock(t):
    """Food, more than ends starving; torches for one raid and the next; and,
    the user's word (2026-12-23), 2 powders: for a party that is there with
    gold to spare."""
    assert {w.buys: w.stock for w in t.ways.values() if w.stock} == {"food": 800, "powder": 2, "torch": 30, "gem": tree.UNMAPPED} and t.ways["grocer"].stock > t.fed


def test_the_bars_the_game_has_are_read_from_it(t):
    """The healer's prices and the healing spells' magic are written by name
    in the tree, and are the game's own figures."""
    prices = healer_prices()
    paid = {w: next(t.packed(a, 0, 0, view()).at_least for a in t.ways[w].pack if a.need == "gold")
            for w in ("pay_cure", "pay_heal", "pay_heal_poor", "pay_raise", "pay_recall")}
    assert paid == {"pay_cure": prices["CURE"], "pay_heal": prices["FULLHEAL"], "pay_heal_poor": prices["FULLHEAL"],
                    "pay_raise": prices["RESURRECT"],
                    "pay_recall": prices["RECALL"]}
    magic = {n: t.needs[n].test.at_least for n in ("heal_mp", "cure_mp", "raise_mp")}
    assert magic == {"heal_mp": Spell.SANCTU.cost, "cure_mp": Spell.ALCORT.cost, "raise_mp": Spell.SURMANDUM.cost}
    raw = _file()
    assert raw["ways"]["pay_raise"]["pack"][0] == "gold at least raising"  # by name, not a copy of the number
    assert t.needs["full_mp"].test.at_least == STAT_MOST


def test_who_raises_the_dead_has_food_for_them(t):
    """Once the gold or the magic is there: the living eat on until it is. The
    sharing itself is a part of the raising."""
    for way in t.needs["alive"].ways:
        first, *others = t.ways[way].pack
        assert first.need in ("gold", "raise_mp") and others[0] == Ask("rations"), way
        assert others[1:] == ([Ask("out_of_reach")] if t.ways[way].does == "cast" else []), way
    assert t.needs["rations"].test == Test("rations", 4 * t.starving)  # what a rest wants for each at the least


def test_the_healer_raises_and_cures_before_he_heals(t):
    heal, poor = t.ways["pay_heal"], t.ways["pay_heal_poor"]
    assert heal.needs == (ALIVE, Ask("shared"), Ask("cured"))
    # The same, but for a party that cannot pay for a raising: it saves for
    # that, and pays only for those near death (the user, 2026-12-20).
    assert poor.needs == (Ask("too_poor"), Ask("near_death"), *heal.needs[1:]) and poor.up_to == t.near_death
    assert replace(poor, id=heal.id, label=heal.label, needs=heal.needs, up_to=None) == heal
    assert t.test_of(Ask("hp", t.fit), poor) == t.test_of(Ask("hp", t.near_death))
    assert t.test_of(Ask("hp", 10), poor) == t.test_of(Ask("hp", 10)) and t.test_of(Ask("hp"), heal) == t.needs["hp"].test


def test_near_death_is_a_living_member_under_the_line(t):
    """The dead have no HP, and are not near death."""
    test = t.needs["near_death"].test
    line = 150 * t.near_death / 100
    for hp, dead, is_so in ((150, (), False), (math.ceil(line), (), False), (math.ceil(line) - 1, (), True), (150, (1,), False)):
        v = view(hp=(150, 0 if dead else 150, 150, hp), dead=dead)
        assert measure(v, test) == is_so != measure(replace(v, members=v.members[3:]), t.needs["not_dying"].test), (hp, dead)


@pytest.mark.parametrize("healer", (True, False))
def test_a_raising_is_priced_at_its_fee(t, healer):
    """And no more, though nobody can heal who is raised (the user, 2026-12-26)."""
    for way, price, ashes in (("pay_raise", RAISE, False), ("pay_recall", RECALL, True)):
        v, fee = view(dead=(1, 2)), healer_prices()[price]
        v = replace(v, members=tuple(replace(m, can_heal=healer, ashes=ashes and not m.alive) for m in v.members))
        assert t.packed(t.ways[way].pack[0], 0, 0, v).at_least == fee and kept(v.members) == 2 * fee
        assert measure(replace(v, gold=fee - 1), t.needs["too_poor"].test) and not measure(replace(v, gold=fee), t.needs["too_poor"].test)


def test_too_poor_is_who_can_raise_none_of_the_dead(t):
    raising, recall = (healer_prices()[kind] for kind in (RAISE, RECALL))
    for dead, ashes, gold, is_so in (
        ((), (), 0, False), ((1,), (), raising - 1, True), ((1,), (), raising, False),
        ((1,), (1,), recall - 1, True), ((1,), (1,), recall, False), ((1, 2), (1,), raising, False),
    ):  # fmt: skip
        v = view(dead=dead, gold=gold)
        v = replace(v, members=tuple(replace(m, ashes=i in ashes) for i, m in enumerate(v.members)))
        assert measure(v, t.needs["too_poor"].test) == is_so, (dead, ashes, gold)


def test_the_fountains_must_be_near_and_want_a_light(t):
    """They are in dungeons: without a torch the dark sends the party out
    again. A fountain is for a party that is near and holds a torch: none
    is bought for it, as the guild may be far, and the party is hurt or
    poisoned all the way there."""
    for w, fed in (("fountain", (Ask("shared"),)), ("cure_fountain", ())):
        lasting = (Ask("lasting", outing=tree.POISON_TOLL),) if w == "cure_fountain" else ()
        gates = (t.fountain_near, (Ask("dungeon_open"), *fed, Ask("torch")), lasting)
        assert (t.ways[w].near, t.ways[w].needs, t.ways[w].pack) == gates
    assert t.needs["torch"].ways == ()  # no way to one: the way is closed without
    assert [w.id for w in t.ways.values() if w.near is not None] == ["fountain", "cure_fountain"]


def test_a_cast_asks_the_spells_real_cost(t):
    for way, need, spell in (
        ("cast_heal", "heal_mp", Spell.SANCTU),
        ("cast_cure", "cure_mp", Spell.ALCORT),
        ("cast_raise", "raise_mp", Spell.SURMANDUM),
    ):
        heals = "heals" if way == "cast_heal" else None  # its bar: the heals it is asked for (view.heal_magic)
        assert t.ways[way].pack[0] == Ask(need, outing=heals) and t.test_of(Ask(need)) == Test(need, spell.cost, "any")


def test_what_is_bought_is_paid_in_gold(t):
    """At a price of its own (the game's, where it has one: the bars test
    reads them), or at the price of what it buys."""
    for way in ("pub_line", "oracle_line"):  # the next line's (Book.next_line)
        assert t.ways[way].pack[0].outing == tree.LINE and t.packed(t.ways[way].pack[0], 5, 9, view(), line=30).at_least == 30
    for way in ("pay_heal", "pay_cure", "pay_raise", "pay_recall"):
        assert any(a.need == "gold" and t.packed(a, 0, 0, view()).at_least > 0 for a in t.ways[way].pack), way
    for way in ("grocer", "buy_torches", "buy_keys"):
        assert t.ways[way].pack == (Ask("gold"),), way


def test_a_price_by_the_piece_names_the_thing_bought(t):
    bought = {w.id: w.buys for w in t.ways.values() if w.buys}
    assert bought == {"grocer": "food", "buy_torches": "torch", "buy_keys": "key", "buy_weapons": "dagger", "buy_armour": "cloth", "buy_gems": "gem", "buy_powders": "powder"}
    assert set(bought.values()) <= set(piece_prices())


def test_what_is_met_in_pieces_is_counted_as_the_cost_table_does(t):
    assert {n.id: (n.counted, n.piece) for n in t.needs.values() if n.counted} == {
        "gold": ("gold", 1), "experience": ("exp", 100), "level_earned": ("exp", 100), "hp": ("healed", 1), "ship": ("ship", 1000),
    }  # fmt: skip
    outcomes = costs.load().outcomes
    for need in t.needs.values():
        for way in need.ways if need.counted else ():
            assert all(need.counted in band for band in outcomes[t.ways[way].cost]), way


def test_the_gear_bought_is_the_cheapest_there_is(t):
    assets = AssetManager()
    assets.load_definitions()
    prices = piece_prices()
    for way, kind in (("buy_weapons", "WEAPON"), ("buy_armour", "ARMOR")):
        vendors = [v for town in range(1, 13) for v in assets.get_vendors_for_map(town) if v.vendor_type == kind]
        assert prices[t.ways[way].buys] == min(i.price for v in vendors for i in v.items)
        assert t.ways[way].needs == (Ask("kitted"),)


def test_emergencies_in_the_specs_order(t):
    """Poison first, as it takes 1 HP a turn and hunger 5 every 10; then food
    before wounds: starving before dying (the user, 2026-12-18). A shooter it
    can get at is fought before anything but a danger (the user, 2026-12-23:
    "ENGAGE [if no emergency]"), by a party two shots can't kill (measured,
    2026-12-25), though it starves: starving begins a thousand steps before
    the food is gone, and the fight takes two or three (proposed, 2026-12-26;
    random-ish 39 walked fifteen squares to a grocer through nine volleys of a
    dragon it could have fought), and though it is poisoned: that is slow (the user,
    2026-12-29). A chest in sight is opened last (round 4). A torch in hand
    is lit before any but a way out: it is one turn, and a party that left for
    food or a cure walked the whole way in the dark (the user, 2026-12-22). A town whose
    guards hunt the party is left before its food, wounds and poison are seen
    to: with guards about no healer or grocer there is reached."""
    assert [e.id for e in t.emergencies] == [
        "hunted", "unlit", "under_fire", "shooter", "poisoned", "poisoned_by_fountain", "poisoned_held_in", "starving",
        "dying", "dying_held_in", "no_light", "death", "chest", "gate",
    ]
    by_id = {e.id: e for e in t.emergencies}
    assert by_id["dying"].off == Test("hp_pct", t.near_death, "living") == t.needs["not_dying"].test
    assert by_id["dying_held_in"].off == by_id["dying"].off  # near death: one line
    assert by_id["dying"].fill == Test("heal_pct", t.fit, "living")  # healed: one line
    assert by_id["dying_held_in"].fill == by_id["dying"].fill
    assert by_id["starving"].off == Test("food", t.starving, "living")
    assert by_id["starving"].fill == Test("food", t.fed, "living") and t.fed > t.starving
    assert by_id["unlit"].ways == ("light_torch",) and by_id["no_light"].ways == ("leave",)
    assert by_id["unlit"].signal == by_id["no_light"].signal == "dark"
    assert t.ways["light_torch"].needs == (Ask("torch"),) and not t.needs["torch"].ways  # no torch: only the way out
    assert (by_id["shooter"].signal, by_id["shooter"].ways, by_id["shooter"].needs) == (
        "shooter", ("engage",), (Ask("not_dying"), Ask("shot_proof"), Ask("alive")),
    )  # none of the dangers above it, also one nothing can be done about; and the hit points for two shots
    assert t.needs["shot_proof"].test == Test("hp", 2 * SURFACE_MOST + 1, "living") and not t.needs["shot_proof"].ways
    assert (by_id["under_fire"].signal, by_id["under_fire"].ways, by_id["under_fire"].needs) == (
        "under_fire", ("end_shooting",), (Ask("near_death"),),
    )  # someone near death while a shooter can hit the party: that ends first (the user, 2026-12-24)
    assert by_id["under_fire"].need == "hp" and t.ways["end_shooting"].up_to == t.near_death and t.ways["end_shooting"].rests
    # Out of the fire only for the rest it ends in: all that rest packs, but being out of reach, which it sees to.
    assert t.ways["end_shooting"].pack == tuple(a for a in t.ways["rest_near_death"].pack if a != Ask("out_of_reach"))
    assert by_id["hunted"].ways == ("leave",) and by_id["hunted"].signal == "hunted"
    assert [by_id[e].need for e in ("dying", "poisoned", "starving", "death")] == ["hp", "cured", "food", "alive"]


def test_emergencies_stop_well_above_where_they_start(t):
    pairs = [(e.off, e.fill) for e in t.emergencies if e.off and e.fill]
    assert len(pairs) == 3
    for off, fill_ in pairs:
        assert fill_.at_least > off.at_least
        assert fill_.who == off.who
        # The poisoned are healed for ten points less, but are as near to death.
        assert (off.measure, fill_.measure) in (("hp_pct", "heal_pct"), ("food", "food"))


def test_an_emergency_met_by_its_own_ways_always_has_a_free_one(t):
    for e in t.emergencies:
        # Where it is held in the party may have to carry on. A gate in sight
        # is let pass by a party not fit or not fed for it: it closes by itself.
        # With no torch left it is "no_light" that sees to the dark.
        if e.ways and not e.need and e.id not in ("gate", "unlit"):
            assert any(not t.ways[w].needs and not t.ways[w].pack and not t.ways[w].knows for w in e.ways), e.id


def test_the_dead_keep_the_party_from_the_fountains_of_other_places(t):
    inside, outside = Spot(17, 3, 3, 1), Spot(0, 49, 34)
    test = t.needs["dungeon_open"].test
    assert t.needs["dungeon_open"].ways == ()
    for at in (outside, inside, Spot(4, 3, 3)):
        assert measure(view(at=at), test)
        assert measure(view(at=at, dead=(2,)), test) == (at == inside)


def test_poison_and_death_set_off_their_emergencies(t):
    by_id = {e.id: e for e in t.emergencies}
    assert measure(view(), by_id["death"].off) and measure(view(), by_id["poisoned"].off)
    assert not measure(view(dead=(2,)), by_id["death"].off)


def test_resting_wants_no_poison_and_some_food(t):
    """Poison and hunger take HP faster than rest gives it, so a rest to heal
    wants nobody poisoned, as does one for the magic of a heal (seed 28,
    2026-12-23); a rest for the cure's does not, as the poison leaves the
    magic be (seeds 0 and 1, 2026-12-21: the healer was paid for the
    cure with the cure's magic a short rest away). Outside, no turn is
    passed in a shot's reach: the party steps out of it first; and none on
    an isle, where the loss of its ship would strand it (seeds 3 and 98)."""
    assert t.ways["rest"].needs == t.ways["rest_to_cure"].needs == ()
    food = (Ask("food", t.starving, "living"), Ask("food", None, "living", REST))  # the line, and what it eats
    assert t.ways["rest_to_cure"].pack == (Ask("ashore"), Ask("out_of_reach"), *food)
    for way in ("rest", "rest_heal", "rest_near_death"):
        assert t.ways[way].pack == (Ask("cured"), *t.ways["rest_to_cure"].pack), way
    assert t.needs["cure_mp"].ways == ("rest_to_cure",)
    assert t.needs["out_of_reach"].ways == ("step_out",) and t.needs["ashore"].ways == ("go_home",)


def test_no_spell_is_cast_in_a_shots_reach(t):
    """A cast outside a fight is a turn where the party stands, as a rest
    is: the party steps out of every shot's reach first (seeds 78 and 96)."""
    casts = [w for w in t.ways.values() if w.does == "cast"]
    assert {w.id for w in casts} == {"cast_heal", "heal_to_last", "cast_cure", "cast_raise"}
    assert all(w.pack[-1] == Ask("out_of_reach") for w in casts)


def test_no_way_is_left_out(t):
    used = {w for n in t.needs.values() for w in n.ways} | {w for e in t.emergencies for w in e.ways}
    assert used == set(t.ways)


def test_labels_read_as_one_sentence(t):
    """Way, then need: "Walking to the fountain, to heal, for the Mark of
    Fire". A need is "to do something", or a thing that takes "for"."""
    assert t.ways["fountain"].label == "Walking to the fountain"
    assert t.needs["hp"].label == "to heal"
    assert t.needs["mark:fire"].label == "the Mark of Fire"
    for w in t.ways.values():
        assert w.label[0].isupper() and w.label.split()[0].endswith("ing"), w.id
    for label in [n.label for n in t.needs.values()] + [e.label for e in t.emergencies]:
        assert label and not label.startswith("for ") and label[-1] != ".", label
    quest = [t.needs[a.need].label for a in t.ways["enter_castle"].needs]
    assert not [label for label in quest if label.startswith("to ")]
    assert all(e.label.startswith("to ") for e in t.emergencies)


# --- the names it is checked against -------------------------------------------


def test_every_spot_the_walkthrough_fills_has_a_known_kind(full):
    assert set(full.to_dict()["spots"]) == set(SPOT_KINDS) - set(OPEN_KINDS) - {"shrine", "in_circle", "told"}  # each is known which, and where


# --- every need can be reached -------------------------------------------------


def _lacks(t, v, book, way):
    """What the way asks for that is not so, by the planner's rule."""
    short = [a.need for a in way.needs + way.pack if not a.may_lack and not measure(v, t.test_of(a))]
    unknown = not book.knows(*way.knows) or (way.spot and not book.spots(way.spot))
    return ["learn"] * bool(unknown) + short


def _chains(t, v, book, closed=()):
    """The errands down to the one to do first, for each way that is open and
    each need that can be met, every fountain out of reach. Found from what
    lacks nothing upwards, so no way ever leads round to itself."""
    lacks = {w.id: _lacks(t, v, book, w) for w in t.ways.values() if w.near is None and w.id not in closed}
    ways, needs = {}, {}
    while True:
        new = {w: [w, *(needs[lack[0]] if lack else [])] for w, lack in lacks.items() if w not in ways and all(n in needs for n in lack)}
        if not new:
            return ways, needs
        ways.update(new)
        for n in t.needs.values():
            if n.id not in needs and (way := next((w for w in n.ways if w in ways), None)):
                needs[n.id] = ways[way]


def _open(t, v, book, way_id, closed=()):
    return _chains(t, v, book, closed)[0].get(way_id)


def _reach(t, v, book, need):
    return _chains(t, v, book)[1].get(need)


def _nothing_to_share(t, v, need):
    """The one need whose way is closed just because it is met; and a chest
    to open, with none in sight; and the heal before a cure, which wants the
    magic in hand."""
    if need.id == "lasting":
        return not measure(v, t.needs["heal_ready"].test)
    if need.id == "opened":
        return not measure(v, t.needs["chest_seen"].test)
    return need.id == "shared" and measure(v, need.test)


#: What a party with no ship has no way to.
NO_SHIP = {"exotic:weapon", "exotic:armour", "at_castle", "castle_plan", "win"}

PARTIES = {
    "new": dict(gold=600),
    "one dead, no money": dict(dead=(0,), gold=0),
    "one dead at level 9, no money": dict(levels=(9,) * 4, dead=(0,), gold=0),
    "hungry and broke": dict(food=(0,) * 4, gold=0),
}


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize("party", PARTIES)
def test_every_need_can_be_reached(t, full, party, walkthrough):
    """None of these parties has a caster. Each has a ship; without one the
    digs are closed, and with them the end, until a hunt brings one: what is
    left to do is the planner's last resort, which is a hunt."""
    v = view(**PARTIES[party], ship=True)
    book = full if walkthrough else discovery_book()
    on_foot = {n.id for n in t.needs.values() if n.ways and not _reach(t, replace(v, ship=False), book, n.id)}
    assert on_foot >= NO_SHIP and _reach(t, replace(v, ship=False), book, "ship")[0] == "hunt"
    for need in t.needs.values():
        if not need.ways:
            # No caster: nothing to be done.
            closed = ("body", "uneven_food", "not_dying", "near_death", "no_heal", "too_poor", "spare_weapons", "spare_armour", "sold_out", "free_to_go", "free_to_cure", "poison_waits", "free_to_raise", "by_hand", "ship_at_hand", "heal_ready")
            assert need.id in ("dungeon_open", *closed) or not measure(v, need.test), need.id
            continue
        assert _reach(t, v, book, need.id) or _nothing_to_share(t, v, need), need.id


def test_a_party_with_no_caster_is_never_told_to_cast(t, full):
    v = view(dead=(0,))
    for way in ("cast_heal", "cast_cure", "cast_raise"):
        assert _open(t, v, full, way) is None
    for way in ("rest", "pay_heal", "pay_cure", "pay_raise"):
        assert _open(t, v, full, way), way


def _poisoned(v):
    return replace(v, members=(replace(v.members[0], poisoned=True), *v.members[1:]))


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize(
    "v", (_poisoned(view(hp=(30,) * 4)), view(hp=(30,) * 4, food=(0,) * 4)), ids=("poisoned", "starving")
)
def test_the_poisoned_and_the_starving_do_not_just_rest(t, full, v, walkthrough):
    """Broke as well, and with no caster: not to heal."""
    book = full if walkthrough else discovery_book()
    assert _open(t, view(hp=(30,) * 4), book, "rest_heal") == ["rest_heal"]
    chain = _open(t, v, book, "rest_heal")
    # Hunting for the gold, near death as it is, or asking where there is a shop.
    assert chain and chain[-1] == ("hunt_hurt" if walkthrough else "talk") and len(chain) > 1
    v = everyone(v, hp=60)  # nothing but what keeps it alive is looked for nearer to death
    for need in t.needs.values():
        if need.ways and need.id not in NO_SHIP:
            assert _reach(t, v, book, need.id) or _nothing_to_share(t, v, need), need.id


@pytest.mark.parametrize("craft", ("heal", "cure", "raise"))
def test_a_caster_out_of_mp_rests_then_casts(t, full, craft):
    v = view()
    v = replace(v, members=(replace(v.members[0], max_mp=70, **{f"can_{craft}": True}), *v.members[1:]))
    if craft == "raise":
        v = replace(v, members=(*v.members[:3], replace(v.members[3], alive=False)))
    way = t.ways[f"cast_{craft}"]
    assert [measure(v, t.test_of(a)) for a in way.needs + way.pack] == [True] * len(way.needs) + [False] + [True] * (len(way.pack) - 1)
    assert _open(t, v, full, way.id) == [way.id, "rest_to_cure" if craft == "cure" else "rest"]


def test_the_dead_are_raised_with_hunted_gold(t, full):
    v = view(dead=(0,), gold=0)
    chain = _reach(t, v, full, "alive")
    assert chain[0] == "pay_raise" and chain[-1] == "hunt"


def test_ashes_take_a_recall_which_is_dearer(t):
    """A resurrection does nothing for ashes; parties cast it and offered
    the healer its price for good."""
    assert t.needs["alive"].ways == ("cast_raise", "pay_raise", "pay_recall")
    assert Ask("body") in t.ways["cast_raise"].needs and t.ways["pay_raise"].needs == (Ask("body"),)
    assert t.ways["pay_recall"].needs == () and t.ways["pay_recall"].pack[0] == Ask("gold", outing="recalling")
    assert healer_prices()[RECALL] > healer_prices()[RAISE]


def test_a_discovery_party_talks_first(t):
    """In a town it is safe at any level, and that is where the grocers are."""
    assert _reach(t, view(gold=600), discovery_book(), "armed") == ["buy_weapons", "talk"]


def test_lord_british_is_asked_by_one_he_turns_down(t):
    """He names the Mark to a member past level 4 who has earned the next
    level, and to nobody else."""
    v = view(levels=(MARK_LEVEL,) * 4)
    assert _open(t, v, discovery_book(), "ask_lord_british") == ["ask_lord_british", "hunt"]
    v = replace(v, members=(replace(v.members[0], held_back=True), *v.members[1:]))
    assert _open(t, v, discovery_book(), "ask_lord_british") == ["ask_lord_british"]


def test_learning_of_the_mark_of_kings_never_waits_on_experience(t):
    """Past level 4 nobody rises without the Mark, so experience (and any
    higher level) can't be had until the party has learned where it is."""
    v = view(levels=(MARK_LEVEL,) * 4, gold=600)
    book = discovery_book()
    book.learn("dawn")
    book.add("dawn", Spot(0, 37, 53))
    book.add("walled_in", Spot(0, 37, 53))
    stuck = replace(t, needs={**t.needs, "experience": replace(t.needs["experience"], ways=())})

    def open_ways(tr):
        return {w for w in tr.needs["learn"].ways if _open(tr, v, book, w, ("enter_castle", "touch_kings"))}

    assert open_ways(t) - {"explore_depths"} == open_ways(stuck)  # those are for level 9
    assert {"talk", "explore", "ask_lord_british"} <= open_ways(t)
    assert "visit_dawn" in open_ways(t) and "dawn_wizard" not in open_ways(t)


def test_asking_lord_british_only_teaches(t):
    assert t.ways["ask_lord_british"].yields == ("learn",)


def test_the_highest_level_waits_for_the_mark_of_kings(t):
    """Not experience first: nobody past the Mark of Kings' level can have
    any without it."""
    assert t.needs["top_level"].ways == ("rise",) and t.needs["top_level"].test == Test("level", TOP_LEVEL, "everyone")
    assert [a.need for a in t.ways["rise"].needs] == ["mark:kings", "level_earned"]
    waiting = t.needs["level_earned"].test  # and then one visit, with all of it earned
    for due, met in ((15, True), (14, False)):
        members = tuple(replace(m, level=10, ready_to_rise=due) for m in view().members)
        assert measure(replace(view(), members=members), waiting) == met
    assert Ask("level") not in [a for w in t.ways.values() for a in w.needs]


def test_levels_earned_are_fetched(t):
    test = t.needs["risen"].test
    # One member alone counts: a Cleric stayed at level 10 with experience for 39.
    for due, met in (((0, 0, 0, 0), True), ((0, 0, 1, 0), False), ((1, 0, 1, 0), False)):
        members = tuple(replace(m, ready_to_rise=n) for m, n in zip(view().members, due, strict=True))
        assert measure(replace(view(), members=members), test) == met
    assert t.needs["risen"].ways == ("rise_early",)


def test_food_is_packed_last_where_there_is_more_to_fetch(t):
    """Every other errand eats it: packed sooner, it is fetched twice."""
    for w in t.ways.values():
        needs = [a.need for a in w.pack]
        if "food" in needs:
            assert needs[-1] == "food", w.id


def test_every_way_to_learn_at_a_place_stops_when_there_is_no_more_to_learn(t):
    """``explore``, ``explore_dungeon`` and the rest are done at kinds of place
    that are crossed off. The others are crossed off as shops, or are Dawn."""
    ways = {w: t.ways[w].spot for w in t.needs["learn"].ways}
    assert {w for w, spot in ways.items() if spot not in OPEN_KINDS} == {"pub_line", "oracle_line", "pray", "visit_dawn"}
    assert set(ways.values()) >= set(OPEN_KINDS)


# --- what the loader refuses ---------------------------------------------------


@pytest.fixture
def slip():
    """The tree of the real file after ``change`` has been made to its data."""
    def build(change):
        data = _file()
        change(data)
        return tree.build(data)

    return build


def test_the_file_loads_from_a_path(tmp_path, t):
    path = tmp_path / "tree.toml"
    path.write_text(FILE.read_text(encoding="utf-8"), encoding="utf-8")
    assert tree.load(path) == t


def test_a_slip_in_the_writing_names_its_line(tmp_path):
    path = tmp_path / "tree.toml"
    path.write_text('root = "win"\nstarving = = 25\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        tree.load(path)


@pytest.mark.parametrize("name", [*tree.LINES, "root", "needs", "ways", "emergencies"])
def test_a_name_at_the_top_is_neither_misspelt_nor_left_out(slip, name):
    """A line that was not there counted as 0, and asked for nothing."""
    with pytest.raises(ValueError, match=f"the top of the file: unknown name '{name}t'"):
        slip(lambda d: d.update({name + "t": d.pop(name)}))
    with pytest.raises(ValueError, match=f"the top of the file: '{name}' is missing"):
        slip(lambda d: d.pop(name))


def test_a_line_is_a_whole_number(slip):
    with pytest.raises(ValueError, match="the top of the file: 'fit' is a whole number, not '70'"):
        slip(_set("fit", value="70"))


def test_only_what_is_learned_may_leave_out_its_test(slip, t):
    assert "test" not in _file()["needs"]["learn"] and t.needs["learn"].test is None
    with pytest.raises(ValueError, match="food: only a learned need has no test"):
        slip(lambda d: d["needs"]["food"].pop("test"))


def test_a_guild_sells_powders_to_stock_before_torches(t):
    """The planner spends the gold to spare in the order the ways stand in; gems last."""
    assert [w.id for w in t.ways.values() if w.stock and w.spot == "guild"] == ["buy_powders", "buy_torches", "buy_gems"]


@pytest.mark.parametrize("said, ask", [
    ("level", Ask("level")),
    ("keys at least 1", Ask("keys", 1)),
    ("cured for anyone", Ask("cured", None, "any")),
    ("level at least mark_level for all but one", Ask("level", MARK_LEVEL, "all_but_one")),
    ("food at least trip for the living", TRIP_FOOD),
])
def test_a_condition_is_a_sentence(slip, said, ask):
    pack = slip(lambda d: d["ways"]["set_out"]["pack"].insert(0, said)).ways["set_out"].pack
    assert pack[0] == ask and pack[0].said == said


def test_the_file_explains_every_name_a_condition_may_use():
    """At its top: whoever edits it need not read the code."""
    text = FILE.read_text(encoding="utf-8")
    top = text[text.index("# How a condition is written"):text.index("# Lines\n")]
    names = [*_MEMBER, *_PARTY, *tree.game_bars(), "starving_all", *tree.WORDS, *tree.WHO]
    names += [f"mark:{m}" for m in MARKS] + [f"exotic:{k}" for k in EXOTIC_KINDS] + [f"card:{c}" for c in CARDS]
    names += [f"{head}:{kind}" for head in ("outfitted", "spares") for kind in SMITH_KINDS] + ["done:NEED"]
    assert [n for n in names if not re.search(rf"(?<![\w:]){re.escape(n)}(?![\w:])", top)] == []


def test_the_data_page_lists_every_job_signal_and_kind_of_place():
    page = (ROOT / "docs" / "autoplay-2-data.md").read_text(encoding="utf-8")
    ways = page[page.index("### Ways\n"):page.index("### Emergencies\n")]
    kinds = {k for k in SPOT_KINDS if not k.startswith("moongate:")}
    assert [n for n in sorted(JOBS.keys() | kinds) if f"| `{n}`" not in ways and f", `{n}`" not in ways] == []
    assert [s for s in SIGNALS if f"| `{s}` |" not in page[page.index("### Emergencies\n"):]] == []


def test_a_typing_slip_names_the_node(slip):
    with pytest.raises(ValueError, match="raid: unknown need 'levle' in 'levle at least 5'"):
        slip(lambda d: d["ways"]["raid"]["needs"].append("levle at least 5"))


def _set(*keys, value):
    def change(d):
        for k in keys[:-1]:
            d = d[k]
        d[keys[-1]] = value

    return change


@pytest.mark.parametrize(
    "change, names",
    [
        (_set("ways", "raid", "pack", value=["tarches at least 10"]), "raid.*tarches"),
        (_set("ways", "raid", "yields", value=["glod"]), "raid.*glod"),
        (_set("ways", "raid", "spot", value="dungoen"), "raid.*dungoen"),
        (_set("ways", "dig_weapon", "knows", value=["digg"]), "dig_weapon.*digg"),
        (_set("ways", "raid", "needs", value=["level at least 5 for evryone"]), "raid.*evryone"),
        (_set("ways", "raid", "needs", value=["learn at least 5"]), "raid.*learn"),
        (_set("ways", "raid", "pakc", value=[]), "raid.*pakc"),
        (_set("ways", "raid", "cost", value="riad"), "raid.*riad"),
        (_set("ways", "raid", "does", value="riad"), "raid: unknown job 'riad'"),
        (_set("ways", "grocer", "buys", value=None), "grocer.*buys"),
        (_set("ways", "pay_heal", "buys", value="food"), "pay_heal.*buys"),
        (_set("ways", "pay_heal", "stock", value=5), "pay_heal.*stock"),
        (_set("ways", "rest_heal", "each", value=True), "rest_heal.*each"),
        (_set("ways", "hunt_hurt", "stakes", value="lost_gam"), "hunt_hurt.*stakes"),
        (_set("ways", "hunt_hurt", "stakes", value=-1), "hunt_hurt.*stakes"),
        (_set("ways", "pay_heal_poor", "up_to", value="near_deth"), "pay_heal_poor.*up_to"),
        (_set("ways", "pay_heal", "each", value=2), "pay_heal.*each"),
        (_set("ways", "grocer", "stock", value="150"), "grocer.*stock"),
        (_set("ways", "grocer", "reserve", value="500"), "grocer.*reserve"),
        (_set("ways", "buy_keys", "reserve", value=500), "buy_keys.*reserve"),
        (_set("ways", "raid", "pack", value=["torches at least ten"]), "raid.*'ten' in 'torches at least ten'"),
        (_set("ways", "raid", "needs", value=["level atleast 5 for all but one"]), "raid.*'level atleast 5 for all but one'"),
        (_set("needs", "food", "test", value="food at least 1.5 for the living"), "food.*'1.5'"),
        (_set("emergencies", 9, "off", value="hp_pct at least -25 for the living"), "dying.*'-25'"),
        (_set("needs", "food", "ways", value=["grocer", "rest"]), "food.*rest"),
        (_set("emergencies", 2, "id", value="dying"), "dying.*twice"),
        (_set("needs", "food", "ways", value=["grocre"]), "food.*grocre"),
        (_set("needs", "food", "test", value="fodo for the living"), "food: unknown measure 'fodo' in 'fodo for the living'"),
        (_set("needs", "food", "test", value="food at least 1"), "food.*who, in 'food at least 1'"),
        (_set("needs", "food", "test", value=["food", 100, "living"]), "food: can't read"),
        (_set("needs", "food", "sort", value="pakced"), "food.*pakced"),
        (_set("needs", "win", "test", value="done:wni"), "win.*wni"),
        (_set("emergencies", 9, "need", value="ph"), "dying.*ph"),
        (_set("emergencies", 9, "off", value="hp_ptc at least 25 for the living"), "dying.*hp_ptc"),
        (_set("emergencies", 9, "fill", value="hp_ptc at least 70 for the living"), "dying.*hp_ptc"),
        (_set("emergencies", 0, "ways", value=["laeve"]), "hunted.*laeve"),
        (_set("emergencies", 0, "signal", value="hutned"), "hunted.*hutned"),
        (_set("emergencies", 0, "signal", value=None), "hunted"),
        (_set("emergencies", 5, "best", value="grocer"), "poisoned_by_fountain.*grocer"),
        (_set("emergencies", 8, "need", value=None), "dying"),
        (_set("root", value="wni"), "wni"),
        (_set("ways", "talk_locked", "pack", value=["gold at least line"]), "talk_locked: only a pub or an oracle"),
    ],
)
def test_other_slips_name_the_node_too(slip, change, names):
    with pytest.raises(ValueError, match=names):
        slip(change)


def test_a_packed_need_must_come_down_to_a_free_way(slip):
    # Torches only from a raid, which has a gate.
    def raid_for_torches(d):
        d["needs"]["torches"]["ways"] = ["raid"]
        d["ways"]["raid"]["yields"].append("torches")

    with pytest.raises(ValueError, match="torches: a packed need"):
        slip(raid_for_torches)
    # Bought ones are sound only while gold has a free way.
    with pytest.raises(ValueError, match="a packed need"):
        slip(_set("needs", "gold", "ways", value=["raid"]))


def test_gold_has_a_free_way_only_in_the_last_resort(slip):
    """The hunt has a gate, which the last resort passes by. Every other way
    to gold has one that can be shut."""
    slip(_set("needs", "gold", "ways", value=["hunt"]))
    with pytest.raises(ValueError, match="a packed need"):
        slip(_set("needs", "gold", "ways", value=["raid", "raid_short", "hunt_hurt", "sell_weapons"]))


def test_packed_needs_that_go_round_in_a_circle_are_refused(slip):
    """Keys want torches, and torches keys."""
    def circle(d):
        d["ways"]["buy_keys"]["pack"] = ["torches at least 1", "gold"]
        d["ways"]["buy_torches"]["pack"] = ["keys at least 1", "gold"]

    with pytest.raises(ValueError, match="a packed need"):
        slip(circle)


def test_the_last_resort_settles_a_circle(slip):
    """Food wants gold, gold a hunt, and the hunt food: the last resort is
    taken whatever it packs (the design: it needs nothing, so it is always
    open), as the planner takes it."""
    def circle(d):
        d["needs"]["gold"]["ways"] = ["hunt"]
        d["ways"]["hunt"]["pack"] = ["food at least starving for the living"]

    assert slip(circle).ways["hunt"].pack == (Ask("food", slip(circle).starving, "living"),)


def test_the_hunt_packs_health_to_the_fit_line(t):
    """Round 5: the hunt sets out healed to the fit line, the line a party
    near death is healed up to. Casting is one of the ways."""
    assert t.ways["hunt"].pack[0] == Ask("hp", t.fit, "living")
    assert "cast_heal" in t.needs["hp"].ways
    assert t.ways["raid"].pack[2] == t.ways["raid_short"].pack[2] == Ask("hp", t.fit, "living")
    by_id = {e.id: e for e in t.emergencies}
    assert by_id["dying"].fill == Test("heal_pct", t.fit, "living")


@pytest.mark.parametrize("outside, inside, rations", [
    (100, 0, 10), (95, 0, 10), (91, 0, 10), (1, 0, 1), (0, 0, 0),
    (0, 400, 10), (0, 361, 10), (41, 400, 15), (53, 0, 6), (7, 13, 2),
])
def test_the_rations_an_outing_eats_are_the_games(outside, inside, rations):
    """A ration lasts 10 turns on Sosaria and 40 off it. The figure is
    counted here by playing the turns (Party.age_chars)."""
    assert eaten(outside, inside) == rations == rations_eaten(outside, inside)


def test_food_for_the_trip_is_a_packs_bar(t, slip):
    """An outing that leaves the towns a while packs it: the hunt, the
    raids, Ambrosia and the visits behind a town's locked doors. Its bar is what the steps eat, 10 turns a ration on Sosaria and
    40 anywhere else (Party.age_chars), on top of the starving line, to come
    back over it. The hunt stays by a town: a party under the line already
    still hunts for the grocer's bill while its food lasts. It is no gate,
    and no shop errand packs it (the user, 2026-12-19)."""
    assert {w.id for w in t.ways.values() if STEPS_FOOD in w.pack} == {"hunt", "explore"}
    trips = {"raid_short", "ambrosia_cards", "try_shrines", "ambrosia_cure", "ambrosia_stats", "talk_locked", "visit_dawn", "dawn_wizard"}
    assert {w.id for w in t.ways.values() if TRIP_FOOD in w.pack} == trips
    assert t.packed(STEPS_FOOD, 5, 48, view()) == replace(STEPS_FOOD, at_least=t.starving + 6)
    hungry = view(food=(150, 150, 150, t.starving - 1))
    assert t.packed(STEPS_FOOD, 5, 48, hungry) == replace(STEPS_FOOD, at_least=6)
    assert t.packed(TRIP_FOOD, 41, 400, hungry).at_least == t.starving + 15  # into no dungeon hungry
    assert t.packed(TRIP_FOOD, 41, 400, view()) == replace(TRIP_FOOD, at_least=t.starving + 15)
    assert t.packed(Ask("food"), 50, 0, view()) == Ask("food")
    # The way off Ambrosia before the walk eats a quarter, as a place does (seed 1018, 2026-12-25).
    assert t.packed(STEPS_FOOD, 5, 48, view(), slow=400).at_least == t.starving + 16
    assert t.packed(TRIP_FOOD, 41, 400, view(), slow=400).at_least == t.starving + 25
    assert {a.outing for w in t.ways.values() for a in w.needs if a.outing} == {tree.ASKED}  # of the words, a gate knows but this
    with pytest.raises(ValueError, match="hunt"):
        slip(_set("ways", "hunt", "needs", value=["food at least steps for the living"]))
    # A hunt with no way to that food goes with what it has; a raid does not.
    assert STEPS_FOOD.may_lack and t.packed(STEPS_FOOD, 5, 48, view()).may_lack
    assert not TRIP_FOOD.may_lack and not Ask("food").may_lack
    with pytest.raises(ValueError, match="hunt: unknown amount 'stps'"):
        slip(_set("ways", "hunt", "pack", value=["food at least stps for the living"]))


def test_a_packed_need_may_come_down_through_several_others(slip):
    """Keys want torches, torches want gold, gold has a free way."""
    t = slip(_set("ways", "buy_keys", "pack", value=["torches at least 1", "gold"]))
    assert t.ways["buy_keys"].pack == (Ask("torches", 1), Ask("gold"))


def test_each_smith_is_sold_his_own_kind(t):
    for spares in ((), ("weapons",), ("armour",), ("weapons", "armour")):
        v = view(spares=frozenset(spares))
        assert measure(v, t.needs["spare_weapons"].test) == ("weapons" in spares)
        assert measure(v, t.needs["spare_armour"].test) == ("armour" in spares)
        assert measure(v, t.needs["sold_out"].test) == (not spares)


# --- where the party is held in ---------------------------------------------------------------------


@pytest.mark.parametrize("hold", (Spot(2, 32, 62), Spot(11, 1, 32)))
def test_in_the_last_castle_and_in_dawn_nothing_but_a_death_calls_the_party_out(t, hold):
    """They have emergencies of their own, which are met where the party
    stands; the others are gated shut there."""
    inside, outside = view(at=hold), view(at=Spot(0, 10, 53))
    inn = {e.id for e in t.emergencies if e.needs == (Ask("held_in"),)}
    out = {e.id for e in t.emergencies if e.needs == (Ask("free_to_go"),)}
    assert (inn, out) == (
        {"dying_held_in", "poisoned_held_in"}, {"hunted", "dying", "starving"}
    )  # fmt: skip
    assert next(e for e in t.emergencies if e.id == "poisoned").needs == (Ask("free_to_cure"),)
    assert not measure(inside, t.needs["free_to_cure"].test) and measure(outside, t.needs["free_to_cure"].test)
    for at, yes, no in ((inside, "held_in", "free_to_go"), (outside, "free_to_go", "held_in")):
        assert measure(at, t.needs[yes].test) and not measure(at, t.needs[no].test)
    by_id = {e.id: e for e in t.emergencies}
    for e in inn:
        there, other = by_id[e], by_id[e.removesuffix("_held_in")]
        assert (there.need, there.off, there.fill) == (other.need, other.off, other.fill)
        assert there.ways and all(t.ways[w].spot is None for w in there.ways)


def test_an_emergencys_own_ways_are_ways_to_its_need(slip):
    i = next(i for i, e in enumerate(tree.load().emergencies) if e.id == "dying_held_in")
    with pytest.raises(ValueError, match="dying_held_in.*cast_cure"):
        slip(_set("emergencies", i, "ways", value=["cast_cure"]))
    with pytest.raises(ValueError, match="dying_held_in.*nowhere"):
        slip(_set("emergencies", i, "needs", value=["nowhere"]))
    with pytest.raises(ValueError, match="held_in.*held_out"):
        slip(_set("needs", "held_in", "test", value="held_out"))


def test_a_ship_comes_from_a_hunt_alone(t):
    """The user, 2026-12-21: no errand of its own for a ship; the party goes
    on hunting. On Ambrosia the walk wins one (hands/sea)."""
    assert t.needs["ship"].ways == ("hunt",) and t.needs["ship_at_hand"].ways == ()
    assert t.needs["ship"].test == t.needs["ship_at_hand"].test


def test_the_quest_goes_to_ambrosia_for_the_cure_first(t):
    """The user, 2026-12-21: as early as the tree lets it, which is with the
    Mark of Kings; and first to try the shrines, if it doesn't know those the cure comes by."""
    for way in ("enter_castle", "set_out"):
        needs = [a.need for a in t.ways[way].needs]
        at = needs.index("mark:kings")
        assert needs[at : at + 4] == ["mark:kings", "cure_shrine", "cure_learnt", "mark:fire"]


# --- the starving line and the spare ----------------------------------------------------


def test_the_starving_line_is_written_once(slip):
    """Every bar written "starving" is the tree's line, wherever it is."""
    t = slip(_set("starving", value=30))
    by_id = {e.id: e for e in t.emergencies}
    assert t.starving == 30 and by_id["starving"].off == Test("food", 30, "living")
    assert Ask("food", 30, "living") in t.ways["rest"].pack and Ask("food", 30, "living") in t.ways["rest_heal"].pack
    for way in ("rest", "rest_heal"):  # and a rest of no turns packs the line
        assert t.rested(t.ways[way].pack[-1], view(), Ask("hp", 100, "living"), t.ways[way]) == Ask("food", 30, "living", REST)
    assert by_id["starving"].fill == Test("food", T.fed, "living")  # only the line moves


def test_a_bar_must_be_a_number_or_the_line(slip):
    with pytest.raises(ValueError, match="hunt: unknown amount 'hungry' in 'not_dying at least hungry'"):
        slip(_set("ways", "hunt", "needs", value=["not_dying at least hungry"]))


def test_the_spare_is_a_whole_number(t, slip):
    assert t.needs["rations"].spare == 10 and t.needs["food"].spare == 0
    with pytest.raises(ValueError, match="rations: 'spare' is a whole number"):
        slip(_set("needs", "rations", "spare", value=0.1))



def test_a_chest_in_sight_is_opened_by_the_spell_else_by_hand(t):
    """User decisions 2026-12-18. The chest spell when someone living can
    cast it, a rest for its magic first if need be (the rests' own packs keep
    it out of every shot's reach); by hand only when nobody living can, now or after a rest it can afford.
    Each is weighed against its risks: the shots on the walk to the chest,
    and by hand its trap (entities/risk.py). Its magic is the game's."""
    chest = next(e for e in t.emergencies if e.id == "chest")
    assert (chest.signal, chest.need, chest.ways) == ("chest", "opened", ())
    assert t.needs["opened"].ways == ("cast_open", "open_by_hand")
    seen = Ask("chest_seen")
    assert t.ways["cast_open"].needs == (seen, Ask("can_open")) and t.ways["cast_open"].pack == (Ask("open_mp"),)
    assert t.needs["open_mp"].test == Test("open_mp", Spell.APPAR_UNEM.cost, "any")
    assert t.needs["open_mp"].ways == ("rest_by_chest",)
    assert Ask("out_of_reach") in t.ways["rest"].pack
    assert t.ways["open_by_hand"].needs == (seen, Ask("by_hand"))
    assert t.ways["open_by_hand"].pack == ()
    assert t.ways["cast_open"].risks == ("chest_walk",)
    assert t.ways["open_by_hand"].risks == ("chest_walk", "chest_trap")
    assert "bomb_proof" not in t.needs


def test_a_chest_in_sight_is_a_way_to_gold(t):
    """User 2026-12-18: "What are they hunting for? Gold." Beside the hunt,
    wherever gold is sought; one outing brings a chest's expected gold, the
    game's (entities/upkeep), not the cost table's median: all of it by the
    spell, which springs no trap, less a bomb's share by hand."""
    assert {"cast_open", "open_by_hand"} <= set(t.needs["gold"].ways)
    assert t.ways["cast_open"].brings == {"gold": chest_gold_spell()}
    assert t.ways["open_by_hand"].brings == {"gold": chest_gold_hand()}
    assert all("gold" in t.ways[way].yields for way in ("cast_open", "open_by_hand"))


def test_a_chest_brings_less_by_hand_than_by_the_spell():
    """By hand, a bomb now and then leaves no booty (world/chests.py); the
    figures themselves are pinned once, in test_one_place.py."""
    assert 0 < chest_gold_hand() < chest_gold_spell()


# --- the dungeon ways (stage 4b) -----------------------------------------------


def test_top_levels_has_one_home(t, slip):
    """How many levels the top of a dungeon is: the tree's line. The short
    raid and the exploration of the top carry it as their depth: with
    another figure on that one line, each of them has the other figure."""
    assert t.top_levels == 3
    assert {i for i, w in t.ways.items() if w.depth is not None} == {"raid_short", "explore_dungeon"}
    other = slip(lambda d: d.update(top_levels=2))
    for tree_ in (t, other):
        assert tree_.ways["raid_short"].depth == tree_.ways["explore_dungeon"].depth == tree_.top_levels
    assert other.top_levels == 2


@pytest.mark.parametrize("bad", [0, -1, "deep", 1.5])
def test_a_ways_depth_is_a_count_of_levels(slip, bad):
    with pytest.raises(ValueError, match="raid_short.*depth"):
        slip(lambda d: d["ways"]["raid_short"].update(depth=bad))


def test_touch_pack_heals_above_the_rod(t):
    """The rod takes ROD_HURT from whoever touches it, and nobody touches it
    who would die of it (the hands' touch). The walk's pack is the fit line,
    as a short raid's: that leaves even a member of the least HP there is
    more than the rod takes."""
    pack = {a.need: a for a in t.ways["touch_kings"].pack}
    assert pack["hp"] == Ask("hp", t.fit, "living") and pack["hp"] in t.ways["raid_short"].pack
    assert max_hp_at(1) * t.fit // 100 > ROD_HURT
    assert pack["torches"].at_least == t.top_torches  # the rod is at the top: not a raid's to the bottom


def test_in_the_dark_a_torch_or_the_way_out(t):
    """Lighting comes first; it wants a torch, which nothing on the spot
    gets: without one the only way is out."""
    assert [e.ways for e in t.emergencies if e.signal == "dark"] == [("light_torch",), ("leave",)]
    light = t.ways["light_torch"]
    assert (light.does, light.cost, light.needs, light.pack) == ("ignite", "light_torch", (Ask("torch"),), ())
    assert t.needs["torch"].test == Test("torches", 1) and t.needs["torch"].ways == ()


# --- stage 7: the lines for finding out -----------------------------------------


def test_the_region_is_the_trees(t):
    assert t.region == 16


def test_the_gate_is_the_last_emergency(t):
    assert [e.id for e in t.emergencies[-2:]] == ["chest", "gate"]
    gate = t.emergencies[-1]
    assert (gate.signal, gate.ways, gate.need) == ("gate", ("step_through",), None)
    assert t.ways["step_through"].needs == (Ask("hp", t.fit, "living"), Ask("fed_for_gate"))


def test_learning_has_the_gates_and_the_isles_last(t):
    assert t.needs["learn"].ways[-2:] == ("explore_gate", "dig_isle")
    assert t.ways["explore_gate"].spot == "unstepped" and t.ways["dig_isle"].spot == "isle"
    assert t.ways["buy_gems"].buys == "gem" and t.needs["gems"].ways == ("buy_gems",)
    assert t.needs["castle_plan"].ways == ("explore_castle",)


def test_nobody_looks_round_the_last_castle_but_who_set_out_for_it(t):
    """With no way to a Card a party went to look the Castle over without it,
    hurt and short of magic (seed 736, 2026-12-24): the look round asks for
    all that setting out does."""
    assert t.ways["explore_castle"].needs == (Ask("at_castle"),) and t.needs["at_castle"].ways == ("set_out",)
    assert {Ask(f"card:{card}") for card in CARDS} < set(t.ways["set_out"].needs)
    assert {a.need for a in t.ways["set_out"].pack} == {"alive", "hp", "mp_pct", "food"}


def test_a_gem_is_packed_for_each_level_not_mapped(t):
    """The two explorations pack a gem for each level of their visit whose
    plan is not known: the count is asked of the player, as the way below
    is (View.unmapped), for the way's spot and its depth (none: every
    level). No number is the tree's."""
    assert {w.id for w in t.ways.values() if GEMS in w.pack} == {"explore_dungeon", "explore_depths"}
    door, asked = Spot(0, 10, 10), []

    def unmapped(spot, depth):
        asked.append((spot, depth))
        return 2

    assert t.packed(GEMS, 5, 100, view(unmapped=unmapped), door, t.top_levels) == replace(GEMS, at_least=2)
    assert t.packed(GEMS, 5, 100, view(unmapped=unmapped), door, None).at_least == 2
    assert asked == [(door, t.top_levels), (door, None)]
    assert t.packed(GEMS, 5, 100, view(), door, None).at_least == 0  # a view that knows no dungeon: none


def test_the_food_known_gremlins_will_take_is_packed(t):
    """On top of the need's own bar. Discovery seeds 808 and 911 went back
    into one dungeon for 170,000 turns with food for none of them."""
    assert {w.id for w in t.ways.values() if FED in w.pack} == {"explore_dungeon", "explore_depths", "raid"}
    door, own = Spot(0, 10, 10), t.needs["food"].test.at_least
    robbed = {("raid", door, t.top_levels): 25, ("raid", door, None): 125}
    for depth, taken in ((t.top_levels, 25), (None, 125)):
        assert t.packed(FED, 5, 100, view(robbed=lambda *asked: robbed[asked]), door, depth, does="raid").at_least == own + taken
        light = [t.packed(TRIP_FOOD, 5, 100, v, door, depth, does="raid").at_least for v in (view(), view(robbed=lambda *asked: robbed[asked]))]
        assert light[1] - light[0] == taken  # and by a trip with a light pack
    assert t.packed(FED, 5, 100, view(), door, None).at_least == own


def test_the_taster_is_the_trees(t):
    """The fittest tastes an unknown fountain only over this percent of
    their most HP (the old autoplay's figure, hands-what-was-forgotten.md);
    the tree's line, and every order carries it."""
    from py_exodus.player.orders import order_for

    assert t.taster_pct == 60
    order = order_for(Errand("explore_dungeon", "learn", Spot(0, 1, 1), 0), t.ways["explore_dungeon"], t)
    assert order.taster == t.taster_pct


def test_a_visit_to_a_dungeon_packs_the_magic_the_walk_does_not_bring(t):
    """Magic comes back every turn on Sosaria and every fourth below, so the
    party goes down full of it (the user, 2026-12-25): it sets out with what
    the walk to the door does not bring by itself."""
    fighter, cleric = Member(20, 900, 900, 0, 0, 200), Member(20, 900, 900, 40, 99, 200)
    party = replace(view(), members=(fighter, cleric))
    assert t.packed(FULL, 30, 100, party).at_least == 69
    assert not measure(party, t.test_of(t.packed(FULL, 30, 100, party)))
    assert measure(party, t.test_of(t.packed(FULL, 59, 100, party)))
    assert measure(party, t.test_of(t.packed(FULL, 500, 900, party)))
    assert t.packed(FULL, 30, 100, replace(party, members=(replace(cleric, mp_a_turn=2),))).at_least == 39
    dead = replace(party, members=(fighter, replace(cleric, alive=False)))
    assert measure(dead, t.test_of(t.packed(FULL, 0, 100, dead)))
    # Going in from outside only: in the dungeon already, it stays.
    door = Spot(17, 1, 1)
    assert t.packed(FULL, 0, 100, replace(party, at=Spot(17, 5, 5, 3)), door).at_least == 0
    assert t.packed(FULL, 0, 100, replace(party, at=Spot(18, 5, 5, 3)), door).at_least == 99
    below = {w.id for w in t.ways.values() if w.does in ("raid", "touch", "explore_dungeon")}
    assert below == {w.id for w in t.ways.values() if FULL in w.pack}
