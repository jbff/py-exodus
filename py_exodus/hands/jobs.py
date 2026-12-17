"""The jobs. Each looks at the picture, reads its own list from the end, and
says what is next. It never says whether that is a good idea.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.go import KEYS
from py_exodus.quest.view import Spot

TRIES = 2  # at what the game may refuse without a word the hands can see


@dataclass
class Order:
    """What the planner wants done. ``memory`` is the job's own: what it must
    remember and can't see, as plain data, so it can be saved at any time."""

    does: str
    need: str  # what it is done for, as the quest tree names it
    spot: Spot
    amount: int = 0
    memory: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "spot": list(self.spot)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Order:
        return cls(**{**data, "spot": Spot(*data["spot"])})


@dataclass(frozen=True)
class Walk:
    """Go to the nearest of these squares."""

    map_id: int
    goals: tuple[Square, ...]


@dataclass(frozen=True)
class Do:
    """Give this command. A ``trial`` is one the game may refuse: the job
    counts it under that name."""

    key: str
    answers: tuple[tuple[str, str], ...] = ()
    trial: str = ""


Next = Walk | Do | Done | Failed


def what_next(order: Order, sight: Sight, chart: Chart) -> Next:
    """What the job wants done, on a map."""
    return JOBS[order.does](order, sight, chart)


def count(order: Order, part: Do, sight: Sight, chart: Chart) -> None:
    """The last key of a command is about to be pressed. It counts as tried if
    the job would still give it: nobody has been moved since its first key.
    Asking the job again is harmless: it notes only what this sight shows."""
    if not part.trial:
        return
    tries = order.memory.setdefault("tries", {})
    tries.pop("not taken", None)
    if what_next(order, sight, chart) == part:
        tries[part.trial] = tries.get(part.trial, 0) + 1


def not_taken(order: Order, part: Do, end: Done | Failed) -> Failed | None:
    """A command ended before its last key. If the game would not take it, and
    not for the first time in a row, the job has failed."""
    if not part.trial or end == Failed("interrupted"):
        return None
    tries = order.memory.setdefault("tries", {})
    tries["not taken"] = tries.get("not taken", 0) + 1
    if tries["not taken"] < TRIES:
        return None
    return end if isinstance(end, Failed) else Failed("no question")


def _see_lord_british(order: Order, sight: Sight, chart: Chart) -> Next:
    """Everyone he will raise is raised. ``order.spot`` is a square beside him."""
    if order.need == "learn":  # what he says of the Mark of Kings
        return Failed("not built")
    # By member and level: one who is raised is asked for afresh.
    rising = {f"{i}:{m.level}": str(i) for i, m in enumerate(sight.members, 1) if m.ready_to_rise}
    if not rising:
        return Done()
    tries = order.memory.get("tries", {})
    willing = [who for who in rising if tries.get(who, 0) < TRIES]
    if not willing:
        return Failed("refused")
    if sight.map_id != order.spot.map_id:
        order.memory.pop("he", None)  # a place is new at each visit
        return _enter(order, sight, chart)
    tries.pop("enter", None)

    he = next(([f.x, f.y] for f in sight.figures if f.lord_british), None)
    if he:
        order.memory["he"] = he
        direction = KEYS.get((he[0] - sight.x, he[1] - sight.y))
        if direction:
            who = willing[0]
            return Do("t", (("talk:member", rising[who]), ("talk:direction", direction)), trial=who)
    if "he" not in order.memory:
        return Walk(sight.map_id, ((order.spot.x, order.spot.y),))
    x, y = order.memory["he"]
    return Walk(sight.map_id, tuple((x + dx, y + dy) for dx, dy in KEYS))


def _enter(order: Order, sight: Sight, chart: Chart) -> Next:
    """Into the order's town or castle, from Sosaria or from another one."""
    if sight.place == "town":
        return Walk(sight.map_id, chart.ways_out())
    gates = chart.ways_in(order.spot.map_id)
    if sight.map_id == SOSARIA and (sight.x, sight.y) in gates:
        if order.memory.get("tries", {}).get("enter", 0) >= TRIES:
            return Failed("shut")
        return Do("e", trial="enter")
    return Walk(SOSARIA, gates)


JOBS: dict[str, Callable[[Order, Sight, Chart], Next]] = {
    "see_lord_british": _see_lord_british,
}
