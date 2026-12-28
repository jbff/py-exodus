"""The party as the planner sees it: plain numbers, no game objects.

A ``Test`` names one measure and a bar to reach; ``measure`` says whether a
``View`` reaches it, ``shortfall`` how many units it still lacks.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Callable, NamedTuple

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Spell, Status
from py_exodus.combat.magic import PRAYER_HEALS, healing_spells
from py_exodus.entities import risk
from py_exodus.entities.character import MARK_SLOTS, max_hp_at
from py_exodus.entities.gear import SMITH_KINDS
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, HEAL_EVERY, POISON_HURT
from py_exodus.entities.upkeep import POISON, STATUS_WORDS, equal_share, fee, hp_at, lacking, time_stops

MARKS = MARK_SLOTS  # their names
CARDS = ("love", "sol", "moons", "death")
EXOTIC_KINDS = ("weapon", "armour")  # as special_commands.DIGS has their sites
#: What the party can notice happening to it (``View.signals``).
SIGNALS = ("chest", "in_reach", "hunted", "dark", "on_isle", "gate", "shooter", "under_fire")
#: The dangers in sight a way may run into (``View.tolls``): the shots on
#: the walk to the chest in sight and in the turn that opens it, and the trap of that chest opened by hand.
TOLLS = ("chest_walk", "chest_trap")

DUNGEONS = range(MAP_NAME_TO_ID["PERINIAN"], MAP_NAME_TO_ID["TIME"] + 1)  # their maps
AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
#: The places a party can't just walk out of: the Castle of Death, and Dawn,
#: where after the fight the guards hunt it, and only the errand there stops time.
CASTLE = MAP_NAME_TO_ID["EXODUS"]
HOLDS = (CASTLE, MAP_NAME_TO_ID["DAWN"])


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
    ready_to_rise: int = 0  # the levels Lord British would raise them now
    held_back: bool = False  # has earned a level, and wants the Mark of Kings for it
    gold: int = 0
    armed: bool = False  # holds a weapon
    armoured: bool = False
    can_heal: bool = False
    can_heal_well: bool = False  # SANCTU MANI too
    can_cure: bool = False
    can_raise: bool = False
    can_stop: bool = False  # has the magic in hand for the spell that stops time, ALTAIR
    can_open: bool = False  # can cast the chest spell, APPAR UNEM, once rested
    mp_a_turn: int = 1  # magic regained a turn of rest (entities/party mana_a_tick)
    marks: frozenset[str] = frozenset()
    exotics: frozenset[str] = frozenset()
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
    powders: int = 0  # each stops time once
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
    #: What a way's trip to ``spot`` may cost the party, in gold, by the same
    #: rule: the shots on the walk over Sosaria, and below ground the traps and
    #: gremlins on the way there, as far as the party knows it; no end of gold:
    #: it knows none. Asked for, not held: only whoever walks knows the way.
    trips: Callable[[str, Spot | None], float] = field(default=no_trips, compare=False)
    #: The turns of the way to ``spot`` that are spent below ground, out of
    #: the dungeon the party is in and into the spot's; None: there are none,
    #: or no such way is known. And ``over``: those of the walk over Sosaria
    #: by moongate, its wait too; None: by no gate. Asked for as ``trips`` is.
    below: Callable[[Spot | None], int | None] = field(default=lambda spot: None, compare=False)
    #: ``over`` is told the kind of spot it is, as two kinds may share a square.
    over: Callable[[Spot | None, str | None], int | None] = field(default=lambda spot, kind: None, compare=False)
    #: The levels of the dungeon behind the door ``spot``, of its top
    #: ``depth`` (None: all), whose plan is not known. Asked for as ``trips`` is.
    unmapped: Callable[[Spot | None, int | None], int] = field(default=lambda spot, depth: 0, compare=False)
    #: The food each of the living loses to the gremlins the party knows on
    #: the ways of a visit that ``does`` that there. Asked for as ``unmapped`` is.
    robbed: Callable[[str, Spot | None, int | None], int] = field(default=lambda does, spot, depth: 0, compare=False)
    #: The steps of a visit that ``does`` that, through the door ``spot``, to the
    #: chests known in its top ``depth`` levels, and how many those are; None:
    #: it is no visit for the chests, or as long as the cost table has it. Asked for as ``unmapped`` is.
    haul: Callable[[str, Spot | None, int | None], tuple[int, int] | None] = field(
        default=lambda does, spot, depth: None, compare=False
    )
    #: Whether the living hold the food for a step through a moongate and the
    #: way home after it. Asked for as ``trips`` is.
    fed_for_gate: Callable[[], bool] = field(default=lambda: False, compare=False)
    done: frozenset[str] = frozenset()

    @property
    def hp_gain(self) -> float:
        """What the levels due would add to each member's max HP, in percent
        of what it is, all members' together."""
        return sum(100 * (max_hp_at(m.level + m.ready_to_rise) - max_hp_at(m.level)) / m.max_hp for m in self.members)

    @property
    def living(self) -> int:
        return sum(m.alive for m in self.members)


