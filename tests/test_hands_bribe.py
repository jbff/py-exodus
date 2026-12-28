"""Bribing a guard in the way (py_exodus/hands/town_jobs.py), in the real game."""
import random

import pytest

from py_exodus import special_commands
from py_exodus.constants import Status
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import SOSARIA, Chart
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot
from py_exodus.special_commands import BRIBE
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import BRITISH, castle, new_game
from tests.test_hands_shops import golds

RICH = 10 * BRIBE  # a purse that pays a good many bribes
SPLIT = (3 * BRIBE // 10,) * 3 + (BRIBE - 9 * BRIBE // 10,)  # four purses that only together make a bribe


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def play(assets):
    play = new_game(assets)
    purses(play, RICH, 0, 0, 0)
    return play


def purses(play, *gold):
    for m, g in zip(play.party.members, gold):
        m.gold = g


# --- the guard by the lava (the user, 2026-12-24) ------------------------------

#: Lord British's castle: the passage beside the lava, one square wide, and
#: the guard who follows the party, between it and the way out.
IN_THE_PASSAGE, BEHIND = (24, 40), (25, 40)


def by_the_lava(play):
    """The way out is past the guard, or over the lava. The order leads out of the castle."""
    game_map = castle(play, IN_THE_PASSAGE).game_map
    follower = next(n for n in game_map.npcs if n.tile_name == "guard" and n.movement == "FOLLOW_AVATAR")
    follower.x, follower.y = BEHIND
    game_map.npcs = [follower]
    for m in play.party.members:
        m.character.max_hp = m.hp = 2000
        m.keys = 5  # for the door before the way out


def walks_out(play, full, *facts, hands=None):
    """The keys up to the way out of the castle, or the first 150."""
    book, keys = Book(), []
    for fact in facts:
        book.learn(fact)
    hands = hands or Hands(full, book)
    hands.give(Order("go_home", "sosaria", Spot(SOSARIA, 45, 18)))
    screen = play.screen
    for n in range(20000):
        answer = hands.step(play.sm)
        if play.screen is not screen or len(keys) >= 150 or isinstance(answer, (Done, Failed)):
            break
        if isinstance(answer, Press):
            keys.append(answer.key)
        play.sm.update(1 / 60)
    return keys


def burnt(play):
    return any(m.hp < 1990 for m in play.party.members)


def test_a_guard_who_shuts_the_way_round_the_lava_is_bribed(play, full):
    by_the_lava(play)
    keys = walks_out(play, full, "bribe")
    assert "".join(k for k in keys if len(k) == 1).count("bribe") == 1 and not burnt(play)
    assert sum(golds(play)) == RICH - BRIBE and play.screen.map_id == SOSARIA


@pytest.mark.parametrize("gold, left", [((500, BRIBE - 1, BRIBE, 300), [500, BRIBE - 1, 0, 300]), (SPLIT, None)])
def test_the_first_who_lives_and_has_the_gold_pays_or_it_is_joined(play, full, gold, left):
    purses(play, *gold)
    by_the_lava(play)
    first = play.party.members[0]
    first.character.status, first.hp = Status.DEAD, 0
    if left is None:
        first.character.status, first.hp = Status.GOOD, 2000
    keys = walks_out(play, full, "bribe")
    assert "b" in keys and golds(play) == (left or [sum(SPLIT) - BRIBE, 0, 0, 0])


@pytest.mark.parametrize("gold, facts", [(0, ("bribe",)), (RICH, ())])
def test_without_the_gold_or_not_told_of_bribes_it_takes_its_chances(play, full, gold, facts):
    purses(play, gold, 0, 0, 0)
    by_the_lava(play)
    assert "b" not in walks_out(play, full, *facts) and burnt(play) and sum(golds(play)) == gold


def test_with_the_mark_of_fire_on_all_it_walks_on_the_lava(play, full):
    by_the_lava(play)
    for m in play.party.members:
        m.marks[1] = True
    assert "b" not in walks_out(play, full, "bribe") and not burnt(play) and sum(golds(play)) == RICH


def test_the_mark_on_one_of_them_is_not_enough(play, full):
    by_the_lava(play)
    play.party.members[0].marks[1] = True
    assert "b" in walks_out(play, full, "bribe") and not burnt(play)


def test_a_guard_who_takes_the_gold_and_stays_is_paid_twice_at_most(play, full, monkeypatch):
    """Then he was tried in vain, and the party takes its chances on the lava."""
    def keeps_it(member, *_, **__):
        member.gold -= BRIBE
        return ""

    monkeypatch.setattr(special_commands, "do_bribe", keeps_it)
    by_the_lava(play)
    play.screen.game_map.npcs[0].movement = "FIXED"  # on another square he would be tried anew
    walks_out(play, full, "bribe")
    assert burnt(play) and sum(golds(play)) == RICH - 2 * BRIBE


# --- the guard who follows, in the only way out (2026-12-27) --------------------

#: The gap out of Lord British's throne room, a guard who stands still on
#: either side of it, and the hall beyond, from where the one who follows comes.
THE_THRONE, BESIDE_THE_GAP, THE_HALL = (32, 16), ((31, 19), (33, 19)), (32, 23)


#: Three squares in a row between the throne and the gap, with somebody on
#: each square around them.
NO_ROOM = ((32, 15), *((x, y) for x in (31, 33) for y in (16, 17, 18)))


def by_the_gap(play, movement="FOLLOW_AVATAR", crowd=()):
    """He comes to meet the party in the gap, the only way out it has the
    keys for. Others stand on the squares of ``crowd``."""
    game_map = castle(play, THE_THRONE).game_map
    still = [n for n in game_map.npcs if (n.x, n.y) in BESIDE_THE_GAP]
    assert len(still) == 2
    him = next(n for n in game_map.npcs if n.tile_name == "guard" and n.movement == "FOLLOW_AVATAR")
    (him.x, him.y), him.movement = THE_HALL if movement == "FOLLOW_AVATAR" else (32, 19), movement
    others = [n for n in game_map.npcs if n not in (*still, him)][: len(crowd)]
    for person, (person.x, person.y) in zip(others, crowd):
        person.movement = "FIXED"
    game_map.npcs = [*still, him, *others]
    for m in play.party.members:
        m.keys = 0


@pytest.mark.parametrize("fire", [False, True])
def test_a_guard_who_follows_and_leaves_no_way_at_all_is_bribed(play, full, fire):
    """The Mark of Fire is no help where there is no lava."""
    by_the_gap(play, crowd=NO_ROOM)
    for m in play.party.members:
        m.marks[1] = fire
    keys = walks_out(play, full, "bribe")
    assert "".join(k for k in keys if len(k) == 1).count("bribe") == 1
    assert sum(golds(play)) == RICH - BRIBE and play.screen.map_id == SOSARIA


@pytest.mark.parametrize("facts", [(), ("bribe",)])
def test_one_who_follows_is_drawn_aside_and_walked_round_where_there_is_room(play, full, facts):
    by_the_gap(play)
    keys = walks_out(play, full, *facts)
    assert sum(golds(play)) == RICH and play.screen.map_id == SOSARIA and "space" not in keys


@pytest.mark.parametrize("movement, crowd, facts", [("FIXED", (), ("bribe",)), ("FOLLOW_AVATAR", NO_ROOM, ())])
def test_one_who_does_not_follow_is_waited_for_and_so_is_he_by_a_party_not_told_of_bribes(play, full, movement, crowd, facts):
    by_the_gap(play, movement, crowd)
    assert "b" not in walks_out(play, full, *facts) and sum(golds(play)) == RICH and play.screen.map_id == BRITISH


@pytest.mark.parametrize("seed", range(12))
def test_out_of_the_throne_room_past_the_guard_who_came_along_and_the_jesters(play, full, seed):
    """As in a game that stood there for 260,000 turns (AACL, seed 2999): he
    comes in after the party, and shuts the gap as it leaves."""
    game_map = castle(play, (32, 15)).game_map
    him = next(n for n in game_map.npcs if n.tile_name == "guard" and n.movement == "FOLLOW_AVATAR")
    him.x, him.y = THE_HALL
    for m in play.party.members:
        m.keys = 0
    random.seed(seed)
    walks_out(play, full)
    assert play.screen.map_id == SOSARIA and sum(golds(play)) == RICH
