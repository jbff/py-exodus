"""Discovery mode in the dungeons: what the party has seen, and clearing.

User decisions, 2026-12-12 (discovery mode's third iteration):

1. **Sight.** In a dungeon the party knows what it has seen: the 3D view's
   cells, up to ``SIGHT_DEPTH`` ahead in the way it faces and the cell on
   each side of each (the stone view's MAX_DEPTH, one cell of its width).
   A wall, door or secret door ends the line; a secret door looks like a
   wall (it is drawn as one). A gem's Peer shows a level's layout (walls,
   doors, secret doors, ladders) and only "something here" for the rest
   (``gem_view.dungeon_piece``); it is a shortcut the party may buy, no
   longer needed to walk a level.
2. **Learned by use.** Every fountain looks the same, and so does every
   mark: a fountain is known once someone drinks from it, a mark once it
   is touched (or once every member wears it). Traps, strange winds and
   gremlins look like floor and can catch the party; a wind is known once
   stood on, a trap once sprung (it is back on the next visit, and is then
   walked around).
3. **Clearing by strength.** A level is cleared when every cell the party
   can reach on it has been seen, and its chests, fountains and marks
   visited. The party clears down to ``clear_depth`` (deeper as it levels)
   and comes back deeper later. Dungeon raids (``dungeon_raid``) wait
   until all seven dungeons are cleared to the bottom.

The notebook keeps, per dungeon (map id as a string): ``dseen``
(cells seen: 256 bytes as hex, a 16x16 bit set per level), ``dlearned`` ({"x,y,z": tile name}),
``dexhausted`` (the deepest level a visit found nothing left above), and
``dcleared`` ([map id, z] levels cleared; they count as peered) and
``dstuck`` (the level a visit found no way down from: a gem is wanted).
"""
from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

from py_exodus.world.map import DungeonMap, DungeonTile

if TYPE_CHECKING:
    from py_exodus.entities.party import Party

#: The dungeons, by map id.
DUNGEONS = (14, 15, 16, 17, 18, 19, 20)
SIZE = DungeonMap.width
LEVELS = 8
_LEVEL_BYTES = SIZE * SIZE // 8
_MAP_BYTES = _LEVEL_BYTES * LEVELS
#: Cells ahead the stone view draws (DungeonRenderer.MAX_DEPTH).
SIGHT_DEPTH = 6
#: Clearing starts at this (second-best member's) level.
CLEAR_LEVEL = 3
#: Torches wanted before a clearing trip (a light caster also does).
CLEAR_TORCHES = 4
#: Food every living member sets out with.
CLEAR_FOOD = 100
#: A party this rich stocks up for clearing (user 2026-12-14: "corner store
#: runs are out, we're in the costco lane now"): torches to
#: CLEAR_RICH_TORCHES once a torch run starts, food to CLEAR_RICH_FOOD.
CLEAR_RICH_GOLD = 5000
CLEAR_RICH_TORCHES = 40
CLEAR_RICH_FOOD = 900

_SIGHT_STOPS = frozenset({
    DungeonTile.WALL, DungeonTile.DOOR, DungeonTile.SECRET_DOOR,
})
_DOORS = frozenset({DungeonTile.DOOR, DungeonTile.SECRET_DOOR})
_BLOCKED = frozenset({DungeonTile.WALL})
_LAYOUT = frozenset({
    DungeonTile.WALL, DungeonTile.DOOR, DungeonTile.SECRET_DOOR,
    DungeonTile.LADDER_UP, DungeonTile.LADDER_DOWN, DungeonTile.LADDER_UP_DOWN,
})
_LADDERS_DOWN = frozenset({DungeonTile.LADDER_DOWN, DungeonTile.LADDER_UP_DOWN})
FOUNTAINS = frozenset({
    DungeonTile.FOUNTAIN_HEAL, DungeonTile.FOUNTAIN_ACID,
    DungeonTile.FOUNTAIN_CURE, DungeonTile.FOUNTAIN_POISON, DungeonTile.FOUNTAIN_UNTYPED,
})
MARKS = frozenset({
    DungeonTile.MARK, DungeonTile.MARK_KINGS, DungeonTile.MARK_FIRE,
    DungeonTile.MARK_SNAKE, DungeonTile.MARK_FORCE,
})
#: Drawn as floor: the party can't tell until it steps there.
_HIDDEN = frozenset({DungeonTile.PIT_TRAP, DungeonTile.WIND_TRAP, DungeonTile.GREMLINS, DungeonTile.MISTY_WRITINGS})

