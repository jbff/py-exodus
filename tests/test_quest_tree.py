"""The quest tree file: what it holds, and what the loader refuses."""
import json
from dataclasses import replace

import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import discovery
from py_exodus.constants import Spell
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import FACTS, SPOT_KINDS, Book
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import CARDS, Spot, Test, measure
from tests.quest_helpers import view


@pytest.fixture(scope="module")
def t():
    return tree.load()


@pytest.fixture(scope="module")
def full():
    return fill.everything()


# --- what the file holds ------------------------------------------------------


def test_the_tree_loads_and_reaches_the_end(t):
    assert t.root == "win" and "hunt" in t.ways
    assert t.ways["hunt"].needs == () and t.ways["hunt"].pack == ()
    assert t.needs["win"].ways == ("enter_castle",)


def test_the_quest_goes_in_this_order(t):
    assert t.ways["enter_castle"].needs == (
        Ask("geared"),
        Ask("level", 5, "all_but_one"),
        Ask("mark:kings"),
        Ask("exotics"),
        Ask("mark:fire"),
        Ask("mark:force"),
        Ask("mark:snake"),
        Ask("stats"),
        Ask("level", 25, "everyone"),
        Ask("card:love"),
        Ask("card:sol"),
        Ask("card:moons"),
        Ask("card:death"),
        Ask("at_castle"),
    )
    assert t.ways["enter_castle"].pack == (Ask("hp", 100, "living"), Ask("mp_pct", 100, "living"))


ALIVE = Ask("alive", 1, "everyone")
FREE = Ask("free")
LEVEL_5 = Ask("level", 5, "all_but_one")
DEEP = (
    ("marks_dungeons",),
    (Ask("mark:kings"), Ask("level", 9, "living")),
    (ALIVE, Ask("torches", 30), Ask("food", 100, "living"), Ask("hp", 100, "living"), Ask("healers_mp", 20, "living")),
)
AMBROSIA = (
    ("ambrosia", "whirlpool", "shrines", "search"),
    (Ask("mark:kings"), Ask("max_hp", 450, "living"), Ask("ship")),
    (ALIVE, Ask("food", 150, "living"), Ask("keys", 8)),
)
FOR_STATS = (*AMBROSIA[:2], (ALIVE, Ask("food", 150, "living"), Ask("gold", 4500), Ask("keys", 8)))


@pytest.mark.parametrize(
    "way, gates",
    [
        ("raid", ((), (LEVEL_5,), (ALIVE, Ask("torches", 10), Ask("food", 100, "living"), Ask("hp", 70, "living")))),
        ("touch_kings", (("mark_kings",), (Ask("geared"), LEVEL_5), (ALIVE, Ask("torches", 10), Ask("food", 100, "living")))),
        ("touch_fire", DEEP),
        ("touch_force", DEEP),
        ("touch_snake", DEEP),
        ("dig", (("exotics", "dig", "dig_isles"), (Ask("mark:kings"), Ask("ship")), (ALIVE, Ask("food", 100, "living")))),
        ("ambrosia_cards", AMBROSIA),
        ("ambrosia_stats", FOR_STATS),
        ("dawn_wizard", (("dawn",), (FREE, Ask("mark:kings"), Ask("level", 12, "all_but_two")), (ALIVE, Ask("gold", 1000)))),
        ("ask_lord_british", ((), (FREE, Ask("level", 5, "any")), ())),
        ("capture", ((), (LEVEL_5,), (ALIVE,))),
        ("see_lord_british", ((), (Ask("experience"),), ())),
    ],
)
def test_the_gates(t, way, gates):
    w = t.ways[way]
    assert (w.knows, w.needs, w.pack) == gates


def test_setting_out_wants_everything(t):
    w = t.ways["set_out"]
    assert w.knows == ("snake", "invoke", "evocare") and w.yields == ("at_castle",)
    quest = [a for a in t.ways["enter_castle"].needs if a.need not in ("geared", "at_castle") and a != LEVEL_5]
    assert list(w.needs) == quest + [Ask("ship")]
    assert w.pack == (ALIVE, Ask("food", 200, "living"))