@dataclass(frozen=True)
class Test:
    __test__ = False  # not a pytest class

    measure: str
    at_least: int = 1
    who: str = "party"
    said: str = field(default="", compare=False, repr=False)  # as the tree's file has it, for a slip


def _pct(part: int, whole: int) -> int:
    return 100 if whole <= 0 else 100 * part // whole


def _able(m: Member, can: bool) -> int:
    return m.mp if m.alive and can else 0


def _full_mp(m: Member, at_least: int) -> int:
    """A smaller pool than the bar need only be full, and one of none is."""
    return max(at_least, m.mp) if m.mp >= min(at_least, m.max_mp) else m.mp


# Per-member measures: (member, at_least) -> units.
_MEMBER: dict[str, Callable[[Member, int], int]] = {
    "level": lambda m, n: m.level,
    "max_hp": lambda m, n: m.max_hp,
    "hp": lambda m, n: m.hp,
    "hp_pct": lambda m, n: _pct(m.hp, m.max_hp),
    "heal_pct": lambda m, n: _pct(m.hp, m.max_hp) + POISON * m.poisoned,
    "lasts": lambda m, n: _pct(m.hp, m.max_hp) + POISON if m.poisoned else 100,
    "food": lambda m, n: m.food,
    "alive": lambda m, n: int(m.alive),
    "body": lambda m, n: int(not m.alive and not m.ashes),
    "cured": lambda m, n: int(not m.poisoned),
    "armed": lambda m, n: int(m.armed),
    "armoured": lambda m, n: int(m.armoured),
    "stats": lambda m, n: int(m.stats_short == 0),
    "rise_seen": lambda m, n: m.ready_to_rise,
    "level_seen": lambda m, n: m.level + m.ready_to_rise,
    "risen": lambda m, n: int(not m.ready_to_rise),
    "held_back": lambda m, n: int(m.held_back),
    "can_heal": lambda m, n: int(m.alive and m.can_heal),
    "can_cure": lambda m, n: int(m.alive and m.can_cure),
    "can_raise": lambda m, n: int(m.alive and m.can_raise),
    "heal_mp": lambda m, n: _able(m, m.can_heal),
    "cure_mp": lambda m, n: _able(m, m.can_cure),
    "raise_mp": lambda m, n: _able(m, m.can_raise),
    "can_open": lambda m, n: int(m.alive and m.can_open),
    "open_mp": lambda m, n: _able(m, m.can_open),
    "full_mp": _full_mp,
    "mp_pct": lambda m, n: _pct(m.mp, m.max_mp),
}

def magic_to_set_out(view: View, walk: int) -> int:
    """The magic with which all the living are full of it after ``walk`` steps
    of Sosaria: a turn there brings back what four do below."""
    return max((m.max_mp - walk * m.mp_a_turn for m in view.members if m.alive), default=0)


def share_would_bring(view: View) -> int:
    """Rations the hungriest of the living would gain if all the party
    carries, the dead included, were shared out evenly."""
    living = [m.food for m in view.members if m.alive]
    return equal_share((m.food for m in view.members), len(living)) - min(living) if living else 0


def shared_out(view: View) -> View:
    """The party once all the food it carries is shared out evenly among the living."""
    living = sum(m.alive for m in view.members)
    each = equal_share((m.food for m in view.members), living) if living else 0
    return replace(view, members=tuple(replace(m, food=each if m.alive else 0) for m in view.members))


