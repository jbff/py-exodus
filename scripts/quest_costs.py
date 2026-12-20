#!/usr/bin/env python3
"""Measure Autoplay 2.0's cost table from recorded walkthrough games.

    uv run python scripts/quest_costs.py TRACE_DIR [--discovery DIR]... > assets/data/quest_costs.json
    uv run python scripts/quest_costs.py --apply assets/data/quest_costs.json > measured.json
    uv run python scripts/quest_costs.py --below assets/data/quest_costs.json > new.json

TRACE_DIR holds the walkthrough games' ``trace_<n>.jsonl.gz``; each
``--discovery DIR`` another folder of them from discovery games (weaker
parties, which die). Both are only read. A check of ``exp`` goes to stderr. What the games do not say (where
each map opens on Sosaria, which places need a ship or a moongate) is read
from the game's own data; the shop prices are not written here at all
(entities/upkeep.py reads them). The same recordings give the
same file, byte for byte. ``--below`` reads no recording: it prints the
table there is with the trips below ground as Autoplay 2.0 makes them
(``BELOW``), which the recordings do not show.

An outing is what one trip costs, the walking there left out (``travel`` has
that):

* raid, mark: from entering a dungeon to leaving it; a Mark trip is one whose
  goal at entry names a mark. raid_short is a raid that says, on the way in,
  that it is for levels 1 to 3: it counts as a raid as well;
* hunt: one unbroken stretch on Sosaria under the grinding goal in which the
  party fought, cut at 300 steps (a stretch with no fight is a walk);
* town: from entering a town to leaving it; dawn and ambrosia likewise (the
  castle is not measured: the walkthrough only steps in and out of it to heal
  before the one visit that ends the game, so its entries say nothing of that
  visit and ``castle`` is a plain estimate);
* fight: from the start of a combat to its end;
* the goals only discovery games have: ``talk`` is a town visit entered under
  CANVASS_TOWN, ``explore_dungeon`` a dungeon visit under CLEAR_DUNGEON (also a
  raid), ``explore`` a stretch on Sosaria under EXPLORE (capped at 300),
  ``dawn`` a visit to map 11; ``dig`` is a run of records whose sub says
  DIGGING. ``rest`` and ``capture`` have no clean mark in the recordings and
  stay estimates;
* a wiped party's last outing never ends: it counts, as one in which someone
  died.

``poisoned`` and ``died`` are outings in 1000. For hunt, raid and mark they
come from the discovery games, in every band, and together. Experience is
earned in fights: for each stretch between two level gains of a party, the
points the levels stand for (100 a level a member) are shared among the
fights since the last gain, and each outing gets the share of the fights
fought in it (a raid, Mark trip, hunt, explore or search; a town, Ambrosia
and the rest get 0).

The level is the second-lowest living member's, at the start.
"""
from __future__ import annotations

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # the banner would land in the JSON

import gzip
import json
import re
import statistics
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import EXP_A_LEVEL, SOSARIA, START, VIEWPORT_TILES
from py_exodus.quest.view import DUNGEONS

BANDS = ((1, 4), (5, 9), (10, 17), (18, 25))
LABELS = tuple(f"{lo}-{hi}" for lo, hi in BANDS)
MIN_SAMPLES = 10
HUNT_CAP = 300
GRIND = "GRIND_AND_LEVEL"
CASTLE, DAWN, AMBROSIA = (MAP_NAME_TO_ID[name] for name in ("EXODUS", "DAWN", "AMBROSIA"))
#: The towns and castles, by their maps: from Lord British's castle to Fawn.
TOWNS = range(MAP_NAME_TO_ID["BRITISH"], MAP_NAME_TO_ID["FAWN"] + 1)
EXPLORE, CLEAR, CANVASS = "EXPLORE", "CLEAR_DUNGEON", "CANVASS_TOWN"  # goals only discovery games have
CAPPED = ("hunt", "explore")
#: Experience is credited to the outings in which the fights were fought.
CREDITED = ("raid", "raid_short", "mark", "hunt", "explore", "explore_dungeon")
#: What only discovery games show, by their goal.
DISC_KEYS = ("talk", "explore_dungeon", "dawn", "explore")
#: Whose poisoned and died come from discovery games.
RISKY = ("hunt", "raid", "mark")
#: What a short raid says it is doing, and any raid.
RAID_PLAN, SHORT = re.compile(r"Levels: 1 to \d+"), "Levels: 1 to 3"
TRAVEL = {"sea": 100, "level": 20}

