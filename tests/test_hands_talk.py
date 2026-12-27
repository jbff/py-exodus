"""Learning in a town (py_exodus/hands/talk_jobs.py), in the real game:
talking to its people, buying the lines of a pub or an oracle, praying in
the Circle of Light, asking Lord British; and the signal shut_in
(player/view.py)."""
import json
import random
from collections import Counter
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import Transport
from py_exodus.entities.upkeep import lines_sold
from py_exodus.hands import rounds, talk_jobs
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.player.pen import Pen
from py_exodus.player.view import view
from py_exodus.quest import clues, costs, tree
from py_exodus.quest.book import Book
from py_exodus.quest.fill import everything
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import Spot, View
from py_exodus.screens.town import TownScreen
from py_exodus.screens.vendor_dialog import BaseVendorDialog
from py_exodus.special_commands import BRIBE, PRAY_SQUARE, VISION
from py_exodus.ui.text_log import shared_history
from py_exodus.world.loader import MapLoader
from tests.play_driver import PlaySession
from tests.test_hands_bribe import shut_in
from tests.test_hands_lord_british import SPOT, new_game, run, speakers
from tests.quest_helpers import shop

BRITAIN, YEW, MONTOR_W, GULCH, FAWN = (MAP_NAME_TO_ID[name] for name in ("LCB", "YEW", "MONTOR_W", "DEATH", "FAWN"))
CASTLE = MAP_NAME_TO_ID["BRITISH"]
PUB, ORACLE = shop("pub", "LCB"), shop("oracle", "BRITISH")


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full_book():
    return everything()


def into(play, map_id):
    """In the town, on the square its way in from Sosaria leads to; and
    that way in, the town's spot in the Book."""
    gate = next(p for p in play.asset_mgr.map_defs[SOSARIA].portals if p.dest_map_id == map_id)
    play.sm.push_screen(TownScreen(
        party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=gate.start_x, start_y=gate.start_y))
    return Spot(SOSARIA, gate.x, gate.y)


def party(play, gold=0, keys=0, level=6):
    for m in play.party.members:
        m.character.level, m.gold, m.keys = level, 0, 0
    play.party.members[0].gold, play.party.members[0].keys = gold, keys


def talked(play, order, chart=None, book=None, limit=4000):
    """The job run to its end in a town as new; with everyone the game let
    a member talk to, as they were spoken to, and the keys pressed."""
    talks = []
    original = TownScreen._talk_to_direction

    def spy(screen, direction, speaker=None):
        x, y = screen.avatar_x + direction.dx, screen.avatar_y + direction.dy
        if (ground := screen.game_map.get_tile(x, y)) is not None and ground.rule == "signs":
            x, y = x + direction.dx, y + direction.dy
        talks.append(screen._find_npc_at(x, y))
        original(screen, direction, speaker)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(TownScreen, "_talk_to_direction", spy)
        hands = Hands(chart or Chart.blank(play.asset_mgr), book)
        hands.give(order)
        end, pressed = run(play, hands, limit=limit)
    return end, talks, pressed


def streets(assets, map_id):
    """Where the party walks without a key from the town's way in."""
    gate = next(p for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == map_id)
    return Chart.full(assets).walks(map_id, {(gate.start_x, gate.start_y)})


def townsfolk(npcs, street):
    """Those who stand beside a street, but guards, keepers and Lord British."""
    return {
        n.number for n in npcs
        if n.tile_name not in ("guard", "lord_british") and n.vendor is None
        and any((n.start_x + dx, n.start_y + dy) in street for dx, dy in BESIDE)
    }  # fmt: skip


@pytest.fixture(scope="module")
def britain(assets):
    """Britain talked through once, from its way in, by a party with keys
    it may not use (the order is for those in the streets)."""
    play = new_game(assets, seed=3)
    party(play, keys=2)
    order = Order("talk", "learn", into(play, BRITAIN), shop="untalked")
    end, talks, pressed = talked(play, order)
    return play, order, end, talks, pressed


# --- talking -------------------------------------------------------------------


def test_everyone_but_guards_and_keepers_is_talked_to_once(assets, britain):
    """Those who move as well: the picture gives each a number."""
    play, _, end, talks, _ = britain
    assert end == Done()
    counts = Counter(n.number for n in talks if n is not None)
    assert set(counts.values()) == {1}
    assert set(counts) == townsfolk(play.screen.game_map.npcs, streets(assets, BRITAIN))