def test_the_cards_come_with_the_stats(t):
    """The trip for Cards alone is for those the stats trips left behind."""
    cards = tuple(f"card:{c}" for c in CARDS)
    assert t.ways["ambrosia_stats"].yields == ("stats", *cards)
    assert t.ways["ambrosia_cards"].yields == cards
    assert {t.needs[c].ways for c in cards} == {("ambrosia_cards",)}
    assert t.needs["stats"].ways == ("ambrosia_stats",)


def test_every_dungeon_and_sea_errand_wants_everyone_alive(t):
    for w in (
        "raid", "touch_kings", "touch_fire", "touch_force", "touch_snake", "dig", "ambrosia_cards",
        "ambrosia_stats", "search_dungeon", "set_out", "capture", "dawn_wizard",
    ):
        assert ALIVE in t.ways[w].pack, w
    for w in ("hunt", "pay_raise", "cast_raise", "grocer", "fountain", "rest"):
        assert "alive" not in [a.need for a in t.ways[w].pack], w


def test_the_fountains_must_be_near_and_are_free(t):
    for w in ("fountain", "cure_fountain"):
        assert (t.ways[w].near, t.ways[w].needs, t.ways[w].pack) == (60, (Ask("free"), Ask("dungeon_open")), ())
    assert [w.id for w in t.ways.values() if w.near is not None] == ["fountain", "cure_fountain"]


def test_a_cast_asks_the_spells_real_cost(t):
    for way, need, spell in (
        ("cast_heal", "heal_mp", Spell.SANCTU),
        ("cast_cure", "cure_mp", Spell.ALCORT),
        ("cast_raise", "raise_mp", Spell.SURMANDUM),
    ):
        assert t.ways[way].pack == (Ask(need, spell.cost, "any"),)


def test_what_is_bought_is_paid_in_gold(t):
    fixed = {
        "pay_heal": 200, "pay_cure": 100, "pay_raise": 500, "pub_line": 150, "oracle_line": 800, "bribe": 100,
    }
    for way, gold in fixed.items():
        assert Ask("gold", gold) in t.ways[way].pack, way
    for way in ("grocer", "buy_torches", "buy_keys"):
        assert t.ways[way].pack == (Ask("gold"),), way


def test_a_price_by_the_piece_names_the_thing_bought(t):
    bought = {w.id: w.buys for w in t.ways.values() if w.buys}
    assert bought == {"grocer": "food", "buy_torches": "torch", "buy_keys": "key"}
    prices = costs.load().prices
    assert set(bought.values()) <= set(prices)


def test_what_is_met_in_pieces_is_counted_as_the_cost_table_does(t):
    assert {n.id: (n.counted, n.piece) for n in t.needs.values() if n.counted} == {
        "gold": ("gold", 1), "experience": ("exp", 100),
    }  # fmt: skip
    outcomes = costs.load().outcomes
    for need in t.needs.values():
        for way in need.ways if need.counted else ():
            assert all(need.counted in band for band in outcomes[t.ways[way].cost]), way


def test_gear_costs_the_cheapest_set_for_four(t):
    assets = AssetManager()
    assets.load_definitions()
    vendors = [v for town in range(1, 13) for v in assets.get_vendors_for_map(town)]

    def cheapest(shop_type):
        return min(i.price for v in vendors if v.vendor_type == shop_type for i in v.items)

    gold = 4 * (cheapest("WEAPON") + cheapest("ARMOR"))
    assert t.ways["buy_gear"].pack == (Ask("gold", gold),)
    assert gold <= 4 * 150  # a new party can buy it on its first day


