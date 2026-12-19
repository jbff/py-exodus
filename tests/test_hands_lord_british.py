"""The first whole job (py_exodus/hands/jobs.py and hands.py): to Lord
British, in the real game, until everyone he will raise is raised."""
import json
import random

import pytest

from py_exodus.constants import Profession, Status, Transport
from py_exodus.entities.character import Character
from py_exodus.hands.answers import Done, Failed, Press, Wait
from py_exodus.hands.chart import BESIDE, SIZE, SOSARIA, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.keyboard import press
from py_exodus.hands.order import Order
from py_exodus.hands.route import find
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot
from py_exodus.screens.book import BookScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.quickref import QuickRefScreen
from py_exodus.screens.town import TownScreen
from py_exodus.ui.notebook import NotebookScreen
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party
from tests.test_hands_go import monsters

BRITISH, BRITAIN = 1, 3
GATE = (45, 18)
SPOT = Spot(BRITISH, 32, 15)  # south of him


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


def new_game(assets, seed=1, exp=100):
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    play.screen.creatures.clear()
    play.screen.random_encounters_enabled = False
    for m in play.party.members:
        m.character.exp = exp
    return play


@pytest.fixture
def play(assets):
    return new_game(assets)


def castle(play, at=(32, 17), map_id=BRITISH):
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=at[0], start_y=at[1])
    )
    return play.screen


def ordered(chart):
    hands = Hands(chart)
    hands.give(Order("see_lord_british", "level", SPOT))
    return hands


def run(play, hands, before_each=lambda n: None, limit=2000):
    """Until the job ends, with a frame of the game's time after each look."""
    keys = []
    for n in range(50 * limit):
        before_each(n)
        answer = hands.step(play.sm)
        if isinstance(answer, (Done, Failed)):
            return answer, keys
        if isinstance(answer, Press):
            keys.append(answer.key)
            assert len(keys) <= limit, keys[-12:]
        play.sm.update(1 / 60)
    raise AssertionError(f"no end: {keys[-12:]}")


def levels(play):
    return [m.level for m in play.party.members]


def he(play):
    return next(n for n in play.screen.game_map.npcs if n.tile_name == "lord_british")


def speakers(keys):
    return [keys[i + 1] for i, key in enumerate(keys) if key == "t"]


# --- the job -------------------------------------------------------------------


def test_from_beside_the_castle(play, full):
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2]
    assert keys[:2] == ["up", "e"] and speakers(keys) == ["1", "2", "3", "4"]


def test_on_horseback(play, full):
    play.party.transport = Transport.HORSE
    end, _ = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and play.party.transport == Transport.HORSE


def test_a_monster_stands_on_the_castles_gate(play, full):
    play.party.x, play.party.y = 45, 21
    play.screen.creatures.append({"name": "Orc", "tile_name": "orc", "tile": "orc", "variant": 0, "x": 45, "y": 18})
    end, _ = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and not play.sm.screen_stack[0].creatures


def test_under_a_pirates_fire_it_goes_in(play, full):
    """The old one stepped on and off the gate until it was dead. This one
    takes the shots of the short way and goes in (user redesign 2026-12-18:
    a shot's reach is a cost, and here the way round costs more)."""
    play.party.x, play.party.y = 45, 21
    monsters(play, ("pirate", 48, 18))
    end, keys = run(play, ordered(full))
    assert end == Done() and keys[:4] == ["up", "up", "up", "e"]


def test_shut_in_by_a_guard_it_says_so(play, full):
    """He follows the party and stands in the one doorway. Getting out (a
    bribe, a fight) is the planner's to order."""
    screen = castle(play, (46, 32))
    game_map = screen.game_map
    guard = next(n for n in game_map.npcs if n.tile_name == "guard" and n.movement == "FOLLOW_AVATAR")
    game_map.npcs = [guard]
    guard.x, guard.y = 45, 32
    game_map.set_tile(45, 32, game_map.get_tile(44, 32))  # its door has been opened
    assert run(play, ordered(full)) == (Failed("in the way"), ["space"] * 8)


