"""The levels in the head (py_exodus/hands/levels.py): what the party knows
of each dungeon, from the game's maps or from what the eyes have seen."""
import json
import random
import re
from dataclasses import replace
from pathlib import Path

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import MapType, Status
from py_exodus.entities import risk
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, FOOD_TENTHS_PER_RATION
from py_exodus.hands.answers import Done
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.levels import Levels
from py_exodus.hands.keyboard import press
from py_exodus.hands.order import Order
from py_exodus.quest.tree import load as load_tree
from py_exodus.world.chests import ROLLS, bomb_hits
from py_exodus.world.dungeon import FOUNTAIN_TILES, GREMLINS_TAKE, NO_LADDER, NO_STEP, SAYS, drawn_as
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonMap, DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import ENTRY, PERINIAN_ROD
from tests.test_game_loop import _build_test_party
from tests.test_hands_eyes import DARDIN, PERINIAN, TIME, ahead, below, beside, light
from tests.test_hands_lord_british import run

ROOT = Path(__file__).resolve().parents[1]
SNAKE = MAP_NAME_TO_ID["SNAKE"]
ROD = (PERINIAN_ROD.map_id, PERINIAN_ROD.z, PERINIAN_ROD.x, PERINIAN_ROD.y)  # a rod of Kings on Perinian's level 1


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    return session


def keys(play, chart, *pressed):
    """Each key as the hands press it: a look, the key, a look, a note."""
    for key in pressed:
        heard = look(play.sm).heard
        press(play.sm, key)
        chart.note(look(play.sm, heard))


def here(play):
    at = play.screen.state
    return play.screen.dungeon_map.id, at.z, at.x, at.y


def squares(dmap):
    return [(z, x, y) for z in range(dmap.levels) for y in range(dmap.height) for x in range(dmap.width)]


# --- walkthrough: the game's maps ------------------------------------------------


def test_levels_filled_from_the_maps_in_walkthrough(assets):
    levels = Chart.full(assets).levels
    dungeons = [m for m, land in assets.map_defs.items() if land.map_type == MapType.DUNGEON]
    assert len(dungeons) == 7
    for map_id in dungeons:
        dmap = MapLoader(assets).load_map(map_id)
        assert all(levels.tile(map_id, z, x, y) == dmap.get_tile(x, y, z) for z, x, y in squares(dmap))
        assert all(levels.plan_known(map_id, z) for z in range(dmap.levels))
        assert (1, 1) in levels.way_out(map_id)  # where E puts the party


def test_nothing_is_known_in_discovery(assets):
    levels = Chart.blank(assets).levels
    assert levels.tile(*ROD) is None and not levels.may_step(*ROD)
    assert levels.way_out(PERINIAN) == () and not levels.plan_known(PERINIAN, 0)


def test_what_the_route_asks(assets):
    levels = Chart.full(assets).levels
    assert levels.may_step(PERINIAN, 0, 2, 1) and not levels.may_step(PERINIAN, 0, 0, 0)  # floor; a wall
    assert levels.may_step(PERINIAN, 0, 5, 6) and levels.is_door(PERINIAN, 0, 5, 6)  # a secret door is walked through
    assert levels.is_door(PERINIAN, 0, 12, 1) and not levels.is_door(PERINIAN, 0, 2, 1)
    assert [levels.ladder(PERINIAN, 0, *at) for at in (ENTRY[:2], (15, 1), (2, 1))] == ["up", "down", ""]
    assert levels.tile(PERINIAN, 0, DungeonMap.width + ROD[2], ROD[3] - DungeonMap.height) == levels.tile(*ROD)  # a level goes round
    assert levels.way_out(PERINIAN) == (ENTRY[:2],)
    both = next(at for at in squares(MapLoader(assets).load_map(PERINIAN)) if levels.tile(PERINIAN, *at) == DungeonTile.LADDER_UP_DOWN)
    assert levels.ladder(PERINIAN, *both) == "updown"


