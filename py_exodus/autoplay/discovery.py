"""Discovery mode: an autoplay that acts only on what it has been told.

Full Autoplay has two modes. Walkthrough (the default) knows the whole game
and goes the shortest way to the end. Discovery plays as a player who has
the cloth map (bare land: it marks no town, castle or dungeon) and the Book
of Lore: every quest step waits until a line that carries it has been shown
in the message window, and every place until it has been seen on Sosaria
(or, for Dawn, until someone says exactly where it is). The design, the clue
survey and the user's decisions (2026-12-08) are in
docs/analysis/2026-12-08-discovery-mode-clue-survey.md.

What this module holds:

- the **notebook**: facts learned, lines heard (with where), towns canvassed,
  pub and oracle lines bought, dungeon levels peered with a gem, isle tiles
  dug. It lives on the party (``party.discovery``, a plain dict) and is saved
  with the game;
- the **clue table**: a fragment of a line shown on screen, and the facts it
  carries. Reading the message log against it is the reading a player does;
- the **gates**: what each walkthrough goal needs to be known first, and the
  errand that finds it out;
- the **places**: what the party has seen of Sosaria (the original's sight,
  world/field_of_view.py), the gates it has seen there, and the frontier an
  explorer walks or sails to next;
- the **curiosity order** for a party with nothing better to do: canvass the
  nearest known town not yet canvassed, buy the next pub or oracle line,
  explore, or level up.

The walkthrough's goals, routing and combat are reused as they are: the mode
changes what the party wants, not how it walks or fights.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from py_exodus.autoplay import services
from py_exodus.constants import SIZE
from py_exodus.special_commands import BRIBE

if TYPE_CHECKING:
    from py_exodus.autoplay.planner import Goal
    from py_exodus.entities.party import Party


# --- facts -----------------------------------------------------------------

#: The facts for the notebook alone (user, 2026-12-28: "audit for all other
#: clues that aren't treated as such"): no autoplay acts on them, and Autoplay
#: 2.0's table (assets/data/clues.json) leaves them out.
NOTED: dict[str, str] = {
    "jester": "seek the jester in Castle Fire",
    "four_as_one": "Exodus is four as one",
    "marks_useful": "marks are useful",
    "fire_chamber": "a chamber of fire, eight levels down",
    "dawn_brief": "Dawn lasts but a brief moment",
    "cards_useful": "cards are useful",
    "fountains": "fountains, fair and foul, in dungeons",
    "dont_drink": "a writing warns: don't drink",
    "dungeons_aid": "the dungeons aid the search",
    "montors": "the Montors give guidance",
    "to_learn": "marks, cards and hidden shrines to learn of",
    "seek_find": "search, and ye shall find",
    "round_back": "look round back",
}

#: Fact -> the notebook's short note for it (and the pop-up).
FACT_NOTES: dict[str, str] = {
    "mark_kings": "past level 5, the Mark of Kings",
    "marks_dungeons": "marks come from hot metal, in dungeons",
    "mark_names": "four marks: fire, force, snake, king",
    "devil_guard": "Devil Guard knows the marks",
    "fire_dungeon": "seek the Dungeon of Fire",
    "mark_snake": "a mark helps invoke the snake",
    "bribe": "guards can be bribed",
    "moongates": "the moons link places",
    "dawn": "Dawn, at each new pair of moons",
    "exotics": "only Exotic arms win",
    "exotics_dawn": "Exotic clues at Dawn",
    "dig": "the Exotics are dug up",
    "dig_isles": "dig on isles",
    "ambrosia": "seek lost Ambrosia",
    "whirlpool": "Ambrosia is past the whirlpool",
    "shrines": "Ambrosia has four shrines",
    "search": "search the shrines for cards",
    "snake": "Exodus is past the silver snake",
    "invoke": "invoke the snake, with a mark",
    "pray": "pray in the Circle of Light",
    "circle": "the Circle of Light is in Yew",
    "evocare": "the word is EVOCARE",
    "insert": "insert four cards into panels",
    "card_names": "four cards: sol, moon, death, love",
    "time_lord": "seek the Lord of Time",
    "time_dungeon": "the Dungeon of Time",
    "card_order": "love, sol, moons, death",
    "dawn_where": "Dawn lies west 8, south 35 of the castle",
    **NOTED,
}

#: (fragment of a line as shown, facts it carries). Matched upper-case with
#: runs of white space as one space, so a line the log wrapped still matches.
CLUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # Lord British, and Devil Guard: the marks
    ("SEEK YE, THE MARK OF KINGS", ("mark_kings",)),
    ("THE KING FAVORS A 'MARK'", ("mark_kings",)),
    ("'MARKS' GAINED IN DUNGEONS", ("marks_dungeons",)),
    ("HOT METAL LEAVES A 'MARK'", ("marks_dungeons",)),
    ("4 'MARKS', 4 USES", ("marks_dungeons",)),
    ("SEEK YE THE DUNGEON OF FIRE", ("fire_dungeon",)),
    ("A 'MARK' HELPS INVOKE THE SNAKE", ("mark_snake", "invoke")),
    # the snake
    ("EXODUS LIES BEYOND THE SILVER SNAKE", ("snake",)),
    ("'INVOKE' THE SILVER SNAKE", ("invoke",)),
    ("TO PASS YOU NEED A MARK", ("invoke",)),
    ("<PRAY> FOR THE INVOCATION", ("pray",)),
    ("<PRAY> IN THE CIRCLE OF LIGHT", ("pray", "circle")),
    ("WELCOME TO THE CIRCLE OF LIGHT", ("circle",)),
    ("YELL 'EVOCARE'", ("evocare",)),
    # guards
    ("<BRIBE> GUARDS", ("bribe",)),
    ("<BRIBE> ME TO ENTER", ("bribe",)),
    # Dawn and the Exotics
    ("'DAWN' COMES EACH NEW PAIR", ("dawn",)),
    ("DAWN RISES IN THE DARK FOREST", ("dawn",)),
    ("WEST-8, SOUTH-35, AND AWAIT DAWN", ("dawn", "dawn_where")),
    ("DAWN, THE CITY OF MYTHS", ("dawn",)),
    ("ONLY WITH EXOTIC ARMS CAN YOU WIN", ("exotics",)),
    ("ONLY EXOTICS WILL PROTECT", ("exotics",)),
    ("EVER SEEN, EXOTIC ARMS", ("exotics",)),
    ("'EXOTICS' ARE USEFUL", ("exotics",)),
    ("EXOTIC CLUES FOUND AT DAWN", ("exotics", "exotics_dawn", "dawn")),
    ("<DIG> UP EXOTICS", ("dig", "exotics")),
    ("<DIG> CAREFULLY", ("dig",)),
    ("<DIG> ON ISLES", ("dig_isles",)),
    # Ambrosia
    ("QUEST YE UNTO LOST AMBROSIA", ("ambrosia",)),
    ("AMBROSIA AWAITS", ("ambrosia",)),
    ("AMBROSIA, EVER HEARD OF IT", ("ambrosia",)),
    ("I'VE BEEN BEYOND THE WHIRLPOOL", ("ambrosia", "whirlpool")),
    ("FROM THE POOL DARK AND COLD", ("whirlpool",)),
    ("SHRINES OF KNOWLEDGE, SHRINES OF STRENGTH", ("shrines", "whirlpool")),
    ("SEEK YE, THE SHRINES OF TRUTH", ("shrines",)),
    ("SHRINES THERE ARE AGAIN BUT 4", ("shrines",)),
    ("<SEARCH> THE SHRINES", ("search", "shrines")),
    ("<SEARCH> FOR CARDS", ("search",)),
    # the cards
    ("<INSERT> CARDS INTO PANELS", ("insert",)),
    ("<INSERT> CARDS INTO EXODUS", ("insert",)),
    ("4 CARDS, 4 PANELS", ("insert",)),
    ("4 CARDS, 4 SLOTS", ("insert",)),
    ("THE CARDS THEIR SUITS DO NUMBER 4", ("card_names",)),
    ("OF MARKS I SAY THERE ARE BUT 4", ("mark_names",)),
    ("LEARN THEIR USE IN DEVIL GUARD", ("devil_guard",)),
    ("THE CONJUNCTION OF THE MOONS FINDS LINK", ("moongates",)),
    ("SEEK YE OUT THE LORD OF TIME", ("time_lord",)),
    ("THERE SEEK OUT THE LORD OF TIME", ("time_lord",)),
    ("TIME AWAITS", ("time_dungeon",)),
    ("WAY IS LOVE, SOL, MOONS & DEATH", ("card_order",)),
    # for the notebook alone (NOTED)
    ("SEEK THE JESTER IN CASTLE FIRE", ("jester",)),
    ("EXODUS IS FOUR AS ONE", ("four_as_one",)),
    ("'MARKS' ARE USEFUL", ("marks_useful",)),
    ("CHAMBER OF FIRE", ("fire_chamber",)),
    ("DAWN LASTS BUT A BRIEF MOMENT", ("dawn_brief",)),
    ("'CARDS' ARE USEFUL", ("cards_useful",)),
    ("FOUNTAINS FAIR & FOUNTAINS FOUL", ("fountains",)),
    ("DON'T DRINK!", ("dont_drink",)),
    ("TO DUNGEONS THOU MUST FARE", ("dungeons_aid",)),
    ("UNTO THE MONTORS THOU MUST GO", ("montors",)),
    ("LEARN OF MARKS & PLAYING CARDS", ("to_learn",)),
    ("SEARCH, AND YE SHALL FIND", ("seek_find",)),
    ("ROUND BACK!", ("round_back",)),
)

_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Upper case, runs of white space as one space."""
    return _WS.sub(" ", text.upper()).strip()


