"""Dawn (py_exodus/hands/dawn_jobs.py), in the real game: the castle's jester
who tells where it is, the wait for its gate, the wizard walled in by two
others, and the way out with time stopped; and what is packed for it."""
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Profession, Spell, Status
from py_exodus.entities.upkeep import guild_lots, piece_prices
from py_exodus.hands import hands as hands_module, pursuit
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import BESIDE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.quest import clues, tree
from py_exodus.quest.book import Book
from py_exodus.quest.from_game import view_of
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import Spot, Test, shortfall
from py_exodus.screens.town import TownScreen
from py_exodus.special_commands import BRIBE
from py_exodus.ui.text_log import shared_history
from py_exodus.world import moons
from tests.play_driver import PlaySession
from tests.quest_helpers import gate
from tests.test_hands_lord_british import BRITISH, new_game, run
from tests.test_hands_shops import supplies
from tests.test_hands_talk import into, party, talked

DAWN = MAP_NAME_TO_ID["DAWN"]
SPOT = Spot(SOSARIA, *gate("DAWN"))
#: The wizard who tells where the Exotics lie, the two who wall him in, and
#: the square from which either of them can be attacked.
WIZARD, FLANKS, CORNER = (57, 57), {(57, 56), (56, 57)}, (56, 56)
#: The straight way out, three squares of it ahead of the party and clear.
ROAD = (20, 32)
#: The doors of the castle's cells: the monsters', and three with a thief in each.
CELLS = (46, 44), (46, 40), (40, 40), (40, 44)
IN_CELLS = [[39, 40], [39, 44], [47, 40]]  # where the prisoners of the last three are first seen, come to their doors


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    play = new_game(assets)
    for m in play.party.members:
        m.character.level, m.character.max_hp, m.food = 12, 1200, 500
        m.hp, m.mp, m.gold, m.powder = 1200, 0, 0, 0
    return play


def dawn(**memory):
    return Order("dawn_wizard", "learn", SPOT, shop="walled_in", memory=memory)


def given(play, order, chart=None):
    hands = Hands(chart or Chart.full(play.asset_mgr))
    hands.give(order)
    return hands


def inside(play, at=CORNER):
    into(play, DAWN)
    play.screen.avatar_x, play.screen.avatar_y = at
    return play.screen


def pack(play):
    """What the way packs for the guards."""
    play.party.members[0].powder, play.party.members[1].gold = 3, 2 * BRIBE


def beside_a_guard(play, *steps):
    """On the way out, the line heard, with a guard who hunts the party at
    each of ``steps`` from it, and nobody else."""
    screen = inside(play, ROAD)
    guards = [n for n in screen.game_map.npcs if n.tile_name == "guard"][: len(steps)]
    for guard, (dx, dy) in zip(guards, steps):
        guard.x, guard.y, guard.movement, guard.turned = ROAD[0] + dx, ROAD[1] + dy, "ATTACK_AVATAR", True
    screen.game_map.npcs, screen.game_map.alarmed = guards, True
    return dawn(no_more=True, **{"in": True})


@pytest.fixture
def fights(monkeypatch):
    """Who was fought, by square; each is beaten at once, and the guards
    hunt the party as after any fight in a town."""
    fought = []

    def fight(screen, npc):
        fought.append((npc.tile_name, npc.x, npc.y))
        screen.game_map.alarmed = True
        for person in screen.game_map.npcs:
            if person.tile_name == "guard":
                person.movement, person.turned = "ATTACK_AVATAR", True
        screen._combat_npc = npc
        screen.end_combat(True)

    monkeypatch.setattr(TownScreen, "_start_exodus_combat", fight)
    return fought


def wizard(play, number, mp):
    m = play.party.members[number - 1]
    m.character.profession = Profession.WIZARD
    m.mp = mp


def heard(play):
    return {f for _, facts in clues.read(" ".join(shared_history(play.party).since(0))) for f in facts}


def castle_visit(assets, seed):
    """In the castle, with what is packed for its locked doors."""
    play = new_game(assets, seed=seed)
    party(play, gold=2 * BRIBE, keys=tree.load().needs["keys"].test.at_least, level=12)
    for m in play.party.members:
        m.character.max_hp = m.hp = 1200
    return play, Order("talk", "learn", into(play, BRITISH), shop="locked")


# --- the jester ----------------------------------------------------------------


