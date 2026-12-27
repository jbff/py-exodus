"""Who is where, as far as the party knows (py_exodus/hands/known.py): the
picture every job and Go chooses by, from one look to the next."""
from dataclasses import replace

import pytest

from py_exodus.hands.eyes import Figure, look
from py_exodus.hands.known import known
from tests.test_hands_go import BRITISH, assets, full, play, town  # noqa: F401 (fixtures)

OUR_SQUARE, THERE = (12, 40), (12, 38)


@pytest.fixture
def sight(play):  # noqa: F811
    """A look in the castle with nobody about: the tests say who is in it."""
    town(play, BRITISH, OUR_SQUARE)
    return look(play.sm)


def looks(full, sight, *each):  # noqa: F811
    """The picture after each look in turn: who is in sight in it, the
    squares it does not see, and where the party stands."""
    was, last, pictures = (), None, []
    for figures, hidden, at in each:
        seen = {square: name for square, name in sight.seen.items() if square not in hidden}
        now = replace(sight, figures=tuple(figures), seen=seen, x=at[0], y=at[1], turn=len(pictures))
        was = known(was, last, now, full)
        last = now
        pictures.append(was)
    return pictures


def test_one_out_of_sight_is_where_he_was_last_seen_till_the_square_is_seen_without_him(full, sight):  # noqa: F811
    him = Figure("cleric", *THERE, who=3)
    seen, hidden, still, empty = looks(full, sight, ([him], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE), ([], {THERE}, OUR_SQUARE), ([], (), OUR_SQUARE))
    assert seen == hidden == still == (him,) and empty == ()


def test_seen_again_where_he_was_he_stands(full, sight):  # noqa: F811
    """In sight all the while he is only someone there; so is one who has moved."""
    him, moved = Figure("dragon", *THERE), Figure("dragon", THERE[0] + 1, THERE[1])
    *_, in_sight = looks(full, sight, ([him], (), OUR_SQUARE), ([him], (), OUR_SQUARE))
    *_, again, after = looks(full, sight, ([him], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE), ([him], (), OUR_SQUARE), ([him], (), OUR_SQUARE))
    *_, elsewhere = looks(full, sight, ([him], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE), ([moved], {THERE}, OUR_SQUARE))
    assert not in_sight[0].stands and again[0].stands and after[0].stands
    assert [f.stands for f in elsewhere] == [False]  # the same one, a step on
    *_, left = looks(full, sight, ([him], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE), ([him], (), OUR_SQUARE), ([moved], (), OUR_SQUARE))
    assert [f.stands for f in left] == [False]  # he stood, and was seen to step away: he may walk on out of sight


@pytest.mark.parametrize("who", [3, -1])  # a person by their number; a monster by its name, a step on
def test_one_who_answers_the_partys_steps_follows_till_he_steps_elsewhere(full, sight, who):  # noqa: F811
    """Twice running: a wanderer's step may lead to the party once."""
    one, two, three, four, aside = (Figure("cleric", 14, y, who=who) for y in (33, 34, 35, 36, 36))
    aside = replace(aside, x=15)
    steps = [([one], (), (12, 37)), ([two], (), (12, 38)), ([three], (), (12, 39)), ([four], (), (12, 39)), ([aside], (), (12, 39))]
    assert [p[0].follows for p in looks(full, sight, *steps)] == [False, False, True, True, False]
    *_, hidden = looks(full, sight, *steps[:3], ([], {(14, 35)}, (12, 39)))
    assert hidden == ()  # he is not where he was: nobody knows where


def test_one_who_follows_still_does_at_a_corner_of_the_party_in_a_town(full, sight):  # noqa: F811
    """He never steps onto it, so there he stays, as he would beside it."""
    one, two, three = (Figure("guard", 14, y, who=7) for y in (33, 34, 35))
    steps = [([one], (), (12, 35)), ([two], (), (12, 36)), ([three], (), (13, 36)), ([three], (), (13, 36))]
    assert [p[0].follows for p in looks(full, sight, *steps)] == [False, False, True, True]


def test_a_new_map_begins_with_those_in_sight(full, sight):  # noqa: F811
    him = Figure("cleric", *THERE, who=3)
    was = known((), None, replace(sight, figures=(him,)), full)
    assert known(was, sight, replace(sight, map_id=BRITISH + 1, figures=()), full) == ()


@pytest.mark.parametrize("ship", ["frigate", "pirate"])
def test_no_ship_is_kept_out_of_sight(full, sight, ship):  # noqa: F811
    """The Book has the ships. And the planner's signal of a shooter to engage
    is told from those in sight, the hands' way to it from this picture: a
    ship only one of them had could send the party out and back for ever."""
    him = Figure(ship, *THERE)
    *_, hidden = looks(full, sight, ([him], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE))
    assert hidden == ()


def test_twins_seen_one_at_a_time_are_not_taken_for_each_other(full, sight):  # noqa: F811
    """Two dragons side by side, the nearer hidden at the first look: he has
    not come nearer from the square the other is still seen on, so he is
    kept when a step back hides him again (Ambrosia, the review's four places)."""
    one, other = Figure("dragon", 13, 37), Figure("dragon", 13, 38)
    first, both, again = looks(full, sight, ([one], {(13, 38)}, OUR_SQUARE), ([one, other], (), OUR_SQUARE), ([one], {(13, 38)}, OUR_SQUARE))
    assert not any(f.follows for f in both) and again == (one, other)


def test_what_is_seen_while_time_stands_still_tells_nothing(full, sight):  # noqa: F811
    him = Figure("dragon", *THERE)
    stopped = replace(sight, time_stopped=True, figures=(him,), turn=7)
    was = known((him,), replace(sight, figures=(), seen={at: name for at, name in sight.seen.items() if at != THERE}, turn=6), stopped, full)
    assert not was[0].stands
