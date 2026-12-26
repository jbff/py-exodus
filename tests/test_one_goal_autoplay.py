"""F8, one goal (user 2026-12-02): autoplay just until the next main goal,
so a player can skip a boring stretch. It stops at the first safe point
after the panel's goal changes, never mid-fight or at a prompt; F8 again
turns it off, F9 carries on as Full Autoplay; --stop-before-exodus wins
at the Castle of Death's gate."""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay import controller as ctl
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import evaluate_goal
from py_exodus.autoplay.subgoal import Subgoal
from tests.test_combat_autoexit import _fight
from tests.test_game_loop import sample_party  # noqa: F401  (fixture)

STOP = "Autoplay stops."


def _stopped(lines) -> bool:
    """One line: the stop, naming the next goal when there is one."""
    return len(lines) == 1 and lines[0].startswith(STOP)


class _Log:
    def __init__(self):
        self.lines = []
        self.is_waiting_for_input = False

    def add_message(self, msg):
        self.lines.append(msg)


class OverworldScreen:  # the name is what counts (a map screen)
    def __init__(self, x=0, y=0):
        self.party = SimpleNamespace(x=x, y=y, members=[object()], map_id=0)
        self.map_id = 0
        self.text_log = _Log()
        self.cannon_fx_playing = False


class CombatScreen:
    def __init__(self, ret):
        self.party = ret.party
        self.return_screen = ret
        self.text_log = _Log()


class _SM:
    def __init__(self, screen):
        self.current_screen = screen
        self.autoplay_enabled = False


@pytest.fixture
def goals(monkeypatch):
    """The panel's goal, set by the test."""
    box = {"goal": "grind_and_level"}
    monkeypatch.setattr(ctl, "panel_goal", lambda screen, **_k: box["goal"])
    return box


def _ctrl(**attrs):
    c = AutoPlayController()
    c.steps = 0

    def step(_sm):
        c.steps += 1

    c.step = step
    for k, v in attrs.items():
        setattr(c, k, v)
    return c


def _tick(ctrl, sm, n=1):
    for _ in range(n):
        ctrl.update(ctrl.step_interval, sm)


def test_the_goal_changing_stops_autoplay(goals):
    sm = _SM(OverworldScreen())
    ctrl = _ctrl()
    assert ctrl.one_goal_key(sm) is True
    assert ctrl.enabled and ctrl.one_goal_mode and ctrl.one_goal == "grind_and_level"
    assert sm.autoplay_enabled and sm.autoplay_one_goal
    _tick(ctrl, sm, 3)
    assert ctrl.steps == 3 and ctrl.enabled
    goals["goal"] = "get_mark_kings"
    _tick(ctrl, sm)
    assert ctrl.steps == 3  # no step after the goal is done
    assert not ctrl.enabled and not ctrl.one_goal_mode
    assert sm.autoplay_enabled is False
    assert _stopped(sm.current_screen.text_log.lines)
    _tick(ctrl, sm)
    assert sm.autoplay_one_goal is False and _stopped(sm.current_screen.text_log.lines)


def test_no_stop_mid_fight_or_at_a_prompt(goals):
    ow = OverworldScreen()
    sm = _SM(ow)
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    sm.current_screen = CombatScreen(ow)
    goals["goal"] = "buy_food"
    _tick(ctrl, sm, 5)
    assert ctrl.enabled and ctrl.steps == 5  # the fight plays on
    sm.current_screen = ow
    ow.text_log.is_waiting_for_input = True  # a prompt waits
    _tick(ctrl, sm)
    assert ctrl.enabled and ctrl.steps == 6
    ow.text_log.is_waiting_for_input = False
    ow.cannon_fx_playing = True  # a shot plays back
    _tick(ctrl, sm)
    assert ctrl.enabled and ctrl.steps == 7
    ow.cannon_fx_playing = False
    ctrl._key_queue.append(pygame.K_a)  # a command half typed
    _tick(ctrl, sm)
    assert ctrl.enabled and ctrl.steps == 8
    ctrl._key_queue.clear()
    _tick(ctrl, sm)  # the first safe point
    assert not ctrl.enabled and ctrl.steps == 8
    assert _stopped(ow.text_log.lines)
    assert ow.text_log.lines[0] == "Autoplay stops. Next: Buy Food."  # names what comes next


def test_f8_again_turns_autoplay_off(goals):
    sm = _SM(OverworldScreen())
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    assert ctrl.one_goal_key(sm) is False
    assert not ctrl.enabled and not ctrl.one_goal_mode and ctrl.one_goal is None
    assert sm.current_screen.text_log.lines == []  # no stop message: the player's key