def test_a_guard_is_never_talked_to(britain):
    _, _, _, talks, _ = britain
    assert [n.tile_name for n in talks if n is None or n.tile_name == "guard" or n.vendor] == []


def test_with_nobody_left_the_town_has_no_more(britain):
    """Everyone there was heard, and it has no locked door."""
    _, order, end, _, _ = britain
    assert end == Done() and order.memory["no_more"] and "found" not in order.memory


def test_a_town_with_locked_doors_is_found_to_have_more(assets):
    """For another visit, with keys."""
    play = new_game(assets, seed=3)
    party(play)
    order = Order("talk", "learn", into(play, MONTOR_W), shop="untalked")
    end, _, _ = talked(play, order)
    assert end == Done() and ["locked", SOSARIA, order.spot.x, order.spot.y, 0] in order.memory["found"]


def test_a_room_that_goes_on_past_the_square_seen_through_its_door_is_more(assets):
    """The castle, whose doors the party has seen one square past: the rooms
    go on from there out of sight, and in one is who tells where Dawn is."""
    play = new_game(assets, seed=3)
    party(play)
    chart, full = Chart.blank(assets), Chart.full(assets)
    order = Order("talk", "learn", into(play, CASTLE), shop="untalked")
    chart.enter(CASTLE)
    for x, y in ((27, 18), (46, 32)):
        assert full.locked(CASTLE, x + (1 if x < 32 else -1), y)
        chart._put(CASTLE, x, y, full.tile(CASTLE, x, y))
    end, _, _ = talked(play, order, chart)
    assert end == Done() and ["locked", SOSARIA, order.spot.x, order.spot.y, 0] in order.memory["found"]


def test_one_who_walked_off_is_heard_on_the_next_visit(assets):
    """Seen, and gone when the party comes to them: the town is not crossed
    off without them, and the next errand there hears them, though all of the
    town has been looked over."""
    play, book, chart = new_game(assets, seed=3), Book(), Chart.blank(assets)
    party(play)
    spot, note, gone = into(play, BRITAIN), talk_jobs.note, []

    def seen_and_gone(sight, book):
        note(sight, book)
        if not gone and (left := book.unheard(BRITAIN)):
            gone.append(max(left))
            npcs = play.screen.game_map.npcs
            npcs.remove(next(n for n in npcs if n.number == gone[0]))

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(talk_jobs, "note", seen_and_gone)
        order = Order("talk", "learn", spot, shop="untalked")
        end, talks, _ = talked(play, order, chart, book)
    assert end == Failed("not there") and "no_more" not in order.memory and "found" not in order.memory
    assert gone[0] not in {n.number for n in talks}
    book.note_heard(BRITAIN, talk_jobs.heard(order))  # the pen's
    book.leave_all_but(SOSARIA)
    into(play, BRITAIN)
    end, talks, _ = talked(play, Order("talk", "learn", spot, shop="untalked"), chart, book)
    heard = [n.number for n in talks]  # and whoever else was not met on the visit before
    assert end == Done() and gone[0] in heard and len(heard) == len(set(heard)) < 5


@pytest.mark.parametrize("walks, end", [(True, Failed("not there")), (False, Done())])
def test_a_guard_who_walked_into_the_one_way_out_leaves_the_rest_for_another_visit(assets, walks, end):
    """Fawn, discovery seed 743 (2026-12-24): a guard on his round stood in
    the doorway of the house the party was in, and the town was crossed off
    with its south not seen, so nobody ever told of the prayer. One who has
    stood there since he was first seen is a wall, or it would come back for ever."""
    play = new_game(assets, seed=0)
    party(play)
    spot, chart, door = into(play, FAWN), Chart.full(assets), (32, 20)
    screen = play.screen
    screen.avatar_x, screen.avatar_y = 32, 17
    guard = next(n for n in screen.game_map.npcs if n.tile_name == "guard")
    screen.game_map.npcs[:] = [guard]
    guard.movement, guard.x, guard.y = "FIXED", door[0], door[1] + 2 * walks
    book, note = Book(), talk_jobs.note
    book.note_look(FAWN, chart.walks(FAWN, {(32, 17)}, off={door}) - {(32, 19)}, {})  # only the way out is left to see

    def on_his_round(sight, book):
        note(sight, book)
        if any(f.name == "guard" for f in sight.figures):
            guard.x, guard.y = door

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(talk_jobs, "note", on_his_round)
        order = Order("talk", "learn", spot, shop="untalked")
        assert talked(play, order, chart, book, limit=60)[0] == end
    assert ("no_more" in order.memory) != walks


