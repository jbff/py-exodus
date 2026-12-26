"""The map in the head (py_exodus/hands/chart.py) and the way over it
(route.py), held against the game's own maps and its rule for a step."""
import json
import math
import random

import pytest

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import SOSARIA, Transport
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, FOOD_TENTHS_PER_RATION
from py_exodus.hands import below
from py_exodus.hands.chart import BESIDE, SIZE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.fire import SHOT_COST
from py_exodus.hands.keyboard import press
from py_exodus.hands.route import _WARY, DOOR, Route, Ways, _toll, find, price
from py_exodus.lots import Lots
from py_exodus.screens.town import TownScreen
from py_exodus.ui.renderer import can_move_to
from py_exodus.world.dungeon import FOUNTAIN_TILES, GREMLINS_TAKE, MARK_TILES
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonMap, DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import ENTRY, first
from tests.test_game_loop import _build_test_party

BRITISH, EXODUS, BRITAIN, YEW, AMBROSIA = (MAP_NAME_TO_ID[name] for name in ("BRITISH", "EXODUS", "LCB", "YEW", "AMBROSIA"))
_DEFS = AssetManager()
_DEFS.load_definitions()
#: Every town and castle but Ambrosia: the maps' type says which are cities.
TOWNS = [m for m, land in sorted(_DEFS.map_defs.items()) if land.map_type == "city" and m != AMBROSIA]
EXPLORED = (SOSARIA, EXODUS, AMBROSIA)
STROLLED = [m for m in TOWNS if m != EXODUS]
EVERYWHERE = [(x, y) for y in range(SIZE) for x in range(SIZE)]


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture(scope="module")
def maps(assets):
    """The game's maps, with nobody in the way."""
    loaded = {m: load_map(m, assets) for m in range(14)}
    keepers = {m: {(n.x, n.y) for n in g.npcs if n.vendor} for m, g in loaded.items()}
    for game_map in loaded.values():
        game_map.npcs = []
    return loaded, keepers


@pytest.fixture(scope="module")
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def blank(assets):
    return Chart.blank(assets)


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    return session


def arrival(maps, map_id):
    return next((p.start_x, p.start_y) for p in maps[0][SOSARIA].portals if p.dest_map_id == map_id)


def town(play, map_id, at):
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=at[0], start_y=at[1])
    )
    return play.screen


def flood(game_map, start, craft=Transport.FOOT):
    """Steps to every square the game lets the party get to from ``start``
    without being taken elsewhere on the way."""
    wraps = game_map.border_behavior == "wrap"
    steps, queue = {start: 0}, [start]
    for x, y in queue:
        if (x, y) != start and ((not wraps and 0 in (x, y)) or game_map.get_tile(x, y).name == "moongate"):
            continue
        for dx, dy in BESIDE:
            to = (x + dx, y + dy)
            if wraps:
                to = to[0] % SIZE, to[1] % SIZE
            if to not in steps and game_map.get_tile(*to) and can_move_to(game_map, *to, craft):
                steps[to] = steps[x, y] + 1
                queue.append(to)
    return steps


def known(chart, map_id):
    return {at for at in EVERYWHERE if chart.tile(map_id, *at) is not None}


# --- the way, over a whole map -------------------------------------------------


@pytest.mark.parametrize("map_id, craft, start", [
    (SOSARIA, "foot", (45, 19)),
    (SOSARIA, "horse", (45, 19)),
    (SOSARIA, "ship", (0, 0)),
    (AMBROSIA, "foot", (32, 54)),
    *((m, "foot", None) for m in TOWNS),
])
def test_a_way_is_found_wherever_the_game_lets_one_walk_and_nowhere_else(full, maps, map_id, craft, start):
    game_map = maps[0][map_id]
    start = start or arrival(maps, map_id)
    reached = flood(game_map, start, Transport(craft))
    assert len(reached) > 100
    goals = random.Random(map_id).sample(EVERYWHERE, 120)
    found = 0
    for goal in goals:
        route = find(full, map_id, start, [goal], craft=craft)
        assert (route is not None) == (goal in reached), goal
        if route is None:
            continue
        found += 1
        at = start
        for x, y in route.squares:
            assert (abs(x - at[0]) % (SIZE - 2)) + (abs(y - at[1]) % (SIZE - 2)) == 1
            assert can_move_to(game_map, x, y, Transport(craft))
            at = x, y
        assert at == goal
        lava = sum(game_map.get_tile(*s).burns for s in route.squares)
        assert route.steps == len(route.squares) + 9 * lava
        if not any(t.burns for t in game_map.tiles):
            assert route.steps == reached[goal]
    assert found > 10


def test_the_way_over_the_edge_of_sosaria_is_found_when_shorter(full, maps):
    world = maps[0][SOSARIA]
    y = next(y for y in range(SIZE) if all(can_move_to(world, x, y) for x in (0, 63)))
    assert find(full, SOSARIA, (0, y), [(63, y)]) == Route(((63, y),), 1)
    x = next(x for x in range(SIZE) if all(can_move_to(world, x, y) for y in (0, 63)))
    assert find(full, SOSARIA, (x, 63), [(x, 0)]) == Route(((x, 0),), 1)


