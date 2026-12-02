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
    "ready list": [
        "Ready for # - 1",
        "A-HANDS  B-DAGGER(2)  C-MACE(1)  D-SLING(1)  E-AXE*  F-BOW(1)  G-SWORD(1)  "
        "H-2-H-SWD(1)  I-+2 AXE(1)  J-+2 BOW(1)  K-+2 SWD(1)  L-GLOVES(1)  "
        "M-+4 AXE(1)  N-+4 BOW(1)  O-+4 SWD(1)  P-EXOTIC(1)",
        "WEAPON- I",
        "+2 AXE READY",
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