def test_emergencies_in_the_specs_order(t):
    assert [e.id for e in t.emergencies] == [
        "under_fire", "dying", "pinned", "shut_in", "poisoned", "starving", "no_light", "death",
    ]
    by_id = {e.id: e for e in t.emergencies}
    assert by_id["dying"].off == Test("hp_pct", 25, "living")
    assert by_id["dying"].fill == Test("hp_pct", 70, "living")
    assert by_id["starving"].off == Test("food", 25, "living")
    assert by_id["starving"].fill == Test("food", 50, "living")
    assert by_id["under_fire"].ways == ("move_on", "step_out", "engage")
    assert (by_id["no_light"].signal, by_id["no_light"].fill) == ("dark", Test("torches", 10))
    assert by_id["pinned"].ways == ("walk_through", "engage")
    assert by_id["shut_in"].ways == ("wait", "bribe", "fight")
    assert [by_id[e].need for e in ("dying", "poisoned", "starving", "no_light", "death")] == [
        "hp", "cured", "food", "light", "alive",
    ]  # fmt: skip


def test_emergencies_stop_well_above_where_they_start(t):
    pairs = [(e.off, e.fill) for e in t.emergencies if e.off and e.fill]
    assert len(pairs) == 2
    for off, fill_ in pairs:
        assert fill_.at_least > off.at_least
        assert (fill_.measure, fill_.who) == (off.measure, off.who)


def test_an_emergency_met_by_its_own_ways_always_has_a_free_one(t):
    for e in t.emergencies:
        if e.ways:
            assert any(not t.ways[w].needs and not t.ways[w].pack and not t.ways[w].knows for w in e.ways), e.id


def test_leaving_is_for_the_dark_and_the_cheapest_way_to_light(t):
    """Outside it is closed, and torches are to be bought. With no way to
    those the party hunts on, which is always open and always the dearest."""
    assert t.needs["light"].ways == ("leave", "buy_torches", "hunt_on")
    assert t.ways["leave"].needs == (Ask("in_dark"),) and t.needs["in_dark"].ways == ()
    assert measure(view(signals=frozenset({"dark"})), t.needs["in_dark"].test)
    assert not measure(view(), t.needs["in_dark"].test)
    last = t.ways["hunt_on"]
    assert (last.spot, last.needs, last.pack, last.knows) == (None, (), (), ())
    table = costs.load()
    for level in (1, 5, 10, 25):
        assert table.do("leave", level) < table.do("town", level) < table.do("hunt_on", level)


def test_a_pinned_party_gets_free_before_it_walks_for_relief(t):
    """Or it would try every healer, grocer and town in turn, and by the time
    the last had failed the first would be open again."""
    walked = {w for n in ("hp", "cured", "food", "learn") for w in t.needs[n].ways} - {"cast_heal", "cast_cure", "rest"}
    assert {w.id for w in t.ways.values() if FREE in w.needs} == walked
    assert all(t.ways[w].needs[0] == FREE for w in walked)
    assert t.needs["free"].ways == ("walk_through", "engage")
    assert measure(view(), t.needs["free"].test)
    assert not measure(view(signals=frozenset({"pinned"})), t.needs["free"].test)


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
    """Poison and hunger take HP faster than rest gives it. They are gates,
    not pack: money for a cure is then earned only once the healer can be
    walked to."""
    assert t.ways["rest"].needs == (Ask("cured", 1, "living"), Ask("food", 25, "living"))
    assert t.ways["rest"].pack == ()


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


def test_the_facts_are_the_notebooks():
    assert FACTS == tuple(discovery.FACT_NOTES)


def test_every_spot_the_walkthrough_fills_has_a_known_kind(full):
    assert set(full.to_dict()["spots"]) == set(SPOT_KINDS) - {"untalked"}


# --- every need can be reached -------------------------------------------------


def _open(t, v, book, way_id, path=()):
    """The planner's rule for an open way, with every fountain out of reach.
    Returns the errands from this way down to the one to do first, or None."""
    w = t.ways[way_id]
    if way_id in path or w.near is not None:
        return None
    path = (*path, way_id)
    short = [a for a in w.needs + w.pack if not measure(v, t.test_of(a))]
    if not book.knows(*w.knows) or (w.spot and not book.spots(w.spot)):
        short.insert(0, Ask("learn"))
    first = None
    for ask in short:
        chain = _reach(t, v, book, ask.need, path)
        if chain is None:
            return None  # one closed need closes the way: look no further
        first = first or chain
    return [way_id] + (first or [])


def _reach(t, v, book, need, path=()):
    for way in t.needs[need].ways:
        chain = _open(t, v, book, way, path)
        if chain:
            return chain
    return None


