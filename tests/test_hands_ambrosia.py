"""The hands on Ambrosia (py_exodus/hands): the ground the party stands on
is the map it is on, and the way home is the game's own square, in the real
game."""
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, START, Direction, Transport
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import step_out
from py_exodus.hands.fire import in_reach, under_fire, unseen_reach
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, enter
from py_exodus.screens.overworld import AMBROSIA_LANDING as LANDING
from py_exodus.quest.book import Book
from py_exodus.quest.tree import load
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import Spot
from tests.quest_helpers import view
from tests.test_hands_field import at, fed, hps, magic_of, rest  # noqa: F401
from tests.test_hands_go import assets, full, monsters, play  # noqa: F401
from tests.test_hands_lord_british import run
from tests.test_hands_shops import CLERIC, member, ordered  # noqa: F401

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
POND = (32, 57)  # in the pond whose far side is the way out
WAY_OUT = (32, 58)
FAR = (50, 27)  # by the shrine of Love, the way out far out of sight


def on_ambrosia(play, here=LANDING):
    """The party on Ambrosia, as the whirlpool leaves it, and no monster."""
    screen = play.screen
    screen.party.whirlpool_return = START
    screen.map_id = AMBROSIA
    screen._load_world_map()
    screen.creatures.clear()
    play.party.x, play.party.y = here


def test_a_shot_is_seen_on_ambrosia(play, full):
    on_ambrosia(play, (32, 52))
    monsters(play, ("pirate", 32, 55))
    sight = look(play.sm)
    assert sight.map_id == AMBROSIA and in_reach(sight, (32, 52), full)
    assert not in_reach(sight, (30, 52), full)
    shore = unseen_reach(full, AMBROSIA)  # a pirate behind a forest of Ambrosia, not of Sosaria
    assert shore and shore != unseen_reach(full, SOSARIA)
    assert shore <= under_fire(sight, full) and not unseen_reach(full, SOSARIA) <= under_fire(sight, full)


def test_step_out_on_ambrosia(play, full):
    on_ambrosia(play, (32, 52))
    monsters(play, ("pirate", 32, 55))
    end = step_out(Order("step_out", "out_of_reach", None), look(play.sm), full)
    assert end.map_id == AMBROSIA and not in_reach(look(play.sm), end.goals[0], full)
    assert all(not in_reach(look(play.sm), g, full) for g in end.goals)


def test_a_hunt_with_no_way_out_waits_out_of_reach(play, full):
    """Where no way out is known, it passes its turns, but never in a shot's
    reach while there is somewhere else to stand. For a hunt from the square
    the party stands on, too: the planner's last resort."""
    on_ambrosia(play, (32, 52))
    order = Order("hunt", "gold", Spot(AMBROSIA, 32, 52))
    home = JOBS["hunt"](order, look(play.sm), full)
    assert home.goals == (WAY_OUT,) and home.instead == Do("space")
    monsters(play, ("pirate", 32, 55))
    sight = look(play.sm)
    out = JOBS["hunt"](order, sight, full).instead
    assert out.goals and not any(in_reach(sight, at, full) for at in out.goals) and out.instead == Do("space")


def test_the_way_out_is_the_games_own_square(full):
    assert full.ways_out(AMBROSIA) == (WAY_OUT,)
    assert full.ways_in(AMBROSIA) == ()
    assert full.takes_away(AMBROSIA, *WAY_OUT)
    edge = full.ways_out(MAP_NAME_TO_ID["YEW"])
    assert len(edge) > 4 and WAY_OUT not in edge  # a town's is its edge


def test_no_way_out_of_ambrosia_is_known_until_it_is_seen(play, assets):  # noqa: F811
    """Not the town's edge either: Ambrosia has a way out of its own, and
    till its square is seen, none is known."""
    blank = Chart.blank(assets)
    assert blank.ways_out(AMBROSIA) == blank.exits(AMBROSIA) == ()
    on_ambrosia(play, FAR)
    blank.enter(AMBROSIA)
    blank.note(look(play.sm))
    assert blank.tile(AMBROSIA, *FAR) and blank.ways_out(AMBROSIA) == ()
    on_ambrosia(play, LANDING)
    blank.note(look(play.sm))
    assert blank.ways_out(AMBROSIA) == blank.exits(AMBROSIA) == (WAY_OUT,)


def test_leaving_looks_round_until_the_whirlpool_is_seen(play, assets):  # noqa: F811
    blank = Chart.blank(assets)
    on_ambrosia(play, FAR)
    blank.enter(AMBROSIA)
    sight = look(play.sm)
    blank.note(sight)
    order = Order("to_a_town", "", Spot(MAP_NAME_TO_ID["BRITISH"], 15, 30))
    walk = enter(order, sight, blank)
    assert walk.map_id == AMBROSIA and walk.trip.startswith("look") and WAY_OUT not in walk.goals
    assert all(blank.tile(AMBROSIA, *at) for at in walk.goals)
    on_ambrosia(play, LANDING)
    sight = look(play.sm)
    blank.note(sight)
    assert enter(order, sight, blank).goals == (WAY_OUT,)


def test_the_way_home_from_ambrosia_is_by_the_way_out(play, full):
    """Aboard in the pond, an order for a healer in a town of Sosaria goes
    out by the whirlpool's square, and is on Sosaria when the game has taken
    the party there."""
    on_ambrosia(play, POND)
    play.party.transport, play.party.dynamic_objects = Transport.SHIP, []
    play.party.wind_direction = Direction.SOUTH
    book = Book()
    book.note_ships(AMBROSIA, (), {POND})

    def to_a_town(order, sight, chart):
        return Done() if sight.map_id == SOSARIA else enter(order, sight, chart) or Done()

    JOBS["to_a_town"] = to_a_town
    try:
        hands = Hands(full, book)
        hands.give(Order("to_a_town", "", Spot(MAP_NAME_TO_ID["BRITISH"], 15, 30)))
        end, keys = run(play, hands)
    finally:
        del JOBS["to_a_town"]
    assert end == Done() and look(play.sm).map_id == SOSARIA and (play.party.x, play.party.y) == START
    assert keys[-1] == "down"  # the step onto the whirlpool's square


def test_a_rest_on_ambrosia_takes_four_times_the_turns():
    t = load()
    way = t.ways["rest_heal"]
    asked = Ask("hp", t.fit, "living")
    there = view(hp=(30, 150, 150, 150), food=(50,) * 4, at=Spot(SOSARIA, 44, 20))
    on = replace(there, at=Spot(AMBROSIA, *LANDING))
    assert t.rest_length(way, on, asked) == AGE_EVERY_OFF_SOSARIA * t.rest_length(way, there, asked) > 0
