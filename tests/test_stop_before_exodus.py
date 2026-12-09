"""--stop-before-exodus (user 2026-12-02): autoplay hands the party over at
Castle of Death's gate, once, so the player sees the final fight and ending."""
from __future__ import annotations

from types import SimpleNamespace

import pygame

from py_exodus.__main__ import parse_args
from py_exodus.autoplay.controller import AutoPlayController


class _Log:
    def __init__(self):
        self.lines = []

    def add_message(self, msg):
        self.lines.append(msg)


def _gate(ctrl):
    party = SimpleNamespace(x=0, y=0, members=[])
    screen = SimpleNamespace(party=party, text_log=_Log())
    sm = SimpleNamespace(autoplay_enabled=True)
    ctrl._ready_for_exodus = lambda _sm, _p: None  # healed and full
    emitted = []
    ctrl._emit_key = lambda _sm, key, guarded=True: emitted.append(key) or key
    _dest, enter = ctrl._portal_dest(sm, screen, [(1, 1)], "exodus")
    return sm, screen, enter, emitted


def test_flag_parses():
    assert parse_args(["--stop-before-exodus"]).stop_before_exodus == "on"
    assert parse_args([]).stop_before_exodus is None  # the saved setting decides


def test_stops_at_the_gate_once():
    ctrl = AutoPlayController(enabled=True)
    ctrl.stop_before_exodus = True
    sm, screen, enter, emitted = _gate(ctrl)
    assert enter() is None
    assert not ctrl.enabled and sm.autoplay_enabled is False
    assert emitted == []
    assert any("Castle of Death" in ln for ln in screen.text_log.lines)
    ctrl.enabled = True  # F9
    assert enter() == pygame.K_e
    assert emitted == [pygame.K_e]


def test_without_the_flag_it_goes_in():
    ctrl = AutoPlayController(enabled=True)
    _sm, _screen, enter, emitted = _gate(ctrl)
    assert enter() == pygame.K_e and ctrl.enabled
