import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest

from py_exodus.assets import AssetManager
from py_exodus.entities.upkeep import rations_eaten
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.view import AMBROSIA, Spot
from tests import quest_helpers

#: The lowest level of each band, read from the table.
BANDS = (1, *(top + 1 for top in costs.load().uppers[:-1]))
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "quest_costs.py"


@pytest.fixture(scope="module")
def table() -> costs.Costs:
    return costs.load()


@pytest.fixture(scope="module")
def assets() -> AssetManager:
    a = AssetManager()
    a.load_definitions()
    return a


def test_a_raid_is_not_free():
    c = costs.load()
    assert 300 < c.do("raid", 7) < 800  # 470 steps in 30 recorded games
    assert 700 < c.outcome("raid", 7)["gold"] < 1500  # 1,060 gold


def test_gold_is_dearer_to_the_weak():
    c = costs.load()
    assert c.gold_turns(500, 2) > c.gold_turns(500, 7) > 0


def test_travel_wraps_round_the_world():
    c = costs.load()
    assert c.travel(Spot(0, 1, 10), Spot(0, 63, 10)) == 2


def test_no_way_takes_fewer_steps_than_the_crow(table):
    here, fountain, door = Spot(20, 1, 1, 2), Spot(20, 15, 1, 5), Spot(0, 40, 40)
    assert table.at_least(here, fountain, ()) == 5  # over the level's edge, and three down
    there = Spot(14, 3, 3, 4)
    straight = table.at_least(here, there, ())
    assert straight == table.travel(here, there, below=2 + 4) - table.sea * table.gates[20][2]
    gate = Spot(0, *table.gate(here))
    assert table.at_least(here, there, (door, gate)) == 1 + 2 + 4  # a moongate at the door may lead beside the other
    assert straight <= table.travel(here, there)


def test_every_cost_key_in_the_tree_has_a_row_for_every_band(table):
    """A rest has an outcome and no steps: its length is the game's (quest/tree rest_length)."""
    ways = tree.load().ways.values()
    keys, rests = {w.cost for w in ways if not w.rests}, {w.cost for w in ways if w.rests}
    assert {"sell", "hunt", "raid", "mark", "mark_kings", "explore_depths", "leave"} <= keys and rests
    for key in keys | rests:
        for level in BANDS:
            if key in rests:
                with pytest.raises(KeyError):
                    table.do(key, level)
            else:
                assert table.do(key, level) > 0, (key, level)
            out = table.outcome(key, level)
            assert set(out) == {"gold", "food", "hp", "exp", "poisoned", "died", "healed", "ship"}, (key, level)


def test_the_bands_are_1_4_5_9_10_17_18_25(table):
    for key in ("raid", "hunt", "town"):
        assert table.do(key, 1) == table.do(key, 4) == table.do(key, 0)
        assert table.do(key, 5) == table.do(key, 9)
        assert table.do(key, 10) == table.do(key, 17)
        assert table.do(key, 18) == table.do(key, 25) == table.do(key, 99)


def test_an_unknown_key_is_refused(table):
    with pytest.raises(KeyError):
        table.do("teleport", 5)


def test_a_hunt_outing_is_capped_at_300_steps(table):
    assert all(table.do("hunt", level) <= 300 for level in BANDS)


def test_a_guess_is_marked_and_a_measure_has_ten_samples():
    """In the file: a guess is one from fewer than ten trips, and its line says so."""
    lines = [li for li in costs.DEFAULT_PATH.read_text(encoding="utf-8").splitlines() if "counted = " in li and li[0] == '"']
    few = [int(li.split("counted = ")[1].split(",")[0].split("}")[0]) < 10 for li in lines]
    assert any(few) and not all(few)
    assert few == [li.endswith("# turns: a guess") for li in lines]
    assert costs.read()["errands"]["hunt"]["1-4"]["counted"] >= 10


def _slip(tmp_path, old, new):
    text = costs.DEFAULT_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "costs.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return path