_CLUES_NORM = tuple((normalize(frag), facts) for frag, facts in CLUES)

#: The successful dig's word (special_commands.EXOTICS).
_DIG_FOUND = "EXOTICS!"
_NOT_HERE = "NOT HERE!"

# --- places ------------------------------------------------------------------

#: Town map id -> (Sosaria gate, name). The US cloth map marks none of them
#: (user 2026-12-11: places are known once seen).
TOWNS: dict[int, tuple[tuple[int, int], str]] = {
    1: ((45, 18), "Castle of Lord British"),
    3: ((46, 19), "Britain"),
    4: ((34, 16), "Yew"),
    5: ((6, 13), "Moon"),
    6: ((7, 44), "Grey"),
    7: ((18, 31), "Devil Guard"),
    8: ((49, 58), "Montor East"),
    9: ((47, 58), "Montor West"),
    10: ((56, 31), "Death Gulch"),
    11: ((37, 53), "Dawn"),
    12: ((30, 2), "Fawn"),
}
#: Walked to from the start.
MAINLAND_TOWNS = (1, 3, 4, 5, 6, 8, 9)
#: Reached by ship or moongate, once the party is strong enough to travel.
FAR_TOWNS = (12, 7)
#: Towns a party goes to for a pub line: every pub but Death Gulch's and
#: Dawn's (added while Dawn is open). The castle's oracle is behind one
#: locked door, Dawn's is open while Dawn is.
PUB_TOWNS = tuple(mid for mid in services.PUBS if mid not in (10, 11))

