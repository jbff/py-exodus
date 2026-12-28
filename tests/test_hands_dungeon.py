"""The jobs done below ground (py_exodus/hands/dungeon_jobs.py), in the real
game, under the hands: every start is one the party could have walked to."""
import json
import random

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Direction, Status, Transport
from py_exodus.entities.character import MARK_SLOTS
from py_exodus.hands import below
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.dungeon_jobs import VISITS, _learn
from py_exodus.hands.field_jobs import CHEST_SPELL
from py_exodus.hands.go import KEYS, NO_HEADWAY
from py_exodus.hands.hands import Hands
from py_exodus.hands.levels import Levels
from py_exodus.hands.order import Order
from py_exodus.player.trips import NO_WAY, Trips
from py_exodus.quest import clues
from py_exodus.quest.tree import load
from py_exodus.quest.view import Spot
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.world.dungeon import DOORWAY_TILES, FOUNTAIN_TILES, ROD_HURT, SAYS, drawn_as
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonMap, DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import ENTRY, PERINIAN_DOOR, PERINIAN_FOUNTAIN, PERINIAN_ROD
from tests.test_hands_below import Dice, play, spoken, stand  # noqa: F401 (play: a fixture)
from tests.test_hands_eyes import DARDIN, PERINIAN, TIME, ahead, beside, light
from tests.test_hands_lord_british import run

FIRE, SNAKE = MAP_NAME_TO_ID["FIRE"], MAP_NAME_TO_ID["SNAKE"]
DOOR = PERINIAN_DOOR  # Perinian's, on Sosaria
ROD = PERINIAN_ROD  # a rod of Kings on level 1
HEALS = PERINIAN_FOUNTAIN  # the healing fountain, on level 2
CURES = Spot(PERINIAN, 15, 15, 0)  # a curing one, on level 1
POISONS = (8, 12, 0)  # a poison fountain of level 1
CHESTS = [[5, 5, 0], [9, 9, 0], [14, 15, 0], [15, 14, 0]]  # level 1's
GUST = (11, 1, 0)  # a strange wind, in the Dungeon of Fire


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def chart(assets):
    return Chart.full(assets)


def outside(play, chart):
    """On Sosaria, beside Perinian's door; the dungeon's dice will start no fight."""
    play.party.x, play.party.y = next(
        (DOOR.x + dx, DOOR.y + dy) for dx, dy in KEYS if chart.open_to(SOSARIA, DOOR.x + dx, DOOR.y + dy, Transport.FOOT)
    )


def quiet(play, fights=()):
    """Before each look: the dungeon's dice start a fight at these turns of the party's, and no other."""

    def before(n):
        screen = play.screen
        if isinstance(screen, DungeonScreen):
            if not isinstance(screen.state.rng, Dice):
                screen.state.rng = Dice()
            screen.state.rng.roll = 129 if play.party.moves in fights else 0

    return before


def given(chart, order):
    hands = Hands(chart)
    hands.give(order)
    return hands


def at(play):
    s = look(play.sm)
    return s.map_id, s.x, s.y, s.level


def marks(play):
    return [sorted(m.marks) for m in look(play.sm).members]


# --- light and the gem ---------------------------------------------------------


@pytest.mark.parametrize("dead", [False, True])
def test_ignite_lights_from_who_holds_most(play, chart, dead):
    """Member 3 holds the only torches; the game lights a dead member's too."""
    stand(play, ENTRY[:3])
    play.party.members[2].torches = 2
    if dead:
        play.party.members[2].hp, play.party.members[2].status = 0, Status.DEAD
    end, keys = run(play, given(chart, Order("ignite", "", None)))
    assert end == Done() and keys == ["i", "3"]
    assert look(play.sm).lit and [m.torches for m in play.party.members] == [0, 0, 1, 0]
    assert run(play, given(chart, Order("ignite", "", None))) == (Done(), [])  # lit: nothing to do


def test_ignite_on_a_wind_fails(play, chart):
    """A light would not last the turn there: no torch is spent."""
    screen = stand(play, ENTRY[:3])
    play.sm.pop_screen()
    play.sm.push_screen(DungeonScreen(party=play.party, map_id=FIRE, asset_mgr=play.asset_mgr))
    state = play.screen.state
    state.x, state.y, state.z, state.rng = *GUST, Dice()
    assert screen is not play.screen and state.current_tile == DungeonTile.WIND_TRAP
    for member in play.party.members:
        member.torches = 3
    end, keys = run(play, given(chart, Order("ignite", "", None)))
    assert end == Failed("strange wind") and keys == []
    assert [m.torches for m in play.party.members] == [3] * 4


def test_ignite_no_torch_fails(play, chart):
    stand(play, ENTRY[:3])
    assert run(play, given(chart, Order("ignite", "", None))) == (Failed("no torch"), [])
    assert not look(play.sm).lit