@pytest.mark.parametrize("old, new, said", [
    ("[errands.raid]\n\"1-4\"", "[errands.raid]\n\"1-5\"", "raid: unknown name '1-5'"),
    ("[errands.raid]\n\"1-4\"   = { turns", "[errands.raid]\n\"1-4\"   = { tunrs", "raid at 1-4: unknown name 'tunrs'"),
    ("[errands.raid]\n\"1-4\"   = { turns = 394,", "[errands.raid]\n\"1-4\"   = {", "raid at 1-4: 'turns' is missing"),
    ("packed = [0, 368], ", "", "raid_short at 1-4: 'packed' is missing"),
    ("[errands.raid]\n\"1-4\"", "[errands.raid]\n#", "raid: '1-4' is missing"),
    ("\nsea = 100", "\nsee = 100", "travel: unknown name 'see'"),
    ("\nsea = 100", "", "travel: 'sea' is missing"),
    ("[travel]", "[travle]", "its top: unknown name 'travle'"),
    ("\"1-4\"   = 678", "", "gold_per_1000_turns: '1-4' is missing"),
    ("x = 45, ", "", "gate 1: 'x' is missing"),
])
def test_a_slip_in_the_file_is_refused(tmp_path, old, new, said):
    with pytest.raises(ValueError, match=said):
        costs.load(_slip(tmp_path, old, new))


@pytest.mark.parametrize("key, said", [("raid", "raid: unknown row"), ("here", "town: unknown row"), ("rest", "rest: unknown row")])
def test_an_errand_whose_name_is_misspelt_is_refused_by_the_tree(tmp_path, monkeypatch, key, said):
    path = _slip(tmp_path, f"[errands.{key}]", f"[errands.{key}x]")
    if key == "raid":
        path = _slip_more(path, '"raid", "raid_short"', '"raid_short"')
    monkeypatch.setattr(costs, "DEFAULT_PATH", path)
    with pytest.raises(ValueError, match=said):
        tree.load()


