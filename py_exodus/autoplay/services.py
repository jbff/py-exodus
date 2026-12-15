"""Which town or castle sells what, and where the party stands to buy it.

Read from the game's own town maps and shopkeepers when autoplay loads, so
no shop can be left out. The lists were typed in by hand before, and five
shops were missing: the grocers of Moon, Devil Guard and Montor West, the
healers of Devil Guard and Fawn (user 2026-12-15: a party raised its Cleric
in Moon and walked out to buy its food in Yew, with Moon's grocer a few
doors away).

The town the party goes to is the trip planner's choice, the nearest by its
route; inside a town that has the shop, that shop is used.
"""
from __future__ import annotations

from collections import deque

from py_exodus.assets import AssetManager
from py_exodus.constants import Transport
from py_exodus.screens.overworld import can_move_to
from py_exodus.world.loader import load_map

_STEPS = ((0, -1), (0, 1), (1, 0), (-1, 0))


def _walks(gmap, start: tuple[int, int], doors: bool) -> dict[tuple[int, int], int]:
    """Steps from ``start`` to every tile of an empty town on foot, through
    its locked doors with ``doors``."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in _STEPS:
            n = (x + dx, y + dy)
            if n in dist or not (0 <= n[0] < gmap.width and 0 <= n[1] < gmap.height):
                continue
            if can_move_to(gmap, *n, transport=Transport.FOOT) or (
                doors and getattr(gmap.get_tile(*n), "name", "") == "locked_door"
            ):
                dist[n] = dist[(x, y)] + 1
                queue.append(n)
    return dist


def _read() -> tuple[dict, dict]:
    """(map id -> Sosaria gate, shop type -> map id -> stand)."""
    assets = AssetManager()
    assets.load_definitions()
    gates: dict[int, tuple[int, int]] = {}
    stands: dict[str, dict[int, tuple[int, int]]] = {}
    for portal in load_map(0, assets).portals:
        mid = portal.dest_map_id
        if not 1 <= mid <= 12:
            continue
        gates[mid] = (portal.x, portal.y)
        gmap = load_map(mid, assets)
        gmap.npcs = []
        entry = (portal.start_x, portal.start_y)
        walks = _walks(gmap, entry, False), _walks(gmap, entry, True)
        best: dict[str, tuple] = {}
        for vendor in assets.get_vendors_for_map(mid):
            for dx, dy in _STEPS:
                # Across the counter: its sign between the party and the keeper.
                sign = gmap.get_tile(vendor.start_x + dx, vendor.start_y + dy)
                if getattr(sign, "rule", "") != "signs":
                    continue
                spot = (vendor.start_x + 2 * dx, vendor.start_y + 2 * dy)
                for locked, dist in enumerate(walks):
                    if spot in dist:  # an open way before one with a key
                        rank = (locked, dist[spot], spot)
                        kind = vendor.vendor_type
                        best[kind] = min(best.get(kind, rank), rank)
                        break
        for kind, (_locked, _steps, spot) in best.items():
            stands.setdefault(kind, {})[mid] = spot
    return gates, {kind: dict(sorted(t.items())) for kind, t in stands.items()}


GATES, _STANDS = _read()
GROCERS: dict[int, tuple[int, int]] = _STANDS["FOOD"]
HEALERS: dict[int, tuple[int, int]] = _STANDS["HEALER"]
GUILDS: dict[int, tuple[int, int]] = _STANDS["GUILDITEM"]
WEAPON_SHOPS: dict[int, tuple[int, int]] = _STANDS["WEAPON"]
ARMOUR_SHOPS: dict[int, tuple[int, int]] = _STANDS["ARMOR"]
PUBS: dict[int, tuple[int, int]] = _STANDS["TAVERNINFO"]
ORACLES: dict[int, tuple[int, int]] = _STANDS["ORACLEINFO"]