def unmapped(assets):
    """Sosaria known, the dungeons not: as a party that has been in none."""
    chart = Chart.full(assets)
    chart.levels = Levels(assets)
    return chart


def test_peer_notes_the_plan(play, assets):
    """Member 2 holds the only gem. The plan tells a secret door from a wall."""
    chart = unmapped(assets)
    stand(play, ENTRY[:3])
    play.party.members[1].gems = 1
    assert not chart.levels.plan_known(PERINIAN, 0)
    end, keys = run(play, given(chart, Order("peer", "", None)))
    assert end == Done() and keys == ["p", "2", "return"] and play.party.members[1].gems == 0
    assert chart.levels.plan_known(PERINIAN, 0) and not chart.levels.plan_known(PERINIAN, 1)
    dmap = play.screen.dungeon_map
    for y in range(DungeonMap.height):
        for x in range(DungeonMap.width):
            real = dmap.get_tile(x, y, 0)
            if real in DOORWAY_TILES | {DungeonTile.WALL, DungeonTile.LADDER_UP, DungeonTile.LADDER_DOWN}:
                assert chart.levels.tile(PERINIAN, 0, x, y) == real
    assert chart.levels.tile(PERINIAN, 0, 6, 5) == DungeonTile.SECRET_DOOR
    assert run(play, given(chart, Order("peer", "", None))) == (Done(), [])  # known: no gem asked for


def test_peer_no_gem(play, assets):
    stand(play, ENTRY[:3])
    assert run(play, given(unmapped(assets), Order("peer", "", None))) == (Failed("no gem"), [])


# --- the rod -------------------------------------------------------------------


def test_touch_marks_each_who_lives_through_it(play, chart):
    """From Sosaria: in by the door, to the rod in the dark, and each of the
    living touches it in turn, one a command. The dead one is not asked."""
    outside(play, chart)
    play.party.members[3].hp, play.party.members[3].status = 0, Status.DEAD
    hp = [m.hp for m in play.party.members]
    end, keys = run(play, given(chart, Order("touch", "mark:kings", ROD)), quiet(play))
    assert end == Done() and at(play) == ROD
    assert marks(play) == [["kings"]] * 3 + [[]]
    assert [m.hp for m in play.party.members] == [h - ROD_HURT for h in hp[:3]] + [0]
    assert keys[-7:] == ["escape", "space", "1", "space", "2", "space", "3"] and keys.count("e") == 1
    assert not {"i"} & set(keys) and keys.count("space") == 3


def test_touch_too_hurt(play, chart):
    """A member whom the rod would kill is not touched: the others are, and
    then the order has failed."""
    stand(play, (14, 11, 0))
    play.party.members[1].hp = ROD_HURT
    end, keys = run(play, given(chart, Order("touch", "mark:kings", ROD)), quiet(play))
    assert end == Failed("too hurt") and keys == ["up", "escape", "space", "1", "space", "3", "space", "4"]
    assert marks(play) == [["kings"], [], ["kings"], ["kings"]]
    assert play.party.members[1].hp == ROD_HURT
    # From afar too, once only such members are unmarked: no walk to the rod first.
    stand(play, ENTRY[:3])
    assert run(play, given(chart, Order("touch", "mark:kings", ROD))) == (Failed("too hurt"), [])
    play.party.members[1].hp += 1
    # A square that holds no rod, as far as is known: nothing is pressed.
    assert run(play, given(chart, Order("touch", "mark:kings", Spot(PERINIAN, 14, 11, 0)))) == (Failed("not there"), [])


# --- fountains -----------------------------------------------------------------


def test_drink_only_at_the_orders_fountain(play, chart):
    """Two are hurt: down to the healing fountain of level 2, and both drink
    in one command. Then one is poisoned: to the curing fountain."""
    stand(play, ENTRY[:3])
    play.party.members[1].hp, play.party.members[3].hp = 20, 30
    end, keys = run(play, given(chart, Order("drink", "hp", HEALS, 100)), quiet(play))
    assert end == Done() and at(play) == HEALS
    assert all(m.hp == m.max_hp for m in play.party.members)
    assert keys[-5:] == ["escape", "space", "2", "4", "escape"] and keys.count("space") == 1
    assert run(play, given(chart, Order("drink", "hp", HEALS, 100))) == (Done(), [])  # nobody lacks it
    play.party.members[0].status = Status.POISONED
    end, keys = run(play, given(chart, Order("drink", "cured", CURES)), quiet(play))
    assert end == Done() and at(play) == CURES and play.party.members[0].status == Status.GOOD
    assert keys[-4:] == ["escape", "space", "1", "escape"] and keys.count("space") == 1