def _discovery_book():
    book = Book()
    book.add("town", Spot(0, 45, 18))
    book.add("lord_british", Spot(1, 32, 15))
    book.add("town", Spot(0, 46, 19))
    book.add("untalked", Spot(0, 46, 19))
    return book


PARTIES = {
    "new": dict(gold=600),
    "one dead, no money": dict(dead=(0,), gold=0),
    "one dead at level 9, no money": dict(levels=(9,) * 4, dead=(0,), gold=0),
    "hungry and broke": dict(food=(0,) * 4, gold=0),
}


@pytest.mark.parametrize("walkthrough", (True, False))
@pytest.mark.parametrize("party", PARTIES)
def test_every_need_can_be_reached(t, full, party, walkthrough):
    """None of these parties has a caster."""
    v = view(**PARTIES[party])
    book = full if walkthrough else _discovery_book()
    for need in t.needs.values():
        if not need.ways:
            # No caster and no darkness: nothing to be done.
            assert need.id == "dungeon_open" or not measure(v, need.test), need.id
            continue
        assert _reach(t, v, book, need.id), need.id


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
    """Broke as well, and with no caster."""
    book = full if walkthrough else _discovery_book()
    assert _open(t, view(hp=(30,) * 4), book, "rest") == ["rest"]
    chain = _open(t, v, book, "rest")
    assert chain and chain[-1] == "hunt" and len(chain) > 1
    for need in t.needs.values():
        if need.ways:
            assert _reach(t, v, book, need.id), need.id


@pytest.mark.parametrize("craft", ("heal", "cure", "raise"))
def test_a_caster_out_of_mp_rests_then_casts(t, full, craft):
    v = view()
    v = replace(v, members=(replace(v.members[0], max_mp=70, **{f"can_{craft}": True}), *v.members[1:]))
    way = t.ways[f"cast_{craft}"]
    assert [measure(v, t.test_of(a)) for a in way.needs + way.pack] == [True, False]
    assert _open(t, v, full, way.id) == [way.id, "rest"]


def test_the_dead_are_raised_with_hunted_gold(t, full):
    v = view(dead=(0,), gold=0)
    assert _reach(t, v, full, "alive") == ["pay_raise", "hunt"]


def test_a_discovery_party_hunts_until_it_can_look_around(t):
    v = view(gold=600)
    assert _reach(t, v, _discovery_book(), "geared")[-1] == "hunt"
    v = view(levels=(3, 3, 1, 1), gold=600)
    assert _reach(t, v, _discovery_book(), "geared") == ["buy_gear", "talk"]


def test_learning_of_the_mark_of_kings_never_waits_on_experience(t):
    """Past level 4 nobody rises without the Mark, so experience (and any
    higher level) can't be had until the party has learned where it is."""
    v = view(levels=(5,) * 4, gold=600)
    book = _discovery_book()
    book.learn("dawn")
    book.add("dawn", Spot(0, 37, 53))
    stuck = replace(t, needs={**t.needs, "experience": replace(t.needs["experience"], ways=())})

    def open_ways(tr):
        return {w for w in tr.needs["learn"].ways if _open(tr, v, book, w, ("enter_castle", "touch_kings"))}

    assert open_ways(t) == open_ways(stuck)
    assert {"talk", "explore", "ask_lord_british"} <= open_ways(t)
    assert "dawn_wizard" not in open_ways(t)


def test_asking_lord_british_only_teaches(t):
    assert t.ways["ask_lord_british"].yields == ("learn",)


# --- what the loader refuses ---------------------------------------------------


@pytest.fixture
def slip(tmp_path):
    """Load the real file after ``change`` has been made to it."""
    def load(change):
        data = json.loads(AssetManager().resolve_path("data", "quest_tree.json").read_text(encoding="utf-8"))
        change(data)
        path = tmp_path / "tree.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return tree.load(path)

    return load


def test_the_file_loads_from_a_path(slip, t):
    assert slip(lambda d: None) == t


