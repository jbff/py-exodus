"""The victory page and the epilogue wait for a key or a click, not the wheel."""
import pygame

from py_exodus.entities.party import Party
from py_exodus.screens.final import FinalScreen
from py_exodus.state_machine import StateMachine


def _at(phase):
    sm = StateMachine()
    scr = FinalScreen(party=Party(), manager=sm)
    sm.set_screen(scr)
    scr.phase = phase
    return scr


def test_the_wheel_leaves_the_victory_page_and_the_epilogue_up(pygame_setup):
    for phase in ("page", "epilogue"):
        for button in (4, 5):
            scr = _at(phase)
            scr.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=(0, 0)))
            assert scr.phase == phase


def test_a_click_still_turns_the_victory_page(pygame_setup):
    scr = _at("page")
    scr.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))
    assert scr.phase == "fade_in"


def test_a_screenshot_the_notebook_or_a_modifier_leaves_them_up(pygame_setup):
    for phase in ("page", "epilogue"):
        for key in (pygame.K_PRINTSCREEN, pygame.K_F5, pygame.K_LSHIFT):
            scr = _at(phase)
            scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
            assert scr.phase == phase
