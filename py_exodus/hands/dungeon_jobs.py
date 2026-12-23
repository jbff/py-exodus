"""The jobs done below ground: lighting a torch, peering at a gem, touching a
rod, drinking at a fountain, a raid, an exploration (which peers, tastes and
touches to learn), and leaving, a town as well. The way in
and out is every job's (order.enter), and the walk is Go's: it lights
nothing, and a fight on it is fought by the hands. A fountain or a rod asks
its question after every command made on its square: only ``drink`` and
``touch`` answer it, on the order's own spot, and an exploration, on one of no
known kind; the hands close every other.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from itertools import product

from py_exodus.hands import below
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.levels import Levels, Place
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.pursuit import out_of_town
from py_exodus.hands.shops import LACKS
from py_exodus.world.dungeon import (
    FOUNTAIN_TILES,
    LADDERS_DOWN,
    LADDERS_UP,
    MARK_TILES,
    ROD_HURT,
)
from py_exodus.world.map import DungeonMap, DungeonTile

#: Where nothing is seen from: a wall, and a strange wind, on which no light lasts.
_NO_LOOKOUT = frozenset({DungeonTile.WALL, DungeonTile.WIND_TRAP})


def ignite(order: Order, sight: Sight, chart: Chart) -> Next:
    """The view is lit: by a torch of whoever holds the most, dead or alive
    (the game lights a dead member's too). Not on a strange wind, where a
    light does not last the turn."""
    if sight.lit:
        return Done()
    if sight.place != "dungeon":
        return Failed("not there")
    if chart.levels.windy(sight.map_id, sight.level, sight.x, sight.y):
        return Failed("strange wind")
    holder = sight.holder("torches")
    return attempt(order, Do("i", (("ignite:member", str(holder)),), "ignite")) if holder else Failed("no torch")


def peer(order: Order, sight: Sight, chart: Chart) -> Next:
    """The plan of the level the party is on is known: from a gem of whoever
    holds the most. The plan is noted while it is up, as all that is seen."""
    if sight.place != "dungeon":
        return Failed("not there")
    if chart.levels.plan_known(sight.map_id, sight.level):
        return Done()
    holder, level = sight.holder("gems"), f"peer {sight.map_id},{sight.level}"
    return attempt(order, Do("p", (("peer:member", str(holder)),), level)) if holder else Failed("no gem")


def touch(order: Order, sight: Sight, chart: Chart) -> Next:
    """Every living member has the Mark the order's need names after its
    colon ("mark:kings"), from the rod on ``order.spot``: one member a
    command, and none whom the rod would kill. With only such members left
    it has failed, wherever the party is. Whether to heal them first is
    the planner's."""
    mark = order.need.rpartition(":")[2]
    unmarked = [i for i, m in sight.living.items() if mark not in m.marks]
    if not unmarked:
        return Done()
    who = next((i for i in unmarked if sight.living[i].hp > ROD_HURT), None)
    if who is None:
        return Failed("too hurt")
    way = _to_spot(order, sight, chart, MARK_TILES)
    return way or attempt(order, Do("space", (("rod:member", str(who)),), f"touch for {who}"))


def drink(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living lacks what the order is for: health up to its amount,
    or being rid of poison. On the fountain of ``order.spot`` everyone who
    lacks it drinks, in one command; the game asks again after each."""
    if order.need not in LACKS:
        return Failed("not built")
    thirsty = [i for i, m in sight.living.items() if LACKS[order.need](m, order.amount)]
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
    """Out to Sosaria, by the nearest way out: of a dungeon, in the dark too,
    or of a town, past its guards if they hunt the party."""
    if sight.place == "town" and sight.map_id != SOSARIA:
        return out_of_town(order, sight, chart)
    return enter(order, sight, chart, SOSARIA) or Done()


def raid(order: Order, sight: Sight, chart: Chart) -> Next:
    """One visit to the dungeon behind the door ``order.spot``: onto each
    chest square of its top ``order.depth`` levels that has a way within
    them, then out. Opening a chest is another order's: one the planner
    left is passed by."""
    return _visit(order, sight, chart)


def explore_dungeon(order: Order, sight: Sight, chart: Chart) -> Next:
    """As the raid, but onto each square from which something not yet seen
    can be seen, each fountain and rod not known and the Time Lord not
    heard, until there is nothing left to look at that the party knows a
    way to: no chest, which is a raid's, so a dungeon with nothing to learn
    that the party can walk to is no way to learn (player/trips.py). The lit view shows what is ahead and beside the party:
    what is behind it is beside it after a turn; in a doorway, where none is
    made, a step back shows it. A member first learns what can be learnt
    where the party stands (``_learn``). Out of things to walk to, the
    dungeon has ``no_more``, whatever is left that no way leads to: never
    while there is more to learn on a square it stood on, as on a level come
    to whose plan is not known, so a visit short of gems leaves it to another."""
    levels, here = chart.levels, (sight.x, sight.y, sight.level)
    inside = sight.place == "dungeon" and sight.map_id == chart.leads_to(order.spot.x, order.spot.y)
    learn = _learn(order, sight, chart) if inside and sight.level < order.depth else None
    if learn:
        return learn
    if sight.place == "dungeon" and sight.lit and _unseen_beside(levels, sight.map_id, *here):
        return Do("down" if levels.is_door(sight.map_id, here[2], *here[:2]) else "left")
    leaving = order.memory.get("to", ()) is None  # what it learns on the way out is for another visit
    walk = _visit(order, sight, chart)
    done = inside and not leaving and order.memory.get("to", ()) is None and levels.way_out(sight.map_id)
    if done:
        left = _to_see(levels, sight.map_id, order.depth, sight.members)
        if not any(list(at) in order.memory["stood"] for at in left):
            order.memory["no_more"] = True
    return walk


def _learn(order: Order, sight: Sight, chart: Chart) -> Do | None:
    """On a level whose plan is not known, a member who holds a gem peers.
    On a fountain of no known kind the fittest member who is not poisoned
    (a poisoned one is told nothing by a poisoning fountain) tastes it, if
    over the order's ``taster`` percent of their most HP. On a rod of no
    known Mark one member touches it whom it would not kill and who lacks a
    Mark it can be (``_rod_tells``): of those, the one with the fewest Marks,
    whom any Mark tells most, and of them the one with the most HP. What was
    tried often enough shuts out none of the others. None: nothing."""
    levels, at = chart.levels, (sight.map_id, sight.level, sight.x, sight.y)
    tile, square = levels.tile(*at), f"{sight.x},{sight.y},{sight.level}"
    living = sight.living
    fit = [i for i, m in living.items() if m.status == "good"]
    taster = max(fit, key=lambda i: living[i].hp, default=None)
    able = [i for i, m in living.items() if m.hp > ROD_HURT and _rod_tells(levels, at, [m])]
    toucher = min(able, key=lambda i: (len(living[i].marks), -living[i].hp), default=None)
    parts: list[Next] = []
    if not levels.plan_known(*at[:2]) and sight.holder("gems"):
        parts.append(peer(order, sight, chart))
    if tile == DungeonTile.FOUNTAIN_UNTYPED and taster and living[taster].hp * 100 > order.taster * living[taster].max_hp:
        parts.append(attempt(order, Do("space", (("fountain:member", str(taster)),), f"taste {square}")))
    if tile == DungeonTile.MARK and toucher:
        parts.append(attempt(order, Do("space", (("rod:member", str(toucher)),), f"touch {square} of {len(levels.may_be(at))}")))
    return next((part for part in parts if isinstance(part, Do)), None)


def _visit(order: Order, sight: Sight, chart: Chart) -> Next:
    """In, to each goal in turn, and out. The memory holds the squares
    ``stood`` on in this visit, and the goal it walks ``to``: the nearest it
    knows a way to, kept until stood on; None once none is left, and the
    way is out. It keeps to the order's levels: a goal with no way within
    them is passed by. A visit cut short is over: the next begins at the door,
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
        left = [at for at in VISITS[order.does](levels, dungeon, order.depth, sight.members) if list(at) not in stood]
        found = left and below.find(levels, dungeon, (*here, sight.facing), left, sight.members, order.depth)
        memory["to"] = list(found.squares[-1][:3]) if found else None
    if memory["to"] is None:
        return Walk(dungeon, below.way_out(levels, dungeon))
    return Walk(dungeon, (tuple(memory["to"]),), depth=order.depth)


def _known(levels: Levels, map_id: int, depth: int) -> Iterator[tuple[below.Goal, DungeonTile]]:
    """Each square of the top ``depth`` levels that is known, and what is there now."""
    for z, y, x in product(range(min(depth, DungeonMap.levels)), range(DungeonMap.height), range(DungeonMap.width)):
        tile = levels.tile(map_id, z, x, y)
        if tile is not None:
            yield (x, y, z), tile


def _chests(levels: Levels, map_id: int, depth: int, _: tuple[Member, ...]) -> Iterator[below.Goal]:
    return (at for at, tile in _known(levels, map_id, depth) if tile == DungeonTile.CHEST)


def _to_see(levels: Levels, map_id: int, depth: int, members: tuple[Member, ...]) -> Iterator[below.Goal]:
    """The squares an exploration walks to, to learn: a fountain of no
    known kind; a rod that can still tell one of them something; the Time Lord, not yet heard; a square that can be stood on
    with a light, beside one not known; and where the party comes onto a level whose plan is
    not known, by the way in or at the foot of a ladder down: a gem shows
    there what no walk does, as a secret door looks like a wall."""
    for (x, y, z), tile in _known(levels, map_id, depth):
        unheard = tile == DungeonTile.TIME_LORD and (map_id, z, x, y) not in levels.words
        rod = tile == DungeonTile.MARK and _rod_tells(levels, (map_id, z, x, y), members)
        if rod or tile == DungeonTile.FOUNTAIN_UNTYPED or unheard or (tile not in _NO_LOOKOUT and _unseen_beside(levels, map_id, x, y, z)):
            yield x, y, z
        if z == 0 and tile in LADDERS_UP and not levels.plan_known(map_id, 0):
            yield x, y, 0
        if tile in LADDERS_DOWN and z + 1 < depth and not levels.plan_known(map_id, z + 1):
            yield x, y, z + 1


def _rod_tells(levels: Levels, rod: Place, members: Iterable[Member]) -> bool:
    """One of the living lacks a Mark that the rod can be: a touch of it gives
    a Mark, or tells that it is one of fewer (levels.py)."""
    return any(m.alive and levels.may_be(rod) - m.marks for m in members)


#: By job: what a visit walks to.
VISITS = {"raid": _chests, "explore_dungeon": _to_see}


def _unseen_beside(levels: Levels, map_id: int, x: int, y: int, z: int) -> bool:
    return any(levels.tile(map_id, z, x + dx, y + dy) is None for dx, dy in BESIDE)
