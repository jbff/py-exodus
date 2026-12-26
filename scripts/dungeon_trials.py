"""The dungeon day's trials (scripts/watch_dungeon.py): the 24 rows of the
dungeon hands' design, section 9, by their numbers.

A trial plays its row on a ``day``: it takes a game from it (a party of
level 5 beside a dungeon's door), walks the party to where the row begins
(``go_in``, ``to``, ``light``: no fight comes on that walk), gives the
row's order with ``run``, and returns what was not as the row says: an
empty list when all was. Squares are (x, y, level), the level from 0.

Where a row could not be played as written, its trial says so: a trap and
gremlins are gone once stepped on, so a party that walked in over them
cannot walk out over them (17, 18).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import Status
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.hands import below
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.field_jobs import CHEST_SPELL
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Order
from py_exodus.quest.fill import everything
from py_exodus.quest.view import Spot
from py_exodus.world.dungeon import ENTRY_FACING, ROD_HURT, SAYS, drawn_as
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonMap, DungeonTile

#: The fights of an order. NONE: the game's own switch for them is off.
#: REAL: as the dice fall. ONCE: one is thrown in, some turns into the
#: visit. THROWN: thrown in at random between the keys (trial 24).
NONE, REAL, ONCE, THROWN = "none", "real", "once", "thrown"

PERINIAN, DARDIN, FIRE, SNAKE = (MAP_NAME_TO_ID[name] for name in ("PERINIAN", "DARDIN", "FIRE", "SNAKE"))
KINGS = "mark:kings"
ROD = Spot(PERINIAN, 15, 11, 0)  # a rod of Kings on level 1
HEALS = Spot(PERINIAN, 1, 1, 1)  # the healing fountain, on level 2
CURES = Spot(PERINIAN, 15, 15, 0)  # a curing one, on level 1
POISONS = (8, 12, 0)  # a poison fountain of level 1, and the square south of it
BY_POISON = (8, 13, 0)
CHESTS = [[5, 5, 0], [9, 9, 0], [14, 15, 0], [15, 14, 0]]  # level 1's
DOORWAY = (12, 1, 0)  # a door of level 1, in a passage from the ladder east
SECRET = (6, 5, 0)  # a secret door of level 1
GUST = (11, 1, 0)  # a strange wind, in the Dungeon of Fire; the only way east of it goes through
PAST_GUST = (13, 1, 0)
#: The Dungeon of the Snake. Its rod of Kings on level 8: every way to it
#: crosses the trap on level 5. A square of level 1 from which the shortest
#: way out crosses gremlins, and one 11 keys longer goes round them.
SNAKE_ROD = Spot(SNAKE, 15, 15, 7)
SNAKE_TRAP = (15, 14, 4)
BY_GREMLINS = (14, 11, 0)
#: Dardin's Pit, level 1: two chests with no way to them but over gremlins.
BEHIND_GREMLINS = [[5, 6, 0], [6, 5, 0]]
WALK = {*KEYS.values(), "k", "d", "escape"}  # a walk's keys, and a question closed


@dataclass(frozen=True)
class Trial:
    n: int
    does: str  # the row's order
    start: str
    play: Callable[[Any], list[str]] | None  # None: the last, which plays the others again


def wrong(end: Done | Failed, want: Done | Failed | tuple[Done | Failed, ...], **claims: bool) -> list[str]:
    """What is not as the row says: the end, and each claim that is not true."""
    wants = want if isinstance(want, tuple) else (want,)
    return [f"{ENDED}{said(end)}"] * (end not in wants) + [name.replace("_", " ") for name, ok in claims.items() if not ok]


ENDED = "ended "  # how what is wrong begins when it is the end
#: Trial 24: the ends a thrown fight may rightly bring in place of the row's.
#: Any trial may also end "over", if the fights left nobody alive.
WITH_FIGHTS = {
    5: (Done(),),  # the fights' turns heal the hurt member past the rod's line (one hit point every fourth turn)
}
TOO_HURT = (4, 6, 16, 17)  # a touch: "too hurt", if a fight has left one of the living at the rod's hurt or less


def said(end: Done | Failed) -> str:
    return "done" if end == Done() else f"failed: {end.why}"


def _marked(g: Any) -> list[bool]:
    return ["kings" in m.marks for m in g.sight().members]


def _healed(g: Any) -> int:
    """The hit points the turns of touching give back: the game ages the
    party at every fourth turn below ground, and a touch each is that many."""
    return -(-len(g.members) // AGE_EVERY_OFF_SOSARIA)


def _at(g: Any) -> tuple[int, ...]:
    s = g.sight()
    return (s.map_id, s.x, s.y, s.level) if s.place == "dungeon" else (s.map_id, s.x, s.y)


def _outside(g: Any) -> bool:
    return _at(g) == tuple(g.door[:3])


def _crosses(g: Any, start: tuple, goals: Any, tile: DungeonTile, members: tuple = ()) -> bool:
    """Whether the hands' way from ``start`` crosses such a square; with no
    ``members`` nothing on the way costs, and it is the shortest."""
    way = below.find(g.chart.levels, g.dungeon, start, goals, members)
    return any(g.chart.levels.tile(g.dungeon, z, x, y) == tile for x, y, z, _ in way.squares)



def ignite(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.go_in()
    g.members[2].torches = 1
    end, keys = g.run(Order("ignite", "", None))
    return wrong(end, Done(), lit=g.sight().lit, member_3_has_one_torch_less=g.held("torches") == [0, 0, 0, 0])


def no_torch(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.go_in()
    end, keys = g.run(Order("ignite", "", None))
    return wrong(end, Failed("no torch"), i_never_pressed="i" not in keys, dark=not g.sight().lit)


def on_a_wind(day: Any) -> list[str]:
    g = day.game(FIRE)
    g.to(*GUST)
    for member in g.members:
        member.torches = 3
    end, keys = g.run(Order("ignite", "", None))
    on_wind = g.dmap.get_tile(*GUST) == DungeonTile.WIND_TRAP
    return wrong(end, Failed("strange wind"), on_a_wind=on_wind, no_torch_spent=g.held("torches") == [3] * 4)



def touch(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    hp = g.held("hp")
    end, keys = g.run(Order("touch", KINGS, ROD))
    down = [a - b for a, b in zip(hp, g.held("hp"))]
    return wrong(end, Done(), all_marked=all(_marked(g)), each_down_what_the_rod_takes=all(ROD_HURT - _healed(g) <= d <= ROD_HURT for d in down),
                 on_the_rod=_at(g) == tuple(ROD))  # fmt: skip


def too_hurt(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.members[1].hp = ROD_HURT
    end, keys = g.run(Order("touch", KINGS, ROD))
    return wrong(end, Failed("too hurt"), the_others_marked=_marked(g) == [True, False, True, True],
                 not_touched_and_alive=g.members[1].hp >= ROD_HURT and not g.members[1].is_disabled())  # fmt: skip


def one_dead(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.members[3].hp, g.members[3].status = 0, Status.DEAD
    end, keys = g.run(Order("touch", KINGS, ROD))
    return wrong(end, Done(), the_living_marked_the_dead_not=_marked(g) == [True, True, True, False])


def a_fight_on_the_way(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    hp = g.held("hp")
    order = Order("touch", KINGS, ROD)
    end, keys = g.run(order, ONCE)
    chests = [[x, y, 0] for y in range(DungeonMap.height) for x in range(DungeonMap.width)
              if g.dmap.get_tile(x, y, 0) == DungeonTile.CHEST]  # fmt: skip
    down = [a - b for a, b in zip(hp, g.held("hp"))]
    return wrong(end, Done(), all_marked=all(_marked(g)), on_the_rod=_at(g) == tuple(ROD),
                 each_down_what_the_rod_takes_or_more=min(down) >= ROD_HURT - _healed(g),
                 a_chest_where_the_fight_was=len(chests) == len(CHESTS) + 1,
                 memory_says_fought=bool(order.memory.get("fought")))  # fmt: skip


def over_a_trap(day: Any) -> list[str]:
    """Not Perinian's level 8, as the row has it: its rods have ways clear
    of every trap. The Snake's rod of Kings has none."""
    g = day.game(SNAKE)
    start = (*g.entry, ENTRY_FACING.name.lower())
    crossed = _crosses(g, start, [tuple(SNAKE_ROD[1:])], DungeonTile.PIT_TRAP, g.sight().members)
    end, keys = g.run(Order("touch", KINGS, SNAKE_ROD))
    sprung = g.dmap.get_tile(*SNAKE_TRAP) == DungeonTile.NOTHING and SAYS[DungeonTile.PIT_TRAP] in g.said()
    return wrong(end, Done(), the_way_crosses_a_trap=crossed, the_walk_went_through=sprung,
                 marked_at_the_rod=all(_marked(g)) and _at(g) == tuple(SNAKE_ROD))  # fmt: skip



