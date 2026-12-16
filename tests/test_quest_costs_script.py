"""How the script defines an outing, on a few lines made up for it."""
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "quest_costs.py"
spec = importlib.util.spec_from_file_location("quest_costs_script", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def s(step, map_id, goal="GRIND_AND_LEVEL", lv=(5, 5, 5, 5), st="GGGG", gold=100, food=(100,) * 4, hp=(50,) * 4):
    return json.dumps({"t": "s", "step": step, "map": map_id, "goal": goal, "lv": list(lv), "st": st,
                       "gold": gold, "food": list(food), "hp": list(hp)}, separators=(",", ":"))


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


def test_experience_is_a_hundred_a_level_gained_per_member():
    (o,) = run(s(1, 0), s(2, 15, lv=(5, 5, 5, 5)), s(9, 0, lv=(6, 6, 5, 5)))
    assert o.exp == 50  # two levels between four members
    (o,) = run(s(1, 0), s(2, 15), s(9, 0, lv=(6, 6, 6, 6)))
    assert o.exp == 100


def test_a_town_errand_runs_from_entering_to_leaving():
    towns = [o for o in run(s(1, 0), s(2, 4), s(30, 4), s(31, 0)) if o.key == "town"]
    assert [(o.steps) for o in towns] == [29]


def test_a_game_that_ends_inside_leaves_no_outing():
    assert run(s(1, 0), s(2, 15), s(30, 15)) == []


def test_the_castle_is_not_an_outing():
    assert run(s(1, 0), s(2, 2, "CONQUER_EXODUS"), s(12, 2, "CONQUER_EXODUS"), s(13, 0)) == []
