"""The party tournament (scripts/line_ups.py, scripts/tournament.py): who
enters, how a line-up is dealt, and who is ranked first."""
import argparse
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ap2_batch  # noqa: E402
import line_ups  # noqa: E402
import tournament  # noqa: E402
import watch_ap2  # noqa: E402

from py_exodus.autoplay.party_gen import can_cast_sanctu, generate_standard_party  # noqa: E402
from py_exodus.constants import Profession  # noqa: E402
from py_exodus.entities.character import Character  # noqa: E402


def test_every_class_has_an_ideal_character_the_game_allows():
    assert set(line_ups.CLASSES.values()) == set(Profession)
    for letter in line_ups.CLASSES:
        one = line_ups.ideal(letter)
        stats = one.strength, one.dexterity, one.intelligence, one.wisdom
        good, why = Character.validate_creation(one.race, one.profession, *stats)
        assert good and sum(stats) == 50, why
        assert one.mp == one.max_mp


def test_all_parties_of_four_with_a_healer_enter_once():
    entered = line_ups.line_ups()
    assert len(entered) == len({"".join(sorted(name)) for name in entered}) == 1001 - 126
    healers = {letter for letter in line_ups.CLASSES if can_cast_sanctu(line_ups.ideal(letter))}
    assert healers == set("CDIPR")
    assert all(healers & set(name) for name in entered)


def test_the_best_trap_opener_is_in_slot_1_whatever_the_order_given():
    for name in line_ups.line_ups():
        factors = line_ups.openers(name)
        assert factors[0] == max(factors), name
    assert line_ups.in_slots("WCFT") == line_ups.in_slots("TFCW") == "TFWC"


def test_a_line_up_is_the_same_party_each_time_with_four_names():
    def told():
        return [(m.name, m.sex, m.race, m.profession, m.strength, m.roster_slot) for m in line_ups.party("CCCC").members]

    assert told() == told()
    assert len({name for name, *_ in told()}) == 4


def test_party_takes_a_line_up_or_one_of_the_two_kinds():
    assert [watch_ap2.party_kind(p) for p in ("standard", "randomish", "TFCW")] == ["standard", "randomish", "TFCW"]
    for wrong in ("tfcw", "TFC", "TFCX", "random"):
        with pytest.raises(argparse.ArgumentTypeError):
            watch_ap2.party_kind(wrong)


@pytest.mark.parametrize("version, name", [("2.0", "TBTD"), ("1.0", "TFCW")])
def test_a_standard_party_is_a_line_up_with_names_of_its_own(version, name):
    """So what a line-up did, the standard party does: the names and the sexes don't touch the dice."""
    def told(members):
        return [(m.race, m.profession, m.strength, m.dexterity, m.intelligence, m.wisdom, m.mp, m.gold) for m in members]

    assert told(generate_standard_party(version)) == told(line_ups.party(name).members)


def test_a_line_up_is_the_party_that_plays(tmp_path):
    ap2_batch.play(4, tmp_path, True, 20, "TFCW")
    first = ap2_batch.lines(ap2_batch.game_file(tmp_path, 4))[0]
    assert [m["class"][0] for m in first["members"]] == list("TFCW")
    assert [m["name"] for m in first["members"]] == [m.name for m in line_ups.party("TFCW").members]


def test_the_most_wins_come_first_then_the_fewest_turns(tmp_path, capsys):
    def ended(name, *ends):
        (tmp_path / name).mkdir()
        for seed, (how, turn) in enumerate(ends):
            line = {"kind": "end", "seed": seed, "end": how, "turn": turn}
            ap2_batch.game_file(tmp_path / name, seed).write_text(json.dumps(line) + "\n")

    ended("SLOW", ("reached", 90), ("reached", 110))
    ended("FAST", ("reached", 80), ("reached", 100))
    ended("ONCE", ("reached", 10), ("dead", 5))
    ended("SOON", ("dead", 5), ("dead", 5))
    ended("LATE", ("dead", 50), ("dead", 60))
    ended("HALF", ("reached", 1))
    assert [s.name for s in tournament.standings(tmp_path)] == ["FAST", "SLOW", "ONCE", "LATE", "SOON", "HALF"]
    best = tmp_path / "best.txt"
    assert tournament.main(["rank", str(tmp_path), "--best", "2", "--to", str(best)]) == 0
    assert best.read_text().split() == ["FAST", "SLOW"]
    out = capsys.readouterr().out
    assert "FAST    2 of   2 won,        90 turns" in out and "1 line-ups have not" in out
    assert "6 line-ups: 6 of 11 games won (55%)" in out


def test_the_games_of_a_round_are_shuffled_the_same_way_each_time():
    names = line_ups.line_ups()
    games = tournament.games_of(names, range(2))
    assert games == tournament.games_of(names, range(2))
    assert sorted(games) == sorted((name, seed) for name in names for seed in range(2))
    first = games[:100]
    assert len({name for name, _ in first}) > 80 and 30 < sum(seed for _, seed in first) < 70
