"""Overworld threat geometry for autoplay: pirate firing lanes and squid zones.

Firing lane (LairWare moveshoot, ``OverworldScreen._lw_monster_shoot``):
after its move, half the time a pirate or dragon fires toward the party,
each axis stepping toward it on its own, up to 3 tiles. The shot only hits
when the party is in its row, column or exact diagonal within 3 tiles; a hit
costs every living member the C64 bomb, (rand & $77) read as BCD plus 8
(8-85 HP; chests.c64_bomb_damage). A monster that steps onto
the party fights instead (the way a ship is captured).

Rule (applies on foot and at sea, before every move or wait): never end a
turn on a lane tile. Step off the line, back out past distance 3, or close
to distance 1 and fight.

Squids (Man-O-War): until a Cleric or Druid can cast ALCORT (35 MP), never
let one engage (distance <= 1) on foot or at sea; on foot stay off the coast
near them, at sea shoot them with the cannons.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from py_exodus.autoplay.policy import POLICY
from py_exodus.constants import Direction
from py_exodus.entities.party import headwind, objects_on

SEA_MONSTERS = frozenset({"pirate", "serpent", "squid"})
_CARDINALS = (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST)


def creature_name(c: dict) -> str:
    return str(c.get("tile_name") or c.get("tile") or "").lower()


def wrap_delta(a: int, b: int, span: int) -> int:
    """Signed shortest offset from a to b on a wrapping axis."""
    d = (b - a) % span
    return d - span if d > span // 2 else d


def manhattan(w: int, h: int, a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(wrap_delta(a[0], b[0], w)) + abs(wrap_delta(a[1], b[1], h))


SHOT_BLOCKERS = frozenset({"mountains", "wall", "blank"})


def lane_tiles_for(
    w: int, h: int, pirate: tuple[int, int], gmap=None
) -> set[tuple[int, int]]:
    """Tiles 2-3 away along a row, column or diagonal that the monster's
    shot reaches; with ``gmap`` the ray stops at mountains, walls and the
    void, as LairWare's moveshoot does."""
    px, py = pirate
    out: set[tuple[int, int]] = set()
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        for dist in (1, 2, 3):
            t = ((px + dx * dist) % w, (py + dy * dist) % h)
            if gmap is not None:
                tile = gmap.get_tile(*t)
                if getattr(tile, "name", tile) in SHOT_BLOCKERS:
                    break
            if dist >= 2:
                out.add(t)
    return out


def party_has_alcort(party) -> bool:
    """A living caster whose MP pool can hold ALCORT (35 MP)."""
    return POLICY.party_has_alcort(party)


@dataclass
class Threats:
    """Threat geometry for one overworld tick."""

    width: int
    height: int
    pirates: list[tuple[int, int]] = field(default_factory=list)
    pirate_lanes: dict[tuple[int, int], set[tuple[int, int]]] = field(default_factory=dict)
    lanes: set[tuple[int, int]] = field(default_factory=set)
    squids: list[tuple[int, int]] = field(default_factory=list)
    squid_engage: set[tuple[int, int]] = field(default_factory=set)
    squid_coast: set[tuple[int, int]] = field(default_factory=set)

    def in_lane(self, pos: tuple[int, int]) -> bool:
        return pos in self.lanes

    def lane_pirates(self, pos: tuple[int, int]) -> list[tuple[int, int]]:
        return [p for p in self.pirates if pos in self.pirate_lanes.get(p, ())]

    def unsafe_end(self, pos: tuple[int, int]) -> bool:
        """True when ending a turn on ``pos`` invites cannon fire or a squid."""
        return pos in self.lanes or pos in self.squid_engage

    def hard_avoid(self) -> set[tuple[int, int]]:
        return self.lanes | self.squid_engage


