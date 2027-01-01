"""Autoplay 2.0 in the game's own window, behind the old autoplay's
keys (F9, [ and ], F8, the roster's quick starts)."""
import gzip
import json
import random
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from py_exodus import __main__ as entry
from py_exodus.autoplay.batch import build_party
from py_exodus.autoplay.discovery import SOSARIA_SIZE, seen_count
from py_exodus.ap2_controller import Ap2Controller
from py_exodus.constants import ArmorType, Status, WeaponType
from py_exodus.entities.party import Party
from py_exodus.next_goal import asking
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.ui.notebook import titled


@pytest.fixture
def app(pygame_setup):
    made = []

    def make(**kw):
        a = entry.GameApp(headless=True, sound_enabled=False, autoplay_version="2.0", **kw)
        # A frame is always 1/60 s: nothing here hangs on the clock.
        a.clock = SimpleNamespace(tick=lambda fps: 1000 / 60)
        made.append(a)
        return a

    yield make
    for a in made:
        a.cleanup()


def _on_sosaria(app, seed=0):
    random.seed(seed)
    party = build_party(world_seed=seed)
    sm = app.state_machine
    sm.set_screen(OverworldScreen(party=party, map_id=0, asset_mgr=app.asset_mgr, manager=sm))
    return party


def _key(app, key, frames=1, unicode=""):
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=unicode))
    app.run(max_frames=frames)


def _facts(player):
    return json.loads(json.dumps(player.known()))


def test_discovery_begins_with_nothing_and_keeps_the_mini_map(app):
    a = app(discovery=True)
    party = _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F9, frames=600)
    player = a.autoplay._player
    assert a.autoplay.discovery and party.moves > 10
    assert not player.book.spots("rod:kings") and player.chart.changes  # it knows what it has seen, no more
    assert 0 < seen_count(party.discovery) < SOSARIA_SIZE ** 2  # the notebook, which the mini map is drawn from


def test_what_discovery_has_found_out_outlives_f9_and_a_save(app):
    a = app(discovery=True)
    party = _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F9, frames=400)
    before = _facts(a.autoplay._player)
    _key(a, pygame.K_F9)
    saved = json.loads(json.dumps(party.to_dict()))
    assert saved["autoplay2"] == before
    a.autoplay._new_player(a.state_machine, party)
    assert _facts(a.autoplay._player) == before
    a.autoplay._new_player(a.state_machine, Party.from_dict(saved))
    assert _facts(a.autoplay._player) == before


def test_a_walkthrough_saves_nothing_of_its_own(app):
    a = app()
    party = _on_sosaria(a)
    _key(a, pygame.K_F9, frames=60)
    assert "autoplay2" not in party.to_dict()


def test_the_mode_changed_mid_game_brings_a_fresh_player(app):
    a = app()
    _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F9, frames=30)
    assert a.autoplay._player.book.spots("rod:kings")
    a.autoplay.discovery = True
    a.run(max_frames=30)
    assert not a.autoplay._player.book.spots("rod:kings")


def test_f9_plays_turns_and_shows_the_goal(app):
    a = app()
    assert type(a.autoplay) is Ap2Controller
    party = _on_sosaria(a)
    sm = a.state_machine
    _key(a, pygame.K_F9)
    assert a.autoplay.enabled and sm.autoplay_enabled
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    pressed = []
    real = sm.handle_event
    sm.handle_event = lambda e: (pressed.append(e.key) if e.type == pygame.KEYDOWN else None, real(e))[1]
    a.run(max_frames=600)
    assert len(pressed) > 20
    assert party.moves > 10
    assert sm.autoplay_goal  # the panel's goal is Autoplay 2.0's
    assert [r[0] for r in sm.autoplay_subgoal.rows][0] == "Goal"
    _key(a, pygame.K_F9)
    assert not a.autoplay.enabled and not sm.autoplay_enabled and sm.autoplay_goal == ""
    moves = party.moves
    a.run(max_frames=60)
    assert party.moves == moves  # off: nothing plays


