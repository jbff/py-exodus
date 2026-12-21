"""The walkthrough's notebook: everything, read from the game's own data.

Towns, dungeons, the castle and Dawn's gate come from the portals of the
Sosaria map; the hunting circuits from ``world.grounds``; shops from ``autoplay.services`` (read from the town maps);
Ambrosia's pirates from its own map; rods and fountains from a scan of dungeons 14 to 20; the Time Lord from
dungeon 20; the shrines, the digs, the prayer's square and the whirlpool are
places the game's code names, and the silver snake's crossing is found on
Sosaria's tiles.
"""
from __future__ import annotations

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.autoplay import discovery, services
from py_exodus.constants import SOSARIA, Transport
from py_exodus.quest.book import DIG_SITES, GROUND, Book
from py_exodus.quest.view import DUNGEONS, Spot
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.screens.overworld import SNAKE_NORTH, SNAKE_SOUTH, can_move_to
from py_exodus.special_commands import CARD_SQUARES, PRAY_SQUARE
from py_exodus.world.grounds import circuits
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile
from py_exodus.world.whirlpool import Whirlpool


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
#: The Time Lord is in the Dungeon of Time.
TIME_LORD_DUNGEON = MAP_NAME_TO_ID["TIME"]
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
    castle = MAP_NAME_TO_ID["BRITISH"]
    gmap = load_map(castle, assets)
    lb = next(n for n in gmap.npcs if n.tile_name == "lord_british")
    gmap.npcs = []
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        if can_move_to(gmap, lb.x + dx, lb.y + dy, transport=Transport.FOOT):
            return Spot(castle, lb.x + dx, lb.y + dy)
    raise LookupError("Lord British has no open square beside him")


def _serpent(sosaria) -> list[tuple[int, int]]:
    """Where the party stands to cross the silver snake with EVOCARE: the
    square north of a snake's north tile, and south of its south tile
    (OverworldScreen._yell)."""
    squares = [(x, y) for y in range(sosaria.height) for x in range(sosaria.width)]
    index = {at: getattr(sosaria.get_tile(*at), "index", -1) for at in squares}
    north = [(x, y - 1) for (x, y), i in index.items() if i == SNAKE_NORTH]
    return north + [(x, y + 1) for (x, y), i in index.items() if i == SNAKE_SOUTH]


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
    sosaria = load_map(SOSARIA, assets)
    gates = {p.dest_map_id: Spot(SOSARIA, p.x, p.y) for p in sosaria.portals}
    dawn, yew = MAP_NAME_TO_ID["DAWN"], MAP_NAME_TO_ID["YEW"]

    # Dawn's gate is not a town, nor are its shops places to go shopping:
    # the town is only there at dawn.
    for mid in sorted(services.GATES):
        if mid not in (MAP_NAME_TO_ID["EXODUS"], dawn):
            book.add("town", gates[mid])
    for mid in DUNGEONS:
        book.add("dungeon", gates[mid])
    book.add("castle", gates[MAP_NAME_TO_ID["EXODUS"]])
    book.add("dawn", gates[dawn])

    for site in sosaria.moongates:
        book.add_gate(site.phase, Spot(SOSARIA, site.x, site.y))

    for kind, table in _SHOPS.items():
        for mid, (x, y) in sorted(table.items()):
            if mid != dawn:
                book.add(kind, Spot(mid, x, y))
    book.add("lord_british", _lord_british(assets))
    book.add("circle", Spot(yew, *PRAY_SQUARE))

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

    for card, (x, y) in zip(CARD_SLOTS, CARD_SQUARES):
        book.add(f"shrine:{card}", Spot(MAP_NAME_TO_ID["AMBROSIA"], x, y))
    ambrosia = MAP_NAME_TO_ID["AMBROSIA"]
    for monster in load_map(ambrosia, assets).npcs:
        if monster.tile_name == "pirate":
            book.add("pirate", Spot(ambrosia, monster.x, monster.y))
    for kind, square in DIG_SITES.items():
        book.add(kind, Spot(SOSARIA, *square))
    for x, y in _serpent(sosaria):
        book.add("serpent", Spot(SOSARIA, x, y))
    book.add("whirlpool", Spot(SOSARIA, *Whirlpool().pos))
    return book