def at_stake(view: View, way: Any) -> int:
    """The gold one outing of the way puts at risk: its own ``stakes``, and
    the dangers it names, at what they may cost the party in all."""
    return way.stakes + sum(view.tolls.get(name, 0) for name in way.risks)


def worth(view: View, way: Any, brings: int) -> bool:
    """Whether ``brings`` gold is worth that: the risk rule (entities/risk.py)."""
    return risk.worth(at_stake(view, way), brings)


def unmet(view: View, danger: Test) -> int:
    """What a danger costs, in gold, if nothing is done about it: every
    member short of its test dies, or stays dead. The risk rule's prices: a
    raising or a recall for each, and the game if no living member is left."""
    short = [m for m in view.members if _member_value(m, danger.measure, danger.at_least) < danger.at_least]
    short = [m for m in short if m.alive or danger.who != "living"]
    left = sum(m.alive for m in view.members) - sum(m.alive for m in short)
    return risk.sure(sum(fee(_status(m)) if not m.alive else fee("dead") for m in short), not left)


def kept(members: tuple[Member, ...]) -> int:
    """The gold that is not spent on gear or stock: to bring back each of the dead: the healer's fees."""
    return sum(fee(_status(m)) for m in members if not m.alive)


def _status(m: Member) -> str:
    """As the game names it, where it is the healer's business."""
    return STATUS_WORDS[Status.ASHES if m.ashes else Status.DEAD if not m.alive else Status.GOOD]


def too_poor(view: View) -> bool:
    """Someone is dead, and there is not the gold to raise any of them."""
    fees = [fee(_status(m)) for m in view.members if not m.alive]
    return bool(fees) and view.gold < min(fees)


def by_hand(view: View, food: int) -> bool:
    """Whether a chest may be opened by hand. Below ground always (the user,
    2026-12-25): magic comes back every fourth turn there, and what a trap may
    cost is weighed by the risk rule (the toll ``chest_trap``). Else when
    nobody living can cast the chest spell now, nor rest for its magic as
    the party stands: nobody ever can, or the casters are out of magic and
    someone is poisoned or under the starving line, ``food`` (the user,
    2026-12-19: starving, the best at it opens the chest by hand), or dead
    with not the gold to raise them (the user, 2026-12-26)."""
    if view.at.map_id in DUNGEONS:
        return True
    living = [m for m in view.members if m.alive]
    casters = [m for m in living if m.can_open]
    if any(m.mp >= Spell.APPAR_UNEM.cost for m in casters):
        return False
    return not casters or too_poor(view) or any(m.poisoned or m.food < food for m in living)


def _in_town(view: View) -> bool:
    """In a town or in Lord British's castle."""
    return view.at.map_id not in (SOSARIA, AMBROSIA, CASTLE, *DUNGEONS)


def _poison_waits(view: View, near_death: int) -> bool:
    """Somebody living has a pool deep enough for the cure (ALCORT), and it
    is cast later: in a dungeon, on the way out; elsewhere, once the magic
    for it has come back on the way (it is not rested for, the user,
    2026-12-28), if by then the poison has brought nobody ``near_death``."""
    casters = [m for m in view.members if m.alive and m.can_cure]
    if not casters or view.at.map_id in HOLDS:
        return False
    if view.at.map_id in DUNGEONS:
        return True
    turns = min(math.ceil((Spell.ALCORT.cost - m.mp) / m.mp_a_turn) for m in casters)
    poisoned = [m for m in view.members if m.alive and m.poisoned]
    return turns > 0 and all(_pct(m.hp - POISON_HURT * turns, m.max_hp) >= near_death for m in poisoned)


