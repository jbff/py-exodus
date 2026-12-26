"""Other commands (bribe, dig, pray, search), the Steal and Look
letter commands, and the item helpers they share.

Rules: LairWare OtherCommand, Steal and Look (UltimaMisc.c:2262-2510;
UltimaMain.c:2063-2094, 2248-2287). No port-only words: SCORE was removed
(user ruling 2026-11-25, C-26) and KISS is not a U3 word.

The ``do_*`` functions are pure logic taking explicit args (screen-agnostic,
shared by the town, overworld, and dungeon O prompts); the ``*_flow``
functions own the member/direction prompt orchestration both screens reuse.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from py_exodus.audio import cue
from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import (
    MOST_ITEMS,
    ArmorType,
    Direction,
    MapType,
    Profession,
    WeaponType,
)
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.ui.text_log import TextLog
    from py_exodus.entities.party import Party, PartyMember
    from py_exodus.world.map import GameMap

# --- the C64 words (USER RULING 2026-12-02: C64 text is the authority) ---
NO_EFFECT = "NO EFFECT!"  # C64 $61DA
CANNOT_PAY = "NOT ENOUGH GOLD!"  # C64 $636A (LairWare Bribe, message 245)
CANCELLED = "Cancelled."  # LairWare message 120 (no C64 line; kept)
INVALID_MEMBER = "NO SUCH PLAYER!"  # C64 $6529
INVALID_DIRECTION = "WHAT?"  # C64 $50F5
NOT_HERE = "NOT HERE!"  # C64 $521E
INCAPACITATED = "INCAPACITATED!"  # C64 $5312
WATCH_OUT = "WATCH OUT!"  # C64 $6632
STEAL_FAILED = "FAILED!"  # C64 $6612
EXOTICS = "EXOTICS!"  # C64 $633C
CARD_MESSAGE = "A CARD, WITH STRANGE MARKS!"  # C64 $62DB
VISION = "YELL 'EVOCARE'"  # C64 $63C6

# The steal roll is the C64's (user ruling 2026-12-02): $6606 -> $7425, a
# byte under DEX + $80 + carry (Thief) or + $40 + carry (Barbarian,
# Illusionist, Ranger and the Alchemist). The Alchemist's bonus is not the
# C64's: the Book of Lore gives it "some S&D" (ledger C-27), as LairWare
# (UltimaMisc.c:521-523) and the GBC (menucmd2.c:1490-1500) do.
_STEAL_PLUS_64: tuple[Profession, ...] = (
    Profession.BARBARIAN,
    Profession.ILLUSIONIST,
    Profession.RANGER,
    Profession.ALCHEMIST,
)

# GBC weapon/armor lists index their stacks 1..7 / 1..3; py list(...) order
# matches (list(WeaponType)[1..7] = DAGGER..SWORD_2H,
# list(ArmorType)[1..3] = CLOTH..CHAIN).
WEAPON_ORDER = list(WeaponType)
ARMOR_ORDER = list(ArmorType)

BRIBE = 100  # gold a bribe costs, paid before the guard test (UltimaMisc.c:2462-2474)
#: Where the Exotic weapons and the Exotic armour are dug up on Sosaria
#: (UltimaMisc.c:2417-2430).
DIGS = ((33, 3), (19, 44))
#: The square of Yew the prayer is answered on (UltimaMisc.c:2466-2481).
PRAY_SQUARE = (0x30, 0x30)
#: Ambrosia's shrines, where each card is searched for, in the order a
#: Character holds the cards (cards[0..3]: Death, Sol, Moons, Love; GBC
#: menucmd3.c:1151-1197).
CARD_SQUARES = ((55, 27), (45, 52), (6, 6), (4, 36))


def do_bribe(
    member: PartyMember,
    x: int,
    y: int,
    direction: Direction,
    game_map: GameMap | None,
    creatures: list | None = None,
) -> str:
    """LairWare Bribe (UltimaMisc.c:2454-2478): someone must stand in the
    chosen direction (else NotHere, free); under 100 gold "Not enough
    gold!"; otherwise 100 gold goes, and only a guard (0x48) leaves --
    anyone else answers NoEffect. Success is silent ("")."""
    if game_map is None or direction is None:
        return NO_EFFECT
    tx, ty = x + direction.dx, y + direction.dy

    npc = next((n for n in game_map.npcs if n.x == tx and n.y == ty), None)
    creature = None
    if npc is None and creatures:
        creature = next(
            (c for c in creatures
             if int(c.get("x", -1)) == tx and int(c.get("y", -1)) == ty),
            None,
        )
    if npc is None and creature is None:
        cue(sfx.ERROR)
        return NOT_HERE  # MonsterHere > 127: NotHere (UltimaMisc.c:2457-2461)
    if getattr(member, "gold", 0) < BRIBE:
        cue(sfx.ERROR)
        return CANNOT_PAY  # UltimaMisc.c:2462-2467
    member.gold -= BRIBE  # paid before the guard test (UltimaMisc.c:2468-2474)
    if npc is not None:
        if str(getattr(npc, "tile_name", "")).lower() != "guard":
            return NO_EFFECT
        game_map.npcs.remove(npc)
        return ""
    if str(creature.get("tile", creature.get("tile_name", ""))).lower() != "guard":
        return NO_EFFECT
    creatures.remove(creature)
    return ""


def do_steal(
    party: Party,
    member: PartyMember,
    x: int,
    y: int,
    direction: Direction,
    game_map: GameMap | None,
    rng=None,
) -> list[str]:
    """LairWare Steal (UltimaMain.c:2248-2287), with the C64's roll.

    The roll first: a byte under the factor (:func:`_steal_factor`, C64
    $6606 -> $7425) succeeds. A good roll
    still needs a counter tile (0x94-0xE4) next to the thief and a chest
    (0x24) three tiles out; it then becomes floor and GetChestBooty pays.
    Any failure: three times in four "Failed!", else every guard turns
    hostile (ctrl 0xC0) and "Watch out!".
    """
    from py_exodus.world import chests

    roll = (rng or random).randrange
    chest = None
    if roll(256) < _steal_factor(member) and game_map is not None and direction is not None:
        counter = game_map.get_tile(x + direction.dx, y + direction.dy)
        target = (x + 3 * direction.dx, y + 3 * direction.dy)
        far = game_map.get_tile(*target)
        if (
            # A shop counter is a tile of the ``signs`` rule, as Transact
            # reads it (the one test, in the tile data; this one spelled
            # out LairWare's 37-57, a tile short of the rule's range).
            counter is not None and getattr(counter, "rule", "") == "signs"
            and far is not None and getattr(far, "rule", "") == "chest"
        ):
            chest = target
    if chest is None:
        if roll(256) & 0x03:
            return [STEAL_FAILED]
        if game_map is not None:
            game_map.alarmed = True
            for npc in game_map.npcs:
                if str(getattr(npc, "tile_name", "")).lower() == "guard":
                    npc.movement = "ATTACK_AVATAR"
                    npc.turned = True
        cue(sfx.FAIL)  # UltimaMain.c:2272-2273
        # No Alarm: LairWare's own sound (user ruling 2026-12-01).
        return [WATCH_OUT]

    game_map.set_tile(chest[0], chest[1], chests.floor_tile())  # PutXYVal(0x20, ...)
    booty = chests.ChestOpenResult()
    chests.chest_booty(member, booty)  # GetChest(2, chnum): booty, no trap
    return list(booty)


def do_dig(party: Party, member: PartyMember, x: int, y: int, game_map) -> str:
    """LairWare Dig (UltimaMisc.c:2417-2430): only on Sosaria (``Party[3]
    != 0`` -> NotHere). At (33, 3) the Exotic weapon count is SET to 1, at
    (19, 44) the Exotic armour's; anywhere else NotHere."""
    if not _is_sosaria_surface(game_map):
        cue(sfx.ERROR)  # NotHere, UltimaMisc.c:2431
        return NOT_HERE
    weapons, armour = DIGS
    if (x, y) == weapons:
        _set_one(member.weapons, WeaponType.EXOTIC, getattr(member, "weapon", None))
        return EXOTICS
    if (x, y) == armour:
        _set_one(member.armors, ArmorType.EXOTIC, getattr(member, "armor", None))
        return EXOTICS
    cue(sfx.ERROR)  # NotHere, UltimaMisc.c:2442
    return NOT_HERE


