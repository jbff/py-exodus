"""The hands on Ambrosia (py_exodus/hands): the ground the party stands on
is the map it is on, and the way home is the game's own square, in the real
game."""
import random
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, START, Direction, Transport
from py_exodus.entities.character import CARD_SLOTS, max_hp_at
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.hands import look_round
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import step_out
from py_exodus.hands.fire import in_reach, under_fire, unseen_reach
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, Walk, enter
from py_exodus.hands.sea import waters_to, way_outs_water
from py_exodus.screens.overworld import AMBROSIA_LANDING as LANDING
from py_exodus.special_commands import CARD_SQUARES
from py_exodus.hands.go import Go
from py_exodus.hands.route import find
from py_exodus.quest.book import Book
from py_exodus.quest.tree import load
from py_exodus.quest.tree import Ask
from py_exodus.player.view import view as view_at
from py_exodus.quest.view import Spot
from tests.play_driver import PlaySession
from tests.quest_helpers import view
from tests.test_game_loop import _build_test_party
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


@pytest.mark.parametrize("kind, there, prey", [("dragon", (32, 49), False), ("pirate", (31, 55), True)])
def test_only_a_pirate_is_engaged_there(play, full, kind, there, prey):  # noqa: F811
    """No fight is begun on Ambrosia but with pirates (the user, 2026-12-22):
    a dragon is a wall, and its reach a cost."""
    on_ambrosia(play, (31, 54) if prey else (32, 52))
    monsters(play, (kind, *there))
    sight = look(play.sm)
    assert ("shooter" in view_at(sight, play.party, full).signals) == prey


@pytest.mark.parametrize("kind, wall", [("dragon", True), ("pirate", False)])
def test_on_the_way_to_a_pirate_there_a_dragon_is_a_wall(play, full, kind, wall):  # noqa: F811
    """Whoever stands between the party and its prey is fought, but nobody
    the party may not begin a fight with (the user, 2026-12-22)."""
    start, goal = (32, 52), (28, 52)
    on_ambrosia(play, start)
    here = look(play.sm)
    stand = find(full, AMBROSIA, start, {goal}).squares[1]
    monsters(play, (kind, *stand))
    go = Go((goal,), AMBROSIA)
    go.prey = frozenset({(27, 52)})
    go.step(look(play.sm), full)
    assert here.map_id == AMBROSIA and go._route and (stand not in (*go._route, (play.party.x, play.party.y))) == wall


@pytest.mark.parametrize("kind, fights", [("dragon", False), ("pirate", True)])
def test_a_hunt_there_attacks_only_a_pirate_beside_it(play, full, kind, fights):  # noqa: F811
    """No fight is begun on Ambrosia but with pirates (the user, 2026-12-22)."""
    on_ambrosia(play, (32, 52))
    here = look(play.sm)
    x, y = next((x, y) for x, y in ((33, 52), (31, 52), (32, 53), (32, 51)) if (x, y) in here.seen)
    monsters(play, (kind, x, y))
    order = Order("hunt", "gold", Spot(AMBROSIA, 32, 52))
    asked = JOBS["hunt"](order, look(play.sm), full)
    does = [asked]
    while isinstance(does[-1], Walk):
        does.append(does[-1].instead)
    assert any(isinstance(d, Do) and d.key == "a" for d in does) == fights


@pytest.mark.parametrize("need, there, aboard, over", (
    ("ship", SOSARIA, True, True),  # as it comes back: it has what it went for
    ("ship", SOSARIA, False, False),
    ("ship", AMBROSIA, True, False),  # not home yet
    ("gold", SOSARIA, True, False),
))
def test_a_hunt_for_a_ship_is_over_aboard_one_on_sosaria(play, full, need, there, aboard, over):
    """Seen by the user, 2026-12-27: the party came back from Ambrosia aboard,
    and went on hunting for a ship until it had a fight."""
    if there == AMBROSIA:
        on_ambrosia(play)
    if aboard:
        play.party.transport = Transport.SHIP
    answer = JOBS["hunt"](Order("hunt", need, Spot(SOSARIA, *START)), look(play.sm), full)
    assert (answer == Done()) == over


