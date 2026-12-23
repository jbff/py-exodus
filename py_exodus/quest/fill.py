"""The walkthrough's notebook: everything, read from the game's own data.

Towns, dungeons, the castle and Dawn's gate come from the portals of the
Sosaria map; the hunting circuits from ``world.grounds``; shops from the
town maps, by the hands' own reading of them (``Chart.shops``); Ambrosia's
pirates from its own map; rods and fountains from a scan of dungeons 14 to
20; the Time Lord from dungeon 20; the shrines, the digs and the prayer's square are places the
game's code names; the whirlpool is the first waypoint of the loop it is
looked for on, in both books, and the silver snake's crossing is found on
Sosaria's tiles.
"""
from __future__ import annotations

from functools import cache

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import SIZE, SOSARIA, Transport
from py_exodus.hands import shops
from py_exodus.hands.chart import Chart
from py_exodus.quest import clues, tree
from py_exodus.quest.book import DIG_SITES, GROUND, SPOT_KINDS, UNSEEN, UNSEEN_SEA, Book
from py_exodus.quest.view import DUNGEONS, Spot
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS
from py_exodus.screens.overworld import SNAKE_NORTH, SNAKE_SOUTH, can_move_to
from py_exodus.special_commands import CARD_SQUARES, PRAY_SQUARE
from py_exodus.world.chests import floor_tile
from py_exodus.world.grounds import WHIRLPOOL_LOOP, circuits
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile


#: The rods and the fountains by the game's own tile: "rod:kings" is the
#: Mark of Kings', "fountain:heal" the one that heals.
BY_TILE = {DungeonTile[f"MARK_{mark.upper()}"]: f"rod:{mark}" for mark in MARK_SLOTS} | {
    DungeonTile[kind.upper().replace(":", "_")]: kind for kind in SPOT_KINDS if kind.startswith("fountain:")
}
#: The Time Lord is in the Dungeon of Time.
TIME_LORD_DUNGEON = MAP_NAME_TO_ID["TIME"]
#: The kinds of spot that are shops.
SHOPS = tuple(shops.KINDS.values())


@cache
def towns() -> tuple[Chart, Chart]:
    """Every town whole, as the hands' map in the head has it: with its
    doors locked, and with every one of them open."""
    assets = AssetManager()
    assets.load_definitions()
    shut = Chart.full(assets)
    door, floor = assets.get_tile_by_name("locked_door").index, floor_tile().index
    lands = {m: [floor if n == door else n for n in land] for m, land in shut.to_dict().items()}
    return shut, Chart.from_dict(lands, assets)


def _stands(town: int) -> dict[str, Spot]:
    """By kind, where to stand for the town's shop: by an open way before
    one through a locked door."""
    shut, opened = towns()
    stands = opened.shops(town) | shut.shops(town)
    return {kind: Spot(town, *stands[vendor]) for vendor, kind in shops.KINDS.items() if vendor in stands}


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
    """The book a game begins with when nothing is known: the hunting
    circuits, each at its first waypoint, the whirlpool's loop, and every
    part of Sosaria (the tree's ``region`` squares across) as not looked
    over yet, on foot and by ship, at its middle. Where monsters pile up is no secret of the game's,
    and the cloth map shows how big the land is, not what is where."""
    book = _hunting()
    region = tree.load().region
    for x in range(region // 2, SIZE, region):
        for y in range(region // 2, SIZE, region):
            for kind in (UNSEEN, UNSEEN_SEA):
                book.add(kind, Spot(SOSARIA, x, y))
    return book


def _hunting() -> Book:
    """The hunting circuits, and the whirlpool at the first waypoint of the
    loop it is looked for on (world/grounds.py): the whirlpool itself is
    known only in sight (ruling 1)."""
    book = Book()
    for ground in circuits():
        book.add(GROUND, Spot(SOSARIA, *ground.start))
    book.add("whirlpool", Spot(SOSARIA, *WHIRLPOOL_LOOP.start))
    return book


def everything() -> Book:
    book = _hunting()
    for fact in clues.FACTS:
        book.learn(fact)

    assets = AssetManager()
    assets.load_definitions()
    sosaria = load_map(SOSARIA, assets)
    gates = {p.dest_map_id: Spot(SOSARIA, p.x, p.y) for p in sosaria.portals}
    dawn, yew = MAP_NAME_TO_ID["DAWN"], MAP_NAME_TO_ID["YEW"]

    # Dawn's gate is not a town, nor are its shops places to go shopping:
    # the town is only there at dawn.
    cities = sorted(m for m in gates if assets.map_defs[m].map_type == "city" and m not in (MAP_NAME_TO_ID["EXODUS"], dawn))
    for mid in cities:
        book.add("town", gates[mid])
    for mid in DUNGEONS:
        book.add("dungeon", gates[mid])
    book.add("castle", gates[MAP_NAME_TO_ID["EXODUS"]])
    book.add("dawn", gates[dawn])

    for site in sosaria.moongates:
        book.add_gate(site.phase, Spot(SOSARIA, site.x, site.y))

    for mid in cities:
        for kind, spot in _stands(mid).items():
            book.add(kind, spot)
    book.add("lord_british", _lord_british(assets))
    book.add("circle", Spot(yew, *PRAY_SQUARE))

    for mid in DUNGEONS:
        dmap = load_map(mid, assets)
        for z in range(dmap.levels):
            for y in range(dmap.height):
                for x in range(dmap.width):
                    tile = dmap.get_tile(x, y, z)
                    if tile in BY_TILE:
                        book.add(BY_TILE[tile], Spot(mid, x, y, z))
                    elif tile is DungeonTile.TIME_LORD and mid == TIME_LORD_DUNGEON:
                        book.add("time_lord", Spot(mid, x, y, z))

    for card, (x, y) in zip(CARD_SLOTS, CARD_SQUARES):
        book.add(f"shrine:{card}", Spot(MAP_NAME_TO_ID["AMBROSIA"], x, y))
    ambrosia = MAP_NAME_TO_ID["AMBROSIA"]
    for monster in load_map(ambrosia, assets).npcs:
        if monster.tile_name == "pirate":
            book.add("pirate", Spot(ambrosia, monster.x, monster.y))
    for mid in (m for m, gate in gates.items() if gate in book.spots("town")):  # who comes at the party to fight
        for person in load_map(mid, assets).npcs:
            if person.movement == "ATTACK_AVATAR":
                book.note_foe(mid, person.number)
    for kind, square in DIG_SITES.items():
        book.add(kind, Spot(SOSARIA, *square))
    for x, y in _serpent(sosaria):
        book.add("serpent", Spot(SOSARIA, x, y))
    return book
