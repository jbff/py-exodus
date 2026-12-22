"""What watch_ap2.py records of a game as it is played: what killed each
member who died, what each errand did to the party, and each visit to a
dungeon."""
from __future__ import annotations

from typing import Any

from py_exodus.hands.eyes import _where
from py_exodus.player.player import Choice
from py_exodus.quest.costs import level_of
from py_exodus.quest.view import Spot
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.world.shots import SHOOTERS, SHOT_RANGE

HURTING_TRAPS = ("ACID TRAP!", "BOMB TRAP!")  # a chest's, as the game says them
MAP_SCREENS = (OverworldScreen, TownScreen, DungeonScreen)


class Deaths:
    """What killed each member who died: the monsters of the fight they died
    in, a trap, hunger or poison; else the game's last words."""

    def __init__(self, party: Any, player: Any = None) -> None:
        self.party, self.player, self.causes, self.details = party, player, [], []
        self._hp_fight: list[int] = []  # each member's health, in 100, as the fight began
        self._alive, self._poisoned = [not m.is_disabled() for m in party.members], [False] * len(party.members)
        self._fight: tuple[int, str] | None = None
        self._fighting = False  # at the last look: a wipe ends the fight and the game at once
        self._place: Any = None  # the last screen with a log: a wipe leaves the game at once
        self._map: Any = None  # the last screen with a map

    def look(self, sm: Any) -> None:
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and (self._fight is None or self._fight[0] != id(fight)):
            names = sorted({m.name.lower() for m in fight.arena.monsters}) or [str(fight.creature_tile)]
            self._fight = id(fight), " and ".join(names)
            self._hp_fight = [_pct(m) for m in self.party.members]
        for i, m in enumerate(self.party.members):
            alive = not m.is_disabled()
            if self._alive[i] and not alive:
                in_fight = bool(fight or self._fighting)
                self.causes.append(self._fight[1] if in_fight else self._cause(m, i, sm))
                self.details.append(self.detail(m, i, in_fight))
            self._alive[i] = alive
            self._poisoned[i] = alive and m.status.name == "POISONED"
        self._fighting = fight is not None
        if hasattr(sm.screen_stack[-1], "text_log"):
            self._place = sm.screen_stack[-1]
        self._map = next((s for s in reversed(sm.screen_stack) if isinstance(s, MAP_SCREENS)), self._map)

    def detail(self, m: Any, i: int, in_fight: bool) -> dict:
        """The death as it stood: who, at what level and health (in 100, as
        the errand set out and, in a fight, as it began), where, how far from
        the nearest healer in the planner's steps, and the errand that was on."""
        out = self.player and self.player._now
        member = out.view["members"][i] if out else None
        at = Spot(*_where(self._map)[:3]) if self._map else None
        healers = self.player.book.spots("healer") if self.player else ()
        costs = self.player.planner.costs if self.player else None
        return {
            "cause": self.causes[-1], "level": m.level, "max_hp": m.max_hp, "food": m.food,
            "class": m.profession.value, "turn": self.party.moves, "gold": self.party.gold,
            "hp_errand": member and 100 * member["hp"] // max(1, member["max_hp"]),
            "hp_fight": self._hp_fight[i] if in_fight and self._hp_fight else None,
            "at": at and tuple(at[:3]),
            "healer": min((costs.travel(at, h) for h in healers), default=None) if at and costs else None,
            "way": out.errand.way if out else None, "emergency": out.errand.emergency if out else None,
            "living": sum(not p.is_disabled() for p in self.party.members),
        }

    def _cause(self, m: Any, i: int, sm: Any) -> str:
        """The game's own words first; a shot is silent."""
        screen = sm.screen_stack[-1] if hasattr(sm.screen_stack[-1], "text_log") else self._place
        log = getattr(screen, "text_log", None)
        said = [line.strip() for line in (log.lines[-4:] if log else [])]
        trap = next((line for line in reversed(said[-2:]) if line in HURTING_TRAPS), None)
        if trap:
            return trap.rstrip("!").lower()
        if said[-1:] == ["GET CHEST!"]:  # the trap's line is lost when it ends the game
            return "a chest's trap"
        if m.food <= 0 and "STARVING!" in said:
            return "hunger"
        if self._poisoned[i] and "POISON!" in said:
            return "poison"
        shooters = {
            str(c.get("tile_name", "")).lower() for c in getattr(screen, "creatures", ())
            if str(c.get("tile_name", "")).lower() in SHOOTERS and _in_reach(c, self.party)
        }  # fmt: skip
        if shooters:
            return f"shot by a {' or a '.join(sorted(shooters))}"
        return f"outside a fight ({said[-1].lower() if said else 'nothing said'})"


