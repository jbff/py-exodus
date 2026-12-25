"""How the script defines an outing, on a few lines made up for it."""
import importlib.util
import json
from pathlib import Path

from py_exodus.quest import tree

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
    return list(script.costs_recordings.outings(lines))


def test_a_dungeon_visit_is_a_raid_or_a_mark_trip_by_the_goal_at_entry():
    raid = run(s(1, 0), s(2, 15, gold=100), s(40, 15, "GET_MARK_KINGS"), s(60, 0, gold=400))
    assert [(o.key, o.steps, o.gold) for o in raid] == [("raid", 58, 300)]
    for goal, key in (("GET_MARK_KINGS", "mark_kings"), ("GET_REMAINING_MARKS", "mark")):  # near the top; the depths
        assert [o.key for o in run(s(1, 0), s(2, 15, goal), s(60, 0))] == [key]


def test_a_raid_that_set_out_for_the_top_three_levels_is_a_short_one_as_well():
    """By its plan on the way in, not by how deep it got."""
    for plan, keys in (("1 to 3", ["raid", "raid_short"]), ("1 to 7", ["raid"]), ("1 to 8", ["raid"])):
        sub = f"RAIDING CHESTS (Levels: {plan})"
        got = run(s(1, 0), s(2, 15), s(3, 15, sub=sub), s(9, 15, sub="RAIDING CHESTS (Levels: 1 to 3)"), s(60, 0, gold=400))
        assert [(o.key, o.steps, o.gold) for o in got] == [(k, 58, 300) for k in keys]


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
    scan = script.costs_recordings.scan([s(1, 0), s(2, 0, lv=(6, 6, 6, 6)), s(3, 0, lv=(6, 6, 6, 8))])
    assert scan.gains == [(1, 100.0), (1, 50.0)]  # (band of the level before, points a member)


def end(outcome, st):
    return json.dumps({"t": "end", "outcome": outcome, "st": st}, separators=(",", ":"))


def test_a_wiped_partys_last_outing_counts_as_one_in_which_someone_died():
    (o,) = run(s(1, 0), s(2, 15), s(9, 15, st="DDDD"))
    assert (o.key, o.died, o.steps) == ("raid", 1, 7)


def test_a_wipe_is_read_from_the_end_record_when_the_last_step_still_shows_a_survivor():
    # the recordings stop inside the fight: the last "s" has one alive, the end record says WIPED
    lines = [s(1, 0), s(2, 15), s(9, 15, st="DDDG"), FIGHT, end("WIPED@40", "DDDD")]
    (o,) = run(*lines)
    assert (o.key, o.died) == ("raid", 1)


def test_a_wipe_is_read_from_the_last_fight_when_there_is_no_end_record():
    lines = [s(1, 0), s(2, 15), FIGHT,
             json.dumps({"t": "combat_end", "step": 20, "hp": [0] * 4, "st": "DDDD", "lv": [5] * 4,
                         "food": [100] * 4, "gold": 100}, separators=(",", ":"))]
    assert [(o.key, o.died) for o in run(*lines) if o.key == "raid"] == [("raid", 1)]


def test_a_wipe_after_a_hunt_passed_its_cap_belongs_to_that_hunt():
    lines = [s(1, 0), FIGHT] + [s(i, 0) for i in range(2, 400, 50)] + [end("WIPED@400", "DDDD")]
    (o,) = [o for o in run(*lines) if o.key == "hunt"]
    assert (o.steps, o.died) == (301, 1)


def test_a_scan_says_whether_the_game_was_a_wipe():
    inside = [s(1, 0), s(2, 15), FIGHT]
    assert script.costs_recordings.scan(inside + [end("WIPED@40", "DDDD")]).wiped
    assert not script.costs_recordings.scan(inside + [end("WON@40", "GGGG")]).wiped
    assert not script.costs_recordings.scan(inside).wiped


def test_a_game_that_ends_in_a_win_or_at_a_cap_is_not_a_wipe():
    inside = [s(1, 0), s(2, 15), s(9, 15, st="GGGG"), FIGHT]
    assert run(*inside, end("WON@40", "GGGG")) == []
    assert run(*inside, end("CAPPED@40", "GGGG")) == []
    lines = [s(1, 0), FIGHT] + [s(i, 0) for i in range(2, 400, 50)]
    assert [o.died for o in run(*lines, end("WON@400", "GPGG")) if o.key == "hunt"] == [0]


def test_fights_after_the_last_level_gain_are_unmeasured_not_worth_nothing():
    lines = [s(1, 0), FIGHT, s(5, 0, lv=(6, 6, 6, 6)), s(9, 0, "OTHER", lv=(6, 6, 6, 6)),
             s(10, 15, lv=(6, 6, 6, 6)), FIGHT, s(20, 0, "OTHER", lv=(6, 6, 6, 6))]
    got = {o.key: o.exp for o in run(*lines) if o.key != "fight"}
    assert got == {"hunt": 100.0, "raid": None}