def test_turned_on_again_a_fresh_player_takes_over(app):
    a = app()
    _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F9, frames=30)
    first = a.autoplay._player
    _key(a, pygame.K_F9)
    assert a.autoplay._player is None
    _key(a, pygame.K_F9, frames=30)
    assert a.autoplay._player is not None and a.autoplay._player is not first


def test_the_speed_keys(app):
    a = app()
    _on_sosaria(a)
    _key(a, pygame.K_F9)
    before = a.autoplay.step_interval
    _key(a, pygame.K_RIGHTBRACKET)
    assert a.autoplay.step_interval < before
    _key(a, pygame.K_LEFTBRACKET, unicode="[")
    _key(a, pygame.K_LEFTBRACKET, unicode="[")
    assert a.autoplay.step_interval > before
    assert a.state_machine.autoplay_step_interval == a.autoplay.step_interval


def test_the_step_interval_paces_the_keys(app):
    a = app()
    _on_sosaria(a)
    a.autoplay.enabled = True
    a.autoplay.step_interval = 0.5  # one key in 30 frames at most
    a.run(max_frames=90)
    turns = a.state_machine.current_screen.party.moves
    assert turns <= 3


def test_f8_plays_to_the_next_goal_and_stops(app):
    a = app()
    party = _on_sosaria(a)
    sm = a.state_machine
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F8, frames=5)
    assert a.autoplay.enabled and a.autoplay.one_goal_mode and sm.autoplay_one_goal
    first = a.autoplay.one_goal
    assert first
    planner = a.autoplay._player.planner
    for _ in range(6000):
        if not a.autoplay.enabled:
            break
        a.run(max_frames=1)
    assert not a.autoplay.enabled and not a.autoplay.one_goal_mode and not sm.autoplay_one_goal
    assert planner.errands[0].need != first
    assert "Autoplay stops. Next: " in " ".join(map(str, sm.current_screen.text_log.lines))
    moves = party.moves
    a.run(max_frames=60)
    assert party.moves == moves


def test_the_panel_never_shows_now_inside_the_next_goal(app, monkeypatch):
    """On the frame autoplay stops by itself, the line "Next goal" had the
    title's whole sentence: "Higher level. Now: hunting near a town"."""
    from py_exodus.ui.party_panel import _Flow

    a = app()
    _on_sosaria(a)
    a.internal_surface = pygame.Surface((960, 720))  # the window's own size, for the full panel
    _key(a, pygame.K_F8, frames=30)
    drawn, real = [], _Flow.text_clip
    monkeypatch.setattr(_Flow, "text_clip", lambda s, f, text, *r, **k: (drawn.append(text), real(s, f, text, *r, **k))[1])
    a.autoplay.one_goal = "another"  # so the goal it has now is the next one
    a.run(max_frames=30)
    assert not a.autoplay.enabled
    assert drawn and not [t for t in drawn if "Now:" in t]


def test_an_emergency_is_not_the_next_goal(app):
    a = app()
    _on_sosaria(a)
    _key(a, pygame.K_F8, frames=30)
    errand = a.autoplay._player.planner.errands[0]
    assert a.autoplay.one_goal == errand.need
    errand.need, errand.emergency = "hp", "near_death"
    assert not a.autoplay._at_the_next_goal(a.state_machine) and a.autoplay.enabled
    errand.emergency = None
    assert a.autoplay._at_the_next_goal(a.state_machine) and not a.autoplay.enabled