def leave_lit(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g._must(Order("touch", KINGS, ROD))
    g.light()
    start = _at(g) == tuple(ROD) and g.sight().lit
    end, keys = g.run(Order("leave", "", None))
    return wrong(end, Done(), began_lit_on_the_rod=start, on_sosaria_at_the_door=_outside(g))


def leave_dark(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.to(*HEALS[1:])
    start = _at(g) == tuple(HEALS) and not g.sight().lit and not any(g.held("torches"))
    end, keys = g.run(Order("leave", "", None))
    return wrong(end, Done(), began_dark_at_the_fountain=start, on_sosaria=_outside(g),
                 never_a_pass_never_an_i=set(keys) <= WALK)  # fmt: skip


def leave_a_doorway(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.to(*DOORWAY)
    levels, here = g.chart.levels, (*DOORWAY, g.sight().facing)
    way = below.find(levels, PERINIAN, here, below.way_out(levels, PERINIAN), g.sight().members)
    start = levels.is_door(PERINIAN, DOORWAY[2], *DOORWAY[:2]) and below.key(levels, PERINIAN, here, way.squares[0]) == "down"
    end, keys = g.run(Order("leave", "", None))
    return wrong(end, Done(), began_on_a_door_facing_away=start, on_sosaria=_outside(g),
                 not_here_never_seen="NOT HERE!" not in g.said(), no_turn_in_the_doorway=keys[0] == "down")  # fmt: skip


def past_a_poison_fountain(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.to(*BY_POISON, "north")
    out = below.way_out(g.chart.levels, PERINIAN)
    crossed = _crosses(g, (*BY_POISON, "north"), out, DungeonTile.FOUNTAIN_POISON, g.sight().members)
    end, keys = g.run(Order("leave", "", None))
    well = all(m.status == Status.GOOD for m in g.members)
    return wrong(end, Done(), the_way_out_crosses_it=crossed, its_question_was_closed="escape" in keys,
                 nobody_drank=set(keys) <= WALK, nobody_poisoned=well, on_sosaria=_outside(g))  # fmt: skip


def round_gremlins_then_through(day: Any) -> list[str]:
    """Round them by ``leave``, as the row has it. Through them by a raid:
    gremlins are gone once met, so no party that walked in is behind any
    with no way round."""
    g = day.game(SNAKE)
    g.to(*BY_GREMLINS)
    here, out = (*BY_GREMLINS, g.sight().facing), below.way_out(g.chart.levels, SNAKE)
    shortest = _crosses(g, here, out, DungeonTile.GREMLINS)
    cheapest = _crosses(g, here, out, DungeonTile.GREMLINS, g.sight().members)
    end, keys = g.run(Order("leave", "", None))
    first = wrong(end, Done(), the_shortest_way_crosses_gremlins=shortest and not cheapest,
                  went_round_them=SAYS[DungeonTile.GREMLINS] not in g.said(), on_sosaria=_outside(g))  # fmt: skip
    g = day.game(DARDIN)
    order = Order("raid", "gold", g.door, depth=1)
    end, keys = g.run(order)
    stood = order.memory.get("stood", [])
    return first + wrong(end, Done(), went_through_them=SAYS[DungeonTile.GREMLINS] in g.said(),
                         stood_on_the_chests_behind=all(at in stood for at in BEHIND_GREMLINS), out_again=_outside(g))  # fmt: skip


def through_a_wind(day: Any) -> list[str]:
    g = day.game(FIRE)
    g.to(*PAST_GUST)
    g.light()
    torches = g.held("torches")
    end, keys = g.run(Order("leave", "", None))
    lit = [s.lit for s in g.sights if s.place == "dungeon"]
    return wrong(end, Done(), began_lit=lit[:1] == [True], the_light_is_out_on_the_far_side=lit[-1:] == [False],
                 it_lit_none="i" not in keys and g.held("torches") == torches,
                 through_the_wind=SAYS[DungeonTile.WIND_TRAP] in g.said(), on_sosaria=_outside(g))  # fmt: skip


def walks_out_first(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.go_in()
    for member in g.members:
        member.food = 20
    import watch_hands  # the town day's nearest shop, and its starving line

    grocer = watch_hands._nearest(everything().spots("grocer"), g.chart, g.sight())
    end, keys = g.run(Order("buy", "food", grocer, 100, shop="grocer", starving=watch_hands.STARVING))
    places = [s.place for s in g.sights if s.place != "fight"]
    out_first = keys[places.index("surface") - 1] == "k" and "dungeon" not in places[places.index("surface"):]
    return wrong(end, Done(), walked_out_first=out_first, in_the_grocers_town=g.sight().map_id == grocer.map_id,
                 food_for_all=sum(g.held("food")) >= 100 * len(g.members))  # fmt: skip



def drink_health(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.go_in()
    g.members[1].hp, g.members[3].hp = 20, 30
    end, keys = g.run(Order("drink", "hp", HEALS, 100))
    return wrong(end, Done(), all_at_full_health=all(m.hp == m.max_hp for m in g.members),
                 one_pass_and_two_answers=keys[-4:] == ["space", "2", "4", "escape"] and keys.count("space") == 1)  # fmt: skip


def drink_cure(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.go_in()
    g.members[0].status = Status.POISONED
    end, keys = g.run(Order("drink", "cured", CURES))
    return wrong(end, Done(), nobody_poisoned=all(m.status == Status.GOOD for m in g.members),
                 at_the_fountain=_at(g) == tuple(CURES))  # fmt: skip



def raid(day: Any) -> list[str]:
    g = day.game(PERINIAN)
    g.members[0].torches = 4
    order = Order("raid", "gold", g.door, depth=1)
    end, keys = g.run(order, REAL)
    stood = order.memory.get("stood", [])
    return wrong(end, Done(), on_sosaria=_outside(g), the_four_chest_squares_stood_on=all(at in stood for at in CHESTS))


def _on_a_chest(day: Any) -> Any:
    g = day.game(PERINIAN)
    g.to(*CHESTS[0])
    g.light()
    return g


def open_by_hand(day: Any) -> list[str]:
    g = _on_a_chest(day)
    end, keys = g.run(Order("open_hand", "opened", None))
    return wrong(end, Done(), the_chest_is_gone=g.dmap.get_tile(*CHESTS[0]) == DungeonTile.NOTHING, one_g=keys.count("g") == 1)


def open_by_spell(day: Any) -> list[str]:
    g = _on_a_chest(day)
    for member in g.members:
        member.mp = member.max_mp
    able = any(CHEST_SPELL.letter in m.prayers and m.mp >= CHEST_SPELL.spell.cost for m in g.sight().members)
    end, keys = g.run(Order("open_cast", "opened", None))
    return wrong(end, Done(), a_caster_with_the_magic=able, one_cast=keys.count("c") == 1)



def peer(day: Any) -> list[str]:
    g = day.game(PERINIAN, mapped=False)
    g.go_in()
    g.members[1].gems = 1
    levels = g.chart.levels
    empty = not levels.plan_known(PERINIAN, 0)
    end, keys = g.run(Order("peer", "", None))
    return wrong(end, Done(), the_map_began_empty=empty, the_plan_is_known=levels.plan_known(PERINIAN, 0),
                 a_secret_door_told_from_a_wall=levels.tile(PERINIAN, SECRET[2], *SECRET[:2]) == DungeonTile.SECRET_DOOR,
                 one_gem_less=g.held("gems") == [0] * 4)  # fmt: skip


def no_gem(day: Any) -> list[str]:
    g = day.game(PERINIAN, mapped=False)
    g.go_in()
    end, keys = g.run(Order("peer", "", None))
    return wrong(end, Failed("no gem"), nothing_pressed=not keys)


def explore(day: Any) -> list[str]:
    g = day.game(PERINIAN, mapped=False)
    g.members[0].torches = 10
    end, keys = g.run(Order("explore_dungeon", "learn", g.door, depth=1), planner=True)
    levels, dmap = g.chart.levels, MapLoader(day.assets).load_map(PERINIAN)  # the map as a visit begins
    reached, queue = {g.entry[:2]}, [g.entry[:2]]
    for x, y in queue:  # every square of level 1 with a way through no secret door
        for dx, dy in KEYS:
            to = (x + dx) % DungeonMap.width, (y + dy) % DungeonMap.height
            if to not in reached and dmap.get_tile(*to, 0) not in (DungeonTile.WALL, DungeonTile.SECRET_DOOR):
                reached.add(to)
                queue.append(to)
    levels.enter()  # as the visit began: the writings read are back
    seen = [levels.tile(PERINIAN, 0, x, y) for x, y in reached]
    known = [place for place, _ in levels.found() if place[:2] == (PERINIAN, 0)]
    # Tasted or touched by one member each, and the first rod by the others too: they lack its Mark.
    marked = all(_marked(g))
    tried = marked and keys.count("space") == len(known) + len(g.members) - 1
    agree = all(t is not None and drawn_as(t) == drawn_as(dmap.get_tile(x, y, 0)) for t, (x, y) in zip(seen, reached))
    return wrong(end, Done(), on_sosaria=_outside(g), every_square_reached_was_seen=None not in seen,
                 the_notes_agree_with_the_map=agree, each_fountain_and_rod_is_known_and_all_have_the_mark=tried)  # fmt: skip


TRIALS = (  # each start is its row's in the design (section 9), word for word: tests/test_hands_day.py
    Trial(1, "ignite", "Perinian, the entry ladder, dark; member 3 holds the only torch", ignite),  # fmt: skip
    Trial(2, "ignite", "The same, nobody holds a torch", no_torch),  # fmt: skip
    Trial(3, "ignite", "On a strange wind (the Dungeon of Fire, level 1), dark, torches held", on_a_wind),  # fmt: skip
    Trial(4, "touch", "Sosaria, beside Perinian's door; all alive, full health", touch),  # fmt: skip
    Trial(5, "touch", "As 4, one member at 50 HP or less", too_hurt),  # fmt: skip
    Trial(6, "touch", "As 4, one member dead", one_dead),  # fmt: skip
    Trial(7, "leave", "Perinian, the rod's square, lit", leave_lit),  # fmt: skip
    Trial(8, "leave", "Perinian, level 2, at the healing fountain; dark, no torch in the party", leave_dark),  # fmt: skip
    Trial(9, "leave", "Perinian, level 1, standing on a door, facing the way the route does not go", leave_a_doorway),  # fmt: skip
    Trial(10, "drink", "Perinian, the entry; two members hurt", drink_health),  # fmt: skip
    Trial(11, "drink", "Perinian, the entry; one member poisoned", drink_cure),  # fmt: skip
    Trial(12, "leave", "Perinian, level 1, a start from which the cheapest way out crosses a poison fountain", past_a_poison_fountain),  # fmt: skip
    Trial(13, "raid", "Sosaria, beside Perinian's door; four torches", raid),  # fmt: skip
    Trial(14, "open_hand", "Perinian, standing on a chest of level 1, lit (in the dark the chest jobs fail \"dark\")", open_by_hand),  # fmt: skip
    Trial(15, "open_cast", "The same, lit, a caster with the magic", open_by_spell),  # fmt: skip
    Trial(16, "touch", "A walk of trial 4 with a fight started between two of its keys", a_fight_on_the_way),  # fmt: skip
    Trial(17, "touch", "Sosaria, beside the door of the Dungeon of the Snake: every way to its rod of Kings (level 8) crosses the trap at (15, 14) on level 5", over_a_trap),  # fmt: skip
    Trial(18, "leave", "The Snake, level 1, at (14, 11): the shortest way out crosses gremlins, a way 11 keys longer goes round. Then Dardin's Pit from its door: two chests of level 1 have no way but over gremlins", round_gremlins_then_through),  # fmt: skip
    Trial(19, "leave", "A walk through a stretch of strange wind, torches held", through_a_wind),  # fmt: skip
    Trial(20, "peer", "Perinian, level 1, the map of that level empty; member 2 holds a gem", peer),  # fmt: skip
    Trial(21, "peer", "The same, nobody holds a gem", no_gem),  # fmt: skip
    Trial(22, "explore_dungeon", "Sosaria, beside Perinian's door; the dungeon's map empty; torches held, one lit whenever it is dark, as the planner will have it", explore),  # fmt: skip
    Trial(23, "buy", "Perinian, level 1; the order's spot is the grocer of a town", walks_out_first),  # fmt: skip
    Trial(24, "", "Every trial above, with fights thrown in at random between keys", None),  # fmt: skip
)