def test_a_typing_slip_names_the_node(slip):
    with pytest.raises(ValueError, match="raid.*levle"):
        slip(lambda d: d["ways"]["raid"]["needs"].append(["levle", 5]))


def _set(*keys, value):
    def change(d):
        for k in keys[:-1]:
            d = d[k]
        d[keys[-1]] = value

    return change


@pytest.mark.parametrize(
    "change, names",
    [
        (_set("ways", "raid", "pack", value=[["tarches", 10]]), "raid.*tarches"),
        (_set("ways", "raid", "yields", value=["glod"]), "raid.*glod"),
        (_set("ways", "raid", "spot", value="dungoen"), "raid.*dungoen"),
        (_set("ways", "dig", "knows", value=["digg"]), "dig.*digg"),
        (_set("ways", "raid", "needs", value=[["level", 5, "evryone"]]), "raid.*evryone"),
        (_set("ways", "raid", "needs", value=[["learn", 5]]), "raid.*learn"),
        (_set("ways", "raid", "pakc", value=[]), "raid.*pakc"),
        (_set("ways", "grocer", "buys", value=None), "grocer.*buys"),
        (_set("ways", "pay_heal", "buys", value="food"), "pay_heal.*buys"),
        (_set("ways", "raid", "pack", value=[["torches", "10"]]), "raid.*'10'"),
        (_set("ways", "raid", "needs", value=[["level", "5", "all_but_one"]]), "raid.*'5'"),
        (_set("needs", "food", "test", value=["food", "100", "living"]), "food.*'100'"),
        (_set("emergencies", 1, "off", value=["hp_pct", "25", "living"]), "dying.*'25'"),
        (_set("needs", "food", "ways", value=["grocer", "rest"]), "food.*rest"),
        (_set("emergencies", 2, "id", value="dying"), "dying.*twice"),
        (_set("needs", "food", "ways", value=["grocre"]), "food.*grocre"),
        (_set("needs", "food", "test", value=["fodo", 1, "living"]), "food.*fodo"),
        (_set("needs", "food", "test", value=["food", 1]), "food.*who"),
        (_set("needs", "food", "test", value=None), "food.*test"),
        (_set("needs", "food", "sort", value="pakced"), "food.*pakced"),
        (_set("needs", "win", "test", value=["done:wni"]), "win.*wni"),
        (_set("emergencies", 1, "need", value="ph"), "dying.*ph"),
        (_set("emergencies", 1, "off", value=["hp_ptc", 25, "living"]), "dying.*hp_ptc"),
        (_set("emergencies", 1, "fill", value=["hp_ptc", 70, "living"]), "dying.*hp_ptc"),
        (_set("emergencies", 0, "ways", value=["mvoe_on"]), "under_fire.*mvoe_on"),
        (_set("emergencies", 0, "signal", value="under_fier"), "under_fire.*under_fier"),
        (_set("emergencies", 0, "signal", value=None), "under_fire"),
        (_set("emergencies", 1, "need", value=None), "dying"),
        (_set("root", value="wni"), "wni"),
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


def test_a_gate_on_the_way_must_be_sound_too(slip):
    """Level 5 comes down to hunting. A healer may not be had, and nothing
    can be done about that."""
    assert slip(_set("ways", "buy_torches", "needs", value=[["level", 5, "any"]]))
    with pytest.raises(ValueError, match="torches: a packed need"):
        slip(_set("ways", "buy_torches", "needs", value=[["can_heal"]]))


def test_packed_needs_that_go_round_in_a_circle_are_refused(slip):
    """Food wants gold, gold a hunt, and the hunt food."""
    def circle(d):
        d["needs"]["gold"]["ways"] = ["hunt"]
        d["ways"]["hunt"]["pack"] = [["food", 25, "living"]]

    with pytest.raises(ValueError, match="a packed need"):
        slip(circle)


def test_a_packed_need_may_come_down_through_several_others(slip):
    """Keys want torches, torches want gold, gold has a free way."""
    t = slip(_set("ways", "buy_keys", "pack", value=[["torches", 1], ["gold"]]))
    assert t.ways["buy_keys"].pack == (Ask("torches", 1), Ask("gold"))
