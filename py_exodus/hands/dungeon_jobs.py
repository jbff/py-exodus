"""The jobs done below ground: lighting a torch, peering at a gem, touching a
rod, drinking at a fountain, a raid, an exploration, and leaving. The way in
and out is every job's (order.enter), and the walk is Go's: it lights
nothing, and a fight on it is fought by the hands. A fountain or a rod asks
its question after every command made on its square: only ``drink`` and
``touch`` answer it, on the order's own spot, and the hands close every other.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from itertools import product

from py_exodus.hands import below
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, Chart
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.levels import Levels
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.shops import hurt
from py_exodus.world.dungeon import FOUNTAIN_TILES, LADDERS_DOWN, MARK_TILES, ROD_HURT
from py_exodus.world.map import DungeonMap, DungeonTile

#: By need: how badly a member lacks what the order's fountain gives, with
#: the order's amount; 0: not at all.
THIRST: dict[str, Callable[[Member, int], float]] = {"hp": hurt, "cured": lambda m, _: m.status == "poisoned"}
#: What an exploration stands on, to learn what it is.
_TO_TRY = FOUNTAIN_TILES | MARK_TILES | {DungeonTile.CHEST}


def ignite(order: Order, sight: Sight, chart: Chart) -> Next:
    """The view is lit: by a torch of whoever holds the most, dead or alive
    (the game lights a dead member's too). Not on a strange wind, where a
    light does not last the turn."""
    if sight.lit:
        return Done()
    if sight.place != "dungeon":
        return Failed("not there")
    if chart.levels.tile(sight.map_id, sight.level, sight.x, sight.y) == DungeonTile.WIND_TRAP:
        return Failed("strange wind")
    holder = _holder(sight, "torches")
    return attempt(order, Do("i", (("ignite:member", str(holder)),), "ignite")) if holder else Failed("no torch")


def peer(order: Order, sight: Sight, chart: Chart) -> Next:
    """The plan of the level the party is on is known: from a gem of whoever
    holds the most. The plan is noted while it is up, as all that is seen."""
    if sight.place != "dungeon":
        return Failed("not there")
    if chart.levels.plan_known(sight.map_id, sight.level):
        return Done()
    holder = _holder(sight, "gems")
    return attempt(order, Do("p", (("peer:member", str(holder)),), "peer")) if holder else Failed("no gem")


def _holder(sight: Sight, things: str) -> int | None:
    """Who holds the most of them, by their number in the party; None: nobody any."""
    held = {i: getattr(m, things) for i, m in enumerate(sight.members, 1)}
    return max((i for i in held if held[i]), key=held.__getitem__, default=None)


def touch(order: Order, sight: Sight, chart: Chart) -> Next:
    """Every living member has the Mark the order is for, from the rod on
    ``order.spot``: one member a command, and none whom the rod would kill.
    Whether to heal them first is the planner's."""
    mark = order.need.removeprefix("mark:")
    unmarked = [i for i, m in sight.living.items() if mark not in m.marks]
    way = _to_spot(order, sight, chart, MARK_TILES) if unmarked else Done()
    if way:
        return way
    who = next((i for i in unmarked if sight.living[i].hp > ROD_HURT), None)
    return attempt(order, Do("space", (("rod:member", str(who)),), f"touch for {who}")) if who else Failed("too hurt")


def drink(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living lacks what the order is for: health up to its amount,
    or being rid of poison. On the fountain of ``order.spot`` everyone who
    lacks it drinks, in one command; the game asks again after each."""
    if order.need not in THIRST:
        return Failed("not built")
    thirsty = [i for i, m in sight.living.items() if THIRST[order.need](m, order.amount)]
    way = _to_spot(order, sight, chart, FOUNTAIN_TILES) if thirsty else Done()
    return way or attempt(order, Do("space", tuple(("fountain:member", str(i)) for i in thirsty), "drink"))


def _to_spot(order: Order, sight: Sight, chart: Chart, kinds: Collection[DungeonTile]) -> Next | None:
    """The way to the order's spot below ground, which holds one of
    ``kinds`` as far as is known; None: the party stands on it."""
    spot = order.spot
    known = chart.levels.tile(spot.map_id, spot.z, spot.x, spot.y)
    if known is not None and known not in kinds:
        return Failed("not there")
    at = spot.x, spot.y, spot.z
    return enter(order, sight, chart) or (None if (sight.x, sight.y, sight.level) == at else Walk(spot.map_id, (at,)))


def leave(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of the dungeon, by the nearest way out. It works in the dark."""
    if sight.place != "dungeon":
        return Done()
    return Walk(sight.map_id, below.way_out(chart.levels, sight.map_id))


def raid(order: Order, sight: Sight, chart: Chart) -> Next:
    """One visit to the dungeon behind the door ``order.spot``: onto each
    chest square of its top ``order.depth`` levels, then out. Opening a
    chest is another order's: one the planner left is passed by."""
    return _visit(order, sight, chart, _chests)


def explore_dungeon(order: Order, sight: Sight, chart: Chart) -> Next:
    """As the raid, but onto each square from which something not yet seen
    can be seen, and each chest, fountain and rod, until there is nothing
    left to look at that the party knows a way to. The lit view shows what
    is ahead and beside the party: what is behind it is beside it after a
    turn; in a doorway, where none is made, a step back shows it."""
    levels, here = chart.levels, (sight.x, sight.y, sight.level)
    if sight.place == "dungeon" and sight.lit and _unseen_beside(levels, sight.map_id, *here):
        return Do("down" if levels.is_door(sight.map_id, here[2], *here[:2]) else "left")
    return _visit(order, sight, chart, _to_see)


def _visit(
    order: Order, sight: Sight, chart: Chart, goals: Callable[[Levels, int, int], Iterator[below.Goal]]
) -> Next:  # fmt: skip
    """In, to each goal in turn, and out. The memory holds the squares
    ``stood`` on in this visit, and the goal it walks ``to``: the nearest it
    knows a way to, kept until stood on; None once none is left, and the
    way is out. A visit cut short is over: the next begins at the door,
    with nothing remembered, as the dungeon is new."""
    memory, levels = order.memory, chart.levels
    dungeon = chart.leads_to(order.spot.x, order.spot.y)
    if dungeon is None:
        return Failed("not there")
    if sight.map_id != dungeon:
        if "to" in memory and memory["to"] is None:
            return Done()
        memory.pop("stood", None), memory.pop("to", None)
        return enter(order, sight, chart, dungeon)
    here = [sight.x, sight.y, sight.level]
    stood = memory.setdefault("stood", [])
    if here not in stood:
        stood.append(here)
    if memory.get("to", here) in stood:
        left = [at for at in goals(levels, dungeon, order.depth) if list(at) not in stood]
        found = left and below.find(levels, dungeon, (*here, sight.facing), left, sight.members)
        memory["to"] = list(found.squares[-1][:3]) if found else None
    if memory["to"] is None:
        return Walk(dungeon, below.way_out(levels, dungeon))
    return Walk(dungeon, (tuple(memory["to"]),))


def _known(levels: Levels, map_id: int, depth: int) -> Iterator[tuple[below.Goal, DungeonTile]]:
    """Each square of the top ``depth`` levels that is known, and what is there now."""
    for z, y, x in product(range(min(depth, DungeonMap.levels)), range(DungeonMap.height), range(DungeonMap.width)):
        tile = levels.tile(map_id, z, x, y)
        if tile is not None:
            yield (x, y, z), tile


def _chests(levels: Levels, map_id: int, depth: int) -> Iterator[below.Goal]:
    return (at for at, tile in _known(levels, map_id, depth) if tile == DungeonTile.CHEST)


def _to_see(levels: Levels, map_id: int, depth: int) -> Iterator[below.Goal]:
    """The squares an exploration walks to: a chest, a fountain, a rod; a
    square that can be stood on beside one not known; and the foot of a
    ladder down not yet taken."""
    for (x, y, z), tile in _known(levels, map_id, depth):
        if tile in _TO_TRY or (tile != DungeonTile.WALL and _unseen_beside(levels, map_id, x, y, z)):
            yield x, y, z
        if tile in LADDERS_DOWN and z + 1 < depth and levels.tile(map_id, z + 1, x, y) is None:
            yield x, y, z + 1


def _unseen_beside(levels: Levels, map_id: int, x: int, y: int, z: int) -> bool:
    return any(levels.tile(map_id, z, x + dx, y + dy) is None for dx, dy in BESIDE)