def test_a_step_costs_what_the_square_may_take(assets, play):
    levels = Chart.full(assets).levels
    dmap = MapLoader(assets).load_map(PERINIAN)
    members = look(play.sm).members
    assert levels.step_cost(PERINIAN, 0, 3, 1, members) == 1
    assert levels.step_cost(*ROD, members) == 1  # a rod or a fountain walked over is harmless
    z, x, y = next(at for at in squares(dmap) if dmap.get_tile(at[1], at[2], at[0]) == DungeonTile.PIT_TRAP)
    mean = sum(bomb_hits(z)) / ROLLS
    # The bomb hits every living member, when the first one fails the dodge.
    assert levels.step_cost(PERINIAN, z, x, y, members) == 1 + round(mean * 4 * risk.undodged(members[0].disarm) * risk.STEPS_A_HIT_POINT)
    deeper = next(at for at in squares(dmap) if at[0] > z and dmap.get_tile(at[1], at[2], at[0]) == DungeonTile.PIT_TRAP)
    assert levels.step_cost(PERINIAN, *deeper, members) > levels.step_cost(PERINIAN, z, x, y, members)
    z, x, y = next(at for at in squares(dmap) if dmap.get_tile(at[1], at[2], at[0]) == DungeonTile.GREMLINS)
    # In dungeon turns: below ground the party eats only every 4th.
    fed = GREMLINS_TAKE * FOOD_TENTHS_PER_RATION * AGE_EVERY_OFF_SOSARIA
    assert levels.step_cost(PERINIAN, z, x, y, members) == 1 + fed // len(members)
    play.party.members[3].hp, play.party.members[3].status = 0, Status.DEAD
    fewer = look(play.sm).members
    # The dead eat nothing: fewer are picked alive, and fewer eat on a way round.
    assert levels.step_cost(PERINIAN, z, x, y, fewer) == levels.step_cost(PERINIAN, z, x, y, members)


# --- a visit -------------------------------------------------------------------


def test_going_in_puts_back_a_visit(assets, play):
    chart = Chart.full(assets)
    screen = beside(play, DungeonTile.CHEST)
    chart.enter(PERINIAN)
    keys(play, chart, "up")
    chest = here(play)
    assert chart.levels.tile(*chest) == DungeonTile.CHEST
    keys(play, chart, "g", "1")
    assert screen.dungeon_map.get_tile(*chest[2:], chest[1]) == DungeonTile.NOTHING  # taken
    assert chart.levels.tile(*chest) == DungeonTile.NOTHING

    screen = beside(play, DungeonTile.PIT_TRAP)
    trap = (PERINIAN, screen.state.z, *ahead(screen))
    assert chart.levels.tile(*trap) == DungeonTile.PIT_TRAP
    keys(play, chart, "up")
    assert here(play) == trap and chart.levels.tile(*trap) == DungeonTile.NOTHING  # sprung

    # As the next visit will find them, asked before it begins; this visit's levels are not touched.
    anew = chart.levels.anew()
    assert anew.tile(*chest) == DungeonTile.CHEST and anew.tile(*trap) == DungeonTile.PIT_TRAP
    assert chart.levels.tile(*chest) == chart.levels.tile(*trap) == DungeonTile.NOTHING
    below(play)  # E loads the dungeon anew
    chart.enter(PERINIAN)
    assert chart.levels.tile(*chest) == DungeonTile.CHEST and chart.levels.tile(*trap) == DungeonTile.PIT_TRAP


def test_changes_counts_what_is_learned_of_a_dungeon_not_what_a_visit_takes(assets, play):
    """A chest taken changes this visit only; a wall found where the map in
    the head had floor changes what every visit begins with."""
    chart = Chart.full(assets)
    known = chart.levels.changes
    assert known > Chart.blank(assets).levels.changes == 0
    beside(play, DungeonTile.CHEST)
    chart.enter(PERINIAN)
    keys(play, chart, "up", "g", "1")
    assert chart.levels.tile(*here(play)) == DungeonTile.NOTHING and chart.levels.changes == known
    below(play)  # at (1, 1), facing east: floor ahead
    told(play, chart, "up", NO_STEP)
    assert chart.levels.changes == known + 1
    told(play, chart, "up", NO_STEP)  # the same again: nothing new
    assert chart.levels.changes == known + 1
    blank = Chart.blank(assets)
    blank.note(look(play.sm))
    assert blank.levels.changes == 0  # in the dark: nothing seen
    light(play)
    blank.note(look(play.sm))
    assert blank.levels.changes > 0  # every square seen for the first time


