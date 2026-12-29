"""What things cost, in the game's turns, for the planner. A step is a turn,
on Sosaria and off it; a sale is one too, however many keys it takes.

All of it is data (``assets/data/quest_costs.toml``, measured from recorded
games by ``scripts/quest_costs.py``). This file only reads it, and refuses a slip. A ``level`` is
``level_of`` the living; the bands are the table's "bands".
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from py_exodus.assets import AssetManager
from py_exodus.constants import DUNGEON_SIZE, SOSARIA, sosaria_steps
from py_exodus.entities.upkeep import FOOD, piece_prices, rations_eaten, spare_rations
from py_exodus.quest.view import AMBROSIA, Spot

#: Keys in the table: a visit to a town, and for a party that is in the town
#: already, the counter alone.
VISIT, HERE = "town", "here"

DEFAULT_PATH = AssetManager().resolve_path("data", "quest_costs.toml")
#: What an errand's line may say it brings. One left out is 0.
EFFECTS = ("gold", "exp", "food", "hp", "healed", "ship", "poisoned", "died")
_PARTS = ("bands", "errands", "gold_per_1000_turns", "travel", "gates")
_TRAVEL = ("sea", "whirlpool", "way_out", "level", "fight_hp")


def at_the_counter(key: str, at: Spot, spot: Spot | None) -> bool:
    """A visit to a town (``VISIT``) by a party in the town already: it costs
    what the counter alone does (``HERE``)."""
    return key == VISIT and spot is not None and spot.map_id == at.map_id


def band(uppers: tuple[int, ...], level: int) -> int:
    """The band ``level`` is in, by each band's highest level; past them, the last."""
    return next((i for i, top in enumerate(uppers) if level <= top), len(uppers) - 1)


def level_of(living: Iterable[int]) -> int:
    """The level the table counts for a party with members at ``living``
    levels: the second-lowest living member's (the one's, alone; 1, none)."""
    levels = sorted(living) or [1]
    return levels[min(1, len(levels) - 1)]