def _set_one(stacks: dict, kind, equipped) -> None:
    """``Player[rosNum][item] = 1``: LW counts the readied one in the stack,
    the port keeps it out."""
    stacks[kind] = 0 if equipped == kind else 1


def do_pray(x: int, y: int, map_id, map_name: str = "") -> str:
    """LairWare Pray (UltimaMisc.c:2466-2481): only in the town entered at
    LocationX[4] (Yew), standing on (0x30, 0x30); else NoEffect."""
    if _matches_map(map_id, map_name, "YEW") and (x, y) == PRAY_SQUARE:
        return VISION
    return NO_EFFECT


def do_search(member: PartyMember, x: int, y: int, map_id, map_name: str = "") -> str | None:
    """SEARCH (O-menu): the Ambrosia card sites (GBC menucmd3.c:1151-1197).

    GBC gates the four sites on ``peermap==12`` (Ambrosia — py map id 13)
    and credits ``players[pnum].markcard`` per member — an idempotent bit
    ``|=``, so a repeat visit grants nothing (coordinator fix round
    2026-11-14: an owned card returns None and the site answers NO
    message). py credits the member's ``cards`` slots (0=Death, 1=Sol,
    2=Moons, 3=Love). LairWare's only search (UltimaMisc.c:2445-2453;
    ledger C-18); there is no S Search letter (S is Steal, C-23).
    """
    if not _matches_map(map_id, map_name, "AMBROSIA"):
        return NO_EFFECT
    if (x, y) not in CARD_SQUARES:
        return NO_EFFECT
    card_index = CARD_SQUARES.index((x, y))
    player = getattr(member, "character", member)
    if player.cards[card_index] > 0:
        return None  # already carries the card — GBC markcard |= is idempotent
    player.cards[card_index] = player.cards[card_index] + 1
    return CARD_MESSAGE