def test_what_is_met_once_is_gone_for_the_visit_in_the_dark_too(assets, play):
    chart = Chart.full(assets)
    for tile in (DungeonTile.GREMLINS, DungeonTile.MISTY_WRITINGS, DungeonTile.PIT_TRAP):
        screen = beside(play, tile, lit=False)
        keys(play, chart, "up")
        assert chart.levels.tile(*here(play)) == screen.state.current_tile == DungeonTile.NOTHING
    screen = beside(play, DungeonTile.WIND_TRAP)
    keys(play, chart, "up")
    assert chart.levels.tile(*here(play)) == screen.state.current_tile == DungeonTile.WIND_TRAP  # a wind stays


def test_a_fights_chest_is_a_chest(assets, play):
    chart = Chart.full(assets)
    screen = below(play)
    light(play)
    keys(play, chart, "up", "up")
    assert chart.levels.tile(*here(play)) == DungeonTile.NOTHING
    # As a fight leaves it (DungeonState._encounter_roll), whatever its end.
    screen.dungeon_map.set_tile(screen.state.x, screen.state.y, 0, DungeonTile.CHEST)
    chart.note(look(play.sm))
    assert chart.levels.tile(*here(play)) == DungeonTile.CHEST
    chart.enter(PERINIAN)
    assert chart.levels.tile(*here(play)) == DungeonTile.NOTHING


# --- discovery: what the eyes have seen --------------------------------------------


def test_a_blank_head_learns_what_it_sees_as_it_looks(assets, play):
    chart = Chart.blank(assets)
    screen = below(play)
    chart.note(look(play.sm))
    assert chart.levels.tile(PERINIAN, 0, 1, 1) is None  # dark
    light(play)
    sight = look(play.sm)
    chart.note(sight)
    levels, dmap = chart.levels, screen.dungeon_map
    assert levels.tile(PERINIAN, 0, 1, 1) == DungeonTile.LADDER_UP and levels.way_out(PERINIAN) == (ENTRY[:2],)
    for x, y in sight.seen:
        assert levels.tile(PERINIAN, 0, x, y) == drawn_as(dmap.get_tile(x, y, 0))
    assert levels.tile(PERINIAN, 0, 2, 1) == DungeonTile.NOTHING  # a writing looks like floor
    assert levels.tile(PERINIAN, 0, 6, 1) is None and not levels.plan_known(PERINIAN, 0)


def test_what_looked_like_floor_is_told_by_its_line(assets, play):
    chart = Chart.blank(assets)
    below(play)
    light(play)
    keys(play, chart, "up")  # onto the writing at (2, 1)
    assert chart.levels.words[PERINIAN, 0, 2, 1][:2] == ("MISTY WRITING:", "PERINIAN DEPTHS")
    assert chart.levels.tile(PERINIAN, 0, 2, 1) == DungeonTile.NOTHING  # read, and gone
    chart.enter(PERINIAN)
    assert chart.levels.tile(PERINIAN, 0, 2, 1) == DungeonTile.MISTY_WRITINGS  # back at the next visit
    for tile in (DungeonTile.PIT_TRAP, DungeonTile.GREMLINS, DungeonTile.WIND_TRAP):
        beside(play, tile)
        keys(play, chart, "up")
        chart.enter(PERINIAN)
        assert chart.levels.tile(*here(play)) == tile


def test_a_writing_that_says_gremlins_is_a_writing(assets, play):
    """Dardin's Pit, level 5, reads "GREMLINS!", which is also the gremlins' line."""
    chart = Chart.blank(assets)
    line = SAYS[DungeonTile.GREMLINS]
    z = MapLoader(assets).load_map(DARDIN).level_texts.index(line)
    beside(play, DungeonTile.MISTY_WRITINGS, DARDIN, level=z)
    keys(play, chart, "up")
    assert chart.levels.words[here(play)][:2] == (SAYS[DungeonTile.MISTY_WRITINGS], line)
    chart.enter(DARDIN)
    assert chart.levels.tile(*here(play)) == DungeonTile.MISTY_WRITINGS


