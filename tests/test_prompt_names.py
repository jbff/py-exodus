"""Every question the game asks has a name, and every screen can say what it
is waiting for (BaseScreen.waiting).

A name is "<command>:<question>" (``talk:member``, ``cast:letter``). It is a
reading aid for a key-pressing layer: no rule, message or roll depends on it.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path
from unittest.mock import MagicMock

import pygame
import pytest

from py_exodus.constants import Profession, Race
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.base import BaseScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.final import FinalScreen
from py_exodus.screens.start import StartScreen
from py_exodus.world.map import DungeonMap, DungeonTile

from tests.test_game_loop import sample_party  # noqa: F401  (fixture)

PACKAGE = Path(__file__).resolve().parent.parent / "py_exodus"
NAME = re.compile(r"^[a-z]+:[a-z_]+$")


@pytest.fixture(scope="module", autouse=True)
def pygame_setup():
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield


# --- the names, read from the source -----------------------------------------


def _prompt_calls():
    """(file, outermost function, call) for every ``<x>.prompt(...)`` call."""
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name == "text_log.py":
            continue  # the definition
        tree = ast.parse(path.read_text())
        for top in ast.walk(tree):
            if not isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for call in ast.walk(top):
                if (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "prompt"
                ):
                    yield path, top, call


def _tag(call: ast.Call):
    for kw in call.keywords:
        if kw.arg == "tag":
            return kw.value
    return None


def test_every_prompt_is_named():
    unnamed = [
        f"{path.relative_to(PACKAGE.parent)}:{call.lineno}"
        for path, _fn, call in _prompt_calls()
        if _tag(call) is None
    ]
    assert not unnamed, f"prompts without a tag: {unnamed}"


def test_names_read_command_colon_question():
    bad = []
    for path, _fn, call in _prompt_calls():
        tag = _tag(call)
        if isinstance(tag, ast.Constant) and not NAME.match(str(tag.value)):
            bad.append(f"{path.name}:{call.lineno} {tag.value!r}")
    assert not bad, bad


def test_no_two_questions_of_one_command_share_a_name():
    """Inside one function, a name stands for one question (one set of
    words): asking the same words again is the same question."""
    seen: dict[tuple, set[str]] = {}
    for path, fn, call in _prompt_calls():
        tag = _tag(call)
        if not isinstance(tag, ast.Constant) or not call.args:
            continue
        key = (path, fn.name, fn.lineno, tag.value)
        seen.setdefault(key, set()).add(ast.dump(call.args[0]))
    clashes = [(k[0].name, k[1], k[3]) for k, words in seen.items() if len(words) > 1]
    assert not clashes, clashes


# --- the names, seen on a real screen ----------------------------------------


def _dungeon() -> DungeonScreen:
    dmap = DungeonMap(id=99, name="T", width=16, height=16, levels=8)
    dmap.tiles = [
        [
            [DungeonTile.WALL if x in (0, 15) or y in (0, 15) else DungeonTile.NOTHING
             for x in range(16)]
            for y in range(16)
        ]
        for _z in range(8)
    ]
    party = Party(food=200, gold=100)
    for name in ("Hero", "Mage"):
        party.add_member(Character(name, "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100))
    scr = DungeonScreen(party=party, dungeon_map=dmap, map_id=99, asset_mgr=None,
                        audio=MagicMock(), start_x=5, start_y=5)
    scr.state.random_encounters_enabled = False
    scr.state.torchtime = 200
    return scr


def _press(screen, ch: str) -> None:
    screen.handle_event(
        pygame.event.Event(pygame.KEYDOWN, key=pygame.key.key_code(ch.lower()), unicode=ch)
    )


def test_modify_order_asks_two_members_with_two_names():
    scr = _dungeon()
    _press(scr, "m")
    first = scr.text_log.prompt_tag
    _press(scr, "1")
    second = scr.text_log.prompt_tag
    assert first == "order:first" and second == "order:second"


def test_a_shared_helper_takes_its_command_name_from_its_caller():
    scr = _dungeon()
    _press(scr, "p")  # Peer asks whose gem through the shared helper
    assert scr.text_log.prompt_tag == "peer:member"


# --- waiting ------------------------------------------------------------------


def test_waiting_command_and_question():
    scr = _dungeon()
    assert scr.waiting == "command"
    _press(scr, "z")
    assert scr.text_log.is_waiting_for_input
    assert scr.waiting == "question"


def test_waiting_view_for_ztats_gem_and_picture():
    scr = _dungeon()
    scr.stats_panel.inspect_index = 0
    assert scr.waiting == "view"
    scr.stats_panel.inspect_index = None
    scr.gem_view_active = True
    assert scr.waiting == "view"
    scr.gem_view_active = False
    scr._picture = "timelord"
    assert scr.waiting == "view"


def test_waiting_playing_in_a_fight_and_at_the_cannon():
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.screens.overworld import OverworldScreen

    combat = CombatScreen.__new__(CombatScreen)
    BaseScreen.__init__(combat)
    combat.text_log = MagicMock(is_waiting_for_input=False)
    combat.stats_panel = MagicMock(inspect_index=None)
    combat.arena = MagicMock(is_finished=False)
    combat._anim_stage = "blow"
    assert combat.waiting == "playing"
    combat._anim_stage = None
    assert combat.waiting == "command"
    combat.arena = MagicMock(is_finished=True, is_victory=True)
    assert combat.waiting == "playing"  # a won fight closing

    ow = OverworldScreen.__new__(OverworldScreen)
    BaseScreen.__init__(ow)
    ow.text_log = MagicMock(is_waiting_for_input=False)
    ow.stats_panel = MagicMock(inspect_index=None)
    ow.gem_view_active = False
    ow.shrine_member = None
    ow._cannon_timeline = object()
    assert ow.waiting == "playing"


def test_waiting_closed_when_finished_or_no_longer_current():
    scr = _dungeon()
    scr.manager = MagicMock(current_screen=object())
    assert scr.waiting == "closed"
    scr.manager = MagicMock(current_screen=scr)
    assert scr.waiting == "command"
    scr.exit_screen()
    assert scr.waiting == "closed"


def test_every_screen_has_a_text_log_even_when_it_has_none():
    assert BaseScreen.text_log is None
    assert StartScreen(asset_mgr=None).text_log is None
    assert StartScreen(asset_mgr=None).waiting == "command"


def test_final_screen_phases():
    scr = FinalScreen(party=Party())
    assert scr.waiting == "closed"  # no card has gone in
    for phase, answer in (
        ("card", "playing"), ("flash", "playing"), ("fade_in", "playing"),
        ("fade_out", "playing"), ("page", "view"), ("epilogue", "view"),
        ("done", "closed"),
    ):
        scr.phase = phase
        assert scr.waiting == answer, phase


def test_roster_screen_asks_and_waits():
    from py_exodus.screens.roster_screen import RosterScreen

    scr = RosterScreen(party=Party(), asset_mgr=None)
    assert scr.waiting == "command"
    scr.text_log.prompt("Sex:", callback=lambda s: None, tag="create:sex")
    assert scr.waiting == "question"


# --- a lost fight, and the Book ----------------------------------------------


def test_a_lost_fight_reads_view_and_return_takes_it_out(asset_mgr, sample_party):
    from py_exodus.screens.start import StartScreen
    from tests.test_combat_autoexit import _fight

    sm, ow, combat = _fight(asset_mgr, sample_party)
    assert combat.waiting == "command"
    combat.party.kill_all()
    combat.arena._evaluate_party_status()
    assert combat.arena.is_defeat and not combat.arena.is_victory
    assert combat.waiting == "view"
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(sm.current_screen, StartScreen)
    assert combat.waiting == "closed"


def test_a_screen_under_the_book_reads_closed(asset_mgr, sample_party):
    from py_exodus.screens.book import BookScreen
    from tests.test_combat_autoexit import _fight

    sm, ow, combat = _fight(asset_mgr, sample_party)
    sm.push_screen(BookScreen(asset_mgr=asset_mgr))
    assert combat.waiting == "closed"