def test_a_bad_fountain_is_closed(play, chart):
    """The cheapest way out crosses a poison fountain: its question is
    closed, and nobody drinks. Nor at the order's spot, if it has none."""
    stand(play, (8, 13, 0), "north")
    route = below.find(chart.levels, PERINIAN, (8, 13, 0, "north"), below.way_out(chart.levels, PERINIAN), ())
    assert POISONS in [place[:3] for place in route.squares]
    play.party.members[0].hp = 20
    end, keys = run(play, given(chart, Order("leave", "", None)), quiet(play))
    assert end == Done() and look(play.sm).place == "surface"
    # Asked after each command made on it: the step onto it, and the turn there.
    assert keys[:4] == ["up", "escape", "right", "escape"] and keys.count("escape") == 2
    assert not {"space", "1", "2", "3", "4"} & set(keys)
    assert all(m.status == Status.GOOD for m in play.party.members)
    assert not {SAYS[tile] for tile in FOUNTAIN_TILES & set(SAYS)} & set(spoken(play))
    stand(play, (8, 13, 0), "north")
    assert run(play, given(chart, Order("drink", "hp", Spot(PERINIAN, 8, 13, 0), 100))) == (Failed("not there"), [])


# --- the raid and the exploration ----------------------------------------------


def test_raid_stands_on_each_chest_square_then_out(play, chart):
    """One visit: in, onto the four chest squares of level 1, and out. The
    chests are another order's. The third and the fourth are each farther
    than the walk before them got near: every goal is a walk of its own."""
    outside(play, chart)
    order = Order("raid", "gold", DOOR, depth=1)
    end, keys = run(play, given(chart, order), quiet(play))
    assert end == Done() and look(play.sm).place == "surface"
    assert sorted(at for at in order.memory["stood"] if at in CHESTS) == CHESTS
    assert keys.count("e") == 1 and keys[-1] == "k" and not {"g", "c", "i", "space"} & set(keys)
    assert all(at[2] == 0 for at in order.memory["stood"])  # no deeper than the order's depth


def test_raid_a_chest_then_a_farther_chest(play, chart):
    """The raid's goals come one after another under one Go, no command
    between: each is a walk of its own. After the first chest the party
    walks longer than the headway lasts without ever getting nearer than
    that walk got, and it does not fail."""
    stand(play, ENTRY[:3])
    order = Order("raid", "gold", DOOR, depth=1)
    hands, firsts = given(chart, order), []

    def before(n):
        quiet(play)(n)
        firsts.append(order.memory.get("to"))

    end, keys = run(play, hands, before)
    assert end == Done() and look(play.sm).place == "surface"
    goals = [to for i, to in enumerate(firsts) if to and to != firsts[i - 1]]
    assert goals == [[5, 5, 0], [15, 14, 0], [14, 15, 0], [9, 9, 0]]
    assert len(keys) - firsts.index([15, 14, 0]) > 2 * NO_HEADWAY


def test_raid_cut_short_starts_fresh_at_the_door(play, chart):
    """An emergency takes the party out after the first chest: the raid
    begins again at the door, a new visit with nothing remembered."""
    outside(play, chart)
    order = Order("raid", "gold", DOOR, depth=1)
    hands = given(chart, order)
    end, keys = run(play, hands, quiet(play), upto=20)
    assert end is None and [5, 5, 0] in order.memory["stood"] and order.memory["to"] != [5, 5, 0]
    hands.give(Order("leave", "", None))
    assert run(play, hands, quiet(play))[0] == Done() and look(play.sm).place == "surface"
    hands.give(order)
    end, keys = run(play, hands, quiet(play), upto=2)
    assert keys[0] == "e" and order.memory["stood"] == [list(ENTRY[:3])] and order.memory["to"] == [5, 5, 0]
    end, keys = run(play, hands, quiet(play))
    assert end == Done() and look(play.sm).place == "surface"
    assert sorted(at for at in order.memory["stood"] if at in CHESTS) == CHESTS


def with_light(play, hands, order, before, limit=3000):
    """As the planner will have it: in the dark, but on a strange wind, a torch
    first; then the order again."""
    hands.give(order)
    now, keys = order, []
    for n in range(50 * limit):
        before(n)
        play.party.members[0].torches = 1
        s = hands.look(play.sm)
        if s.place == "dungeon":
            hands.note(s)  # as the player does, before the planner is asked
        windy = s.place == "dungeon" and hands._chart.levels.windy(s.map_id, s.level, s.x, s.y)
        if now is order and s.place == "dungeon" and not (s.lit or windy) and s.waiting == "command":
            now = Order("ignite", "", None)
            hands.give(now)
        answer = hands.step(play.sm, s)
        if isinstance(answer, (Done, Failed)):
            if now is order:
                return answer, keys
            assert answer == Done()
            now = order
            hands.give(order)
        elif hasattr(answer, "key"):
            keys.append(answer.key)
            assert len(keys) <= limit, keys[-12:]
        play.sm.update(1 / 60)
    raise AssertionError("no end")