@pytest.mark.parametrize("z", (4, 5))
def test_a_writing_that_says_not_to_drink_is_believed(assets, play, z):
    """The Dungeon of the Snake has it on two levels, and the fountains of the
    lower one heal and cure. The party believes both alike (user, 2026-12-28);
    but what it has tasted it knows."""
    dmap = MapLoader(assets).load_map(SNAKE)
    fountains = [(SNAKE, z, x, y) for y in range(16) for x in range(16) if dmap.get_tile(x, y, z) in FOUNTAIN_TILES]
    tasted, seen, later = fountains[:3]
    other = (SNAKE, 3, 8, 2)
    chart = Chart.blank(assets)
    levels = chart.levels
    levels._learn(tasted, DungeonTile.FOUNTAIN_HEAL)
    for at in (seen, other):
        levels._learn(at, DungeonTile.FOUNTAIN_UNTYPED)
    beside(play, DungeonTile.MISTY_WRITINGS, SNAKE, level=z)
    keys(play, chart, "up")
    assert "DON'T DRINK!" in levels.words[here(play)]
    levels._see(later, DungeonTile.FOUNTAIN_UNTYPED, drawn_as)
    assert [levels.tile(*at) for at in (tasted, seen, later, other)] == [
        DungeonTile.FOUNTAIN_HEAL, DungeonTile.FOUNTAIN_POISON, DungeonTile.FOUNTAIN_POISON, DungeonTile.FOUNTAIN_UNTYPED,
    ]  # fmt: skip
    levels._see(later, DungeonTile.FOUNTAIN_UNTYPED, drawn_as)  # they all look alike
    assert levels.tile(*later) == DungeonTile.FOUNTAIN_POISON
    again = Levels.from_dict(json.loads(json.dumps(levels.to_dict())), assets)
    again._learn(fountains[3], DungeonTile.FOUNTAIN_UNTYPED)
    assert again.tile(*fountains[3]) == DungeonTile.FOUNTAIN_POISON


@pytest.mark.parametrize(
    "tile, map_id",
    [
        (DungeonTile.FOUNTAIN_HEAL, PERINIAN), (DungeonTile.FOUNTAIN_CURE, PERINIAN),
        (DungeonTile.FOUNTAIN_POISON, PERINIAN), (DungeonTile.FOUNTAIN_ACID, DARDIN),
    ],
)  # fmt: skip
def test_a_fountain_is_known_by_drinking(assets, play, tile, map_id):
    chart = Chart.blank(assets)
    beside(play, tile, map_id)
    chart.note(look(play.sm))
    fountain = (map_id, play.screen.state.z, *ahead(play.screen))
    assert chart.levels.tile(*fountain) == DungeonTile.FOUNTAIN_UNTYPED  # they all look alike
    keys(play, chart, "up")
    assert chart.levels.tile(*fountain) == DungeonTile.FOUNTAIN_UNTYPED
    keys(play, chart, "1", "escape")
    assert chart.levels.tile(*fountain) == tile


def test_a_rod_is_known_by_the_mark_it_leaves(assets, play):
    chart = Chart.blank(assets)
    beside(play, DungeonTile.MARK_KINGS)
    chart.note(look(play.sm))
    rod = (PERINIAN, play.screen.state.z, *ahead(play.screen))
    assert chart.levels.tile(*rod) == DungeonTile.MARK
    keys(play, chart, "up", "3")
    assert chart.levels.tile(*rod) == DungeonTile.MARK_KINGS
    keys(play, chart, "space", "escape")
    assert chart.levels.tile(*rod) == DungeonTile.MARK_KINGS