def _pct(m: Any) -> int:
    return 0 if m.is_disabled() else 100 * m.hp // max(1, m.max_hp)


class Outings:
    """What each errand did to the party while its order was being done
    (opening_figures.py measures the costs from them): when another takes
    over, it stops, keeping what happened, and goes on if its order is given
    again. One still open when the game ends is kept as "over"."""

    def __init__(self, party: Any, player: Any) -> None:
        self.party, self.player, self.done = party, player, []
        self._kept: dict[int, tuple[Any, dict]] = {}  # id of an order -> (it, its record so far)
        self._now: tuple[Any, dict] | None = None  # the order being done, and the party as it took over

    def _party(self) -> dict:
        return _party(self.party)

    def look(self) -> None:
        """At every frame: the worst the errand being done has come to."""
        out, now = self.player._now, self._party()
        if self._now and self._now[0] is not out:
            self._stop(now)
        if out is None:
            return
        if self._now is None:
            self._now = out, now
            sums = dict.fromkeys(("poisoned", "died", "turns", "gold", "food", "hp", "healed", "exp"), 0)
            planner, e = self.player.planner, out.errand
            walk = planner._travel(e.spot, planner.tree.ways[e.way].spot)  # as the planner has just counted it
            self._kept.setdefault(
                id(out), (out, {**sums, "level": now["level"], "least": 101, "set_out": _least(now), "walk": walk})
            )
        r, s = self._kept[id(out)][1], self._now[1]
        r["least"] = min(r["least"], _least(now))
        r["poisoned"] |= any(b and not a for a, b in zip(s["poisoned"], now["poisoned"]))
        r["died"] |= any(a and not b for a, b in zip(s["alive"], now["alive"]))

    def _stop(self, e: dict) -> None:
        """Another order takes over: what this one's stretch did."""
        out, s = self._now
        self._now = None
        r, alive = self._kept[id(out)][1], s["alive"]
        r["turns"] += e["turn"] - s["turn"]
        r["gold"] += e["gold"] - s["gold"]
        r["food"] += e["food"] - s["food"]
        r["hp"] += sum(e["hp"]) - sum(s["hp"])
        r["healed"] += sum(max(0, 100 * (b - a) // m) for a, b, m in zip(s["hp"], e["hp"], e["max"]))
        r["exp"] += sum(b - a for a, b, live in zip(s["exp"], e["exp"], alive) if live) / max(1, sum(alive))
        r["died"] |= any(a and not b for a, b in zip(alive, e["alive"]))

    def ended(self, c: Choice) -> None:
        key = next((k for k, (o, _) in self._kept.items()
                    if (o.turn, o.errand.way) == (c.turn, c.way) and o not in self.player._outs), None)
        if key is not None:
            self._keep(key, c.result, c.keys)

    def over(self) -> None:
        """The game has ended: the errands still open, as they stand."""
        for key, (out, _) in list(self._kept.items()):
            self._keep(key, "over", out.keys)

    def _keep(self, key: int, result: str, keys: int) -> None:
        if self._now and id(self._now[0]) == key:
            self._stop(self._party())
        out, r = self._kept.pop(key)
        hurt = int(r.pop("set_out") > self.player.planner.tree.near_death >= r.pop("least"))
        self.done.append({**r, "way": out.errand.way, "spot": out.errand.spot, "at": out.view["at"],
                          "result": result, "keys": keys, "hurt": hurt})


class Visits:
    """Each visit to a dungeon, from going in to coming out, as the cost
    table counts a raid and a Mark trip (scripts/quest_costs.py): the way
    of the errand the party went in on (its own, not one waiting under
    it), the keys pressed inside, and what the visit did to the party. One
    the game ends in is kept too. And its light: the torches it went in with
    and those left; its turns, and the dark ones (the game's IT'S DARK!),
    those with no torch left by themselves; and the turn of the visit by
    which the last torch was lit or lost (None: some were left)."""

    def __init__(self, party: Any, player: Any) -> None:
        self.party, self.player, self.done = party, player, []
        self._in: tuple[dict, int, dict] | None = None  # the visit, the keys as it began, the party then
        self._turn = 0  # the party's, at the last look inside

    def look(self, sm: Any, keys: int) -> None:
        inside = next((s for s in sm.screen_stack if isinstance(s, DungeonScreen)), None)
        if inside is not None and self._in is None:
            errands = self.player.planner.errands
            light = {"torches": self.party.torches, "dark": 0, "dark_none": 0, "none_at": None}
            self._in = {"map": inside.map_id, "way": errands[-1].way if errands else None, **light}, keys, _party(self.party)
            self._turn = self.party.moves
        if inside is not None:
            self._light(inside.state.is_torch_on)
        elif inside is None and self._in is not None:
            self.over(keys)

    def _light(self, lit: bool) -> None:
        visit, _, began = self._in
        turns, self._turn = self.party.moves - self._turn, self.party.moves
        none = not self.party.torches
        if none and visit["none_at"] is None:
            visit["none_at"] = self.party.moves - began["turn"]
        visit["dark"] += turns * (not lit)
        visit["dark_none"] += turns * (not lit and none)

    def over(self, keys: int) -> None:
        if self._in is None:
            return
        visit, began, s = self._in
        e, self._in = _party(self.party), None
        alive = s["alive"]
        self.done.append({
            **visit, "torches_left": self.party.torches, "turns": e["turn"] - s["turn"],
            "level": s["level"], "keys": keys - began, "gold": e["gold"] - s["gold"],
            "food": e["food"] - s["food"], "hp": sum(e["hp"]) - sum(s["hp"]),
            "exp": sum(b - a for a, b, live in zip(s["exp"], e["exp"], alive) if live) / max(1, sum(alive)),
            "poisoned": int(any(b and not a for a, b in zip(s["poisoned"], e["poisoned"]))),
            "died": int(any(a and not b for a, b in zip(alive, e["alive"]))),
        })  # fmt: skip


def _party(party: Any) -> dict:
    members = party.members
    return {
        "turn": party.moves, "gold": party.gold, "food": sum(m.food for m in members),
        "hp": [0 if m.is_disabled() else m.hp for m in members], "max": [m.max_hp for m in members],
        "exp": [m.exp for m in members], "alive": [not m.is_disabled() for m in members],
        "poisoned": [m.status.name == "POISONED" for m in members],
        "level": level_of(m.level for m in members if not m.is_disabled()),
    }


def _least(p: dict) -> int:
    """The health of the worst off of the living, in 100."""
    return min((100 * h // m for h, m, a in zip(p["hp"], p["max"], p["alive"]) if a), default=0)


def _in_reach(c: dict, party: Any) -> bool:
    """A shot flies straight or on the diagonal, three squares at most (the
    overworld's ``_lw_monster_shoot``)."""
    dx, dy = abs(party.x - c["x"]), abs(party.y - c["y"])
    return max(dx, dy) <= SHOT_RANGE and (dx == 0 or dy == 0 or dx == dy)


def light(visits: list[dict]) -> list[str]:
    """By the way they were made on, how far the torches of ``visits`` went."""
    out = []
    for way in sorted({str(v["way"]) for v in visits}):
        of = [v for v in visits if str(v["way"]) == way]
        burnt = [v["torches"] - v["torches_left"] for v in of]
        turns, dark, none = (sum(v[k] for v in of) for k in ("turns", "dark", "dark_none"))
        n = len(of)
        out.append(
            f"{way}: {n} visits, {sum(v['dark_none'] > 0 for v in of)} out of torches; "
            f"torches in {sum(v['torches'] for v in of) / n:.1f}, burnt {sum(burnt) / n:.1f} (most {max(burnt)}); "
            f"turns {turns / n:.0f}, dark {dark / n:.1f} ({100 * dark / max(1, turns):.0f}%), {none / n:.1f} of them with no torch")
    return out
