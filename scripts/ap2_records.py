"""What watch_ap2.py records of a game as it is played: what killed each
member who died, what each errand did to the party, and each visit to a
dungeon."""
from __future__ import annotations

from typing import Any

from py_exodus.entities.character import while_unchanged
from py_exodus.entities.party import POISON_HURT, STARVING_HURT
from py_exodus.hands.eyes import _where
from py_exodus.player.player import Choice
from py_exodus.quest.costs import level_of
from py_exodus.quest.view import Spot
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.world.dungeon import FOUNTAIN_TILES, SAYS
from py_exodus.world.shots import SHOOTERS, SHOT_RANGE

HURTING_TRAPS = ("ACID TRAP!", "BOMB TRAP!")  # a chest's, as the game says them
MAP_SCREENS = (OverworldScreen, TownScreen, DungeonScreen)
CARRIED = ("torches", "keys", "gems", "powder")
DRUNK = {SAYS[tile]: tile.name.lower() for tile in FOUNTAIN_TILES if tile in SAYS}  # what a fountain says -> its kind


class Deaths:
    """What killed each member who died: the monsters of the fight they died
    in, a trap, hunger or poison; else the game's last words."""

    def __init__(self, party: Any, player: Any = None) -> None:
        self.party, self.player, self.causes, self.details = party, player, [], []
        self._hp_fight: list[int] = []  # each member's health, in 100, as the fight began
        self._alive, self._poisoned = [not m.is_disabled() for m in party.members], [False] * len(party.members)
        self._fight: tuple[Any, str] | None = None  # the last fight, and its monsters
        self._fighting = False  # at the last look: a wipe ends the fight and the game at once
        self._place: Any = None  # the last screen with a log: a wipe leaves the game at once
        self._map: Any = None  # the last screen with a map

    def look(self, sm: Any) -> None:
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and (self._fight is None or self._fight[0] is not fight):
            names = sorted({m.name.lower() for m in fight.arena.monsters}) or [str(fight.creature_tile)]
            self._fight = fight, " and ".join(names)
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
    again. One still open when the game ends is kept as "over".

    For the tuning (scripts/ap2_measures.py) each says besides what the
    planner reckoned (``estimate``, and ``walk`` of it the way there) and
    the keys it had by the time it was there: on its spot's map (``door``)
    and within a square of its spot (``there``), and its turns by then
    (``door_turns``, ``there_turns``); the turn it set out and the
    turn it ended; the least health and food as it set out (``set_out``,
    ``food_out``) and as it ended; and what it did to the ``supplies``, to
    the most HP and to the facts in the Book."""

    def __init__(self, party: Any, player: Any) -> None:
        self.party, self.player, self.done = party, player, []
        self._kept: dict[int, tuple[Any, dict]] = {}  # id of an order -> (it, its record so far)
        self._now: tuple[Any, dict] | None = None  # the order being done, and the party as it took over

    def _party(self) -> dict:
        return _party(self.party)

    def look(self, sm: Any = None) -> None:
        """At every frame: the worst the errand being done has come to, and
        whether it is there."""
        out, now = self.player._now, self._party()
        if self._now and self._now[0] is not out:
            self._stop(now)
        if out is None:
            return
        if self._now is None:
            self._now = out, now
            if id(out) not in self._kept:
                sums = dict.fromkeys(("poisoned", "died", "turns", "gold", "food", "hp", "healed", "exp"), 0)
                planner, e = self.player.planner, out.errand
                walk = planner._travel(e.spot, planner.tree.ways[e.way].spot)  # as the planner has just counted it
                held = _held(self.party)
                self._kept[id(out)] = (out, {**sums, "level": now["level"], "least": 101, "set_out": _least(now), "walk": walk,
                                "turn": out.turn, "need": e.need, "emergency": e.emergency, "estimate": e.steps,
                                "food_out": held["least_food"], "gold_out": now["gold"], "ship": out.view["ship"],
                                "facts": -len(self.player.book.facts), "began": held, "door": None, "there": None,
                                "door_turns": None, "there_turns": None})
        r, s = self._kept[id(out)][1], self._now[1]
        r["least"] = min(r["least"], _least(now))
        r["poisoned"] |= any(b and not a for a, b in zip(s["poisoned"], now["poisoned"]))
        r["died"] |= any(a and not b for a, b in zip(s["alive"], now["alive"]))
        if r["there"] is None and sm is not None and out.errand.spot:
            self._arrived(r, out, sm, r["turns"] + now["turn"] - s["turn"])

    def _arrived(self, r: dict, out: Any, sm: Any, turns: int) -> None:
        screen, spot = next((s for s in reversed(sm.screen_stack) if isinstance(s, MAP_SCREENS)), None), out.errand.spot
        map_id, x, y, z, _facing = _where(screen)
        if map_id == spot.map_id:
            if r["door"] is None:
                r["door"], r["door_turns"] = out.keys, turns
            if z == spot.z and max(abs(x - spot.x), abs(y - spot.y)) <= 1:
                r["there"], r["there_turns"] = out.keys, turns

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
        hurt = int(r["set_out"] > self.player.planner.tree.near_death >= r["least"])
        now, began = _held(self.party), r.pop("began")
        r["facts"] += len(self.player.book.facts)
        self.done.append({**r, "way": out.errand.way, "spot": out.errand.spot, "at": out.view["at"],
                          "result": result, "keys": keys, "hurt": hurt, "until": self.party.moves,
                          "spent": out.errand.spent, "budget": out.errand.budget,
                          "food_end": now["least_food"], "least_end": _least(self._party()),
                          "grown": now["most"] - began["most"], "most": began["most"],
                          "supplies": {c: d for c in CARRIED if (d := now[c] - began[c])}})


class Visits:
    """Each visit to a dungeon, from going in to coming out, as the cost
    table counts a raid and a Mark trip (scripts/quest_costs.py): the way
    of the errand the party went in on (its own, not one waiting under
    it), the keys pressed inside, and what the visit did to the party. One
    the game ends in is kept too. And its light: the torches it went in with
    and those left; its turns, and the dark ones (the game's IT'S DARK!),
    those with no torch left by themselves; and the turn of the visit by
    which the last torch was lit or lost (None: some were left). And the
    lowest level it came to, counted from 1."""

    def __init__(self, party: Any, player: Any) -> None:
        self.party, self.player, self.done = party, player, []
        self._in: tuple[dict, int, dict] | None = None  # the visit, the keys as it began, the party then
        self._turn = 0  # the party's, at the last look inside

    def look(self, sm: Any, keys: int) -> None:
        inside = next((s for s in sm.screen_stack if isinstance(s, DungeonScreen)), None)
        if inside is not None and self._in is None:
            errands = self.player.planner.errands
            light = {"torches": self.party.torches, "dark": 0, "dark_none": 0, "none_at": None, "deepest": 0,
                     "turn": self.party.moves}
            began = _party(self.party)
            self._in = {"map": inside.map_id, "way": errands[-1].way if errands else None, **light, "set_out": _least(began)}, keys, began
            self._turn = self.party.moves
        if inside is not None:
            self._light(inside.state.is_torch_on)
            self._in[0]["deepest"] = max(self._in[0]["deepest"], inside.state.z + 1)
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


class Marches:
    """For the tuning, a row (its kind, what it says) as each happens: the
    party goes to another map (``place``), with the keys the errand had by
    then; a blow outside a fight (``blow``: a shot, a trap, a rod, an acid
    fountain; more than hunger and poison take at once), with the game's
    last words and the shooters in reach; and a drink at a fountain
    (``drink``). It only reads."""

    def __init__(self, party: Any, player: Any = None) -> None:
        self.party, self.player = party, player
        self._map: int | None = None
        self._hp: list[int] | None = None  # at the last look; None: in a fight
        self._said = ""

    def _on(self) -> dict:
        out = self.player and self.player._now
        errand = out.errand if out else None
        return {"way": errand and errand.way, "emergency": errand and errand.emergency, "keys": out.keys if out else None}

    def look(self, sm: Any) -> list[tuple[str, dict]]:
        rows: list[tuple[str, dict]] = []
        if any(isinstance(s, CombatScreen) for s in sm.screen_stack):
            self._hp = None
            return rows
        screen = next((s for s in reversed(sm.screen_stack) if isinstance(s, MAP_SCREENS)), None)
        if screen is None:
            return rows
        map_id, x, y, z, _facing = _where(screen)
        members, at = self.party.members, {"turn": self.party.moves, "at": (map_id, x, y, z)}
        if map_id != self._map:
            rows.append(("place", {**at, "from": self._map, **self._on(), "food": _least_food(members)}))
            self._map = map_id
        lines = getattr(getattr(screen, "text_log", None), "lines", ())
        said = next((words for line in reversed(lines[-4:]) if (words := line.strip())), "")
        hp = [0 if m.is_disabled() else m.hp for m in members]
        lost = [max(0, a - b) for a, b in zip(self._hp or hp, hp)]
        if max(lost, default=0) > STARVING_HURT + POISON_HURT:
            by = {str(c.get("tile_name", "")).lower() for c in getattr(screen, "creatures", ()) if _in_reach(c, self.party)}
            rows.append(("blow", {**at, "lost": lost, "hp": self._hp, "said": said, "shooters": sorted(by & set(SHOOTERS)), **self._on()}))
        if said != self._said and said in DRUNK:
            rows.append(("drink", {**at, "fountain": DRUNK[said], "lost": lost, **self._on()}))
        self._hp, self._said = hp, said
        return rows


def _party(party: Any) -> dict:
    return {"turn": party.moves, "gold": party.gold, **_people([getattr(m, "character", m) for m in party.members])}


@while_unchanged
def _people(members: Any) -> dict:
    return {
        "food": sum(m.food for m in members),
        "hp": [0 if m.is_disabled() else m.hp for m in members], "max": [m.max_hp for m in members],
        "exp": [m.exp for m in members], "alive": [not m.is_disabled() for m in members],
        "poisoned": [m.status.name == "POISONED" for m in members],
        "level": level_of(m.level for m in members if not m.is_disabled()),
    }


def _held(party: Any) -> dict:
    """What an outing begins and ends with, besides: looked at only then."""
    members = party.members
    return {"most": sum(m.max_hp for m in members), "least_food": _least_food(members)} | {
        c: sum(getattr(m, c) for m in members) for c in CARRIED
    }


def _least_food(members: Any) -> int:
    """The food of the living member who has the least."""
    return min((int(m.food) for m in members if not m.is_disabled()), default=0)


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
