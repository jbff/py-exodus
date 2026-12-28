"""The end of the game: past the serpent, into the Castle of Death, and the
four Cards into its machine (py_exodus/hands/castle_jobs.py, go.py, route.py),
in the real game."""
import random
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Direction, Status, Transport
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS
from py_exodus.entities.gear import ArmorType, WeaponType
from py_exodus.hands.answers import Do, Done, Failed, Press
from py_exodus.hands.castle_jobs import insert_cards, machine, plan_known
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Figure, look
from py_exodus.hands.go import Go
from py_exodus.hands.look_round import about
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order, Walk
from py_exodus.hands.route import find, price
from py_exodus.player.view import view
from py_exodus.quest.book import Book
from py_exodus.player.orders import from_the_book
from py_exodus.player.trips import Trips
from py_exodus.quest.fill import everything, new
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot, Test, measure
from py_exodus.screens.town import TownScreen
from tests.quest_helpers import gate
from tests.test_hands_go import assets, full, monsters, play, town, walk  # noqa: F401
from tests.test_hands_lord_british import run
from tests.test_hands_shops import healer, ordered

CASTLE = MAP_NAME_TO_ID["EXODUS"]
DOOR = gate("EXODUS")
SPOT = Spot(SOSARIA, *DOOR)
NORTH, SOUTH = (10, 56), (10, 59)  # beside the serpent
SEA = (10, 62)  # south of it
INSIDE = (32, 62)  # where E leaves the party
PANELS = [(30, 12), (31, 12), (32, 12), (33, 12)]
WORD = "evocare"
YELL = ["y", "{}", *WORD, "return"]
ALL = frozenset(("force", "fire", "snake"))
MACHINE = tuple((x, y - 1) for x, y in PANELS)
TOLD = ("love", "sol", "moons", "death")  # as the Time Lord tells it


@pytest.fixture
def ready(play):  # noqa: F811
    """Everything the way wants, but for what a test takes away."""
    for m in play.party.members:
        c = m.character
        c.marks, c.cards = [1] * 4, [1] * 4
        c.weapon, c.armor = WeaponType.EXOTIC, ArmorType.EXOTIC
        c.max_hp = m.hp = 2000
        m.food = 500
    play.party.wind_direction = Direction.EAST
    play.screen.whirlpool.x, play.screen.whirlpool.y = 40, 10
    return play


@pytest.fixture
def calm(monkeypatch):
    """No ball falls in the Castle."""
    monkeypatch.setattr(TownScreen, "_exodus_castle_ball", lambda self: None)


def aboard(play, at):  # noqa: F811
    play.party.transport, play.party.dynamic_objects = Transport.SHIP, []
    play.party.x, play.party.y = at


def inside(play, at=INSIDE):  # noqa: F811
    """In the Castle, with nobody else there."""
    screen = TownScreen(party=play.party, map_id=CASTLE, asset_mgr=play.asset_mgr, start_x=at[0], start_y=at[1])
    screen.game_map.npcs = []
    play.sm.push_screen(screen)
    return screen


def kill(play, i):  # noqa: F811
    play.party.members[i].status, play.party.members[i].hp = Status.DEAD, 0


def unmark(play, i, mark):  # noqa: F811
    play.party.members[i].character.marks[MARK_SLOTS.index(mark)] = 0


def sail(play, chart, goal, before=None, word=WORD):  # noqa: F811
    """To ``goal`` with that word for the serpent, as a party that has heard it."""
    go = Go([goal], SOSARIA)
    go.word = word
    return walk(play, go, chart, *(before,) if before else ())


# --- which Marks work ------------------------------------------------------------


def test_all_marks_work_when_all_have_them(ready):
    assert look(ready.sm).marks == ALL


@pytest.mark.parametrize("mark, dead, works", [
    ("force", False, False), ("force", True, False),  # the dead count
    ("fire", False, False), ("fire", True, True),
    ("snake", False, True), ("snake", True, True),
])  # fmt: skip
def test_a_mark_one_member_lacks(ready, mark, dead, works):
    unmark(ready, 1, mark)
    if dead:
        kill(ready, 1)
    assert (mark in look(ready.sm).marks) == works


