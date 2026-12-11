"""Discovery mode: an autoplay that acts only on what it has been told.

Full Autoplay has two modes. Walkthrough (the default) knows the whole game
and goes the shortest way to the end. Discovery plays as a player who knows
only the cloth map and the Book of Lore: every quest step waits until a line
that carries it has been shown in the message window. The design, the clue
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
- the **curiosity order** for a party with nothing better to do: canvass the
  nearest town not yet canvassed, buy the next pub or oracle line, or level
  up.

The walkthrough's goals, routing and combat are reused as they are: the mode
changes what the party wants, not how it walks or fights.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from py_exodus.autoplay.planner import Goal
    from py_exodus.entities.party import Party


# --- facts -----------------------------------------------------------------

#: Fact -> the notebook's short note for it (shown as "Noted: ..." in the log).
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
    ("WEST-8, SOUTH-35, AND AWAIT DAWN", ("dawn",)),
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

#: Town map id -> (Sosaria gate, name). The cloth map's geography is given
#: (user decision 1, 2026-12-08).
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
#: Pubs (TAVERNINFO vendors) on the mainland, and the oracles: the castle's
#: is behind one locked door, Dawn's is open while Dawn is.
PUB_TOWNS = (3, 5, 6, 8, 9)
ORACLE_TOWNS = (1, 11)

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
    }


def notebook(party: Party) -> dict[str, Any] | None:
    """The party's notebook while discovery mode is on, else None."""
    if not getattr(party, "discovery_active", False):
        return None
    nb = getattr(party, "discovery", None)
    if nb is None:
        nb = party.discovery = new_notebook()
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
    return new


def talked(nb: dict, map_id: int) -> list:
    return nb["talked"].setdefault(str(map_id), [])


def peered(nb: dict, map_id: int, z: int) -> bool:
    return [map_id, z] in nb["peered"]


def gems_held(party: Party) -> int:
    return sum(m.gems for m in party.members if not m.is_disabled())


def gems_needed(nb: dict, map_id: int, max_z: int) -> int:
    """Levels 0..max_z of the dungeon not yet peered."""
    return sum(1 for z in range(max_z + 1) if not peered(nb, map_id, z))


def gems_short(party: Party, nb: dict) -> int:
    """Gems still to buy for the dungeon the notebook is stocking for."""
    goal = nb.get("gem_goal")
    if not goal:
        return 0
    return max(0, gems_needed(nb, goal[0], goal[1]) - gems_held(party))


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
    k = nb["pub"] + 1
    return k <= PUB_LINES and party.gold >= 10 * k + keep


def oracle_due(party: Party, nb: dict, keep: int = ORACLE_KEEP) -> bool:
    k = nb["oracle"] + 1
    return k <= ORACLE_LINES and party.gold >= 100 * k + keep


def castle_oracle_open(party: Party, nb: dict) -> bool:
    """The castle's oracle needs a key for its door, and stands in a room
    ringed by lava: after two visits that could not reach him, the party
    goes to Dawn's instead."""
    if nb.get("shut", {}).get(str(CASTLE_MAP), 0) >= 2:
        return False
    return any(m.keys > 0 for m in party.members if not m.is_disabled())


def oracle_reachable(party: Party, nb: dict) -> bool:
    """An oracle the party can go to: the castle's, or Dawn's (open while
    Dawn is, and waited for at its gate)."""
    return has(nb, "dawn") or castle_oracle_open(party, nb)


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
    return Goal.GRIND_AND_LEVEL


def _with_gems(party: Party, nb: dict, goal: Goal, dungeon: int, z: int) -> Goal:
    """``goal`` once every level down to ``z`` can be peered, else gems."""
    from py_exodus.autoplay.planner import Goal

    nb["gem_goal"] = [dungeon, z]
    if gems_short(party, nb) <= 0:
        return goal
    if party.gold >= GEM_PRICE + 100:
        return Goal.BUY_GEMS
    return Goal.GRIND_AND_LEVEL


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
        Goal.OUTFIT_BRITAIN, Goal.BUY_TORCHES, Goal.BUY_KEYS, Goal.DONE,
        Goal.EXIT_AMBROSIA, Goal.AMBROSIA_CARDS_SHRINES,
    })


def gate(party: Party, goal: Goal, map_id: int) -> Goal:
    """The walkthrough's ``goal`` as discovery mode may pursue it: the goal
    itself when what it needs is known, else the errand that finds it out,
    else curiosity."""
    from py_exodus.autoplay.planner import Goal, next_mark_dungeon

    nb = notebook(party)
    if nb is None or goal in _free_goals():
        return goal
    in_dungeon = map_id in (14, 15, 16, 17, 18, 19, 20)

    if goal == Goal.GRIND_AND_LEVEL:
        if in_dungeon or map_id == 13:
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
        return _with_gems(party, nb, goal, 15, 1)

    if goal == Goal.DIG_EXOTICS:
        if has(nb, "exotics", "dig", "dig_isles"):
            return goal
        if has(nb, "dig") and nb["dawn_fights"] < 2 and _second_level(party) >= DAWN_LEVEL:
            return Goal.DAWN_WIZARDS  # the wizard in the corner: dig where?
        if has(nb, "dawn") and str(DAWN_MAP) not in nb["canvassed"] and _second_level(party) >= DAWN_LEVEL:
            return Goal.DAWN_WIZARDS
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
        return _with_gems(party, nb, goal, dungeon, 7)

    if goal == Goal.CONQUER_EXODUS:
        if map_id == 2:
            return goal  # inside: see it through
        if not has(nb, "card_order"):
            if has(nb, "time_lord"):
                if in_dungeon:
                    return Goal.SEEK_TIME_LORD
                return _with_gems(party, nb, Goal.SEEK_TIME_LORD, TIME_DUNGEON, TIME_LORD_LEVEL)
            return curiosity(party, nb)
        if not has(nb, "evocare"):
            if has(nb, "pray") or has(nb, "circle"):
                return Goal.PRAY_YEW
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
        return goal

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