def test_f8_again_is_off_and_f9_goes_on_without_the_stop(app):
    a = app()
    _on_sosaria(a)
    sm = a.state_machine
    _key(a, pygame.K_F8)
    _key(a, pygame.K_F8)
    assert not a.autoplay.enabled and not sm.autoplay_one_goal
    _key(a, pygame.K_F8)
    _key(a, pygame.K_F9)
    assert a.autoplay.enabled and not a.autoplay.one_goal_mode and not sm.autoplay_one_goal
    _key(a, pygame.K_F8)  # from Full Autoplay: this goal, then stop
    assert a.autoplay.enabled and a.autoplay.one_goal_mode
    _key(a, pygame.K_F9)
    _key(a, pygame.K_F9)
    assert not a.autoplay.enabled


EXODUS_GATE = (10, 53)


def test_it_stops_at_the_castle_of_death(app):
    a = app()
    party = _on_sosaria(a)
    party.x, party.y = EXODUS_GATE
    screen = a.state_machine.current_screen
    screen.avatar_x, screen.avatar_y = EXODUS_GATE
    a.autoplay.stop_before_exodus = True
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled
    assert "Castle of Death" in " ".join(map(str, screen.text_log.lines))
    _key(a, pygame.K_F9, frames=5)  # F9 resumes: once a game
    assert a.autoplay.enabled


def test_a_dead_party_turns_it_off(app):
    a = app()
    party = _on_sosaria(a)
    party.kill_all()
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled


def test_the_panel_follows_the_mode_and_f6_switches_it_for_the_run(app):
    a = app()
    _on_sosaria(a)
    sm = a.state_machine
    sm.quest_tracker = False  # the player's own choice
    _key(a, pygame.K_F9, frames=5)
    assert a.autoplay.enabled and sm.tracker_shown  # Walkthrough: the quest tracker
    _key(a, pygame.K_F6, frames=120)  # the hands press keys meanwhile, and errands end
    assert a.autoplay.enabled and not sm.tracker_shown
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled and not sm.tracker_shown and not sm.quest_tracker


def test_autoplay_flag_starts_a_game_from_the_title(app):
    """--autoplay: the title and the roster are passed as the old
    autoplay passes them, then Autoplay 2.0 plays."""
    a = app(autoplay=True)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    a.run(max_frames=1500)
    party = getattr(a.state_machine.current_screen, "party", None)
    assert type(a.state_machine.current_screen).__name__ not in ("StartScreen", "RosterScreen")
    assert a.autoplay._player is not None and party is not None and party.moves > 0


def _played(a, party, frames):
    """The keys the game is sent, and the party at the end."""
    sm, keys = a.state_machine, []
    real = sm.handle_event
    sm.handle_event = lambda e: (keys.append(e.key) if e.type == pygame.KEYDOWN else None, real(e))[1]
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    a.autoplay.enabled = True
    a.run(max_frames=frames)
    return keys, party.to_dict()


def test_a_recorded_game_is_the_same_game_and_reads_as_a_story(app, tmp_path):
    plain = app()
    keys, end = _played(plain, _on_sosaria(plain, seed=3), 1500)
    a = app(trace=True, trace_dir=tmp_path)
    party = _on_sosaria(a, seed=3)
    assert _played(a, party, 1500) == (keys, end)
    path = a.tracer.path
    a.set_trace(False)
    with gzip.open(path, "rt") as f:
        rows = [json.loads(line) for line in f]
    steps = [r for r in rows if r["t"] in ("s", "r")]
    assert {r["src"] for r in steps} == {"A"} and all(r["key"] in keys for r in steps)
    step = next(r for r in steps if r["t"] == "s")
    needs, ways = a.autoplay._player.planner.tree.needs, a.autoplay._player.planner.tree.ways
    assert step["goal"] in needs and set(step["why"].split("<")) <= set(ways) and step["sub"].startswith("Goal: ")
    story = subprocess.run(
        [sys.executable, "examples/read_trace.py", str(path)],
        cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, check=True,
    ).stdout
    assert step["goal"] in story and "the last goal: " in story


# --- "Next goal", while autoplay is off -------------------------------------


def _next_goal(a):
    """What the panel is given once the game has stood still and the answer is there."""
    a.run(max_frames=40)
    a.autoplay._next._thread.join()
    a.run(max_frames=1)
    return a.state_machine.autoplay_goal