def test_he_paces_behind_a_guard_who_plugs_the_corridor(play, full):
    """Wherever he goes it is one trip, so the party's patience ends."""
    screen = castle(play, (46, 32))
    game_map = screen.game_map
    guard, king = next(n for n in game_map.npcs if n.tile_name == "guard"), he(play)
    game_map.npcs = [guard, king]
    guard.x, guard.y, guard.movement = 45, 32, "FIXED"
    game_map.set_tile(45, 32, game_map.get_tile(44, 32))  # its door has been opened

    def pace(n):
        king.x, king.y = 42 + play.party.moves % 2, 32

    assert run(play, ordered(full), pace, limit=100) == (Failed("in the way"), ["space"] * 8)


def test_from_forty_steps_away(play, full):
    play.party.x, play.party.y = next(
        (x, y) for y in range(SIZE) for x in range(SIZE)
        if (way := find(full, SOSARIA, (x, y), [GATE])) and len(way.squares) == 40
    )
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and keys.index("e") == 40


def test_out_of_another_town_first(play, full):
    castle(play, (5, 32), BRITAIN)
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and keys[:5] == ["left"] * 5


def test_three_levels_at_once(play, full):
    for m in play.party.members[1:]:
        m.character.exp = 0
    play.party.members[0].character.exp = 399
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [4, 1, 1, 1] and speakers(keys) == ["1"] * 3


@pytest.mark.parametrize("status", [Status.DEAD, Status.ASHES])
def test_the_dead_do_not_speak(play, full, status):
    first = play.party.members[0]
    first.character.status, first.hp = status, 0
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [1, 2, 2, 2] and speakers(keys) == ["2", "3", "4"]


def test_level_five_without_the_mark_of_kings(play, full):
    """He would not raise them, and the party knows it."""
    for m in play.party.members:
        m.character.level, m.character.exp = 5, 2000
    assert run(play, ordered(full)) == (Done(), [])
    play.party.members[2].character.level = 4
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [5, 5, 5, 5] and speakers(keys) == ["3"]


@pytest.mark.parametrize("exp", [0, 100])
def test_sent_to_learn_about_the_mark_it_says_it_cannot(play, full, exp):
    """Not that it is done: nobody has asked him."""
    for m in play.party.members:
        m.character.exp = exp
    hands = Hands(full)
    hands.give(Order("see_lord_british", "learn", SPOT))
    assert run(play, hands) == (Failed("not built"), [])


def test_an_order_nobody_knows_is_not_taken(play, full):
    """The one before it goes on, and no switch is left on."""
    hands = Hands(full)
    with pytest.raises(ValueError, match="juggle"):
        hands.give(Order("juggle", "level", SPOT))
    hands.step(play.sm)
    assert not play.sm.autoplay_enabled
    hands = ordered(full)
    with pytest.raises(ValueError):
        hands.give(Order("juggle", "level", SPOT))
    assert run(play, hands)[0] == Done()


def test_he_refuses(play, full, monkeypatch):
    """Two askings each, and it is over; the others are still raised."""
    stubborn = play.party.members[1].character
    raises = Character.meet_lord_british
    monkeypatch.setattr(Character, "meet_lord_british", lambda c: c is not stubborn and raises(c))
    castle(play)
    end, keys = run(play, ordered(full))
    assert end == Failed("refused") and levels(play) == [2, 1, 2, 2]
    assert speakers(keys) == ["1", "2", "2", "3", "4"]


def gate(monkeypatch, *opens):
    """Whether the castle's gate opens, try by try; then as ever."""
    tries, enter = list(opens), OverworldScreen._enter_portal
    monkeypatch.setattr(OverworldScreen, "_enter_portal", lambda s: enter(s) if not tries or tries.pop(0) else None)