# --- the field and the lava --------------------------------------------------------


def test_a_field_is_open_ground_with_the_mark(full):  # noqa: F811
    field = _tiles(full, "energy_field")[0]
    assert not full.open_to(CASTLE, *field, Transport.FOOT)
    assert full.open_to(CASTLE, *field, Transport.FOOT, {"force"})
    assert not full.open_to(CASTLE, *field, Transport.HORSE, {"force"})


def test_lava_is_a_plain_step_with_the_mark(full):  # noqa: F811
    x, y = next((x, y) for x, y in _tiles(full, "lava") if full.tile(CASTLE, x + 1, y) == "lava")
    burnt, safe = (find(full, CASTLE, (x, y), [(x + 1, y)], marks=marks) for marks in (frozenset(), {"fire"}))
    assert (burnt.steps, safe.steps) == (10, 1)
    assert price(full, CASTLE, safe.squares, marks={"fire"}) == 1


def test_the_machine_is_reached_only_with_the_mark_of_force(full):  # noqa: F811
    keys = 9
    assert find(full, CASTLE, INSIDE, PANELS, keys=keys) is None
    assert find(full, CASTLE, INSIDE, PANELS, marks=ALL).steps < 100


def _tiles(chart, name):
    return [(i % 64, i // 64) for i, n in enumerate(chart.land(CASTLE)) if n == name]


# --- the yell --------------------------------------------------------------------


def test_where_a_yell_carries_the_party(full):  # noqa: F811
    assert full.yells(SOSARIA) == {NORTH: SOUTH, SOUTH: NORTH}
    assert full.yells(CASTLE) == {}
    assert {(s.x, s.y) for s in everything().spots("serpent")} == {NORTH, SOUTH}


@pytest.mark.parametrize("start, goal", [(SEA, (10, 55)), ((10, 55), SEA)])
def test_the_yell_both_ways(ready, full, start, goal):  # noqa: F811
    aboard(ready, start)
    end, keys, squares = sail(ready, full, goal)
    assert end == Done() and keys.count("y") == 1
    at = keys.index("y")
    assert keys[at : at + len(YELL)] == [k.format(1) for k in YELL]
    assert {NORTH, SOUTH} <= set(squares)


def test_a_calm_does_not_stop_the_yell(ready, full):  # noqa: F811
    aboard(ready, SOUTH)
    ready.party.wind_direction = None
    assert sail(ready, full, NORTH)[:2] == (Done(), [k.format(1) for k in YELL])


def test_the_living_bearer_yells(ready, full):  # noqa: F811
    aboard(ready, SOUTH)
    kill(ready, 0)
    unmark(ready, 1, "snake")
    assert sail(ready, full, NORTH)[:2] == (Done(), [k.format(3) for k in YELL])


def test_no_yell_with_the_snakes_bearer_dead(ready, full):  # noqa: F811
    for i in (0, 1, 3):
        unmark(ready, i, "snake")
    aboard(ready, SEA)
    kill(ready, 2)
    assert sail(ready, full, (10, 55))[:2] == (Failed("no way"), [])


def test_the_bearer_dies_on_the_way(ready, full):  # noqa: F811
    for i in (0, 1, 3):
        unmark(ready, i, "snake")
    aboard(ready, SEA)

    def dies(turn):
        if (ready.party.x, ready.party.y) == SOUTH:
            kill(ready, 2)

    end, keys, _ = sail(ready, full, (10, 55), dies)
    assert end == Failed("no way") and "y" not in keys


def test_no_yell_and_no_route_past_before_the_word_is_heard(ready, full):  # noqa: F811
    """The Mark alone is not enough: neither the walk nor the route it is
    planned by goes past the serpent. With both, both do."""
    aboard(ready, SEA)
    past, how = [(10, 55)], {"craft": "ship", "ships": set(), "marks": ALL}
    assert find(full, SOSARIA, SEA, past, **how) is None
    assert find(full, SOSARIA, SEA, past, **{**how, "marks": ALL - {"snake"}}, word=WORD) is None
    assert find(full, SOSARIA, SEA, past, **how, word=WORD)
    assert sail(ready, full, *past, word="")[:2] == (Failed("no way"), [])


def test_the_word_comes_from_the_book(ready, full):  # noqa: F811
    """To the order, and to the planner's own walks: neither knows a way
    past the serpent till the party has heard the word."""
    unheard, heard = everything(), everything()
    unheard.facts.discard("evocare")
    assert from_the_book(heard)["word"] == WORD and from_the_book(unheard)["word"] == ""
    aboard(ready, SEA)
    for book in (unheard, heard):
        ways = Trips(full, load(), book)._walk(look(ready.sm), ((10, 55),))
        assert (ways is not None) == (book is heard)
    assert run(ready, ordered(full, Order("set_out", "at_castle", SPOT, **from_the_book(unheard)))) == (Failed("no way"), [])


def test_a_monster_where_the_yell_lands_is_fired_at(ready, full):  # noqa: F811
    """A Man-O-War on the square past the serpent can never come nearer: the
    serpent is in its way. The ship fires at it, and passes once it is gone
    (seed 39 waited on it for ever)."""
    aboard(ready, NORTH)
    monsters(ready, ("squid", *SOUTH))
    end, keys, _ = sail(ready, full, SEA)
    assert end == Done() and keys.index("f") < keys.index("y")
    assert keys[keys.index("f") + 1] == "down"


def test_the_yell_is_no_moongate(ready):
    """The party goes three rows in a turn, and learns of no site by it."""
    aboard(ready, SOUTH)
    hands = ordered(Chart.full(ready.asset_mgr), Order("set_out", "at_castle", SPOT, word=WORD))
    hands._book = book = Book()
    run(ready, hands, upto=len(YELL) + 1)
    assert ready.party.y < SOUTH[1] and book.gates() == {}


# --- into the Castle ----------------------------------------------------------------


def test_set_out_ends_inside(ready, full):  # noqa: F811
    aboard(ready, SEA)
    book = everything()
    hands = ordered(full, Order("set_out", "at_castle", SPOT, word=WORD))
    assert run(ready, hands)[0] == Done()
    sight = look(ready.sm)
    assert (sight.map_id, sight.x, sight.y) == (CASTLE, *INSIDE)
    assert measure(view(sight, ready.party, full, book=book), Test("done:at_castle"))


def with_a_bow(play, i):  # noqa: F811
    """A bow in hand, and the Exotic in the pack."""
    c = play.party.members[i].character
    c.weapon, c.weapons = WeaponType.BOW, {WeaponType.EXOTIC: 1}


def kitted(play, chart):  # noqa: F811
    return measure(view(look(play.sm), play.party, chart, book=everything()), Test("kitted"))


def test_the_exotics_are_readied_at_the_door(ready, full):  # noqa: F811
    """Never in with a bow in hand (the user, 2026-12-26). On Sosaria the
    bow is the best there is, and in the Castle the Exotic: nobody changes
    again on either side of the door."""
    ready.party.x, ready.party.y = DOOR
    with_a_bow(ready, 0)
    assert kitted(ready, full)
    end, keys = run(ready, ordered(full, Order("set_out", "at_castle", SPOT, word=WORD)))
    assert end == Done() and keys == ["r", "1", "p", "e"]
    assert ready.party.members[0].weapon == WeaponType.EXOTIC and kitted(ready, full)


def test_who_has_a_bow_in_hand_in_the_castle_readies_the_exotic(ready, full):  # noqa: F811
    inside(ready)
    with_a_bow(ready, 0)
    assert not kitted(ready, full)
    assert run(ready, ordered(full, Order("ready", "kitted", Spot(0, 0, 0)))) == (Done(), ["r", "1", "p"])
    assert kitted(ready, full)


def test_outside_nothing_is_done(ready, full):  # noqa: F811
    v = view(look(ready.sm), ready.party, full, book=everything())
    assert not measure(v, Test("done:at_castle")) and not measure(v, Test("done:win"))


# --- the Cards ------------------------------------------------------------------------


def cards(full, told=TOLD):  # noqa: F811
    return ordered(full, Order("enter_castle", "win", SPOT, cards=list(told), word=WORD))


def inserted(keys):
    """Who put in which Card: the answers after each "insert", but for the direction."""
    typed = "".join(k if len(k) == 1 else "|" for k in keys)
    return [part[0] + part[2] for part in typed.split("oinsert|")[1:]]


def test_the_cards_go_in_in_the_machines_order(ready, full, calm):  # noqa: F811
    inside(ready)
    end, keys = run(ready, cards(full))
    assert inserted(keys) == ["1l", "1s", "1m", "1d"]
    assert end == Failed("over") and ready.party.exodus_defeated
    assert all(m.hp == 2000 for m in ready.party.members)  # none at a wrong panel; no field, no lava
    v = view(look(ready.sm), ready.party, full, book=everything())
    assert measure(v, Test("done:win"))


def test_the_first_panel_not_done(ready, full, calm):  # noqa: F811
    screen = inside(ready, PANELS[1])
    ready.party.exodus_cards_status = 0x1
    screen.game_map.set_tile(30, 11, ready.asset_mgr.get_tile_by_name("floor"))
    assert inserted(run(ready, cards(full))[1]) == ["1s", "1m", "1d"]


def test_a_dead_holder_leaves_it_to_a_living_one(ready, full, calm):  # noqa: F811
    inside(ready, PANELS[0])
    kill(ready, 0)
    ready.party.members[1].character.cards[CARD_SLOTS.index("sol")] = 0
    assert inserted(run(ready, cards(full))[1]) == ["2l", "3s", "2m", "2d"]
    assert ready.party.exodus_defeated


def test_a_card_only_the_dead_hold(ready, full, calm):  # noqa: F811
    inside(ready, PANELS[0])
    for m in ready.party.members[1:]:
        m.character.cards[CARD_SLOTS.index("love")] = 0
    kill(ready, 0)
    assert run(ready, cards(full)) == (Failed("nobody living"), [])


def test_the_ball_does_not_stop_the_walk(ready, full, monkeypatch):  # noqa: F811
    """It hits at every turn, and kills one: the party goes on."""
    monkeypatch.setattr("py_exodus.world.chests.c64_bomb_damage", lambda *a, **how: 10)
    real = TownScreen._exodus_castle_ball

    def hits(self):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr("py_exodus.screens.town.random.randint", lambda a, b: 5)
            real(self)

    monkeypatch.setattr(TownScreen, "_exodus_castle_ball", hits)
    ready.party.members[0].hp = 25
    inside(ready)
    end, keys = run(ready, cards(full))
    assert end == Failed("over") and ready.party.exodus_defeated
    assert ready.party.members[0].is_disabled() and "space" not in keys
    assert inserted(keys) == ["2l", "2s", "2m", "2d"]


def test_from_the_sea_to_the_win(ready, full, calm):  # noqa: F811
    """With the Castle's own monsters, on parties no blow can kill."""
    aboard(ready, SEA)

    def whole(n):
        for m in ready.party.members:
            m.character.max_hp = m.hp = 9999

    assert run(ready, cards(full), whole)[0] == Failed("over")
    assert ready.party.exodus_defeated


# --- the Castle not known -----------------------------------------------------------


def test_the_castles_plan_is_known_when_the_machine_and_a_way_are(ready, assets):  # noqa: F811
    """The machine in sight from beside it is not enough: a way from the
    door is wanted too, which the Mark of Force opens."""
    blank = Chart.blank(assets)
    assert not plan_known(blank, ALL)
    inside(ready, PANELS[1])
    blank.enter(CASTLE)
    blank.note(look(ready.sm))
    assert machine(blank) == MACHINE and not plan_known(blank, ALL)
    full = Chart.full(assets)
    assert machine(full) == MACHINE and plan_known(full, ALL) and not plan_known(full, ALL - {"force"})
    assert "castle_plan" in Trips(full, load()).known(look(ready.sm))
    assert "castle_plan" not in Trips(blank, load()).known(look(ready.sm))


def test_the_plan_stays_known_as_the_machine_turns_to_floor(ready, assets):  # noqa: F811
    chart = Chart.full(assets)
    screen = inside(ready, PANELS[0])
    floor = ready.asset_mgr.get_tile_by_name("floor")
    for x, y in MACHINE[:3]:
        screen.game_map.set_tile(x, y, floor)
    chart.note(look(ready.sm))
    assert chart.tile(CASTLE, *MACHINE[0]) == "floor" and machine(chart) == MACHINE and plan_known(chart, ALL)


def insert(card, letter):
    return Do("o", (("other:word", "insert"), ("insert:member", "1"), ("insert:direction", "up"), ("insert:card", letter)), card)


def test_the_first_card_goes_into_the_westmost_panel(ready, assets):  # noqa: F811
    full = Chart.full(assets)
    order = Order("enter_castle", "win", SPOT, cards=list(TOLD))
    inside(ready)
    assert insert_cards(order, look(ready.sm), full) == Walk(CASTLE, (PANELS[0],))
    inside(ready, PANELS[0])
    assert insert_cards(order, look(ready.sm), full) == insert("love", "l")


def test_the_order_is_the_one_heard(ready, assets):  # noqa: F811
    full = Chart.full(assets)
    assert from_the_book(everything())["cards"] == list(TOLD)
    assert from_the_book(new())["cards"] == []
    order = Order("enter_castle", "win", SPOT, cards=["sol", "love", "moons", "death"])
    inside(ready, PANELS[0])
    assert insert_cards(order, look(ready.sm), full) == insert("sol", "s")


def test_the_castle_is_looked_over_until_its_plan_is_known(ready, assets, calm):  # noqa: F811
    blank = Chart.blank(assets)
    inside(ready)
    order = Order("explore_castle", "castle_plan", SPOT)
    hands = ordered(blank, order)
    first = hands.step(ready.sm)
    assert first and JOBS["explore_castle"](order, look(ready.sm), blank).trip.startswith("look")
    end, _ = run(ready, hands)
    assert end == Done() and plan_known(blank, ALL)
    assert JOBS["explore_castle"](order, look(ready.sm), Chart.full(assets)) == Done()


@pytest.mark.parametrize("seed", range(2))
def test_the_unknown_castle_is_looked_over_with_everybody_in_it(ready, assets, full, seed):  # noqa: F811
    """As the game has it, not emptied; the inner court is not known. A cleric follows the party and stands
    in the gate of the inner court, always on its next square: forgotten on
    each square they had left, they had the party step to and fro before
    them till it failed, and no whole game got past it (2026-12-22). There
    are other ways in."""
    random.seed(seed)
    castle = TownScreen(party=ready.party, map_id=CASTLE, asset_mgr=assets, start_x=36, start_y=40)
    assert any(n.movement == "FOLLOW_AVATAR" for n in castle.game_map.npcs)
    ready.sm.push_screen(castle)

    def well(_):
        for m in ready.party.members:
            m.hp = 2000

    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(CASTLE)):
        if not (21 <= i % 64 <= 43 and 8 <= i // 64 <= 27):
            chart._put(CASTLE, i % 64, i // 64, name)
    end, _ = run(ready, ordered(chart, Order("explore_castle", "castle_plan", SPOT)), well)
    assert end == Done() and plan_known(chart, ALL)


@pytest.mark.parametrize("seed", range(3))
def test_with_someone_dead_it_walks_out_and_later_looks_on_where_it_left_off(ready, assets, calm, seed):  # noqa: F811
    """The user, 2026-12-24. The Castle is fought through on the way out as
    on the way in: no powder is spent, as time does not stand still there.
    What it saw of it is still known at the next visit."""
    random.seed(seed)
    party, chart = ready.party, Chart.blank(assets)
    party.x, party.y = DOOR
    for m in party.members:
        m.powders, m.gold = 2, 500
    ready.sm.push_screen(TownScreen(party=party, map_id=CASTLE, asset_mgr=assets, start_x=32, start_y=62, return_screen=ready.screen))

    def well(_):
        for m in party.members[1:]:
            m.hp = 2000

    hands = ordered(chart, Order("explore_castle", "castle_plan", SPOT))
    for _ in range(40_000):
        hands.step(ready.sm)
        ready.sm.update(1 / 60)
        well(None)
        if look(ready.sm).place == "town" and look(ready.sm).y < 30 and 12 < look(ready.sm).x < 52:  # past the outer walls
            break
    party.members[0].hp, party.members[0].status = 0, Status.DEAD
    before = sum(m.powders for m in party.members)
    hands = ordered(chart, healer("alive"))
    for _ in range(20000):
        hands.step(ready.sm)
        ready.sm.update(1 / 60)
        well(None)
        if look(ready.sm).place == "surface":
            break
    assert look(ready.sm).place == "surface" and (party.x, party.y) == DOOR
    assert sum(m.powders for m in party.members) == before
    again = Chart.from_dict(chart.to_dict(), assets)  # as a saved game has it
    assert not plan_known(again, ALL)
    inside(ready)
    sight = look(ready.sm)
    walk_ = JOBS["explore_castle"](Order("explore_castle", "castle_plan", SPOT), sight, again)
    way = find(again, CASTLE, INSIDE, walk_.goals, marks=sight.marks)
    assert len(way.squares) > 10 and way.squares[-1][1] < 52  # past the outer wall: not round the lawn by the door


def test_what_is_built_is_looked_at_before_the_open_country(ready, assets, calm):  # noqa: F811
    """In at the gate, not round the outside first (the user, 2026-12-24)."""
    chart = Chart.blank(assets)
    inside(ready)
    squares = []
    end, _ = run(ready, ordered(chart, Order("explore_castle", "castle_plan", SPOT)), lambda _: squares.append(look(ready.sm)))
    assert end == Done() and plan_known(chart, ALL)
    walked = {(s.x, s.y) for s in squares if s.place == "town"}
    assert not {(x, y) for x, y in walked if x < 5 or x > 58 or y < 5}  # never round the outside of the walls


def test_one_who_follows_shuts_the_court_whichever_square_of_the_gate_the_party_is_on(ready, assets, full):  # noqa: F811
    """The gate's screen (2026-12-22): the party on (35..37,28), the cleric
    before it on row 27 at each. From one square the way led west of him,
    from the next east, with nothing learnt. He follows: wherever he is
    nearer than the party is no way, so from each square it goes to the same
    one, and not past him."""
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(CASTLE)):
        if not (21 <= i % 64 <= 43 and 8 <= i // 64 <= 26):
            chart._put(CASTLE, i % 64, i // 64, name)
    ends = {False: [], True: []}
    for x in (35, 36, 37):
        inside(ready, (x, 28))
        sight = look(ready.sm)
        for follows in ends:
            seen = replace(sight, figures=(Figure("cleric", x, 27, who=5, follows=follows),))
            walk_ = about(Order("explore_castle", "", None), seen, chart)
            way = walk_ and find(chart, CASTLE, (x, 28), walk_.goals, blocked=walk_.off, marks=sight.marks)
            ends[follows].append(way.squares[-1] if way else None)
    assert len(set(ends[False])) > 1 and all(end[1] == 27 for end in ends[False]), ends  # to and fro, were he taken to stand
    assert len(set(ends[True])) == 1 and not 21 <= ends[True][0][0] <= 43, ends  # by another way in


def test_looking_round_never_steps_on_anyone(ready, assets):  # noqa: F811
    """Off Sosaria, whoever stands in the way is passed over, never fought
    nor waited for (user, 2026-12-22): a cleric who stays at the field's gap
    leaves what is behind it unlooked at, not the party stuck."""
    town(ready, CASTLE, INSIDE, [(INSIDE[0], INSIDE[1] - 2)])
    blank = Chart.blank(assets)
    blank.enter(CASTLE)
    sight = look(ready.sm)
    blank.note(sight)
    standing = {(f.x, f.y) for f in sight.figures}
    walk = about(Order("explore_castle", "", None), sight, blank)
    assert standing and walk.off == standing and not standing & set(walk.goals)


def before_the_gap(play, assets, full, who):  # noqa: F811
    """The gap at (18,14) seen by a party at (13,14) that has looked over
    what is west and south of it, with ``who`` in the gap (standard discovery
    1412, 2026-12-26): the picture and the Chart."""
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(CASTLE)):
        if i % 64 <= 18:
            chart._put(CASTLE, i % 64, i // 64, name)
    inside(play, (13, 14))
    figures = tuple(Figure(who, 18, y, hostile=who == "dragon", stands=True) for y in (13, 14, 15))
    return replace(look(play.sm), figures=figures), chart


def test_a_monster_in_the_gap_does_not_send_the_look_round_elsewhere(ready, assets, full):  # noqa: F811
    ends = {}
    for who in ("nobody", "dragon", "cleric"):
        sight, chart = before_the_gap(ready, assets, full, who)
        if who == "nobody":
            sight = replace(sight, figures=())
        look_ = JOBS["explore_castle"](Order("explore_castle", "castle_plan", SPOT), sight, chart)
        go = Go(look_.goals, CASTLE)
        go.off = look_.off
        go.step(sight, chart)
        ends[who] = go._route[-1]
    assert ends["dragon"] == ends["nobody"] != ends["cleric"]


def test_a_monster_in_the_way_does_not_send_the_party_back_to_a_nearer_goal(ready, full):  # noqa: F811
    """A balron in the corridor to the far one of two goals: the way back to
    the near one, which it had turned away from, was shorter than round him,
    and so it went to and fro between them till it failed."""
    inside(ready, (33, 49))
    near, far = (35, 28), (9, 15)
    go = Go([far], CASTLE)
    sight = replace(look(ready.sm), figures=())
    go.step(sight, full)
    assert go._route[0] == (32, 49)
    go.goals = [near, far]
    go.step(replace(sight, figures=(Figure("balron", 32, 49, hostile=True, stands=True),)), full)
    assert go._route[-1] == far


def test_one_who_follows_is_in_the_way_only_beside_the_party(ready, assets, full):  # noqa: F811
    """A cleric five squares up, in a gap two squares wide, who steps aside as
    the party does: with his square shut it stepped to and fro before him."""
    chart = Chart.blank(assets)
    for i, name in enumerate(full.land(CASTLE)):
        if i // 64 >= 27:
            chart._put(CASTLE, i % 64, i // 64, name)
    his, off = (27, 27), {}
    for at in ((27, 32), (27, 28)):
        inside(ready, at)
        sight = replace(look(ready.sm), figures=(Figure("cleric", *his, follows=True),))
        off[at] = about(Order("explore_castle", "", None), sight, chart).off
    assert his not in off[27, 32] and his in off[27, 28]


@pytest.mark.parametrize("hostile", [True, False])
def test_only_a_monster_in_the_only_way_is_attacked(ready, full, hostile):  # noqa: F811
    inside(ready, (31, 13))
    figures = (Figure("dragon" if hostile else "cleric", 31, 12, hostile=hostile),)
    answer = Go([(31, 12)], CASTLE).step(replace(look(ready.sm), figures=figures), full)
    assert answer == (Do("a", (("attack:direction", "up"),)) if hostile else Press("space"))