def test_a_hunt_with_no_way_out_waits_out_of_reach(play, full):
    """Where no way out is known, it passes its turns, but never in a shot's
    reach while there is somewhere else to stand. For a hunt from the square
    the party stands on, too: the planner's last resort."""
    on_ambrosia(play, (32, 52))
    order = Order("hunt", "gold", Spot(AMBROSIA, 32, 52))
    home = JOBS["hunt"](order, look(play.sm), full)
    assert home.goals == (WAY_OUT,)
    along = home.instead  # first along the way out's water, all of it that was not in sight yet
    assert along.trip == "shore" and along.goals and along.instead == Do("space")
    order.memory["water"] = sorted(map(list, way_outs_water(full, AMBROSIA)))
    assert JOBS["hunt"](order, look(play.sm), full).instead == Do("space")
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


SHRINE = (55, 27)  # on an isle in the land's own water: that joins the whirlpool's far to the south


def stranded(assets, full):  # noqa: F811
    """What a party at the shrine knows that has seen the west and the north, the land it
    stands on and the pond of the way out, and not the water between."""
    chart = Chart.blank(assets)
    near = {(x + dx, y + dy) for x, y in full.walks(AMBROSIA, {SHRINE}) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    pond = {(x, y) for x in range(29, 36) for y in range(55, 62)}
    for i, name in enumerate(full.land(AMBROSIA)):
        at_ = (i % 64, i // 64)
        if at_ in near | pond or at_[0] < 38 or at_[1] < 40:
            chart._put(AMBROSIA, *at_, name)
    return chart


HOME = Order("to_a_town", "", Spot(MAP_NAME_TO_ID["BRITISH"], 15, 30))


@pytest.fixture(autouse=True)
def _a_new_errand_home():
    """The order remembers the water it has seen: each test starts anew."""
    HOME.memory.clear()


def test_with_no_way_known_to_the_way_out_the_party_looks_round(play, assets, full):  # noqa: F811
    on_ambrosia(play, SHRINE)
    chart = stranded(assets, full)
    way = enter(HOME, look(play.sm), chart)
    assert way.goals == (WAY_OUT,) and way.instead.trip == "shore"  # none it can get to
    around = way.instead.instead
    assert around.trip.startswith("look")
    # By ship as well as on foot: at the edge of the water too.
    assert {chart.open_to(AMBROSIA, *at_, Transport.SHIP) for at_ in around.goals} == {True, False}
    # A hunt there looks round too, before it waits.
    hunt = JOBS["hunt"](Order("hunt", "gold", Spot(AMBROSIA, *SHRINE)), look(play.sm), chart)
    on = hunt.instead.instead
    assert on.goals == around.goals
    # With no way to any of it, along the waters that lead on to it.
    assert around.instead.trip == on.instead.trip == "shore on" and on.instead.instead == Do("space")


def test_the_look_round_goes_aboard_a_ship_in_sight(play, assets, full):  # noqa: F811
    """The party has won a frigate, or landed from its own: it stands beside
    it, sees it, and only water is left to look at. It is nobody in the way,
    so the party sails, sees the rest, and comes home."""
    on_ambrosia(play, (16, 57))
    play.party.dynamic_objects = [{"tile": "frigate", "x": 17, "y": 57}]
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(AMBROSIA)):
        x, y = i % 64, i // 64
        if not (22 <= x <= 29 and y >= 58):  # the strait between this water and the way out's
            chart._put(AMBROSIA, x, y, name)
    assert "frigate" in {f.name for f in look(play.sm).figures}
    JOBS["to_a_town"] = lambda order, sight, chart: Done() if sight.map_id == SOSARIA else enter(order, sight, chart) or Done()
    try:
        end, _ = run(play, ordered(chart, HOME))
    finally:
        del JOBS["to_a_town"]
    assert end == Done() and look(play.sm).map_id == SOSARIA


@pytest.mark.parametrize("seed", range(3))
def test_a_way_past_who_stood_there_is_not_taken_up_again(assets, full, seed):  # noqa: F811
    """Two dragons that never move stand on the way to the nearest square to
    look from, and a wall hides them one step off. Forgotten there, they had
    the party pace between two squares for ever: from (37,6) to (32,5), and
    from (37,5), with them in sight, to the pirate's ship. It remembers them,
    takes the ship, and comes home."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    on_ambrosia(play, (37, 6))
    monsters(play, ("dragon", 33, 5), ("dragon", 33, 6), ("pirate", 36, 11), ("pirate", 17, 58))
    play.party.members[0].keys = 2
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(AMBROSIA)):
        x, y = i % 64, i // 64
        if not (28 <= x <= 31 and y <= 9 or 22 <= x <= 29 and y >= 58):  # behind the dragons, and a strait on the way home
            chart._put(AMBROSIA, x, y, name)

    def well(_):
        for m in play.party.members:
            m.hp, m.max_hp, m.food = 950, 950, 150

    JOBS["to_a_town"] = lambda order, sight, chart: Done() if sight.map_id == SOSARIA else enter(order, sight, chart) or Done()
    try:
        hands = ordered(chart, HOME)
        hands._book.note_pirates(AMBROSIA, (), {(36, 11), (17, 58)})
        end, _ = run(play, hands, well, limit=2500)
    finally:
        del JOBS["to_a_town"]
    assert end == Done() and look(play.sm).map_id == SOSARIA


@pytest.mark.parametrize("seed", range(2))
def test_with_the_ship_on_the_wrong_water_it_goes_along_the_right_one(assets, full, seed):  # noqa: F811
    """Three whole games ended so: all looked over but what lies behind two
    dragons, the party's own ship in the north bay, and in the water of the
    way out a pirate it has never seen. It goes along that water till he is
    in sight, and wins his ship."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    on_ambrosia(play, (37, 5))
    monsters(play, ("dragon", 33, 5), ("dragon", 33, 6), ("pirate", 20, 55))
    play.party.dynamic_objects = [{"tile": "frigate", "x": 34, "y": 9}]
    play.party.members[0].keys = 2  # a door shuts that land
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(AMBROSIA)):
        if (i % 64, i // 64) not in {(x, y) for x in range(29, 33) for y in range(2, 7)}:
            chart._put(AMBROSIA, i % 64, i // 64, name)
    end, _ = homeward(play, chart, ships={(34, 9)})
    assert end == Done() and look(play.sm).map_id == SOSARIA


def test_with_no_pirate_on_all_its_shore_there_is_no_way(play, full):
    """It goes along the water once, ends by itself, and leaves the ship of the bay alone."""
    on_ambrosia(play, (24, 47))
    end, keys = homeward(play, full)
    assert end == Failed("no way") and 0 < len(keys) < 600


def test_who_stands_on_the_only_way_is_known_to_the_whole_errand(play, assets, full, monkeypatch):  # noqa: F811
    """One who never moves stands on the only way to the shore, out of sight
    from where the look round leads. Forgotten with each change of walk, he
    had the two take turns for ever. The party has seen him there: no way."""
    monkeypatch.setattr(type(play.screen), "_update_creatures", lambda *a, **k: None)
    on_ambrosia(play, (37, 5))
    monsters(play, ("skeleton", 49, 6))  # no shooter: one of those would be gone for (field_jobs.engage)
    play.party.members[0].keys = 2
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(AMBROSIA)):
        if (i % 64, i // 64) not in {(x, y) for x in (34, 35, 36) for y in (8, 9, 10)}:
            chart._put(AMBROSIA, i % 64, i // 64, name)
    end, keys = homeward(play, chart)
    assert end == Failed("no way") and 0 < len(keys) < 100


FOURTH = (45, 52)  # its shrine stands in a pocket that only the southern water leads to
POCKET = {  # by row, the columns of it that cannot be seen from the land around
    49: (45, 46), 50: (42, 49), 51: (41, 50), 52: (41, 52), 53: (39, 49), 54: (38, 47), 55: (37, 45),
    56: (37, 43), 57: (37, 41), 58: (37, 41), 59: (37, 41), 60: (37, 41), 61: (37, 40),
}  # fmt: skip


def but_the_pocket(assets, full):  # noqa: F811
    """What three whole games knew: all but what lies behind two dragons and that pocket."""
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(AMBROSIA)):
        x, y = i % 64, i // 64
        first, last = POCKET.get(y, (64, 0))
        if not first <= x <= last and not (29 <= x <= 32 and 2 <= y <= 6):
            chart._put(AMBROSIA, x, y, name)
    return chart


@pytest.mark.parametrize("seed", range(2))
def test_the_look_round_goes_along_a_water_for_its_pirate(assets, full, seed):  # noqa: F811
    """The fourth shrine is on no land it can walk to, and the pirate of the
    water before it was never in sight: it goes along that water till he is,
    wins his ship, and finds the shrine and its Card."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    on_ambrosia(play, (37, 5))
    monsters(play, ("dragon", 33, 5), ("dragon", 33, 6), ("pirate", 43, 60))
    play.party.members[0].keys = 2  # a door shuts that land
    known = {"love": [4, 36], "moons": [6, 6], "death": [55, 27]}
    order = Order("ambrosia", "card:sol", Spot(AMBROSIA, *LANDING), shrines=known)
    play.party.members[0].cards = [1, 0, 1, 1]  # all but Sol

    def well(_):
        for m in play.party.members:
            m.hp, m.max_hp, m.food = 950, 950, 150

    end, _ = run(play, ordered(but_the_pocket(assets, full), order), well)
    assert end == Done() and ["shrine:sol", AMBROSIA, *FOURTH, 0] in order.memory["found"]


@pytest.mark.parametrize("seed", range(2))
def test_a_shrine_with_no_way_by_land_is_gone_to_in_a_pirates_ship(assets, full, seed):  # noqa: F811
    """Where the whirlpool leaves the party on foot, two shrines it knows lie
    over water, and no pirate was ever in sight (seed 13's 61 trips): it goes
    along the waters that lead there till one is, and wins his ship."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    on_ambrosia(play)
    monsters(play, ("pirate", 43, 60))
    order = Order("ambrosia", "card:sol", Spot(AMBROSIA, *LANDING), shrines={"sol": [*FOURTH]})
    play.party.members[0].cards = [1, 0, 1, 1]  # all but Sol

    def well(_):
        for m in play.party.members:
            m.hp, m.max_hp, m.food = 950, 950, 150

    end, _ = run(play, ordered(full, order), well)
    assert end == Done() and (play.party.x, play.party.y) == FOURTH and "passed" not in order.memory


@pytest.mark.parametrize("seed", range(2))
@pytest.mark.parametrize("card, there", [("moons", (6, 6)), ("sol", FOURTH)])
def test_a_shrine_seen_over_water_and_not_known_which_is_gone_to_in_a_pirates_ship(assets, full, card, there, seed):  # noqa: F811
    """A shrine the party has seen and not entered, over water, is gone to as
    one it knows is (discovery seed 701's 71 trips): along the waters that
    lead there till a pirate is in sight, and in his ship."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    on_ambrosia(play)
    monsters(play, ("pirate", 43, 60), ("pirate", 28, 9))
    known = {c: [*at] for c, at in zip(CARD_SLOTS, CARD_SQUARES) if c != card}
    order = Order("ambrosia", f"card:{card}", Spot(AMBROSIA, *LANDING), shrines=known)
    play.party.members[0].cards = [int(c != card) for c in CARD_SLOTS]
    play.party.members[0].keys = 8  # doors shut the north bay and the shrine of Moons

    def well(_):
        for m in play.party.members:
            m.hp, m.max_hp, m.food = 950, 950, 150

    end, _ = run(play, ordered(full, order), well)
    assert end == Done() and [f"shrine:{card}", AMBROSIA, *there, 0] in order.memory["found"] and "passed" not in order.memory


def test_with_no_pirate_there_the_look_round_ends(play, assets, full):  # noqa: F811
    """It goes along the water once, and each square of it was in sight."""
    on_ambrosia(play, (44, 56))
    order = Order("ambrosia", "card:sol", Spot(AMBROSIA, *LANDING))
    chart = but_the_pocket(assets, full)
    JOBS["look_about"] = lambda order, sight, chart: look_round.about(order, sight, chart) or Done()
    try:
        end, keys = run(play, ordered(chart, replace(order, does="look_about")))
    finally:
        del JOBS["look_about"]
    assert end == Failed("no way") and 0 < len(keys) < 1000


def test_the_waters_behind_a_door_lead_on_only_with_a_key(assets, full):  # noqa: F811
    """The southern water's door is opened from the water of the way out."""
    chart, south, west = but_the_pocket(assets, full), (43, 60), next(iter(way_outs_water(full, AMBROSIA)))
    for x in range(37, 41):  # the row of the door
        chart._put(AMBROSIA, x, 61, full.tile(AMBROSIA, x, 61))
    goals = frozenset(look_round.frontier(chart, AMBROSIA, Transport.SHIP)) & chart.walks(AMBROSIA, {south}, Transport.SHIP)
    assert goals
    shut, opened = (waters_to(chart, AMBROSIA, goals, doors) for doors in (False, True))
    assert south in shut and west not in shut and {south, west} <= opened


def test_the_waters_that_lead_to_the_land_before_a_door_lead_on_with_a_key(full):  # noqa: F811
    """Moons' shrine stands behind a door, and the northern lake beyond it."""
    moons, lake = frozenset({(6, 6)}), (30, 10)
    assert lake not in waters_to(full, AMBROSIA, moons, False) and lake in waters_to(full, AMBROSIA, moons, True)


def homeward(play, chart, ships=()):
    """The errand home, with no pirate known; its fights are not what is looked at."""

    def well(_):
        for m in play.party.members:
            m.hp, m.max_hp, m.food = 950, 950, 150

    JOBS["to_a_town"] = lambda order, sight, chart: Done() if sight.map_id == SOSARIA else enter(order, sight, chart) or Done()
    try:
        hands = ordered(chart, HOME)
        hands._book.note_ships(AMBROSIA, (), ships)
        return run(play, hands, well)
    finally:
        del JOBS["to_a_town"]


def test_the_look_round_keeps_its_patience(play, assets, full):  # noqa: F811
    """The way out is asked for anew at each step; the walk that is on
    instead of it goes on."""
    on_ambrosia(play, SHRINE)
    play.party.members[0].keys = 2
    JOBS["to_a_town"] = enter
    try:
        hands = ordered(stranded(assets, full), HOME)
        run(play, hands, upto=1)
        go = hands._go
        run(play, hands, upto=3)
        assert hands._go is go
    finally:
        del JOBS["to_a_town"]


def test_with_nothing_left_to_look_at_there_is_no_way(play, full):
    on_ambrosia(play, SHRINE)
    way = enter(HOME, look(play.sm), full)
    assert way.goals == (WAY_OUT,) and way.instead.trip == "shore" and way.instead.instead is None
    JOBS["to_a_town"] = lambda order, sight, chart: enter(order, sight, chart) or Done()
    try:
        assert run(play, ordered(full, HOME)) == (Failed("no way"), [])
    finally:
        del JOBS["to_a_town"]


@pytest.mark.parametrize("seed", range(4))
def test_a_party_stranded_on_foot_comes_home(assets, full, seed):  # noqa: F811
    """With the game's own monsters, from the shrine, on foot: it looks
    round till it has a way to the way out, and wins a ship for it."""
    random.seed(seed)
    play = PlaySession(assets).start(party=_build_test_party())
    screen = play.screen
    screen.party.whirlpool_return, screen.map_id = START, AMBROSIA
    screen._load_world_map()
    play.party.x, play.party.y = SHRINE

    def well(_):  # its fights are not what is looked at
        for m in play.party.members:
            m.hp, m.food = m.max_hp, 150

    for m in play.party.members:
        m.character.level, m.character.max_hp, m.keys = 9, max_hp_at(9), 2
    JOBS["to_a_town"] = lambda order, sight, chart: Done() if sight.map_id == SOSARIA else enter(order, sight, chart) or Done()
    try:
        end, _ = run(play, ordered(stranded(assets, full), HOME), well, limit=3000)
    finally:
        del JOBS["to_a_town"]
    assert end == Done() and look(play.sm).map_id == SOSARIA


def test_a_rest_on_ambrosia_takes_four_times_the_turns():
    t = load()
    way = t.ways["rest_heal"]
    asked = Ask("hp", t.fit, "living")
    there = view(hp=(30, 150, 150, 150), food=(50,) * 4, at=Spot(SOSARIA, 44, 20))
    on = replace(there, at=Spot(AMBROSIA, *LANDING))
    assert t.rest_length(way, on, asked) == AGE_EVERY_OFF_SOSARIA * t.rest_length(way, there, asked) > 0


def test_the_wait_for_a_healers_magic_is_four_times_as_long_on_ambrosia():
    """Only a cast that heals has one, and a town's is priced as outside."""
    t = load()
    asked = Ask("hp", 100, "living")
    v = view(hp=(150, 30, 30, 30), food=(50,) * 4, at=Spot(SOSARIA, 44, 20))
    there = replace(v, members=(replace(v.members[0], mp=25, max_mp=25, can_heal=True), *v.members[1:]))
    on = replace(there, at=Spot(AMBROSIA, *LANDING))
    assert t.refills(t.ways["cast_heal"], on, asked) == AGE_EVERY_OFF_SOSARIA * t.refills(t.ways["cast_heal"], there, asked) > 0
    assert t.refills(t.ways["rest_heal"], on, asked) == t.refills(t.ways["cast_cure"], on, asked) == 0