def test_the_gate_stays_shut(play, full, monkeypatch):
    gate(monkeypatch, *[False] * 50)
    assert run(play, ordered(full)) == (Failed("shut"), ["up", "e", "e"])


def test_the_tries_at_the_gate_start_again_after_an_arrival(play, full, monkeypatch):
    gate(monkeypatch, False, True, False, True)
    thrown = []

    def throw(n):
        if not thrown and look(play.sm).place == "town" and n > 10:
            thrown.append(n)
            play.sm.pop_screen()

    end, keys = run(play, ordered(full), throw)
    assert thrown and end == Done() and levels(play) == [2, 2, 2, 2] and keys.count("e") == 4


def talks(monkeypatch, *odd):
    """What T does, time by time; None: as ever, and so it goes on."""
    times, ever = list(odd), TownScreen._prompt_talk
    monkeypatch.setattr(TownScreen, "_prompt_talk", lambda s: ((times and times.pop(0)) or ever)(s))


def riddle(screen):
    screen.text_log.prompt("WHAT AM I?", tag="talk:riddle")


def only_the_member(screen):
    screen.text_log.prompt("WHO-", callback=lambda _: None, single_char=True, tag="talk:member")


@pytest.mark.parametrize("odd, why, keys", [
    (riddle, "unexpected: talk:riddle", ["t", "escape"]),
    (lambda screen: None, "no question", ["t"]),
    (only_the_member, "no question", ["t", "1"]),
])
def test_a_command_the_game_does_not_take(play, full, monkeypatch, odd, why, keys):
    """Every time: it ends, and doesn't say that he refused."""
    talks(monkeypatch, *[odd] * 50)
    castle(play, (32, 15))
    assert run(play, ordered(full)) == (Failed(why), keys * 2)


def test_a_command_not_taken_once_and_again(play, full, monkeypatch):
    """One that goes through starts the count again."""
    talks(monkeypatch, riddle, None, riddle, None, lambda screen: None, None)
    castle(play, (32, 15))
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and keys.count("t") == 7


# --- where he is ---------------------------------------------------------------


def test_he_stands_elsewhere(play, full):
    castle(play)
    he(play).x, he(play).y = 34, 18
    end, keys = run(play, ordered(full))
    assert end == Done() and levels(play) == [2, 2, 2, 2]


def test_he_is_nowhere(play, full):
    screen = castle(play)
    screen.game_map.npcs.remove(he(play))
    end, keys = run(play, ordered(full))
    assert end == Failed("not there") and speakers(keys) == []


def test_where_he_was_last_seen(play, full):
    """He is shown once, elsewhere than the order says, and then is gone."""
    castle(play)
    he(play).x, he(play).y = 34, 20
    hands = ordered(full)
    hands.step(play.sm)
    play.screen.game_map.npcs.remove(he(play))
    end, _ = run(play, hands)
    here = look(play.sm)
    assert end == Failed("not there") and abs(here.x - 34) + abs(here.y - 20) == 1


def test_outside_the_castle_it_forgets_where_he_was(play, full):
    """Each visit is as new: he is back in his place."""
    castle(play, (32, 61))
    he(play).x, he(play).y = 32, 58
    hands = ordered(full)
    hands.step(play.sm)
    play.sm.pop_screen()
    end, _ = run(play, hands)
    assert end == Done() and levels(play) == [2, 2, 2, 2]


def test_pushed_away_after_many_askings(play, full):
    """The way back is a new trip: the turns spent talking don't count on it."""
    for m in play.party.members:
        m.character.exp = 499
    screen, pushed = castle(play, (32, 22)), []

    def push(n):
        if not pushed and sum(levels(play)) == 13 and look(play.sm).waiting == "command":
            pushed.append(n)
            play.party.moves += 30
            screen.avatar_x, screen.avatar_y = 32, 21

    end, _ = run(play, ordered(full), push)
    assert pushed and end == Done() and levels(play) == [5, 5, 5, 5]


# --- saved and loaded ----------------------------------------------------------