# --- shared prompt flows (both screens; text-log orchestration only) ---


def bribe_flow(text_log: TextLog, party: Party, x: int, y: int, game_map, creatures=None) -> None:
    """BRIBE: member choice → direction prompt → do_bribe.

    GBC checks the purse BEFORE the direction prompt (menucmd3.c:1028), so
    a member under 100 gold answers without the direction step.
    """
    def on_member(who: str) -> None:
        try:
            member = party.get_member(int(who.strip()) - 1)
        except (TypeError, ValueError):
            member = None
        if member is None:
            text_log.add_message(INVALID_MEMBER)
            return
        if member.is_disabled():
            text_log.add_message(INCAPACITATED)
            cue(sfx.ERROR)  # OtherCommand's CheckAlive, UltimaMisc.c:2279
            return

        def on_dir(d: str) -> None:
            direction = Direction.from_name_or_key(d)
            if direction is None:
                text_log.add_message(CANCELLED if not d.strip() else INVALID_DIRECTION)
                return
            message = do_bribe(member, x, y, direction, game_map, creatures=creatures)
            if message:
                text_log.add_message(message)

        text_log.prompt("DIR-", callback=on_dir, single_char=True, tag="bribe:direction")  # C64 $634C

    _prompt_member(text_log, "BRIBE", on_member)