def test_the_round_has_no_stop_behind_a_standing_guard_in_sight(assets, monkeypatch):
    """In Montor West guards stand in the only ways on: no walk leads past
    them, so once they are seen no round is laid out for what is behind."""
    play = new_game(assets, seed=2)
    party(play)
    spot, chart, plan, behind = into(play, MONTOR_W), Chart.full(assets), rounds.plan, []
    guards = {(n.x, n.y) for n in play.screen.game_map.npcs if n.tile_name == "guard" and n.movement == "FIXED"}

    def spy(known, town, here, street, squares, seen, taken):
        stops = plan(known, town, here, street, squares, seen, taken)
        behind.append(set(stops) - set(chart.walks(town, {here}, off=guards & set(taken))))
        return stops

    monkeypatch.setattr(rounds, "plan", spy)
    assert talked(play, Order("talk", "learn", spot, shop="untalked"), book=Book())[0] == Done()
    assert behind and not any(behind)


def test_nobody_the_book_has_heard_is_talked_to(assets):
    """Nor one who came at the party to fight: he is hostile to the hands,
    and no reason to come again."""
    play = new_game(assets, seed=3)
    party(play)
    order, book = Order("talk", "learn", into(play, BRITAIN), shop="untalked"), Book()
    folk = sorted(townsfolk(play.screen.game_map.npcs, streets(assets, BRITAIN)))
    foe, heard, left = folk[0], folk[1:-2], folk[-2:]
    book.note_heard(BRITAIN, heard)
    book.note_foe(BRITAIN, foe)
    end, talks, _ = talked(play, order, book=book)
    assert end == Done() and sorted(n.number for n in talks) == left and "found" not in order.memory


def test_nobody_is_attacked_in_a_town(britain):
    play, _, _, _, pressed = britain
    assert "a" not in pressed and play.screen.map_id == BRITAIN
    assert all(not n.turned for n in play.screen.game_map.npcs)


def test_the_streets_visit_spends_no_key(britain):
    play, *_ = britain
    assert sum(m.keys for m in play.party.members) == 2


def locked_visit(assets, town, seed=0, keys=8, before=()):
    """Behind the town's locked doors, from its square on Sosaria. Those who
    stand at first on the squares ``before`` were heard on another errand."""
    play = new_game(assets, seed=seed)
    party(play, gold=1000, keys=keys, level=12)
    for m in play.party.members:
        m.character.max_hp = m.hp = 1200
    gate = next(p for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == town)
    play.party.x, play.party.y = gate.x, gate.y
    order = Order("talk", "learn", Spot(SOSARIA, gate.x, gate.y), shop="locked")
    book = Book()  # those in the streets were heard on the visit before
    people = MapLoader(assets).load_map(town).npcs
    book.note_heard(town, townsfolk(people, streets(assets, town)) | {n.number for n in people if (n.start_x, n.start_y) in before})
    end, talks, pressed = talked(play, order, book=book)
    assert "a" not in pressed and all(m.hp > 0 for m in play.party.members)
    return play, order, end, [n.start_x for n in talks if n and n.movement == "FOLLOW_AVATAR"], pressed


@pytest.mark.parametrize("seed", range(3))
def test_prisoners_are_let_out_one_a_visit(assets, seed):
    """Montor West's two: heard, the party is out of the town at once, and
    goes in again with the same order. No key goes on the empty cells first:
    with two it is done, outside."""
    play, order, end, prisoners, pressed = locked_visit(assets, MONTOR_W, seed, keys=2)
    assert end == Done() and order.memory["no_more"] and play.screen.map_id == SOSARIA
    assert len(prisoners) == len(set(prisoners)) == 2 and pressed.count("u") == 2
    heard = " ".join(shared_history(play.party).since(0))
    assert {"search", "shrines"} <= {f for _, facts in clues.read(heard) for f in facts}


def test_with_no_key_left_for_the_other_it_fails(assets):
    """So the town's locked doors are not crossed off."""
    _, order, end, prisoners, _ = locked_visit(assets, MONTOR_W, keys=1)
    assert end == Failed("no way") and "no_more" not in order.memory and len(prisoners) == 1