#: Gone once met, and back on the next visit.
_SPENT = frozenset({DungeonTile.PIT_TRAP.name, DungeonTile.GREMLINS.name})

#: What a learned fixture is, for the notebook and its pop-ups.
LEARNED_TEXT = {
    "FOUNTAIN_HEAL": "a fountain that heals",
    "FOUNTAIN_CURE": "a fountain that cures poison",
    "FOUNTAIN_ACID": "a fountain of acid",
    "FOUNTAIN_POISON": "a poisoned fountain",
    "MARK_KINGS": "the Mark of Kings",
    "MARK_FIRE": "the Mark of Fire",
    "MARK_SNAKE": "the Mark of the Snake",
    "MARK_FORCE": "the Mark of Force",
    "PIT_TRAP": "a trap",
    "GREMLINS": "gremlins",
    "WIND_TRAP": "a strange wind that puts out the light",
}


# --- the bit sets ------------------------------------------------------------


def _bits(nb: dict, key: str, map_id: int) -> bytearray:
    s = nb.get(key, {}).get(str(map_id)) or ""
    return bytearray.fromhex(s) if len(s) == 2 * _MAP_BYTES else bytearray(_MAP_BYTES)


def _bit(bits: bytearray, x: int, y: int, z: int) -> bool:
    i = z * SIZE * SIZE + (y % SIZE) * SIZE + (x % SIZE)
    return bool(bits[i >> 3] & (1 << (i & 7)))


def _set(bits: bytearray, x: int, y: int, z: int) -> bool:
    i = z * SIZE * SIZE + (y % SIZE) * SIZE + (x % SIZE)
    if bits[i >> 3] & (1 << (i & 7)):
        return False
    bits[i >> 3] |= 1 << (i & 7)
    return True


def seen(nb: dict, map_id: int) -> bytearray:
    return _bits(nb, "dseen", map_id)


def is_seen(nb: dict, map_id: int, x: int, y: int, z: int) -> bool:
    return _bit(seen(nb, map_id), x, y, z)


def level_seen_count(nb: dict, map_id: int, z: int) -> int:
    bits = seen(nb, map_id)
    return sum(bin(b).count("1") for b in bits[z * _LEVEL_BYTES:(z + 1) * _LEVEL_BYTES])


# --- sight -----------------------------------------------------------------


def look(dmap, x: int, y: int, z: int, facing, lit: bool = True):
    """The cells the 3D view shows from (x, y, z) facing ``facing``.
    Unlit, only the party's own cell."""
    from py_exodus.world.dungeon import turn_right_dir

    w, h = dmap.width, dmap.height
    here = (x % w, y % h)
    seen_cells = {here}
    if not lit:
        return seen_cells
    right = turn_right_dir(facing)
    for d in range(SIGHT_DEPTH + 1):
        cx, cy = (x + facing.dx * d) % w, (y + facing.dy * d) % h
        if d:
            seen_cells.add((cx, cy))
        for lat in (-1, 1):
            seen_cells.add(((cx + right.dx * lat) % w, (cy + right.dy * lat) % h))
        if d and dmap.get_tile(cx, cy, z) in _SIGHT_STOPS:
            break
    return seen_cells