def test_towns_do_not_wrap(full):
    route = find(full, BRITAIN, (1, 32), [(63, 32)])
    assert route.steps >= 62


def test_at_the_goal_there_is_nothing_to_walk(full):
    assert find(full, SOSARIA, (45, 19), [(45, 19), (46, 19)]) == Route((), 0)


def test_the_nearest_of_several_goals(full):
    assert find(full, SOSARIA, (45, 19), [(34, 16), (46, 19)]) == Route(((46, 19),), 1)


def test_the_same_question_has_the_same_answer(full):
    goals = [(34, 16), (30, 2), (46, 7)]
    first = find(full, SOSARIA, (44, 22), goals)
    assert first and first.steps > 5
    assert first == find(full, SOSARIA, (44, 22), goals[::-1]) == find(full, SOSARIA, (44, 22), frozenset(goals))


def test_across_sosaria_hardly_a_square_is_looked_at_twice(full, maps, monkeypatch):
    """That is what keeps it fast. Only walls are, from more than one side."""
    reached = flood(maps[0][SOSARIA], (45, 19))
    looked = []
    monkeypatch.setattr("py_exodus.hands.route._toll", lambda *a: looked.append(a) or _toll(*a))
    for goal in (max(reached, key=reached.get), (30, 2)):  # the second can't be walked to
        looked.clear()
        found = find(full, SOSARIA, (45, 19), [goal])
        assert (found is None) == (goal not in reached)
        assert len(looked) < 2 * len(reached)
    assert (30, 2) not in reached


@pytest.mark.parametrize("map_id, start, terms", [
    (SOSARIA, (45, 19), {}),
    (SOSARIA, (45, 19), {"ships": frozenset({(41, 21), (43, 40)}), "fire": frozenset((x, 21) for x in range(SIZE))}),
    (BRITISH, (30, 18), {"keys": 2}),
    (AMBROSIA, (32, 54), {"wary": frozenset({(32, 50), (33, 50)})}),
])
def test_ways_gone_on_with_are_those_looked_for_alone(full, map_id, start, terms):
    """Whatever was asked of them before, and in whatever order: near and
    far, over the edge, on a gate, nowhere, one of several, and once more."""
    draw = random.Random(3)
    asked = [draw.sample(EVERYWHERE, draw.choice((1, 1, 3))) for _ in range(60)]
    asked += [full.ways_out(map_id), [start], [(-1, 30)], [], *asked[:5]]
    ways = Ways(full, map_id, start, **terms)
    found = [ways.to(goals) for goals in asked]
    assert found == [find(full, map_id, start, goals, **terms) for goals in asked]
    assert None in found and len(set(found)) > 5


@pytest.mark.parametrize("number", [None, 7])
def test_one_search_finds_the_ways_to_all_the_last_squares(assets, number):
    """Each is the way that is found with the others walled off: none leads
    over another, and of ways as good as each other it is the same one."""
    full, start = Chart.full(assets), (45, 19)
    full.lots = Lots(number)
    near = sorted(full.walks(SOSARIA, {start}, Transport.FOOT) - {start})
    last = frozenset(random.Random(3).sample(near, 40))
    ways = Ways(full, SOSARIA, start, last=last)
    found = {at: ways.to([at]) for at in last}
    assert found == {at: find(full, SOSARIA, start, [at], blocked=last - {at}) for at in last}
    assert any(found[at] != find(full, SOSARIA, start, [at]) for at in last)  # one lies in the way of another


def test_a_way_is_by_the_map_as_it_is_known_now(blank):
    """What was worked out for the map as it was is no use once a square changes."""
    for x in range(5, 9):
        blank._put(BRITISH, x, 5, "grass")
    assert find(blank, BRITISH, (5, 5), [(8, 5)]).steps == 3
    blank._put(BRITISH, 7, 5, "locked_door")
    assert find(blank, BRITISH, (5, 5), [(8, 5)]) is None
    assert find(blank, BRITISH, (5, 5), [(8, 5)], keys=1).steps == DOOR + 2
    blank._put(BRITISH, 7, 5, "lava")
    assert find(blank, BRITISH, (5, 5), [(8, 5)], keys=1).steps == _WARY + 2
    assert price(blank, BRITISH, ((6, 5), (7, 5), (8, 5))) == _WARY + 2


def test_a_pen_and_a_yell_are_by_the_map_as_it_is_known_now(blank):
    for x, name in ((10, "grass"), (11, "A"), (12, "floor")):
        blank._put(BRITISH, x, 5, name)
    assert blank.pen(BRITISH, (10, 5)) == {(12, 5)}
    blank._put(BRITISH, 13, 5, "floor")
    assert blank.pen(BRITISH, (10, 5)) == {(12, 5), (13, 5)}
    assert blank.yells(SOSARIA) == {}
    blank._put(SOSARIA, 10, 20, "snake1")
    assert blank.yells(SOSARIA)