#: Plain estimates, in steps, for what the recordings do not say. Searching,
#: capturing and the rest are not outings the walkthrough makes; a spell, a
#: rest or a step is a few keys, and so is ``here``, the counter of a shop in
#: the town the party is in already. ``sell`` is priced dear on purpose (twice a
#: hunt, see ``table``): the View says that there is spare gear, not what it
#: brings.
ESTIMATES = {
    "capture": 80, "cast": 6, "dig": 150, "explore": 200,
    "rest": 40, "explore_dungeon": 300, "set_out": 400,
    "step": 1, "talk": 40, "wait": 1, "castle": 400, "dawn": 150, "here": 10,
    "ambrosia": 800, "town": 60, "hunt": 150, "raid": 400,
    "fight": 12, "cast_heal": (32, 32, 72, 120), "rest_heal": 160,
    "rest_town": 160, "rest_heal_town": 640,
}
#: The trips below ground as Autoplay 2.0 itself makes them, their one
#: home: measured on 2026-12-20 with a party at the Mark of Kings' level
#: (band 5-9), in the table the planner reads. The recordings' raids and
#: Mark trips were the old autoplay's: they went deep for a short raid's
#: chests, and raided on the way to a rod.
#: ``mark``: a visit to a dungeon under the errand of the Mark of Kings,
#: from going in to coming out, the torch, the rod and a drink at the
#: fountain on the way out in it; the median of 98 visits in 48 real games
#: (scripts/opening_figures.py --seeds 0-47 --level 6). Only up to band 5-9:
#: the bands above keep the recordings' trips to the rods of the depths.
#: ``raid_short``: a raid kept to the tree's top levels, in Perinian (the
#: dungeon nearest the start: five chests have a way within them), with the
#: dice's fights, a torch lit in the dark and every chest underfoot opened;
#: the median of 30 visits (scripts/watch_dungeon.py --raids 0-29). No real
#: game of the 48 made one.
#: ``light_torch``, ``fountain``: the errand's own keys in the same 48
#: games, for the fountain with the planner's walk there taken off; 174
#: and 145 errands. What a fountain heals stays HEALED's.
#: ``leave``: no real game left a dungeon in the dark. The median of the
#: five walks out of the dungeon day (scripts/watch_dungeon.py, trials 7,
#: 8, 9, 12 and 19: 29, 44, 20, 27 and 20 keys); too few to be more than a
#: guess.
#: The deep raid and the exploration are not here: no party of these games
#: was strong enough for the first, and walkthrough never explores.
BELOW = {
    "mark": {"steps": 87, "n": 98, "gold": 0, "food": -8, "hp": 3, "exp": 2, "poisoned": 0, "died": 0},
    "raid_short": {"steps": 174, "n": 30, "gold": 288, "food": -20, "hp": -45, "exp": 6, "poisoned": 0, "died": 0},
    "light_torch": {"steps": 2, "n": 174},
    "fountain": {"steps": 54, "n": 145},
    "leave": {"steps": 27, "n": 5},
}
BELOW_BAND = LABELS.index("5-9")  # the band they were measured in
BELOW_UP_TO = {"mark": BELOW_BAND}  # the last band a row is put in; the others: every band
ESTIMATES |= {key: row["steps"] for key, row in BELOW.items()}
#: A chest in sight: the walk to it, at most half the screen across, and the
#: spell or the G.
_CHEST_WALK = VIEWPORT_TILES // 2
ESTIMATES |= {"open_cast": ESTIMATES["cast"] + _CHEST_WALK, "open_hand": ESTIMATES["step"] + _CHEST_WALK}
#: What one outing heals, in hundredths of a member's HP, added up over the
#: members, by band: worked out from the game's rules, not measured. The
#: healer's magic is taken as 25, 25, 60 and 99, HP as 300, 750, 1400, 2200.
#: cast_heal: SANCTU (10 magic, 11-30 HP) or SANCTU MANI (50, 21-100) until the
#: magic is out; its steps are the spells and the turns, one a point, that
#: bring the magic back. rest_heal: a SANCTU every ten turns, as the magic
#: comes. A healer's 200 gold heals one member, a fountain all four. A rest
#: in a town (rest_town, rest_heal_town) does what one outside does in four
#: times the turns: off Sosaria the game ages the party only every 4th turn.
HEALED = {
    "cast_heal": (14, 5, 6, 6), "rest_heal": (130, 52, 28, 18), "town": (100,) * 4, "fountain": (400,) * 4,
    "rest_heal_town": (130, 52, 28, 18),
}
#: The hunt's outing at levels 1-4, its one home, in the table the planner
#: reads and in the record (``--apply``) alike: the steps
#: from a hunt's start to its first fight, the walk there taken off, the
#: median of those that ended in one (2,173 of 2,232 hunts), measured in
#: Autoplay 2.0's own games (scripts/opening_figures.py, its ``done``, seeds
#: 0-31 at 471209c). The hunt has no patience of its own (list B, 2026-12-19):
#: its budget, a few times this, ends one where nothing comes. The band's
#: gold a step stays as the recordings give it. A median, where the other
#: rows of band 1-4 are medians of all outings (the recordings) or means
#: (OPENING).
HUNT_FIRST_FIGHT = {"steps": 48, "n": 2173}