def record_sight(nb: dict, map_id: int, z: int, cells) -> bool:
    """Note what was seen; True when anything is new."""
    s = seen(nb, map_id)
    new = False
    for cx, cy in cells:
        new |= _set(s, cx, cy, z)
    if new:
        nb.setdefault("dseen", {})[str(map_id)] = s.hex()
    return new


# --- learned by use ----------------------------------------------------------


def learned(nb: dict, map_id: int) -> dict[str, str]:
    return nb.setdefault("dlearned", {}).setdefault(str(map_id), {})


def spot_learned(nb: dict, map_id: int, x: int, y: int, z: int) -> str | None:
    return nb.get("dlearned", {}).get(str(map_id), {}).get(f"{x},{y},{z}")


def note_warning(nb: dict, map_id: int, z: int, text: str) -> None:
    """A writing on the level says not to drink: for the notebook's page
    alone (user, 2026-12-28). ``text``: what the log has shown there since
    the last look."""
    from py_exodus.autoplay.discovery import CLUES, normalize

    said, warned = normalize(text), nb.setdefault("warned", [])
    if [map_id, z] not in warned and any("dont_drink" in facts and normalize(frag) in said for frag, facts in CLUES):
        warned.append([map_id, z])


def learn_spot(nb: dict, map_id: int, x: int, y: int, z: int, tile: DungeonTile) -> bool:
    """Note what the fixture at (x, y, z) is; True when it is new."""
    book = learned(nb, map_id)
    key = f"{x},{y},{z}"
    if book.get(key) == tile.name:
        return False
    book[key] = tile.name
    return True


def heal_fountain_found(nb: dict, map_id: int, z: int, levels: int = 1) -> bool:
    """A fountain that heals has been found within ``levels`` of level ``z``."""
    return any(
        name == DungeonTile.FOUNTAIN_HEAL.name and abs(int(spot.split(",")[2]) - z) <= levels
        for spot, name in nb.get("dlearned", {}).get(str(map_id), {}).items()
    )


def fixtures_found(nb: dict, map_id: int, names) -> bool:
    """Every fixture of ``names`` has been found in this dungeon."""
    found = set(nb.get("dlearned", {}).get(str(map_id), {}).values())
    return set(names) <= found


def learn_traps(nb: dict, map_id: int, state) -> None:
    """A trap is found out by springing it, and gremlins by being robbed
    (user 2026-12-15)."""
    for x, y, z in state.sprung:
        learn_spot(nb, map_id, x, y, z, DungeonTile.PIT_TRAP)
    for x, y, z in state.gremlins_met:
        learn_spot(nb, map_id, x, y, z, DungeonTile.GREMLINS)


def level_peered(nb: dict, map_id: int, z: int) -> bool:
    """A gem's Peer on this level (its layout), not a level cleared."""
    return [map_id, z] in nb.get("peered", ())


# --- the dungeon as the party knows it -------------------------------------


def _shown(tile: DungeonTile, peer: bool, known: str | None) -> DungeonTile:
    """A seen cell as the party knows it."""
    if known in _SPENT and tile.name != known:
        return tile  # sprung this visit: open floor
    if known:
        return DungeonTile[known]
    if tile == DungeonTile.SECRET_DOOR:
        return tile if peer else DungeonTile.WALL
    if tile in FOUNTAINS:
        return DungeonTile.FOUNTAIN_UNTYPED
    if tile in MARKS:
        return DungeonTile.MARK
    if tile in _HIDDEN:
        return DungeonTile.NOTHING
    return tile


_known_cache: dict[str, Any] = {"key": None, "map": None}


