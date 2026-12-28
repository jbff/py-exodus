"""The batch runner's files (scripts/ap2_batch.py): a wipe told from its
lines, and two games told apart."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ap2_batch  # noqa: E402

from py_exodus.autoplay.batch import build_party  # noqa: E402

PARTY = {"hp": [90, 80], "max": [150, 150], "mp": [0, 0], "food": [40, 30], "gold": [10, 5], "level": [1, 2]}


def written(folder, seed, *lines, cut=""):
    folder.mkdir(exist_ok=True)
    path = folder / f"seed{seed:03}.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines) + cut)
    return path


def state(turn, status="GG"):
    return {"kind": "state", "turn": turn, "at": [0, 5, 6], "way": "hunt", "emergency": None, "status": status, **PARTY}


def mark(turn, digest):
    return {"kind": "mark", "presses": turn, "turn": turn, "digest": digest}


def end(turn, how="dead", seed=1):
    return {"kind": "end", "seed": seed, "end": how, "turn": turn, "cpu": 2.0, "status": "DD", **PARTY}


def test_a_wipe_is_told_by_its_last_death_and_how_long_someone_had_been_dead(tmp_path):
    death = {"kind": "death", "cause": "orc", "way": "grocer", "emergency": "dying", "at": [0, 8, 9]}
    lines = state(100), state(200), state(300, "GD"), state(400, "GD"), death, end(550)
    told = ap2_batch.wipe(written(tmp_path / "walk", 1, *lines))
    assert (told["cause"], told["emergency"], told["at"], told["turn"]) == ("orc", "dying", [8, 9], 550)
    assert told["short_for"] == 350 and told["before"]["turn"] == 300 and told["before"]["gold"] == 15
    written(tmp_path / "walk", 2, state(100), end(900, "reached", 2))
    written(tmp_path / "disco", 3, *lines[:-1], end(550, seed=3))
    text = ap2_batch.wipes([tmp_path / "walk", tmp_path / "disco"])
    assert "walk: 2 games ended of 2; 1 won" in text and "orc, dying: 1 in disco, 1 in walk" in text


def test_two_games_are_the_same_or_part_by_a_turn(tmp_path):
    one, other = tmp_path / "one", tmp_path / "other"
    written(one, 1, mark(10, "a"), mark(20, "b"), end(20))
    written(other, 1, mark(10, "a"), mark(20, "b"), end(20))
    assert ap2_batch.same(one, other)[1]
    written(other, 1, mark(10, "a"), mark(21, "c"), end(30))
    assert ap2_batch.same(one, other) == ("seed001: parted by turn 21", False)
    written(other, 1, mark(10, "a"), end(10))
    assert not ap2_batch.same(one, other)[1]


def test_a_game_that_was_cut_off_has_no_end(tmp_path):
    assert ap2_batch.ended(tmp_path / "none.jsonl") is None
    assert ap2_batch.ended(written(tmp_path, 1, state(100), cut='{"kind": "end", "se')) is None
    assert ap2_batch.ended(written(tmp_path, 2, end(100)))["turn"] == 100


@pytest.mark.parametrize("discovery", [False, True])
def test_a_randomish_game_has_the_old_autoplays_party_of_the_seed(tmp_path, discovery):
    """So the two can be compared seed by seed; and the file says who they are."""
    def dealt(**how):
        return [(m.name, m.race.name, m.profession.name, m.strength) for m in build_party(world_seed=4, **how).members]

    def played(*party):
        ap2_batch.play(4, tmp_path, discovery, 20, *party)
        first = ap2_batch.lines(tmp_path / "seed004.jsonl")[0]
        assert first["kind"] == "party"
        return [(m["name"], m["race"], m["class"], m["strength"]) for m in first["members"]]

    assert played("randomish") == dealt(random_party=True) != dealt()
    assert played() == played("standard") == dealt(autoplay="2.0") != dealt()


def test_blows_are_written_and_change_nothing(tmp_path):
    """The same game key for key with the blows and without; and what they
    say each member lost and won back is what the fight cost them, but for
    the odd point of the map's own turn after it."""
    from ap2_batch import lines, play, same

    ends = []
    for blows in (False, True):
        (folder := tmp_path / str(blows)).mkdir()
        ends.append(play(3102, folder, True, 1500, "BCDR", blows))
    text, good = same(tmp_path / "False", tmp_path / "True")
    assert good, text
    plain, told = (lines(tmp_path / str(b) / "seed3102.jsonl") for b in (False, True))
    assert [x for x in told if x["kind"] != "blows"][:-1] == plain[:-1]
    fights = [(a, b) for a, b in zip(told, told[1:]) if a["kind"] == "fight"]
    assert fights and all(b["kind"] == "blows" and len(b["foes"]) == len(a["foes"]) for a, b in fights)
    for fight, blows in fights:
        for i in range(4):
            told_by = sum(r[4] for r in blows["rows"] if r[3] == i)
            assert abs(fight["after"]["hp"][i] - fight["before"]["hp"][i] - told_by) <= 1
    deeds = {r[2] for _, b in fights for r in b["rows"]}
    assert "melee" in deeds and "move" in deeds


def test_the_arena_is_itself_again_after_the_blows():
    from ap2_blows import Blows

    from py_exodus.combat.arena import CombatArena

    names = ("execute_player_action", "_execute_single_monster_ai", "_age_round")
    was = [getattr(CombatArena, n) for n in names]
    with Blows().noted():
        assert all(getattr(CombatArena, n) is not f for n, f in zip(names, was))
    assert [getattr(CombatArena, n) for n in names] == was