@dataclass(frozen=True)
class Costs:
    uppers: tuple[int, ...]  # the highest level of each band
    do_: dict[str, tuple[int, ...]]  # key -> turns of an outing, by band
    visits: dict[str, tuple[tuple[int, int], ...]]  # key -> the turns its food is packed for, by band: on Sosaria, off it
    outcomes: dict[str, tuple[dict[str, int], ...]]
    rates: tuple[int, ...]  # gold per 1000 turns, by band
    gates: dict[int, tuple[int, int, bool]]  # map -> (x, y, by sea)
    sea: int  # added to a trip to or from a place by sea
    whirlpool: int  # added to a trip to Ambrosia: the search for it at sea
    way_out: int  # added to a trip from inside Ambrosia to Sosaria, while no way to its way out is known
    per_level: int  # for each dungeon level, where the way below ground is not known
    fight_hp: tuple[int, ...]  # by dungeon level, from the top: what a fight there takes from the party, in hit points

    def _band(self, level: int) -> int:
        return band(self.uppers, level)

    def do(self, key: str, level: int) -> int:
        """The turns one outing of ``key`` takes a party at ``level``."""
        return self.do_[key][self._band(level)]

    def packed(self, key: str, level: int) -> tuple[int, int] | None:
        """The turns a party at ``level`` packs the food of a visit for, on
        Sosaria and off it, where one eats a quarter as much: more than
        ``do`` in most visits. None: its food goes by its turns in ``do``."""
        return self.visits[key][self._band(level)] if key in self.visits else None

    def outcome(self, key: str, level: int) -> dict[str, int]:
        """What it does to the party, as a median: ``gold``, ``food`` (all
        members) and ``hp`` (all members) changed, ``exp`` a member gains, and of 1000 outings how
        many left someone newly ``poisoned`` or ``died``, or a ``ship`` to board; ``healed`` is what
        it brings a party that is there to be healed, in hundredths of a
        member's HP summed over the members. ``fight`` and
        ``explore_dungeon`` carry their own ``exp``: do not add it to that of
        the raid they happened in."""
        return dict(self.outcomes[key][self._band(level)])

    def gold_turns(self, gold: float, level: int) -> float:
        """The turns to earn ``gold``, at the best a raid or a hunt pays there;
        no end of them for no end of gold."""
        turns = max(0, gold) * 1000 / self.rates[self._band(level)]
        return math.ceil(turns) if turns < math.inf else math.inf

    def price(self, item: str) -> int:
        """Gold for one of what is bought by the piece (entities/upkeep.py)."""
        return piece_prices()[item]

    def used(
        self, key: str, item: str, level: int, living: int, at: Spot, spot: Spot | None, walk: int | None = None,
        slow: int | None = None,
    ) -> int:  # fmt: skip
        """How many of ``item`` a party at ``at`` uses up that goes to buy it
        at ``spot`` on an outing of ``key``: those the outing uses (its
        outcome), and of food what the walk eats and the grocer's one each
        (entities/upkeep). A party in the shop's town already makes no visit
        to a town: it uses what the counter alone does, and its walk is the
        town's, where one turn in four counts. ``walk``: its steps, as whoever asks knows them; with none, ``travel``'s.
        ``slow``: those of them off Sosaria, where one turn in four counts too; with none, ``leaving``'s."""
        there = at_the_counter(key, at, spot)
        used = -self.outcome(HERE if there else key, level).get(item, 0)
        if item != FOOD:
            return used
        if walk is None:
            walk = self.travel(at, spot) if spot else 0
        if slow is None:
            slow = self.leaving(at, spot)
        return used + living * rations_eaten(*((0, walk) if there else (walk - slow, slow))) + spare_rations(living)

    def leaving(self, a: Spot, b: Spot | None, below: int | None = None) -> int:
        """The steps of ``travel`` that are spent off Sosaria before the walk
        over it: from inside Ambrosia to a spot off it, the way to its way
        out, as whoever walks it knows (``below``: with the way in a dungeon
        to the spot, which eats the same), and with none the table's figure.
        They eat a quarter of the food."""
        if b is None or a.map_id != AMBROSIA or b.map_id == AMBROSIA:
            return 0
        return self.way_out if below is None else below

    def gate(self, spot: Spot) -> tuple[int, int]:
        """Where the spot's map opens on Sosaria; a Sosaria spot is its own."""
        if spot.map_id == SOSARIA:
            return (spot.x, spot.y)
        x, y, _sea = self.gates[spot.map_id]
        return (x, y)

    def travel(self, a: Spot, b: Spot, below: int | None = None, over: int | None = None) -> int:
        """Steps between two spots: inside one map the walk there; otherwise
        the wrapped distance between their gates, plus the sea surcharge if
        either place is reached only by ship or moongate, plus the search for
        the whirlpool on the way to Ambrosia, plus the way below ground at each;
        from inside Ambrosia, the way to its way out too. ``below``: the turns of that way, out of the dungeon
        the one is in and into the other's, or between the two in one, as
        whoever walks it knows (View.below), and so the sail to Ambrosia's way
        out. With none, a guess: so many steps for each dungeon level, and
        the table's figure for Ambrosia. ``over``: the turns over Sosaria by
        moongate, for a party that would take one (View.over), in the place of
        the distance and the surcharge."""
        to_ambrosia = a.map_id != AMBROSIA and self.gate(b) == self.gates[AMBROSIA][:2]  # its way in: the Book's whirlpool, the loop's first waypoint
        search = self.whirlpool if to_ambrosia else 0
        if a.map_id == b.map_id:
            if a.map_id == SOSARIA:
                return (_wrapped(a, b) if over is None else over) + search
            return abs(a.x - b.x) + abs(a.y - b.y) + self.per_level * abs(a.z - b.z) if below is None else below
        by_sea = any(self.gates[s.map_id][2] for s in (a, b) if s.map_id != SOSARIA)
        steps = _wrapped(Spot(SOSARIA, *self.gate(a)), Spot(SOSARIA, *self.gate(b))) + (self.sea if by_sea else 0)
        guess = self.per_level * (a.z + b.z) + self.leaving(a, b)
        return (steps if over is None else over) + search + (guess if below is None else below)

    def at_least(self, a: Spot, b: Spot, moongates: Iterable[Spot]) -> int:
        """No way between the two takes fewer steps, and none has to be worked
        out for it: ``travel`` as the crow flies, below ground too, or no
        further over Sosaria than into the nearest of its ``moongates``."""
        if a.map_id == b.map_id != SOSARIA:
            return self.travel(a, b, abs(a.z - b.z) + _across(a.x, b.x) + _across(a.y, b.y))
        door = Spot(SOSARIA, *self.gate(a))
        over = min((_wrapped(door, Spot(SOSARIA, *self.gate(b))), *(_wrapped(door, g) + 1 for g in moongates)))
        return self.travel(a, b, a.z + b.z, over)