def test_a_saved_and_loaded_order_goes_on(play, assets, monkeypatch):
    """New hands, and the order from a file, before every command."""
    stubborn = play.party.members[0].character
    raises = Character.meet_lord_british
    monkeypatch.setattr(Character, "meet_lord_british", lambda c: c is not stubborn and raises(c))
    chart = Chart.full(assets)
    hands, saved = ordered(chart), [Order("see_lord_british", "level", SPOT)]

    def load(_):
        nonlocal hands
        if look(play.sm).waiting == "command":
            saved.append(Order.from_dict(json.loads(json.dumps(saved[-1].to_dict()))))
            hands = Hands(chart)
            hands.give(saved[-1])

    class Latest:
        def step(self, sm):
            return hands.step(sm)

    end, keys = run(play, Latest(), load)
    assert end == Failed("refused") and levels(play) == [1, 2, 2, 2]
    assert speakers(keys) == ["1", "1", "2", "3", "4"]


# --- fights --------------------------------------------------------------------


def test_a_fight_is_auto_combats(play, full):
    hands = ordered(full)
    hands.step(play.sm)
    play.enter_combat("orc", monster_count=1)
    for m in play.party.members:
        m.hp = m.max_hp = 150
    keys, fight = [], play.screen
    for _ in range(60 * 120):
        if play.screen is not fight:
            break
        answer = hands.step(play.sm)
        keys += [answer] if answer != Wait() else []
        play.sm.update(1 / 60)
    assert keys == [] and play.screen is not fight and fight.arena.is_victory and not play.sm.auto_combat_enabled
    end, _ = run(play, hands)
    assert end == Done() and all(level > 1 for level in levels(play))


@pytest.mark.parametrize("pressed", [1, 2])
def test_a_fight_in_the_middle_of_a_command(play, full, pressed):
    castle(play, (32, 15))
    hands = ordered(full)
    for _ in range(pressed):
        assert isinstance(hands.step(play.sm), Press)
    play.enter_combat("orc", monster_count=1)
    end, keys = run(play, hands)
    assert end == Done() and keys[0] == "escape" and all(level > 1 for level in levels(play))


@pytest.mark.parametrize("pressed", [1, 2])
def test_an_asking_cut_off_is_no_asking(play, full, pressed):
    """Three times in a row, before he has been spoken to."""
    castle(play, (32, 15))
    hands = ordered(full)
    for _ in range(3):
        while len(keys_of_t := open_question(play)) < pressed:
            hands.step(play.sm)
        assert keys_of_t
        play.enter_combat("orc", monster_count=1)
        fight = play.screen
        for _ in range(60 * 120):
            if play.screen is not fight:
                break
            hands.step(play.sm)
            play.sm.update(1 / 60)
        hands.step(play.sm)  # closes the question
    end, _ = run(play, hands)
    assert end == Done() and all(level > 1 for level in levels(play))


def open_question(play):
    """How many of T's keys have been pressed, as far as the screen shows."""
    return {None: "", "talk:member": "t", "talk:direction": "t1"}[look(play.sm).question]


def after_a_fight(play, hands, *chests):
    """To the job's end, after a fight that dropped chests at these squares."""
    hands.step(play.sm)
    play.enter_combat("orc", monster_count=1, context_map_id=BRITISH)  # it drops none of its own
    play.party.dynamic_objects += [{"tile": "chest", "x": x, "y": y} for x, y in chests]
    return run(play, hands)


def test_a_chest_the_fight_dropped_is_fetched(play, full):
    play.party.x, play.party.y = 45, 21
    end, keys = after_a_fight(play, ordered(full), (44, 21), (43, 20))
    assert end == Done() and play.party.dynamic_objects == []
    assert keys.count("g") == 2 and keys.index("e") > keys.index("g")


