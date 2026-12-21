"""The party as the planner sees it: plain numbers, no game objects.

A ``Test`` names one measure and a bar to reach; ``measure`` says whether a
``View`` reaches it, ``shortfall`` how many units it still lacks.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field, replace
from typing import Any, Callable, NamedTuple

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Spell, Status
from py_exodus.combat.magic import SANCTU_HEAL
from py_exodus.entities import risk
from py_exodus.entities.character import MARK_SLOTS
from py_exodus.entities.gear import SMITH_KINDS
from py_exodus.entities.party import HEAL_EVERY
from py_exodus.entities.upkeep import CURE, FOOD, POISON, STATUS_WORDS, bill, fee, healer_prices, hp_at
from py_exodus.entities.upkeep import kept_for_the_dead, lacking

MARKS = MARK_SLOTS  # their names
CARDS = ("love", "sol", "moons", "death")
#: What the party can notice happening to it (``View.signals``).
SIGNALS = ("chest", "in_reach", "shut_in", "dark")
#: The dangers in sight a way may run into (``View.tolls``): the shots on
#: the walk to the chest in sight, and the trap of that chest opened by hand.
TOLLS = ("chest_walk", "chest_trap")

DUNGEONS = range(MAP_NAME_TO_ID["PERINIAN"], MAP_NAME_TO_ID["TIME"] + 1)  # their maps


class Spot(NamedTuple):
    map_id: int
    x: int
    y: int
    z: int = 0


def no_trips(way: str, spot: Spot | None) -> float:
    return 0  # nothing is known of any trip: none costs anything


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
    can_open: bool = False  # can cast the chest spell, APPAR UNEM, once rested
    mp_a_turn: int = 1  # magic regained a turn of rest (entities/party mana_a_tick)
    marks: frozenset[str] = frozenset()
    exotics: bool = False
    stats_short: int = 0


@dataclass(frozen=True)
class View:
    """``ship``: the party has a ship it can go back to, whether it is aboard
    or has left it moored. ``kitted``: nobody living could use a better piece
    of what the living carry. ``spares``: the smiths, "weapons" or "armour",
    who would buy something nobody then wants. ``buys``: the smiths at whom
    the gold beyond ``kept`` buys one of the living a better piece."""

    members: tuple[Member, ...]
    gold: int = 0
    torches: int = 0
    keys: int = 0
    gems: int = 0
    cards: frozenset[str] = frozenset()
    ship: bool = False
    kitted: bool = True
    spares: frozenset[str] = frozenset()
    buys: frozenset[str] = frozenset()
    at: Spot = Spot(0, 0, 0)
    signals: frozenset[str] = frozenset()
    #: What each danger in sight (``TOLLS``) may cost the party, in gold, by
    #: the game's odds as it stands now (entities/risk.py); none: nothing.
    tolls: dict[str, int] = field(default_factory=dict)
    #: What a way's trip to ``spot`` may cost the party, in gold, by the
    #: same rule: the shots on the walk over Sosaria, and below ground the
    #: traps and gremlins on the way there, as far as the party knows it.
    #: No end of gold: it knows no way there. It
    #: is asked for, not held: only whoever walks knows the way.
    trips: Callable[[str, Spot | None], float] = field(default=no_trips, compare=False)
    done: frozenset[str] = frozenset()
    #: Rations a visit to the nearest grocer uses up till the party holds what
    #: it buys there: part of the grocer's bill. The planner's figure, set as
    #: it looks (quest/costs ``used``).
    food_used: int = 0
    #: Food each to last the hunt that earns gold when nothing else does: the
    #: planner's figure too (the pack of the last resort that may be lacking);
    #: 0 for a party that may not hunt, near death.
    hunt_food: int = 0

    @property
    def living(self) -> int:
        return sum(m.alive for m in self.members)


@dataclass(frozen=True)
class Test:
    __test__ = False  # not a pytest class

    measure: str
    at_least: int = 1
    who: str = "party"


def _pct(part: int, whole: int) -> int:
    return 100 if whole <= 0 else 100 * part // whole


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
    "can_open": lambda m, n: int(m.alive and m.can_open),
    "open_mp": lambda m, n: _able(m, m.can_open),
    "healers_mp": _healers_mp,
    "mp_pct": lambda m, n: _pct(m.mp, m.max_mp),
}

def share_would_bring(view: View) -> int:
    """Rations the hungriest of the living would gain if all the party
    carries, the dead included, were shared out evenly."""
    living = [m.food for m in view.members if m.alive]
    return sum(m.food for m in view.members) // len(living) - min(living) if living else 0


def worth(view: View, risks: tuple[str, ...], stake: int) -> bool:
    """Whether the dangers named, at what they may cost the party in all,
    are worth ``stake`` gold: the risk rule (entities/risk.py)."""
    return risk.worth(sum(view.tolls.get(name, 0) for name in risks), stake)


def unmet(view: View, danger: Test) -> int:
    """What a danger costs, in gold, if nothing is done about it: every
    member short of its test dies, or stays dead. The risk rule's prices: a
    raising or a recall for each, and the game if no living member is left."""
    short = [m for m in view.members if _member_value(m, danger.measure, danger.at_least) < danger.at_least]
    short = [m for m in short if m.alive or danger.who != "living"]
    left = sum(m.alive for m in view.members) - sum(m.alive for m in short)
    return risk.sure(sum(fee(_status(m)) if not m.alive else fee("dead") for m in short), not left)


def kept(members: tuple[Member, ...]) -> int:
    """The gold that is not spent on gear or stock: ``kept_for_the_dead``."""
    return kept_for_the_dead(map(_status, members))


def _status(m: Member) -> str:
    """As the game names it, where it is the healer's business."""
    return STATUS_WORDS[Status.ASHES if m.ashes else Status.DEAD if not m.alive else Status.GOOD]