def test_explore_sees_what_it_can_reach(play, assets):
    """Perinian's level 1 with nothing known of it, and no gem: every square
    that can be reached without a secret door has been seen, as the game's
    map has it, look for look; and the party is out again."""
    chart = unmapped(assets)
    outside(play, chart)
    order = Order("explore_dungeon", "learn", DOOR, depth=1)
    seen = {}

    def before(n):
        quiet(play)(n)
        if isinstance(play.screen, DungeonScreen):
            seen["map"] = play.screen.dungeon_map

    end, keys = with_light(play, Hands(chart), order, before)
    assert end == Done() and look(play.sm).place == "surface"
    dmap, levels = seen["map"], chart.levels
    reached, queue = {ENTRY[:2]}, [ENTRY[:2]]
    for x, y in queue:
        for dx, dy in KEYS:
            to = (x + dx) % DungeonMap.width, (y + dy) % DungeonMap.height
            if to not in reached and dmap.get_tile(*to, 0) not in (DungeonTile.WALL, DungeonTile.SECRET_DOOR):
                reached.add(to)
                queue.append(to)
    assert len(reached) > 100
    chart.levels.enter()  # as the visit began: the writings read are back
    for x, y in reached:
        assert levels.tile(PERINIAN, 0, x, y) is not None, (x, y)
        assert drawn_as(levels.tile(PERINIAN, 0, x, y)) == drawn_as(dmap.get_tile(x, y, 0)), (x, y)
    assert not any(levels.tile(PERINIAN, 1, x, y) for x in range(16) for y in range(16))  # depth 1: no deeper
    # Each fountain it stood on was tasted by one member, once, and the first rod touched by all
    # four; the second gives the same Mark, which one touch tells. They are known now.
    spaces = [i for i, key in enumerate(keys) if key == "space"]
    found = [tile for place, tile in levels.found() if place[:2] == (PERINIAN, 0)]
    assert found.count(DungeonTile.MARK_KINGS) == 2 and marks(play) == [["kings"]] * 4
    assert all(keys[i + 1] in "1234" for i in spaces) and len(spaces) == len(found) + 3


# --- leaving, fights, and orders for elsewhere ---------------------------------


def test_leave_in_the_dark_without_a_torch_never_passes(play, chart):
    """At the healing fountain of level 2, dark, no torch in the party."""
    stand(play, HEALS[1:])
    assert not any(m.torches for m in play.party.members)
    end, keys = run(play, given(chart, Order("leave", "", None)), quiet(play))
    assert end == Done() and look(play.sm).place == "surface"
    assert set(keys) <= {"up", "down", "left", "right", "k", "escape"} and keys.count("k") == 2
    assert not look(play.sm).lit


@pytest.mark.parametrize(
    "order",
    [Order("touch", "mark:kings", ROD), Order("drink", "hp", HEALS, 100), Order("raid", "gold", DOOR, depth=1),
     Order("leave", "", None)],
    ids=lambda order: order.does,
)  # fmt: skip
def test_a_fight_mid_job_goes_on(play, chart, order):
    """A fight between two keys of a job: the job goes on from where the
    party stands, and ends as it would have."""
    stand(play, ENTRY[:3] if order.does != "leave" else ROD[1:])
    play.party.members[1].hp -= 10
    end, keys = run(play, given(chart, order), quiet(play, fights=(4, 9, 21)))
    assert end == Done() and order.memory["fought"]
    if order.does == "touch":
        assert marks(play) == [["kings"]] * 4 and at(play) == ROD
    if order.does == "drink":
        assert all(m.hp == m.max_hp for m in play.party.members)
    if order.does == "raid":
        assert sorted(at for at in order.memory["stood"] if at in CHESTS) == CHESTS
    if order.does in ("raid", "leave"):
        assert look(play.sm).place == "surface"


def test_an_outside_order_walks_out_first(play, chart):
    """An order for a rod of another dungeon, given in Perinian: out by the
    way out first, and then on over Sosaria."""
    stand(play, ROD[1:])
    out = below.find(chart.levels, PERINIAN, (*ROD[1:], "east"), below.way_out(chart.levels, PERINIAN), ())
    hands = given(chart, Order("touch", "mark:kings", Spot(DARDIN, 11, 3, 1)))
    end, keys = run(play, hands, quiet(play), upto=out.steps + 5)
    walked = [key for key in keys if key != "escape"]  # the rod's question, closed
    assert end is None and walked[out.steps - 1] == "k" and "k" not in walked[: out.steps - 1]
    assert look(play.sm).place == "surface" and "space" not in keys and keys[-1] in KEYS.values()


# --- a chest underfoot ---------------------------------------------------------


