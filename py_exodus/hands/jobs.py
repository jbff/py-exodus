"""The jobs. Each looks at the picture, reads its own list from the end, and
says what is next. It never says whether that is a good idea.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import Sight
from py_exodus.hands.go import KEYS, Done, Failed
from py_exodus.quest.view import Spot

ASKINGS = 2  # of Lord British, for one member's next level


@dataclass
class Order:
    """What the planner wants done. ``memory`` is the job's own: what it must
    remember and can't see, as plain data, so it can be saved at any time."""

    does: str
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


Next = Walk | Command | Done | Failed


def what_next(order: Order, sight: Sight, chart: Chart) -> Next:
    """To be asked only on a map, while the game waits for a command and none
    is running."""
    return _JOBS[order.does](order, sight, chart)


def _see_lord_british(order: Order, sight: Sight, chart: Chart) -> Next:
    """Everyone he will raise is raised. ``order.spot`` is a square beside him."""
    rising = {f"{i}:{m.level}": i for i, m in enumerate(sight.members, 1) if m.rising}
    if not rising:
        return Done()
    asked = order.memory.setdefault("asked", {})  # times, by member and level
    willing = [who for who in rising if asked.get(who, 0) < ASKINGS]
    if not willing:
        return Failed("refused")
    if sight.map_id != order.spot.map_id:
        return _enter(order.spot.map_id, sight, chart)

    he = next(([f.x, f.y] for f in sight.figures if f.lord_british), None)
    if he:
        order.memory["he"] = he
        direction = KEYS.get((he[0] - sight.x, he[1] - sight.y))
        if direction:
            who = willing[0]
            asked[who] = asked.get(who, 0) + 1
            return Command("t", {"talk:member": str(rising[who]), "talk:direction": direction})
    if "he" not in order.memory:
        return Walk(sight.map_id, ((order.spot.x, order.spot.y),))
    x, y = order.memory["he"]
    return Walk(sight.map_id, tuple((x + dx, y + dy) for dx, dy in KEYS))


def _enter(map_id: int, sight: Sight, chart: Chart) -> Next:
    """Into a town or castle of Sosaria's, from there or from another one."""
    if sight.place == "town":
        return Walk(sight.map_id, chart.ways_out())
    gates = chart.ways_in(map_id)
    if sight.map_id == SOSARIA and (sight.x, sight.y) in gates:
        return Command("e", {})
    return Walk(SOSARIA, gates)


_JOBS: dict[str, Callable[[Order, Sight, Chart], Next]] = {
    "see_lord_british": _see_lord_british,
}
