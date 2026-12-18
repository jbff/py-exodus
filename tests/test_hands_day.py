"""A day in town (scripts/watch_hands.py --day): every job of the hands, one
after the other; and each of them alone, with trouble thrown in."""
import importlib.util
import random
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.hands import hands
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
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
    assert said[1] == ("Curing the poisoned", "In Moon") and said[-1] == ("Buying food, 100 each", "In Grey")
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


def test_someone_in_the_way_is_tried_again_three_times(monkeypatch, assets):
    way, headway = Failed("in the way"), Failed("no headway")
    played, orders = a_day_of(monkeypatch, assets, way, headway, way)
    assert played.end.startswith("finished") and played.again == 3 and orders[:5] == ["alive"] * 4 + ["cured"]
    assert played.keys == 10 * len(orders)
    played, orders = a_day_of(monkeypatch, assets, *[way] * 4)
    assert played.end == "stopped: raising the dead, in the way" and orders == ["alive"] * 4


def test_any_other_end_stops_the_day(monkeypatch, assets):
    played, orders = a_day_of(monkeypatch, assets, Done(), Done(), Failed("no gold"))
    assert played.end == "stopped: healing everyone, no gold" and len(orders) == 3 and played.again == 0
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