def known_map(dmap, nb: dict, map_id: int):
    """A copy of ``dmap`` holding only what the party knows: a seen cell as
    seen (``_shown``), an unseen cell of a peered level as its layout, any
    other cell a wall. Cached until the party learns more."""
    s = seen(nb, map_id)
    book = nb.get("dlearned", {}).get(str(map_id), {})
    peers = tuple(z for z in range(LEVELS) if level_peered(nb, map_id, z))
    key = (id(dmap), map_id, bytes(s), peers, tuple(sorted(book.items())),
           _tiles_sig(dmap))
    if _known_cache["key"] == key:
        return _known_cache["map"]
    levels = min(LEVELS, dmap.levels)
    tiles = []
    for z in range(levels):
        peer = z in peers
        level = []
        for y in range(dmap.height):
            row = []
            for x in range(dmap.width):
                t = dmap.get_tile(x, y, z)
                if _bit(s, x, y, z):
                    row.append(_shown(t, peer, book.get(f"{x},{y},{z}")))
                elif peer:
                    row.append(t if t in _LAYOUT else DungeonTile.NOTHING)
                else:
                    row.append(DungeonTile.WALL)
            level.append(row)
        tiles.append(level)
    out = copy.copy(dmap)
    out.tiles = tiles
    _known_cache.update(key=key, map=out)
    return out


def level_known(dmap, nb: dict, map_id: int, z: int):
    """(x, y, tile, learned by use?) for each cell the party knows of level
    ``z``, for its map: a seen cell as seen, and every cell of a level a gem
    has shown as it is ("something here" is all the map says of a fixture)."""
    s, peer = seen(nb, map_id), level_peered(nb, map_id, z)
    book = nb.get("dlearned", {}).get(str(map_id), {})
    for y in range(dmap.height):
        for x in range(dmap.width):
            if not peer and not _bit(s, x, y, z):
                continue
            t, known = dmap.get_tile(x, y, z), book.get(f"{x},{y},{z}")
            yield x, y, t if peer else _shown(t, False, known), known == t.name


def _tiles_sig(dmap) -> int:
    """Changes when a cell of the real map changes (a chest taken, a pit or
    gremlins sprung): the known copy is rebuilt."""
    tiles = getattr(dmap, "tiles", None)
    if not isinstance(tiles, list):
        return 0
    return hash(tuple(t for level in tiles for row in level for t in row))


def known_here(nb: dict, map_id: int, x: int, y: int, z: int) -> bool:
    return is_seen(nb, map_id, x, y, z) or level_peered(nb, map_id, z)


def targets(known, nb: dict, map_id: int, max_z: int) -> set[tuple[int, int, int]]:
    """Where a clearing party goes next, on levels 0..max_z: a cell it can
    stand on that it has not seen (a peered level's), or one beside a cell
    it knows nothing of, or a ladder down to a level cell it knows nothing
    of; a chest; a fountain or mark not learned yet."""
    s = seen(nb, map_id)
    peers = {z for z in range(LEVELS) if level_peered(nb, map_id, z)}
    w, h = known.width, known.height
    out: set[tuple[int, int, int]] = set()
    for z in range(min(max_z, known.levels - 1) + 1):
        level = known.tiles[z]
        for y in range(h):
            for x in range(w):
                t = level[y][x]
                if t in _BLOCKED:
                    continue
                seen_here = _bit(s, x, y, z)
                if not seen_here:
                    if z in peers:
                        out.add((x, y, z))
                    continue
                if t in (DungeonTile.CHEST, DungeonTile.FOUNTAIN_UNTYPED, DungeonTile.MARK):
                    out.add((x, y, z))
                    continue
                if t not in _DOORS and z not in peers and any(
                    not _bit(s, (x + dx) % w, (y + dy) % h, z)
                    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))
                ):
                    out.add((x, y, z))
                    continue
                if (
                    t in _LADDERS_DOWN
                    and z + 1 <= max_z
                    and z + 1 < known.levels
                    and not (_bit(s, x, y, z + 1) or (z + 1) in peers)
                ):
                    out.add((x, y, z))
    return out


# --- clearing, by strength ---------------------------------------------------


def _second_level(party: Party) -> int:
    lv = sorted(m.level for m in party.members if not m.is_disabled()) or [0]
    return lv[min(1, len(lv) - 1)]