def test_the_jester_is_heard_from_beside_the_lava(assets):
    """The castle's jester who tells where Dawn is stands on lava, in a hall
    behind a locked door, and nothing of it is known: he is walked up to
    over the lava, as Go prices it."""
    play, order = castle_visit(assets, seed=0)
    game_map = play.screen.game_map
    him = next(n for n in game_map.npcs if "AWAIT DAWN" in (n.conversation or "") and n.tile_name == "jester")
    assert all(game_map.get_tile(him.x + dx, him.y + dy).burns for dx, dy in BESIDE)
    _, talks, pressed = talked(play, order)
    assert talks.count(him) == 1 and "dawn_where" in heard(play)
    assert "a" not in pressed and all(m.hp > 0 for m in play.party.members)


@pytest.mark.parametrize("seed", range(3))
def test_the_castles_prisoners_are_let_out_but_not_its_monsters(assets, fights, seed):
    """Four cells open off the jester's hall: a thief in three, heard one a
    visit though none has a word to say, and monsters in one, which stays
    shut. The keys packed are enough, nothing of the castle being known."""
    play, order = castle_visit(assets, seed)
    end, talks, _ = talked(play, order, Chart.blank(assets))
    assert end == Done() and order.memory["no_more"] and "dawn_where" in heard(play)
    thieves = [(n.start_x, n.start_y) for n in talks if n and n.movement == "FOLLOW_AVATAR"]
    assert sorted(thieves) == [(38, 40), (38, 44), (48, 40)]
    assert sorted([x, y] for x, y, what in order.memory["behind"] if what == "heard") == IN_CELLS
    assert not fights and all(m.hp > 0 for m in play.party.members)


@pytest.mark.parametrize("seed", range(3))
def test_a_cell_whose_prisoner_was_heard_on_another_errand_stays_shut(assets, seed):
    """Let out again, he would stand in his doorway, and the party would wait
    before it to see the corners of his cell. The keys go on the hall and
    the castle's two other doors."""
    play, order = castle_visit(assets, seed)
    book = Book()
    people = play.screen.game_map.npcs
    book.note_heard(BRITISH, [n.number for n in people if n.tile_name == "thief" and n.movement == "FOLLOW_AVATAR"])
    end, talks, pressed = talked(play, order, Chart.blank(assets), book)
    assert end == Done() and order.memory["no_more"] and "dawn_where" in heard(play)
    assert sorted([x, y] for x, y, what in order.memory["behind"] if what == "heard") == IN_CELLS
    assert pressed.count("u") == 3 and not [n for n in talks if n and n.movement == "FOLLOW_AVATAR"]


def test_a_guard_behind_a_door_says_nothing_of_it(assets, fights):
    """One walks about in the jester's hall, and may be the first seen there."""
    play, order = castle_visit(assets, seed=0)
    guard = next(n for n in play.screen.game_map.npcs if n.tile_name == "guard" and (n.x, n.y) == (43, 47))
    guard.x, guard.y, guard.movement = 46, 31, "FIXED"
    talked(play, order)
    assert "dawn_where" in heard(play) and not fights


def in_the_cell(assets, movement="FIXED", line=None, keeps=False, monster=None):
    """The castle visited with a cleric in the monsters' cell, who may be a
    keeper, and the ``monster`` left there. Was he talked to, and is the door
    open?"""
    play, order = castle_visit(assets, seed=0)
    game_map, (door, y) = play.screen.game_map, CELLS[0]
    cell = [n for n in game_map.npcs if door < n.x <= door + 2 and abs(n.y - y) <= 1]
    him = next(n for n in cell if n.tile_name == "thief")
    him.tile_name, him.movement, him.x, him.y, him.conversation = "cleric", movement, door + 2, y, line
    him.vendor = next(n.vendor for n in game_map.npcs if n.vendor) if keeps else None
    # The three thieves are gone from the other cells: nobody else is let out.
    game_map.npcs = [n for n in game_map.npcs if n is him or n.movement != "FOLLOW_AVATAR" or n.tile_name != "thief"]
    game_map.npcs = [n for n in game_map.npcs if n is him or n.tile_name == monster or all(n is not c for c in cell)]
    _, talks, _ = talked(play, order)
    return any(n is him for n in talks), game_map.get_tile(door, y).rule != "locked_door"


@pytest.mark.parametrize("movement", ("FIXED", "FOLLOW_AVATAR"))
@pytest.mark.parametrize("line", ("HELLO!", None))
def test_a_prisoner_is_heard_whatever_he_may_say(assets, fights, movement, line):
    assert in_the_cell(assets, movement, line) == (True, True) and not fights