@pytest.mark.parametrize("does, first", [("open_hand", "g"), ("open_cast", "c")])
def test_the_chest_underfoot_is_opened(play, chart, does, first):
    """Below ground the chest in reach is the one seen under the party: one try."""
    screen = stand(play, (5, 5, 0))
    assert run(play, given(chart, Order(does, "opened", None)), quiet(play)) == (Failed("dark"), [])  # none is seen
    light(play)
    random.seed(3)  # the spell works three times in four
    gold = sum(m.gold for m in play.party.members)
    end, keys = run(play, given(chart, Order(does, "opened", None)), quiet(play))
    assert end == Done() and keys[0] == first and keys.count(first) == 1
    assert screen.state.current_tile == DungeonTile.NOTHING and sum(m.gold for m in play.party.members) > gold
    assert chart.levels.tile(PERINIAN, 0, 5, 5) == DungeonTile.NOTHING  # seen gone
    assert CHEST_SPELL.letter in keys or does == "open_hand"


# --- a visit keeps to its levels; a rest goes out (stage 4b, Task 6) -----------


def test_a_raid_keeps_to_its_levels(play, chart):
    """Perinian's top three levels hold 29 chests, and the cheapest way to 24
    of them is through level 8. A raid of three levels takes no ladder
    below them: it stands on the five it has a way to within them, and out."""
    outside(play, chart)
    members = look(play.sm).members
    chests = [at for at in VISITS["raid"](chart.levels, PERINIAN, 3, ())]
    start = (*chart.levels.way_out(PERINIAN)[0], 0, "east")
    within = [list(at) for at in chests if below.find(chart.levels, PERINIAN, start, [at], members, 3)]
    assert (len(chests), len(within)) == (29, 5)
    assert all(below.find(chart.levels, PERINIAN, start, [at], members) for at in chests)  # with every level, all of them
    order = Order("raid", "gold", DOOR, depth=3)
    end, keys = run(play, given(chart, order), quiet(play), limit=4000)
    assert end == Done() and look(play.sm).place == "surface"
    stood = order.memory["stood"]
    assert sorted(at for at in stood if tuple(at) in chests) == sorted(within)
    assert max(at[2] for at in stood) == max(at[2] for at in within) == 1  # four on level 1, one on level 2


def test_a_walk_keeps_to_its_depth_only_when_told(play, chart):
    """A chest of Perinian's level 3: the only way to it dips to level 8,
    and kept to three levels there is none. One of level 2 is the same walk
    either way, and kept to one level there is none to it."""
    members, start = look(play.sm).members, ENTRY
    third = next(at for at in VISITS["raid"](chart.levels, PERINIAN, 3, ()) if at[2] == 2)
    deep = below.find(chart.levels, PERINIAN, start, [third], members)
    assert max(at[2] for at in deep.squares) == 7
    assert below.find(chart.levels, PERINIAN, start, [third], members, 3) is None
    second = next(at for at in VISITS["raid"](chart.levels, PERINIAN, 3, ()) if at[2] == 1)
    assert below.find(chart.levels, PERINIAN, start, [second], members, 2) == below.find(
        chart.levels, PERINIAN, start, [second], members
    )
    assert below.find(chart.levels, PERINIAN, start, [second], members, 1) is None
    reached = {at[:3] for _, at, _ in below.spread(chart.levels, PERINIAN, start, members, 3)}
    assert second in reached and third not in reached and max(z for _, _, z in reached) == 2


@pytest.mark.parametrize("does, need", [("rest", "hp"), ("rest_here", "open_mp")])
def test_a_rest_below_ground_walks_out_first_unless_it_is_ordered_here(play, chart, does, need):
    """The game ages the party at every 4th turn below ground: a rest is
    taken outside. The planner orders one where the party stands, beside a
    chest (the tree's rest_by_chest), and no need's name decides it."""
    stand(play, ROD[1:])
    for member in play.party.members:
        member.mp = 0
    play.party.members[1].hp = play.party.members[1].max_hp - 10
    amount = 100 if need == "hp" else CHEST_SPELL.spell.cost
    end, keys = run(play, given(chart, Order(does, need, None, amount)), quiet(play))
    assert end == Done() and "space" in keys
    if does == "rest_here":
        assert set(keys) <= {"space", "escape"} and at(play) == ROD  # escape: past what the log said
        assert any(m.mp >= CHEST_SPELL.spell.cost for m in play.party.members)
    else:
        out = keys.index("k")
        assert "space" not in keys[:out] and set(keys[out + 1 :]) == {"space"} and look(play.sm).place == "surface"
        assert all(m.hp == m.max_hp for m in play.party.members)


# --- dungeons unknown: the gem, the taster, the touch (stage 7, Task 5) --------


def explore(chart, depth=1, dungeon=PERINIAN):
    return Order("explore_dungeon", "learn", Spot(SOSARIA, *chart.ways_in(dungeon)[0]), depth=depth, taster=60)