def test_f9_in_one_goal_mode_goes_on_as_full_autoplay(goals):
    sm = _SM(OverworldScreen())
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    assert ctrl.full_autoplay_key() is True
    assert ctrl.enabled and not ctrl.one_goal_mode
    goals["goal"] = "get_mark_kings"
    _tick(ctrl, sm, 3)
    assert ctrl.enabled and ctrl.steps == 3  # never stops
    _tick(ctrl, sm)
    assert sm.autoplay_one_goal is False
    assert ctrl.full_autoplay_key() is False and not ctrl.enabled  # F9 again: off


def test_f9_from_off_is_full_autoplay_and_f8_from_full_is_one_goal(goals):
    sm = _SM(OverworldScreen())
    ctrl = _ctrl()
    assert ctrl.full_autoplay_key() is True and not ctrl.one_goal_mode
    ctrl._key_queue.append(pygame.K_a)
    ctrl.one_goal_key(sm)  # finish this goal, then stop
    assert ctrl.enabled and ctrl.one_goal_mode and ctrl.one_goal == "grind_and_level"
    assert list(ctrl._key_queue) == [pygame.K_a]  # the command in hand goes on


def test_no_goal_yet_records_the_first_one(goals):
    """F8 on the roster (no party yet): the goal is taken at the first map
    screen, not stopped on."""
    sm = _SM(SimpleNamespace(party=None))
    goals["goal"] = None
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    assert ctrl.one_goal_mode and ctrl.one_goal is None
    sm.current_screen = OverworldScreen()
    goals["goal"] = "outfit"
    _tick(ctrl, sm, 2)
    assert ctrl.enabled and ctrl.one_goal == "outfit" and ctrl.steps == 2


def test_another_stop_ends_one_goal_mode(goals):
    """A party wipe or the won game switches autoplay off: one-goal mode
    goes with it (the next F9 is Full Autoplay)."""
    sm = _SM(OverworldScreen())
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    ctrl.enabled = False
    _tick(ctrl, sm)
    assert not ctrl.one_goal_mode and sm.autoplay_one_goal is False
    ctrl.full_autoplay_key()
    assert ctrl.enabled and not ctrl.one_goal_mode


def test_the_exodus_rule_wins_at_castle_fires_gate(goals):
    gate = OverworldScreen(*ctl._EXODUS_GATE)
    sm = _SM(gate)
    ctrl = _ctrl(stop_before_exodus=True)
    ctrl.one_goal_key(sm)
    goals["goal"] = "conquer_exodus"  # changed at the gate
    calls = []

    def step(_sm):
        calls.append(1)
        if len(calls) == 2:  # healed and full: the gate stops it
            ctrl._stop_before_exodus(sm, gate)

    ctrl.step = step
    _tick(ctrl, sm, 3)
    assert len(calls) == 2 and not ctrl.enabled and not ctrl.one_goal_mode
    assert any("Castle of Death" in ln for ln in gate.text_log.lines)
    assert not any(ln.startswith(STOP) for ln in gate.text_log.lines)


def test_without_the_flag_the_gate_is_a_safe_point(goals):
    gate = OverworldScreen(*ctl._EXODUS_GATE)
    sm = _SM(gate)
    ctrl = _ctrl()
    ctrl.one_goal_key(sm)
    goals["goal"] = "conquer_exodus"
    _tick(ctrl, sm)
    assert not ctrl.enabled and _stopped(gate.text_log.lines)


def test_one_goal_off_the_exodus_gate_still_stops_with_the_flag(goals):
    sm = _SM(OverworldScreen(30, 30))
    ctrl = _ctrl(stop_before_exodus=True)
    ctrl.one_goal_key(sm)
    goals["goal"] = "conquer_exodus"
    _tick(ctrl, sm)
    assert not ctrl.enabled and _stopped(sm.current_screen.text_log.lines)


# -- the real screens --------------------------------------------------------


def test_the_recorded_goal_is_the_panels(pygame_setup, asset_mgr, sample_party):
    """F8 in a fight records the goal the panel shows: the map's the fight
    was raised from."""
    sm, ow, combat = _fight(asset_mgr, sample_party)
    ctrl = AutoPlayController()
    ctrl.one_goal_key(sm)
    assert ctrl.one_goal == evaluate_goal(sample_party, map_id=0).value
    assert ctl.panel_goal(combat) == ctl.panel_goal(ow) == ctrl.one_goal
    assert not ctl._safe_stop(combat) and ctl._safe_stop(ow)


