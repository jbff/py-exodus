"""An order, what a job may answer to it, and what every job shares: the
going in, and giving up on what the game refuses.
"""
from __future__ import annotations

from collections.abc import Collection
from copy import deepcopy
from dataclasses import dataclass, field, fields
from typing import Any

from py_exodus.hands import below
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.quest.view import Spot
from py_exodus.world.map import DungeonMap

TRIES = 2  # at what the game may refuse without a word the hands can see
#: Of an order, what the hands keep as the Book has it at each look.
_OF_THE_BOOK = ("sites", "grounds", "towns", "bribes", "no_talk", "looked", "looked_now", "unheard", "lines", "guards")


@dataclass
class Order:
    """What the planner wants done. ``memory`` is the job's own: what it must
    remember and can't see, as plain data, so it can be saved at any time.
    The hands note there that it has ``fought``, the cast job that it has
    ``cast``, and the hunt and the engagement where they last saw the
    monsters they walk to, ``prey_seen``. ``starving``,
    ``spare``, ``depth``, ``prey``, ``region`` and ``taster`` are the quest tree's, for
    the jobs that need them. Two notes a job may leave there for the pen
    (player/pen.py), which writes the Book: ``no_more``, the place it is for
    has no more to tell; ``found``, what it found out by doing, each as
    [kind, map, x, y, level]. ``sites`` the hands keep as the Book has them
    at each look: the moongates' sites known by now, each [number, x, y];
    ``grounds``, where on Sosaria each hunting circuit known begins;
    and so ``towns``: where on Sosaria a town or a castle is entered that is a
    shelter (Book.towns); ``bribes``: whether it has heard of bribes;
    ``no_talk``: who in the town the party is in has been heard, or has come at it to fight; ``looked``, the squares of it that have been in
    sight, and ``looked_now``, on this visit; ``unheard``, of each who is still to be talked to there, where
    they were first seen and whether to look there; and ``guards``, each
    guard there it knows of (known.py), as [number, tile, x, y]. These
    are not saved with it: they are given anew at the next look."""

    does: str
    need: str  # what it is done for, as the quest tree names it
    spot: Spot | None  # None: where the party stands
    amount: int = 0
    shop: str = ""  # its kind: "grocer", "guild", "weapons", "armour", "healer"
    memory: dict[str, Any] = field(default_factory=dict)
    also: list[list] = field(default_factory=list)  # [need, amount] of what else is bought there, once in the town
    starving: int = 0  # food each: under it the living starve
    spare: int = 0  # percent bought beyond the amount, to be eaten on the way
    depth: int = DungeonMap.levels  # the levels of a dungeon a raid or an exploration walks, from the top
    prey: int = 0  # gold: the shots a hunt walks up to its prey through may cost no more
    region: int = 0  # squares across each part of Sosaria that is looked over as one
    taster: int = 0  # percent of their most HP: over it, the fittest tastes a fountain of no known kind
    #: What the Book holds that the jobs read: by Card, each shrine of
    #: Ambrosia it knows which; the Cards in the order the Time Lord told; and
    #: the word to yell past the Great Earth Serpent, empty till it is heard.
    shrines: dict[str, list[int]] = field(default_factory=dict)
    cards: list[str] = field(default_factory=list)
    word: str = ""
    sites: list[list[int]] = field(default_factory=list)
    grounds: frozenset[Square] = frozenset()
    towns: frozenset[Square] = frozenset()
    shy: bool = False  # two shots could kill a member, and a shooter is in sight: it is no prey
    bribes: bool = False
    no_talk: list[int] = field(default_factory=list)
    looked: frozenset[Square] = frozenset()
    looked_now: frozenset[Square] = frozenset()
    unheard: dict[int, tuple[Square, bool]] = field(default_factory=dict)
    lines: frozenset[int] = frozenset()
    guards: list[list] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        kept = {f.name: getattr(self, f.name) for f in fields(self) if f.name not in _OF_THE_BOOK}
        return {**deepcopy(kept), "spot": self.spot and list(self.spot)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Order:
        """What an order no longer has is dropped."""
        kept = {k: v for k, v in data.items() if k in {f.name for f in fields(cls)}}
        return cls(**{**kept, "spot": data["spot"] and Spot(*data["spot"])})


@dataclass(frozen=True)
class Walk:
    """Go to the nearest of these squares."""

    map_id: int
    goals: tuple[Square, ...] | tuple[below.Goal, ...]  # in a dungeon each with its level
    meet: bool = False  # wait there for someone
    off: frozenset[Square] = frozenset()  # never stepped on
    wary: frozenset[Square] = frozenset()  # a step counts route._WARY
    prey: frozenset[Square] = frozenset()  # monsters it goes up to: their shots are no cost on the way
    trip: str = ""  # only so a walk can be another with the same goals: a new Go, new patience
    depth: int = DungeonMap.levels  # in a dungeon: the levels it keeps to, from the top
    instead: Walk | Do | None = None  # with no way there, this: so what it is after has the turns to come to it
    skips: tuple[str, ...] = ()  # with no way there, the job passes these over: its memory has them as "passed"
    stay: int = 0  # a walk it comes straight back from: the turns it takes at the goal. Then no ship is left for the whirlpool (go.ship_lost)


Next = Walk | Do | Done | Failed


def attempt(order: Order, part: Do, why: str = "refused") -> Do | Failed:
    """The command; or why not, if it has been tried often enough."""
    tries = order.memory.get("tries", {})
    return part if tries.get(part.trial, 0) < TRIES else Failed(why)


def forget_served(order: Order, lacking: Collection[str], kind: str = " for ") -> None:
    """A trial counts no more once what was lacking is not: of its ``kind``,
    told by what its name has in it, only those in ``lacking`` are kept. One
    for a member is "<what> for <whom>"."""
    tries = order.memory.get("tries", {})
    for trial in [t for t in tries if kind in t and t not in lacking]:
        del tries[trial]


def enter(order: Order, sight: Sight, chart: Chart, place: int | None = None) -> Walk | Do | Failed | None:
    """Into the order's town, castle or dungeon (or the map ``place``), from
    Sosaria or from another one, by its way out first (look_round.way_out);
    or out to Sosaria. None: the party is there."""
    place = order.spot.map_id if place is None else place
    if sight.map_id == place:
        order.memory.get("tries", {}).pop("enter", None)
        return None
    if sight.place == "dungeon":
        return Walk(sight.map_id, below.way_out(chart.levels, sight.map_id))
    if sight.map_id != SOSARIA:
        from py_exodus.hands import look_round  # it walks by these very orders

        return look_round.way_out(order, sight, chart)
    gates = chart.ways_in(place)
    if sight.map_id == SOSARIA and (sight.x, sight.y) in gates:
        return attempt(order, Do("e", trial="enter"), "shut")
    return Walk(SOSARIA, gates)


def onto(order: Order, sight: Sight, chart: Chart) -> Walk | Do | Failed | None:
    """Onto the order's spot, on its map (``enter``). None: the party stands on it."""
    at = order.spot.x, order.spot.y
    return enter(order, sight, chart) or (None if (sight.x, sight.y) == at else Walk(order.spot.map_id, (at,)))