def test_the_land_is_read_anew_when_a_square_changes(blank):
    blank._put(BRITISH, 5, 5, "grass")
    land = blank.land(BRITISH)
    blank._put(BRITISH, 5, 5, "grass")
    assert blank.land(BRITISH) is land
    blank._put(BRITISH, 5, 5, "floor")
    assert blank.land(BRITISH)[5 * SIZE + 5] == "floor" and land[5 * SIZE + 5] == "grass"


# --- squares to keep off -------------------------------------------------------


def open_ground(game_map, wide=15, high=15):
    """The corner of a patch of Sosaria or a town with nothing in it but grass and brush."""
    for y in range(1, SIZE - high):
        for x in range(1, SIZE - wide):
            if all(
                game_map.get_tile(x + dx, y + dy).name in ("grass", "brush")
                for dx in range(wide) for dy in range(high)
            ):
                return x, y
    raise AssertionError("no open ground")


#: The longest line that is still walked round: the way round is 2 * reach + 2 steps more.
LONGEST_AROUND = (_WARY - 3) // 2


@pytest.mark.parametrize("reach, around", [(1, True), (LONGEST_AROUND, True), (LONGEST_AROUND + 1, False)])
def test_wary_squares_are_walked_around_when_it_is_under_the_wary_steps_more(full, maps, reach, around):
    """A line of them, ``reach`` squares each way: the way around is 2 * reach + 2 steps more."""
    map_id = next(m for m in STROLLED if _has_open_ground(maps[0][m]))
    x, y = open_ground(maps[0][map_id])
    line = frozenset((x + 7, y + 7 + d) for d in range(-reach, reach + 1))
    start, goal = (x + 6, y + 7), (x + 8, y + 7)
    route = find(full, map_id, start, [goal], wary=line)
    assert (not line & set(route.squares)) is around
    assert route.steps == (2 + 2 * (reach + 1) if around else _WARY + 1)


def test_a_way_chosen_is_priced_as_it_was_found(full):
    """With squares to keep off and under fire on it, and a locked door."""
    route = find(full, SOSARIA, (45, 19), [(45, 30)])
    wary, fire = {route.squares[1]}, set(route.squares[2:5])
    assert price(full, SOSARIA, route.squares) == route.steps
    assert price(full, SOSARIA, route.squares, wary=wary, fire=fire) == route.steps + _WARY - 1 + 3 * SHOT_COST
    found = find(full, SOSARIA, (45, 19), [(45, 30)], wary=wary, fire=fire)
    assert price(full, SOSARIA, found.squares, wary=wary, fire=fire) == found.steps
    door = find(full, BRITISH, (30, 18), [(24, 9)], keys=2)
    assert price(full, BRITISH, door.squares) == door.steps > 2 * DOOR
    assert price(full, SOSARIA, ((42, 41), (42, 40))) == math.inf  # over water


def _has_open_ground(game_map):
    try:
        return bool(open_ground(game_map))
    except AssertionError:
        return False


def test_blocked_squares_are_walls(full):
    assert find(full, BRITAIN, (1, 32), [(3, 32)]).squares == ((2, 32), (3, 32))
    around = find(full, BRITAIN, (1, 32), [(3, 32)], blocked={(2, 32)})
    assert (2, 32) not in around.squares and around.squares[-1] == (3, 32)
    assert find(full, BRITAIN, (1, 32), [(3, 32)], blocked={(3, 32)}) is None


def test_lava_is_crossed_only_when_it_saves_ten_steps(full, maps):
    """Two squares with one of lava between them."""
    for map_id in (SOSARIA, BRITISH, EXODUS, YEW):
        game_map = maps[0][map_id]
        for x, y in EVERYWHERE:
            ends = (x - 1, y), (x + 1, y)
            if not (2 < x < 61 and game_map.get_tile(x, y).burns):
                continue
            if any(not can_move_to(game_map, *e) or game_map.get_tile(*e).burns for e in ends):
                continue
            around = find(full, map_id, ends[0], [ends[1]], blocked={(x, y)})
            route = find(full, map_id, ends[0], [ends[1]])
            assert route.steps == min(_WARY + 1, around.steps if around else _WARY + 1)
            return
    raise AssertionError("no such lava")


def test_a_force_field_is_a_wall(full, maps):
    fields = [at for at in EVERYWHERE if maps[0][EXODUS].get_tile(*at).name == "energy_field"]
    assert fields
    for x, y in fields:
        assert find(full, EXODUS, (x, y + 1), [(x, y)]) is None


@pytest.mark.parametrize("dx, dy, through", [(1, 0, True), (-1, 0, True), (0, 1, False), (0, -1, False)])
def test_a_locked_door_is_stepped_onto_only_from_the_west_or_the_east(blank, dx, dy, through):
    for step, name in ((-1, "grass"), (0, "locked_door"), (1, "grass")):
        blank._put(BRITAIN, 30 + step * dx, 30 + step * dy, name)
    start, goal = (30 - dx, 30 - dy), (30 + dx, 30 + dy)
    assert find(blank, BRITAIN, start, [goal]) is None
    way = find(blank, BRITAIN, start, [goal], keys=1)
    assert way == (Route(((30, 30), goal), DOOR + 1) if through else None)