@pytest.mark.parametrize("others", ({"monster": "balron"}, {"keeps": True}))
def test_a_door_with_a_monster_or_only_a_keeper_behind_it_stays_shut(assets, fights, others):
    assert in_the_cell(assets, line="HELLO!", **others) == (False, False) and not fights


# --- the gate ------------------------------------------------------------------


def test_it_waits_on_dawns_square_for_the_double_new_moon_and_for_nothing_else(play):
    party_ = play.party
    party_.x, party_.y = SPOT.x, SPOT.y
    party_.moon_phase = moons.PHASES - 2
    hands, waited = given(play, dawn()), []
    while play.screen.map_id != DAWN:
        sight = look(play.sm)
        answer = hands.step(play.sm)
        if isinstance(answer, Press):
            waited.append((answer.key, sight.moons, (sight.x, sight.y)))
        play.sm.update(1 / 60)
    *passes, last = waited
    assert last == ("e", (0, 0), (SPOT.x, SPOT.y))
    assert passes and all(key == "space" and any(up) and at == (SPOT.x, SPOT.y) for key, up, at in passes)
    assert len(passes) <= 2 * moons.TURNS_PER_PHASE


def test_it_enters_on_the_double_new_moon(play):
    play.party.x, play.party.y = SPOT.x, SPOT.y
    play.party.moon_phase = 0
    _, keys = run(play, given(play, dawn()), upto=1)
    assert keys == ["e"] and play.screen.map_id == DAWN


# --- the first visit ---------------------------------------------------------------


def test_the_first_visit_finds_the_walled_in_wizard_and_attacks_nobody(play, fights, talks):
    """With nothing packed. All he is seen past are heard, and he is left for
    another visit: what the party needs for him it learns only here."""
    into(play, DAWN)
    order = Order("visit_dawn", "learn", SPOT, shop="dawn")
    end, keys = run(play, given(play, order), limit=4000)
    assert end == Done() and not fights and "a" not in keys and play.screen.map_id == DAWN
    assert order.memory["no_more"] and order.memory["found"] == [["walled_in", *SPOT]]
    assert FLANKS <= {to for _, to, _ in talks} and WIZARD not in {to for _, to, _ in talks}
    assert "dig" in heard(play) and "dig_isles" not in heard(play)


def test_whoever_blocks_and_was_heard_then_is_not_asked_again(play, fights, talks):
    screen, book = inside(play), Book()
    pack(play)
    book.note_heard(DAWN, [n.number for n in screen.game_map.npcs if (n.x, n.y) in FLANKS])
    assert talked(play, dawn(), Chart.full(play.asset_mgr), book)[0] == Done()
    assert [to for _, to, _ in talks] == [WIZARD] and "dig_isles" in heard(play)


# --- the wizards -----------------------------------------------------------------


def test_the_gold_is_in_one_purse_before_the_fight(play, fights):
    for m in play.party.members:
        m.gold = BRIBE // 2
    inside(play)
    hands, purses = given(play, dawn()), []
    while not fights:
        purses = [m.gold for m in play.party.members]
        hands.step(play.sm)
        play.sm.update(1 / 60)
    assert sorted(purses) == [0, 0, 0, 2 * BRIBE]


def test_only_the_wizard_who_blocks_is_attacked(play, fights):
    """From the way in, knowing nobody: he is found by looking round."""
    into(play, DAWN)
    pack(play)
    end, keys = run(play, given(play, dawn()))
    assert end == Done() and keys.count("a") == 1
    (name, *at), = fights
    assert name == "wizard" and tuple(at) in FLANKS


@pytest.fixture
def talks(monkeypatch, fights):
    """Each talk: from where, to where, and how many fights came before it."""
    held, talk = [], TownScreen._talk_to_direction

    def spy(screen, direction, speaker=None):
        x, y = screen.avatar_x, screen.avatar_y
        held.append(((x, y), (x + direction.dx, y + direction.dy), len(fights)))
        talk(screen, direction, speaker)

    monkeypatch.setattr(TownScreen, "_talk_to_direction", spy)
    return held


def test_the_wizard_behind_is_heard_from_the_beaten_ones_square(play, fights, talks):
    inside(play)
    pack(play)
    assert run(play, given(play, dawn()))[0] == Done()
    assert talks[-1] == (fights[0][1:], WIZARD, 1)
    assert "dig_isles" in heard(play)