def test_a_mean_leaves_out_the_outings_with_unmeasured_experience():
    walk = row("raid", 7, 10, exp=30.0) + row("raid", 7, 10, exp=None) + row("hunt", 7, 10)
    t = script.table(walk)
    assert t["outcome"]["raid"]["5-9"]["exp"] == 30
    assert t["do"]["raid"]["5-9"]["n"] == 20  # still counted for every other figure


def test_members_who_gain_different_numbers_of_levels_share_the_points_a_member_gains():
    # 2 + 1 + 0 + 0 = 3 levels among four members: 75 points a member
    got = run(s(1, 0), FIGHT, s(5, 15, lv=(7, 6, 5, 5)), s(9, 0, lv=(7, 6, 5, 5)))
    assert [o.exp for o in got if o.key == "hunt"] == [75.0]


def test_a_clear_dungeon_visit_is_a_raid_and_a_dungeon_exploring():
    got = run(s(1, 0), s(2, 15, "CLEAR_DUNGEON"), s(9, 0))
    assert sorted(o.key for o in got) == ["explore_dungeon", "raid"]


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


def test_the_file_holds_what_the_script_has_by_hand():
    """Figures worked out or guessed at, not measured, need no recording to
    be checked: the healing, the estimates and the game on paper's."""
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    assert data["paper"] == script.PAPER and data["note"] == script.NOTE
    keys = {*script.KEYS, *script.MOONS, *script.costs_towns.LONG_VISITS}
    assert set(data["outcome"]) == keys and set(data["do"]) == keys - set(script.RESTS)
    assert {k: {row["steps"] for row in data["do"][k].values()} for k in script.MOONS} == {"gate": {12}, "explore_gate": {48}, "dawn_gate": {96}}
    for key, bands in data["outcome"].items():
        healed = script.HEALED.get(key, (0,) * 4)
        assert [bands[label]["healed"] for label in script.LABELS] == list(healed), key
    for key in ("cast_heal",):
        steps = script.ESTIMATES[key]
        steps = (steps,) * 4 if isinstance(steps, int) else steps
        assert [data["do"][key][label]["steps"] for label in script.LABELS] == list(steps), key


def test_the_opening_is_a_record_not_applied():
    """The planner stays on the guessed table (the user, 2026-12-18). What
    Autoplay 2.0's own games showed at levels 1-4 is kept, and --apply puts
    it in band 1-4 and on paper; a row with too few outings keeps its guess."""
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    assert "opening" not in data["paper"]
    assert not any(row.get("from") == "opening" for bands in data["do"].values() for row in bands.values())
    measured = script.opening(json.loads(json.dumps(data)))
    for key, row in script.OPENING.items():
        assert row["n"] >= script.MIN_SAMPLES, key
        hunt = {**script.HUNT_FIRST_FIGHT, "from": "ap2"}  # its one home, applied or not
        if key in script.RESTS:  # a rest's steps are never the table's
            assert key not in measured["do"]
        else:
            assert measured["do"][key]["1-4"] == (hunt if key == "hunt" else {"steps": row["steps"], "n": row["n"], "from": "opening"})
        assert all(measured["outcome"][key]["1-4"][f] == row[f] for f in script.OUTCOME_FIELDS), key
        assert measured["paper"]["opening"].get(key) == ({"hurt": row["hurt"], "died": row["died"]}
                                                         if key in script.PAPER_OPENING else None)
        assert key in script.RESTS or measured["do"][key]["5-9"] == data["do"][key]["5-9"]
    assert measured["do"]["cast"]["1-4"]["guess"]  # too few outings
    assert data["do"]["hunt"]["1-4"] == {**script.HUNT_FIRST_FIGHT, "from": "ap2"}
    # The gold a step earns there: all the hunts' gold over all their steps.
    assert measured["gold_per_1000_steps"]["1-4"] == script.OPENING["hunt"]["rate"]
    assert script.opening(json.loads(json.dumps(measured))) == measured  # applied once is applied