def _with_everything(party):
    """Every Mark, Card and Exotic, on everyone at the highest level: only the end is left."""
    for m in party.members:
        c = m.character
        c.level, c.max_hp, c.hp, c.exp, c.food = 25, 2550, 2550, 2400, 9000
        c.marks[:], c.cards[:] = [1] * 4, [1] * 4
        c.strength = c.dexterity = c.intelligence = c.wisdom = 99
        c.weapon, c.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        c.weapons, c.armors, c.gold = {}, {}, 0


def test_the_next_goal_is_the_one_f8_begins_with(app):
    a = app()
    _with_everything(_on_sosaria(a))
    said = _next_goal(a)
    assert said == "Way to the Castle of Death"
    _key(a, pygame.K_F8, frames=30)
    assert titled(a.autoplay._player.said()[0][1]) == said


def test_asking_for_the_next_goal_changes_nothing(app):
    """The same keys, the same dice and the same party as without."""
    def game(ask):
        a = app(discovery=True)
        party = _on_sosaria(a, seed=3)
        if ask:
            dice, was = random.getstate(), party.to_dict()
            said = asking(a.state_machine, party, True)()
            assert said and random.getstate() == dice and party.to_dict() == was and party.autoplay2 is None
        return _played(a, party, 900)

    assert game(True) == game(False)


def test_the_next_goal_names_nothing_discovery_has_not_heard_of(app):
    a = app(discovery=True)
    party = _on_sosaria(a)
    _with_everything(party)
    party.members[0].character.marks[:] = [0] * 4
    unheard = _next_goal(a)
    assert unheard == "Find Out More"
    a.autoplay.discovery = False
    a.run(max_frames=1)
    assert a.state_machine.autoplay_goal == ""  # the other mode's words are gone at once
    assert "Mark" in _next_goal(a)
    a.autoplay.discovery = True
    a.run(max_frames=1)
    assert a.state_machine.autoplay_goal == ""


def test_when_autoplay_stops_the_goal_from_before_it_is_gone(app):
    a = app()
    _with_everything(_on_sosaria(a))
    said = _next_goal(a)
    assert said
    _key(a, pygame.K_F8, frames=30)
    _key(a, pygame.K_F8)
    assert not a.autoplay.enabled and a.state_machine.autoplay_goal == ""
    assert _next_goal(a) == said  # asked anew


def test_an_emergency_is_no_next_goal(app):
    a = app()
    party = _on_sosaria(a)
    said = _next_goal(a)
    party.members[0].status = Status.POISONED
    party.moves += 1
    assert _next_goal(a) == said


def test_autoplay_waits_for_the_next_goal_to_be_worked_out(app):
    a = app()
    party = _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    let = threading.Event()
    a.autoplay._next._thread = threading.Thread(target=let.wait, daemon=True)
    a.autoplay._next._thread.start()
    _key(a, pygame.K_F9, frames=30)
    assert a.autoplay.enabled and a.autoplay._player is None and party.moves == 0
    let.set()
    a.autoplay._next._thread.join()
    a.run(max_frames=60)
    assert a.autoplay._player is not None


def test_the_old_autoplays_next_goal_stays_its_own(app):
    a = app()
    party = _on_sosaria(a)
    assert _next_goal(a)
    party.autoplay_version = "1.0"
    a.run(max_frames=5)
    assert a.state_machine.autoplay_goal is None  # the panel asks its planner


def test_the_next_goal_is_not_asked_for_while_the_party_walks_or_the_tracker_is_off(app):
    a = app()
    party = _on_sosaria(a)
    for _ in range(10):
        party.moves += 1
        a.run(max_frames=20)
    assert a.autoplay._next._thread is None
    a.state_machine.quest_tracker = False
    a.run(max_frames=60)
    assert a.autoplay._next._thread is None