def as_seen(assets, map_id, z):
    """Levels that know level ``z`` as the lit view draws it, square by
    square: a fountain of no kind, a rod of no Mark, a trap as floor; no plan."""
    dmap = MapLoader(assets).load_map(map_id)
    tiles = [[map_id, z, x, y, drawn_as(dmap.get_tile(x, y, z)).name] for y in range(16) for x in range(16)]
    return Levels.from_dict({"tiles": tiles, "plans": [], "words": []}, assets)


def seen_chart(assets, map_id=PERINIAN, z=0):
    chart = Chart.full(assets)
    chart.levels = as_seen(assets, map_id, z)
    return chart


def health(play, hp, max_hp=150):
    for member, now in zip(play.party.members, hp):
        member.max_hp, member.hp = max_hp, now


def test_a_member_peers_first_on_a_level_not_mapped(play, assets):
    """Lit, with nothing known: before a turn or a step, member 3, who holds
    the gems, peers. Then the plan is known and no gem more is spent on it."""
    chart = unmapped(assets)
    stand(play, ENTRY[:3])
    light(play)
    play.party.members[2].gems = 2
    end, keys = run(play, given(chart, explore(chart)), quiet(play), upto=6)
    assert keys[:3] == ["p", "3", "return"] and keys.count("p") == 1
    assert chart.levels.plan_known(PERINIAN, 0) and play.party.members[2].gems == 1
    # Each level is peered at in its turn: the tries are the level's own.
    order = explore(chart, depth=3)
    order.memory["tries"] = {f"peer {PERINIAN},0": 1, f"peer {PERINIAN},1": 1, "peer": 2}
    stand(play, (ENTRY[0], ENTRY[1], 2))
    end, keys = run(play, given(chart, order), quiet(play), upto=3)
    assert keys == ["p", "3", "return"] and chart.levels.plan_known(PERINIAN, 2)


def test_a_gem_that_shows_nothing_shuts_out_no_tasting(play, assets):
    """Peered as often as it is tried, and still no plan: it goes on to the fountain."""
    chart = unmapped(assets)
    stand(play, POISONS)
    play.party.members[2].gems = 2
    order = explore(chart)
    order.memory["tries"] = {f"peer {PERINIAN},0": 2}
    chart.levels._learn((PERINIAN, 0, *POISONS[:2]), DungeonTile.FOUNTAIN_UNTYPED)
    part = _learn(order, look(play.sm), chart)
    assert part and part.key == "space" and part.trial.startswith("taste")


def test_no_gem_is_peered_on_a_level_whose_plan_is_known(play, chart):
    stand(play, ENTRY[:3])
    light(play)
    play.party.members[0].gems = 3
    end, keys = run(play, given(chart, explore(chart)), quiet(play))
    assert end == Done() and "p" not in keys and play.party.members[0].gems == 3


def test_with_no_gem_the_visit_goes_on(play, assets):
    """Nobody holds a gem: the visit looks round and walks, as before."""
    chart = unmapped(assets)
    stand(play, ENTRY[:3])
    light(play)
    end, keys = run(play, given(chart, explore(chart)), quiet(play), upto=20)
    assert end is None and "p" not in keys and not chart.levels.plan_known(PERINIAN, 0)
    assert at(play)[1:] != ENTRY[:3] or keys[0] == "left"


def test_the_fittest_over_sixty_percent_tastes(play, assets):
    """One step from a poisoning fountain of Perinian's, its kind not known.
    Member 1 has the most HP, over 60 percent, and tastes it, once; the
    Levels learn what it is. Poisoned already, member 1 is told all the
    same (user, 2026-12-28), and nobody else is poisoned."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.FOUNTAIN_POISON, PERINIAN, level=0)
    health(play, (150, 120, 95, 110))
    play.party.members[0].status = Status.POISONED
    end, keys = run(play, given(chart, explore(chart)), quiet(play), upto=8)
    assert chart.levels.tile(PERINIAN, 0, 12, 8) == DungeonTile.FOUNTAIN_POISON
    assert keys.count("space") == 1 and keys[keys.index("space") + 1] == "1"
    assert [m.status for m in play.party.members] == [Status.POISONED, Status.GOOD, Status.GOOD, Status.GOOD]


def test_nobody_tastes_under_sixty_percent(play, assets):
    """At 60 percent and less: nobody drinks, and the visit goes on."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.FOUNTAIN_POISON, PERINIAN, level=0)
    health(play, (90, 90, 80, 60))
    order = explore(chart)
    end, keys = run(play, given(chart, order), quiet(play), upto=12)
    assert "space" not in keys and [12, 8, 0] in order.memory["stood"]
    assert chart.levels.tile(PERINIAN, 0, 12, 8) == DungeonTile.FOUNTAIN_UNTYPED
    assert order.memory["to"] != [12, 8, 0]


