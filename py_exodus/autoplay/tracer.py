"""Game tracer: one gzipped JSONL per game, the player's keys and autoplay's,
for post-mortem analysis.

Used by the live game (``--trace``, Settings: Record Game Trace) and by the headless batch runner
(``python -m py_exodus.autoplay.batch``), so both produce the same schema and
``scripts/autoplay_atlas.py`` reads either.

Row types (``"t"`` field):

* ``start``         seed, wall-clock stamp
* ``resumed``       a game picked up mid-way (Journey Onward, or tracing
                    turned on during play): game turn, map, x, y, the whole
                    party record and the monsters on the map, so the trace
                    reads on its own
* ``s``             state row, written whenever position / transport / screen /
                    goal changes: step, game turn (``moves``), map, x, y, goal,
                    key, autoplay's subgoal (``sub``), party snapshot, nearby
                    creatures
                    Step rows carry ``src``: ``"A"`` for a key autoplay
                    pressed, ``"M"`` for one the player pressed. Every
                    manual key gets its own ``s`` row (``ch``: the
                    character typed), standing still or not
* ``r``             standing still: key, why, the repeat count ``n`` and the
                    game turn (``moves``)
* ``combat_start``  creatures, monster count, party snapshot
* ``combat_end``    gold delta, party snapshot
* ``trip``          a trip planned on the overworld (``note``): step, game
                    turn (``moves``), ``dest`` (the destination's label) and
                    ``cost`` and ``legs`` ([mode, [x, y], action] each), or
                    ``found: false`` when no trip reaches it
* ``autoplay``      a hand-over: F9/F8 turned autoplay ``on`` or off
                    (``version``: which autoplay, "2.0" or "1.0")
                    (``one_goal``: until the next main goal)
* ``end``           outcome (``WON@n`` / ``WIPED@n`` / ``STEP_CAP@n`` / ``QUIT@n``
                    / ``CRASHED@n``), final snapshot, traceback on crashes

Tracing must never break a run: every write is best-effort.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import traceback
from pathlib import Path
from typing import TYPE_CHECKING, Any

from py_exodus.constants import ArmorType, Status, WeaponType

if TYPE_CHECKING:
    from py_exodus.state_machine import StateMachine

DEFAULT_TRACE_DIR = Path("traces")


def _status_code(m) -> str:
    st = getattr(m, "status", Status.GOOD)
    return {
        Status.GOOD: "G",
        Status.POISONED: "P",
        Status.DEAD: "D",
        Status.ASH: "A",
    }.get(st, str(getattr(st, "value", st))[:1])


def party_snapshot(party) -> dict[str, Any]:
    """Compact per-member + party-wide state used by every trace row."""
    members = list(getattr(party, "members", ()) or ())
    living = [m for m in members if not m.is_disabled()]
    return {
        "hp": [m.hp for m in members],
        "mhp": [m.max_hp for m in members],
        "mp": [m.mp for m in members],
        "st": "".join(_status_code(m) for m in members),
        "lv": [m.level for m in members],
        "food": [m.food for m in members],
        "gold": party.gold,
        "marks": "".join(
            "KFSO"[i] if any(m.marks[i] > 0 for m in members) else "-" for i in range(4)
        ),
        # Per member, so a member missing a mark the party holds shows.
        "mk": [
            "".join("KFSO"[i] if m.marks[i] > 0 else "-" for i in range(4)) for m in members
        ],
        "cards": "".join(
            "DSML"[i] if any(m.cards[i] > 0 for m in members) else "-" for i in range(4)
        ),
        "exo": sum(
            1
            for m in members
            if (m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
        )
        + sum(
            1
            for m in members
            if (m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) > 0)
        ),
        "keys": sum(m.keys for m in living),
        "transport": str(getattr(getattr(party, "transport", None), "value", "?")).lower(),
        "living": len(living),
    }


def _creatures(screen) -> list | None:
    """The monsters on a map, and Sosaria's whirlpool."""
    everything = getattr(screen, "map_creatures", None)
    return everything() if everything is not None else getattr(screen, "creatures", None)


