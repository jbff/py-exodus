"""A day in town (scripts/watch_hands.py --day): every job of the hands, one
after the other; and each of them alone, with trouble thrown in."""
import importlib.util
import random
import re
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.hands import hands, jobs
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.quest import costs
from tests.play_driver import PlaySession
from tests.test_hands_bribe import DOORWAY, bribe, shut_in
from tests.test_hands_lord_british import new_game, run, trouble
from tests.test_hands_shops import (
    ARMOUR, CLERIC, GULCH, HEALERS, PALADIN, WEAPONS, WIZARD,
    bare, buy, gear, healer, ordered, pack, ready, sell, share, supplies, town,
)

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "watch_hands.py"
spec = importlib.util.spec_from_file_location("watch_hands_script", SCRIPT)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def game(assets, *options):
    """The first game of the script, and the picture after each of its looks."""
    args = script.arguments(options)
    sights, said = [], []

    def shown(sm, pressed):
        sights.append(look(sm))
        if (panel := (sm.autoplay_goal, sm.autoplay_subgoal.label)) not in said:
            said.append(panel)

    return script.day(args.seeds[0], args, assets, shown), sights, said


def keys_of(monkeypatch, play):
    """Every key pressed in the game that ``play`` plays."""
    keys, press = [], hands.press
    with monkeypatch.context() as patch:
        patch.setattr(hands, "press", lambda sm, key: (keys.append(key), press(sm, key)))
        play()
    return keys


# --- the day -------------------------------------------------------------------


def test_a_whole_day(assets):
    played, sights, said = game(assets, "--day", "--seed", "1")
    members = sights[-1].members
    assert played.end == "finished"
    assert all(m.status == "good" and m.weapon != "a" != m.armour and m.food >= 100 for m in members)
    assert any(all(m.hp == m.max_hp for m in sight.members) for sight in sights)
    assert min(m.food for m in members_fed(sights)) > 0  # nobody starves once the dead are raised
    assert said[1] == ("Curing the poisoned", "In Moon")
    assert said[-1] == ("Buying food, 100 each", "In Grey")  # each buys their own: nothing to share after
    assert sum(m.torches for m in members) >= 10 and sum(m.keys for m in members) >= 2


def members_fed(sights):
    """Everyone, at each look once all of them have had some food."""
    fed = next(i for i, s in enumerate(sights) if all(m.alive and m.food for m in s.members))
    return [m for s in sights[fed:] for m in s.members]


def test_the_same_seed_presses_the_same_keys(monkeypatch, assets):
    """Also in the window."""
    first, again = (keys_of(monkeypatch, lambda: game(assets, "--day", "--seed", "3")) for _ in range(2))
    assert len(first) > 300 and first == again
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    pygame.display.quit()
    pygame.display.init()
    monkeypatch.setattr(pygame.time, "Clock", lambda: SimpleNamespace(tick=lambda rate: None))  # no need to wait
    args = script.arguments(["--day", "--seed", "3", "--delay", "0"])
    assert keys_of(monkeypatch, lambda: script.day(3, args, assets, script.window(args.delay))) == first


def test_behind_death_gulchs_door(assets):
    played, sights, _ = game(assets, "--door")
    members = sights[-1].members
    assert played.end == "finished, but not all alive" and all(m.food >= 100 for m in members if m.alive)
    assert sights[-1].map_id == GULCH.map_id and [m.keys for m in members] == [1, 0, 0, 0]


def a_day_of(monkeypatch, assets, *ends):
    """A day on which the orders end so, one after the other; then as they should."""
    orders, ends = [], list(ends)

    def carry_out(sm, hands, order, shown):
        orders.append(order.need)
        return (ends.pop(0) if ends else Done()), 10

    monkeypatch.setattr(script, "carry_out", carry_out)
    args = script.arguments(["--day"])
    return script.day(0, args, assets, lambda sm, pressed: None), orders