def compute_threats(
    gmap,
    party,
    creatures,
    fight_squids: bool = False,
    dragon_lanes: bool = True,
) -> Threats:
    """``fight_squids``: the party meets squids instead of keeping clear
    (user rule 2026-11-21: fight the squid on foot, cannon it from a ship).
    ``dragon_lanes``: False for a party strong enough to go and fight the
    dragon (the escape only knows how to close on pirates)."""
    w, h = gmap.width, gmap.height
    th = Threats(w, h)
    avoid_squids = not party_has_alcort(party) and not fight_squids
    for c in creatures:
        if "x" not in c or "y" not in c:
            continue
        name = creature_name(c)
        pos = (c["x"], c["y"])
        if name == "pirate":
            th.pirates.append(pos)
            th.pirate_lanes[pos] = lane_tiles_for(w, h, pos, gmap)
            th.lanes |= th.pirate_lanes[pos]
        elif name == "dragon" and dragon_lanes:
            th.lanes |= lane_tiles_for(w, h, pos, gmap)
        elif name == "squid" and avoid_squids:
            th.squids.append(pos)
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    d = abs(dx) + abs(dy)
                    t = ((pos[0] + dx) % w, (pos[1] + dy) % h)
                    if d <= 1:
                        th.squid_engage.add(t)
                    if d <= 3:
                        th.squid_coast.add(t)
    # A pirate's own tile and its neighbours are never "lane" tiles.
    return th


@dataclass
class Move:
    key: str  # "move", "attack", "fire", "wait"
    direction: Direction | None = None


def pirate_chase_step(
    gmap, pirate: tuple[int, int], party_at: tuple[int, int], blocked=frozenset()
) -> tuple[int, int]:
    """Where a pirate stands after its move toward a party at ``party_at``:
    LairWare MoveMonsters (``OverworldScreen._lw_monster_step``) tries the
    diagonal step toward the party, then the vertical, then the horizontal,
    onto water only and not onto ``blocked`` (parked ships, horses and
    chests: ``_lw_monster_terrain_ok``); else it stays."""
    w, h = gmap.width, gmap.height
    dx = wrap_delta(pirate[0], party_at[0], w)
    dy = wrap_delta(pirate[1], party_at[1], h)
    dx, dy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    for sx, sy in ((dx, dy), (0, dy), (dx, 0)):
        if sx == 0 and sy == 0:
            continue
        t = ((pirate[0] + sx) % w, (pirate[1] + sy) % h)
        if t == pirate or t == party_at or t in blocked:
            continue
        tile = gmap.get_tile(*t)
        if str(getattr(tile, "name", tile)).lower() == "water":
            return t
    return pirate


def foot_escape(
    gmap, party, pos: tuple[int, int], threats: Threats, can_enter, prefer_engage: bool,
    rank=None,
) -> Move:
    """Choose this turn's action when standing in a pirate lane on foot.

    ``can_enter(x, y)`` says whether the party may step onto a tile.
    Preference: attack an orthogonally adjacent pirate; step to a tile
    next to the lane pirate (engage next turn) when ``prefer_engage``; else
    step to the safe tile farthest from the lane pirates; else the least bad
    step.

    A pirate moves before it fires (on foot the monsters act every turn),
    so a tile is judged by the lanes of the pirate where its chase step
    will take it (``pirate_chase_step``), not where it is now. Judged by
    the pirate's present place, a party beside Moon (seed 5, discovery,
    2026-12-11) stepped north and south along the shore with the ship
    shadowing it one row behind, under fire every turn until it wiped,
    when two steps inland were out of range.
    """
    w, h = threats.width, threats.height
    lane_p = threats.lane_pirates(pos) or threats.pirates
    for d in _CARDINALS:
        n = ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h)
        if n in threats.pirates:
            return Move("attack", d)
    # Lanes that are not a pirate's (a dragon's breath): judged as now.
    other_lanes = threats.lanes.difference(*threats.pirate_lanes.values())
    objs = objects_on(party, gmap) if threats.pirates else []
    blocked = frozenset((o.get("x"), o.get("y")) for o in objs)
    # Stepping onto the party's own ship boards it (the dash to the frigate
    # past a pirate, test_autoplay_fawn_pace): never a fight on foot.
    ships = frozenset((o.get("x"), o.get("y")) for o in objs if o.get("tile") == "frigate")
    best: tuple[tuple, Direction] | None = None
    for d in _CARDINALS:
        n = ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h)
        if not can_enter(*n):
            continue
        dmin = min((manhattan(w, h, n, p) for p in lane_p), default=99)
        engage = dmin == 1 and any(
            n[0] == p[0] or n[1] == p[1] for p in lane_p if manhattan(w, h, n, p) == 1
        )
        unsafe = threats.unsafe_end(n)
        if threats.pirates and not (engage and prefer_engage):
            moved = [pirate_chase_step(gmap, p, n, blocked) for p in threats.pirates]
            dmin = min((manhattan(w, h, n, m) for m in moved), default=99)
            unsafe = (
                n in threats.squid_engage
                or n in other_lanes
                or any(n in lane_tiles_for(w, h, m, gmap) for m in moved)
                # A pirate that steps up beside the party starts a fight:
                # only when the party would close to fight anyway.
                or (dmin <= 1 and not prefer_engage and n not in ships)
            )
        # ``rank(tile)``: lower is better, e.g. the walk on to a pirate the
        # party is hunting. Breaking ties back the way it came undid the
        # hunt's progress every turn (batch 1c7525f seed 2).
        score = (
            unsafe,
            not (engage and prefer_engage),
            rank(n) if rank is not None else 0,
            -dmin if not (engage and prefer_engage) else 0,
        )
        if best is None or score < best[0]:
            best = (score, d)
    if best is not None:
        return Move("move", best[1])
    return Move("wait")


