"""Monster variant names, per the C64 (user ruling 2026-12-04).

The C64 picks the name when it prints it, from the PARTY's position (land,
sea and dungeon alike): an even Y gives the plain name; an odd Y gives
variant 1 on an even X and variant 2 on an odd X. Only the Thief through
the Balron have variants (the C64's name table at $8A97, Brigand ... Devil);
every other type keeps its plain name. Only the name (and, in LairWare's
tile sheets, the combat art) changes; the stats are the base type's.

LairWare instead rolls a variant once per wandering monster at spawn
(SpawnMonster, UltimaMisc.c:1181-1185); py-exodus no longer does.
"""
from __future__ import annotations

# Base creature tile -> (variant 1, variant 2), singular and plural.
VARIANT_NAMES: dict[str, tuple[str, str]] = {
    "thief": ("Brigand", "Cutpurse"),
    "orc": ("Goblin", "Troll"),
    "skeleton": ("Ghoul", "Zombie"),
    "giant": ("Golem", "Titan"),
    "daemon": ("Gargoyle", "Mane"),
    "pincher": ("Snatch", "Bradle"),
    "dragon": ("Griffon", "Wyvern"),
    "balron": ("Orcus", "Devil"),
}
VARIANT_PLURALS: dict[str, tuple[str, str]] = {
    "thief": ("Brigands", "Cutpurses"),
    "orc": ("Goblins", "Trolls"),
    "skeleton": ("Ghouls", "Zombies"),
    "giant": ("Golems", "Titans"),
    "daemon": ("Gargoyles", "Manes"),
    "pincher": ("Snatches", "Bradles"),
    "dragon": ("Griffons", "Wyverns"),
    "balron": ("Orcuses", "Devils"),
}
# Cell of each variant's art in LairWare's tile sheets: 80..95, in the order
# of VARIANT_NAMES (Brigand is 80, Devil is 95). The names are Tiles.plist
# 64..79; sheet cells 64..67 hold extra character art instead.
VARIANT_TILE_INDEX: dict[str, tuple[int, int]] = {
    tile: (80 + 2 * i, 81 + 2 * i) for i, tile in enumerate(VARIANT_NAMES)
}


def variant_at(x: int, y: int) -> int:
    """The C64's variant for a party at (x, y): 0 (plain) on an even Y,
    else 1 on an even X and 2 on an odd X."""
    if int(y) % 2 == 0:
        return 0
    return 1 if int(x) % 2 == 0 else 2


def variant_name(tile: str, variant: int, plural: bool = False) -> str | None:
    """The variant's display name, or None for variant 0 / unnamed types."""
    table = VARIANT_PLURALS if plural else VARIANT_NAMES
    names = table.get(str(tile).lower())
    if not names or variant not in (1, 2):
        return None
    return names[variant - 1]


# LairWare TilesPlural.plist names for the overworld's other monsters.
BASE_PLURALS: dict[str, str] = {
    "whirlpool": "Whirlpools", "serpent": "Serpents", "squid": "Man-O-Wars",
    "pirate": "Pirates", "thief": "Thieves", "orc": "Orcs",
    "skeleton": "Skeletons", "giant": "Giants", "daemon": "Daemons",
    "pincher": "Pinchers", "dragon": "Dragons", "balron": "Balrons",
}


def plural_name(tile: str, variant: int = 0) -> str:
    """LairWare PrintMonster(which, plural=true, variant): the group name."""
    tile = str(tile).lower()
    return variant_name(tile, variant, plural=True) or BASE_PLURALS.get(
        tile, tile.capitalize() + "s"
    )