def test_a_monster_beside_a_door_makes_it_no_cheaper(blank):
    for x, name in ((29, "grass"), (30, "locked_door")):
        blank._put(BRITAIN, x, 30, name)
    assert find(blank, BRITAIN, (29, 30), [(30, 30)], wary={(30, 30)}, keys=1).steps == DOOR


@pytest.mark.parametrize("keys, around, steps", [(1, False, None), (2, False, 2 * DOOR + 2), (2, True, 6)])
def test_two_doors_take_two_keys_if_there_is_no_way_around(blank, keys, around, steps):
    doors = {30: "locked_door", 32: "locked_door"}
    for x in range(29, 34):
        blank._put(BRITAIN, x, 30, doors.get(x, "grass"))
        if around:
            blank._put(BRITAIN, x, 31, "grass")
    way = find(blank, BRITAIN, (29, 30), [(33, 30)], keys=keys)
    assert (way and way.steps) == steps


def test_an_open_door_is_left_to_any_side(blank):
    for x, y, name in ((29, 30, "grass"), (30, 30, "locked_door"), (30, 29, "grass")):
        blank._put(BRITAIN, x, y, name)
    assert find(blank, BRITAIN, (29, 30), [(30, 29)], keys=1) == Route(((30, 30), (30, 29)), DOOR + 1)


def test_portals_can_be_walked_over(full, play):
    """Only E enters them."""
    assert full.tile(SOSARIA, 34, 16) == "towne"
    assert find(full, SOSARIA, (33, 16), [(35, 16)]) == Route(((34, 16), (35, 16)), 2)
    play.party.x, play.party.y = 33, 16
    press(play.sm, "right")
    sight = look(play.sm)
    assert (sight.place, sight.x, sight.y) == ("surface", 34, 16)


# --- what takes the party away ------------------------------------------------


def test_a_towns_edge_is_no_way_through_but_can_be_the_goal(full):
    shut = {(x, 31) for x in range(1, 6)}
    route = find(full, BRITAIN, (1, 32), [(1, 30)], blocked=shut)
    assert len(route.squares) > 4 and all(x and y for x, y in route.squares)
    assert find(full, BRITAIN, (1, 32), [(0, 32)]) == Route(((0, 32),), 1)
    assert find(full, BRITISH, (32, 62), [(32, 64)]) == Route(((32, 63), (32, 64)), 2)
    assert find(full, SOSARIA, (45, 19), [(45, 64), (46, 19)]).squares == ((46, 19),)


@pytest.mark.parametrize("map_id, at, key, leaves", [
    (BRITAIN, (1, 32), "left", True),
    (BRITISH, (32, 62), "down", False),  # the last row is still the town
    (BRITISH, (32, 63), "down", True),
])
def test_where_the_game_lets_a_party_out_of_a_town(play, map_id, at, key, leaves):
    town(play, map_id, at)
    press(play.sm, key)
    for _ in range(60):
        play.sm.update(1 / 60)
    assert (look(play.sm).place == "surface") is leaves


def test_a_castles_gate_is_no_way_through_but_can_be_the_goal(full, maps):
    tried = 0
    for map_id in (BRITISH, EXODUS):
        game_map = maps[0][map_id]
        for x, y in EVERYWHERE:
            if game_map.get_tile(x, y).name != "moongate":
                continue
            ends = [(x + dx, y + dy) for dx, dy in BESIDE if can_move_to(game_map, x + dx, y + dy)]
            for end in ends:
                assert find(full, map_id, end, [(x, y)]).steps == 1
                for other in ends:
                    route = find(full, map_id, end, [other])
                    assert route is None or (x, y) not in route.squares
                    tried += other != end
    assert tried


# --- what is known -------------------------------------------------------------


def test_walkthrough_knows_every_square(full, maps):
    for map_id, game_map in maps[0].items():
        assert (game_map.width, game_map.height) == (SIZE, SIZE)
        for x, y in EVERYWHERE:
            name = game_map.get_tile(x, y).name
            assert full.tile(map_id, x, y) == ("floor" if name == "chest" else name)


def test_off_the_map_nothing_is_known_but_sosaria_goes_round(full):
    assert full.tile(BRITAIN, -1, 0) is None and full.tile(BRITAIN, 0, 64) is None
    assert full.tile(SOSARIA, 45 + 64, 18 - 64) == "castle"
    assert full.tile(14, 1, 1) is None


def test_a_blank_chart_knows_no_way_through_what_was_never_seen(blank, play):
    assert not known(blank, SOSARIA)
    assert find(blank, SOSARIA, (45, 19), [(46, 19)]) is None
    blank.note(look(play.sm))
    assert find(blank, SOSARIA, (45, 19), [(46, 19)]).steps == 1
    assert find(blank, SOSARIA, (45, 19), [(34, 16)]) is None


