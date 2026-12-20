"""The message panel under the map (user ruling 2026-12-02): tall enough
that the longest messages read together show without scrolling, the C64
words wrapped to the panel's pixel width."""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from py_exodus.constants import BASE_HEIGHT, BASE_WIDTH, SCALE
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.ui.text_log import TextLog, get_hud_font

pygame.init()

#: The panel under the 528px map in the 960x720 window.
PANEL = pygame.Rect(0, 528, 528, BASE_HEIGHT * SCALE - 528)

#: Messages meant to be read together, as the game prints them.
LONGEST = {
    "whirlpool": list(OverworldScreen.ENGULF_LINES),
    "time lord": [
        "YOU SEE A VISION OF THE TIME LORD. HE TELLS YOU THE ONE "
        "WAY IS LOVE, SOL, MOONS & DEATH, ALL ELSE FAILS."
    ],
}


def test_the_window_is_960_by_720():
    assert (BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE) == (960, 720)


@pytest.mark.parametrize("name", sorted(LONGEST))
def test_the_longest_messages_fit_the_panel(name):
    log = TextLog(wrap_width=64)
    for msg in LONGEST[name]:
        log.add_message(msg)
    surf = pygame.Surface((960, 720))
    log.render(surf, rect=PANEL)
    assert len(log.history) <= log.visible_rows, (name, log.history)
    assert log.visible_line_texts() == log.history


def test_the_panel_has_eight_rows_with_a_prompt_row_free():
    log = TextLog(wrap_width=64)
    log.render(pygame.Surface((960, 720)), rect=PANEL)
    assert log.visible_rows == TextLog.TALL_ROWS == 8


def test_capitals_wrap_to_the_panel_width():
    """The whirlpool line was cut off by the old 64-character wrap."""
    log = TextLog(wrap_width=64)
    log.add_message(OverworldScreen.ENGULF_LINES[0])
    font = get_hud_font(size=TextLog.WRAP_FONT_SIZE)
    assert len(log.history) == 2
    assert all(font.size(line)[0] <= TextLog.WRAP_PX for line in log.history)


def test_the_short_window_keeps_three_rows():
    log = TextLog(wrap_width=64)
    log.render(pygame.Surface((960, 600)), rect=pygame.Rect(0, 528, 528, 72))
    assert log.visible_rows == 3


@pytest.mark.parametrize("prompt", ["Unlock- WHOSE KEY-", "Cast by whom?-", "Join gold to-"])
def test_arrow_keys_do_not_answer_member_prompts(prompt):
    """Review 2026-12-02: "Unlock- WHOSE KEY-" asks for a member, so an
    arrow must not send NORTH as the answer."""
    log = TextLog(wrap_width=64)
    got: list[str] = []
    log.prompt(prompt, got.append)
    log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    assert got == [] and log.is_waiting_for_input


@pytest.mark.parametrize("prompt", ["DIRECT-", "DIR-", "DAGGER ATTACK DIR-", "Attack-", "Look-"])
def test_arrow_keys_answer_the_c64_direction_prompts(prompt):
    log = TextLog(wrap_width=64)
    got: list[str] = []
    log.prompt(prompt, got.append)
    log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    assert got == ["NORTH"]


def _all_weapons_member():
    from types import SimpleNamespace

    from py_exodus.constants import WeaponType

    weapons = {wt: 1 for wt in WeaponType if wt != WeaponType.NONE}
    return SimpleNamespace(weapons=weapons, weapon=WeaponType.AXE)


def test_a_ready_list_is_one_weapon_to_a_row_a_page_at_a_time():
    """User 2026-12-19: a list reads down the panel, never across it."""
    from py_exodus.screens.member_prompts import owned_weapon_rows

    rows = owned_weapon_rows(_all_weapons_member())
    assert rows[:2] == ["A-HANDS", "B-DAGGER(1)"] and len(rows) == 16
    log = TextLog(wrap_width=64)
    log.render(pygame.Surface((960, 720)), rect=PANEL)
    opened = []
    log.add_paged(rows, lambda: (opened.append(1), log.prompt("WEAPON-", single_char=True)), answers=True)
    # The first page fills the panel above the waiting row and waits.
    assert log.history == rows[:log.page_rows()] and log.prompt_tag == log.PAGE_TAG
    assert log.visible_line_texts(log.visible_rows - 1) == log.history
    log.handle_char(" ")
    assert log.history == rows[:2 * log.page_rows()] and not opened
    while log.prompt_tag == log.PAGE_TAG:
        log.handle_char(" ")
    assert log.history == rows and log.current_prompt == "WEAPON-"


def test_a_letter_at_a_page_break_answers_the_prompt():
    from py_exodus.screens.member_prompts import owned_weapon_rows

    rows = owned_weapon_rows(_all_weapons_member())
    log = TextLog(wrap_width=64)
    got = []
    log.add_paged(rows, lambda: log.prompt("WEAPON-", callback=got.append, single_char=True), answers=True)
    log.handle_char("C")
    assert got == ["C"] and not log.is_waiting_for_input
    assert log.history == rows[:log.page_rows()] + ["WEAPON- C"]


def test_a_short_list_does_not_wait():
    log = TextLog(wrap_width=64)
    done = []
    log.add_paged(["A-HANDS", "B-DAGGER(1)"], lambda: done.append(1))
    assert done == [1] and log.history == ["A-HANDS", "B-DAGGER(1)"] and not log.is_waiting_for_input