def too_poor(view: View) -> bool:
    """Someone is dead, and there is not the gold to raise any of them."""
    fees = [fee(_status(m)) for m in view.members if not m.alive]
    return bool(fees) and view.gold < min(fees)


def stranded(view: View, food: int) -> bool:
    """The party can neither rest nor pay for what a rest wants (``food``
    each, and nobody poisoned), and has no magic in hand for a heal. A cure
    it can cast costs it nothing. The food costs the grocer's bill
    (entities/upkeep ``bill``). A party short of the food to last a hunt
    whose gold reaches that much is not stranded either: it buys what its
    gold reaches, and hunts for the rest. Food to share out first is the
    tree's gate, ``shared``."""
    living = [m for m in view.members if m.alive]
    if any(m.can_heal and m.mp >= Spell.SANCTU.cost for m in living) or _rest_bill(view, food) <= view.gold:
        return False
    hunt = sum(max(0, view.hunt_food - m.food) for m in living)
    return not hunt or bill(FOOD, hunt, view.food_used) > view.gold


def _rest_bill(view: View, food: int) -> int:
    """Gold for what a rest wants and the party lacks: ``food`` each, and a
    cure it cannot cast."""
    living = [m for m in view.members if m.alive]
    pays = any(m.poisoned for m in living) and not any(m.can_cure and m.mp >= Spell.ALCORT.cost for m in living)
    short = sum(max(0, food - m.food) for m in living)
    return (bill(FOOD, short, view.food_used) if short else 0) + healer_prices()[CURE] * pays


def no_chest_spell(view: View, food: int) -> bool:
    """Nobody living can cast the chest spell now, nor after a rest the
    party can afford (``food`` each, and nobody poisoned): nobody ever can,
    or the casters are out of magic and the rest is out of reach (the user,
    2026-12-19: starving, the best at it opens the chest by hand)."""
    casters = [m for m in view.members if m.alive and m.can_open]
    spent = not any(m.mp >= Spell.APPAR_UNEM.cost for m in casters)
    return spent and (not casters or _rest_bill(view, food) > view.gold)


# Party measures: (view, at_least) -> units.
_PARTY: dict[str, Callable[[View, int], int]] = {
    "gold": lambda v, n: v.gold,
    "rations": lambda v, n: sum(m.food for m in v.members),  # the dead's too
    "torches": lambda v, n: v.torches,
    "keys": lambda v, n: v.keys,
    "gems": lambda v, n: v.gems,
    "ship": lambda v, n: int(v.ship),
    # The bar is the tree's line share_gain: food is uneven while an equal
    # share would bring the hungriest that much.
    "uneven_food": lambda v, n: share_would_bring(v),
    "shared": lambda v, n: n * (share_would_bring(v) < n),
    "stranded": lambda v, n: n * stranded(v, n),  # the bar is the food a rest wants
    "no_chest_spell": lambda v, n: n * no_chest_spell(v, n),  # the bar is the food a rest wants
    "too_poor": lambda v, n: int(too_poor(v)),
    "near_death": lambda v, n: n * any(m.alive and _pct(m.hp, m.max_hp) < n for m in v.members),
    "kitted": lambda v, n: int(v.kitted),
    "sold_out": lambda v, n: int(not v.spares),
    # With someone dead the party goes into no dungeon, but may be in one.
    "out_of_reach": lambda v, n: int("in_reach" not in v.signals),
    "opened": lambda v, n: int("chest" not in v.signals),
    "chest_seen": lambda v, n: int("chest" in v.signals),
    "dungeon_open": lambda v, n: int(v.at.map_id in DUNGEONS or all(m.alive for m in v.members)),
    "in_town": lambda v, n: int(v.at.map_id != SOSARIA and v.at.map_id not in DUNGEONS),  # or a castle
}

#: Who of the members a test asks for: how many may fall short.
WHO_SLACK = {"everyone": 0, "living": 0, "all_but_one": 1, "all_but_two": 2}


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