def test_a_gem_shows_the_levels_plan_and_its_secret_doors(assets, play):
    chart = Chart.blank(assets)
    screen = below(play)
    play.party.members[0].gems = 1
    keys(play, chart, "p", "1")
    levels, level = chart.levels, screen.dungeon_map.tiles[0]
    assert levels.plan_known(PERINIAN, 0) and not levels.plan_known(PERINIAN, 1)
    plain = (DungeonTile.NOTHING, DungeonTile.WALL, DungeonTile.DOOR, DungeonTile.SECRET_DOOR)
    for y, row in enumerate(level):
        for x, tile in enumerate(row):
            ladder = bool(levels.ladder(PERINIAN, 0, x, y))
            assert levels.tile(PERINIAN, 0, x, y) == (tile if tile in plain or ladder else None)
    assert levels.is_door(PERINIAN, 0, 5, 6) and levels.tile(PERINIAN, 0, 5, 6) == DungeonTile.SECRET_DOOR
    assert levels.tile(*ROD) is None  # "something here": not known what


def test_a_secret_door_seen_as_a_wall_is_a_door_once_a_gem_shows_it(assets, play):
    chart = Chart.blank(assets)
    screen = beside(play, DungeonTile.SECRET_DOOR)
    secret = (PERINIAN, screen.state.z, *ahead(screen))
    chart.note(look(play.sm))
    assert chart.levels.tile(*secret) == DungeonTile.WALL and not chart.levels.may_step(*secret)
    play.party.members[0].gems = 1
    keys(play, chart, "p", "1", "return")
    chart.enter(PERINIAN)
    assert chart.levels.tile(*secret) == DungeonTile.SECRET_DOOR and chart.levels.may_step(*secret)


# --- the rename ------------------------------------------------------------------


def test_no_search_dungeon_left():
    """The user's rename, 2026-12-20: exploring a dungeon is ``explore_dungeon``,
    ``explore_depths`` and the spot ``unexplored``. The old autoplay is left
    as it is."""
    old = re.compile("search_" + "dungeon|search_" + "depths|un" + "searched")
    files = [
        *(ROOT / "py_exodus").rglob("*.py"), *(ROOT / "scripts").glob("*.py"), *(ROOT / "tests").glob("*.py"),
        *(ROOT / "assets" / "data").glob("quest_*.json"),
    ]  # fmt: skip
    mine = (ROOT / "py_exodus" / "autoplay", Path(__file__))  # the old autoplay; this test's own name
    left = [
        str(f.relative_to(ROOT)) for f in files
        if f not in mine and mine[0] not in f.parents and old.search(f.read_text(encoding="utf-8"))
    ]  # fmt: skip
    assert not left, left


def test_the_levels_are_the_games_size():
    assert (DungeonMap.width, DungeonMap.height, DungeonMap.levels) == (16, 16, 8)


def test_the_time_lord_is_known_by_his_words(assets, play):
    chart = Chart.blank(assets)
    beside(play, DungeonTile.TIME_LORD, TIME)
    lord = (TIME, play.screen.state.z, *ahead(play.screen))
    keys(play, chart, "up")
    assert here(play) == lord and chart.levels.tile(*lord) == DungeonTile.NOTHING  # seen once
    assert "".join("".join(chart.levels.words[lord]).split()).startswith("".join(SAYS[DungeonTile.TIME_LORD].split()))
    chart.enter(TIME)
    assert chart.levels.tile(*lord) == DungeonTile.TIME_LORD


def test_the_hands_note_a_dungeon_whatever_the_job(assets, play):
    """Noting is the hands' own part: here under a heal cast below ground,
    with nothing known of the dungeon before."""
    chart = Chart.blank(assets)
    below(play)
    light(play)
    play.party.members[0].hp -= 20
    hands = Hands(chart)
    hands.give(Order("cast", "hp", None, play.party.members[0].max_hp, starving=load_tree().starving))
    end, pressed = run(play, hands)
    assert end == Done() and pressed[0] == "c" and play.party.members[0].hp > play.party.members[0].max_hp - 20
    levels = chart.levels
    assert levels.tile(PERINIAN, 0, 1, 1) == DungeonTile.LADDER_UP and levels.tile(PERINIAN, 0, 5, 1) == DungeonTile.WALL
    assert levels.way_out(PERINIAN) == (ENTRY[:2],)


# --- the lines, whole ------------------------------------------------------------


def told(play, chart, key, *said):
    """A picture as the game is now, with these as the log's lines since ``key``."""
    chart.note(replace(look(play.sm), said=said), key)