def _across(a: int, b: int) -> int:
    """The steps from the one column or row of a dungeon's level to the other: its edges meet."""
    return min((a - b) % DUNGEON_SIZE, (b - a) % DUNGEON_SIZE)


def _wrapped(a: Spot, b: Spot) -> int:
    return sosaria_steps((a.x, a.y), (b.x, b.y))


def _names(where: str, said: Iterable[str], known: Iterable[str], asked: Iterable[str] = ()) -> None:
    """Every name ``said`` is ``known``, and every one ``asked`` for is said."""
    said, known = list(said), list(known)
    for name in said:
        if name not in known:
            raise ValueError(f"the cost table, {where}: unknown name {name!r}")
    for name in asked:
        if name not in said:
            raise ValueError(f"the cost table, {where}: {name!r} is missing")


def read(path: Path | None = None) -> dict[str, Any]:
    """The table's data as the file has it; ValueError says where a slip is."""
    data: dict[str, Any] = tomllib.loads((path or DEFAULT_PATH).read_text(encoding="utf-8"))
    _names("its top", data, _PARTS, _PARTS)
    bands = data["bands"]
    for key, rows in data["errands"].items():
        _names(key, rows, bands, bands)
        for label, row in rows.items():
            # An errand with no turns is a rest: its length is the game's.
            asked = {f for f in ("turns", "packed") if any(f in other for other in rows.values())}
            _names(f"{key} at {label}", row, ("turns", "counted", "packed", *EFFECTS), asked)
    _names("gold_per_1000_turns", data["gold_per_1000_turns"], bands, bands)
    _names("travel", data["travel"], _TRAVEL, _TRAVEL)
    for number, gate in data["gates"].items():
        _names(f"gate {number}", gate, ("x", "y", "sea"), ("x", "y", "sea"))
    return data


def load(path: Path | None = None) -> Costs:
    data = read(path)
    bands, errands, travel = data["bands"], data["errands"], data["travel"]
    return Costs(
        uppers=tuple(int(b.split("-")[1]) for b in bands),
        do_={k: tuple(rows[b]["turns"] for b in bands) for k, rows in errands.items() if "turns" in rows[bands[0]]},
        visits={k: tuple(tuple(rows[b]["packed"]) for b in bands) for k, rows in errands.items() if "packed" in rows[bands[0]]},
        outcomes={k: tuple({f: rows[b].get(f, 0) for f in EFFECTS} for b in bands) for k, rows in errands.items()},
        rates=tuple(data["gold_per_1000_turns"][b] for b in bands),
        gates={int(m): (g["x"], g["y"], g["sea"]) for m, g in data["gates"].items()},
        sea=travel["sea"],
        whirlpool=travel["whirlpool"],
        way_out=travel["way_out"],
        per_level=travel["level"],
        fight_hp=tuple(travel["fight_hp"]),
    )