#: Every gate on Sosaria a party can come to know: towns, castles,
#: dungeons. Map id -> (x, y).
PLACES: dict[int, tuple[int, int]] = {
    **{mid: xy for mid, (xy, _name) in TOWNS.items()},
    2: (10, 53),    # the Castle of Death
    14: (56, 6), 15: (46, 7), 16: (9, 28), 17: (49, 34),
    18: (19, 57), 19: (58, 44), 20: (58, 30),
}
SOSARIA_SIZE = SIZE
#: Curiosity explores from this level (the second-best member's).
EXPLORE_LEVEL = 3
#: Turns a forest post is watched for Dawn: one full turn of both moons
#: (Party.advance_moons: 24 phases, one each 4 Sosaria turns).
DAWN_WATCH_TURNS = 100

#: The Marks' names as the notebook keeps them (DungeonTile), by index.
MARK_NAMES = {0: "MARK_KINGS", 1: "MARK_FIRE", 2: "MARK_SNAKE", 3: "MARK_FORCE"}

DAWN_MAP = 11
YEW_MAP = 4
CASTLE_MAP = 1
#: Dawn's three dig wizards: the one in the corner is walled in by the
#: other two (survey 6.1).
DAWN_WIZARD_CORNER = (57, 57)
DAWN_WIZARD_FLANKS = ((57, 56), (56, 57))
#: Yew's Circle of Light (special_commands.do_pray).
YEW_PRAY_TILE = (48, 48)
#: The Dungeon of Time.
TIME_DUNGEON = 20
TIME_LORD_LEVEL = 7

#: Pub: 10 gold a line, 1-9 (the answer takes two digits: 90 is the top).
PUB_LINES = 9
#: Oracle: 100 gold a line, 1-9 (one digit).
ORACLE_LINES = 9
#: Gold kept back when a line is bought on the way (not an errand).
PUB_KEEP = 150
ORACLE_KEEP = 800
#: An errand's oracle line keeps less: the castle gate is waiting on it.
ORACLE_ERRAND_KEEP = 200
GEM_PRICE = 75
#: A town is canvassed once its people are spoken to; a person not reached
#: (a locked door, a guard, the lava) is tried again when the means change.
CANVASS_LEVEL = 3
FAR_LEVEL = 6
DAWN_LEVEL = 5
#: Attacking a dig wizard in Dawn calls the guards (eight of them): at 5
#: the party lived through it in seed 5 and wiped in seed 3 (2026-12-12),
#: and at 8 a guard still caught and wiped one by the gate (seed 5 with
#: dungeon clearing), so the fight waits for a much stronger party than
#: the talking does. The clue is wanted only for the late dig.
DAWN_FIGHT_LEVEL = 12
#: Gold the fight waits for (user 2026-12-14): a bribe for each of
#: Dawn's eight guards, and some over. The guards are bribed one at a time
#: from a pocket the party holds (controller._flee_town).
DAWN_BRIBE_GOLD = 8 * BRIBE + 200
#: But not forever: a party that has been ready for the fight this many
#: moves without the gold goes in anyway, as before the bribes (batch
#: 1ef9999 seeds 7, 16, 60: level 25, never over 900 gold after step
#: 100,000, no Exotics; they ground on until they died).
DAWN_GOLD_WAIT_MOVES = 15000


def dawn_gold_ok(party: Party, nb: dict) -> bool:
    """The gold for Dawn's guards is in hand, or waited for long enough.
    The wait is counted once, from the first shortfall of the game: once
    it has run out, a later shortfall does not start another."""
    if party.gold >= DAWN_BRIBE_GOLD:
        return True
    since = nb.setdefault("dawn_gold_since", getattr(party, "moves", 0))
    return getattr(party, "moves", 0) - since >= DAWN_GOLD_WAIT_MOVES


# --- the notebook ----------------------------------------------------------


def new_notebook() -> dict[str, Any]:
    return {
        "facts": [],
        # [text, where] for each clue line, in the order heard
        "heard": [],
        # map id -> [[start x, start y], ...] of people spoken to
        "talked": {},
        # map id -> the means key the canvass ended with
        "canvassed": {},
        "pub": 0,      # highest pub line bought (1-9)
        "oracle": 0,   # highest oracle line bought (1-9)
        # [dungeon map id, z] levels peered with a gem
        "peered": [],
        "ambrosia_peered": False,
        # isle tiles dug, and the tiles where the Exotics came up: [x, y, kind]
        "dug": [],
        "dig_sites": [],
        "dawn_fights": 0,
        # the dungeon a BUY_GEMS errand stocks for: [map id, z] or None
        "gem_goal": None,
        # places (map ids) seen on Sosaria, in the order found
        "places": [],
        # Sosaria's tiles ever seen: a 64x64 bit set, as hex
        "seen": "",
        # forest posts watched a full moon cycle for Dawn: [x, y]
        "dawn_watched": [],
    }


def notebook(party: Party) -> dict[str, Any] | None:
    """The party's notebook while discovery mode is on, else None."""
    if not getattr(party, "discovery_active", False):
        return None
    return ensure_notebook(party)


def ensure_notebook(party: Party) -> dict[str, Any]:
    """The party's notebook in any mode, begun if there is none: for writing
    in (autoplay/notetaker.py) and showing. Autoplay decides by
    ``notebook``, which is None outside discovery mode."""
    nb = getattr(party, "discovery", None)
    if nb is None:
        nb = party.discovery = new_notebook()
    elif "places" not in nb:
        # A notebook from before places were tracked (its games knew the
        # whole map): keep the places it had been to.
        been = {int(t) for t in nb.get("canvassed", {})} | {p[0] for p in nb.get("peered", [])}
        nb["places"] = sorted(m for m in been | {1, 3} if m in PLACES)
        nb.setdefault("seen", "")
        nb.setdefault("dawn_watched", [])
    return nb