def _party_value(view: View, name: str, at_least: int) -> int | None:
    pre = _prefixed(name)
    if pre:
        head, tail = pre
        if head == "card":
            if tail not in CARDS:
                raise KeyError(name)
            return int(tail in view.cards)
        if head in ("spares", "outfitted") and tail not in SMITH_KINDS:
            raise KeyError(name)
        if head == "spares":
            return int(tail in view.spares)
        if head == "outfitted":  # the gold buys nobody anything better there
            return int(tail not in view.buys)
        if head == "done":
            return int(tail in view.done)
        if head in ("in_map", "off_map"):  # inside that map, by its name, or not
            if tail not in MAP_NAME_TO_ID:
                raise KeyError(name)
            return int((view.at.map_id == MAP_NAME_TO_ID[tail]) == (head == "in_map"))
    if name in _PARTY:
        return _PARTY[name](view, at_least)
    return None


def _is_member_measure(name: str) -> bool:
    return name in _MEMBER or name.startswith("mark:")


def gap(member: Any, test: Test) -> int:
    """What one member lacks of a per-member bar (entities/upkeep ``lacking``)."""
    return lacking(_member_value(member, test.measure, test.at_least), test.at_least)


def shortfall(view: View, test: Test) -> int:
    """Units still missing. For ``everyone`` and ``living`` they are summed
    over members; ``all_but_N`` leaves out the N furthest behind; ``any``
    takes the member closest to the bar."""
    if not _is_member_measure(test.measure):
        value = _party_value(view, test.measure, test.at_least)
        if value is None:
            raise KeyError(test.measure)
        return max(0, test.at_least - value)
    if test.who == "party":
        raise ValueError(f"{test.measure!r} is per member: say who")
    if test.who not in WHO_SLACK and test.who != "any":
        raise ValueError(f"unknown who {test.who!r}")
    members = view.members
    if test.who == "living":
        members = tuple(m for m in members if m.alive)
    gaps = sorted(gap(m, test) for m in members)
    if test.who == "any":
        return gaps[0] if gaps else test.at_least
    slack = WHO_SLACK[test.who]
    return sum(gaps[: max(0, len(gaps) - slack)])


def bar_reached(view: View, test: Test, low: int, high: int, units: int) -> int:
    """The highest bar from ``low`` to ``high`` that ``units`` more would
    bring the party to; ``low`` if not even that."""
    while low < high:
        mid = (low + high + 1) // 2
        short = shortfall(view, Test(test.measure, mid, test.who))
        low, high = (mid, high) if short <= units else (low, mid - 1)
    return low


def heads(view: View, test: Test) -> int:
    """How many of the living fall short of the bar."""
    return sum(m.alive and _member_value(m, test.measure, test.at_least) < test.at_least for m in view.members)


def measure(view: View, test: Test) -> bool:
    return shortfall(view, test) == 0


def rest_turns(view: View, test: Test) -> float:
    """Turns on Sosaria a rest takes till ``test`` is met, at the game's
    rates (Party.age_chars): the living heal a point of HP every
    ``HEAL_EVERY`` turns and gain ``mp_a_turn`` magic every turn. Off
    Sosaria the turns are four times as many and eat the same food. No end
    of them, if even the longest rest would not meet it: the hands refuse
    that rest at once (hands/field_jobs, "no magic")."""
    def rested(turns: int) -> View:
        def grown(m: Member) -> Member:
            hp, mp = m.hp + turns // HEAL_EVERY, m.mp + turns * m.mp_a_turn
            return replace(m, hp=min(m.max_hp, hp), mp=min(m.max_mp, mp))

        return replace(view, members=tuple(grown(m) if m.alive else m for m in view.members))

    longest = max((HEAL_EVERY * m.max_hp + m.max_mp for m in view.members if m.alive), default=0)
    turns = bisect_left(range(longest + 1), True, key=lambda turns: measure(rested(turns), test))
    return turns if turns <= longest else math.inf


def heal_magic(view: View, test: Test) -> int:
    """The magic a cast that heals packs for ``test``, a percent of the living's
    HP: while a healer holds one SANCTU, what it holds (it casts what it can);
    else the heals' that bring them there (average rolls), up to the best's cap."""
    living = [m for m in view.members if m.alive]
    hp = sum(max(0, hp_at(test.at_least, m.max_hp, m.poisoned) - m.hp) for m in living)
    heals = max(1, math.ceil(2 * hp / sum(SANCTU_HEAL)))
    healers = [m for m in living if m.can_heal]
    top, now = max((m.max_mp for m in healers), default=0), max((m.mp for m in healers), default=0)
    bar = min(heals * Spell.SANCTU.cost, top)
    return max(Spell.SANCTU.cost, min(bar, now) if now >= Spell.SANCTU.cost else bar)


def check(test: Test) -> None:
    """Raise what ``measure`` would, without a party: KeyError for an unknown
    measure, ValueError for a bad ``who``."""
    measure(View(members=(Member(level=1, hp=1, max_hp=1, mp=0, max_mp=0, food=0),)), test)