def _slip_more(path, old, new):
    path.write_text(path.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    return path


def test_gate_takes_a_spot_inside_a_town_to_the_towns_place_on_sosaria(table, assets):
    yew = next(p for p in _portals(assets) if p.dest_map_id == 4)
    assert table.gate(Spot(4, 12, 7)) == (yew.x, yew.y)
    assert table.gate(Spot(15, 3, 3, 2)) == _gate_of(assets, 15)
    assert table.gate(Spot(0, 12, 33)) == (12, 33)


def test_every_gate_is_the_portal_the_game_has(table, assets):
    for p in _portals(assets):
        assert table.gate(Spot(p.dest_map_id, 1, 1)) == (p.x, p.y)


def test_the_sea_surcharge_applies_to_a_place_that_needs_a_ship_and_not_to_yew(table, assets):
    here = Spot(0, 44, 20)
    yew = _gate_of(assets, 4)
    plain = abs(yew[0] - 44) + abs(yew[1] - 20)
    assert table.travel(here, Spot(4, 5, 5)) == plain
    devil = _gate_of(assets, 7)
    far = _wrapped(devil, (44, 20))
    assert table.travel(here, Spot(7, 5, 5)) == far + table.sea
    assert table.travel(Spot(7, 5, 5), here) == far + table.sea


def test_a_trip_to_ambrosia_counts_the_search_for_the_whirlpool_and_the_way_back_does_not(table):
    here, shrine = Spot(0, 44, 20), Spot(AMBROSIA, 6, 6)
    assert table.whirlpool > 0
    assert table.travel(here, shrine) == table.travel(shrine, here, below=0) + table.whirlpool
    assert table.travel(Spot(AMBROSIA, 32, 54), shrine) == 26 + 48  # there already: the walk alone
    whirl = Spot(0, *table.gate(shrine))  # where the tree's ways to Ambrosia go
    assert table.travel(here, whirl) == _wrapped((44, 20), (whirl.x, whirl.y)) + table.whirlpool
    assert table.travel(shrine, whirl, below=0) < table.whirlpool  # and from Ambrosia there is nothing to look for


def test_from_inside_ambrosia_a_place_on_sosaria_pays_for_getting_out(table):
    """Seed 1018 (2026-12-25): taken by the whirlpool, a walk to a healer on
    the mainland was priced from Ambrosia's door, beat a cast by ten steps,
    and the party sailed 926 turns looking for the way out."""
    shrine, healer = Spot(AMBROSIA, 6, 6), Spot(1, 46, 26)
    door = table.travel(shrine, healer, below=0)  # as from Ambrosia's door: what it was priced at
    assert table.travel(shrine, healer) == door + table.way_out  # no way out known: the table's figure
    assert table.travel(shrine, healer, below=22) == door + 22  # known: the hands' own sail to it
    assert table.travel(shrine, Spot(AMBROSIA, 9, 9)) == 6  # on Ambrosia itself there is nothing to leave
    # Those steps are off Sosaria, where one turn in four counts: a grocer's bill counts them so.
    assert table.leaving(shrine, healer) == table.way_out and table.leaving(shrine, healer, 22) == 22
    assert table.leaving(shrine, Spot(AMBROSIA, 9, 9)) == table.leaving(Spot(0, 44, 20), healer) == 0
    far, living = table.travel(shrine, healer), 4
    eaten = table.used(costs.VISIT, "food", 5, living, shrine, healer) - table.used(costs.VISIT, "food", 5, living, shrine, healer, far, 0)
    assert eaten == living * (rations_eaten(far - table.way_out, table.way_out) - rations_eaten(far)) < 0


def test_the_search_is_still_added_to_the_way_to_ambrosia(table):
    """Ambrosia opens on Sosaria where the Book's whirlpool is, the loop's
    first waypoint: so the search is added to a trip priced to it, in a
    discovery game as in a walkthrough."""
    from py_exodus.world.grounds import WHIRLPOOL_LOOP

    assert table.whirlpool == 400  # the 85th-90th percentile of the search (user, 2026-12-22)
    assert table.gate(Spot(AMBROSIA, 6, 6)) == WHIRLPOOL_LOOP.start
    here = Spot(0, 44, 20)
    for book in (fill.new(), fill.everything()):
        whirl = book.spots("whirlpool")[0]
        assert table.travel(here, whirl) == _wrapped((44, 20), WHIRLPOOL_LOOP.start) + table.whirlpool


def test_the_trees_own_trip_to_ambrosia_packs_food_for_the_search(table):
    """From the spot the ways themselves name, as the planner prices them."""
    ways = [w for w in tree.load().ways.values() if w.does == "ambrosia"]
    assert ways and all(w.spot == "whirlpool" for w in ways)
    spot, at = fill.everything().spots("whirlpool")[0], Spot(0, 44, 20)
    without, party = replace(table, whirlpool=0), quest_helpers.view(at=at)
    assert table.travel(at, spot) - without.travel(at, spot) == table.whirlpool
    for way in ways:
        food = next(a for a in way.pack if a.need == "food")
        packs = [tree.load().packed(food, c.travel(at, spot), c.do(way.cost, 9), party).at_least for c in (without, table)]
        assert packs[1] - packs[0] == table.whirlpool // 10  # a tenth of a ration a turn on Sosaria


def test_which_places_need_a_ship_is_pinned_by_hand(table):
    sea = {m: g[2] for m, g in table.gates.items()}
    assert sea[4] is False  # Yew, on the home continent
    assert sea[7] is True  # Devil Guard
    assert sea[12] is True  # Fawn
    assert sea[1] is False  # Castle British


def test_a_dungeon_level_costs_twenty_steps(table, assets):
    here = Spot(0, 44, 20)
    top = table.travel(here, Spot(15, 3, 3, 0))
    assert table.travel(here, Spot(15, 3, 3, 3)) == top + 3 * table.per_level
    assert table.travel(Spot(15, 3, 3, 1), Spot(15, 9, 9, 4)) == 12 + 3 * table.per_level


def test_prices_match_the_shopkeepers_lists(table, assets):
    def lists(kind):
        return {tuple((i.price, i.quantity or 1, i.heal_type, i.guild_item_type) for i in v.items) for v in assets.vendor_classes[kind].vendors}

    (food,) = lists("FOOD")
    assert table.price("food") == food[0][0] // food[0][1]
    (guild,) = lists("GUILDITEM")
    by = {row[3]: row for row in guild}
    assert table.price("torch") == by["torch"][0] // by["torch"][1] == 6
    assert table.price("key") == by["key"][0] == 50
    assert table.price("gem") == by["gem"][0] == 75
    for item, kind, piece in (("dagger", "WEAPON", "DAGGER"), ("cloth", "ARMOR", "CLOTH")):
        asked = {i.price for v in assets.vendor_classes[kind].vendors for i in v.items if piece in (i.weapon_type, i.armor_type)}
        assert asked == {table.price(item)}


def test_the_outcome_of_a_raid_has_every_figure_the_simulation_needs(table):
    out = table.outcome("raid", 7)
    assert out["exp"] > 0 and 0 <= out["poisoned"] <= 1000 and 0 <= out["died"] <= 1000
    assert out["food"] < 0  # the party eats


def test_experience_is_earned_in_the_fights_not_in_town(table):
    for level in BANDS:
        assert table.outcome("town", level)["exp"] == 0
        assert table.outcome("ambrosia", level)["exp"] == 0
        assert table.outcome("hunt", level)["exp"] > 0
    assert table.outcome("raid", 12)["exp"] > table.outcome("hunt", 12)["exp"]


def test_poisoned_and_died_are_outings_in_a_thousand_and_small_risks_show():
    errands = costs.read()["errands"]
    deaths = [row.get("died", 0) for k in ("hunt", "raid", "mark") for row in errands[k].values()]
    assert any(0 < d < 10 for d in deaths)  # a risk of a few in a thousand would round to 0 per 100
    assert max(deaths) < 100


def test_the_common_errands_are_measured():
    errands = costs.read()["errands"]
    for key in ("talk", "explore_dungeon", "explore", "raid", "dig"):
        assert errands[key]["5-9"]["counted"] >= 10, key


def test_the_file_is_the_one_the_script_reads_for_gates_and_prices(table):
    spec = importlib.util.spec_from_file_location("quest_costs_script", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    data = costs.read()
    assert data["gates"] == script.gates()


def _portals(assets):
    from py_exodus.world.loader import load_map

    return [p for p in load_map(0, assets).portals if 1 <= p.dest_map_id <= 20 and p.dest_map_id != 2]


def _gate_of(assets, map_id):
    p = next(p for p in _portals(assets) if p.dest_map_id == map_id)
    return (p.x, p.y)


def _wrapped(a, b):
    return sum(min(abs(i - j), 64 - abs(i - j)) for i, j in zip(a, b))


def test_what_a_visit_to_the_grocer_uses_up(table):
    """Till the party holds what it bought: the one ration each the hands
    ask for, the food of the visit to the town, and what the walk eats, a
    ration in 10 steps. A party in the grocer's town already makes no visit
    to a town and walks in the town, where a ration lasts 40 steps: it is
    not charged the visit (the controller, 2026-12-19)."""
    grocer = Spot(4, 31, 17)
    gate = Spot(0, *table.gate(grocer))
    visit = -table.outcome(costs.VISIT, 1)["food"]
    assert visit > 0 and table.outcome(costs.HERE, 1)["food"] == 0
    by_the_gate = Spot(0, gate.x + 1, gate.y)
    walk = table.travel(by_the_gate, grocer)
    assert table.used(costs.VISIT, "food", 1, 4, by_the_gate, grocer) == 4 + visit + 4 * -(-walk // 10)
    inside = Spot(4, 31, 30)  # 13 steps from the counter, in its town
    assert table.used(costs.VISIT, "food", 1, 4, inside, grocer) == 4 + 4 * 1
    assert table.used(costs.VISIT, "food", 1, 3, grocer, grocer) == 3  # at the counter: one each
    assert table.used(costs.VISIT, "torch", 1, 4, by_the_gate, grocer) == 0  # nothing but food is eaten