def test_f8_in_the_game_loop(pygame_setup, asset_mgr, sample_party):
    from py_exodus.__main__ import GameApp
    from py_exodus.screens.overworld import OverworldScreen as RealOverworld

    app = GameApp(headless=True, sound_enabled=False)
    sm = app.state_machine
    sm.set_screen(RealOverworld(party=sample_party, map_id=0, asset_mgr=asset_mgr, manager=sm))
    noted = []
    app.tracer = SimpleNamespace(note=lambda kind, data=None: noted.append((kind, data)), enabled=False, path=None)
    app.autoplay.step = lambda _sm: None

    def press(key):
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))
        app.run(max_frames=1)

    press(pygame.K_F8)
    assert app.autoplay.enabled and app.autoplay.one_goal_mode and sm.autoplay_one_goal
    assert noted == [("autoplay", {"on": True, "version": app._seated, "one_goal": True})]  # the hand-over is traced
    press(pygame.K_F9)
    assert app.autoplay.enabled and not app.autoplay.one_goal_mode
    press(pygame.K_F8)
    press(pygame.K_F8)
    assert not app.autoplay.enabled and not sm.autoplay_one_goal


# -- the panel ---------------------------------------------------------------

LONG = Subgoal("MOONGATE TO MONTOR WEST", "For: The Marks of Fire and Force",
               ("CAPTURE", "SAIL", "GATE", "WALK", "MARKS"), 2)


class _FakeFont:
    def __init__(self, captured):
        self.captured = captured

    def get_linesize(self):
        return 12

    def size(self, text):
        return (max(1, len(text) * 6), 12)

    def render(self, text, antialias, color):
        self.captured.append(text)
        return pygame.Surface(self.size(text))


def test_the_panel_names_one_goal_mode_and_the_f8_key(pygame_setup):
    from py_exodus.ui.party_panel import PartyPanel

    captured: list[str] = []
    party = batch.build_party()
    surf = pygame.Surface((432, 900))
    PartyPanel(font=_FakeFont(captured)).render(
        surf, party, surf.get_rect(), autoplay=True, step_interval=0.08,
        goal="dig_exotics", subgoal=LONG, one_goal=True)
    assert captured[captured.index("ON (0.08s)") + 1] == "· 1 goal"
    captured.clear()
    PartyPanel(font=_FakeFont(captured)).render(
        surf, party, surf.get_rect(), autoplay=True, step_interval=0.08,
        goal="dig_exotics", subgoal=LONG)
    assert "· 1 goal" not in captured
    captured.clear()
    PartyPanel(font=_FakeFont(captured)).render(
        surf, party, surf.get_rect(), autoplay=False, goal="dig_exotics", one_goal=True)
    assert "· 1 goal" not in captured
    assert [t for t in captured if t in ("F9", "F8", "TAB")] == ["F9", "F8", "TAB"]


@pytest.mark.parametrize("scale", [2, 3, 4])
def test_one_goal_mode_fits_the_box(pygame_setup, scale):
    """At 640x480, 960x720 and 1280x960: one-goal mode at the slowest speed
    and the off block with the F8 key draw inside the panel, and the
    autoplay box ends where it always does."""
    from py_exodus.ui import party_panel
    from py_exodus.ui.stats_panel import StatsPanel

    party = batch.build_party()
    w, h = 320 * scale, 240 * scale
    rect = pygame.Rect(176 * scale, 0, w - 176 * scale, h)
    sky = {"trammel": 2, "felucca": 6, "wind": None, "show_wind": True}
    for autoplay in (True, False):
        margin = 40
        surf = pygame.Surface((w + margin, h + margin))
        StatsPanel().render(surf, party, rect=rect, autoplay=autoplay, auto_combat=True,
                            step_interval=0.5, location_text="Sosaria (63,63)", sky=sky,
                            subgoal=LONG, one_goal=True)
        black = surf.map_rgb((0, 0, 0))
        px = pygame.PixelArray(surf)
        try:
            right = any(px[x, y] != black for x in range(w, w + margin) for y in range(h + margin))
            below = any(px[x, y] != black for x in range(rect.x, w) for y in range(h, h + margin))
        finally:
            del px
        assert not right and not below
    bottoms = set()
    for autoplay, one_goal in ((True, True), (True, False), (False, False), (False, True)):
        surf = pygame.Surface((rect.width, h))
        bottoms.add(party_panel.PartyPanel().render(
            surf, party, surf.get_rect(), autoplay=autoplay, auto_combat=True, step_interval=0.5,
            location_text="Sosaria (63,63)", goal="dig_exotics",
            sky={"trammel": 2, "felucca": 6, "wind": None}, subgoal=LONG, one_goal=one_goal))
    assert len(bottoms) == 1, bottoms