def test_a_line_is_matched_whole(assets, play):
    """A word that begins one of the game's lines is not that line."""
    chart = Chart.blank(assets)
    below(play)
    for words in ("AH!", "ARGH!!", "YOU", "HOW", "GREMLINS"):
        told(play, chart, "up", words)
    assert chart.levels.tile(PERINIAN, 0, 1, 1) is None
    told(play, chart, "up", "Advance", SAYS[DungeonTile.FOUNTAIN_CURE])
    assert chart.levels.tile(PERINIAN, 0, 1, 1) == DungeonTile.FOUNTAIN_CURE


def test_a_refusal_marks_the_map_only_for_the_key_that_met_it(assets, play):
    chart = Chart.full(assets)
    below(play)  # at (1, 1), facing east: (2, 1) ahead, a wall behind
    ahead, entry = (PERINIAN, 0, 2, 1), (PERINIAN, 0, 1, 1)
    was = chart.levels.tile(*ahead)
    # A writing may say anything: what comes after its line is its words.
    fooled = Chart.full(assets)
    told(play, fooled, "up", SAYS[DungeonTile.MISTY_WRITINGS], NO_STEP)
    told(play, fooled, "k", SAYS[DungeonTile.MISTY_WRITINGS], NO_LADDER)
    assert fooled.levels.tile(*ahead) == was and fooled.levels.words[entry] == (SAYS[DungeonTile.MISTY_WRITINGS], NO_LADDER)
    # Another key's line: a turn was not a step, a G is no K.
    told(play, chart, "left", NO_STEP)
    told(play, chart, "g", NO_LADDER)
    told(play, chart, "d", NO_LADDER)  # no ladder down was known there
    assert chart.levels.tile(*ahead) == was and chart.levels.ladder(*entry) == "up"
    told(play, chart, "up", NO_STEP)
    assert chart.levels.tile(*ahead) == DungeonTile.WALL
    told(play, chart, "down", NO_STEP)
    assert chart.levels.tile(PERINIAN, 0, 0, 1) == DungeonTile.WALL
    told(play, chart, "k", NO_LADDER)
    assert chart.levels.ladder(*entry) == "" and chart.levels.way_out(PERINIAN) == ()


def test_the_marks_seen_are_forgotten_on_going_in(assets, play):
    """Another party, or one raised since: no rod is noted for a Mark got elsewhere."""
    chart = Chart.blank(assets)
    below(play)
    chart.note(look(play.sm))
    play.party.members[0].marks[0] = 1  # between two visits
    chart.enter(PERINIAN)
    chart.note(look(play.sm))
    assert chart.levels.tile(PERINIAN, 0, 1, 1) is None


# --- saving ----------------------------------------------------------------------


def test_levels_saved_and_loaded_know_the_same(assets, play):
    """What a visit begins with, the plans and the words; not what the visit changed."""
    chart, met = Chart.blank(assets), []
    for tile in (DungeonTile.GREMLINS, DungeonTile.MISTY_WRITINGS, DungeonTile.PIT_TRAP):
        beside(play, tile, lit=False)
        keys(play, chart, "up")
        met.append(here(play))
    levels = chart.levels
    levels._plans.add((PERINIAN, 3))  # as a gem would
    assert levels.words and all(levels.tile(*at) == DungeonTile.NOTHING for at in met)
    loaded = Levels.from_dict(json.loads(json.dumps(levels.to_dict())), assets)
    assert loaded.to_dict() == levels.to_dict()
    assert loaded.way_out(PERINIAN) == levels.way_out(PERINIAN) and loaded.words == levels.words
    assert all(loaded.plan_known(PERINIAN, z) == levels.plan_known(PERINIAN, z) for z in range(8))
    for at in met:  # what was met on this visit is back
        assert loaded.tile(*at) == levels.anew().tile(*at) != DungeonTile.NOTHING


def test_full_levels_saved_and_loaded_know_the_same(assets):
    levels = Chart.full(assets).levels
    loaded = Levels.from_dict(json.loads(json.dumps(levels.to_dict())), assets)
    assert loaded._tiles == levels._tiles and loaded._plans == levels._plans