def test_the_trips_below_ground_are_autoplay_2s_own():
    """scripts/costs_below.py is their one home: the file has its rows,
    each saying where it came from, measured in band 5-9 and a guess
    elsewhere, in what it takes and in what it brings. The
    estimates the script falls back on are the same figures."""
    home = script.costs_below
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    applied = script.costs_ships.ships(home.below(json.loads(json.dumps(data)), script.MIN_SAMPLES), script.MIN_SAMPLES)
    assert applied == data  # applied once is applied
    assert set(home.BELOW) == {"mark_kings", "mark", "raid_short", "light_torch", "leave"}
    assert {row["from"] for row in home.BELOW.values()} == {"games", "rig", "rods", "trials"}
    for key, row in home.BELOW.items():
        few = row["n"] < script.MIN_SAMPLES
        assert ("steps" in row) == (key not in script.costs_games.OUTINGS)  # one home for each
        if "steps" in row:
            assert script.ESTIMATES[key] == row["steps"]
            measured = data["do"][key][home.MEASURED_IN]
            assert (measured["steps"], measured["n"], measured["from"]) == (row["steps"], row["n"], f"ap2 {row['from']}")
            assert measured.get("guess", False) == few
            assert data["do"][key]["1-4"] == {"steps": row["steps"], "n": 0, "from": measured["from"], "guess": True}
        brings = {f: x for f, x in row.items() if f in script.OUTCOME_FIELDS}
        assert all(data["outcome"][key][home.MEASURED_IN][f] == x for f, x in brings.items())
        if brings:  # what it brings is a guess wherever what it takes is
            assert data["risk"][key][home.MEASURED_IN] == {"n": row["n"], **({"guess": True} if few else {})}
            assert data["risk"][key]["1-4"] == {"n": 0, "guess": True}
    assert data["risk"]["raid_short"]["18-25"] == {"n": 0, "guess": True}
    assert "from" not in data["do"]["raid"]["5-9"]  # the deep raid: no party of AP2's has made one
    assert data["outcome"]["fountain"]["5-9"]["healed"] == script.HEALED["fountain"][1]


def test_what_its_outings_take_is_from_its_own_whole_games():
    """scripts/costs_games.py is their one home: the file has its rows and a
    short raid's gold, by band, a guess where too few were counted."""
    home = script.costs_games
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    assert home.games(json.loads(json.dumps(data)), script.MIN_SAMPLES) == data  # applied once is applied
    assert "gold" not in script.costs_below.BELOW["raid_short"] and not set(home.OUTINGS) & set(script.costs_towns.LONG_VISITS)
    for key, bands in home.OUTINGS.items():
        assert tuple(bands) == script.LABELS and script.ESTIMATES[key] == tuple(steps for steps, _n in bands.values())
        for label, (steps, n) in bands.items():
            guess = {"guess": True} if n < script.MIN_SAMPLES else {}
            assert data["do"][key][label] == {"steps": steps, "n": n, "from": "ap2 games", **guess}


def test_the_long_visits_are_autoplay_2s_own():
    """scripts/costs_towns.py is their one home. A band that was not
    measured has the nearest one's figures, and is a guess."""
    home = script.costs_towns
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    assert home.towns(json.loads(json.dumps(data)), script.MIN_SAMPLES) == data  # applied once is applied
    assert set(home.LONG_VISITS) == {"talk_locked", "dawn"}
    for key, rows in home.LONG_VISITS.items():
        for label, row in rows.items():
            assert data["do"][key][label] == {"steps": row["steps"], "n": row["n"], "from": "ap2 visits"}
        assert data["do"][key]["1-4"]["guess"] and "1-4" not in rows


def test_the_ships_a_hunt_brings_are_autoplay_2s_own_count():
    """scripts/costs_ships.py is their one home: the file has its column,
    measured in band 1-4 and a guess past it. In the turns of the count the
    hunts bring as many as the count found."""
    home = script.costs_ships
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    assert home.ships(json.loads(json.dumps(data)), script.MIN_SAMPLES) == data  # applied once is applied
    assert data["ships"] == {
        "1-4": {"n": 118}, "5-9": {"n": 4, "guess": True}, "10-17": {"n": 0, "guess": True}, "18-25": {"n": 0, "guess": True},
    }  # fmt: skip
    for label in script.LABELS:
        hunts = home.TURNS / data["do"]["hunt"][label]["steps"]
        assert abs(hunts * data["outcome"]["hunt"][label]["ship"] / 1000 - home.BOARDED) < home.BOARDED / 20
        others = {key for key, rows in data["outcome"].items() if rows[label]["ship"]} - {"hunt"}
        assert not others


def test_a_touch_is_priced_without_its_way_and_a_visit_with_it():
    """The planner counts the way in to a rod by the hands' route: the
    table's row for a touch, of either depth, is what it takes besides, less
    than the shortest way in. The exploration of the depths is a whole visit
    into them, which nobody measured: a guess in every band."""
    data = json.loads((SCRIPT.parent.parent / "assets" / "data" / "quest_costs.json").read_text(encoding="utf-8"))
    do, whole = data["do"], script.costs_below.GUESS["explore_depths"]["steps"]
    for label in script.LABELS:
        for touch in ("mark", "mark_kings"):
            assert 8 <= do[touch][label]["steps"] < 27  # two keys a member; the Mines' shaft to the rod of Kings
            assert bool(do[touch][label].get("guess")) == (label != "5-9")
        assert do["explore_depths"][label] == {"steps": whole, "n": 0, "guess": True} and whole > do["raid"][label]["steps"]
        assert data["risk"]["explore_depths"][label] == {"n": 0, "guess": True}
    ways = tree.load().ways
    assert ways["touch_kings"].cost == "mark_kings" and ways["explore_depths"].cost == "explore_depths"
    assert {ways[f"touch_{rod}"].cost for rod in ("fire", "force", "snake")} == {"mark"}