@pytest.mark.parametrize("thief, dead, opener", [
    (3, [], "4"), (1, [], "2"),  # a Thief, though another has more dexterity
    (None, [], "4"), (3, [3], "1"), (None, [3, 0], "2"),  # else the highest dexterity; of two, the first
])
def test_who_opens_a_chest(play, full, thief, dead, opener):
    play.party.x, play.party.y = 45, 21
    for i, m in enumerate(play.party.members):
        m.character.profession = Profession.THIEF if i == thief else Profession.FIGHTER
        if i in dead:
            m.character.status, m.hp = Status.DEAD, 0
    end, keys = after_a_fight(play, ordered(full), (44, 21))
    assert end == Done() and keys[keys.index("g") + 1] == opener


@pytest.mark.parametrize("hp, opener", [
    ((150, 150, 150, 30), "3"),  # the Thief is near death: the most dexterous of the others
    ((30, 150, 30, 30), "2"),
    ((30, 30, 30, 30), None),  # everyone is: the chest waits
])
def test_nobody_near_death_opens_a_chest(play, full, hp, opener):
    """Near death is the tree's line, under a quarter of the HP; a trap
    would kill. The chest is not opened, and stays where it fell."""
    play.party.x, play.party.y = 45, 21
    for i, (m, points) in enumerate(zip(play.party.members, hp)):
        m.character.profession = Profession.THIEF if i == 3 else Profession.FIGHTER
        m.character.dexterity = (10, 20, 30, 40)[i]
        m.max_hp, m.hp = 150, points
    hands = Hands(full)
    hands.give(Order("see_lord_british", "level", SPOT, near_death=load().near_death))
    end, keys = after_a_fight(play, hands, (44, 21))
    assert end == Done() and load().near_death == 25
    if opener:
        assert keys[keys.index("g") + 1] == opener and not play.party.dynamic_objects
    else:
        assert "g" not in keys and {"tile": "chest", "x": 44, "y": 21} in play.party.dynamic_objects


def test_not_one_far_off_or_seen_before(play, full):
    play.party.x, play.party.y = 45, 21
    old = {"tile": "chest", "x": 44, "y": 21}
    play.party.dynamic_objects = [old]
    end, keys = after_a_fight(play, ordered(full), (41, 20))
    assert end == Done() and "g" not in keys and old in play.party.dynamic_objects


def test_nor_one_close_by_with_a_long_way_to_it(play, full):
    """Two squares off and twelve steps to walk."""
    play.party.x, play.party.y = 9, 16
    end, keys = after_a_fight(play, ordered(full), (9, 18))
    assert end == Done() and "g" not in keys


@pytest.mark.parametrize("odd", [lambda screen: None, riddle])
def test_a_chest_that_cannot_be_had_is_left(play, full, monkeypatch, odd):
    monkeypatch.setattr(OverworldScreen, "_get_chest", odd)
    play.party.x, play.party.y = 45, 21
    end, keys = after_a_fight(play, ordered(full), (44, 21))
    assert end == Done() and levels(play) == [2, 2, 2, 2] and keys.count("g") == 1


@pytest.mark.parametrize("leave", [False, True])
def test_a_new_order_leaves_the_chest_only_when_told_to(play, full, leave):
    """As an emergency's order does."""
    play.party.x, play.party.y = 45, 21
    hands = ordered(full)
    hands.step(play.sm)
    play.enter_combat("orc", monster_count=1, context_map_id=BRITISH)
    play.party.dynamic_objects.append({"tile": "chest", "x": 43, "y": 20})
    while not hands._dropped:
        hands.step(play.sm)
        play.sm.update(1 / 60)
    hands.give(Order("see_lord_british", "level", SPOT), leave_chests=leave)
    end, keys = run(play, hands)
    assert end == Done() and ("g" in keys) != leave


def test_old_chests_beside_a_fight_it_did_not_see_begin(play, full):
    """Given an order in the middle of a fight, it can't tell what was dropped."""
    play.party.dynamic_objects = [{"tile": "chest", "x": 44, "y": 19}]
    play.enter_combat("orc", monster_count=1, context_map_id=BRITISH)
    end, keys = run(play, ordered(full))
    assert end == Done() and "g" not in keys


