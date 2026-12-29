"""Who the party has seen and talked to in the towns, and what of a town it
has yet to see: for the notebook's boxes alone (user, 2026-12-28: "it checks
once you've been to both montrs"). No autoplay reads it.

It lives in the notebook (``party.discovery``) as ``folk``: map id (a string)
-> ``met`` {a person's number in that town: [x, y], where last seen} and
``heard`` [numbers], kept in every game by the note-taker (notetaker.watch_map).
The people of a town are the same at every visit, and so are their numbers.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable
from typing import Any, NamedTuple

from py_exodus.autoplay import discovery, map_memory
from py_exodus.constants import Transport
from py_exodus.world.field_of_view import compute_fov
from py_exodus.world.tile_effects import lets_in

Square = tuple[int, int]
_BESIDE = ((1, 0), (-1, 0), (0, 1), (0, -1))
#: Land with nothing built on it: where it runs in from the edge of the map it
#: is the country round the town, and nobody need look it over.
_COUNTRY = frozenset({"grass", "brush", "forest"})


def is_townsfolk(npc: Any) -> bool:
    """Someone with a word for a passer-by: no guard, shopkeeper, Lord
    British, animal, or anyone who attacks."""
    return (
        npc.number >= 0
        and getattr(npc.tile_def, "rule", "") in ("person", "merchant")
        and npc.tile_name not in ("guard", "lord_british")
        and npc.vendor is None
        and npc.movement != "ATTACK_AVATAR"
        and not npc.turned
    )


def record(party: Any, nb: dict, map_id: int, npcs: Iterable[Any]) -> dict[str, Any]:
    """What is known of the town's people. With nothing kept yet: what an
    older save tells of them (not written in the notebook here)."""
    return nb.get("folk", {}).get(str(map_id)) or _from_before(party, nb, map_id, npcs)


def note(party: Any, nb: dict, map_id: int, npcs: Collection[Any], seen: Collection[Square], heard: Collection[int]) -> None:
    """Who is in sight on the squares ``seen``, and who has just been talked to."""
    folk = nb.setdefault("folk", {}).setdefault(str(map_id), record(party, nb, map_id, npcs))
    for npc in filter(is_townsfolk, npcs):
        if (npc.x, npc.y) in seen or npc.number in heard:
            folk["met"][str(npc.number)] = [npc.x, npc.y]
        if npc.number in heard and npc.number not in folk["heard"]:
            folk["heard"].append(npc.number)


def _from_before(party: Any, nb: dict, map_id: int, npcs: Iterable[Any]) -> dict[str, Any]:
    """From a save older than ``folk``: whoever belongs on a square the party
    has seen was met; and those were heard whom an autoplay's own book names,
    or whose line, which nobody else there has, is in the log."""
    from py_exodus.autoplay.subgoal import place_name

    people = list(filter(is_townsfolk, npcs))
    seen = map_memory.bits(map_memory.seen_hex(nb, map_id))
    met = {str(n.number): [n.start_x, n.start_y] for n in people if discovery.is_seen(seen, n.start_x, n.start_y)}
    spoken = {tuple(at) for at in nb.get("talked", {}).get(str(map_id), ())}
    knows = party.autoplay2_knows() if hasattr(party, "autoplay2_knows") else None
    numbers = set(((knows or {}).get("book") or {}).get("heard_in", {}).get(str(map_id), ()))
    said = [n.conversation and discovery.normalize(n.conversation) for n in people]
    lines = [frag for frag, where in nb.get("heard", ()) if where == place_name(map_id)]
    heard = [
        n.number for n, line in zip(people, said)
        if n.number in numbers or (n.start_x, n.start_y) in spoken
        or line and said.count(line) == 1 and any(frag in line for frag in lines)
    ]
    return {"met": met, "heard": heard}


class Left(NamedTuple):
    """What is left to hear in a town, as far as the party knows."""

    people: bool  # someone it has seen, and can walk up to
    shut_in: bool  # someone it has seen, behind a locked door
    unseen: bool  # some of its streets, or what a locked door shows from in front of it


def left(party: Any, nb: dict, map_id: int, game_map: Any, gate: Square) -> Left:
    """``game_map``: the town as it is at a new visit, entered at ``gate``.
    Someone seen where there is no way to at all does not count."""
    bits = map_memory.bits(map_memory.seen_hex(nb, map_id))
    seen = {(x, y) for x in range(game_map.width) for y in range(game_map.height) if discovery.is_seen(bits, x, y)}
    folk = record(party, nb, map_id, game_map.npcs)
    waiting = [tuple(at) for who, at in folk["met"].items() if int(who) not in folk["heard"]]
    streets = _walk(game_map, party, gate, seen)
    all_of_it = _walk(game_map, party, gate, seen, doors=True)
    near = [_spoken_from(game_map, at) for at in waiting]
    return Left(
        people=any(squares & streets for squares in near),
        shut_in=any(squares & all_of_it and not squares & streets for squares in near),
        unseen=not to_see(game_map, party, gate) <= seen,
    )


def to_see(game_map: Any, party: Any, gate: Square) -> set[Square]:
    """What there is to look over in a town: the ground to walk on, but the
    country round it; and behind each locked door by it, what shows from in
    front of the door."""
    streets = _walk(game_map, party, gate)
    behind = _walk(game_map, party, gate, doors=True) - streets
    fronts = [(x, y) for x, y in streets if any(_is_door(game_map, (x + dx, y)) for dx in (-1, 1))]
    return (streets - _outside(game_map)).union(*(behind & compute_fov(game_map, *at) for at in fronts))


def _beside(at: Square) -> list[Square]:
    return [(at[0] + dx, at[1] + dy) for dx, dy in _BESIDE]


def _is_door(game_map: Any, at: Square) -> bool:
    return getattr(game_map.get_tile(*at), "rule", "") == "locked_door"


def _walk(game_map: Any, party: Any, start: Square, known: Collection[Square] | None = None, doors: bool = False) -> set[Square]:
    """The squares the party can walk to, over those ``known`` alone if they
    are given; with ``doors`` through the locked ones too, which open east
    and west only. People are no walls: they move, or can be made to."""
    out, todo = {start}, [start]
    while todo:
        at = todo.pop()
        for to in _beside(at):
            if to in out or not (0 <= to[0] < game_map.width and 0 <= to[1] < game_map.height):
                continue
            if known is not None and to not in known:
                continue
            if lets_in(game_map.get_tile(*to), Transport.FOOT, party) or doors and to[1] == at[1] and _is_door(game_map, to):
                out.add(to)
                todo.append(to)
    return out


def _spoken_from(game_map: Any, at: Square) -> set[Square]:
    """Where to stand to talk to someone: beside them, or across a counter
    (screens/town.py, _talk_to_direction)."""
    out = set(_beside(at))
    for dx, dy in _BESIDE:
        tile = game_map.get_tile(at[0] + dx, at[1] + dy)
        if tile is not None and tile.rule == "signs":
            out.add((at[0] + 2 * dx, at[1] + 2 * dy))
    return out


def _outside(game_map: Any) -> set[Square]:
    """The country round the town: open land that runs in from the edge of
    the map, but for what has a wall on all four sides (Dawn's woods)."""
    wide, high = game_map.width, game_map.height
    names = {(x, y): getattr(game_map.get_tile(x, y), "name", "") for x in range(wide) for y in range(high)}
    todo = [at for at, name in names.items() if name in _COUNTRY and (at[0] in (0, wide - 1) or at[1] in (0, high - 1))]
    out = set(todo)
    while todo:
        for to in _beside(todo.pop()):
            if to not in out and names.get(to) in _COUNTRY:
                out.add(to)
                todo.append(to)
    walls = [at for at, name in names.items() if name == "wall"]
    west, east, north, south = {}, {}, {}, {}
    for x, y in walls:
        west[y], east[y] = min(west.get(y, x), x), max(east.get(y, x), x)
        north[x], south[x] = min(north.get(x, y), y), max(south.get(x, y), y)
    return {
        (x, y) for x, y in out
        if not (west.get(y, wide) < x < east.get(y, -1) and north.get(x, high) < y < south.get(x, -1))
    }