def test_each_guard_in_the_way_is_bribed_and_the_lava_is_not_walked_to_see_more(assets):
    """Death Gulch: a ring of guards behind a locked door, and beyond it a
    lake of lava the length of the town. Two bribes that worked do not make
    the third a refusal. (Of seeds 0-39 four end with "no headway", between
    a guard in one lane and a thief in the other: 0, 12, 15 and 25.)"""
    play, order, end, _, _ = locked_visit(assets, GULCH, 1)
    assert end == Done() and order.memory["no_more"]
    assert 1000 - sum(m.gold for m in play.party.members) > 2 * BRIBE
    assert all(m.hp > 600 for m in play.party.members)


def people_changed(monkeypatch, change):
    """The people of a town are changed so at every entry, as the town is new each time."""
    made = TownScreen.__init__

    def init(screen, *args, **kwargs):
        made(screen, *args, **kwargs)
        change(screen.game_map)

    monkeypatch.setattr(TownScreen, "__init__", init)


def two(game_map):
    """Montor West with nobody but two prisoners, in one cell."""
    him = next(n for n in game_map.npcs if (n.start_x, n.start_y) == (26, 12))
    game_map.npcs = [him, replace(him, x=25, start_x=25, number=len(game_map.npcs))]


def test_a_cell_with_a_second_prisoner_is_not_crossed_off(assets, monkeypatch):
    """No town has one. The first, let out again, stands in its only door and
    is a wall there."""
    people_changed(monkeypatch, two)
    _, order, end, prisoners, _ = locked_visit(assets, MONTOR_W)
    assert end == Failed("no headway") and "no_more" not in order.memory and len(prisoners) == 1


@pytest.mark.parametrize("seed", (2, 11))
def test_one_let_out_does_not_shut_the_hall_he_stood_in(assets, seed):
    """Death Gulch: a thief who walks about at its door is let out (by these
    dice) and heard. The party goes in again for all that is behind it."""
    talks, talk = [], TownScreen._talk_to_direction

    def spy(screen, direction, speaker=None):
        him = screen._find_npc_at(screen.avatar_x + direction.dx, screen.avatar_y + direction.dy)
        talks.append(him and (him.start_x, him.start_y))
        talk(screen, direction, speaker)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(TownScreen, "_talk_to_direction", spy)
        _, order, end, _, pressed = locked_visit(assets, GULCH, seed)
    assert end == Done() and order.memory["no_more"] and pressed.count("u") == 2
    assert (35, 32) in talks and {(57, 9), (58, 9), (57, 57), (58, 57)} & set(talks)


def test_the_door_of_one_heard_on_another_errand_is_opened_for_another_prisoner(assets, monkeypatch):
    people_changed(monkeypatch, two)
    _, order, end, prisoners, _ = locked_visit(assets, MONTOR_W, before=[(26, 12)])
    assert end == Done() and order.memory["no_more"] and prisoners == [25]


@pytest.mark.parametrize("seed", range(3))
def test_the_door_of_one_heard_on_another_errand_is_opened_for_the_hall_behind_him(assets, seed):
    """Death Gulch's thief at the door of the hall."""
    _, order, _, _, pressed = locked_visit(assets, GULCH, seed, before=[(35, 32)])
    assert "u" in pressed and len(order.memory["people"]) > 6


def test_a_talk_is_counted_before_the_party_leaves(assets):
    """Those let out as well, who move before the command's last key."""
    _, order, _, prisoners, pressed = locked_visit(assets, MONTOR_W)
    counted = sum(n for trial, n in order.memory["tries"].items() if trial.startswith("talk "))
    assert len(prisoners) == 2 and counted == pressed.count("t")


def test_with_the_mark_of_fire_the_burning_ground_is_walked_to_see_more(assets):
    """It is plain ground then (hands/route)."""
    play = new_game(assets)
    into(play, GULCH)
    chart, sight = Chart.full(assets), look(play.sm)
    lava = next((x, y) for y in range(64) for x in range(64) if chart.ground(GULCH, x, y).burns)
    order = Order("talk", "learn", SPOT)
    sight = replace(sight, seen={})
    assert talk_jobs._unseen(order, sight, chart, {lava}, False) == set()
    marked = replace(sight, marks=frozenset({"fire"}))
    assert talk_jobs._unseen(order, marked, chart, {lava}, False) == {lava}


# --- lines -----------------------------------------------------------------------