#: A record, not applied (the user, 2026-12-18): the planner stays on the
#: guessed table until it has the pieces these figures need (food against a
#: plan's length, getting well when poor and hurt, the risk of death,
#: outfitting). ``--apply`` prints the table with them in.
#: Measured in Autoplay 2.0's own games (scripts/opening_figures.py, seeds
#: 0-99 at 0a4caed), at levels 1-4 only, over what the recordings or the
#: guesses gave: every outing, one an emergency broke into with what
#: happened while it was its own order; its keys with the walk there taken
#: off; means, leaving out what is paid at a counter and bought there (the
#: price and the need met are counted apart); gold and experience only
#: where CREDITED (a fight on the way to a town, or in a rest, is not the
#: town's or the rest's); ``poisoned`` and ``died`` outings in 1000; ``healed``
#: where it is given (the rest keep the rule in HEALED). ``hurt`` (someone
#: fell to a quarter of the HP or less) and ``died`` go to the game on
#: paper too, for every key here. ``rate``: the hunt's gold a thousand
#: steps, all its gold over all its steps; it is the band's
#: ``gold_per_1000_steps``. Fewer than MIN_SAMPLES outings and the guess
#: stays. A rest to heal is cut at its budget (four outings), so its outing
#: is not measured: it stays 160 turns, and what a measured rest did (579
#: turns: 17 hundredths healed, 50 rations eaten, 7 poisoned and 27 died
#: in 1000) is scaled to it.
#: A sale brought a mean 84 gold, but it stays at none: the View says that
#: there is spare gear, not what it brings (see ESTIMATES). The hunt's row
#: has no steps here: its one home is HUNT_FIRST_FIGHT (a median of the
#: hunts that found a fight, where these rows are means of all outings).
PAPER_OPENING = ("hunt", "town", "rest", "rest_heal", "cast_heal", "sell")
OPENING = {
    "hunt": {"n": 4808, "gold": 33, "food": -23, "hp": -24, "exp": 4, "poisoned": 38, "died": 27,
             "hurt": 95, "rate": 495},
    "town": {"n": 1764, "steps": 70, "gold": 0, "food": -9, "hp": -21, "exp": 0, "poisoned": 20, "died": 47,
             "hurt": 79},
    "rest": {"n": 60, "steps": 13, "gold": 0, "food": -2, "hp": -7, "exp": 0, "poisoned": 0, "died": 17, "hurt": 0},
    "rest_heal": {"n": 150, "steps": 160, "gold": 0, "food": -14, "hp": 10, "exp": 0, "poisoned": 2, "died": 7,
                  "hurt": 0, "healed": 5},
    "cast_heal": {"n": 629, "steps": 7, "gold": 0, "food": 0, "hp": 33, "exp": 0, "poisoned": 2, "died": 6, "hurt": 0,
                  "healed": 15},
    "sell": {"n": 49, "steps": 58, "gold": 0, "food": -4, "hp": -76, "exp": 0, "poisoned": 0, "died": 286, "hurt": 0},
}
#: For the game on paper (py_exodus/quest/sim.py) only. ``hurt`` and ``died``
#: are by band, per 1000 outings of a ``risky`` key; the rest per 1000 tries.
PAPER = {
    "note": "Guesses for the game on paper (py_exodus/quest/sim.py); the planner never reads them. All are "
    "in 1000. hurt and died, by band: risky outings in which one member is left with a quarter of the HP or "
    "much less, or dies; died is the least, where the outcome above says less. In 60 recorded walkthrough games "
    "(2026-12-09) someone fell below a quarter in 0 to 31 outings in 1000, and died in 0 to 2. road: the same "
    "for 100 steps of walking (recorded: 0 to 2, and 0 to 0.5). weakened: times as likely with someone dead. follows: each of the others "
    "dies with the first. fails: tries that come to nothing (talk: one person not reached; explore: that part of "
    "Sosaria not looked over). castle: the "
    "last visit, besides its fails, which drive the party back.",
    "risky": ["ambrosia", "castle", "dawn", "explore", "hunt", "mark", "raid", "raid_short", "explore_dungeon"],
    "hurt": [10, 10, 30, 30],
    "died": [4, 3, 2, 2],
    "road_hurt": 5,
    "road_died": 0.5,
    "weakened": 3,
    "follows": 250,
    "fails": {
        "ambrosia": 100, "capture": 500, "castle": 250, "dawn": 250, "dawn_found": 900, "dig": 100,
        "explore": 400, "mark": 100, "raid": 100, "set_out": 150, "talk": 300,
    },
    "castle": {"hurt": 500, "died": 200, "wiped": 50},
}
KEYS = tuple(sorted({*ESTIMATES, "sell"}))
OUTCOME_FIELDS = ("gold", "food", "hp", "exp", "poisoned", "died")