def test_the_wizard_who_blocks_is_heard_before_he_is_attacked(play, fights, talks):
    """He says how to dig, and nobody else but the other one does. It is the
    last thing before the fight: the gold is joined by then."""
    inside(play)
    pack(play)
    play.party.members[0].gold = BRIBE
    end, keys = run(play, given(play, dawn()))
    (_, him, before), _ = talks
    assert end == Done() and him == fights[0][1:] and before == 0
    assert "dig" in heard(play) and keys.index("j") < keys.index("t") < keys.index("a")


@pytest.mark.parametrize("missed", (False, True), ids=("no word", "no talk"))
def test_a_wizard_who_says_nothing_is_asked_once_and_attacked(play, fights, talks, monkeypatch, missed):
    screen = inside(play)
    pack(play)
    for n in screen.game_map.npcs:
        n.conversation = n.conversation if (n.x, n.y) == WIZARD else None
    if missed:
        talk = TownScreen._talk_to_direction
        monkeypatch.setattr(TownScreen, "_talk_to_direction", lambda *a, **kw: talk(*a, **kw) if fights else None)
    end, keys = run(play, given(play, dawn()))
    assert end == Done() and len(fights) == 1 and keys.count("t") == 2 and keys.count("a") == 1
    assert "dig_isles" in heard(play) and "dig" not in heard(play)


def test_with_no_wizard_walled_in_it_goes_out_and_says_so(play, fights):
    screen = inside(play, (3, 32))
    screen.game_map.npcs = [n for n in screen.game_map.npcs if n.tile_name != "wizard"]
    end, keys = run(play, given(play, dawn()), limit=4000)
    assert end == Failed("not there") and not fights and "a" not in keys and play.screen.map_id == SOSARIA


# --- the guards ------------------------------------------------------------------


def test_a_guard_two_squares_off_time_is_stopped(play, fights):
    order = beside_a_guard(play, (-2, 0))
    play.party.members[2].powder = 1
    end, keys = run(play, given(play, order))
    assert end == Done() and keys[:2] == ["n", "3"] and not fights and play.party.powder == 0


def test_not_for_one_three_squares_off_nor_one_who_hunts_nobody(play):
    order = beside_a_guard(play, (3, 0), (0, -2))
    play.screen.game_map.npcs[1].movement, play.screen.game_map.npcs[1].turned = "FIXED", False
    play.party.members[0].powder = 1
    assert run(play, given(play, order), upto=1)[1] == ["left"]


def test_the_spell_goes_before_a_powder(play, fights):
    order = beside_a_guard(play, (-2, 0))
    play.party.members[0].powder = 1
    wizard(play, 2, Spell.ALTAIR.cost)
    end, keys = run(play, given(play, order))
    assert end == Done() and keys[:3] == ["c", "2", Spell.ALTAIR.code.lower()]
    assert play.party.powder == 1 and not fights


def test_with_too_little_magic_it_is_a_powder(play):
    order = beside_a_guard(play, (-2, 0))
    play.party.members[0].powder = 1
    wizard(play, 2, Spell.ALTAIR.cost - 1)
    assert run(play, given(play, order), upto=2)[1] == ["n", "1"]


def test_no_second_stop_while_time_stands_still(play, fights):
    order = beside_a_guard(play, (-2, 0))
    play.party.members[0].powder = 2
    hands, stops = given(play, order), []

    def watch(_):
        stops.append((look(play.sm).time_stopped, play.party.powder))

    assert run(play, hands, watch)[0] == Done()
    assert (True, 1) in stops and not fights
    assert all(powder == 1 for stopped, powder in stops if stopped)


def test_with_no_stop_left_a_guard_straight_beside_is_bribed(play, fights):
    order = beside_a_guard(play, (-1, 0))
    play.party.members[1].gold = BRIBE
    end, keys = run(play, given(play, order))
    assert end == Done() and keys[:9] == ["o", *"bribe", "return", "2", "left"]
    assert not fights and play.party.gold == 0


def test_a_bribe_that_worked_is_no_refusal_with_guards_on_every_side(play, fights):
    """Always another beside the party, as they close in from all sides; it
    still wants the wizard, so it does not look for a way past them."""
    order = beside_a_guard(play, (-1, 0), (0, -1), (0, 1), (1, 0))
    del order.memory["no_more"]
    play.party.members[1].gold = 4 * BRIBE
    for guard in play.screen.game_map.npcs:
        guard.movement = "FIXED"
    hands = given(play, order)
    for left in (3, 2, 1, 0):
        assert run(play, hands, upto=9)[1][0] == "o" and play.party.gold == left * BRIBE
    assert not play.screen.game_map.npcs and not fights