def test_nor_chests_of_a_map_it_had_not_seen(play, full):
    """From Sosaria into the castle, and a fight before the first look there."""
    hands = ordered(full)
    hands.step(play.sm)
    screen = castle(play)
    screen.game_map.set_tile(33, 17, play.asset_mgr.tile_defs_by_name["chest"])
    play.enter_combat("orc", monster_count=1)
    end, keys = run(play, hands)
    assert end == Done() and "g" not in keys


def test_the_party_dies(play, full):
    hands = ordered(full)
    hands.step(play.sm)
    play.enter_combat("dragon")
    for m in play.party.members:
        m.hp = 1
    end, keys = run(play, hands)
    assert end == Failed("over") and look(play.sm).over
    assert not play.sm.autoplay_enabled


# --- the game's own clock and screens --------------------------------------------


@pytest.mark.parametrize("was", [False, True])
def test_the_clock_passes_no_turn_while_the_hands_play(play, full, was):
    play.sm.autoplay_enabled = was
    hands = ordered(full)
    hands.step(play.sm)
    moves = play.party.moves
    for _ in range(60 * 20):
        play.sm.update(1 / 60)
    assert play.party.moves == moves
    assert run(play, hands)[0] == Done()
    assert play.sm.autoplay_enabled is was and not play.sm.auto_combat_enabled
    assert hands.step(play.sm) == Done()  # nothing more to do
    assert play.sm.autoplay_enabled is was


@pytest.mark.parametrize("was", [False, True])
@pytest.mark.parametrize("fighting", [False, True])
def test_stopped_midway_it_leaves_the_game_as_it_was(play, full, was, fighting):
    play.sm.autoplay_enabled = was
    hands = ordered(full)
    hands.step(play.sm)
    if fighting:
        play.enter_combat("orc")
        play.screen.auto_combat = was
        hands.step(play.sm)
        assert play.screen.auto_combat
    hands.stop(play.sm)
    assert play.sm.autoplay_enabled is was
    assert not fighting or play.screen.auto_combat is was
    before = play.party.moves
    assert hands.step(play.sm) == Failed("stopped")  # and presses nothing more
    assert play.party.moves == before and play.sm.autoplay_enabled is was
    hands.give(Order("see_lord_british", "level", SPOT))
    assert run(play, hands)[0] == Done()
    hands.stop(play.sm)
    assert hands.step(play.sm) == Done()  # stopping what has ended changes nothing


@pytest.mark.parametrize("keys", [("t",), ("t", "1"), ("z", "1")])
def test_what_is_open_at_the_start_is_closed(play, full, keys):
    for key in keys:
        press(play.sm, key)
    assert look(play.sm).waiting != "command"
    assert run(play, ordered(full))[0] == Done()


@pytest.mark.parametrize("screen", [BookScreen, QuickRefScreen, NotebookScreen])
def test_the_book_is_waited_for(play, full, assets, screen):
    """So are the cards and the notebook."""
    hands = ordered(full)
    hands.step(play.sm)
    play.sm.push_screen(screen(party=play.party, asset_mgr=assets))
    assert [hands.step(play.sm) for _ in range(3)] == [Wait()] * 3
    play.sm.pop_screen()
    assert run(play, hands)[0] == Done()


def test_the_chart_hears_of_each_arrival_once(play, full, assets, monkeypatch):
    came = []
    monkeypatch.setattr(full, "enter", came.append)

    def interrupt(n):
        if n in (1, 20):
            play.sm.push_screen(BookScreen(asset_mgr=assets))
        if n in (4, 23):
            play.sm.pop_screen()
        if n == 30:
            play.enter_combat("orc", monster_count=1)

    assert run(play, ordered(full), interrupt)[0] == Done()
    assert came == [SOSARIA, BRITISH]