def ship_escape(
    gmap,
    party,
    pos: tuple[int, int],
    threats: Threats,
    can_sail,
    prefer_engage: bool,
) -> Move:
    """Choose this turn's action when a ship sits in a pirate lane.

    LairWare ships sail straight off in any direction the wind allows and
    fire in any of the four directions, three tiles, wrapping (UltimaMain.c
    North()/ValidTrans, Fire). Preference: sail to a safe tile (closing on a
    lane pirate first when the party can take it); otherwise fire at a lane
    pirate in line; otherwise sail where the danger is least; else wait.
    """
    w, h = threats.width, threats.height
    wind = getattr(party, "wind_direction", None)
    blocked = headwind(wind)  # LairWare ValidTrans naming (Q25)
    lane_p = threats.lane_pirates(pos) or threats.pirates

    def dest(d: Direction) -> tuple[int, int]:
        return ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h)

    open_dirs = [] if wind is None else [
        d for d in _CARDINALS if d != blocked and can_sail(*dest(d))
    ]

    # 1. Commit (a ship that can take the fire): close on a lane pirate in line (battle at distance 1 is how
    # a ship is taken); user rule: in a lane, advance to fight or leave.
    if prefer_engage:
        for d in open_dirs:
            n = dest(d)
            if n in threats.squid_engage:
                continue
            for p in lane_p:
                same_line = (n[0] == p[0]) or (n[1] == p[1])
                if same_line and manhattan(w, h, n, p) < manhattan(w, h, pos, p):
                    return Move("move", d)
    # 2. Sail to a safe tile, the one farthest from the lane pirates.
    safe: tuple[int, Direction] | None = None
    for d in open_dirs:
        n = dest(d)
        if threats.unsafe_end(n):
            continue
        dmin = min((manhattan(w, h, n, p) for p in lane_p), default=99)
        if (dmin != 1 or prefer_engage) and (safe is None or dmin > safe[0]):
            safe = (dmin, d)
    if safe is not None:
        return Move("move", safe[1])
    # 3. Fire at a lane pirate in line, up to three tiles, wrapping.
    for p in lane_p:
        dx = (p[0] - pos[0] + w // 2) % w - w // 2
        dy = (p[1] - pos[1] + h // 2) % h - h // 2
        if dy == 0 and 1 <= abs(dx) <= 3:
            return Move("fire", Direction.EAST if dx > 0 else Direction.WEST)
        if dx == 0 and 1 <= abs(dy) <= 3:
            return Move("fire", Direction.SOUTH if dy > 0 else Direction.NORTH)
    # 4. Never sit under fire: sail where the danger is least.
    best: tuple[tuple, Direction] | None = None
    for d in open_dirs:
        n = dest(d)
        dmin = min((manhattan(w, h, n, p) for p in lane_p), default=99)
        score = (threats.unsafe_end(n), -dmin)
        if best is None or score < best[0]:
            best = (score, d)
    if best is not None:
        return Move("move", best[1])
    return Move("wait")

