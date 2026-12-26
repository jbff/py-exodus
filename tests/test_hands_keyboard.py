"""The keyboard (py_exodus/hands/keyboard.py): the only place a key is sent."""
import ast
import random
from pathlib import Path

import pygame
import pytest

import py_exodus
from py_exodus.hands.keyboard import press
from py_exodus.screens.town import TownScreen
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party

HANDS = sorted((Path(py_exodus.__file__).parent / "hands").glob("**/*.py"))
QUEST_ALLOWED = {"py_exodus.quest.view.Spot", "py_exodus.quest.book.Spot", "py_exodus.quest.book.Book"}


@pytest.fixture
def play():
    random.seed(1)
    session = PlaySession().start(party=_build_test_party())
    session.screen.creatures.clear()
    return session


@pytest.mark.parametrize(
    "key", ["q", "v", "Q", "V", "tab", *(f"f{n}" for n in range(1, 16)), "", "shift", "tt", None]
)
def test_a_key_the_hands_never_press(play, key):
    moves = play.party.moves
    with pytest.raises(ValueError):
        press(play.sm, key)
    assert play.party.moves == moves and len(play.sm.screen_stack) == 1


def test_an_arrow_walks(play):
    play.screen.random_encounters_enabled = False
    press(play.sm, "down")
    assert (play.party.x, play.party.y) == (45, 20)


def test_a_command_and_its_questions(play):
    play.sm.push_screen(TownScreen(party=play.party, map_id=5, asset_mgr=play.asset_mgr))
    log = play.screen.text_log
    press(play.sm, "t")
    assert log.prompt_tag == "talk:member"
    press(play.sm, "3")
    assert log.prompt_tag == "talk:direction"
    press(play.sm, "up")
    assert not log.is_waiting_for_input


def test_a_word_and_return(play):
    log = play.screen.text_log
    press(play.sm, "o")
    for key in "dix":
        press(play.sm, key)
    press(play.sm, "backspace")
    press(play.sm, "g")
    assert log.input_buffer == "dig"
    press(play.sm, "return")
    assert log.prompt_tag == "dig:member"
    press(play.sm, "escape")
    assert not log.is_waiting_for_input


def test_v_is_typed_in_a_word_only(play):
    press(play.sm, "y")
    press(play.sm, "1")
    press(play.sm, "v")
    assert play.screen.text_log.input_buffer == "v"
    press(play.sm, "escape")
    with pytest.raises(ValueError):
        press(play.sm, "v")


def test_the_event_has_the_key_and_the_character(play, monkeypatch):
    sent = []
    monkeypatch.setattr(play.sm, "handle_event", sent.append)
    for key in ("3", "t", "space", "return", "left"):
        press(play.sm, key)
    assert [(e.type, e.key, e.unicode) for e in sent] == [
        (pygame.KEYDOWN, pygame.K_3, "3"),
        (pygame.KEYDOWN, pygame.K_t, "t"),
        (pygame.KEYDOWN, pygame.K_SPACE, " "),
        (pygame.KEYDOWN, pygame.K_RETURN, "\r"),
        (pygame.KEYDOWN, pygame.K_LEFT, ""),
    ]


# --- the package's rules -------------------------------------------------------


def _barred(source):
    """Every import of the old autoplay, and of the quest package but Spot and Book."""
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parents = "py_exodus.hands".split(".")[: 3 - node.level]
                base = ".".join([*parents, *([base] if base else [])])
            names += [f"{base}.{a.name}" for a in node.names]
    return [
        n for n in names
        if (n + ".").startswith(("py_exodus.autoplay.", "py_exodus.quest.")) and n not in QUEST_ALLOWED
    ]


@pytest.mark.parametrize("path", HANDS, ids=lambda p: p.name)
def test_the_hands_import_neither_the_planner_nor_the_old_autoplay(path):
    assert _barred(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("line, barred", [
    ("import py_exodus.autoplay.nav", True),
    ("from py_exodus import autoplay", True),
    ("from ..autoplay import nav", True),
    ("from .. import quest", True),
    ("from py_exodus.quest.planner import Planner", True),
    ("from py_exodus.quest.view import Spot", False),
    ("from py_exodus.quest.book import Book", False),
    ("from . import eyes", False),
])
def test_the_check_sees_every_form_of_import(line, barred):
    assert bool(_barred(line)) is barred


def test_only_the_keyboard_sends_a_key():
    assert HANDS
    senders = [p.name for p in HANDS if any(
        isinstance(n, ast.Attribute) and n.attr in ("handle_event", "KEYDOWN", "submit_input", "handle_char")
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
    )]
    assert senders == ["keyboard.py"]
