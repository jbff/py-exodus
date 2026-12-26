"""Looking round (py_exodus/hands/look_round.py): the frontier of the map in
the head, the walk to it, and the job ``explore``, in the real game."""
import importlib.util
from dataclasses import replace
from pathlib import Path

import pytest

from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands import look_round
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import AROUND, SIZE, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, Walk
from py_exodus.hands.route import find
from py_exodus.lots import Lots
from py_exodus.quest.book import UNSEEN, UNSEEN_SEA
from py_exodus.quest.view import Spot
from py_exodus.world.field_of_view import compute_fov
from py_exodus.world.loader import load_map
from tests.test_hands_chart_grows import given_at_once
from py_exodus.hands.go import Go
from tests.test_hands_go import BRITAIN, BRITISH, SOUTH, Picture, assets, full, play, put, town, walk  # noqa: F401 (fixtures)
from tests.test_hands_lord_british import run

HOME = Spot(SOSARIA, 40, 24)  # the middle of the region the game begins in: x 32 to 47, y 16 to 31
SCRIPT = Path(__file__).parent.parent / "scripts" / "watch_explore.py"


def box(x0, x1, y0, y1):
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def patch(assets, full, squares):
    """A blank chart with those squares of Sosaria as the full one has them."""
    return given_at_once(assets, full, squares)


def explore(spot=HOME, kind=UNSEEN):
    return Order("explore", "learn", spot, shop=kind, region=16)


def test_the_crafts_are_for_the_books_two_kinds_of_region():
    assert look_round.CRAFTS == {UNSEEN: Transport.FOOT, UNSEEN_SEA: Transport.SHIP}


def test_every_square_around_the_party_is_in_sight(assets):
    sosaria = load_map(SOSARIA, assets)
    for x, y in ((x, y) for x in range(SIZE) for y in range(SIZE)):
        seen = compute_fov(sosaria, x, y)
        assert all(((x + dx) % SIZE, (y + dy) % SIZE) in seen for dx, dy in AROUND)  # so a frontier always shrinks


def test_a_frontier_square_is_open_known_and_beside_the_unknown(assets, full):
    chart = patch(assets, full, box(40, 50, 13, 23))
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT)
    assert edge and all(chart.open_to(SOSARIA, *at, Transport.FOOT) for at in edge)
    assert all(40 in at or 50 in at or 13 in at or 23 in at for at in edge)  # only the patch's rim
    assert not look_round.frontier(full, SOSARIA, Transport.FOOT)  # a full chart has none


def test_at_sea_the_frontier_is_water(assets, full):
    chart = patch(assets, full, box(40, 50, 5, 23))
    edge = look_round.frontier(chart, SOSARIA, Transport.SHIP)
    assert edge and all(chart.tile(SOSARIA, *at) == "water" for at in edge)
    assert edge.isdisjoint(look_round.frontier(chart, SOSARIA, Transport.FOOT))


def test_a_chest_or_an_open_gate_on_a_square_never_seen_is_no_frontier(assets, full):
    hole = (42, 21)
    chart = patch(assets, full, [at for at in box(38, 50, 15, 26) if at != hole])
    around = {(hole[0] + dx, hole[1] + dy) for dx, dy in AROUND} - {hole}
    assert around <= look_round.frontier(chart, SOSARIA, Transport.FOOT)
    assert around.isdisjoint(look_round.frontier(chart, SOSARIA, Transport.FOOT, {hole: "chest"}))


def test_a_regions_frontier_may_stand_a_step_outside_it(assets, full):
    spot = Spot(SOSARIA, 40, 8)  # x 32 to 47, y 0 to 15
    chart = patch(assets, full, [(x, y) for x, y in box(28, 50, 0, 18) if not (x == 32 and y < 16)])
    within = look_round.region(spot, 16)
    edge = look_round.of(look_round.frontier(chart, SOSARIA, Transport.FOOT), chart, SOSARIA, within)
    outside = {at for at in edge if not within(at)}
    assert any(x == 31 for x, _ in outside) and all(x == 31 or y == 16 for x, y in outside)  # west of it, or under
    assert all(any(within((x + dx, y + dy)) and chart.tile(SOSARIA, x + dx, y + dy) is None for dx, dy in AROUND)
               for x, y in edge)  # fmt: skip


def test_the_walk_is_to_the_nearest_and_named_after_it(assets, play, full):
    sight = look(play.sm)
    here = (sight.x, sight.y)
    chart = patch(assets, full, box(here[0] - 6, here[0] + 3, here[1] - 2, here[1] + 9))
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT)
    walk = look_round.walk(sight, chart, edge)
    steps = {at: find(chart, SOSARIA, here, [at]) for at in edge}
    nearest = min(way.steps for way in steps.values() if way)
    (goal,) = walk.goals
    assert steps[goal].steps == nearest and walk.trip == f"look {goal[0]},{goal[1]}"
    assert look_round.walk(sight, chart, frozenset()) is None