def clear_depth(party: Party) -> int:
    """The deepest level (0-7) the party clears now, or -1 (not yet): two
    character levels a dungeon level, from level 3 (levels 1-2 of each
    dungeon) to level 15 (all eight)."""
    lv = _second_level(party)
    if lv < CLEAR_LEVEL:
        return -1
    return min(LEVELS - 1, (lv - 1) // 2)


def exhausted(nb: dict, map_id: int) -> int:
    return nb.get("dexhausted", {}).get(str(map_id), -1)


def clearable(nb: dict, map_id: int, depth: int) -> bool:
    """A known dungeon with levels down to ``depth`` not yet gone through."""
    from py_exodus.autoplay.discovery import place_known

    return (
        depth >= 0
        and map_id in DUNGEONS
        and place_known(nb, map_id)
        and depth > exhausted(nb, map_id)
    )


def stuck_level(nb: dict, map_id: int, depth: int) -> int | None:
    """The deepest level reached, when it is above ``depth``, the level
    under it is unknown and no gem has shown its layout: the way down may
    be a secret door (drawn as a wall), so a gem is peered there. None
    otherwise."""
    reached = [z for z in range(LEVELS) if level_seen_count(nb, map_id, z)]
    if not reached:
        return None
    z = max(reached)
    if z >= depth or level_peered(nb, map_id, z) or level_peered(nb, map_id, z + 1):
        return None
    return z


def waits_for_gem(nb: dict, map_id: int) -> bool:
    """A visit found no way down without a gem (``stuck_level``)."""
    z = nb.get("dstuck", {}).get(str(map_id))
    return z is not None and not level_peered(nb, map_id, z)


def door_resting(party: Party, nb: dict, map_id: int) -> bool:
    """The last visit there ended at the door (controller ``_disc_door``)."""
    return getattr(party, "moves", 0) < nb.get("door_rest", {}).get(str(map_id), 0)


def clear_target(
    party: Party, nb: dict, here: int | None = None, keep: int | None = None,
) -> int | None:
    """The dungeon to clear next: the one the party is in, else ``keep``
    (the one it set out for) while it still has levels left, else the
    nearest known one with levels left at its strength (one waiting for a
    gem only while a gem is held). Without ``keep`` the nearest was worked
    out afresh each step: two dungeons about as near, one by foot and one by
    ship, and the party stepped to and fro outside Britain for ~830 turns
    (user trace 2026-12-14)."""
    from py_exodus.autoplay.discovery import PLACES, gems_held

    depth = clear_depth(party)
    gems = gems_held(party) > 0
    if here in DUNGEONS:
        # The same test inside as outside: a dungeon waiting for a gem is
        # not cleared without one. Inside it was cleared anyway, found
        # nothing and left, and the raid outside sent the party back in,
        # every step with no turn passing (fresh seeds 2026-12-15: 11491,
        # 54068, step caps at Dardin's Pit).
        # ``peering``: the gem is spent, its view not noted yet.
        gems = gems or nb.get("peering") == here
        return here if clearable(nb, here, depth) and (gems or not waits_for_gem(nb, here)) else None
    left = [
        m for m in DUNGEONS
        if clearable(nb, m, depth) and (gems or not waits_for_gem(nb, m)) and not door_resting(party, nb, m)
    ]
    if not left:
        return None
    if keep in left:
        return keep
    px, py = party.x, party.y
    return min(left, key=lambda m: (abs(PLACES[m][0] - px) + abs(PLACES[m][1] - py), m))


# --- reharvesting, poor -----------------------------------------------------

#: Under this much gold, with no raid open to it (the raids wait for every
#: member's Exotics), a discovery party goes back over levels it has
#: cleared for the chests, which come back each visit (user 2026-12-15:
#: fresh seeds, a party that never saved Dawn's bribe ground the surface
#: for a tenth of the walkthrough's gold, spent it on food, and lost).
REHARVEST_GOLD = 3000
#: A visit that brings in less than this rests its dungeon for
#: ``REHARVEST_REST_MOVES`` turns.
REHARVEST_DRY_GOLD = 100
REHARVEST_REST_MOVES = 3000


def reharvest_depth(party: Party, nb: dict, map_id: int) -> int:
    """The deepest cleared level the party goes back over (-1: none)."""
    return min(exhausted(nb, map_id), clear_depth(party))


def reharvest_target(party: Party, nb: dict, keep: int | None = None) -> int | None:
    """A known dungeon with levels cleared at the party's strength to go
    back over: ``keep`` while it still qualifies, else the nearest; one
    whose last visit brought in little rests a while."""
    from py_exodus.autoplay.discovery import PLACES, place_known

    moves = getattr(party, "moves", 0)
    dry = nb.get("dry", {})
    left = [
        m for m in DUNGEONS
        if place_known(nb, m) and reharvest_depth(party, nb, m) >= 0 and dry.get(str(m), 0) <= moves
        and not door_resting(party, nb, m)
    ]
    if not left:
        return None
    if keep in left:
        return keep
    px, py = party.x, party.y
    return min(left, key=lambda m: (abs(PLACES[m][0] - px) + abs(PLACES[m][1] - py), m))


def reharvest_done(party: Party, nb: dict, map_id: int, gained: int) -> None:
    """A visit back over cleared levels ended, ``gained`` gold richer."""
    nb.pop("reharvest", None)
    if gained < REHARVEST_DRY_GOLD:
        nb.setdefault("dry", {})[str(map_id)] = getattr(party, "moves", 0) + REHARVEST_REST_MOVES


def finish_visit(nb: dict, map_id: int, depth: int) -> list[int]:
    """Nothing left to reach down to ``depth``: every level the party has
    seen there is cleared. Returns the levels newly cleared."""
    ex = nb.setdefault("dexhausted", {})
    ex[str(map_id)] = max(ex.get(str(map_id), -1), depth)
    done = nb.setdefault("dcleared", [])
    new = []
    for z in range(depth + 1):
        if level_seen_count(nb, map_id, z) and [map_id, z] not in done:
            done.append([map_id, z])
            new.append(z)
    return new


def all_cleared(nb: dict) -> bool:
    """Every dungeon gone through to its bottom level."""
    return all(exhausted(nb, m) >= LEVELS - 1 for m in DUNGEONS)


def cells_seen(nb: dict, map_id: int) -> int:
    return sum(level_seen_count(nb, map_id, z) for z in range(LEVELS))


def note_raid_dry(nb: dict, map_id: int) -> None:
    """A raid there found no chest the party knows a way to: no raid of it
    until the party has seen more of it (2026-12-15, seeds 12 and 40: the
    Mines' shaft known to the bottom, the rest behind secret doors)."""
    nb.setdefault("raid_dry", {})[str(map_id)] = cells_seen(nb, map_id)


def raids_allowed(party: Party, map_id: int | None = None, max_z: int | None = None) -> bool:
    """Dungeon raids (the walkthrough's chest runs), in discovery mode, go
    over known ground only: a dungeon already gone through down to the
    raid's deepest level (``max_z``; all eight when None), or any once every
    dungeon is cleared. User 2026-12-14: "raiding is a special case of
    clearing", a deliberate reharvest of the chests that come back; until
    then the raids waited for every dungeon cleared (2026-12-12) and the
    party ground the overworld for a tenth of the walkthrough's gold."""
    if not getattr(party, "discovery_active", False):
        return True
    nb = getattr(party, "discovery", None)
    if nb is None:
        return True
    if map_id is not None and party.map_id != map_id and door_resting(party, nb, map_id):
        return False
    if map_id is not None and nb.get("raid_dry", {}).get(str(map_id)) == cells_seen(nb, map_id):
        return False
    if all_cleared(nb):
        return True
    if map_id is None:
        return False
    return exhausted(nb, map_id) >= (LEVELS - 1 if max_z is None else max_z)