def test_every_guard_is_bribed_while_the_gold_lasts(play, fights):
    """One bribe after the other, not only as many as an order tries a thing."""
    order = beside_a_guard(play, (-1, 0), (-1, 0), (-1, 0))
    screen, play.party.members[1].gold = play.screen, 3 * BRIBE
    waiting, hands = screen.game_map.npcs, given(play, order)
    for left in (2, 1, 0):
        guard = waiting.pop()
        guard.x, guard.y = screen.avatar_x - 1, screen.avatar_y
        screen.game_map.npcs = [guard]
        assert run(play, hands, upto=9)[1][0] == "o" and play.party.gold == left * BRIBE
        assert run(play, hands, upto=1)[1] == ["left"]
    assert not fights


def where_they_are(play, monkeypatch):
    """At each look, where the hands would take the guards to be from the
    look before alone, seeing nobody; and where they are."""
    pairs, known = [], hands_module.known

    def blind(before, last, sight, chart):
        nobody = known(before, last, replace(sight, figures=(), seen={}), chart)
        pairs.append(({f.who: (f.x, f.y) for f in nobody}, {n.number: (n.x, n.y) for n in play.screen.game_map.npcs}))
        return known(before, last, sight, chart)

    monkeypatch.setattr(hands_module, "known", blind)
    return pairs


def test_after_a_bribe_the_others_are_a_step_on(play, fights, monkeypatch):
    """The one paid is gone before they move."""
    order = beside_a_guard(play, (3, -3), (4, 2), (-1, 0))
    play.party.members[1].gold = BRIBE
    pairs, hands = where_they_are(play, monkeypatch), given(play, order)
    while len(play.screen.game_map.npcs) == 3:
        run(play, hands, upto=1)
    hands.step(play.sm)
    assert not fights and len(pairs[-1][1]) == 2 and pairs[-1][0] == pairs[-1][1]


def test_after_a_fight_the_others_are_two_steps_on(play, monkeypatch):
    """The one that breaks into the turn, and the turn that ends it."""
    order = beside_a_guard(play, (5, -5), (5, 3), (-1, 0))
    monkeypatch.setattr(TownScreen, "_start_exodus_combat", lambda screen, npc: beaten(play, screen, npc))
    pairs, hands = where_they_are(play, monkeypatch), given(play, order)
    while len(play.screen.game_map.npcs) == 3:
        run(play, hands, upto=1)
    hands.step(play.sm)
    assert len(pairs[-1][1]) == 2 and pairs[-1][0] == pairs[-1][1]


def beaten(play, screen, npc):
    """A fight that is won at once, and the turn after it."""
    screen._combat_npc = npc
    screen.end_combat(True)
    screen._turn_owed = False
    screen._finish_turn(None)


def test_the_town_stays_turned_when_the_last_guard_is_gone(play, fights):
    """A fact of the visit, not of who is left."""
    beside_a_guard(play, (-1, 0))
    assert look(play.sm).hunted
    play.screen.game_map.npcs.clear()
    assert look(play.sm).hunted
    play.sm.pop_screen()
    inside(play)
    assert not look(play.sm).hunted


def test_with_no_way_past_them_it_takes_the_plain_way_out(play, fights, monkeypatch):
    """The guard beside the party is bribed as before, and the job ends."""
    order = beside_a_guard(play, (4, -3), (5, 2), (6, 0))
    play.party.members[1].gold = BRIBE
    searches, way_past = [], pursuit._way_past
    monkeypatch.setattr(pursuit, "_LOOKED_AT", 0)
    monkeypatch.setattr(pursuit, "_way_past", lambda *a: searches.append(way_past(*a)) or searches[-1])
    end, _ = run(play, given(play, order))
    assert end == Done() and play.screen.map_id == SOSARIA and searches and not any(searches)


def test_people_all_round_the_party_are_waited_for_and_then_it_goes_past(play, fights):
    """Discovery seed 22 (2026-12-23), in Grey: whoever it had talked to
    stood in the only way, so the search found none, and for the rest of the
    visit it took the plain way out, into the guards. People move, so they
    are no wall: it waits for them, and then goes past the guards."""
    people = [n for n in inside(play, ROAD).game_map.npcs if n.tile_name not in ("guard", "wizard")][:4]
    order = beside_a_guard(play, (5, -4))
    guard = play.screen.game_map.npcs[0]
    guard.movement = "FIXED"
    for him, (dx, dy) in zip(people, BESIDE):
        him.x, him.y, him.movement = ROAD[0] + dx, ROAD[1] + dy, "FIXED"
    play.screen.game_map.npcs = [guard, *people]
    hands = given(play, order)
    assert run(play, hands, upto=2)[1] == ["space"] * 2  # nobody is walked into, and no way is given up
    play.screen.game_map.npcs = [guard]
    run(play, hands, upto=1)
    assert order.memory["past"] and (play.screen.avatar_x, play.screen.avatar_y) != ROAD