def steal_flow(text_log: TextLog, party: Party, x: int, y: int, game_map) -> None:
    """STEAL: member choice → direction prompt → do_steal.

    GBC answers "ONLY INSIDE." before the member selection
    (menucmd2.c:1455-1460), so the flow refuses first on non-town maps.
    """
    def on_member(who: str) -> None:
        try:
            member = party.get_member(int(who.strip()) - 1)
        except (TypeError, ValueError):
            member = None
        if member is None:
            text_log.add_message(INVALID_MEMBER)
            return
        if member.is_disabled():
            text_log.add_message(INCAPACITATED)  # CheckAlive, UltimaMisc.c:2276
            cue(sfx.ERROR)  # Steal's Incap, UltimaMain.c:2255
            return

        def on_dir(d: str) -> None:
            direction = Direction.from_name_or_key(d)
            if direction is None:
                text_log.add_message(CANCELLED if not d.strip() else INVALID_DIRECTION)
                return
            for line in do_steal(party, member, x, y, direction, game_map):
                text_log.add_message(line)

        text_log.prompt("DIRECT-", callback=on_dir, single_char=True, tag="steal:direction")  # C64 $65F8

    _prompt_member(text_log, "STEAL", on_member)


def dig_flow(text_log: TextLog, party: Party, x: int, y: int, game_map) -> None:
    """DIG: member choice (GBC dodig credits players[pnum]) → do_dig."""

    def on_member(who: str) -> None:
        try:
            member = party.get_member(int(who.strip()) - 1)
        except (TypeError, ValueError):
            member = None
        if member is None:
            text_log.add_message(INVALID_MEMBER)
            return
        if member.is_disabled():
            text_log.add_message(INCAPACITATED)  # CheckAlive, UltimaMisc.c:2276
            cue(sfx.ERROR)  # UltimaMisc.c:2279
            return
        message = do_dig(party, member, x, y, game_map)
        if message:
            text_log.add_message(message)

    _prompt_member(text_log, "DIG", on_member)


def search_flow(text_log: TextLog, party: Party, x: int, y: int, game_map) -> None:
    """SEARCH (O-menu): member choice → do_search (Ambrosia card sites)."""

    def on_member(who: str) -> None:
        try:
            member = party.get_member(int(who.strip()) - 1)
        except (TypeError, ValueError):
            member = None
        if member is None:
            text_log.add_message(INVALID_MEMBER)
            return
        if member.is_disabled():
            text_log.add_message(INCAPACITATED)  # CheckAlive, UltimaMisc.c:2276
            cue(sfx.ERROR)  # UltimaMisc.c:2279
            return
        map_name = str(getattr(game_map, "name", "") or "")
        message = do_search(member, x, y, getattr(game_map, "id", map_name), map_name)
        if message == NO_EFFECT:
            cue(sfx.ERROR)  # no card site: NotHere, UltimaMisc.c:2446-2448
        if message:
            text_log.add_message(message)

    _prompt_member(text_log, "SEARCH", on_member)


def look_flow(text_log: TextLog, name_at) -> None:
    """LairWare Look (UltimaMain.c:2063-2094), the L letter command:
    ``UPrintMessage(69); GetDirection(0); UPrintWin("\\p->");`` then the
    name of what stands there. ``name_at(direction)`` names the monster
    there or else the tile (``look_tile_name``). LW's "make it real" (a
    monster drawn into the map becomes a live wanderer, 2071-2087) is not
    ported (ledger C-24, wontfix)."""

    def on_dir(d: str) -> None:
        direction = Direction.from_name_or_key(d)
        if direction is None:
            text_log.add_message(CANCELLED if not d.strip() else INVALID_DIRECTION)
            return
        text_log.add_message(f"->{name_at(direction)}")  # C64 $6024

    text_log.prompt("Look-", callback=on_dir, single_char=True, tag="look:direction")  # C64 $6018


# LairWare Tiles.plist (refs/ultima3/Resources/English.lproj/Strings): the
# names PrintTile(tile / 4, false) prints, by the port's tile index (the
# same 0-63 order).
# The C64 table ($8797) has the same names in capitals, which it prints.
LW_TILE_NAMES: tuple[str, ...] = (
    "WATER", "GRASS", "BRUSH", "FOREST", "MOUNTAINS", "DUNGEON", "TOWNE",
    "CASTLE", "FLOOR", "CHEST", "HORSE", "FRIGATE", "WHIRLPOOL", "SERPENT",
    "MAN-O-WAR", "PIRATE", "MERCHANT", "JESTER", "GUARD", "LORD BRITISH",
    "FIGHTER", "CLERIC", "WIZARD", "THIEF", "ORC", "SKELETON", "GIANT",
    "DAEMON", "PINCHER", "DRAGON", "BALRON", "EXODUS", "FORCE FIELD", "LAVA",
    "MOON GATE", "WALL", "VOID", "WALL", "A", "B", "C", "D", "E", "F", "G",
    "H", "I", "U", "Y", "L", "M", "N", "O", "P", "W", "R", "S", "T", "SNAKE",
    "SNAKE", "MAGIC", "FIRE", "SHRINE", "RANGER",
)


