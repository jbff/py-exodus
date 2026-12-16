"""How the script defines an outing, on a few lines made up for it."""
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "quest_costs.py"
spec = importlib.util.spec_from_file_location("quest_costs_script", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def s(step, map_id, goal="GRIND_AND_LEVEL", lv=(5, 5, 5, 5), st="GGGG", gold=100, food=(100,) * 4, hp=(50,) * 4, sub=None):
    rec = {"t": "s", "step": step, "map": map_id, "goal": goal, "lv": list(lv), "st": st,
           "gold": gold, "food": list(food), "hp": list(hp)}
    if sub:
        rec["sub"] = sub
    return json.dumps(rec, separators=(",", ":"))


FIGHT = '{"t":"combat_start","step":10}'


def run(*lines):
    return list(script.outings(lines))


def test_a_dungeon_visit_is_a_raid_or_a_mark_trip_by_the_goal_at_entry():
    raid = run(s(1, 0), s(2, 15, gold=100), s(40, 15, "GET_MARK_KINGS"), s(60, 0, gold=400))
    assert [(o.key, o.steps, o.gold) for o in raid] == [("raid", 58, 300)]
    mark = run(s(1, 0), s(2, 15, "GET_MARK_KINGS"), s(60, 0))
    assert [o.key for o in mark] == ["mark"]


def test_the_level_is_the_second_lowest_living_members():
    (o,) = run(s(1, 0), s(2, 15, lv=(9, 2, 6, 12), st="GDGG"), s(9, 0))
    assert o.level == 9  # 2 is dead; 6, 9, 12 live


def test_a_hunt_is_one_stretch_on_sosaria_capped_at_300_steps():
    fight = '{"t":"combat_start","step":10}'
    lines = [s(1, 1), s(2, 0), fight] + [s(i, 0) for i in range(7, 800, 5)] + [s(800, 4)]
    hunts = [o for o in run(*lines) if o.key == "hunt"]
    assert [o.steps for o in hunts] == [300]  # the rest of the stretch is not another hunt


def test_a_stretch_with_no_fight_is_a_walk_not_a_hunt():
    assert [o for o in run(s(1, 1), s(2, 0), s(50, 0), s(60, 4)) if o.key == "hunt"] == []


def test_a_fight_runs_from_its_start_to_its_end():
    end = json.dumps({"t": "combat_end", "step": 40, "gold_delta": 5, "hp": [40] * 4, "st": "GGGG",
                      "lv": [5] * 4, "food": [100] * 4, "gold": 105}, separators=(",", ":"))
    (o,) = [o for o in run(s(1, 0), '{"t":"combat_start","step":30}', end) if o.key == "fight"]
    assert (o.steps, o.gold, o.hp) == (10, 5, -40)


def test_poison_and_death_are_counted_when_new():
    (o,) = run(s(1, 0), s(2, 15, st="PGGG"), s(5, 15, st="PGDG"), s(9, 0, st="PGDG"))
    assert o.poisoned == 0 and o.died == 1  # the first was poisoned at entry; the third died
    (o,) = run(s(1, 0), s(2, 15), s(5, 15, st="GPGG"), s(9, 0))
    assert o.poisoned == 1


def test_experience_is_shared_among_the_fights_since_the_last_level_gain():
    # a raid with 1 fight and a hunt with 3, then Lord British grants one level to all four: 100 a member
    lines = [s(1, 0, "OTHER"), s(2, 15), FIGHT, s(9, 0, "OTHER"), s(10, 0), FIGHT, FIGHT, FIGHT, s(50, 0),
             s(60, 1, "OTHER"), FIGHT, s(70, 1, "OTHER", lv=(6, 6, 6, 6)), s(80, 0, "OTHER", lv=(6, 6, 6, 6))]
    got = {o.key: o.exp for o in run(*lines) if o.key != "fight"}
    assert got == {"raid": 20.0, "hunt": 60.0, "town": 0}  # 5 fights, 20 each; the one in town is lost


def test_a_gain_with_no_fights_since_the_last_is_nobody_s():
    (o,) = run(s(1, 0, "OTHER"), s(2, 15), s(9, 0, "OTHER", lv=(6, 6, 6, 6)))
    assert o.exp == 0


def test_a_fight_gets_its_own_share():
    end = json.dumps({"t": "combat_end", "step": 40, "hp": [40] * 4, "st": "GGGG", "lv": [5] * 4,
                      "food": [100] * 4, "gold": 105}, separators=(",", ":"))
    got = run(s(1, 0), '{"t":"combat_start","step":30}', end, s(41, 0, lv=(6, 6, 6, 6)))
    assert [o.exp for o in got if o.key == "fight"] == [100]


def test_the_levels_a_band_gained_are_counted_for_the_check():
    scan = script.scan([s(1, 0), s(2, 0, lv=(6, 6, 6, 6)), s(3, 0, lv=(6, 6, 6, 8))])
    assert scan.gains == [(1, 100.0), (1, 50.0)]  # (band of the level before, points a member)


def test_a_wiped_partys_last_outing_counts_as_one_in_which_someone_died():
    (o,) = run(s(1, 0), s(2, 15), s(9, 15, st="DDDD"))
    assert (o.key, o.died, o.steps) == ("raid", 1, 7)


def test_a_clear_dungeon_visit_is_a_raid_and_a_dungeon_search():
    got = run(s(1, 0), s(2, 15, "CLEAR_DUNGEON"), s(9, 0))
    assert sorted(o.key for o in got) == ["raid", "search_dungeon"]


def test_a_canvass_visit_is_a_town_errand_and_a_talk():
    got = run(s(1, 0), s(2, 4, "CANVASS_TOWN"), s(9, 0))
    assert sorted(o.key for o in got) == ["talk", "town"]


def test_a_visit_to_dawn_is_dawn():
    assert [o.key for o in run(s(1, 0), s(2, 11), s(30, 0))] == ["dawn"]


def test_exploring_on_sosaria_is_a_stretch_capped_at_300_steps_with_no_fight_needed():
    got = run(*[s(i, 0, "EXPLORE") for i in range(1, 700, 5)], s(700, 4))
    assert [(o.key, o.steps) for o in got] == [("explore", 300)]


def test_digging_is_the_run_of_the_digging_sub():
    got = run(s(1, 0), s(2, 0, sub="DIGGING (For: The Exotics)"), s(6, 0, sub="DIGGING (For: The Exotics)"), s(7, 0, sub="X"))
    assert [(o.key, o.steps) for o in got] == [("dig", 5)]


def row(key, level, n, **kw):
    base = dict(steps=100, gold=10, food=-5, hp=-1, exp=0.0, poisoned=0, died=0)
    base.update(kw)
    return [script.Outing(key, level, uid=i, **base) for i in range(n)]


def test_risk_per_thousand_comes_from_discovery_games_in_every_band():
    walk = row("raid", 7, 20, poisoned=1, died=0)
    disc = row("raid", 7, 9, poisoned=1, died=1) + row("raid", 7, 1) + row("raid", 12, 15, died=1)
    t = script.table(walk, disc)
    assert t["outcome"]["raid"]["5-9"]["died"] == 900  # 9 in 10 of discovery's, not the walkthrough's none
    assert t["outcome"]["raid"]["5-9"]["poisoned"] == 900
    assert t["outcome"]["raid"]["10-17"]["died"] == 1000  # 15 outings
    assert t["outcome"]["raid"]["1-4"]["died"] == 900  # no discovery samples here: the nearest band's
    assert t["risk"]["raid"]["10-17"] == {"n": 15}
    assert t["risk"]["raid"]["1-4"] == {"n": 0, "guess": True}
    assert t["do"]["raid"]["5-9"]["steps"] == 100 and "from" not in t["do"]["raid"]["5-9"]


def test_a_figure_from_a_discovery_game_is_marked_and_the_ten_sample_rule_holds():
    walk = row("raid", 7, 10)
    disc = row("raid", 2, 10, steps=40) + row("talk", 3, 12, steps=30) + row("mark", 2, 9, steps=40)
    t = script.table(walk, disc)
    assert t["do"]["raid"]["1-4"] == {"steps": 40, "n": 10, "from": "discovery"}  # none in the walkthrough
    assert t["do"]["talk"]["1-4"] == {"steps": 30, "n": 12, "from": "discovery"}
    assert t["do"]["talk"]["5-9"]["guess"] and t["do"]["talk"]["5-9"]["steps"] == 30
    assert t["do"]["mark"]["1-4"]["guess"] and t["do"]["mark"]["1-4"]["n"] == 9


def test_discovery_stands_in_for_the_walkthrough_in_the_lowest_band_only():
    walk = row("raid", 7, 12, steps=100)
    disc = row("raid", 12, 30, steps=900)  # a band the walkthrough has too few in
    t = script.table(walk, disc)
    assert t["do"]["raid"]["10-17"] == {"steps": 100, "n": 0, "guess": True}  # the walkthrough's nearest, not 900
    assert t["risk"]["raid"]["10-17"] == {"n": 30}  # but its risk is discovery's


def test_a_walkthrough_town_row_is_not_replaced_by_discovery():
    t = script.table(row("town", 7, 10, steps=50) + row("hunt", 7, 10), row("town", 7, 50, steps=900))
    assert t["do"]["town"]["5-9"] == {"steps": 50, "n": 10}


def test_a_town_errand_runs_from_entering_to_leaving():
    towns = [o for o in run(s(1, 0), s(2, 4), s(30, 4), s(31, 0)) if o.key == "town"]
    assert [(o.steps) for o in towns] == [29]


def test_a_game_that_ends_inside_leaves_no_outing():
    assert run(s(1, 0), s(2, 15), s(30, 15)) == []


def test_the_castle_is_not_an_outing():
    assert run(s(1, 0), s(2, 2, "CONQUER_EXODUS"), s(12, 2, "CONQUER_EXODUS"), s(13, 0)) == []