def opened_door(play):
    """Beside a door of the castle that has been opened; locked, it is a wall."""
    screen = castle(play, (46, 32))
    screen.game_map.set_tile(45, 32, screen.game_map.get_tile(44, 32))


def test_first_used_inside_a_town_it_knows_the_streets(play, assets):
    """In discovery too: the party has come in, whoever held the keys."""
    castle(play, (32, 60))
    end, _ = run(play, ordered(Chart.blank(assets)))
    assert end == Done() and levels(play) == [2, 2, 2, 2]


def test_after_a_stop_an_opened_door_may_be_locked_again(play, assets):
    """The hands can't know what happened meanwhile, such as another visit."""
    chart = Chart.full(assets)
    locked = chart.tile(BRITISH, 45, 32)
    opened_door(play)
    hands = ordered(chart)
    hands.step(play.sm)
    assert chart.tile(BRITISH, 45, 32) != locked
    hands.stop(play.sm)
    play.sm.pop_screen()
    castle(play, (32, 60))
    hands.give(Order("see_lord_british", "level", SPOT))
    hands.step(play.sm)
    assert chart.tile(BRITISH, 45, 32) == locked


# --- interruptions -------------------------------------------------------------


def trouble(play, chart, dice, kinds, thrown):
    """Something of these ``kinds`` thrown in before one look in fifteen: a
    fight, somebody moved, the party pushed, a keeper moved off, gold lost.
    What was is added to the list ``thrown``."""

    def near(reach):
        sight = look(play.sm)
        squares = [
            (sight.x + dx, sight.y + dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)
        ]
        taken = {(sight.x, sight.y), *((f.x, f.y) for f in sight.figures)}  # one to a square
        free = [at for at in squares if at not in taken and chart.open_to(
            sight.map_id, *at, play.party.transport) and not chart.takes_away(sight.map_id, *at)]
        return dice.choice(free) if free else near(reach + 1)

    def interrupt(_):
        if play.party.is_party_dead() or look(play.sm).place not in ("surface", "town") or dice.random() > 1 / 15:
            return
        what, town = dice.choice(kinds), look(play.sm).place == "town"
        people = play.screen.game_map.npcs
        if what == "fight":
            play.enter_combat(dice.choice(["orc", "skeleton", "thief"]))
        elif what == "push" and town:
            play.screen.avatar_x, play.screen.avatar_y = near(3)
        elif what == "push":
            play.party.x, play.party.y = near(3)
        elif what == "person" and town:
            # Lord British twice as often as the others.
            person = dice.choice([*people, *(n for n in people if n.tile_name == "lord_british")])
            person.x, person.y = near(1)
        elif what == "keeper" and (keepers := [n for n in people if n.vendor]):
            keeper = dice.choice(keepers)
            keeper.x, keeper.y = near(5)
        elif what == "gold":
            member = dice.choice(play.party.members)
            member.gold = dice.randrange(member.gold + 1)
        else:  # nobody here to move
            return
        thrown.append(what)

    return interrupt


def interrupted(assets, seed):
    """One game with a fight, somebody moved, or the party pushed, now and then."""
    play, chart = new_game(assets, seed), Chart.full(assets)
    dice = random.Random(seed)
    end, keys = run(play, ordered(chart), trouble(play, chart, dice, ["fight", "person", "push"], []))
    return end, keys, levels(play)


def test_whatever_happens_it_ends(assets):
    """In a death or a failure now and then, but mostly with them raised."""
    done = 0
    for seed in range(50):
        print("seed", seed)  # shown when one fails
        end, _, after = interrupted(assets, seed)
        if end == Done():
            done += 1
            assert max(after) > 1, seed
        else:  # he never refuses here, and the gate is open
            assert end.why in ("over", "no way", "in the way", "no headway", "not there"), seed
    assert done >= 35


def test_the_same_game_gives_the_same_keys(assets):
    assert interrupted(assets, 3) == interrupted(assets, 3)
