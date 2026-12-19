"""An order, what a job may answer to it, and what every job shares: the
going in, and giving up on what the game refuses.
"""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.quest.view import Spot

TRIES = 2  # at what the game may refuse without a word the hands can see


@dataclass
class Order:
    """What the planner wants done. ``memory`` is the job's own: what it must
    remember and can't see, as plain data, so it can be saved at any time.
    The hands note there that it has ``fought``, and the cast job that it
    has ``cast``. ``starving``,
    ``spare`` and ``stock`` are the quest tree's, for the jobs that need
    them."""

    does: str
    need: str  # what it is done for, as the quest tree names it
    spot: Spot | None  # None: where the party stands
    amount: int = 0
    shop: str = ""  # its kind: "grocer", "guild", "weapons", "armour", "healer"
    memory: dict[str, Any] = field(default_factory=dict)
    starving: int = 0  # food each: under it the living starve
    spare: int = 0  # percent bought beyond the amount, to be eaten on the way
    stock: int = 0  # what each is stocked up to, when the shop is visited anyway
    #: The places the planner knows of the kind the order is done at: the
    #: hunt shares its ground with the towns near its own.
    places: tuple[Spot, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "spot": self.spot and list(self.spot), "places": [list(p) for p in self.places]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Order:
        """What an order no longer has is dropped."""
        places = tuple(Spot(*p) for p in data.get("places", ()))
        kept = {k: v for k, v in data.items() if k in {f.name for f in fields(cls)}}
        return cls(**{**kept, "spot": data["spot"] and Spot(*data["spot"]), "places": places})


@dataclass(frozen=True)
class Walk:
    """Go to the nearest of these squares."""

    map_id: int
    goals: tuple[Square, ...]
    meet: bool = False  # wait there for someone
    off: frozenset[Square] = frozenset()  # never stepped on
    wary: frozenset[Square] = frozenset()  # a step counts ten
    trip: str = ""  # only so a walk can be another with the same goals: a new Go, new patience


Next = Walk | Do | Done | Failed


def attempt(order: Order, part: Do, why: str = "refused") -> Do | Failed:
    """The command; or why not, if it has been tried often enough."""
    tries = order.memory.get("tries", {})
    return part if tries.get(part.trial, 0) < TRIES else Failed(why)


def forget_served(order: Order, lacking: Collection[str]) -> None:
    """A trial for a member counts no more once what was lacking is not:
    only those in ``lacking`` are kept. A trial is for a member when its
    name has " for " in it ("<what> for <whom>"); the others are left."""
    tries = order.memory.get("tries", {})
    for trial in [t for t in tries if " for " in t and t not in lacking]:
        del tries[trial]


def enter(order: Order, sight: Sight, chart: Chart) -> Walk | Do | Failed | None:
    """Into the order's town or castle, from Sosaria or from another one; or
    out to Sosaria. None: the party is there."""
    if sight.map_id == order.spot.map_id:
        order.memory.get("tries", {}).pop("enter", None)
        return None
    if sight.place == "town":
        return Walk(sight.map_id, chart.ways_out())
    gates = chart.ways_in(order.spot.map_id)
    if sight.map_id == SOSARIA and (sight.x, sight.y) in gates:
        return attempt(order, Do("e", trial="enter"), "shut")
    return Walk(SOSARIA, gates)