def has(nb: dict, *facts: str) -> bool:
    known = nb["facts"]
    return all(f in known for f in facts)


def learn(nb: dict, text: str, where: str) -> list[str]:
    """Read ``text`` (shown in the message window at ``where``) against the
    clue table; return the facts newly learned."""
    norm = normalize(text)
    new: list[str] = []
    for frag, facts in _CLUES_NORM:
        if frag not in norm:
            continue
        if not any(h[0] == frag for h in nb["heard"]):
            nb["heard"].append([frag, where])
        new.extend(f for f in facts if f not in nb["facts"] and f not in new)
    for f in new:
        nb["facts"].append(f)
    if "dawn_where" in new:
        know_place(nb, DAWN_MAP)
    return new


# --- places seen -------------------------------------------------------------


def place_known(nb: dict, map_id: int) -> bool:
    return map_id in nb.get("places", ())


def know_place(nb: dict, map_id: int) -> bool:
    """Add a place; True when it is new."""
    places = nb.setdefault("places", [])
    if map_id in places:
        return False
    places.append(map_id)
    return True


def visit(nb: dict, map_id: int) -> None:
    """The party is inside ``map_id``: it knows where it is."""
    if map_id not in PLACES:
        return
    know_place(nb, map_id)
    visited = nb.setdefault("visited", [])
    if map_id not in visited:
        visited.append(map_id)


def line_bought(nb: dict, kind: str, n: int) -> None:
    """Pub or oracle line ``n`` bought by hand, in any order. ``nb[kind]``
    (the highest of an unbroken run, what discovery buys on from) follows."""
    bought = nb.setdefault(f"{kind}_bought", [])
    if n not in bought:
        bought.append(n)
    while nb[kind] + 1 in bought:
        nb[kind] += 1


def lines_bought(nb: dict, kind: str) -> int:
    """How many different pub or oracle lines the party has bought."""
    return len(set(range(1, nb.get(kind, 0) + 1)) | set(nb.get(f"{kind}_bought", ())))


def seen_bits(nb: dict) -> bytearray:
    s = nb.get("seen") or ""
    n = SOSARIA_SIZE * SOSARIA_SIZE // 8
    return bytearray.fromhex(s) if len(s) == 2 * n else bytearray(n)


def is_seen(bits: bytearray, x: int, y: int) -> bool:
    i = (y % SOSARIA_SIZE) * SOSARIA_SIZE + (x % SOSARIA_SIZE)
    return bool(bits[i >> 3] & (1 << (i & 7)))


def see(nb: dict, tiles, dawn_open: bool = False) -> list[int]:
    """Mark Sosaria's ``tiles`` seen; return the places newly found among
    them (Dawn only while it is there, on a double new moon)."""
    bits = seen_bits(nb)
    changed = False
    shown = set()
    for x, y in tiles:
        if not (0 <= x < SOSARIA_SIZE and 0 <= y < SOSARIA_SIZE):
            continue
        shown.add((x, y))
        i = y * SOSARIA_SIZE + x
        if not bits[i >> 3] & (1 << (i & 7)):
            bits[i >> 3] |= 1 << (i & 7)
            changed = True
    if changed:
        nb["seen"] = bits.hex()
    new = []
    for mid, xy in PLACES.items():
        if xy in shown and (mid != DAWN_MAP or dawn_open) and know_place(nb, mid):
            new.append(mid)
    return new


def seen_count(nb: dict) -> int:
    return sum(bin(b).count("1") for b in seen_bits(nb))


#: The pop-ups that are finds; any other title is a clue's topic.
FIND_TITLES = ("A place found", "Found", "Learned", "Cleared")


def note_find(nb: dict, title: str, text: str, source: str = "") -> None:
    """Keep the last two finds for the strip under the map (user 2026-12-21)."""
    if title in FIND_TITLES:
        nb["finds"] = [*nb.get("finds", ()), [text, source]][-2:]


def last_finds(nb: dict) -> list[list[str]]:
    """Up to two finds, [text, where], newest first."""
    return list(reversed(nb.get("finds", ())))


def places_unknown(nb: dict) -> list[int]:
    return [m for m in PLACES if not place_known(nb, m)]


_frontier_cache: dict[str, Any] = {"key": None, "out": frozenset()}


def frontier(nb: dict, terr, gates=()) -> frozenset[tuple[int, int]]:
    """Seen tiles the party can stand on (land or sea) next to a tile not
    yet seen, and the moongates (known, user decision 2026-12-08) not yet
    seen, which a gate trip reaches: where an explorer goes next. Cached
    until more is seen."""
    # The terrain is kept and compared by identity: an ``id()`` in the key
    # could match a new object at a freed one's address.
    key = (nb.get("seen"), tuple(gates))
    if _frontier_cache["key"] == key and _frontier_cache.get("terr") is terr:
        return _frontier_cache["out"]
    bits = seen_bits(nb)
    out = frozenset(_frontier(nb, terr) | {g for g in gates if not is_seen(bits, *g)})
    _frontier_cache.update(key=key, terr=terr, out=out)
    return out


def still_frontier(nb: dict, tile: tuple[int, int], gates=()) -> bool:
    """Is ``tile`` still on the frontier (without working the whole of it
    out again)?"""
    bits = seen_bits(nb)
    x, y = tile
    if not is_seen(bits, x, y):
        return tile in gates
    n = SOSARIA_SIZE
    return any(
        not is_seen(bits, (x + dx) % n, (y + dy) % n)
        for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy
    )