@dataclass
class Outing:
    key: str
    level: int
    steps: int
    gold: int
    food: int
    hp: int
    exp: float | None  # None: a fight after the party's last gain, not measured
    poisoned: int
    died: int
    uid: int = 0  # outings that are one visit share it; so does a fight with none other


@dataclass
class Scan:
    outings: list[Outing]
    #: (band of the level before, points a member gained) for each level gain
    gains: list[tuple[int, float]]
    #: points of gains with no fight since the last gain, so nobody's
    lost: float = 0.0
    wiped: bool = False
    seed: int | None = None  # the file's number, set by ``read``


def _level(r: dict) -> int:
    living = sorted(lv for lv, st in zip(r["lv"], r["st"]) if st in "GP")
    return living[min(1, len(living) - 1)] if living else min(r["lv"])


def _newly(start: dict, r: dict, bad: str) -> bool:
    return any(a not in bad and b in bad for a, b in zip(start["st"], r["st"]))


@dataclass
class _Open:
    key: str
    ident: tuple
    start: dict
    uid: int
    also: str | None = None  # the same visit, counted under a second key
    poisoned: bool = False
    died: bool = False
    fights: int = 0
    plan: str | None = None  # a raid's, as first said

    def watch(self, r: dict) -> None:
        said = RAID_PLAN.search(r.get("sub", "")) if self.key == "raid" else None
        self.plan = self.plan or (said and said[0])
        self.poisoned = self.poisoned or _newly(self.start, r, "P")
        self.died = self.died or _newly(self.start, r, "DA")

    def close(self, end: dict) -> list[Outing]:
        self.watch(end)
        s = self.start
        return [
            Outing(
                key, _level(s), end["step"] - s["step"], end["gold"] - s["gold"],
                sum(end["food"]) - sum(s["food"]), sum(end["hp"]) - sum(s["hp"]), 0.0,
                int(self.poisoned), int(self.died), self.uid,
            )
            for key in (self.key, self.also, "raid_short" if self.plan == SHORT else None)
            if key
        ]


def _where(r: dict) -> tuple[str, tuple, str | None] | None:
    """(key, identity of the place, a second key) the record is an outing
    in, if any."""
    m = r["map"]
    if m == SOSARIA:
        if r["goal"] == GRIND:
            return "hunt", ("sosaria", GRIND), None
        return ("explore", ("sosaria", EXPLORE), None) if r["goal"] == EXPLORE else None
    if m in DUNGEONS:
        key = "mark" if "MARK" in r["goal"] else "raid"
        return key, ("map", m), "explore_dungeon" if r["goal"] == CLEAR else None
    if m == DAWN:
        return "dawn", ("map", m), None
    if m == AMBROSIA:
        return "ambrosia", ("map", m), None
    if m in TOWNS and m != CASTLE:
        return "town", ("map", m), "talk" if r["goal"] == CANVASS else None
    return None


