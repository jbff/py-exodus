"""The party as the planner sees it: plain numbers, no game objects.

A ``Test`` names one measure and a bar to reach; ``measure`` says whether a
``View`` reaches it, ``shortfall`` how many units it still lacks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, NamedTuple

MARKS = ("kings", "fire", "force", "snake")
CARDS = ("love", "sol", "moons", "death")
SMITHS = ("weapons", "armour")  # by the kind of their shop
#: What the party can notice happening to it (``View.signals``).
SIGNALS = ("under_fire", "pinned", "shut_in", "dark")

DUNGEONS = range(14, 21)  # their maps


class Spot(NamedTuple):
    map_id: int
    x: int
    y: int
    z: int = 0


@dataclass(frozen=True)
class Member:
    level: int
    hp: int
    max_hp: int
    mp: int
    max_mp: int
    food: int
    alive: bool = True
    ashes: bool = False  # not alive, and past a resurrection
    poisoned: bool = False
    ready_to_rise: bool = False
    held_back: bool = False  # has earned a level, and wants the Mark of Kings for it
    gold: int = 0
    armed: bool = False  # holds a weapon
    armoured: bool = False
    can_heal: bool = False
    can_cure: bool = False
    can_raise: bool = False
    marks: frozenset[str] = frozenset()
    exotics: bool = False
    stats_short: int = 0


@dataclass(frozen=True)
class View:
    """``ship``: the party has a ship it can go back to, whether it is aboard
    or has left it moored. ``kitted``: nobody living could use a better piece
    of what the living carry. ``spares``: the smiths, "weapons" or "armour",
    who would buy something nobody then wants."""

    members: tuple[Member, ...]
    gold: int = 0
    torches: int = 0
    keys: int = 0
    gems: int = 0
    cards: frozenset[str] = frozenset()
    ship: bool = False
    kitted: bool = True
    spares: frozenset[str] = frozenset()
    at: Spot = Spot(0, 0, 0)
    signals: frozenset[str] = frozenset()
    done: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Test:
    __test__ = False  # not a pytest class

    measure: str
    at_least: int = 1
    who: str = "party"


def _pct(part: int, whole: int) -> int:
    return 100 if whole <= 0 else 100 * part // whole


#: Points of the percentage a poisoned member may be short of it: the poison
#: takes a hit point again before the others are served.
POISON = 10


def _able(m: Member, can: bool) -> int:
    return m.mp if m.alive and can else 0


def _healers_mp(m: Member, at_least: int) -> int:
    """A member who cannot heal, or whose pool is small, never shuts the
    party out: they count as meeting the bar."""
    if not (m.alive and m.can_heal) or m.mp >= min(at_least, m.max_mp):
        return max(at_least, m.mp)
    return m.mp


# Per-member measures: (member, at_least) -> units.
_MEMBER: dict[str, Callable[[Member, int], int]] = {
    "level": lambda m, n: m.level,
    "max_hp": lambda m, n: m.max_hp,
    "hp_pct": lambda m, n: _pct(m.hp, m.max_hp),
    "heal_pct": lambda m, n: _pct(m.hp, m.max_hp) + POISON * m.poisoned,
    "mp": lambda m, n: m.mp,
    "food": lambda m, n: m.food,
    "alive": lambda m, n: int(m.alive),
    "body": lambda m, n: int(not m.alive and not m.ashes),
    "cured": lambda m, n: int(not m.poisoned),
    "exotics": lambda m, n: int(m.exotics),
    "armed": lambda m, n: int(m.armed),
    "armoured": lambda m, n: int(m.armoured),
    "purse": lambda m, n: m.gold if m.alive else 0,
    "stats": lambda m, n: int(m.stats_short == 0),
    "rise_seen": lambda m, n: int(m.ready_to_rise),
    "held_back": lambda m, n: int(m.held_back),
    "risen": lambda m, n: int(not m.ready_to_rise),
    "can_heal": lambda m, n: int(m.alive and m.can_heal),
    "can_cure": lambda m, n: int(m.alive and m.can_cure),
    "can_raise": lambda m, n: int(m.alive and m.can_raise),
    "heal_mp": lambda m, n: _able(m, m.can_heal),
    "cure_mp": lambda m, n: _able(m, m.can_cure),
    "raise_mp": lambda m, n: _able(m, m.can_raise),
    "healers_mp": _healers_mp,
    "mp_pct": lambda m, n: _pct(m.mp, m.max_mp),
}

#: Food is uneven while an equal share would bring the hungriest this much.
SHARE_GAIN = 10


def share_gain(view: View) -> int:
    """Rations the hungriest of the living would gain if all the party
    carries, the dead included, were shared out evenly. None, if the dead are
    to keep theirs."""
    living = [m.food for m in view.members if m.alive]
    if not living or kept_for_dead(view):
        return 0
    return sum(m.food for m in view.members) // len(living) - min(living)


#: What the healer takes for a raising, and for a recall from ashes.
RAISING, RECALL = 500, 900


def too_poor(view: View) -> bool:
    """Someone is dead, and there is not the gold to raise any of them."""
    fees = [RECALL if m.ashes else RAISING for m in view.members if not m.alive]
    return bool(fees) and view.gold < min(fees)


def fed_dead(view: View) -> bool:
    """The dead carry about what an equal share for everyone would give them."""
    dead = [m.food for m in view.members if not m.alive]
    share = sum(m.food for m in view.members) // len(view.members)
    return not dead or share - min(dead) < SHARE_GAIN


#: What a rest wants: this much food each, and nobody poisoned, at this much
#: gold a cure. (Food costs 1.)
STRANDED_FOOD, STRANDED_CURE = 25, 100
#: The magic one heal and one cure take.
STRANDED_HEAL_MP, STRANDED_CURE_MP = 10, 35


def kept_for_dead(view: View) -> bool:
    """The dead have been given what a rest wants, or one less, as sharing may
    leave it, and there is the gold to raise one of them. It is not taken back,
    and no more is bought for them, while the living have something to eat."""
    dead = [m.food for m in view.members if not m.alive]
    given = bool(dead) and min(dead) >= STRANDED_FOOD - 1 and fed_dead(view)
    return given and not too_poor(view) and min((m.food for m in view.members if m.alive), default=0) >= SHARE_GAIN


def rations(view: View) -> int:
    """What the party carries, the dead included. With food kept for the dead
    it counts as enough for all, whatever the living have eaten since."""
    carried = sum(m.food for m in view.members)
    return max(carried, STRANDED_FOOD * len(view.members)) if kept_for_dead(view) else carried


def stranded(view: View) -> bool:
    """The party can neither rest nor pay for what a rest wants, has no food
    to share out and no magic in hand for a heal. A cure it can cast costs it
    nothing."""
    living = [m for m in view.members if m.alive]
    if share_gain(view) >= SHARE_GAIN or any(m.can_heal and m.mp >= STRANDED_HEAL_MP for m in living):
        return False
    pays = any(m.poisoned for m in living) and not any(m.can_cure and m.mp >= STRANDED_CURE_MP for m in living)
    return sum(max(0, STRANDED_FOOD - m.food) for m in living) + STRANDED_CURE * pays > view.gold


# Party measures: view -> units.
_PARTY: dict[str, Callable[[View], int]] = {
    "gold": lambda v: v.gold,
    "rations": rations,
    "torches": lambda v: v.torches,
    "keys": lambda v: v.keys,
    "gems": lambda v: v.gems,
    "ship": lambda v: int(v.ship),
    "uneven_food": lambda v: int(share_gain(v) >= SHARE_GAIN),
    "shared": lambda v: int(share_gain(v) < SHARE_GAIN),
    "stranded": lambda v: int(stranded(v)),
    "too_poor": lambda v: int(too_poor(v)),
    "fed_dead": lambda v: int(fed_dead(v)),
    "none_kept": lambda v: int(not kept_for_dead(v)),
    "kitted": lambda v: int(v.kitted),
    "sold_out": lambda v: int(not v.spares),
    # With someone dead the party goes into no dungeon, but may be in one.
    "dungeon_open": lambda v: int(v.at.map_id in DUNGEONS or all(m.alive for m in v.members)),
}

_WHO_SLACK = {"everyone": 0, "living": 0, "all_but_one": 1, "all_but_two": 2}


def _prefixed(name: str) -> tuple[str, str] | None:
    head, sep, tail = name.partition(":")
    return (head, tail) if sep else None


def _member_value(m: Member, name: str, at_least: int) -> int:
    pre = _prefixed(name)
    if pre and pre[0] == "mark":
        if pre[1] not in MARKS:
            raise KeyError(name)
        return int(pre[1] in m.marks)
    return _MEMBER[name](m, at_least)


def _party_value(view: View, name: str) -> int | None:
    pre = _prefixed(name)
    if pre:
        head, tail = pre
        if head == "card":
            if tail not in CARDS:
                raise KeyError(name)
            return int(tail in view.cards)
        if head == "spares":
            if tail not in SMITHS:
                raise KeyError(name)
            return int(tail in view.spares)
        if head == "done":
            return int(tail in view.done)
        if head in ("in_map", "off_map") and tail.isdecimal():  # inside that map, or not
            return int((view.at.map_id == int(tail)) == (head == "in_map"))
    if name in _PARTY:
        return _PARTY[name](view)
    return None


def _is_member_measure(name: str) -> bool:
    return name in _MEMBER or name.startswith("mark:")


def shortfall(view: View, test: Test) -> int:
    """Units still missing. For ``everyone`` and ``living`` they are summed
    over members; ``all_but_N`` leaves out the N furthest behind; ``any``
    takes the member closest to the bar."""
    if not _is_member_measure(test.measure):
        value = _party_value(view, test.measure)
        if value is None:
            raise KeyError(test.measure)
        return max(0, test.at_least - value)
    if test.who == "party":
        raise ValueError(f"{test.measure!r} is per member: say who")
    if test.who not in _WHO_SLACK and test.who != "any":
        raise ValueError(f"unknown who {test.who!r}")
    members = view.members
    if test.who == "living":
        members = tuple(m for m in members if m.alive)
    gaps = sorted(
        max(0, test.at_least - _member_value(m, test.measure, test.at_least)) for m in members
    )
    if test.who == "any":
        return gaps[0] if gaps else test.at_least
    slack = _WHO_SLACK[test.who]
    return sum(gaps[: max(0, len(gaps) - slack)])


def heads(view: View, test: Test) -> int:
    """How many of the living fall short of the bar."""
    return sum(m.alive and _member_value(m, test.measure, test.at_least) < test.at_least for m in view.members)


def measure(view: View, test: Test) -> bool:
    return shortfall(view, test) == 0


def check(test: Test) -> None:
    """Raise what ``measure`` would, without a party: KeyError for an unknown
    measure, ValueError for a bad ``who``."""
    measure(View(members=(Member(level=1, hp=1, max_hp=1, mp=0, max_mp=0, food=0),)), test)