# Party measures: (view, at_least) -> units.
_PARTY: dict[str, Callable[[View, int], int]] = {
    "gold": lambda v, n: v.gold,
    "rations": lambda v, n: sum(m.food for m in v.members),  # the dead's too
    "torches": lambda v, n: v.torches,
    "keys": lambda v, n: v.keys,
    "gems": lambda v, n: v.gems,
    "time_stops": lambda v, n: time_stops((v.powders,), (m.alive and m.can_stop for m in v.members)),
    "ship": lambda v, n: int(v.ship),
    # The bar is the tree's line share_gain: food is uneven while an equal
    # share would bring the hungriest that much.
    "uneven_food": lambda v, n: share_would_bring(v),
    "shared": lambda v, n: n * (share_would_bring(v) < n),
    "by_hand": lambda v, n: n * by_hand(v, n),  # the bar is the starving line
    "too_poor": lambda v, n: int(too_poor(v)),
    "fed_for_gate": lambda v, n: int(v.fed_for_gate()),
    "no_heal": lambda v, n: int(not any(m.alive and _able(m, m.can_heal) >= Spell.SANCTU.cost for m in v.members)),
    "near_death": lambda v, n: n * any(m.alive and _pct(m.hp, m.max_hp) < n for m in v.members),
    "kitted": lambda v, n: int(v.kitted),
    "sold_out": lambda v, n: int(not v.spares),
    # With someone dead the party goes into no dungeon, but may be in one.
    "out_of_reach": lambda v, n: int("in_reach" not in v.signals),
    # In a town no turn of Sosaria goes by, so its whirlpool takes no ship.
    "ashore": lambda v, n: int("on_isle" not in v.signals or _in_town(v)),
    "opened": lambda v, n: int("chest" not in v.signals),
    "chest_seen": lambda v, n: int("chest" in v.signals),
    "dungeon_open": lambda v, n: int(v.at.map_id in DUNGEONS or all(m.alive for m in v.members)),
    "in_town": lambda v, n: int(_in_town(v)),
    "held_in": lambda v, n: int(v.at.map_id in HOLDS),
    "poison_waits": lambda v, n: n * _poison_waits(v, n),  # the bar is near death
    "free_to_cure": lambda v, n: n * (v.at.map_id not in HOLDS and not _poison_waits(v, n)),
    "free_to_go": lambda v, n: int(v.at.map_id not in HOLDS),
    # Who knows the way to Exodus goes on: one living member can win (the user, 2026-12-24).
    "free_to_raise": lambda v, n: int(v.at.map_id not in HOLDS or v.at.map_id == CASTLE and "castle_plan" not in v.done),
}

#: Who of the members a test asks for: how many may fall short.
WHO_SLACK = {"everyone": 0, "living": 0, "all_but_one": 1, "all_but_two": 2}


def _prefixed(name: str) -> tuple[str, str] | None:
    head, sep, tail = name.partition(":")
    return (head, tail) if sep else None


def _member_value(m: Member, name: str, at_least: int) -> int:
    pre = _prefixed(name)
    if pre and pre[0] in ("mark", "exotic"):
        known, has = (MARKS, m.marks) if pre[0] == "mark" else (EXOTIC_KINDS, m.exotics)
        if pre[1] not in known:
            raise KeyError(name)
        return int(pre[1] in has)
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
    if name in _PARTY:
        return _PARTY[name](view, at_least)
    return None


def _is_member_measure(name: str) -> bool:
    return name in _MEMBER or name.startswith(("mark:", "exotic:"))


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
    # Of a member's measure nothing else in the view counts.
    return _members_rest(view.members, test) if _is_member_measure(test.measure) else _rest(view, test)


@lru_cache(maxsize=256)
def _members_rest(members: tuple[Member, ...], test: Test) -> float:
    """Worked out once for the party as it is: a rest is weighed many times."""
    return _rest(View(members), test)


def _rest(view: View, test: Test) -> float:
    def rested(turns: int) -> View:
        def grown(m: Member) -> Member:
            hp, mp = m.hp + turns // HEAL_EVERY, m.mp + turns * m.mp_a_turn
            return replace(m, hp=min(m.max_hp, hp), mp=min(m.max_mp, mp))

        return replace(view, members=tuple(grown(m) if m.alive else m for m in view.members))

    longest = max((HEAL_EVERY * m.max_hp + m.max_mp for m in view.members if m.alive), default=0)
    turns = bisect_left(range(longest + 1), True, key=lambda turns: measure(rested(turns), test))
    return turns if turns <= longest else math.inf