def _frontier(nb: dict, terr) -> set[tuple[int, int]]:
    bits = seen_bits(nb)
    out = set()
    n = SOSARIA_SIZE
    for (x, y) in terr.foot | terr.sea:
        if not is_seen(bits, x, y):
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and not is_seen(bits, (x + dx) % n, (y + dy) % n):
                    out.add((x, y))
                    break
            else:
                continue
            break
    return out


def dawn_posts(nb: dict, forest: set[tuple[int, int]]) -> list[tuple[int, int]]:
    """"Dawn rises in the dark forest": one post per 8x8 stretch of forest
    (with ten forest tiles or more; the cloth map shows the forests), the
    forest tile nearest its middle; the posts not yet watched a full moon
    cycle."""
    cells: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y in forest:
        cells.setdefault((x // 8, y // 8), []).append((x, y))
    watched = {tuple(p) for p in nb.get("dawn_watched", ())}
    posts = []
    for (cx, cy), tiles in sorted(cells.items()):
        if len(tiles) < 10:
            continue
        mid = (cx * 8 + 4, cy * 8 + 4)
        post = min(tiles, key=lambda t: (abs(t[0] - mid[0]) + abs(t[1] - mid[1]), t))
        if post not in watched:
            posts.append(post)
    return posts


def is_guard(npc) -> bool:
    """A guard: never canvassed, as no guard's line is a clue (user
    2026-12-14; the lines are listed at the canvass)."""
    return str(getattr(npc, "tile_name", "")).lower() == "guard"


def talked(nb: dict, map_id: int) -> list:
    return nb["talked"].setdefault(str(map_id), [])


def peered(nb: dict, map_id: int, z: int) -> bool:
    """A level known: peered with a gem, or cleared on foot (the party has
    seen all of it it can reach; dungeon_knowledge)."""
    return [map_id, z] in nb["peered"] or [map_id, z] in nb.get("dcleared", ())


def gems_held(party: Party) -> int:
    return sum(m.gems for m in party.members if not m.is_disabled())


def gems_needed(nb: dict, map_id: int, max_z: int, every: bool = False) -> int:
    """Levels 0..max_z of the dungeon not yet peered. With ``every`` a level
    cleared on foot counts too: what is still to be found there is behind a
    secret door, which only a gem shows."""
    from py_exodus.autoplay.dungeon_knowledge import level_peered

    known = level_peered if every else peered
    return sum(1 for z in range(max_z + 1) if not known(nb, map_id, z))


def gems_short(party: Party, nb: dict) -> int:
    """Gems still to buy for the dungeon the notebook is stocking for."""
    goal = nb.get("gem_goal")
    if not goal:
        return 0
    return max(0, gems_needed(nb, *goal) - gems_held(party))


def means_key(party: Party, nb: dict) -> list:
    """What a canvass could not get past (a locked door, a guard, the lava)
    depends on these; a town is canvassed again when they change."""
    living = [m for m in party.members if not m.is_disabled()]
    return [
        any(m.keys > 0 for m in living),
        bool(living) and all(m.marks[1] > 0 for m in living),
        has(nb, "bribe") and party.gold >= 300,
    ]


# --- the gates -------------------------------------------------------------


def _levels(party: Party) -> list[int]:
    return sorted(m.level for m in party.members if not m.is_disabled()) or [0]


def _second_level(party: Party) -> int:
    lv = _levels(party)
    return lv[min(1, len(lv) - 1)]


def canvass_candidates(party: Party, nb: dict) -> list[int]:
    """Towns the curious party would go and talk in now, nearest first."""
    lv = _second_level(party)
    living = [m for m in party.members if not m.is_disabled()]
    kings = bool(living) and all(m.marks[0] > 0 for m in party.members)
    towns: list[int] = [1, 3]
    if lv >= CANVASS_LEVEL:
        towns += [t for t in MAINLAND_TOWNS if t not in towns]
    if has(nb, "dawn") and lv >= DAWN_LEVEL:
        towns.append(DAWN_MAP)
    if kings and lv >= FAR_LEVEL and all(str(t) in nb["canvassed"] for t in MAINLAND_TOWNS):
        towns += list(FAR_TOWNS)
    key = means_key(party, nb)
    out = []
    for t in towns:
        if not place_known(nb, t):
            continue
        done = nb["canvassed"].get(str(t))
        if done is None or (done != key and _unreached_left(nb, t) and _more_means(key, done)):
            out.append(t)
    px, py = party.x, party.y
    return sorted(out, key=lambda t: abs(TOWNS[t][0][0] - px) + abs(TOWNS[t][0][1] - py))


def _unreached_left(nb: dict, map_id: int) -> bool:
    return bool(nb.setdefault("unreached", {}).get(str(map_id)))


def _more_means(now: list, then: list) -> bool:
    """A means the party lacked at the last canvass it holds now."""
    return any(a and not b for a, b in zip(now, then))


def pub_due(party: Party, nb: dict, keep: int = PUB_KEEP) -> bool:
    if not any(place_known(nb, t) for t in PUB_TOWNS):
        return False
    k = nb["pub"] + 1
    return k <= PUB_LINES and party.gold >= 10 * k + keep


def oracle_due(party: Party, nb: dict, keep: int = ORACLE_KEEP) -> bool:
    k = nb["oracle"] + 1
    return k <= ORACLE_LINES and party.gold >= 100 * k + keep


def castle_oracle_open(party: Party, nb: dict) -> bool:
    """The castle's oracle needs a key for its door, and stands in a room
    ringed by lava: after two visits that could not reach him, the party
    goes to Dawn's instead."""
    if nb.get("shut", {}).get(str(CASTLE_MAP), 0) >= 2 or not place_known(nb, CASTLE_MAP):
        return False
    return any(m.keys > 0 for m in party.members if not m.is_disabled())


def oracle_reachable(party: Party, nb: dict) -> bool:
    """An oracle the party can go to: the castle's, or Dawn's (open while
    Dawn is, and waited for at its gate)."""
    return (has(nb, "dawn") and place_known(nb, DAWN_MAP)) or castle_oracle_open(party, nb)


def lines_cost(party: Party) -> int:
    """Gold the pub and oracle lines not yet bought cost (0 outside
    discovery mode): it gives gold a use, so the raids go on for it."""
    nb = notebook(party)
    if nb is None:
        return 0
    return sum(10 * k for k in range(nb["pub"] + 1, PUB_LINES + 1)) + sum(
        100 * k for k in range(nb["oracle"] + 1, ORACLE_LINES + 1)
    )


def all_lines_bought(nb: dict) -> bool:
    return nb["pub"] >= PUB_LINES and nb["oracle"] >= ORACLE_LINES


def clue_errand_due(party: Party, nb: dict) -> bool:
    """A trip to a pub or an oracle is worth it now."""
    if pub_due(party, nb):
        return True
    return oracle_due(party, nb) and oracle_reachable(party, nb)


def curiosity(party: Party, nb: dict) -> Goal:
    """Nothing to pursue: canvass, buy a line, or level up."""
    from py_exodus.autoplay.planner import Goal, needs_heal

    if needs_heal(party, 50) or any(m.is_disabled() for m in party.members):
        return Goal.GRIND_AND_LEVEL  # its rests, heals and raisings come first
    if canvass_candidates(party, nb):
        return Goal.CANVASS_TOWN
    if clue_errand_due(party, nb):
        return Goal.BUY_CLUES
    rise = any(not m.is_disabled() and m.lord_british_refusal() is None for m in party.members)
    if _second_level(party) >= EXPLORE_LEVEL and explore_due(nb) and not rise:
        return Goal.EXPLORE  # (a member who can rise goes to Lord British first)
    if not rise:
        clear = _clear_errand(party, nb)
        if clear is not None:
            return clear
    return Goal.GRIND_AND_LEVEL


def _clear_errand(party: Party, nb: dict) -> Goal | None:
    """A known dungeon with levels to clear at the party's strength
    (dungeon_knowledge): torches and food first, then the dungeon."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.planner import Goal

    if dk.clear_target(party, nb) is None:
        # Only dungeons waiting for a gem are left: buy one, gold allowing.
        stuck = [
            m for m in dk.DUNGEONS
            if dk.waits_for_gem(nb, m) and dk.clearable(nb, m, dk.clear_depth(party))
        ]
        if stuck and gems_held(party) == 0 and party.gold >= GEM_PRICE + 100:
            m = stuck[0]
            nb["gem_goal"] = [m, nb["dstuck"][str(m)]]
            return Goal.BUY_GEMS
        if not reharvest_due(party, nb):
            nb.pop("reharvest", None)
            return None
        # Poor, with no raid open: back over cleared levels for the chests.
        nb["reharvest"] = dk.reharvest_target(party, nb, keep=nb.get("reharvest"))
    else:
        nb.pop("reharvest", None)
    living = [m for m in party.members if not m.is_disabled()]
    light = _light_errand(party, nb, 2 * dk.CLEAR_TORCHES)
    if light is not None:
        return light
    if _no_light(party):
        return None  # no light, no gold for any: level up (and earn) first
    if any(m.food < dk.CLEAR_FOOD for m in living):
        return Goal.BUY_FOOD if party.gold >= 30 else None
    return Goal.CLEAR_DUNGEON


def _no_light(party: Party) -> bool:
    """No torch, and nobody with the MP to light the way."""
    from py_exodus.autoplay.policy import POLICY

    return (
        not any(m.torches > 0 for m in party.members if not m.is_disabled())
        and POLICY.dungeon_light_caster(party) is None
    )


def _light_errand(party: Party, nb: dict, target: int) -> Goal | None:
    """Torches to buy before walking a dungeon (``target`` a trip, more when
    rich), or None: enough held, or no gold for them."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.planner import Goal, wants_torches

    torches = sum(m.torches for m in party.members if not m.is_disabled())
    # A torch run, once started, goes on to its target: the run used to end
    # at CLEAR_TORCHES, one visit's worth, and the party walked out for
    # more every visit (seeds 18, 93: Fires of Hell, step caps).
    if party.gold >= dk.CLEAR_RICH_GOLD:
        target = dk.CLEAR_RICH_TORCHES
    if torches >= target:
        nb.pop("torch_run", None)
    if (torches < dk.CLEAR_TORCHES or nb.get("torch_run")) and wants_torches(party, target):
        nb["torch_run"] = True
        return Goal.BUY_TORCHES
    nb.pop("torch_run", None)
    return None


def reharvest_due(party: Party, nb: dict) -> bool:
    """Poor (``dungeon_knowledge.REHARVEST_GOLD``), everyone alive, no raid
    open (the raids wait for every member's Exotics), and cleared levels at
    the party's strength to go back over."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.dungeon_raid import select_raid_tier

    if party.gold >= dk.REHARVEST_GOLD or any(m.is_disabled() for m in party.members):
        return False
    if select_raid_tier(party) is not None:
        return False
    return dk.reharvest_target(party, nb, keep=nb.get("reharvest")) is not None


def explore_due(nb: dict) -> bool:
    """Places are left to find (Dawn is found by watching, not exploring)."""
    return any(m != DAWN_MAP for m in places_unknown(nb)) and not nb.get("explored_all")


def _find(party: Party, nb: dict, map_id: int, goal: Goal) -> Goal:
    """``goal`` once ``map_id``'s gate is known, else the search for it."""
    from py_exodus.autoplay.planner import Goal

    if place_known(nb, map_id):
        return goal
    if map_id == DAWN_MAP:
        return Goal.WATCH_FOR_DAWN
    return Goal.EXPLORE


def _search(party: Party, nb: dict, goal: Goal, dungeon: int, z: int, names: tuple[str, ...]) -> Goal:
    """``goal``, a trip into ``dungeon`` for what is called ``names``: at once
    when the party has found it, else once it is fit and stocked to search
    down to level ``z`` (user 2026-12-15: "truly about discovery"; the trip
    used to know where it was). The Marks are behind secret doors, so every
    level searched is peered at with a gem."""
    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.autoplay.planner import TORCHES_DEEP_TRIP, TORCHES_KINGS_RAID, Goal, needs_heal

    if dk.door_resting(party, nb, dungeon):
        return curiosity(party, nb)
    if dk.fixtures_found(nb, dungeon, names):
        return goal
    # What ends a search inside (_disc_clear) must not start one outside.
    living = [m for m in party.members if not m.is_disabled()]
    if len(living) < len(party.members) or needs_heal(party, 50):
        return Goal.GRIND_AND_LEVEL
    if any(m.food < dk.CLEAR_FOOD for m in living):
        return Goal.BUY_FOOD if party.gold >= 30 else Goal.GRIND_AND_LEVEL
    if getattr(party, "moves", 0) < nb.get("search_rest", {}).get(str(dungeon), 0):
        return curiosity(party, nb)  # it found nothing there just now
    light = _light_errand(party, nb, TORCHES_KINGS_RAID if z < 7 else TORCHES_DEEP_TRIP)
    if light is not None:
        return light
    if _no_light(party):
        return Goal.GRIND_AND_LEVEL
    nb["gem_goal"] = [dungeon, z, True]
    if gems_short(party, nb) <= 0:
        return goal
    return Goal.BUY_GEMS if party.gold >= GEM_PRICE + 100 else Goal.GRIND_AND_LEVEL


def sail_allowed(party: Party, nb: dict | None) -> bool:
    """Ambrosia is known to lie past the whirlpool, with shrines to search."""
    if nb is None:
        return True
    return has(nb, "ambrosia", "whirlpool", "shrines", "search")


#: Goals that never wait on a clue: survival, gear, and the trip's stock.
def _free_goals():
    from py_exodus.autoplay.planner import Goal

    return frozenset({
        Goal.SETUP_PARTY, Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON,
        Goal.OUTFIT, Goal.BUY_TORCHES, Goal.BUY_KEYS, Goal.DONE,
        Goal.EXIT_AMBROSIA, Goal.AMBROSIA_CARDS_SHRINES,
    })


def gate(party: Party, goal: Goal, map_id: int) -> Goal:
    """The walkthrough's ``goal`` as discovery mode may pursue it: the goal
    itself when what it needs is known, else the errand that finds it out,
    else curiosity."""
    from py_exodus.autoplay.planner import (
        MARK_DUNGEON,
        MARK_LEVEL,
        Goal,
        every_living_has_mark,
        mark_reachable,
        next_mark_dungeon,
    )

    nb = notebook(party)
    if nb is None or goal in _free_goals():
        return goal
    in_dungeon = map_id in (14, 15, 16, 17, 18, 19, 20)
    if in_dungeon and (
        (goal == Goal.GET_MARK_KINGS and map_id != 15)
        or (goal == Goal.GET_REMAINING_MARKS and map_id not in (next_mark_dungeon(party), None))
        or (goal == Goal.CONQUER_EXODUS and map_id != TIME_DUNGEON)
    ):
        # An errand for elsewhere: in here the party clears, as it came to do
        # (seed 12: it sought the Lord of Time in the Dungeon of Doom, left,
        # and went back in to clear it).
        goal = Goal.GRIND_AND_LEVEL

    if goal == Goal.GRIND_AND_LEVEL:
        if in_dungeon:
            from py_exodus.autoplay import dungeon_knowledge as dk

            # Inside a dungeon with levels left at this strength: clear it
            # (dungeon_knowledge); else the walkthrough's way out.
            if dk.clear_target(party, nb, here=map_id) is not None:
                return Goal.CLEAR_DUNGEON
            if nb.get("reharvest") == map_id and dk.reharvest_depth(party, nb, map_id) >= 0:
                return Goal.CLEAR_DUNGEON  # back over cleared levels
            return goal
        if map_id == 13:
            return goal
        return curiosity(party, nb)

    if goal == Goal.GET_MARK_KINGS:
        if not has(nb, "mark_kings"):
            # Lord British names the mark only to a member ready to rise.
            if any(
                not m.is_disabled() and m.lord_british_refusal() == "mark"
                for m in party.members
            ):
                return Goal.ASK_LORD_BRITISH
            return curiosity(party, nb)
        if in_dungeon:
            return goal
        if not place_known(nb, 15):
            return _find(party, nb, 15, goal)
        if not mark_reachable(party, 0):
            return curiosity(party, nb)  # too hurt for the rod: heal first
        return _search(party, nb, goal, 15, MARK_LEVEL[0], ("MARK_KINGS",))

    if goal == Goal.DIG_EXOTICS:
        if has(nb, "exotics", "dig", "dig_isles"):
            return goal
        if (
            has(nb, "dig") and nb["dawn_fights"] < 2 and _second_level(party) >= DAWN_FIGHT_LEVEL
            and dawn_gold_ok(party, nb)
        ):
            return _find(party, nb, DAWN_MAP, Goal.DAWN_WIZARDS)  # the corner wizard: dig where?
        if has(nb, "dawn") and str(DAWN_MAP) not in nb["canvassed"] and _second_level(party) >= DAWN_LEVEL:
            return _find(party, nb, DAWN_MAP, Goal.DAWN_WIZARDS)
        return curiosity(party, nb)

    if goal == Goal.SAIL_WHIRLPOOL:
        if not sail_allowed(party, nb):
            return curiosity(party, nb)
        if not nb["ambrosia_peered"] and gems_held(party) < 1:
            nb["gem_goal"] = None
            return Goal.BUY_GEMS if party.gold >= GEM_PRICE + 100 else Goal.GRIND_AND_LEVEL
        return goal

    if goal == Goal.GET_REMAINING_MARKS:
        dungeon = next_mark_dungeon(party)
        if not has(nb, "marks_dungeons"):
            return curiosity(party, nb)
        if dungeon == 17 and not has(nb, "fire_dungeon"):
            return curiosity(party, nb)
        if dungeon == 19 and not (has(nb, "mark_snake") or has(nb, "mark_names")):
            return curiosity(party, nb)
        if in_dungeon or dungeon is None:
            return goal
        if not place_known(nb, dungeon):
            return _find(party, nb, dungeon, goal)
        # The marks this dungeon gives, not any mark: one the party could
        # have elsewhere sent it in and out of here (seed 35640, 2026-12-15).
        if not any(mark_reachable(party, i) for i, d in MARK_DUNGEON.items() if d == dungeon and i != 0):
            return curiosity(party, nb)  # too hurt for the rod: heal first
        wanted = tuple(
            MARK_NAMES[i] for i, d in MARK_DUNGEON.items()
            if d == dungeon and i != 0 and not every_living_has_mark(party, i)
        )
        return _search(party, nb, goal, dungeon, 7, wanted)

    if goal == Goal.CONQUER_EXODUS:
        if map_id == 2:
            return goal  # inside: see it through
        if not has(nb, "card_order"):
            if has(nb, "time_lord"):
                if in_dungeon:
                    return Goal.SEEK_TIME_LORD
                if not place_known(nb, TIME_DUNGEON):
                    return _find(party, nb, TIME_DUNGEON, Goal.SEEK_TIME_LORD)
                return _search(party, nb, Goal.SEEK_TIME_LORD, TIME_DUNGEON, TIME_LORD_LEVEL, ("TIME_LORD",))
            return curiosity(party, nb)
        if not has(nb, "evocare"):
            if has(nb, "pray") or has(nb, "circle"):
                return _find(party, nb, YEW_MAP, Goal.PRAY_YEW)
            return curiosity(party, nb)
        if not has(nb, "snake", "invoke", "insert"):
            return curiosity(party, nb)
        if not all_lines_bought(nb):
            # The rule that makes the mode buy every line (decision 3).
            if pub_due(party, nb, keep=0):
                return Goal.BUY_CLUES
            if oracle_due(party, nb, keep=ORACLE_ERRAND_KEEP):
                return Goal.BUY_CLUES if oracle_reachable(party, nb) else Goal.BUY_KEYS
            return curiosity(party, nb)
        return _find(party, nb, 2, goal)

    return goal


def open_questions(nb: dict) -> list[str]:
    """What the notebook wants and does not hold, for the trace and tests."""
    out = []
    if has(nb, "dig") and not has(nb, "dig_isles"):
        out.append("dig where?")
    if has(nb, "time_lord") and not has(nb, "card_order"):
        out.append("what order?")
    if has(nb, "pray") and not has(nb, "evocare"):
        out.append("what invocation?")
    if has(nb, "snake") and not has(nb, "invoke"):
        out.append("how past the snake?")
    if has(nb, "dawn") and not place_known(nb, DAWN_MAP):
        out.append("where is Dawn?")
    if has(nb, "jester") and not has(nb, "dawn_where"):
        out.append("what does the jester know?")
    return out


# --- the isles -------------------------------------------------------------

#: Islands of at most this many tiles are dug (survey 10.6: the seven
#: smallest hold 15 tiles, and both sites are on two-tile islands).
ISLE_MAX_TILES = 12


def isle_tiles(gmap, terr, portals: set[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Sosaria's small islands: land on foot not joined to any big land,
    holding no town or dungeon gate. Smallest first."""
    seen: set[tuple[int, int]] = set()
    isles: list[list[tuple[int, int]]] = []
    for start in sorted(terr.foot):
        if start in seen:
            continue
        comp = [start]
        seen.add(start)
        i = 0
        while i < len(comp) and len(comp) <= ISLE_MAX_TILES + 1:
            x, y = comp[i]
            i += 1
            for n in terr.neighbours(x, y):
                if n in terr.foot and n not in seen:
                    seen.add(n)
                    comp.append(n)
        if len(comp) > ISLE_MAX_TILES:
            # finish the flood so its tiles are not taken for new islands
            while i < len(comp):
                x, y = comp[i]
                i += 1
                for n in terr.neighbours(x, y):
                    if n in terr.foot and n not in seen:
                        seen.add(n)
                        comp.append(n)
            continue
        if any(t in portals for t in comp):
            continue
        isles.append(comp)
    isles.sort(key=lambda c: (len(c), c[0]))
    return isles
