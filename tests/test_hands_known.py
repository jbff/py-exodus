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
    assert [f.stands for f in elsewhere] == [False, False] and len(elsewhere) == 2  # the square he left is not seen yet


@pytest.mark.parametrize("who", [3, -1])  # a person by their number; a monster by its name, a step on
def test_one_seen_to_step_nearer_follows_from_then_on(full, sight, who):  # noqa: F811
    far, near, aside = (Figure("cleric", x, 37, who=who) for x in (14, 13, 14))
    first, came, stayed, back = looks(full, sight, ([far], (), OUR_SQUARE), ([near], (), OUR_SQUARE), ([near], (), OUR_SQUARE), ([aside], (), OUR_SQUARE))
    assert not first[0].follows and came[0].follows and stayed[0].follows and back[0].follows
    *_, hidden = looks(full, sight, ([far], (), OUR_SQUARE), ([near], (), OUR_SQUARE), ([], {(13, 37)}, OUR_SQUARE))
    assert hidden == ()  # he is not where he was: nobody knows where


def test_a_new_map_begins_with_those_in_sight(full, sight):  # noqa: F811
    him = Figure("cleric", *THERE, who=3)
    was = known((), None, replace(sight, figures=(him,)), full)
    assert known(was, sight, replace(sight, map_id=BRITISH + 1, figures=()), full) == ()


def test_the_book_keeps_the_ships(full, sight):  # noqa: F811
    ship, *_, hidden = Figure("frigate", *THERE), *looks(full, sight, ([Figure("frigate", *THERE)], (), OUR_SQUARE), ([], {THERE}, OUR_SQUARE))
    assert ship and hidden == ()