def test_with_no_way_in_the_crafts_own_all_are_goals(assets, play, full):
    sight = look(play.sm)
    chart = patch(assets, full, box(40, 46, 15, 24) + box(53, 60, 5, 12))  # and the land across the water
    across = {at for at in look_round.frontier(chart, SOSARIA, Transport.FOOT) if at[0] >= 53}
    walk = look_round.walk(sight, chart, across)
    assert across and walk.goals == tuple(sorted(across)) and walk.trip == "look"


def test_ashore_and_aboard_it_looks_for_the_same(assets, play, full):
    """Discovery seed 31 (2026-12-23): ashore by its ship, with no way on
    foot, it left the choice among all the frontier to Go, and aboard it
    chose the nearest itself, by another count: on and off the ship for 760
    turns."""
    chart = patch(assets, full, box(48, 58, 24, 34))
    edge = look_round.frontier(chart, SOSARIA, Transport.SHIP)
    ashore = replace(look(play.sm), x=51, y=28)
    walks = [look_round.walk(replace(ashore, craft=craft), chart, edge) for craft in (Transport.FOOT, Transport.SHIP)]
    assert len(edge) > 1 and walks[0] == walks[1] and walks[1].goals == tuple(sorted(edge))


def test_a_region_known_whole_is_done(play, full):
    assert look_round.explore(explore(), look(play.sm), full) == Done()