def scan(lines: Iterable[str]) -> Scan:
    """The outings of one game, from its trace lines, and its level gains."""
    out: list[Outing] = []
    gains: list[tuple[int, float]] = []
    lost = 0.0
    uids = iter(range(1, 1 << 60))
    cur: _Open | None = None
    digging: _Open | None = None
    capped: tuple | None = None  # the stretch whose 300 steps are spent
    last: dict | None = None
    fight: tuple[int, dict, int] | None = None
    pending: list[tuple[int, ...]] = []  # per fight since the last gain: whose it is
    credit: dict[int, float] = {}
    spent: list[Outing] = []  # the hunt whose 300 steps are spent, while its stretch goes on
    last_st: str | None = None  # the latest word on who lives, from any record
    ended: dict | None = None

    def done(old: _Open, end: dict) -> list[Outing]:
        """Close an outing; a hunt that never fought was a walk."""
        closed = old.close(end) if old.key != "hunt" or old.fights else []
        out.extend(closed)
        return closed

    for line in lines:
        if line[:8] == '{"t":"s"':
            r = json.loads(line)
            if last is not None and sum(r["lv"]) > sum(last["lv"]):
                points = (sum(r["lv"]) - sum(last["lv"])) * EXP_A_LEVEL / len(r["lv"])
                gains.append((band_of(_level(last)), points))
                for owners in pending:
                    for uid in owners:
                        credit[uid] = credit.get(uid, 0.0) + points / len(pending)
                if not pending:
                    lost += points
                pending = []
            place = _where(r)
            ident = place[1] if place else None
            if cur and (ident != cur.ident or (cur.key in CAPPED and r["step"] - cur.start["step"] >= HUNT_CAP)):
                old, cur = cur, None
                spent = done(old, r)
                if ident == old.ident:
                    capped = ident
            if ident != capped:
                capped, spent = None, []
            if cur is None and place and ident != capped:
                cur = _Open(place[0], ident, r, next(uids), place[2])
                cur.watch(r)
            elif cur:
                cur.watch(r)
            if r.get("sub", "").startswith("DIGGING"):
                digging = digging or _Open("dig", ("dig",), r, next(uids))
            elif digging:
                out.extend(digging.close(r))
                digging = None
            last = r
            last_st = r["st"]
        elif line[:15] == '{"t":"combat_st' and last is not None:
            c = json.loads(line)
            step, last_st = c["step"], c.get("st", last_st)
            fight = (step, last, next(uids))
            owners = (fight[2],)
            if cur:
                cur.fights += 1
                if cur.key in CREDITED:
                    owners += (cur.uid,)
            pending.append(owners)
        elif line[:15] == '{"t":"combat_en' and fight is not None:
            r = json.loads(line)
            last_st = r.get("st", last_st)
            step, before, uid = fight
            fight = None
            fought = _Open("fight", ("fight",), before, uid)
            fought.watch(r)
            (o,) = fought.close(r)
            o.steps = r["step"] - step
            out.append(o)
        elif line[:8] == '{"t":"en':
            ended = json.loads(line)
            last_st = ended.get("st", last_st)
    wiped = last is not None and _wiped(ended, last_st)
    if wiped:
        # the recordings of a wiped game stop inside the last fight: the end
        # record, or the last fight's, is what shows it
        dead = {**last, "st": last_st}
        if cur:
            done(cur, dead)  # the outing never ended
        for o in spent:
            o.died = 1  # a hunt past its cap: the wipe is still its own
    unmeasured = {uid for owners in pending for uid in owners}
    for o in out:
        if o.key in CREDITED or o.key == "fight":
            o.exp = None if o.uid in unmeasured else credit.get(o.uid, 0.0)
    return Scan(out, gains, lost, wiped)


def _wiped(end: dict | None, st: str | None) -> bool:
    """A game that ends in a win, or stops at a cap, is not a wipe."""
    if end is not None and "outcome" in end:
        return str(end["outcome"]).startswith("WIPED")
    return st is not None and not any(c in "GP" for c in st)


def outings(lines: Iterable[str]) -> list[Outing]:
    return scan(lines).outings


def _median(values: list[int]) -> int:
    return round(statistics.median(values))


def _mean_exp(os: list[Outing]) -> int:
    """A member's mean points an outing, over those whose fights are all
    measured."""
    known = [o.exp for o in os if o.exp is not None]
    return round(sum(known) / len(known)) if known else 0


def _per_thousand(count: int, n: int) -> int:
    return round(1000 * count / n)


def _row(os: list[Outing]) -> dict:
    n = len(os)
    return {
        "steps": _median([o.steps for o in os]),
        "outcome": {
            "gold": _median([o.gold for o in os]),
            "food": _median([o.food for o in os]),
            "hp": _median([o.hp for o in os]),
            "exp": _mean_exp(os),
            "poisoned": _per_thousand(sum(o.poisoned for o in os), n),
            "died": _per_thousand(sum(o.died for o in os), n),
        },
        "n": n,
    }


def band_of(level: int) -> int:
    return next((i for i, (lo, hi) in enumerate(BANDS) if level <= hi), len(BANDS) - 1)


