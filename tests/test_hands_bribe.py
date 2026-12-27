"""Bribing a guard (py_exodus/hands/town_jobs.py), in the real game: the party
is shut in, in a room of the castle."""
import random

import pytest

from py_exodus import special_commands
from py_exodus.constants import Status
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import SOSARIA, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot
from py_exodus.special_commands import BRIBE
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import BRITISH, SPOT, castle, levels, new_game, run
from tests.test_hands_shops import golds, ordered, run_loading

#: The room's doorway is in the west, and leads nowhere but out.
DOORWAY, PARTY, INSIDE = (45, 32), (46, 32), (47, 32)
RICH = 10 * BRIBE  # a purse that pays a good many bribes
SPLIT = (3 * BRIBE // 10,) * 3 + (BRIBE - 9 * BRIBE // 10,)  # four purses that only together make a bribe
BRIBE_KEYS = ["o", *"bribe", "return"]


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


def shut_in(play, *people, at=PARTY, opened=True):
    """The party in the room, its door opened, and only these people about,
    each a tile's name, a square and a movement."""
    game_map = castle(play, at).game_map
    if opened:
        game_map.set_tile(*DOORWAY, game_map.get_tile(44, 32))
    cast = []
    for name, square, movement in people:
        person = next(n for n in game_map.npcs if n.tile_name == name and n not in cast)
        (person.x, person.y), person.movement = square, movement
        cast.append(person)
    game_map.npcs = cast
    return cast


def bribe(spot=SPOT):
    return Order("bribe", "shut_in", spot)


def left(play):
    return [(n.x, n.y) for n in play.screen.game_map.npcs]


# --- one guard -----------------------------------------------------------------


def test_bribed_he_leaves_and_the_party_gets_out(play, full):
    shut_in(play, ("guard", DOORWAY, "FOLLOW_AVATAR"), ("lord_british", (32, 14), "FIXED"))
    hands = ordered(full, bribe())
    assert run(play, hands) == (Done(), [*BRIBE_KEYS, "1", "left"])
    assert left(play) == [(32, 14)] and golds(play) == [RICH - BRIBE, 0, 0, 0]
    hands.give(Order("see_lord_british", "level", SPOT))
    assert run(play, hands)[0] == Done() and levels(play) == [2, 2, 2, 2]


def test_the_first_who_lives_and_has_the_gold_pays(play, full):
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    purses(play, 500, BRIBE - 1, BRIBE, 300)
    first = play.party.members[0]
    first.character.status, first.hp = Status.DEAD, 0
    assert run(play, ordered(full, bribe())) == (Done(), [*BRIBE_KEYS, "3", "left"])
    assert golds(play) == [500, BRIBE - 1, 0, 300]


def test_gold_split_four_ways(play, full):
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    purses(play, *SPLIT)
    assert run(play, ordered(full, bribe())) == (Done(), ["j", "1", *BRIBE_KEYS, "1", "left"])
    assert play.party.gold == 0


def test_one_who_hunts_the_party(play, full):
    """He is gone before he strikes, if one purse holds the gold. Joining it
    first takes the turn he attacks in."""
    guard, = shut_in(play, ("guard", DOORWAY, "ATTACK_AVATAR"))
    guard.turned = True
    fights = []

    def watch(_):
        fights.append(look(play.sm).place == "fight")

    assert run(play, ordered(full, bribe()), watch) == (Done(), [*BRIBE_KEYS, "1", "left"])
    assert not any(fights) and left(play) == []


def test_one_gold_short_of_a_bribe(play, full):
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    purses(play, BRIBE - 1, 0, 0, 0)
    assert run(play, ordered(full, bribe())) == (Failed("no gold"), [])


def test_a_merchant_is_not_bribed(play, full):
    shut_in(play, ("merchant", DOORWAY, "FIXED"))
    assert run(play, ordered(full, bribe())) == (Failed("not there"), [])


def test_nor_a_guard_who_is_not_beside_the_party(play, full):
    shut_in(play, ("guard", (44, 32), "FIXED"), ("guard", (47, 31), "FIXED"))
    assert run(play, ordered(full, bribe())) == (Failed("not there"), [])


# --- which of them -------------------------------------------------------------


@pytest.mark.parametrize("spot", [SPOT, Spot(SOSARIA, 45, 18)])
@pytest.mark.parametrize("beyond", [[], [("guard", (44, 32), "FIXED")]])
def test_of_two_guards_the_one_in_the_doorway(play, full, spot, beyond):
    """Also with another behind him; and on the way out of the castle."""
    shut_in(play, ("guard", INSIDE, "FIXED"), ("guard", DOORWAY, "FIXED"), *beyond)
    assert run(play, ordered(full, bribe(spot))) == (Done(), [*BRIBE_KEYS, "1", "left"])
    assert left(play) == [INSIDE, *(square for _, square, _ in beyond)]


def test_the_one_whose_way_is_open_now(play, full):
    """West is nearer, but merchants stand all around that guard. East leads
    around by the north."""
    west, east = (44, 37), (46, 37)
    crowd = [("merchant", square, "FIXED") for square in ((43, 37), (44, 36), (44, 38))]
    shut_in(play, ("guard", west, "FIXED"), ("guard", east, "FIXED"), *crowd, at=(45, 37))
    for y in (36, 38):
        play.screen.game_map.set_tile(45, y, play.asset_mgr.tile_defs_by_name["wall"])
    assert run(play, ordered(full, bribe(Spot(BRITISH, 42, 37)))) == (Done(), [*BRIBE_KEYS, "1", "right"])
    assert west in left(play) and east not in left(play)


def test_not_one_who_is_in_nobodys_way(play, full):
    """A merchant shuts the party in."""
    shut_in(play, ("guard", INSIDE, "FIXED"), ("merchant", DOORWAY, "FIXED"))
    assert run(play, ordered(full, bribe())) == (Failed("no way"), [])


@pytest.mark.parametrize("keys, end", [(1, Done()), (0, Failed("no way"))])
def test_one_before_a_locked_door(play, full, keys, end):
    """It is a way on for a party with a key."""
    shut_in(play, ("guard", (48, 32), "FIXED"), ("guard", PARTY, "FIXED"), at=INSIDE, opened=False)
    for m in play.party.members:
        m.keys = 0
    play.party.members[0].keys = keys
    assert run(play, ordered(full, bribe()))[0] == end
    assert left(play) == [(48, 32), PARTY][: 2 - keys]


def test_no_gold_for_a_way_with_more_doors_than_keys(play, full):
    """This room's door, and more beyond it."""
    shut_in(play, ("guard", PARTY, "FIXED"), at=INSIDE, opened=False)
    for m, keys in zip(play.party.members, (1, 0, 0, 0)):
        m.keys = keys
    assert run(play, ordered(full, bribe(Spot(BRITISH, 24, 9)))) == (Failed("no way"), [])
    assert play.party.gold == RICH


# --- how often -----------------------------------------------------------------


@pytest.mark.parametrize("behind, end, spent", [(0, Done(), BRIBE), (1, Done(), 2 * BRIBE), (2, Failed("refused"), 2 * BRIBE)])
def test_another_takes_his_square(play, full, behind, end, spent):
    """They follow the party, the first in the queue moving first. Never more than two bribes go."""
    shut_in(play, *(("guard", (45 - i, 32), "FOLLOW_AVATAR") for i in reversed(range(1 + behind))))
    assert run(play, ordered(full, bribe()))[0] == end
    assert play.party.gold == RICH - spent


@pytest.mark.parametrize("gold", [(BRIBE, 4 * BRIBE, 0, 0), (BRIBE, BRIBE, 0, 0), (3 * BRIBE // 2, 3 * BRIBE // 2, BRIBE // 2, 0)])
def test_he_takes_the_gold_and_stays(play, full, monkeypatch, gold):
    """Refused, whether the gold left is enough, none, or would have to be joined."""
    def keeps_it(member, *_, **__):
        member.gold -= BRIBE
        return ""

    monkeypatch.setattr(special_commands, "do_bribe", keeps_it)
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    purses(play, *gold)
    end, keys = run(play, ordered(full, bribe()))
    assert end == Failed("refused") and keys == [*BRIBE_KEYS, "1", "left", *BRIBE_KEYS, "2", "left"]
    assert play.party.gold == sum(gold) - 2 * BRIBE


def test_the_party_is_pushed_away_from_him(play, full):
    """Nor is he done with when he is out of sight."""
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    hands = ordered(full, bribe())
    assert hands.step(play.sm) == Press("o")
    play.screen.avatar_x, play.screen.avatar_y = 32, 60
    end, _ = run(play, hands)
    assert end == Failed("not there") and play.party.gold == RICH


def test_a_fight_in_the_middle(play, full):
    shut_in(play, ("guard", DOORWAY, "FIXED"))
    hands = ordered(full, bribe())
    for _ in range(3):
        hands.step(play.sm)
    play.enter_combat("orc", monster_count=1)
    end, _ = run(play, hands)
    assert end == Done() and left(play) == []


def test_a_saved_and_loaded_order_goes_on(play, full):
    shut_in(play, *(("guard", (45 - i, 32), "FOLLOW_AVATAR") for i in reversed(range(3))))
    assert run_loading(play, full, bribe())[0] == Failed("refused") and play.party.gold == RICH - 2 * BRIBE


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