def test_the_dead_ones_gold_pays_no_bribe(play, fights):
    """What the search may count on is what one of the living can pay."""
    beside_a_guard(play, (1, 0), (-1, 0), (0, 1), (0, -1))
    rich = play.party.members[0]
    for m in play.party.members:
        m.gold = 5 * BRIBE * (m is rich)

    def way():
        sight = look(play.sm)
        them = {f.who: (f.name, f.x, f.y) for f in sight.figures if f.name == "guard"}
        return pursuit._way_past(sight, Chart.full(play.asset_mgr), them)

    def bribed():
        return any(list(to) in [list(him[2:]) for him in them] for to, _, them in way())  # a step at a guard

    assert bribed()  # they stand all round the party
    rich.hp, rich.status = 0, Status.DEAD
    assert not look(play.sm).members[0].alive and way() and not bribed()


def test_a_search_cut_short_gives_part_of_a_way_and_is_gone_on_with(play, fights, monkeypatch):
    """And the party gets out."""
    order = beside_a_guard(play, (4, -3), (5, 2))
    searches, way_past = [], pursuit._way_past
    monkeypatch.setattr(pursuit, "_LOOKED_AT", 40)
    monkeypatch.setattr(pursuit, "_way_past", lambda *a: searches.append(way_past(*a)) or searches[-1])
    end, _ = run(play, given(play, order))
    assert end == Done() and play.screen.map_id == SOSARIA and len(searches) > 1 and all(searches)


def test_the_party_leaves_with_the_line_heard(play, fights):
    """The whole of it from Dawn's gate; then the visit is over, and the
    place has no more to tell."""
    play.party.x, play.party.y = SPOT.x, SPOT.y
    play.party.moon_phase = 0
    pack(play)
    order = dawn()
    end, _ = run(play, given(play, order))
    assert end == Done() and play.screen.map_id == SOSARIA
    assert order.memory["no_more"] and "dig_isles" in heard(play)
    assert [name for name, *_ in fights] == ["wizard"]


def test_a_saved_and_loaded_order_goes_on(play, fights):
    inside(play)
    pack(play)
    order = dawn()
    hands = given(play, order)
    while not fights:
        hands.step(play.sm)
        play.sm.update(1 / 60)
    end, keys = run(play, given(play, Order.from_dict(order.to_dict())))
    assert end == Done() and "a" not in keys and "dig_isles" in heard(play)


# --- what is packed --------------------------------------------------------------


def packed(play):
    return view_of(play.party, SPOT)


def test_a_spell_counts_for_one_stop_and_a_powder_is_packed(play):
    """Two who can cast it count for one: the magic may go in the fight."""
    two, way = Test("time_stops", 2), tree.load().ways["dawn_wizard"]
    assert shortfall(packed(play), two) == 2 and look(play.sm).time_stops == 0
    wizard(play, 1, Spell.ALTAIR.cost)
    wizard(play, 2, 2 * Spell.ALTAIR.cost)
    assert shortfall(packed(play), two) == 1 and look(play.sm).time_stops == 1
    play.party.members[3].powder = 1
    assert shortfall(packed(play), two) == 0 and look(play.sm).time_stops == 2
    play.party.members[0].mp = play.party.members[1].mp = Spell.ALTAIR.cost - 1
    assert shortfall(packed(play), two) == 1 and look(play.sm).time_stops == 1
    assert Ask("time_stops", 3) in way.pack and Ask("gold", 2 * BRIBE) in way.pack


def test_powders_are_bought_at_a_guild(play):
    """As many as the party is short of, the spell counted."""
    way = tree.load().ways["buy_powders"]
    assert (way.does, way.spot, way.near) == ("buy", "guild", None) and way.yields == ("time_stops",)
    price = piece_prices()[way.buys]
    wizard(play, 2, Spell.ALTAIR.cost)
    play.party.members[0].gold = 5 * price
    end, _ = run(play, given(play, supplies("time_stops", 2)))
    size, _ = guild_lots()[way.buys]
    assert end == Done() and play.party.powder == size == 1 and play.party.gold == 4 * price