def nearby_creatures(screen, party, radius: int = 8) -> dict[str, int]:
    """Nearest distance per overworld creature tile within ``radius``."""
    px, py = getattr(party, "x", 0), getattr(party, "y", 0)
    best: dict[str, int] = {}
    for c in _creatures(screen) or ():
        tile = str(c.get("tile_name") or c.get("tile") or "").lower()
        if not tile or "x" not in c or "y" not in c:
            continue
        dx, dy = abs(c["x"] - px), abs(c["y"] - py)
        gmap = getattr(screen, "game_map", None)
        if getattr(gmap, "border_behavior", None) == "wrap":  # Sosaria's seam
            dx, dy = min(dx, gmap.width - dx), min(dy, gmap.height - dy)
        d = dx + dy
        if d <= radius and d < best.get(tile, 10**9):
            best[tile] = d
    return dict(sorted(best.items(), key=lambda kv: kv[1])[:5])


def _screen_map(screen, party) -> Any:
    gm = getattr(screen, "game_map", None)
    mid = getattr(gm, "id", None)
    if mid is None:
        dm = getattr(screen, "dungeon_map", None) or getattr(getattr(screen, "state", None), "dmap", None)
        mid = getattr(dm, "id", None)
    return mid if mid is not None else getattr(party, "map_id", 0)