def look_tile_name(tile) -> str:
    """PrintTile(temp / 4, false) (UltimaText.c:630-634): the tile's
    singular name. Port-only tiles read their own name ("locked_door" is
    a Door)."""
    if tile is None:
        return LW_TILE_NAMES[36]
    index = getattr(tile, "index", -1)
    if 0 <= index < len(LW_TILE_NAMES):
        return LW_TILE_NAMES[index]
    name = str(getattr(tile, "name", "") or "")
    if name == "locked_door":
        return "DOOR"
    return name.replace("_", " ").upper() or LW_TILE_NAMES[36]


def look_monster_name(tile_name: str, variant: int = 0, plural: bool = False, asset_mgr=None) -> str:
    """PrintMonster(which, plural, variant) (UltimaText.c:642-660): the
    variant's name, else the type's, plural outside towns and castles."""
    from py_exodus.world.monster_variants import plural_name, variant_name

    if plural:
        return plural_name(tile_name, variant).upper()
    named = variant_name(tile_name, variant)
    if named:
        return named.upper()
    tile = asset_mgr.get_tile_by_name(tile_name) if asset_mgr is not None else None
    if tile is not None:
        return look_tile_name(tile)
    return str(tile_name).replace("_", " ").upper()


# --- internal helpers ---


def _prompt_member(text_log: TextLog, label: str, callback) -> None:
    """The member question: Steal's ``Plr to steal-`` (C64 $65D7), the
    Other command's ``WHOSE ACTION-`` (C64 $612E)."""
    query = "Plr to steal-" if label == "STEAL" else "WHOSE ACTION-"
    text_log.prompt(query, callback=callback, single_char=True, tag=f"{label.lower()}:member")


def _is_sosaria_surface(game_map) -> bool:
    """GBC ``inside == 0``: only the Sosaria overworld (ult3.c:1150)."""
    return (
        game_map is not None
        and game_map.map_type == MapType.WORLD
        and game_map.id == MAP_NAME_TO_ID["SOSARIA"]
    )


def _matches_map(map_id, map_name: str, name: str) -> bool:
    """Match a map reference by id or display name (py id / GBC peermap map)."""
    if str(map_name).strip().upper() == name:
        return True
    try:
        return int(map_id) == MAP_NAME_TO_ID[name]
    except (TypeError, ValueError):
        return str(map_id).strip().upper() == name


def _steal_factor(member) -> int:
    """The C64's steal threshold ($7425): DEX, + $80 for a Thief or + $40
    for a Barbarian, Illusionist, Ranger or Alchemist (C-27), each with the
    1 the ``ADC`` carries in from the matching ``CMP``. A byte under it
    steals."""
    factor = int(getattr(member, "dex", 0) or 0)
    if getattr(member, "profession", None) == Profession.THIEF:
        return factor + 0x80 + 1
    if getattr(member, "profession", None) in _STEAL_PLUS_64:
        return factor + 0x40 + 1
    return factor


def add_item(stacks: dict, kind, equipped=None) -> None:
    """LairWare AddItem (UltimaMisc.c:504-508): +1, the stack capped at 99.

    LW counts the readied weapon / worn armour in its stack; the port keeps
    it out of ``stacks``, so the cap leaves room for it.
    """
    cap = MOST_ITEMS - (1 if equipped == kind else 0)
    stacks[kind] = min(cap, int(stacks.get(kind, 0)) + 1)
