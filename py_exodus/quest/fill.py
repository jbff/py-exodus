"""The walkthrough's notebook: everything, read from the game's own data.

Towns, dungeons, the castle and Dawn's gate come from the portals of the
Sosaria map; the hunting circuits from ``world.grounds``; shops from ``autoplay.services`` (read from the town maps);
rods and fountains from a scan of dungeons 14 to 20; the Time Lord from
dungeon 20; the shrines, the digs and the whirlpool are fixed places the
game's code names (see the constants).
"""
from __future__ import annotations

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.autoplay import discovery, services
from py_exodus.constants import SOSARIA, Transport
from py_exodus.quest.book import GROUND, Book
from py_exodus.quest.view import DUNGEONS, Spot
from py_exodus.screens.overworld import can_move_to
from py_exodus.world.grounds import circuits
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile


#: Mark rods by DungeonTile (the marks slots are Kings, Fire, Snake, Force).
_RODS = {
    "kings": DungeonTile.MARK_KINGS,
    "fire": DungeonTile.MARK_FIRE,
    "force": DungeonTile.MARK_FORCE,
    "snake": DungeonTile.MARK_SNAKE,
}
_FOUNTAINS = {
    "heal": DungeonTile.FOUNTAIN_HEAL,
    "cure": DungeonTile.FOUNTAIN_CURE,
    "poison": DungeonTile.FOUNTAIN_POISON,
    "acid": DungeonTile.FOUNTAIN_ACID,
}
#: Ambrosia's shrines, which are also where each card is searched for
#: (special_commands.do_search: Death 0, Sol 1, Moons 2, Love 3).
_SHRINES = {
    "death": (55, 27),
    "sol": (45, 52),
    "moons": (6, 6),
    "love": (4, 36),
}
#: Where Exotic arms are dug up (special_commands.do_dig).
_DIGS = ((33, 3), (19, 44))
#: Where the party stands to cross the silver snake: the tile before each
#: snake tile (Sosaria 10,57 and 10,58), from either side (overworld EVOCARE).
_SERPENT = ((10, 56), (10, 59))
#: The Sosaria whirlpool starts here (OverworldScreen._lw_start_whirlpool) and
#: drifts; this is where the party goes to look for it.
_WHIRLPOOL = (47, 17)
TIME_LORD_DUNGEON = discovery.TIME_DUNGEON
#: The shops' kinds and where the services say to stand for each.
_SHOPS = {
    "grocer": services.GROCERS,
    "healer": services.HEALERS,
    "guild": services.GUILDS,
    "weapons": services.WEAPON_SHOPS,
    "armour": services.ARMOUR_SHOPS,
    "pub": services.PUBS,
    "oracle": services.ORACLES,
}


def _lord_british(assets: AssetManager) -> Spot:
    """A walkable square beside his."""
    castle = discovery.CASTLE_MAP
    gmap = load_map(castle, assets)
    lb = next(n for n in gmap.npcs if n.tile_name == "lord_british")
    gmap.npcs = []
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        if can_move_to(gmap, lb.x + dx, lb.y + dy, transport=Transport.FOOT):
            return Spot(castle, lb.x + dx, lb.y + dy)
    raise LookupError("Lord British has no open square beside him")


def new() -> Book:
    """The book a game begins with when nothing is known: only the hunting
    circuits, each at its first waypoint. Where monsters pile up is no secret
    of the game's."""
    book = Book()
    for ground in circuits():
        book.add(GROUND, Spot(SOSARIA, *ground.start))
    return book


def everything() -> Book:
    book = new()
    for fact in discovery.FACT_NOTES:
        book.learn(fact)

    assets = AssetManager()
    assets.load_definitions()
    gates = {p.dest_map_id: Spot(SOSARIA, p.x, p.y) for p in load_map(SOSARIA, assets).portals}

    # Dawn's gate is not a town, nor are its shops places to go shopping:
    # the town is only there at dawn.
    for mid in sorted(services.GATES):
        if mid not in (MAP_NAME_TO_ID["EXODUS"], discovery.DAWN_MAP):
            book.add("town", gates[mid])
    for mid in DUNGEONS:
        book.add("dungeon", gates[mid])
    book.add("castle", gates[MAP_NAME_TO_ID["EXODUS"]])
    book.add("dawn", gates[discovery.DAWN_MAP])

    for kind, table in _SHOPS.items():
        for mid, (x, y) in sorted(table.items()):
            if mid != discovery.DAWN_MAP:
                book.add(kind, Spot(mid, x, y))
    book.add("lord_british", _lord_british(assets))
    book.add("circle", Spot(discovery.YEW_MAP, *discovery.YEW_PRAY_TILE))

    by_tile = {tile: f"rod:{n}" for n, tile in _RODS.items()}
    by_tile.update({tile: f"fountain:{n}" for n, tile in _FOUNTAINS.items()})
    for mid in DUNGEONS:
        dmap = load_map(mid, assets)
        for z in range(dmap.levels):
            for y in range(dmap.height):
                for x in range(dmap.width):
                    tile = dmap.get_tile(x, y, z)
                    if tile in by_tile:
                        book.add(by_tile[tile], Spot(mid, x, y, z))
                    elif tile is DungeonTile.TIME_LORD and mid == TIME_LORD_DUNGEON:
                        book.add("time_lord", Spot(mid, x, y, z))

    for card, (x, y) in _SHRINES.items():
        book.add(f"shrine:{card}", Spot(MAP_NAME_TO_ID["AMBROSIA"], x, y))
    for x, y in _DIGS:
        book.add("dig", Spot(SOSARIA, x, y))
    for x, y in _SERPENT:
        book.add("serpent", Spot(SOSARIA, x, y))
    book.add("whirlpool", Spot(SOSARIA, *_WHIRLPOOL))
    return book