def _magic_left(lacks: list[tuple[int, int]], magic: float, known: list[Spell]) -> float | None:
    """What is left of ``magic`` after the heals of members who lack so many
    hit points of the bar, and of their most: each the spell the hands would
    cast (combat/magic ``healing_spells``) of those ``known``, at its average
    roll. None if it doesn't pay for them all."""
    for short, gone in lacks:
        while short > 0:
            spell = next((s for s in healing_spells(gone) if s in known and s.cost <= magic), None)
            if not spell:
                return None
            heals = sum(PRAYER_HEALS[spell]) // 2
            magic, short, gone = magic - spell.cost, short - heals, gone - heals
    return magic


def _heals(view: View, test: Test) -> tuple[Member | None, list[Spell], list[tuple[int, int]]]:
    """For a cast that heals to ``test``: the healer who can hold the most
    magic, the spells they could ever cast, and what each of the living lacks."""
    living = [m for m in view.members if m.alive]
    healer = max((m for m in living if m.can_heal), key=lambda m: (m.max_mp, m.can_heal_well), default=None)
    known = [s for s in PRAYER_HEALS if healer and s.cost <= healer.max_mp and (healer.can_heal_well or s is Spell.SANCTU)]
    return healer, known, [(hp_at(test.at_least, m.max_hp, m.poisoned) - m.hp, m.max_hp - m.hp) for m in living]


def heal_magic(view: View, test: Test) -> int:
    """The magic a cast that heals packs for ``test``, a percent of the living's
    HP: while a healer holds one SANCTU, what it holds (it casts what it can);
    else the heals' that bring them there (average rolls), up to the best's cap."""
    healer, known, lacks = _heals(view, test)
    top, now = healer.max_mp if healer else 0, max((m.mp for m in view.members if m.alive and m.can_heal), default=0)
    some = range(Spell.SANCTU.cost, top, Spell.SANCTU.cost)
    bar = next((magic for magic in some if _magic_left(lacks, magic, known) is not None), top)
    return max(Spell.SANCTU.cost, min(bar, now) if now >= Spell.SANCTU.cost else bar)


def refill_turns(view: View, test: Test) -> int:
    """Turns on Sosaria that bring back the magic the heals to ``test`` take
    beyond what the best healer holds as they begin: what it has now, or what
    the first rest brings (``heal_magic``), which is priced as that rest."""
    return _members_refill(view.members, test)


@lru_cache(maxsize=256)
def _members_refill(members: tuple[Member, ...], test: Test) -> int:
    """Worked out once for the party as it is, as ``_members_rest``."""
    view = View(members)
    healer, known, lacks = _heals(view, test)
    if not known:
        return 0
    endless = sum(gone for _, gone in lacks) * max(s.cost for s in known)  # more than they could take
    magic = endless - _magic_left(lacks, endless, known)
    return math.ceil(max(0, magic - max(healer.mp, heal_magic(view, test))) / healer.mp_a_turn)


def chest_refill(view: View, chests: int) -> int:
    """Turns that age the party which bring back the magic the chest spell
    takes for so many ``chests``, but for what whoever casts it lacks for the
    first: that is a rest's, and priced as one."""
    cost = Spell.APPAR_UNEM.cost
    casters = [(min(m.mp, cost), m.mp_a_turn) for m in view.members if m.alive and m.can_open]
    if not casters:
        return 0
    held, a_turn = max(casters)
    return math.ceil((chests * cost - (cost - held)) / a_turn)


def poison_takes(view: View, outside: int, inside: int) -> int:
    """The percent of their most HP the poison takes from the poisoned, the
    most any of them loses, in ``outside`` turns on Sosaria and ``inside``
    anywhere else, at the game's rates (Party.age_chars); and ``POISON``,
    which every bar of a heal takes off for them (entities/upkeep ``hp_at``)."""
    hurt = POISON_HURT * (outside + -(-inside // AGE_EVERY_OFF_SOSARIA))
    return max((-(-100 * hurt // m.max_hp) + POISON for m in view.members if m.alive and m.poisoned), default=0)


def check(test: Test) -> None:
    """Raise what ``measure`` would, without a party: KeyError for an unknown
    measure, ValueError for a bad ``who``."""
    measure(View(members=(Member(level=1, hp=1, max_hp=1, mp=0, max_mp=0, food=0),)), test)