def test_everyone_who_lacks_its_mark_touches_a_rod_at_the_first_visit(play, assets):
    """Beside a rod of Kings whose Mark is not known. Member 1 would die of
    it; member 2 has a Mark already; of the others, member 4 has the most
    HP: member 4 touches it first, and the Levels learn its Mark. Then it is
    known to be one that members 2 and 3 lack, and they touch it before the
    party walks on (the user, 2026-12-26)."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    health(play, (ROD_HURT, 140, 100, 120))
    play.party.members[1].marks[MARK_SLOTS.index("fire")] = 1
    hp = [m.hp for m in play.party.members]
    order = explore(chart)
    end, keys = run(play, given(chart, order), quiet(play), upto=12)
    rod = order.memory["stood"][1]
    assert chart.levels.tile(PERINIAN, rod[2], rod[0], rod[1]) == DungeonTile.MARK_KINGS
    first = keys.index("space")
    assert keys.count("space") == 3 and keys[first : first + 6] == ["space", "4", "space", "3", "space", "2"]
    assert marks(play) == [[], ["fire", "kings"], ["kings"], ["kings"]]
    assert [m.hp for m in play.party.members] == hp[:1] + [h - ROD_HURT for h in hp[1:]]


def test_who_has_the_mark_a_rod_turns_out_to_give_does_not_touch_it(play, assets):
    """Members 2 and 3 have it already, so only the first and member 1 do."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    health(play, (120, 140, 140, 130))
    for member in play.party.members[1:3]:
        member.marks[MARK_SLOTS.index("kings")] = 1
    _, keys = run(play, given(chart, explore(chart)), quiet(play), upto=8)
    assert [keys[i + 1] for i, key in enumerate(keys) if key == "space"] == ["4", "1"]
    assert marks(play) == [["kings"]] * 4


def test_a_rod_whose_mark_the_toucher_has_is_known_by_it(play, assets):
    """Everyone has the Mark of Kings already: the touch gives nobody a new
    one, and the toucher had only that Mark, so the rod is one of Kings."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    for member in play.party.members:
        member.marks[MARK_SLOTS.index("kings")] = 1
    order = explore(chart)
    end, keys = run(play, given(chart, order), quiet(play), upto=8)
    rod = order.memory["stood"][1]
    assert keys.count("space") == 1 and chart.levels.tile(PERINIAN, rod[2], rod[0], rod[1]) == DungeonTile.MARK_KINGS


def test_a_rod_that_tells_nobody_anything_is_not_touched_again(play, assets):
    """The party of seed 3 (Task 10b): the toucher had several Marks, the
    rod's among them, so its touch told nothing, and it was gone back to and
    touched at every visit. A touch that gives no new Mark tells that the
    rod's is one of those its toucher had: so it is touched on by those who
    lack one it can still be, and once nobody does, or it is known, no more."""
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    have = [("kings", "fire", "snake"), ("kings", "fire", "force"), ("kings", "fire", "snake"), ("kings", "fire", "force", "snake")]
    health(play, (149, 148, 147, 146))
    for member, names in zip(play.party.members, have):
        for name in names:
            member.marks[MARK_SLOTS.index(name)] = 1
    rod = (PERINIAN, 0, *ahead(play.screen))
    order = explore(chart)
    _, keys = run(play, given(chart, order), quiet(play), upto=14)
    touched = [keys[i + 1] for i, key in enumerate(keys) if key == "space"]
    assert touched == ["1", "2"]  # the first by the most HP; the second lacks the Mark of the Snake
    assert chart.levels.tile(*rod) == DungeonTile.MARK and chart.levels.may_be(rod) == {"kings", "fire"}
    goal = (rod[2], rod[3], 0)
    left = VISITS["explore_dungeon"]
    assert goal not in left(chart.levels, PERINIAN, 1, look(play.sm).members)  # all four have both
    play.party.members[3].marks[MARK_SLOTS.index("fire")] = 0
    assert goal in left(chart.levels, PERINIAN, 1, look(play.sm).members)
    loaded = Levels.from_dict(json.loads(json.dumps(chart.levels.to_dict())), assets)
    assert loaded.may_be(rod) == {"kings", "fire"}


def test_with_all_four_marks_on_everybody_no_rod_is_touched(play, assets):
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    for member in play.party.members:
        member.marks[:] = [1] * 4
    rod, order = [*ahead(play.screen), 0], explore(chart)
    _, keys = run(play, given(chart, order), quiet(play), upto=5)
    assert order.memory["to"] and rod != order.memory["to"] and "space" not in keys


def test_nobody_touches_a_rod_that_would_kill_them(play, assets):
    chart = seen_chart(assets)
    beside(play, DungeonTile.MARK_KINGS, PERINIAN, level=0)
    health(play, (ROD_HURT,) * 4)
    order = explore(chart)
    end, keys = run(play, given(chart, order), quiet(play), upto=10)
    assert "space" not in keys and marks(play) == [[]] * 4


def test_a_dungeon_with_nothing_left_to_see_has_no_more(play, assets, chart):
    """All of it known: the visit has nothing to walk to and is out, and
    the dungeon's top has no more to tell. One not looked over has."""
    outside(play, chart)
    order = explore(chart)
    end, keys = run(play, given(chart, order), quiet(play))
    assert end == Done() and order.memory.get("no_more") is True
    blank = unmapped(assets)
    stand(play, ENTRY[:3])
    light(play)
    order = explore(blank)
    run(play, given(blank, order), quiet(play), upto=30)
    assert "no_more" not in order.memory