class RunTracer:
    """Writes one gzipped JSONL per game; inert until activated or armed."""

    def __init__(
        self,
        enabled: bool = False,
        seed: int | None = None,
        out_dir: Path | str | None = None,
        out_path: Path | str | None = None,
    ) -> None:
        self.seed = seed
        self.out_dir = Path(out_dir) if out_dir else DEFAULT_TRACE_DIR
        self._fixed_path = Path(out_path) if out_path else None
        self.enabled = False
        self.steps = 0
        self._file: Any = None
        self._rep: Any = None
        self._rep_n = 0
        self._path: Path | None = None
        self._last_sig: tuple | None = None
        self._prev_screen = ""
        self._moves = 0
        self._party_sig: tuple | None = None
        self._warned = False
        #: Armed: the file opens at the first row a game gives (Record
        #: Game Trace), not at the main menu.
        self._armed = False
        #: The game in this file (live traces: one file per game): its
        #: party, who is in it, and the last game turn seen.
        self._game_party: Any = None
        self._game_who: tuple | None = None
        self._game_moves = 0
        if enabled:
            self.activate()

    @property
    def path(self) -> Path | None:
        return self._path

    def arm(self) -> None:
        """Trace the game being played from its next action on, manual or
        autoplay (Record Game Trace): the file opens then."""
        self._armed = True

    def _ready(self) -> bool:
        if not self.enabled and self._armed and self._file is None:
            self.activate()
        return self.enabled and self._file is not None

    def activate(self) -> None:
        """Start tracing (F9-toggled autoplay begins after launch). A trace
        file that can't be opened (read-only folder, full disk) leaves the
        tracer inert and says so once: tracing never breaks a run."""
        if self._file is not None:
            self.enabled = True
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        if self._fixed_path is not None:
            path = self._fixed_path
        else:
            tag = f"seed{self.seed}_" if self.seed is not None else ""
            path = self.out_dir / f"trace_{tag}{stamp}.jsonl.gz"
            n = 2
            while path.exists():  # two games in one second
                path = self.out_dir / f"trace_{tag}{stamp}-{n}.jsonl.gz"
                n += 1
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = gzip.open(path, "wt", encoding="utf-8")
        except OSError as exc:
            self._file = None
            self._path = None
            self.enabled = False
            if not self._warned:
                self._warned = True
                print(f"[py-exodus] no trace: {path} can't be written ({exc})", file=sys.stderr)
            return
        self._path = path
        self.enabled = True
        self._emit({"t": "start", "seed": self.seed, "when": stamp})

    def _emit(self, row: dict[str, Any]) -> None:
        if self._file is None:
            return
        try:
            self._file.write(json.dumps(row, separators=(",", ":"), default=str) + "\n")
        except Exception:
            pass

    def _new_game(self, who: tuple, moves: int) -> bool:
        """Another game than the one in this file: other members, or the
        game turn went back (a new game, or an older save loaded)."""
        return self._game_who is not None and (who != self._game_who or moves < self._game_moves)

    def _next_file(self) -> None:
        """Live traces (user 2026-12-15): one file per game. The game in
        this file ends here and the next one opens a file of its own."""
        party = self._game_party
        outcome = "NEW_GAME"
        if party is not None and getattr(party, "exodus_defeated", 0) > 0:
            outcome = "WON"
        elif party is not None and getattr(party, "members", None) and party.is_party_dead():
            outcome = "WIPED"
        self.end(outcome, party=party)
        self.steps = 0
        self._rep, self._rep_n = None, 0
        self._last_sig = None
        self._prev_screen = ""
        self._party_sig = None
        self._game_who = None
        self._game_party = None
        self._game_moves = 0
        self.activate()

    def _record_party(self, state_machine: StateMachine, party: Any) -> None:
        """A 'party' row at the first step and whenever the party or the
        autoplay settings change: who is playing (user 2026-12-07). In a
        live trace another game starts a new file."""
        who = tuple(
            (m.name, getattr(m.race, "value", m.race), getattr(m.profession, "value", m.profession))
            for m in party.members
        )
        moves = getattr(party, "moves", 0)
        if self._armed and self._new_game(who, moves):
            self._next_file()
        self._game_party, self._game_who = party, who
        self._game_moves = moves
        sig = (id(party), who)
        if sig == self._party_sig:
            return
        self._party_sig = sig
        if getattr(party, "moves", 0) > 0:
            self._emit_resumed(state_machine, party)
        self._emit({
            "t": "party",
            "step": self.steps,
            "members": [
                {
                    "name": m.name,
                    "sex": getattr(m.sex, "value", m.sex),
                    "race": getattr(m.race, "value", m.race),
                    "class": getattr(m.profession, "value", m.profession),
                    "lv": m.level,
                    "str": m.str, "dex": m.dex, "int": m.int, "wis": m.wis,
                }
                for m in party.members
            ],
        })

    def _emit_resumed(self, state_machine: StateMachine, party: Any) -> None:
        """The game as it stood when tracing picked it up mid-way."""
        screen = state_machine.current_screen
        row: dict[str, Any] = {
            "t": "resumed",
            "step": self.steps,
            "moves": getattr(party, "moves", 0),
            "scr": type(screen).__name__.replace("Screen", ""),
            "map": _screen_map(screen, party),
            "x": getattr(party, "x", None),
            "y": getattr(party, "y", None),
        }
        try:
            row["party"] = party.to_dict()
        except Exception:
            pass
        creatures = _creatures(screen)
        if creatures is None:
            creatures = getattr(screen, "_sosaria_creatures", None)
        if creatures:
            row["monsters"] = [
                {k: c.get(k) for k in ("name", "tile_name", "x", "y", "hp", "dir") if c.get(k) is not None}
                for c in creatures
            ]
        self._emit(row)

    def record_manual(self, state_machine: StateMachine, key: int, char: str = "") -> None:
        """A key the player pressed (``src`` "M"), recorded before the game
        acts on it, with the state the player saw: one row per key."""
        try:
            self._record(state_machine, key, src="M", char=char)
        except Exception:
            pass

    def record_step(
        self,
        state_machine: StateMachine,
        key: int | None,
        goal: Any = None,
        why: str | None = None,
        sub: str | None = None,
    ) -> None:
        """Call once per autoplay step, after the step's key was emitted."""
        self._record(state_machine, key, goal=goal, why=why, sub=sub)

    def _record(
        self,
        state_machine: StateMachine,
        key: int | None,
        goal: Any = None,
        why: str | None = None,
        sub: str | None = None,
        src: str = "A",
        char: str = "",
    ) -> None:
        manual = src == "M"
        if (
            not self.enabled and self._armed and self._file is None  # _ready would open it
            and not getattr(getattr(state_machine.current_screen, "party", None), "members", None)
        ):
            return  # no game on screen yet (the intro, the menu): no file
        if not self._ready():
            return
        self.steps += 1
        screen = state_machine.current_screen
        if screen is None:
            return
        party = getattr(screen, "party", None)
        if party is None or not getattr(party, "members", None):
            return
        self._moves = getattr(party, "moves", 0)
        self._record_party(state_machine, party)
        kind = type(screen).__name__

        if kind == "CombatScreen" and self._prev_screen != "CombatScreen":
            arena = getattr(screen, "arena", None)
            mons = list(getattr(arena, "monsters", ()) or ())
            self._emit({
                "t": "combat_start",
                "step": self.steps,
                # The combat screen's own map is the arena (id 0): the map
                # fought on is the last one stepped on.
                "map": self._last_sig[1] if self._last_sig else _screen_map(screen, party),
                "x": party.x,
                "y": party.y,
                "creatures": sorted({str(getattr(m, "tile", getattr(m, "name", ""))).lower() for m in mons}),
                "n": len(mons),
                **party_snapshot(party),
            })
        elif kind != "CombatScreen" and self._prev_screen == "CombatScreen":
            self._emit({
                "t": "combat_end",
                "step": self.steps,
                **party_snapshot(party),
            })
        self._prev_screen = kind
        if kind == "CombatScreen":
            if manual:
                row_c: dict[str, Any] = {
                    "t": "s", "src": "M", "step": self.steps,
                    "moves": getattr(party, "moves", 0), "scr": "Combat", "key": key,
                    **party_snapshot(party),
                }
                if char:
                    row_c["ch"] = char
                self._emit(row_c)
            return

        if goal is None:
            try:
                from py_exodus.autoplay.planner import goal_for

                goal = goal_for(state_machine, party, _screen_map(screen, party))
            except Exception:
                goal = None
        goal_name = getattr(goal, "name", None) if goal is not None else None
        if kind in ("TownScreen",) and hasattr(screen, "avatar_x"):
            x, y = screen.avatar_x, screen.avatar_y
        elif kind == "DungeonScreen":
            st = getattr(screen, "state", None)
            x, y = getattr(st, "x", -1), getattr(st, "y", -1)
        else:
            x, y = party.x, party.y
        z = getattr(getattr(screen, "state", None), "z", None) if kind == "DungeonScreen" else None
        sig = (kind, _screen_map(screen, party), x, y, z, str(party.transport), goal_name)
        if sig == self._last_sig and not manual:
            # Standing still: a compact 'r' row whenever the key or its
            # reason changes, and every 100 repeats, so a stall shows what
            # it pressed (trace_20261125-180541 had none for 3,200 turns).
            rep = (key, why)
            if rep != self._rep:
                self._rep, self._rep_n = rep, 0
            self._rep_n += 1
            if self._rep_n == 1 or self._rep_n % 100 == 0:
                row_r: dict[str, Any] = {
                    "t": "r", "src": src, "step": self.steps, "moves": getattr(party, "moves", 0),
                    "key": key, "n": self._rep_n,
                }
                if why:
                    row_r["why"] = why
                self._emit(row_r)
            return
        self._last_sig = sig
        self._rep, self._rep_n = None, 0
        row: dict[str, Any] = {
            "t": "s",
            "src": src,
            "step": self.steps,
            # The game turn: user reports name turns, not steps
            # (trace_20261125-184644 could only be matched by estimate).
            "moves": getattr(party, "moves", 0),
            "scr": kind.replace("Screen", ""),
            "map": sig[1],
            "x": x,
            "y": y,
            "goal": goal_name,
            "key": key,
            **party_snapshot(party),
        }
        if char:
            row["ch"] = char
        if z is not None:
            row["z"] = z
        if why:
            row["why"] = why
        if sub:
            row["sub"] = sub
        if kind == "OverworldScreen":
            row["near"] = nearby_creatures(screen, party)
        elif kind == "TownScreen":
            gm = getattr(screen, "game_map", None)
            row["people"] = [
                [n.x, n.y, str(getattr(n, "tile_name", ""))[:3], str(getattr(n, "movement", ""))[:1]]
                for n in (getattr(gm, "npcs", ()) or ())
                if abs(n.x - x) <= 4 and abs(n.y - y) <= 4
            ]
        self._emit(row)

    def note(self, kind: str, data: dict[str, Any] | None = None) -> None:
        """A row of its own for an event the step rows don't show (``trip``:
        the plan autoplay just made), stamped with the step and the game turn
        of the last recorded step. Nothing happens while tracing is off."""
        if not self._ready():
            return
        row: dict[str, Any] = {"t": kind, "step": self.steps, "moves": self._moves}
        row.update(data or {})
        self._emit(row)

    def end(self, outcome: str, party=None, exc: BaseException | None = None) -> None:
        """Write the end row (with a traceback on crashes) and close."""
        if self._file is None:
            return
        row: dict[str, Any] = {"t": "end", "seed": self.seed, "outcome": f"{outcome}@{self.steps}"}
        if party is not None and getattr(party, "members", None):
            row.update(party_snapshot(party))
        if exc is not None:
            row["traceback"] = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )[-4000:]
        self._emit(row)
        try:
            self._file.close()
        except Exception:
            pass
        self._file = None
        self.enabled = False