def test_any_end_but_done_stops_the_day(monkeypatch, assets):
    played, orders = a_day_of(monkeypatch, assets, Failed("in the way"))
    assert played.end == "stopped: raising the dead, in the way" and orders == ["alive"]
    played, orders = a_day_of(monkeypatch, assets, Done(), Done(), Failed("no gold"))
    assert played.end == "stopped: healing everyone, no gold" and len(orders) == 3 and played.keys == 30
    played, orders = a_day_of(monkeypatch, assets, Failed("over"))
    assert played.end == "died: raising the dead" and len(orders) == 1


def test_the_window_stays_until_a_key(pygame_setup):
    """A mouse over it does not close it."""
    pygame.display.set_mode((64, 64))
    pygame.event.clear()
    for event in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN, pygame.QUIT):
        pygame.event.post(pygame.event.Event(event, {"key": pygame.K_SPACE} if event == pygame.KEYDOWN else {}))
    script.stay_open(script.Game(7, (1, 1), "finished"))
    assert "finished" in pygame.display.get_caption()[0]
    assert [e.type for e in pygame.event.get((pygame.KEYDOWN, pygame.QUIT))] == [pygame.QUIT]


# --- interruptions -------------------------------------------------------------

#: A town order of each kind.
ORDERS = [
    lambda: buy(), lambda: supplies("torches", 10), lambda: gear("armour", ARMOUR[0]),
    lambda: sell("weapons", WEAPONS[0]), lambda: healer("alive", HEALERS[0]),
    lambda: healer("hp", HEALERS[1], 100), ready, share, bribe,
]


def interrupted(assets, seed):
    """One order, given to the day's party at the town's gate or in a town, and trouble."""
    play, chart = new_game(assets, seed, exp=0), Chart.full(assets)
    script.distress(play.party)
    order = ORDERS[seed % len(ORDERS)]()
    if order.does == "bribe":
        shut_in(play, ("guard", DOORWAY, "FOLLOW_AVATAR"), ("guard", (44, 32), "FOLLOW_AVATAR"))
    elif order.shop:
        (play.party.x, play.party.y), = chart.ways_in(order.spot.map_id)
    else:
        town(play)
    if order.does == "ready":
        bare(play, PALADIN, CLERIC, WIZARD)
        pack(play, PALADIN, SWORD=1, PLATE=1)
        pack(play, CLERIC, MACE=1, CHAIN=1)
        pack(play, WIZARD, DAGGER=1, CLOTH=1)
    thrown, kinds = [], ["fight", "person", "push", "keeper", "gold"]
    end, keys = run(play, ordered(chart, order), trouble(play, chart, random.Random(seed), kinds, thrown))
    return end, keys, thrown


def test_whatever_happens_every_order_ends(assets):
    """Within the 2,000 keys ``run`` allows. Each kind is done now and then,
    always presses keys, and has something thrown in."""
    done, troubles = Counter(), Counter()
    for seed in range(50):
        print("seed", seed)  # shown when one fails
        end, keys, thrown = interrupted(assets, seed)
        assert keys
        done[seed % len(ORDERS)] += end == Done()
        troubles[seed % len(ORDERS)] += len(thrown)
    assert done.total() >= 25 and min(done.values()) > 0 and min(troubles.values()) > 0, (done, troubles)


def test_the_same_trouble_gives_the_same_keys(assets):
    assert interrupted(assets, 0) == interrupted(assets, 0)


def test_a_shorter_delay_shows_fewer_pictures_between_keys():
    """The default draws every frame; a shorter delay skips pictures between
    keys (fights go faster), never more than 8 to one."""
    assert script.frames_per_picture(0.05) == 1
    assert script.frames_per_picture(0.1) == 1
    assert script.frames_per_picture(0.02) == 2
    assert script.frames_per_picture(0.01) == 5
    assert script.frames_per_picture(0) == 8


# --- the dungeon day (scripts/watch_dungeon.py) --------------------------------

SCRIPTS = SCRIPT.parent
DESIGN = SCRIPTS.parent / "docs" / "superpowers" / "specs" / "2026-12-20-ap2-dungeon-hands-design.md"


def _script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    return module