def explored(play, chart, dungeon, depth, gems):
    """One whole visit to ``dungeon`` from its door, by the job itself, and its
    order at the end: lit as the planner has it, with ``gems`` in one purse,
    and the party kept in health and out of fights."""
    order, calm = explore(chart, depth, dungeon), quiet(play)
    x, y = order.spot.x, order.spot.y
    play.party.x, play.party.y = next(
        (x + dx, y + dy) for dx, dy in KEYS if chart.open_to(SOSARIA, x + dx, y + dy, Transport.FOOT)
    )
    for i, member in enumerate(play.party.members):
        member.gems = 0 if i else gems

    def before(n):
        calm(n)
        for member in play.party.members:
            member.max_hp = member.hp = 2000
            member.food, member.status = 500, Status.GOOD

    end, _ = with_light(play, Hands(chart), order, before, limit=12000)
    assert end == Done() and look(play.sm).place == "surface"
    return order


@pytest.mark.parametrize("dungeon", [TIME, SNAKE])
def test_a_visit_without_gems_leaves_the_dungeon_to_another(play, assets, dungeon):
    """Behind the walls it saw there may be secret doors, which only a gem
    tells: the dungeon still has more, and is a way to learn. A visit with
    a gem for each level then finds more, and every plan."""
    chart = unmapped(assets)
    assert "no_more" not in explored(play, chart, dungeon, 8, 0).memory
    trips, sight, door = Trips(chart, load()), look(play.sm), Spot(SOSARIA, *chart.ways_in(dungeon)[0])
    assert trips.unmapped(sight, door, None) == 8 and trips.toll(sight, "explore_depths", door) < NO_WAY
    before = len(list(chart.levels.found()))
    explored(play, chart, dungeon, 8, 8)
    assert len(list(chart.levels.found())) > before
    assert Trips(chart, load()).unmapped(look(play.sm), door, None) == 0


@pytest.mark.parametrize("name", ["PERINIAN", "MINE", "FIRE", "DOOM", "SNAKE"])
def test_one_visit_with_gems_leaves_nothing_to_come_back_for(play, assets, name):
    """No light lasts on a strange wind, so nothing is seen from one, and what
    is unknown beside it is no reason to go there again; nor is what no way
    leads to, as in the first three."""
    chart, dungeon = unmapped(assets), MAP_NAME_TO_ID[name]
    order = explored(play, chart, dungeon, 8, 8)
    assert order.memory.get("no_more")
    assert Trips(chart, load()).toll(look(play.sm), "explore_depths", order.spot) == NO_WAY


def test_a_level_seen_without_a_gem_is_gone_to_again_with_one(assets):
    """All that a walk shows of levels 1 and 2 is known, and the plan of
    neither: the visit goes where a gem would show it. Once both plans are
    known, there is nothing left; and a level below its depth is no matter."""
    goals = VISITS["explore_dungeon"]
    dmap = MapLoader(assets).load_map(PERINIAN)
    tiles = [[PERINIAN, z, x, y, dmap.get_tile(x, y, z).name] for z in range(2) for y in range(16) for x in range(16)]
    said = [[PERINIAN, z, x, y, [""]] for _, z, x, y, name in tiles if name == "TIME_LORD"]
    known = {"tiles": tiles, "plans": [], "words": said}
    levels = Levels.from_dict(known, assets)
    left = set(goals(levels, PERINIAN, 2, ()))
    assert ENTRY[:3] in left and {z for _, _, z in left} == {0, 1}
    planned = Levels.from_dict({**known, "plans": [[PERINIAN, 0], [PERINIAN, 1]]}, assets)
    assert not set(goals(planned, PERINIAN, 2, ()))


def test_the_time_lord_is_heard_by_standing_before_him(play, assets):
    """In the Dungeon of Time, lit, beside the Time Lord, nothing known: he
    is seen, and the party steps onto his square and hears him."""
    chart = unmapped(assets)
    beside(play, DungeonTile.TIME_LORD, TIME)
    order = explore(chart, depth=8, dungeon=TIME)
    end, keys = run(play, given(chart, order), quiet(play), upto=30)
    lord = next((place, said) for place, said in chart.levels.words.items())
    assert lord[0] == (TIME, 7, 1, 1) and chart.levels.anew().tile(*lord[0]) == DungeonTile.TIME_LORD  # gone for this visit
    assert "card_order" in {f for _, facts in clues.read(" ".join(lord[1])) for f in facts}