def _measure(all_outings: Iterable[Outing]) -> dict[tuple[str, int], dict]:
    by: dict[tuple[str, int], list[Outing]] = {}
    for o in all_outings:
        by.setdefault((o.key, band_of(o.level)), []).append(o)
    return {k: _row(v) for k, v in by.items()}


def _nearest(good: Iterable[int], b: int) -> int:
    """The band in ``good`` nearest ``b``, the lower on a tie."""
    return min(good, key=lambda g: (abs(g - b), g))


def table(walk: Iterable[Outing], disc: Iterable[Outing] = ()) -> dict:
    """``do``, ``outcome``, ``risk`` and ``gold_per_1000_steps`` from the
    walkthrough's outings and (optional) discovery games'."""
    mw, md = _measure(walk), _measure(disc)

    def n_of(m: dict, key: str, b: int) -> int:
        return m.get((key, b), {"n": 0})["n"]

    do: dict[str, dict] = {}
    outcome: dict[str, dict] = {}
    risk: dict[str, dict] = {}
    rows: dict[tuple[str, int], dict] = {}
    for key in KEYS:
        # steps, gold, food, hp, exp: the walkthrough's, but discovery's for the
        # keys only it shows, and wherever the walkthrough has too few
        order = [(True, md)] if key in DISC_KEYS else [(False, mw), (True, md)]
        # discovery games stand in for the walkthrough in the lowest band only
        usable = {(flag, b): m[(key, b)] for flag, m in order for b in range(len(BANDS))
                  if n_of(m, key, b) >= MIN_SAMPLES and (b == 0 or key in DISC_KEYS or not flag)}
        for b in range(len(BANDS)):
            n = max(n_of(m, key, b) for flag, m in order if b == 0 or key in DISC_KEYS or not flag)
            band = b
            if not any((flag, b) in usable for flag, _m in order) and usable:
                band = _nearest({k[1] for k in usable}, b)  # the lower band on a tie
            pick = next(((flag, band) for flag, _m in order if (flag, band) in usable), None)
            if pick:
                src, from_disc = usable[pick], pick[0]
                n = src["n"] if band == b else n
            elif key == "sell":
                hunt = rows[("hunt", b)]
                src = {"steps": 2 * hunt["steps"], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
                from_disc = False
            else:
                steps = ESTIMATES[key]
                src = {"steps": steps if isinstance(steps, int) else steps[b], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
                from_disc = False
            entry: dict = {"steps": src["steps"], "n": n}
            if n < MIN_SAMPLES:
                entry["guess"] = True
            if from_disc:
                entry["from"] = "discovery"
            do.setdefault(key, {})[LABELS[b]] = entry
            outcome.setdefault(key, {})[LABELS[b]] = {**src["outcome"], "healed": HEALED.get(key, (0,) * 4)[b]}
            rows[(key, b)] = src
    for key in RISKY:  # poisoned and died: discovery's, in every band, as a pair
        good = [b for b in range(len(BANDS)) if n_of(md, key, b) >= MIN_SAMPLES]
        for b in range(len(BANDS)):
            n = n_of(md, key, b)
            if good:
                src = md[(key, _nearest(good, b))]["outcome"]
                outcome[key][LABELS[b]]["poisoned"] = src["poisoned"]
                outcome[key][LABELS[b]]["died"] = src["died"]
            risk.setdefault(key, {})[LABELS[b]] = {"n": n, **({"guess": True} if n < MIN_SAMPLES else {})}
    return {"do": do, "outcome": outcome, "risk": risk, "gold_per_1000_steps": _gold_rates(do, outcome)}


def below(data: dict) -> dict:
    """The table with BELOW's rows in: measured in band 5-9, and a guess
    from there in the others, where the walk is the same."""
    for key, row in BELOW.items():
        for b, label in enumerate(LABELS[: BELOW_UP_TO.get(key, len(LABELS)) + 1]):
            n = row["n"] if b == BELOW_BAND else 0
            guess = {"guess": True} if n < MIN_SAMPLES else {}
            data["do"][key][label] = {"steps": row["steps"], "n": n, "from": "ap2", **guess}
            own = {f: row[f] for f in OUTCOME_FIELDS if f in row}
            data["outcome"][key][label] = {**data["outcome"][key][label], **own}
    return data


def opening(data: dict) -> dict:
    """The table with the measured rows of OPENING in band 1-4, and the gold
    a step earns there as measured: all the hunts' gold over all their steps.
    A record only: the file the planner reads does not have them."""
    label = LABELS[0]
    data["note"] = NOTE + OPENING_NOTE
    data["paper"] = {**data["paper"], "opening": {
        "note": "Measured in the real game at levels 1-4 (OPENING in scripts/quest_costs.py): an outing of these "
        "keys in that band is risky with these hurt and died, in 1000, the road there included.",
        **{k: {"hurt": OPENING[k]["hurt"], "died": OPENING[k]["died"]} for k in PAPER_OPENING},
    }}
    for key, row in OPENING.items():
        if row["n"] < MIN_SAMPLES:
            continue
        if "steps" in row:  # the hunt's have one home: HUNT_FIRST_FIGHT
            data["do"][key][label] = {"steps": row["steps"], "n": row["n"], "from": "opening"}
        fields = (*OUTCOME_FIELDS, *(("healed",) if "healed" in row else ()))
        data["outcome"][key][label] = {**data["outcome"][key][label], **{f: row[f] for f in fields}}
    data["gold_per_1000_steps"] = {**_gold_rates(data["do"], data["outcome"]), label: OPENING["hunt"]["rate"]}
    return data


def _gold_rates(do: dict, outcome: dict) -> dict:
    """The best gold a step earns in each band, from measured raids and hunts
    only; a band with none takes the nearest band's."""
    rates: dict[int, int] = {}
    for b, label in enumerate(LABELS):
        found = [
            1000 * outcome[k][label]["gold"] // do[k][label]["steps"]
            for k in ("hunt", "raid")
            if not do[k][label].get("guess") and outcome[k][label]["gold"] > 0
        ]
        if found:
            rates[b] = max(found)
    if not rates:
        raise SystemExit("no hunt or raid in the recordings earned any gold")
    return {label: rates[_nearest(rates, b)] for b, label in enumerate(LABELS)}


def gates() -> dict[str, dict]:
    """Where each map opens on Sosaria, and whether the way there is by sea
    (no walk on foot from where a new party starts: a ship or a moongate)."""
    from py_exodus.assets import AssetManager
    from py_exodus.constants import Transport
    from py_exodus.quest import fill
    from py_exodus.screens.overworld import can_move_to
    from py_exodus.world.loader import load_map

    assets = AssetManager()
    assets.load_definitions()
    sosaria = load_map(0, assets)
    sosaria.npcs = []
    w, h = sosaria.width, sosaria.height
    dry = {START}
    queue = deque([START])
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
            n = ((x + dx) % w, (y + dy) % h)
            if n not in dry and can_move_to(sosaria, *n, transport=Transport.FOOT):
                dry.add(n)
                queue.append(n)

    def by_sea(x: int, y: int) -> bool:
        around = ((0, 0), (0, -1), (0, 1), (1, 0), (-1, 0))
        return not any(((x + dx) % w, (y + dy) % h) in dry for dx, dy in around)

    out = {
        p.dest_map_id: (p.x, p.y, by_sea(p.x, p.y))
        for p in sosaria.portals
        if p.dest_map_id in TOWNS or p.dest_map_id in DUNGEONS
    }
    whirl = fill.everything().spots("whirlpool")[0]
    out[AMBROSIA] = (whirl.x, whirl.y, True)
    return {str(m): {"x": x, "y": y, "sea": sea} for m, (x, y, sea) in sorted(out.items())}


def read(trace_dir: Path) -> Iterator[Scan]:
    files = sorted(trace_dir.glob("trace_*.jsonl.gz"), key=lambda p: int(re.search(r"\d+", p.stem).group()))
    if not files:
        raise SystemExit(f"no trace_*.jsonl.gz in {trace_dir}")
    for path in files:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            game = scan(f)
        game.seed = int(re.search(r"\d+", path.stem).group())
        yield game


NOTE = (
    "Autoplay 2.0's cost table (py_exodus/quest/costs.py), written by "
    "scripts/quest_costs.py from the 2026-12-15 walkthrough set (100 games) "
    "and two sets of discovery games (200). Costs are steps. do: the median "
    "steps of one outing by level band (the second-lowest living member's), n "
    "the outings measured; a band with fewer than 10 takes the nearest band's "
    "figure, or a plain estimate where the recordings say nothing, and is "
    "marked guess; from: discovery marks a figure measured in discovery games "
    "(for the keys only they show, and in band 1-4 where the walkthrough has under 10). "
    "raid_short: the raids that set out for levels 1 to 3 only, which count as raids too; "
    "outcome: the median change in gold, food (all four members) and hp per "
    "outing; exp a member's mean points per outing, 100 a level, the levels "
    "of each stretch between two gains shared among the fights in it and "
    "credited to the outing each was fought in (raid, mark, hunt, explore, "
    "explore_dungeon, and the fight itself; towns and the rest get 0); "
    "healed what one brings to a party that is there to be healed, in "
    "hundredths of a member's HP summed over the members, worked out from the "
    "game's rules (HEALED in the script); "
    "poisoned and died are outings in 1000 in which someone was newly "
    "poisoned or died, for hunt, raid and mark taken from discovery games "
    "(risk: how many outings that is, by band). gold_per_1000_steps: the best "
    "a raid or hunt earned in the band. gates: where a map opens on Sosaria; sea: no walk "
    "there from the start, so a ship or a moongate. travel: the steps added "
    "for a place by sea and for each dungeon level. from: ap2 marks the hunt "
    "at levels 1-4, the steps to its first fight in Autoplay 2.0's own games "
    "(HUNT_FIRST_FIGHT in the script), and the trips below ground as Autoplay "
    "2.0 makes them (BELOW in the script: the Mark of Kings, the short raid, "
    "lighting a torch, a fountain, leaving), measured in band 5-9 and a guess "
    "from there in the others."
)
OPENING_NOTE = (
    " from: opening marks a row measured in Autoplay 2.0's own games at "
    "levels 1-4 (OPENING in the script)."
)


def _dump(obj, depth: int = 0) -> str:
    """JSON, one line to a row: the rows are the bottom two levels."""
    if not isinstance(obj, dict) or all(not isinstance(v, dict) for v in obj.values()) and depth >= 1:
        return json.dumps(obj, sort_keys=True)
    pad = " " * (depth + 1)
    body = ",\n".join(f"{pad}{json.dumps(k)}: {_dump(v, depth + 1)}" for k, v in obj.items())
    return "{\n" + body + "\n" + " " * depth + "}"


def build(walk_dir: Path, disc_dirs: list[Path]) -> tuple[dict, str]:
    """The file's data, and the check of ``exp`` against the levels gained."""
    walk = list(read(walk_dir))
    discs = [(d, list(read(d))) for d in disc_dirs]
    disc = [g for _d, games in discs for g in games]
    data = {
        "note": NOTE,
        "bands": list(LABELS),
        **table((o for g in walk for o in g.outings), (o for g in disc for o in g.outings)),
        "gates": gates(),
        "travel": TRAVEL,
        "paper": PAPER,
    }
    data["do"]["hunt"][LABELS[0]] = {**HUNT_FIRST_FIGHT, "from": "ap2"}  # after the gold rates
    return below(data), "".join(exp_check(games, d.name) for d, games in [(walk_dir, walk), *discs])


def exp_check(games: list[Scan], name: str) -> str:
    """Per band, the points a member gained in the games against what the
    outings' exp (the mean in the file times how many) comes to."""
    gained = [0.0] * len(BANDS)
    credited = [0.0] * len(BANDS)
    lost = 0.0
    for g in games:
        lost += g.lost
        for b, points in g.gains:
            gained[b] += points
        for o in g.outings:
            if o.key in ("raid", "mark", "hunt"):
                credited[band_of(o.level)] += o.exp or 0.0
    lines = [f"{name}: exp check, games (points a member gained / credited to raids, marks, hunts):"]
    for b, label in enumerate(LABELS):
        lines.append(f"  {label}: gained {gained[b]:.0f}, credited {credited[b]:.0f}")
    lines.append(f"  gains with no fight before them: {lost:.0f}; in all: gained {sum(gained):.0f}, credited {sum(credited):.0f}")
    wipes = [g.seed for g in games if g.wiped]
    lines.append(f"  wiped games: {len(wipes)} of {len(games)}, seeds {wipes}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> None:
    args = argv[1:]
    if args[:1] == ["--below"]:  # the table there is, with BELOW's rows in: no recording is read
        data = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        data["note"] = NOTE
        sys.stdout.write(_dump(below(data)) + "\n")
        return
    if args[:1] == ["--apply"]:  # the record: OPENING over the table there is
        data = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        data["note"], data["paper"] = NOTE, PAPER
        sys.stdout.write(_dump(opening(data)) + "\n")
        return
    disc: list[Path] = []
    while "--discovery" in args:
        i = args.index("--discovery")
        disc.append(Path(args[i + 1]))
        del args[i : i + 2]
    if len(args) != 1:
        raise SystemExit(__doc__)
    data, check = build(Path(args[0]), disc)
    sys.stderr.write(check)
    sys.stdout.write(_dump(data) + "\n")


if __name__ == "__main__":
    main(sys.argv)