class _WithPen:
    """Hands whose looks the pen writes in the ``book``, as the player has it."""

    def __init__(self, play, order, book):
        chart = Chart.full(play.asset_mgr)
        self.hands, self.pen, self.order = Hands(chart, book), Pen(book, chart, tree.load()), order
        self.hands.give(order)

    def step(self, sm):
        sight = self.hands.look(sm)
        self.pen.answered(sight, self.order)
        answer = self.hands.step(sm, sight)
        self.pen.write(sight, self.order)
        return answer


def bought(play, way, book, *gold):
    """An order carried out, each new, with each ``gold`` the party has:
    how each ended, and the lines bought, by kind and their number, in order."""
    does, spot, seller = way
    lines, ends = [], []
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(BaseVendorDialog, "_note_line", lambda dialog, kind, n: lines.append((kind, n)))
        for n in gold:
            party(play, gold=n, keys=1)
            ends.append(run(play, _WithPen(play, Order(does, "learn", spot, shop=seller), book), limit=3000)[0])
    return ends, lines


def gold(play):
    return sum(m.gold for m in play.party.members)


def test_the_four_round_the_circle_are_heard_on_one_visit(assets):
    play, book = new_game(assets, seed=4), Book()
    party(play)
    order = Order("talk", "learn", into(play, YEW), shop="untalked")
    end = run(play, _WithPen(play, order, book), limit=4000)[0]
    assert end in (Done(), Failed("not there"))  # one more walks about in the woods, and may be lost there
    assert len(book.spots("in_circle")) == 4 and book.spots("circle") == (Spot(YEW, *PRAY_SQUARE),)


def test_the_circles_line_is_noted_of_who_said_it_with_somebody_else_beside_the_party_too(assets):
    """Match seed 1053: the next one to talk to was chosen by the look that
    showed the line, and the line was noted of them; the party prayed a
    square off for the rest of the game."""
    play, book = new_game(assets, seed=4), Book()
    party(play)
    spot, town = into(play, YEW), play.sm.current_screen
    (x, y), folk = PRAY_SQUARE, town.game_map.npcs
    round_it = [n for n in folk if abs(n.x - x) == abs(n.y - y) == 3]
    other = next(n for n in folk if n.movement == "WANDER")
    town.avatar_x, town.avatar_y, other.x, other.y, other.movement = x + 3, y - 4, x + 3, y - 5, "FIXED"
    run(play, _WithPen(play, Order("talk", "learn", spot, shop="untalked"), book), limit=4000)
    assert {(s.x, s.y) for s in book.spots("in_circle")} == {(n.x, n.y) for n in round_it}
    assert book.spots("circle") == (Spot(YEW, x, y),)


AT_THE_PUB, AT_THE_ORACLE = ("pub_line", PUB, "pub"), ("oracle_line", ORACLE, "oracle")


def test_nine_pub_lines_cost_what_the_game_asks(assets, full_book):
    """With the last of them every pub is crossed off."""
    play, book = new_game(assets), full_book
    into(play, BRITAIN)
    ends, lines = bought(play, AT_THE_PUB, book, 1000)
    assert ends == [Done()] and lines == [("pub", n) for n in range(1, 10)]
    assert 1000 - gold(play) == sum(lines_sold("pub")) == 450
    assert not book.spots("pub") and book.spots("oracle") and not book.next_line("pub")


@pytest.mark.parametrize("way, map_id, step", [(AT_THE_PUB, BRITAIN, 10), (AT_THE_ORACLE, MAP_NAME_TO_ID["BRITISH"], 100)])
def test_the_next_visit_goes_on_where_the_last_ended(assets, full_book, way, map_id, step):
    """Another errand, after a save and load too, buys the next line and none
    twice; and a line is had for its own price, whatever was bought before."""
    play, seller = new_game(assets), way[2]
    into(play, map_id)
    ends, lines = bought(play, way, full_book, 3 * step, 2 * step)
    assert (ends, lines) == ([Done(), Failed("no gold")], [(seller, 1), (seller, 2)]) and gold(play) == 2 * step
    book = Book.from_dict(json.loads(json.dumps(full_book.to_dict())))
    assert book.lines(seller) == {step, 2 * step} and book.next_line(seller) == 3 * step
    play = new_game(assets)
    into(play, map_id)
    assert bought(play, way, book, 3 * step, 5 * step) == ([Done(), Done()], [(seller, 3), (seller, 4)])
    assert gold(play) == step and book.spots(seller)