@pytest.mark.parametrize("map_id", STROLLED)
def test_entering_gives_what_can_be_strolled_to_and_no_more(blank, maps, map_id):
    (grids, keepers), start = maps, arrival(maps, map_id)
    game_map = grids[map_id]
    strolled = flood(game_map, start)
    blank.enter(map_id)
    have = known(blank, map_id)
    assert strolled.keys() <= have
    beside = {(x + dx, y + dy) for x, y in strolled for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    assert have <= beside | keepers[map_id]
    for x, y in have:
        name = game_map.get_tile(x, y).name
        assert blank.tile(map_id, x, y) == ("floor" if name == "chest" else name)


def test_the_shopkeepers_behind_their_counters(blank, maps):
    for map_id in STROLLED:
        blank.enter(map_id)
    missing = {(m, at) for m in STROLLED for at in maps[1][m] if blank.tile(m, *at) is None}
    # The castle's oracle and Death Gulch's pub and grocer are behind locked doors.
    assert missing == {(BRITISH, (20, 44)), (10, (52, 30)), (10, (52, 35))}


def test_yew_is_all_known_but_what_cannot_be_walked_to(blank, maps):
    blank.enter(YEW)
    walks = flood(maps[0][YEW], arrival(maps, YEW))
    assert len(walks) > 3800 and walks.keys() <= known(blank, YEW)
    assert not known(blank, BRITAIN)


@pytest.mark.parametrize("map_id", EXPLORED)
def test_entering_gives_nothing_where_one_must_explore(blank, map_id):
    blank.enter(map_id)
    assert not known(blank, map_id)


def test_arriving_in_the_castle_of_death_gives_what_is_in_sight(blank, play, maps):
    town(play, EXODUS, arrival(maps, EXODUS))
    sight = look(play.sm)
    blank.enter(EXODUS)
    blank.note(sight)
    assert known(blank, EXODUS) == {at for at, name in sight.seen.items() if name != "chest"}
    assert len(known(blank, EXODUS)) > 20


def test_arriving_in_ambrosia_gives_what_is_in_sight(blank, play):
    world = play.screen
    world.map_id = AMBROSIA
    world._load_world_map()
    play.party.x, play.party.y = 32, 54
    sight = look(play.sm)
    blank.enter(AMBROSIA)
    blank.note(sight)
    assert sight.map_id == AMBROSIA and known(blank, AMBROSIA) == set(sight.seen)


def unlock(play, map_id, door, start):
    """Open a door from ``start``, west or east of it, with the game's own
    keys, and step into it."""
    screen = town(play, map_id, start)
    screen.game_map.npcs = []
    play.party.members[0].keys = 1
    way = "right" if start[0] < door[0] else "left"
    for key in ("u", "1", way, way):
        press(play.sm, key)
    assert (screen.avatar_x, screen.avatar_y) == door


def test_lord_britishs_oracle_is_known_once_its_door_is_open_and_it_is_seen(blank, play, maps):
    game_map, oracle, door = maps[0][BRITISH], (20, 44), (28, 18)
    blank.enter(BRITISH)
    assert blank.tile(BRITISH, *door) == "locked_door"
    assert blank.tile(BRITISH, *oracle) is None
    unlock(play, BRITISH, door, (29, 18))
    blank.note(look(play.sm))
    assert blank.tile(BRITISH, *oracle) is None
    for at in flood(game_map, (27, 18)):
        play.screen.avatar_x, play.screen.avatar_y = at
        blank.note(look(play.sm))
    assert blank.tile(BRITISH, *oracle) == "floor"


def test_a_room_is_learned_by_sight_once_its_door_is_open(blank, play, maps):
    game_map = maps[0][BRITISH]
    strolled = flood(game_map, arrival(maps, BRITISH))
    door = next(
        (x, y) for x, y in EVERYWHERE
        if game_map.get_tile(x, y).name == "locked_door" and (x - 1, y) in strolled and (x + 1, y) not in strolled
    )
    west, east = (door[0] - 1, door[1]), (door[0] + 1, door[1])
    blank.enter(BRITISH)
    assert blank.tile(BRITISH, *door) == "locked_door" and blank.tile(BRITISH, *east) is None
    assert find(blank, BRITISH, west, [door]) is None
    unlock(play, BRITISH, door, west)
    blank.note(look(play.sm))
    assert find(blank, BRITISH, west, [east]).squares == (door, east)

    blank.enter(BRITISH)  # another visit: the door is locked again, the room not forgotten
    assert blank.tile(BRITISH, *door) == "locked_door" and blank.tile(BRITISH, *east) is not None
    assert find(blank, BRITISH, west, [east]) is None


# --- behind the counters -----------------------------------------------------------


def test_every_keeper_is_in_the_pen_of_their_stands(full, maps, assets):
    """And nobody else's keeper is, nor the street."""
    served = set()
    for map_id in STROLLED:
        game_map = maps[0][map_id]
        keepers = {(n.x, n.y): n.vendor.vendor_type for n in load_map(map_id, assets).npcs if n.vendor}
        street = flood(game_map, arrival(maps, map_id)).keys()
        for keeper, kind in keepers.items():
            stands = [at for at in full.stands(map_id, keeper) if at in street]
            for stand in stands:
                pen = full.pen(map_id, stand)
                assert keeper in pen and not pen & street, (map_id, keeper)
                assert {keepers[at] for at in keepers if at in pen} == {kind}, (map_id, keeper)
                served.add((map_id, kind))
    grocers, smiths, healers = ({m for m, kind in served if kind in kinds} for kinds in (
        ["FOOD"], ["WEAPON", "ARMOR"], ["HEALER"]))
    assert {3, 4, 5, 6, 9} <= grocers and {3, 6, 8, 9} <= smiths and {1, 4, 5} <= healers
    assert (6, "GUILDITEM") in served


def test_whoever_is_across_the_counter_can_be_talked_to(full, play, assets):
    """By the game's own T, from each stand to each square of a pen."""
    screen = town(play, YEW, (31, 17))
    keeper = next(n for n in screen.game_map.npcs if n.vendor and n.vendor.vendor_type == "FOOD")
    screen.game_map.npcs = [keeper]
    for at in full.pen(YEW, (31, 17)):
        for stand in full.stands(YEW, at):
            keeper.x, keeper.y = at
            screen.avatar_x, screen.avatar_y = stand
            dx, dy = at[0] - stand[0], at[1] - stand[1]
            for key in ("t", "1", {(0, -2): "up", (0, 2): "down", (2, 0): "right", (-2, 0): "left"}[dx, dy]):
                press(play.sm, key)
            assert look(play.sm).question == "shop:rations"
            press(play.sm, "escape")


def test_a_sign_in_the_street_has_no_pen_behind_it(full):
    """Moon's grocer has the counter on one side of the stand and a sign on
    the other."""
    assert full.stands(5, (16, 49)) == ((16, 47), (16, 51))
    assert full.pen(5, (16, 49)) == {(x, 51) for x in range(15, 23)}
    assert full.pen(5, (16, 47)) == frozenset() == full.pen(5, (40, 40))


# --- what is not land -----------------------------------------------------------


def test_a_moongate_is_not_land(blank, assets, play):
    full = Chart.full(assets)
    world = play.screen
    gate = world.game_map.moongates[0]
    at = gate.x, gate.y
    play.party.x, play.party.y = (gate.x + 1) % SIZE, gate.y
    world.moon_phase = gate.phase * 3
    sight = look(play.sm)
    assert sight.seen[at] == "moongate"
    ground = full.tile(SOSARIA, *at)
    for chart in (blank, full):
        chart.note(sight)
    assert blank.tile(SOSARIA, *at) is None and full.tile(SOSARIA, *at) == ground != "moongate"
    world.moon_phase = (gate.phase + 1) % 8 * 3
    blank.note(look(play.sm))
    assert blank.tile(SOSARIA, *at) == ground


def test_a_castles_gate_is_land(blank, play, maps):
    """It stands there always, and is worth knowing of."""
    gate = next(at for at in EVERYWHERE if maps[0][EXODUS].get_tile(*at).name == "moongate")
    town(play, EXODUS, (gate[0], gate[1] + 1))
    blank.note(look(play.sm))
    assert blank.tile(EXODUS, *gate) == "moongate"


def test_a_dropped_chest_is_not_land(blank, assets, play):
    """Where the land under it is known, a chest leaves it as it is. On a
    square never seen it is known as a chest till it is opened (stage 7: a
    chest in a forest kept the square beside it frontier for ever)."""
    full = Chart.full(assets)
    play.party.dynamic_objects = [{"tile": "chest", "x": 46, "y": 20}]
    sight = look(play.sm)
    assert sight.seen[46, 20] == "chest"
    ground = full.tile(SOSARIA, 46, 20)
    for chart in (blank, full):
        chart.note(sight)
    assert blank.tile(SOSARIA, 46, 20) == "chest" and full.tile(SOSARIA, 46, 20) == ground != "chest"


def test_people_and_monsters_leave_no_mark(blank, full, play):
    play.screen.creatures = [{"name": "Orc", "tile": "orc", "tile_name": "orc", "x": 46, "y": 20}]
    blank.note(look(play.sm))
    assert blank.tile(SOSARIA, 46, 20) == full.tile(SOSARIA, 46, 20)


# --- kept with the game ----------------------------------------------------------


def test_a_chart_survives_a_save(blank, assets, play):
    blank.enter(YEW)
    blank.note(look(play.sm))
    back = Chart.from_dict(json.loads(json.dumps(blank.to_dict())), assets)
    for map_id in range(14):
        assert [back.tile(map_id, *at) for at in EVERYWHERE] == [blank.tile(map_id, *at) for at in EVERYWHERE]
    assert known(back, YEW) and known(back, SOSARIA)


def test_charts_share_nothing(assets, play):
    one, other = Chart.blank(assets), Chart.blank(assets)
    one.note(look(play.sm))
    assert known(one, SOSARIA) and not known(other, SOSARIA)


def test_a_chart_needs_no_assets_given():
    assert Chart.full().tile(SOSARIA, 45, 18) == "castle"
    assert Chart.blank().tile(SOSARIA, 45, 18) is None


# --- below ground (below.py) -------------------------------------------------------

PERINIAN, DARDIN = MAP_NAME_TO_ID["PERINIAN"], MAP_NAME_TO_ID["DARDIN"]
ROD = first("rod:kings", "PERINIAN")[1:]  # Perinian's level 1
FOUNTAIN = first("fountain:heal", "PERINIAN", 1)[1:]  # the healing one, on level 2
GREMLIN_COST = 1 + GREMLINS_TAKE * FOOD_TENTHS_PER_RATION * AGE_EVERY_OFF_SOSARIA // 4  # four members


@pytest.fixture
def members(play):
    return look(play.sm).members


def keyed(levels, map_id, start, route):
    """The key of each step of the route."""
    places = (start, *route.squares)
    return [below.key(levels, map_id, at, to) for at, to in zip(places, places[1:])]


def crossed(levels, map_id, route, tile):
    """The squares of that tile the route steps onto."""
    return {(x, y) for x, y, z, _ in route.squares if levels.tile(map_id, z, x, y) == tile}


def cost(levels, map_id, start, route, members):
    """A key a turn, what each square stepped onto may take, and the wind's
    turns once for each stretch of wind entered."""
    places = (start, *route.squares)
    turns = 0
    for at, to in zip(places, places[1:]):
        turns += 1
        if at[:2] != to[:2]:
            turns += levels.step_cost(map_id, to[2], to[0], to[1], members) - 1
            wind = [levels.tile(map_id, to[2], *p[:2]) == DungeonTile.WIND_TRAP for p in (at, to)]
            turns += below.WIND * (wind == [False, True])
    return turns


def test_a_step_below_is_one_key_and_one_turn(full, members):
    """Forward, backward, a turn; only a wall is shut; a level goes round."""
    levels = full.levels
    x, y, z, facing = ENTRY
    assert dict(below.steps(levels, PERINIAN, ENTRY)) == {
        "up": (x + 1, y, z, facing), "left": (x, y, z, "north"), "right": (x, y, z, "south"), "k": (x, y, below.ABOVE, facing),
    }  # fmt: skip
    assert dict(below.steps(levels, PERINIAN, (15, 1, 0, "south")))["up"] == (15, 2, 0, "south")
    assert "up" not in dict(below.steps(levels, PERINIAN, (*ROD, "east")))  # a wall
    assert dict(below.steps(levels, DARDIN, (3, 0, 3, "north")))["up"] == (3, 15, 3, "north")  # round the edge
    assert dict(below.steps(levels, PERINIAN, (x + 1, y, z, "west")))["down"] == (x + 2, y, z, "west")  # backward, facing kept
    assert not list(below.steps(levels, PERINIAN, (x, y, below.ABOVE, facing)))  # out: Sosaria
    rod = below.find(levels, PERINIAN, ENTRY, [ROD], members)
    assert rod.steps == len(rod.squares) == 29 and rod.squares[-1][:3] == ROD  # 24 squares and the turns
    assert below.find(levels, PERINIAN, ENTRY, [(0, 0, 0)], members) is None  # inside a wall
    assert below.find(levels, PERINIAN, ENTRY, [ROD], members) == rod  # the same one every time


def test_no_turn_planned_on_a_door(full, members):
    """To every rod and fountain of every dungeon, from its entry."""
    levels, doors = full.levels, 0
    for map_id in range(PERINIAN, PERINIAN + 7):
        goals = [
            (x, y, z) for z in range(DungeonMap.levels) for y in range(DungeonMap.height) for x in range(DungeonMap.width)
            if levels.tile(map_id, z, x, y) in MARK_TILES | FOUNTAIN_TILES
        ]  # fmt: skip
        for goal in goals:
            route = below.find(levels, map_id, ENTRY, [goal], members)
            if route is None:
                continue
            places = (ENTRY, *route.squares)
            for at, key in zip(places, keyed(levels, map_id, ENTRY, route)):
                on_door = levels.is_door(map_id, at[2], *at[:2])
                doors += on_door
                assert key and not (on_door and key in ("left", "right")), (map_id, goal, at)
    assert doors > 100
    # On a door, whichever way the party came onto it: no turn there; it
    # steps on through, or backs out.
    door = (12, 1, 0)
    assert levels.is_door(PERINIAN, 0, 12, 1)
    first = {}
    for facing in ("east", "west"):
        assert {key for key, _ in below.steps(levels, PERINIAN, (*door, facing))} == {"up", "down"}
        route = below.find(levels, PERINIAN, (*door, facing), [ROD], members)
        first[facing] = keyed(levels, PERINIAN, (*door, facing), route)[0]
    assert first == {"east": "up", "west": "down"}


def test_ladders_join_levels(full, members):
    """D on a ladder down, K on one up, on the same square of the next level."""
    levels = full.levels
    fountain = FOUNTAIN
    down = below.find(levels, PERINIAN, ENTRY, [fountain], members)
    keys = keyed(levels, PERINIAN, ENTRY, down)
    assert keys.count("d") == 1 and "k" not in keys and down.steps == len(keys)
    at, to = next((at, to) for at, to in zip((ENTRY, *down.squares), down.squares) if at[2] != to[2])
    assert at[:2] == to[:2] and (at[2], to[2]) == (0, 1) and "down" in levels.ladder(PERINIAN, 0, *at[:2])
    up = below.find(levels, PERINIAN, (*fountain, "east"), [ROD], members)
    assert keyed(levels, PERINIAN, (*fountain, "east"), up).count("k") == 1
    # The way out: K on an up ladder of the top level, to one level above it.
    assert below.way_out(levels, PERINIAN) == ((*ENTRY[:2], below.ABOVE),)
    out = below.find(levels, PERINIAN, (*fountain, "east"), below.way_out(levels, PERINIAN), members)
    assert keyed(levels, PERINIAN, (*fountain, "east"), out)[-1] == "k" and out.squares[-2][:3] == ENTRY[:3]
    assert below.find(levels, PERINIAN, ENTRY, below.way_out(levels, PERINIAN), members).squares == ((*ENTRY[:2], below.ABOVE, ENTRY[3]),)
    # No ladder leads below the last level.
    assert all(z < DungeonMap.levels for route in (down, up, out) for _, _, z, _ in route.squares)
    # In discovery nothing is known: no way, not even out.
    assert below.find(Chart.blank().levels, PERINIAN, ENTRY, [fountain], members) is None
    assert below.way_out(Chart.blank().levels, PERINIAN) == ()


def test_a_trap_costs_and_is_never_a_wall(full, members):
    levels, trap = full.levels, DungeonTile.PIT_TRAP
    # Perinian's level 8: a way round two traps is four keys longer, and taken.
    start, goal = (3, 1, 7, "east"), (7, 15, 7)
    round_them = below.find(levels, PERINIAN, start, [goal], members)
    assert not crossed(levels, PERINIAN, round_them, trap) and round_them.steps == len(round_them.squares) == 24
    # Its level 4: the only way crosses three, and the route goes through.
    start, goal = (6, 1, 3, "east"), (6, 15, 3)
    through = below.find(levels, PERINIAN, start, [goal], members)
    assert len(crossed(levels, PERINIAN, through, trap)) == 3
    assert through.steps == cost(levels, PERINIAN, start, through, members) > 3 * levels.step_cost(PERINIAN, 3, 5, 1, members)
    # A sprung trap is floor for the visit, and costs a turn.
    assert levels.step_cost(PERINIAN, 3, 5, 1, members) > 100
    for x, y in crossed(levels, PERINIAN, through, trap):
        levels._visit[PERINIAN, 3, x, y] = DungeonTile.NOTHING
        levels._changed((PERINIAN, 3, x, y))
    again = below.find(levels, PERINIAN, start, [goal], members)
    levels.enter()
    assert again.squares == through.squares and again.steps < through.steps - 300


def test_gremlins_round_when_cheaper_through_when_not(full, members):
    levels, gremlins = full.levels, DungeonTile.GREMLINS
    # Dardin's level 1: two keys more go round two of them.
    start, goal = (11, 5, 0, "east"), (6, 11, 0)
    around = below.find(levels, DARDIN, start, [goal], members)
    assert not crossed(levels, DARDIN, around, gremlins) and around.steps == len(around.squares) == 16
    # Perinian's level 4: no way but through three, which cost more than any walk round would.
    start, goal = (10, 1, 3, "east"), (6, 1, 3)
    through = below.find(levels, PERINIAN, start, [goal], members)
    assert crossed(levels, PERINIAN, through, gremlins) == {(10, 2), (10, 3), (10, 4)}
    assert through.steps == cost(levels, PERINIAN, start, through, members) > 3 * (GREMLIN_COST - 1)
    # As few as can be: each costs what a thousand turns eat.
    assert levels.step_cost(PERINIAN, 3, 10, 2, members) == GREMLIN_COST


def test_a_wind_costs_eight_turns_once_a_stretch(full, members):
    levels, wind = full.levels, DungeonTile.WIND_TRAP
    # Dardin's level 4: round one wind is ten keys more; through it, eight turns.
    start, goal = (3, 0, 3, "east"), (14, 13, 3)
    through = below.find(levels, DARDIN, start, [goal], members)
    assert crossed(levels, DARDIN, through, wind) == {(13, 15)}
    assert (len(through.squares), through.steps) == (16, 16 + below.WIND)
    # Perinian's level 8: five keys more keep clear of two winds apart.
    start, goal = (9, 3, 7, "east"), (9, 11, 7)
    around = below.find(levels, PERINIAN, start, [goal], members)
    assert not crossed(levels, PERINIAN, around, wind) and around.steps == len(around.squares) == 18
    # Its level 4: three squares of wind in a row are one stretch.
    start, goal = (6, 1, 3, "east"), (6, 15, 3)
    long = below.find(levels, PERINIAN, start, [goal], members)
    assert crossed(levels, PERINIAN, long, wind) == {(5, 13), (5, 14), (5, 15)}
    hazards = sum(levels.step_cost(PERINIAN, z, x, y, members) - 1 for x, y, z in {p[:3] for p in long.squares})
    assert long.steps == cost(levels, PERINIAN, start, long, members) == len(long.squares) + hazards + below.WIND