dungeon = _script("watch_dungeon")
TRIALS = dungeon.TRIALS


def design_rows():
    """Section 9's table: each row's number, its start and its order's jobs."""
    text = DESIGN.read_text(encoding="utf-8")
    table = text[text.index("## 9. The dungeon day") : text.index("## 10.")]
    rows = re.findall(r"^\| (\d+) \| (.*?) \| (.*?) \| (.*?) \|$", table, re.M)
    return [(int(n), start, re.findall(r"`(\w+)`", order)) for n, start, order, _ in rows]


def test_the_days_trials_are_the_designs():
    """As many, by the same numbers, each with its row's start, word for
    word, and its row's order (the last has none)."""
    rows = design_rows()
    assert len(rows) == len(TRIALS) == 24 and [n for n, _, _ in rows] == [t.n for t in TRIALS] == list(range(1, 25))
    for (n, start, named), trial in zip(rows, TRIALS):
        assert trial.start == start, n
        assert trial.does in named or (not named and not trial.does), n
        assert trial.does in jobs.JOBS or trial is TRIALS[-1]
    assert TRIALS[-1].play is None and all(t.play for t in TRIALS[:-1])


@pytest.mark.parametrize("seed", (0, 1))
@pytest.mark.parametrize("trial", TRIALS[:-1], ids=lambda t: f"{t.n}-{t.does}")
def test_a_trial_ends_as_its_row_says(assets, trial, seed):
    result = dungeon.play(trial, dungeon.Day(seed, assets, lambda sm, pressed: None))
    assert not result.wrong, dungeon.line(result)
    assert dungeon.TO not in jobs.JOBS  # the walk to the start is no job of the hands


@pytest.mark.parametrize("seed", (0, 2))
def test_with_fights_thrown_in_every_trial_ends_as_its_row_says(assets, seed):
    """Trial 24: each end is its row's, or one a fight may rightly bring
    (listed by trial; "over" only with nobody left alive: seed 2 has two
    such); and fights were fought."""
    (result,) = dungeon.the_day([24], seed, assets, lambda sm, pressed: None)
    assert not result.wrong, dungeon.line(result)
    assert sum(int(n) for n in re.findall(r"\((\d+) fights\)", result.got)) > 20
    assert ("failed: over" in result.got) == (seed == 2)


def test_over_with_someone_alive_is_not_as_the_row_says(assets, monkeypatch):
    """What trial 24 is for: an end that is not the row's and not listed is said."""
    monkeypatch.setattr(dungeon, "WITH_FIGHTS", {})
    (result,) = dungeon.the_day([24], 8, assets, lambda sm, pressed: None)  # seed 8: trial 5 ends done
    assert result.wrong == ("5 ended done",)


def test_the_dungeon_day_is_the_seeds(assets):
    """The same seed gives the same fights and the same keys."""
    raid = next(t for t in TRIALS if t.does == "raid")
    days = [dungeon.Day(3, assets, lambda sm, pressed: None, thrown=True) for _ in range(2)]
    for day in days:
        raid.play(day)
    first, again = ([(g.ends, [(s.x, s.y, s.level) for s in g.sights], g.fights) for g in day.games] for day in days)
    assert first == again and first[0][2] > 0


@pytest.mark.parametrize("mark, seed", (("fire", 7), ("force", 9)))
def test_autoplay_2_fetches_a_mark_from_the_depths(assets, mark, seed):
    """The planner and the hands together, level 9, one visit to level 8 and
    back, on seeds whose dice start no fight: the way in is the way in the
    planner counts, and the touch takes what the cost table has, the middle
    of the real games' touches, give or take two turns."""
    trials = dungeon.depths_trials
    rod = next(rod for rod in trials.rods(9) if rod.mark == mark)
    trip = trials.play(rod, seed, assets, lambda sm, pressed: None, dungeon.Dice)
    assert (trip.end, trip.fights, trip.dead) == ("out with the Mark", [], [])
    assert abs(trip.beyond - costs.load().do("mark", 9)) <= 2