def test_what_the_order_of_a_line_packs_is_the_next_lines_price(full_book):
    planner = Planner(tree.load(), costs.load())
    for seller, step in (("pub", 10), ("oracle", 100)):
        for price in (step, 2 * step, 3 * step):
            planner._look(View(members=()), full_book)
            assert [a.at_least for a in planner._look_at(planner.tree.ways[f"{seller}_line"]).gold] == [price]
            full_book.note_line(seller, price)


def test_the_prayer_on_the_circle_gives_the_word(assets):
    play = new_game(assets)
    party(play)
    into(play, YEW)
    end, pressed = run(play, ordered(play, Order("pray", "learn", Spot(YEW, *PRAY_SQUARE), shop="circle")))
    assert end == Done() and pressed[-6:] == ["o", *"pray", "return"]
    assert ("YELL 'EVOCARE'", ("evocare",)) in clues.read(VISION)
    assert VISION in shared_history(play.party).since(0)


def ordered(play, order):
    hands = Hands(Chart.full(play.asset_mgr))
    hands.give(order)
    return hands


def test_lord_british_is_asked_once_and_the_mark_is_learned(assets):
    """The one he holds back for the Mark of Kings asks; the others he would
    tell nothing new."""
    play = new_game(assets, exp=0)
    held = play.party.members[1].character
    held.level, held.exp = 5, 2000
    end, pressed = run(play, ordered(play, Order("see_lord_british", "learn", SPOT)))
    assert end == Done() and speakers(pressed) == ["2"]
    said = " ".join(shared_history(play.party).since(0))
    assert "mark_kings" in {f for _, facts in clues.read(said) for f in facts}


# --- shut in ---------------------------------------------------------------------


@pytest.mark.parametrize("keys", [0, 1])
def test_shut_in_is_raised_behind_a_door_with_no_key(assets, keys):
    play = new_game(assets)
    shut_in(play, opened=False)
    play.party.members[0].keys = keys
    chart = Chart.full(assets)
    signals = view(look(play.sm), play.party, chart).signals
    assert ("shut_in" in signals) == (keys == 0)


def test_out_of_doors_nobody_is_shut_in(assets):
    play = new_game(assets)
    assert "shut_in" not in view(look(play.sm), play.party, Chart.full(assets)).signals


def test_one_hidden_by_a_wall_on_the_way_to_them_is_still_walked_to(assets):
    """Yew, discovery seed 6 (2026-12-22): from (42,47) the party sees the
    cleric at (45,45), one of the circle's four; a step toward him a wall
    hides him, so it turned to the nearest square not yet looked over, a step
    back, saw him again, and so on till it starved. It knows where he is."""
    play = new_game(assets, seed=0)
    party(play)
    spot = into(play, YEW)
    play.screen.avatar_x, play.screen.avatar_y = 42, 47
    him = next(n for n in play.screen.game_map.npcs if (n.x, n.y) == (45, 45))
    book = Book()
    book.note_heard(YEW, {n.number for n in play.screen.game_map.npcs} - {him.number})
    hands = Hands(Chart.full(assets), book)
    hands.give(order := Order("talk", "learn", spot, shop="untalked"))
    assert him.number in {f.who for f in look(play.sm).figures}
    _, keys = run(play, hands, upto=12)
    assert order.memory.get("tries") == {f"talk {him.number}": 1}, keys


def test_one_who_walked_off_is_looked_for_where_he_was_first_seen(assets):
    """Met on this visit at a square looked over then, and gone from where
    he was last seen: his first square is gone back to, till it has been
    seen without him (the review, 2026-12-22: it was not, and Yew ended
    "not there" two talks short)."""
    play = new_game(assets, seed=0)
    party(play)
    into(play, YEW)
    play.screen.avatar_x, play.screen.avatar_y = 42, 47
    first, street, sight = (45, 45), streets(assets, YEW), look(play.sm)
    away = replace(sight, figures=(), seen={at: name for at, name in sight.seen.items() if at != first})
    order = Order("talk", "learn", None, looked=frozenset(street), looked_now=frozenset(street))
    for look_there in (True, False):
        order.unheard = {4: (first, look_there)}
        assert bool(talk_jobs._unseen(order, away, Chart.full(assets), street, False) & {first, *talk_jobs._around(first)}) == look_there
    book = Book()
    book.note_look(YEW, {first}, {4: first})
    book.note_look(YEW, {(1, 1)}, {})  # lost elsewhere: his first square is not in sight
    assert book.unheard(YEW) == {4: (first, True)}
