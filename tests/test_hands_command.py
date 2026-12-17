"""One command (py_exodus/hands/command.py): its key and the answers to its
questions, in the real game."""
import random

import pytest

from py_exodus.constants import Profession, Transport
from py_exodus.hands.answers import Done, Failed, Press, Wait
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import look
from py_exodus.hands.keyboard import press
from py_exodus.screens.book import BookScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.town import TownScreen
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party

BRITISH, MOON, YEW = 1, 5, 4
TALK = {"talk:member": "2", "talk:direction": "up"}
INTERRUPTED = Failed("interrupted")


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    session.screen.random_encounters_enabled = False
    return session


def town(play, map_id=MOON, at=(30, 40)):
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=at[0], start_y=at[1])
    )
    return play.screen


def beside_someone(play):
    """In a town, with one person there: just north of the party."""
    screen = town(play)
    person = next(n for n in screen.game_map.npcs if not n.vendor)
    person.x, person.y, person.movement = 30, 39, "FIXED"
    person.conversation = "HAIL, SECOND!"
    screen.game_map.npcs = [person]
    return screen


def one(play, command):
    """One look, and at most one key."""
    answer = command.step(look(play.sm))
    if isinstance(answer, Press):
        press(play.sm, answer.key)
    elif isinstance(answer, Wait):
        play.sm.update(1 / 60)
    return answer


def run(play, command, limit=2000):
    """To its end: the end and the keys."""
    keys = []
    for _ in range(limit):
        answer = one(play, command)
        if isinstance(answer, (Done, Failed)):
            assert one(play, command) == answer  # asked again, the same end
            return answer, keys
        if isinstance(answer, Press):
            keys.append(answer.key)
    raise AssertionError(f"no end: {keys[-12:]}")


def said(screen):
    return "\n".join(screen.text_log.history)


# --- the key and the answers ---------------------------------------------------


def test_speaking_to_the_person_there(play):
    screen = beside_someone(play)
    moves = play.party.moves
    assert run(play, Command("t", TALK)) == (Done(), ["t", "2", "up"])
    assert "HAIL, SECOND!" in said(screen)
    assert play.party.moves == moves + 1


def test_a_command_that_asks_nothing(play):
    moves = play.party.moves
    assert run(play, Command("x", {})) == (Done(), ["x"])
    assert play.party.moves == moves + 1


def test_the_caller_keeps_its_answers(play):
    beside_someone(play)
    answers = dict(TALK)
    run(play, Command("t", answers))
    assert answers == TALK


@pytest.mark.parametrize("place", ["surface", "town", "dungeon"])
def test_the_game_acts_on_a_command_before_the_next_look(play, place):
    """So "command" right after the key means that the command is over."""
    for key in "abcdefghijklmnoprstuwxyz":
        if place == "town":
            town(play)
        elif place == "dungeon":
            play.sm.push_screen(DungeonScreen(party=play.party, map_id=14, asset_mgr=play.asset_mgr))
        screen = play.screen
        assert look(play.sm).waiting == "command"
        before = play.party.moves, len(screen.text_log.history)
        press(play.sm, key)
        sight = look(play.sm)
        acted = (play.party.moves, len(screen.text_log.history)) != before
        assert acted or sight.waiting != "command" or sight.place != place, key
        while look(play.sm).waiting in ("question", "view"):
            press(play.sm, "escape")
        while len(play.sm.screen_stack) > 1:
            play.sm.pop_screen()


# --- questions it has no answer for --------------------------------------------


def test_an_unknown_question_is_closed(play):
    screen = beside_someone(play)
    moves = play.party.moves
    end, keys = run(play, Command("t", {"talk:member": "2"}))
    assert (end, keys) == (Failed("unexpected: talk:direction"), ["t", "2", "escape"])
    assert not screen.text_log.is_waiting_for_input and play.party.moves == moves + 1


def test_a_question_open_before_the_key_is_not_this_commands(play):
    beside_someone(play)
    press(play.sm, "t")
    assert run(play, Command("t", TALK)) == (Failed("unexpected: talk:member"), ["escape"])