def test_a_region_with_no_frontier_left_fails_no_way(assets, play, full):
    """Known but for squares inside mountains, which no step ever shows."""
    shut = [at for at in box(0, 63, 0, 63) if all(
        not full.open_to(SOSARIA, (at[0] + dx) % SIZE, (at[1] + dy) % SIZE, Transport.FOOT) for dx, dy in AROUND)]
    hidden = shut[0]
    spot = Spot(SOSARIA, hidden[0] // 16 * 16 + 8, hidden[1] // 16 * 16 + 8)
    chart = patch(assets, full, [at for at in box(0, 63, 0, 63) if at != hidden])
    assert look_round.explore(explore(spot), look(play.sm), chart) == Failed("no way")


def test_from_a_town_it_first_goes_out(assets, play, full):
    town(play, BRITAIN, (10, 10))
    walk = look_round.explore(explore(), look(play.sm), Chart.blank(assets))
    assert isinstance(walk, Walk) and walk.map_id == BRITAIN and set(walk.goals) == set(full.ways_out(BRITAIN))


def test_on_land_never_seen_it_has_a_goal_after_one_look(assets, play):
    """Set down on a gate's far site with a blank chart: one look, and the
    region it stands in has a frontier to walk to."""
    play.party.x, play.party.y = 57, 46  # the site that leads to the Snake's isle (tests/test_hands_gates.py)
    chart, sight = Chart.blank(assets), look(play.sm)
    chart.note(sight)
    assert isinstance(look_round.explore(explore(Spot(SOSARIA, 56, 40)), sight, chart), Walk)


def explorer(assets, seed, level=5):
    spec = importlib.util.spec_from_file_location("watch_explore_script", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script.party_at(seed, level, assets)


@pytest.mark.parametrize("number", [None, 1, 2, 3])
def test_looking_round_never_goes_back_and_forth(assets, number):
    """A real game, seed 0, level 5: given only the order to look over the
    home region, again as each ends, for 400 keys. Whatever its number (lots.py)."""
    sm, party = explorer(assets, 0)
    chart = Chart.blank(assets, Lots(number))
    hands = Hands(chart)
    unknown, squares, keys = [], [], 0
    for _ in range(400 * 60):
        if hands._order is None:
            hands.give(explore())
        answer = hands.step(sm)
        sm.update(1 / 60)
        if isinstance(answer, Press):
            keys += 1
            squares.append((party.x, party.y))
            unknown.append(sum(chart.tile(SOSARIA, x, y) is None for x, y in box(32, 47, 16, 31)))
        if keys == 400 or answer in (Done(), Failed("no way")):  # all of it that can be got to
            break
    assert unknown == sorted(unknown, reverse=True) and unknown[-1] < 20
    assert not any(a == b == c for a, b, c in zip(squares, squares[1:], squares[2:]))
    assert not any(a == c and b == d and a != b for a, b, c, d in zip(squares, squares[1:], squares[2:], squares[3:]))


def test_a_chest_on_a_square_never_seen_is_known_as_one(assets, play, full):
    """Seed 4 (stage 7 trial): a chest in a forest, on a square never seen
    without it, hid that square from the Chart; a step away the forest hid
    the chest, so its neighbour was frontier again, and the party stepped
    back and forth by it for a thousand turns. The chest is on the Chart
    till it is opened, and the chest emergency's way leads onto it."""
    sight = look(play.sm)
    chest = (sight.x, sight.y + 1)
    with_chest = replace(sight, seen={**sight.seen, chest: "chest"})
    chart = Chart.blank(assets)
    chart.note(with_chest)
    assert chart.tile(SOSARIA, *chest) == "chest" and chart.open_to(SOSARIA, *chest, Transport.FOOT)
    known = full.tile(SOSARIA, *chest)
    full.note(with_chest)
    assert full.tile(SOSARIA, *chest) == known  # one known already is left as it is
    chart.note(sight)  # opened: what lies under it is seen
    assert chart.tile(SOSARIA, *chest) == known


def test_those_who_cross_the_way_hide_nothing_for_good(play, assets):  # noqa: F811
    """In Lord British's castle, nothing known: two people shut the
    way on, and leave as soon as the party has lost sight of them. It takes
    them to stand there still, looks round elsewhere first, then goes to see:
    and it sees all it sees with nobody there."""

    def seen(people):
        someone = town(play, BRITISH, SOUTH, people)
        chart, met = Chart.blank(assets), []

        def crosses(n):
            figures = {(f.x, f.y) for f in look(play.sm).figures}
            if people and figures >= set(people):
                met.append(n)
            elif met and figures.isdisjoint(people):
                for person in someone:  # far off
                    person.x, person.y = 0, 0

        JOBS["look_about"] = lambda order, sight, chart: look_round.about(order, sight, chart) or Done()
        try:
            hands = Hands(chart)
            hands._chart._holds = lambda map_id: False  # a place that nobody strolls through
            hands.give(Order("look_about", "", None))
            end, _ = run(play, hands, crosses)
        finally:
            del JOBS["look_about"]
        play.sm.pop_screen()
        assert bool(met) == bool(people)
        return end, {i for i, name in enumerate(chart.land(BRITISH)) if name}

    alone, met = seen([]), seen([(12, 31), (13, 31)])
    assert len(alone[1]) > 500 and met[1] >= alone[1]


# --- who stands in the way, in sight or not -------------------------------------


def corridor(play, full, stay):  # noqa: F811
    """A walk kept off whoever stands, as the look round sends it, north
    through the castle's corridor, the one way: two stood in it when the
    party lost sight of them. ``stay``: they are there still."""
    guards = town(play, BRITISH, (12, 31), [(12, 27), (13, 27)])
    picture, go = Picture(full), Go([(12, 25)], BRITISH)
    assert {(f.x, f.y) for f in picture.of(look(play.sm)).figures} == {(12, 27), (13, 27)}
    put(play, (12, 45))
    if not stay:
        play.screen.game_map.npcs = []

    def kept_off(sight):
        go.off = look_round._standing(sight, full)

    return picture, go, kept_off, guards


def test_whoever_is_out_of_sight_may_have_gone_and_the_walk_goes_to_see(play, full):  # noqa: F811
    picture, go, kept_off, _ = corridor(play, full, stay=False)
    assert len(picture.of(look(play.sm)).figures) == 2 and not look(play.sm).figures  # known of, not in sight
    end, _, squares = walk(play, go, full, picture=picture, sees=kept_off)
    assert end == Done() and squares[-1] == (12, 25) and not picture.figures


def test_whom_it_finds_there_again_stands_and_shuts_the_way_from_then_on(play, full):  # noqa: F811
    """It goes to see once. Out of sight again they are walls still, to the
    next walk too: so two walks can't take turns before them for ever."""
    picture, go, kept_off, _ = corridor(play, full, stay=True)
    end, keys, _ = walk(play, go, full, picture=picture, sees=kept_off)
    assert end == Failed("no way") and len(keys) > 10 and all(f.stands for f in picture.figures)
    put(play, (12, 45))
    assert not look(play.sm).figures
    go._route = ()  # as a new walk
    assert walk(play, go, full, picture=picture, sees=kept_off)[:2] == (Failed("no way"), [])


def test_a_new_order_may_go_and_see_again_whoever_stood(play, full, monkeypatch):  # noqa: F811
    """They stood in the corridor twice, and left while hidden: within the
    order they are walls still; the next goes by their squares, sees them
    gone, and through (the user, 2026-12-22)."""
    goal = (12, 25)
    monkeypatch.setitem(JOBS, "north", lambda o, s, c: Done() if (s.x, s.y) == goal else Walk(BRITISH, (goal,), off=look_round._standing(s, c)))
    town(play, BRITISH, (12, 31), [(12, 27), (13, 27)])
    hands = Hands(full)
    hands.give(Order("north", "", None))
    hands.step(play.sm)
    put(play, (12, 45))
    assert run(play, hands)[0] == Failed("no way")
    put(play, (12, 45))
    play.screen.game_map.npcs = []
    assert run(play, hands) == (Failed("no way"), [])
    hands.give(Order("north", "", None))
    assert run(play, hands)[0] == Done()
