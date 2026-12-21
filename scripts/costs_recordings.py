"""The outings in recorded games of the old autoplay: how long each took and
what it brought. For ``scripts/quest_costs.py``, whose docstring says what an
outing of each key is; not run on its own."""
from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import EXP_A_LEVEL, SOSARIA
from py_exodus.quest.costs import band, level_of
from py_exodus.quest.view import DUNGEONS

#: The table's level bands.
BANDS = ((1, 4), (5, 9), (10, 17), (18, 25))
LABELS = tuple(f"{lo}-{hi}" for lo, hi in BANDS)
HUNT_CAP = 300
GRIND = "GRIND_AND_LEVEL"
CASTLE, DAWN, AMBROSIA = (MAP_NAME_TO_ID[name] for name in ("EXODUS", "DAWN", "AMBROSIA"))
#: The towns and castles, by their maps: from Lord British's castle to Fawn.
TOWNS = range(MAP_NAME_TO_ID["BRITISH"], MAP_NAME_TO_ID["FAWN"] + 1)
EXPLORE, CLEAR, CANVASS = "EXPLORE", "CLEAR_DUNGEON", "CANVASS_TOWN"  # goals only discovery games have
CAPPED = ("hunt", "explore")
#: Experience is credited to the outings in which the fights were fought.
CREDITED = ("raid", "raid_short", "mark", "mark_kings", "hunt", "explore", "explore_dungeon")
#: What a short raid says it is doing, and any raid: the old autoplay's
#: words in its recordings, its own depth (the tree's top_levels was set to
#: it, but a change to the tree does not change what was recorded).
RAID_PLAN, SHORT = re.compile(r"Levels: 1 to \d+"), "Levels: 1 to 3"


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
    living = [lv for lv, st in zip(r["lv"], r["st"]) if st in "GP"]
    return level_of(living) if living else min(r["lv"])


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
        key = "raid" if "MARK" not in r["goal"] else "mark_kings" if "KINGS" in r["goal"] else "mark"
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


def band_of(level: int) -> int:
    return band(tuple(hi for _lo, hi in BANDS), level)


def read(trace_dir: Path) -> Iterator[Scan]:
    files = sorted(trace_dir.glob("trace_*.jsonl.gz"), key=lambda p: int(re.search(r"\d+", p.stem).group()))
    if not files:
        raise SystemExit(f"no trace_*.jsonl.gz in {trace_dir}")
    for path in files:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            game = scan(f)
        game.seed = int(re.search(r"\d+", path.stem).group())
        yield game