def test_a_question_asked_again_has_had_its_answer(play):
    play.party.members[0].profession = Profession.WIZARD
    play.party.members[0].mp = 50
    press(play.sm, "c")
    member = look(play.sm).question
    press(play.sm, "1")
    letter = look(play.sm).question
    press(play.sm, "z")  # no such spell
    assert look(play.sm).question == letter
    press(play.sm, "escape")
    end, keys = run(play, Command("c", {member: "1", letter: "z"}))
    assert (end, keys) == (Failed(f"unexpected: {letter}"), ["c", "1", "z", "escape"])


def test_it_has_not_failed_while_a_question_is_open(play):
    log = play.screen.text_log
    command = Command("t", {})
    one(play, command)
    log.prompt("SURE?", tag="first:sure", on_cancel=lambda: log.prompt("REALLY?", tag="second:sure"))
    assert run(play, command) == (Failed("unexpected: first:sure"), ["escape", "escape"])
    assert look(play.sm).waiting == "command"


# --- a change of place ---------------------------------------------------------


@pytest.mark.parametrize("pressed", [0, 1, 2, 3])
def test_no_key_reaches_a_fight(play, monkeypatch, pressed):
    beside_someone(play)
    command = Command("t", TALK)
    for _ in range(pressed):
        assert isinstance(one(play, command), Press)
    play.enter_combat()
    got = []
    monkeypatch.setattr(play.screen, "handle_event", got.append)
    assert run(play, command) == (INTERRUPTED, [])
    play.sm.pop_screen()
    assert run(play, command) == (INTERRUPTED, [])  # nor does it go on after the fight
    assert got == []


def test_nor_after_an_unknown_question(play):
    command = Command("t", {})
    one(play, command)
    assert one(play, command) == Press("escape")
    play.enter_combat()
    assert run(play, command) == (INTERRUPTED, [])


def test_another_map_or_screen(play, assets):
    for change in (lambda: town(play, YEW), lambda: play.sm.push_screen(BookScreen(asset_mgr=assets))):
        beside_someone(play)
        command = Command("t", TALK)
        one(play, command)
        change()
        assert run(play, command) == (INTERRUPTED, [])
        assert run(play, Command("t", TALK))[1] == (["t", "2", "up"] if look(play.sm).place == "town" else [])


def test_entering_a_castle_is_a_change_of_place(play):
    """The key is pressed once, and the picture tells that it worked."""
    play.party.x, play.party.y = 45, 18
    assert run(play, Command("e", {})) == (INTERRUPTED, ["e"])
    assert (look(play.sm).place, look(play.sm).map_id) == ("town", BRITISH)


# --- views and shots -----------------------------------------------------------


def test_a_view_is_closed_after_the_command(play):
    moves = play.party.moves
    assert run(play, Command("z", {"ztats:member": "1"})) == (Done(), ["z", "1", "return"])
    assert look(play.sm).waiting == "command" and play.party.moves == moves + 1


def test_a_view_is_closed_before_the_command(play):
    beside_someone(play)
    press(play.sm, "z")
    press(play.sm, "1")
    assert look(play.sm).waiting == "view"
    assert run(play, Command("t", TALK)) == (Done(), ["return", "t", "2", "up"])


def test_a_shot_is_waited_for(play):
    play.party.transport = Transport.SHIP
    fire = {"fire:direction": "left"}
    command = Command("f", fire)
    assert [one(play, command) for _ in range(3)] == [Press("f"), Press("left"), Wait()]
    assert look(play.sm).waiting == "playing"
    # Another before it is over: it waits, then fires.
    assert command.step(look(play.sm)) == Wait()
    again = Command("f", fire)
    assert one(play, again) == Wait()
    assert run(play, again) == (Done(), ["f", "left"])
    assert look(play.sm).waiting == "command"


def test_the_wait_before_the_key_ends_if_the_place_changes(play):
    play.party.transport = Transport.SHIP
    press(play.sm, "f")
    press(play.sm, "left")
    command = Command("x", {})
    assert one(play, command) == Wait()
    town(play)
    assert run(play, command) == (INTERRUPTED, [])
