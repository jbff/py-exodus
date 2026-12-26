"""The game on paper: the planner plays a whole game and no key is pressed.

Each errand it names is carried out by the dice. What an outing costs and
brings comes from the cost table's medians, half as much again or half as
much; how the party ages, what things cost, who says what and where things
lie come from the game's own data and code. It tests choices, not fights: a
win here is no proof of a win in the game. Where no recording or rule says
how often a thing goes wrong the figure is a guess, and a harsh one: the
``paper`` part of ``assets/data/quest_costs.json``, and these:

* a walk takes up to half as many steps again as the map's distance;
* on the road the party earns half the experience exploring brings, and eats
  at its rate, as a key is not always a turn; so it does on errands whose food
  nobody recorded. A rest's keys are all turns, and it eats what turns eat;
* a ship comes from a hunt, as often as the cost table has it, and is never
  lost again (in 48 real games the whirlpool took 10 frigates of 122);
* an isle where one digs is known at sight for the Exotic it holds;
* the powders packed for Dawn's guards are used up at every visit, and no
  guard is bribed; the wizard in the way there is always got to and heard,
  whatever comes of the fight and of the one behind him;
* each risky outing leaves the magic, once, at any figure from none to what it
  was;
* a bad hurt leaves a member between 2 and 25 in 100 of the HP, and alive;
* a part of Sosaria is looked over whole or, 4 times in 10, not at all;
* whoever is raised has no HP, as in the game, and is healed next;
* a first trip to Ambrosia finds a shrine it looks for 6 times in 10, and
  opens a door or two in error each time.

The simulation holds the truth (``world``, a full notebook). In discovery the
planner's own notebook gets only what the party has seen or been told.
"""
from __future__ import annotations

import json
import random
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Any, Callable, Iterator, NamedTuple

from py_exodus.assets import MAP_ID_TO_LABEL, MAP_NAME_TO_ID, AssetManager
from py_exodus.combat.magic import PRAYER_HEALS, SURMANDUM_TAKES, healing_spells
from py_exodus.constants import MAX_PARTY_MEMBERS, SIZE, SOSARIA, TORCH_TURNS, ArmorType, Spell, Status, WeaponType, sosaria_offset
from py_exodus.entities.character import MARK_SLOTS
from py_exodus.entities.gear import SMITH_GEAR, SMITH_KINDS, best_first, settled, smith_prices
from py_exodus.entities.party import (
    AGE_EVERY_OFF_SOSARIA,
    FOOD_TENTHS_PER_RATION,
    HEAL_EVERY,
    POISON_HURT,
    STARVING_HURT,
    Party,
    mana_a_tick,
)
from py_exodus.entities.stat_targets import BUYING_ORDER, cure_points, cure_shares
from py_exodus.entities.upkeep import CURE, FOOD, HEAL, RAISE, RECALL, equal_share, healer_prices, hp_at, lacking
from py_exodus.entities.upkeep import LINE_SELLERS, lines_sold, rations_to_buy, spare_for_each, with_spare
from py_exodus.hands.chart import BESIDE
from py_exodus.quest import clues, costs, fill, tree
from py_exodus.quest.book import DIG_SITES, SPOT_KINDS, Book
from py_exodus.quest.from_game import better, equip, holders, stats_short, view_of
from py_exodus.quest.planner import LEARN, Errand, Planner
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import CARDS, DUNGEONS, Spot, Test, View, kept, shortfall
from py_exodus.screens.overworld import AMBROSIA_LANDING
from py_exodus.special_commands import do_dig, do_search
from py_exodus.world.dungeon import ENTRY_SQUARE
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonMap
from py_exodus.world.shrine import OFFERING_MOST, POINT, offer, shrine_stat

CASTLE, AMBROSIA, SNAKE, DAWN, YEW = (MAP_NAME_TO_ID[n] for n in ("EXODUS", "AMBROSIA", "SNAKE", "DAWN", "YEW"))
LEG = 30  # squares walked between two looks at the party
PARTS = 4  # an outing is looked at as often
#: Of the places reached by sea (the cost table's by_sea), those a moongate
#: leads to (the clue survey, section 4); the rest take a ship.
BY_GATE = (MAP_NAME_TO_ID["DEVIL"], MAP_NAME_TO_ID["TIME"], SNAKE)
#: Keys to a shrine's doors beyond the one for the way out; all four take 4.
DOORS = {"love": 0, "sol": 0, "death": 2, "moons": 3}
ALL_DOORS = 4
LEVELS = DungeonMap.levels
#: How deep a raid goes, by band: where the party is when it is interrupted.
RAIDED = (0, 1, 3, 7)

Steps = Iterator[int]  # an outing under way: steps gone by; it returns how it ended


@dataclass(frozen=True)
class Line:
    """One stretch of one errand: how things stood as it set out, and how it
    ended: done, failed, interrupted or wiped."""

    steps: int
    way: str
    need: str
    why: str
    level: int
    gold: int
    alive: int
    result: str
    spot: Spot | None = None
    place: str = ""
    took: int = 0
    note: str = ""  # what came of it


@dataclass
class Log:
    won: bool = False
    wiped: bool = False
    steps: int = 0
    lines: list[Line] = field(default_factory=list)


class Person(NamedTuple):
    facts: tuple[str, ...]
    locked: bool  # behind a door that takes a key


@dataclass(frozen=True)
class World:
    """What is true, whoever knows it."""

    book: Book  # all of it
    people: dict[int, tuple[Person, ...]]  # town -> all who can be spoken to, useful or not
    lines: dict[str, dict[int, tuple[str, ...]]]  # pub, oracle -> by price, facts
    writing: dict[tuple[int, int], tuple[str, ...]]  # dungeon, level -> facts
    places: tuple[tuple[str, Spot], ...]  # what can be found by exploring
    maps: dict[tuple[int, int], int]  # gate -> map
    behind: frozenset[Spot]  # shops behind a locked door


def facts_in(line: str) -> tuple[str, ...]:
    """Each fact the line tells, once, in the clue table's order."""
    return tuple(dict.fromkeys(f for _, facts in clues.read(line) for f in facts))


@cache
def world() -> World:
    assets = AssetManager()
    assets.load_definitions()
    book = fill.everything()
    shops = [s for kind in fill.SHOPS for s in book.spots(kind)]
    people, behind = {}, set()
    for portal in load_map(SOSARIA, assets).portals:
        mid = portal.dest_map_id
        if assets.map_defs[mid].map_type != "city" or mid in (CASTLE, DAWN):
            continue
        free, all_ = (chart.walks(mid, {(portal.start_x, portal.start_y)}) for chart in fill.towns())
        behind |= {s for s in shops if s.map_id == mid and (s.x, s.y) not in free}
        said = []
        for n in load_map(mid, assets).npcs:
            beside = {(n.x + dx, n.y + dy) for dx, dy in BESIDE}
            if n.tile_name != "lord_british" and beside & all_:
                said.append(Person(facts_in(n.conversation or ""), not beside & free))
        people[mid] = tuple(said)
    lines = {kind: {price: facts_in(line) for price, line in lines_sold(kind).items()} for kind in LINE_SELLERS}
    writing = {
        (mid, z): facts_in(text) if (mid, z) != (SNAKE, 3) else ()  # has a line and no writing
        for mid in DUNGEONS
        for z, text in enumerate(load_map(mid, assets).level_texts)
    }
    found = ("town", "dungeon", *DIG_SITES, "whirlpool", "castle", "serpent", "dawn")
    places = tuple((kind, s) for kind in found for s in book.spots(kind))
    gates = {(x, y): mid for mid, (x, y, _sea) in costs.load().gates.items()}
    return World(book, people, lines, writing, places, gates, frozenset(behind))


def told() -> set[str]:
    """Every fact someone or something in the game can teach."""
    w = world()
    said = [p.facts for ps in w.people.values() for p in ps]
    said += [facts for lines in w.lines.values() for facts in lines.values()]
    said += [*w.writing.values(), *(facts_in(line) for line in DAWN_LINES)]
    said += [facts_in("SEEK YE, THE MARK OF KINGS"), facts_in("YELL 'EVOCARE'"), facts_in(TIME_LORD)]
    return {f for facts in said for f in facts}


#: What the hands hear in Dawn: the wizard in the way, and the one behind him.
DAWN_LINES = BLOCKING, WIZARD = ("<DIG> CAREFULLY", Book.ISLES_SAID)
TIME_LORD = "WAY IS LOVE, SOL, MOONS & DEATH"


# --- rules the tests' helpers use as well ---
def units(view: View, test: Test, price: int) -> int:
    """How many are bought at the counter: up to the test's bar, as far as
    the gold goes."""
    return min(shortfall(view, test), view.gold // price)


def shared_out(food: list[int], living: list[int], rations: int = 0) -> list[int]:
    """The food of each after ``rations`` more, all of it handed round until
    the living have equal shares. The dead give what they carry."""
    held = [*food, rations]
    each = equal_share(held, len(living))
    over = sum(held) - each * len(living)
    return [each + (living.index(i) < over) if i in living else 0 for i in range(len(food))]


def points_given(short: list[int], points: int) -> list[int]:
    """Points bought for each who is short of some, the furthest short first."""
    given = [0] * len(short)
    for i in sorted(range(len(short)), key=lambda i: -short[i]):
        given[i] = min(short[i], points)
        points -= given[i]
    return given


def hidden(region: Spot, by_sea: bool) -> list[tuple[str, Spot]]:
    """What there is to find in that part of Sosaria, on foot or by ship (the
    two reached by moongate are seen from a ship)."""
    def sea(spot: Spot) -> bool:
        mid = world().maps.get((spot.x, spot.y))
        return spot in _isles() or mid in _by_sea()

    # The whirlpool is at sea and seen from the shore.
    return [
        (kind, s) for kind, s in world().places
        if (s.x // _region(), s.y // _region()) == (region.x // _region(), region.y // _region())
        and (kind != "whirlpool" and sea(s)) == by_sea
    ]  # fmt: skip


@cache
def _region() -> int:
    """Squares across each part of Sosaria the party looks over: the tree's."""
    return tree.load().region


# --- small things ---
def _toward(at: Spot, x: int, y: int, squares: int) -> Spot:
    """As many squares from ``at`` to (x, y), the short way round."""
    place = [at.x, at.y]
    for i, gap in enumerate(sosaria_offset((at.x, at.y), (x, y))):
        step = max(-squares, min(squares, gap))
        place[i] = (place[i] + step) % SIZE
        squares -= abs(step)
    return Spot(SOSARIA, *place)


def _then(walk: Iterator[int], outing: Iterator[int]) -> Iterator[int]:
    yield from walk
    return (yield from outing)


def _doors(visited: list[str]) -> int:
    """Keys used to get to all of them."""
    return min(ALL_DOORS, sum(DOORS[c] for c in visited))


@cache
def _in_dungeons() -> list[tuple[str, Spot]]:
    """The rods, fountains and the Time Lord."""
    book = world().book
    kinds = [k for k in SPOT_KINDS if k.startswith(("rod:", "fountain:")) or k == "time_lord"]
    return [(kind, spot) for kind in kinds for spot in book.spots(kind)]


@cache
def _castle_door() -> tuple[int, int]:
    """Where the party stands as it comes into the Castle of Death."""
    door = next(p for p in _sosaria().portals if p.dest_map_id == CASTLE)
    return door.start_x, door.start_y


@cache
def _by_sea() -> frozenset[int]:
    """The places reached by ship or moongate only."""
    return frozenset(mid for mid, (_x, _y, sea) in costs.load().gates.items() if sea)


@cache
def _isles() -> tuple[Spot, ...]:
    """The squares of Sosaria reached by ship only: the digs and the serpent."""
    return tuple(spot for kind in (*DIG_SITES, "serpent") for spot in world().book.spots(kind))


@cache
def _sosaria() -> Any:
    return load_map(SOSARIA, AssetManager())


def _short_of(m: Any, percent: int) -> bool:
    """A living member under ``percent`` of the HP, the poison's share taken
    off (entities/upkeep ``hp_at``): the healing the planner asks for."""
    return not m.is_disabled() and m.hp < hp_at(percent, m.max_hp, m.status == Status.POISONED)


def _name(spot: Spot | None) -> str:
    if spot is None:
        return ""
    mid = world().maps.get((spot.x, spot.y), SOSARIA) if spot.map_id == SOSARIA else spot.map_id
    if mid == AMBROSIA:
        return "the whirlpool"
    if mid == SOSARIA and (spot.x, spot.y) in DIG_SITES.values():
        return f"the isle at {spot.x},{spot.y}"
    if mid == SOSARIA:
        return f"about {spot.x},{spot.y}"
    level = f", level {spot.z + 1}" if spot.map_id in DUNGEONS else ""
    return MAP_ID_TO_LABEL[mid] + level


def _thing(kind: str, spot: Spot) -> str:
    """A find, in words."""
    head, _, tail = kind.partition(":")
    if kind in ("town", "dungeon", "castle", "dawn", "whirlpool", *DIG_SITES):
        return _name(spot)
    if kind in ("lord_british", "unasked"):
        return "Lord British"
    if kind == "circle":
        return "the Circle of Light"
    what = {"rod": f"the rod of {tail.title()}", "shrine": f"the shrine of {tail.title()}", "fountain": f"a fountain ({tail})",
            "serpent": "the silver snake", "time_lord": "the Time Lord", "armour": "an armourer", "weapons": "a weapon shop",
            "oracle": "an oracle"}.get(head, f"a {kind}")  # fmt: skip
    return what


@dataclass
class Trip:
    """An errand the party has set out on, held until it ends."""

    errand: Errand
    outing: Iterator[int]
    stood: Spot | None = None  # where it was interrupted
    there: bool = False  # past the walk there


class Game:
    """One game of a new ``party``. ``outing`` carries out one errand, a stretch at a time."""

    def __init__(self, seed: int, discovering: bool, party: Party) -> None:
        self.rng = random.Random(2 * seed + discovering)
        self.costs = costs.load()
        self.paper = json.loads(costs.DEFAULT_PATH.read_text(encoding="utf-8"))["paper"]
        self.planner = Planner(tree.load(), self.costs)
        self.party = party
        self.at = Spot(SOSARIA, self.party.x, self.party.y)
        self.clock = 0
        self.ship = self.passed = self.won = False
        self.light = 0  # turns left of the torch in hand; below 0 it is dark
        self.keys_to_leave_failed = 0
        self.book = fill.new() if discovering else fill.everything()
        self.notes: list[str] = []  # what the party has learned or lost, in order
        self._news = 0  # facts and spots new to the party
        self._unheard = {mid: list(people) for mid, people in world().people.items()}
        self._levels: set[tuple[int, int]] = set()  # dungeon levels explored
        self._trips: list[Trip] = []
        self._last = False  # the errand's last stretch: what is left takes no time
        self._through: set[int] = set()  # towns whose locked doors it has been through
        self._drips: dict[tuple, float] = defaultdict(float)
        self._isles: list[tuple[str, Spot]] = []  # digs seen, with no clue yet what they are for
        if discovering:
            castle, britain = world().book.spots("town")[:2]
            for spot in (castle, britain):
                self._found("town", spot)
            for kind in ("lord_british", "unasked"):
                self._found(kind, world().book.spots("lord_british")[0])
            self.notes.clear()

    # --- the party ---
    def view(self) -> View:
        dark = self.at.map_id in DUNGEONS and self.light < 0
        # The Castle's inside is taken for known: the paper game has no map of it.
        signals = frozenset(("dark",) if dark else ())
        view = view_of(self.party, self.at, signals, moored=self.ship, known=frozenset(("castle_plan",)))
        done = {"win"} if self.won else {"at_castle"} if self.passed and self._at_castle() else set()
        return replace(view, done=view.done | done, unmapped=self._unmapped)

    def _unmapped(self, spot: Spot | None, depth: int | None) -> int:
        """The levels of the dungeon behind the door ``spot``, of its top
        ``depth`` (None: all), not looked over yet: a gem is packed for each."""
        mid = world().maps.get((spot.x, spot.y)) if spot and spot.map_id == SOSARIA else None
        return sum((mid, z) not in self._levels for z in range(min(depth or LEVELS, LEVELS))) if mid in DUNGEONS else 0

    def _living(self) -> list[Any]:
        return [m for m in self.party.members if not m.is_disabled()]

    def _level(self) -> int:
        return costs.level_of(m.level for m in self._living())

    def _band(self) -> int:
        return self.costs._band(self._level())

    def _at_castle(self) -> bool:
        return self.at.map_id == CASTLE or self.costs.gate(self.at) == self.costs.gate(Spot(CASTLE, 0, 0))

    def _chance(self, per_thousand: float) -> bool:
        return self.rng.random() * 1000 < per_thousand

    def _drip(self, what: tuple, amount: float) -> int:
        """Whole units of what comes in fractions."""
        self._drips[what] += amount
        whole = int(self._drips[what])
        self._drips[what] -= whole
        return whole

    def _eat(self, m: Any, rations: float) -> None:
        if m.food > 0:
            m.food = max(0, m.food - self._drip((m.name, "food"), rations))
            m.food_tenths = FOOD_TENTHS_PER_RATION - 1  # what is left of the last ration

    def _age(self, steps: int) -> None:
        """Turns go by, as ``Party.age_chars`` has it: one in four counts
        anywhere but on Sosaria. Food is left to the cost table: a step is a
        key, and not every key is a turn. With none left, every tenth turn
        takes STARVING_HURT."""
        ticks = steps if self.at.map_id == SOSARIA else steps / AGE_EVERY_OFF_SOSARIA
        for m in self.party.members:
            m.mp = min(m.max_mp, m.mp + self._drip((m.name, "mp"), ticks * mana_a_tick(m.profession)))
            if m.is_disabled():
                continue
            if m.food <= 0:
                m.food_tenths -= self._drip((m.name, "starve"), ticks)
                while m.food_tenths < 0:
                    m.food_tenths += FOOD_TENTHS_PER_RATION
                    if m.apply_damage(STARVING_HURT, True) and m.is_disabled():
                        m.food_tenths = FOOD_TENTHS_PER_RATION - 1  # it stands still for the dead
            poison = self._drip((m.name, "poison"), POISON_HURT * ticks) if m.status == Status.POISONED else 0
            if poison:  # a blow of nothing would kill a member at 0 HP
                m.apply_damage(poison, True)
        if self.at.map_id in DUNGEONS:
            self.light -= steps

    def _hurt(self) -> None:
        """One member comes out of a fight with little left, but alive:
        ``died`` is the only figure that kills."""
        living = self._living()
        if living:
            m = self.rng.choice(living)
            m.hp = min(m.hp, max(1, int(m.max_hp * self.rng.uniform(0.02, 0.25))))
            self.notes.append(f"{m.name} badly hurt")

    def _die(self) -> None:
        """One member dies, and perhaps others with them."""
        living = self._living()
        self.rng.shuffle(living)
        for i, m in enumerate(living):
            if i == 0 or self._chance(self.paper["follows"]):
                m.hp, m.status = 0, Status.DEAD
                self.notes.append(f"{m.name} killed")

    def _risk(self, hurt: float, died: float, poisoned: float) -> None:
        if len(self._living()) < len(self.party.members):
            hurt, died = hurt * self.paper["weakened"], died * self.paper["weakened"]
        if self._chance(hurt):
            self._hurt()
        if self._chance(died):
            self._die()
        sound = [m for m in self._living() if m.status != Status.POISONED]
        if sound and self._chance(poisoned):
            m = self.rng.choice(sound)
            m.status = Status.POISONED
            self.notes.append(f"{m.name} poisoned")

    def _ration(self, key: str) -> float:
        """Food an outing changes, all members. Where it was only guessed at,
        and at none, they eat as on the road."""
        level = self._level()
        a_step = self.costs.outcome("explore", level)["food"] / self.costs.do("explore", level)
        return self.costs.outcome(key, level)["food"] or a_step * self.costs.do(key, level)

    def _work(self, key: str, parts: int = PARTS, pays: bool = True) -> Steps:
        """The outing itself, by the cost table, in ``parts``."""
        size = self.rng.uniform(0.5, 1.5)
        steps = max(1, round(self.costs.do(key, self._level()) * size))
        parts = min(parts, steps)
        row, band = self.costs.outcome(key, self._level()), self._band()
        risky = key in self.paper["risky"]
        food = self._ration(key)
        for i in range(parts):
            here = steps * (i + 1) // parts - steps * i // parts
            self._age(here)
            share = size / parts
            for m in self._living():
                self._eat(m, -food / MAX_PARTY_MEMBERS * share)
                m.award_xp(self._drip((m.name, "exp"), row["exp"] * share * self.rng.uniform(0.5, 1.5)))
                change = row["hp"] / MAX_PARTY_MEMBERS * share * self.rng.uniform(0.5, 1.5)
                m.hp = max(min(m.hp, 1), min(m.max_hp, m.hp + round(change)))
                if risky and i == 0:
                    m.mp = self.rng.randint(0, m.mp)
            if pays:
                self.party.gold += max(0, round(row["gold"] * share))
            if risky:
                died = max(row["died"], self.paper["died"][band])
                self._risk(self.paper["hurt"][band] / parts, died / parts, row["poisoned"] / parts)
            self._last = i == parts - 1
            yield here

    # --- the road ---
    def _passable(self, spot: Spot) -> bool:
        """Whether the party has what it takes to get there at all."""
        mid = world().maps.get((spot.x, spot.y)) if spot.map_id == SOSARIA else spot.map_id
        return self.ship or not (mid in _by_sea() - set(BY_GATE) or spot in _isles())

    def _walk(self, goal: Spot) -> Iterator[int]:
        """Go to ``goal``, by the gates; it returns whether it got there."""
        if self.at.map_id != SOSARIA and self.at.map_id != goal.map_id:
            by_sea = self.costs.gates[self.at.map_id][2]
            steps = 1 + self.costs.per_level * self.at.z
            self._age(steps)
            yield steps
            self.at = Spot(SOSARIA, *self.costs.gate(self.at))
        else:
            by_sea = False
        if self.at.map_id == SOSARIA:
            if not self._passable(goal):
                self.notes.append("no ship to get there")
                yield 10
                return False
            x, y = self.costs.gate(goal)
            mid = world().maps.get((x, y))
            by_sea = by_sea or (mid is not None and self.costs.gates[mid][2])
            if by_sea and (self.at.x, self.at.y) != (x, y):
                yield from self._road(self.costs.sea)
            while (self.at.x, self.at.y) != (x, y):
                before = self.at
                self.at = _toward(self.at, x, y, LEG)
                steps = round(self.costs.travel(before, self.at) * self.rng.uniform(1, 1.5))
                while steps > 0:  # the search for the whirlpool is many legs long
                    yield from self._road(min(steps, 2 * LEG))
                    steps -= 2 * LEG
        if self.at != goal:
            inside = self.at.map_id == goal.map_id
            here = self.at if inside else Spot(goal.map_id, goal.x, goal.y)
            self.at = goal
            steps = max(1, self.costs.travel(here, goal))
            self._age(steps)
            yield steps
        return True

    def _road(self, steps: int, resting: bool = False) -> Steps:
        """``steps`` on the way, or at rest, where each is a turn: they eat,
        and heal a little (one HP in ten turns), and something may happen.
        Off Sosaria the game ages the party only every 4th turn, so they eat
        and heal four times as slowly; in a town or castle nothing happens to
        them."""
        row, every = self.costs.outcome("explore", self._level()), self.costs.do("explore", self._level())
        slow = 1 if self.at.map_id == SOSARIA else AGE_EVERY_OFF_SOSARIA
        self._age(steps)
        for m in self._living():
            self._eat(m, (steps / FOOD_TENTHS_PER_RATION if resting else -row["food"] / MAX_PARTY_MEMBERS * steps / every) / slow)
            m.hp = min(m.max_hp, m.hp + self._drip((m.name, "hp"), steps / (HEAL_EVERY * slow)))
            m.award_xp(self._drip((m.name, "exp"), row["exp"] * steps / every / 2))
        share = steps / 100
        if self.at.map_id not in world().people:
            self._risk(self.paper["road_hurt"] * share, self.paper["road_died"] * share, row["poisoned"] * steps / every)
        yield steps

    # --- the notebook ---
    def _learn(self, facts: tuple[str, ...]) -> None:
        for fact in facts:
            if self.book.learn(fact):
                self._news += 1
                self.notes.append(f"heard: {clues.NOTES[fact]}")
                if fact == "mark_kings":
                    self.book.cross_off("unasked", world().book.spots("lord_british")[0])
                if fact == "evocare":
                    self.book.cross_off("circle", world().book.spots("circle")[0])
                if fact == "dawn_where":
                    self._found("dawn", world().book.spots("dawn")[0])
                if fact == "dig_isles":
                    for isle in self._isles:
                        self._found(*isle)

    def _found(self, kind: str, spot: Spot) -> None:
        if kind in DIG_SITES and not self.book.knows("dig_isles"):
            # An isle like any other, until a clue says what it is for.
            if (kind, spot) not in self._isles:
                self._isles.append((kind, spot))
            return
        if self.book.add(kind, spot):
            self._news += 1
            self.notes.append(f"found {_thing(kind, spot)}")
            if kind == "town":
                self.book.add("untalked", spot)
            if kind == "dungeon":
                self.book.add("unexplored", spot)
                self.book.add("undelved", spot)

    def _enter(self, mid: int) -> None:
        """Inside a town the shops one can walk to are seen, and the others
        once the party has been through its doors. Dawn's are not written
        down: it is only there at dawn."""
        if mid == DAWN:
            return
        if mid == YEW and not self.book.knows("evocare"):
            self._found("circle", world().book.spots("circle")[0])
        for kind in fill.SHOPS:
            for spot in world().book.spots(kind):
                if spot in world().behind and mid not in self._through:
                    continue
                if spot.map_id == mid and not (kind in LINE_SELLERS and not self.book.next_line(kind)):
                    self._found(kind, spot)

    # --- errands ---
    def outing(self, e: Errand) -> Iterator[int]:
        """Carry ``e`` out: there, the thing itself, and out of the place
        again. It yields steps gone by and returns done or failed."""
        way = self.planner.tree.ways[e.way]
        began, news, goal = self.at.map_id, self._news, e.spot
        if goal and not (yield from self._walk(goal)):
            return "failed"
        self._arrived(e)
        if self.at.map_id in world().people:
            self._enter(self.at.map_id)
        done = yield from getattr(self, f"_{way.does}")(e)
        if e.need == LEARN.need:
            done = self._news > news
        if self.at.map_id not in (SOSARIA, began):
            self.at = Spot(SOSARIA, *self.costs.gate(self.at))
        return "done" if done else "failed"

    def _arrived(self, e: Errand) -> None:
        """Not in ``outing`` itself, which would then hold the trip it is in."""
        for trip in self._trips:
            trip.there |= trip.errand is e

    def _go_in(self, deepest: int = LEVELS - 1) -> int:
        """Through the gate the party stands at."""
        if self.at.map_id == SOSARIA:
            mid = world().maps[self.at.x, self.at.y]
            # A town is entered at a dungeon's entry too: the paper game's stand-in.
            self.at = Spot(mid, *ENTRY_SQUARE, min(RAIDED[self._band()], deepest) if mid in DUNGEONS else 0)
            self._enter(mid)
        return self.at.map_id

    def _packs(self, e: Errand, need: str) -> int:
        """What the errand's way packs of ``need``."""
        ask = next(a for a in self.planner.tree.ways[e.way].pack if a.need == need)
        return self.planner.tree.needs[need].test.at_least if ask.at_least is None else ask.at_least

    def _fails(self, what: str) -> bool:
        return self._chance(self.paper["fails"][what])

    def _hunt(self, e: Errand) -> Iterator[int]:
        """The fight may be with a pirate, whose frigate is left (the cost
        table's ``ship``): there is no other way to a ship here."""
        pirate = self._chance(self.costs.outcome("hunt", self._level())["ship"])
        yield from self._work("hunt")
        if pirate and not self.ship:
            self.ship = True
            self.notes.append("a pirate left a ship")
        return True

    def _raid(self, e: Errand) -> Iterator[int]:
        """Down to where the band raids, or the top levels only. A failed one
        costs what an exploring or, if it was short, the raid itself does."""
        way = self.planner.tree.ways[e.way]
        cost, short = way.cost, way.depth is not None
        self._go_in((way.depth or LEVELS) - 1)
        if self._fails("raid"):
            yield from self._work(cost if short else "explore_dungeon", pays=False)
            return False
        yield from self._work(cost)
        return True

    def _touch(self, e: Errand) -> Iterator[int]:
        yield from self._work(self.planner.tree.ways[e.way].cost)
        if self._fails("mark"):
            return False
        for m in self._living():
            m.marks[MARK_SLOTS.index(e.need.split(":")[1])] = 1
        return True

    def _see_lord_british(self, e: Errand) -> Iterator[int]:
        yield from self._work("town")
        raised = 0
        for m in self._living():
            while m.meet_lord_british():
                raised += 1
            if m.lord_british_refusal() == "mark":
                self._learn(facts_in("SEEK YE, THE MARK OF KINGS"))
        if raised:
            self.notes.append("levels now " + " ".join(str(m.level) for m in self.party.members))
        return raised > 0

    def _lets_in(self, e: Errand) -> bool:
        """A shop behind a locked door takes a key at every visit."""
        if e.spot not in world().behind:
            return True
        if not self.party.keys:
            self.notes.append("no key to the shop's door")
            return False
        self.party.keys -= 1
        return True

    def _buy(self, e: Errand) -> Iterator[int]:
        yield from self._work("town")
        if not self._lets_in(e):
            return False
        way, view = self.planner.tree.ways[e.way], self.view()
        if e.need.startswith("outfitted:"):
            return self._buy_better(way.spot)
        price = self.costs.price(way.buys)
        n = units(view, self.planner.tree.test_of(Ask(e.need, e.amount)), price)
        if way.buys == FOOD:
            n = self._buy_food(e, price) if n else 0
        elif e.need in ("armed", "armoured"):
            self._put_on(e.need, n)
        else:
            has = "powder" if e.need == "time_stops" else e.need
            setattr(self.party, has, getattr(self.party, has) + n)
        self.party.gold -= n * price
        for need, bar in e.also:
            other = self.planner.tree.ways[self.planner.tree.needs[need].ways[0]]
            more = units(self.view(), self.planner.tree.test_of(Ask(need, bar)), self.costs.price(other.buys))
            self.party.powder += more
            self.party.gold -= more * self.costs.price(other.buys)
        self.notes.append(f"bought {n} {way.buys if n == 1 or way.buys == FOOD else e.need}")
        return n > 0

    def _buy_food(self, e: Errand, price: int) -> int:
        """As the hands: each who is short of the bar buys what they lack and
        their spare, the hungriest first, and holds it; rations to share with
        the dead are bought by the one with the most gold, and the need's
        spare with them. The rations bought."""
        living, left = self._living(), self.party.gold // price
        if e.need != FOOD:
            wanted = with_spare(e.amount, self.planner.tree.needs[e.need].spare)
            n = min(rations_to_buy(wanted, sum(m.food for m in self.party.members), len(living)), left)
            max(living, key=lambda m: m.gold).food += n
            return n
        bought = 0
        for m in sorted(living, key=lambda m: m.food):
            short = lacking(m.food, e.amount)
            n = min(spare_for_each(short), left - bought) if short else 0
            m.food += n
            bought += n
        return bought

    def _buy_better(self, smith: str) -> bool:
        """As the hands: the best piece the gold buys, beyond a raising for
        each of the dead, for whom it betters most, until it buys nobody
        anything better. It is put on; the old piece goes in the pack."""
        used, pack = ("weapon", "weapons") if smith == "weapons" else ("armor", "armors")
        bought = []
        while True:
            living = self._living()
            gold = self.party.gold - kept(self.view().members)
            pick = better(living, smith, [getattr(c, used) for c in living], gold)
            if pick is None:
                break
            c, piece = living[pick[0]], pick[1]
            self.party.gold -= smith_prices(smith)[piece]
            old, stack = getattr(c, used), getattr(c, pack)
            if old.name != "NONE":
                stack[old] = stack.get(old, 0) + 1
            setattr(c, used, piece)
            bought.append(piece.name.lower())
        self.notes.append(f"bought {', '.join(bought) or 'nothing'}")
        return bool(bought)

    def _hand_round(self, dead_too: bool = False) -> None:
        members = self.party.members
        eaters = [i for i, m in enumerate(members) if dead_too or not m.is_disabled()]
        for m, food in zip(members, shared_out([m.food for m in members], eaters)):
            m.food = food

    def _feed_dead(self) -> bool:
        """An equal share for everyone, the dead too. Not from the hungry: it
        would leave the living starving, and they raise nobody."""
        members = self.party.members
        if equal_share((m.food for m in members), len(members)) < self.planner.tree.starving:
            return False
        self._hand_round(dead_too=True)
        return True

    def _share_food(self, e: Errand) -> Iterator[int]:
        """H, Hand: the living even out what the party carries."""
        yield from self._work("step", 1)
        self._hand_round()
        self.notes.append("food now " + " ".join(str(m.food) for m in self.party.members))
        return True

    def _put_on(self, need: str, n: int) -> None:
        """The cheapest there is, for as many of the bare."""
        for m in self._living():
            bare = m.weapon == WeaponType.NONE if need == "armed" else m.armor == ArmorType.NONE
            if bare and n:
                n -= 1
                if need == "armed":
                    m.weapon = WeaponType.DAGGER
                else:
                    m.armor = ArmorType.CLOTH

    def _ready(self, e: Errand) -> Iterator[int]:
        """Each uses the best they carry, and hands on what helps another."""
        yield from self._work("step", 1)
        living = self._living()
        for smith in SMITH_KINDS:
            equip(living, smith, settled(best_first(smith, self.at.map_id == CASTLE), holders(living, smith)))
        return self.view().kitted

    def _sell(self, e: Errand) -> Iterator[int]:
        """The smith pays full price for what he deals in and nobody has
        readied. The dead cannot trade."""
        yield from self._work("town")
        smith, got = self.planner.tree.ways[e.way].spot, 0
        deals_in, pays = SMITH_GEAR[smith].sold, smith_prices(smith)
        for m in self._living():
            stack = m.weapons if smith == "weapons" else m.armors
            for kind in deals_in & stack.keys():
                got += stack[kind] * pays[kind]
                stack[kind] = 0
        self.party.gold += got
        return got > 0

    def _by_turns(self, e: Errand, how_bad: Callable[[Any], float]) -> list[Any]:
        """Whose turn it is to be helped: the worst off first. The dead are
        all as badly off: first who can heal the others by magic, then the
        rest as they stand in the party."""
        if e.need != "alive":
            return sorted(self.party.members, key=how_bad)
        healers = [m.can_heal for m in self.view().members]
        return [m for able in (True, False) for m, heals in zip(self.party.members, healers) if heals is able]

    def _pay_healer(self, e: Errand) -> Iterator[int]:
        """Each who needs it, by turns, while the gold lasts. The dead get
        their share of the food before they are raised."""
        yield from self._work("town")
        served = 0
        for m in self._by_turns(e, lambda m: m.hp):
            if e.need == "alive":
                kind, wants = (RECALL, True) if m.status == Status.ASHES else (RAISE, m.is_dead())
            elif e.need == "cured":
                kind, wants = CURE, m.status == Status.POISONED
            else:
                kind, wants = HEAL, _short_of(m, e.amount)
            price = healer_prices()[kind]
            if not wants or self.party.gold < price:
                continue
            if e.need == "alive" and not self._feed_dead():
                break
            if m.heal(kind):
                self.party.gold -= price
                served += 1
        return served > 0

    def _caster(self, spell: Spell) -> Any:
        able = [m for m in self._living() if spell.castable_with(m.profession, m.mp)]
        return max(able, key=lambda m: m.mp, default=None)

    def _cast(self, e: Errand) -> Iterator[int]:
        """Cast on, by turns, until the need is met or the magic is out. The
        dead get their share of the food before they are raised."""
        cast = 0
        while True:
            wants = [
                m for m in self._by_turns(e, lambda m: m.hp / m.max_hp)
                if (m.is_dead() if e.need == "alive" else m.status == Status.POISONED if e.need == "cured"
                    else _short_of(m, e.amount) and (e.need != "lasting" or m.status == Status.POISONED))
            ]  # fmt: skip
            if not wants:
                return cast > 0
            m = wants[0]
            spells = {"alive": (Spell.SURMANDUM,), "cured": (Spell.ALCORT,)}.get(e.need) or healing_spells(m.max_hp - m.hp)
            spell = next((s for s in spells if self._caster(s)), None)
            if not spell:
                return cast > 0
            caster = self._caster(spell)
            if e.need == "alive" and not self._feed_dead():
                return cast > 0
            caster.mp -= spell.cost
            if e.need == "alive":
                m.status = Status.ASHES if self._chance(1000 * (1 - SURMANDUM_TAKES)) else Status.GOOD
            elif e.need == "cured":
                m.status = Status.GOOD
            else:
                m.hp = min(m.max_hp, m.hp + self.rng.randint(*PRAYER_HEALS[spell]))
            cast += 1
            self._age(1)  # one turn, whatever the keys
            yield self.costs.do("cast", self._level())

    def _rest_safe(self, e: Errand) -> Iterator[int]:
        """As ``_rest``: the town it may be taken in is not played here."""
        return self._rest(e)

    def _rest(self, e: Errand) -> Iterator[int]:
        """Where the party is in a town, and else outside, out of a dungeon first; as ``_rest_in``."""
        if self.at.map_id not in (SOSARIA, *world().people):
            self.at = Spot(SOSARIA, *self.costs.gate(self.at))
        return (yield from self._rest_in(e))

    def _rest_here(self, e: Errand) -> Iterator[int]:
        return (yield from self._rest_in(e))

    def _rest_in(self, e: Errand) -> Iterator[int]:
        """Until the need is met, or three times as long as it was thought to
        take; not in less, if it is for magic. Nobody casts in it: the hands
        only pass."""
        test = self.planner.tree.test_of(Ask(e.need, e.amount, "any" if e.need in ("heal_mp", "cure_mp", "raise_mp") else "living"))
        least = e.steps  # the rest's own length (quest/tree rest_length)

        def short() -> int:
            view = self.view()
            return sum(shortfall(replace(view, members=(m,)), test) > 0 for m in view.members if m.alive)

        before = short()
        for rested in range(0, 3 * least, 10):
            if not shortfall(self.view(), test) and (e.need == "hp" or rested >= least):
                break
            yield from self._road(10, resting=True)
        return not shortfall(self.view(), test) or short() < before

    def _drink(self, e: Errand) -> Iterator[int]:
        yield from self._work("fountain", 1)
        for m in self._living():
            if e.need == "cured" and m.status == Status.POISONED:
                m.status = Status.GOOD
            elif e.need == "hp":
                m.hp = m.max_hp
        return True

    def _ignite(self, e: Errand) -> Iterator[int]:
        steps = self.costs.do(self.planner.tree.ways[e.way].cost, self._level())
        self._age(steps)
        yield steps
        self.party.torches -= 1
        self.light = TORCH_TURNS
        return True

    def _leave(self, e: Errand) -> Iterator[int]:
        steps = self.costs.do("leave", self._level()) + self.costs.per_level * self.at.z
        self._age(steps)
        yield steps
        self.at = Spot(SOSARIA, *self.costs.gate(self.at))
        return True

    def _dig(self, e: Errand) -> Iterator[int]:
        yield from self._work("dig")
        if self._fails("dig"):
            return False
        gmap = _sosaria()
        for m in self._living():
            do_dig(self.party, m, self.at.x, self.at.y, gmap)
        return True

    # --- Ambrosia ---
    def _ambrosia(self, e: Errand) -> Iterator[int]:
        """To the shrines and searching for the Card at each: for the Cards,
        to all it can; for anything else to give gold, while there is any
        (hands/ambrosia_jobs.visit). One key is kept for the way out."""
        if self._fails("ambrosia"):
            yield from self._road(50)
            return False
        stats, cure = not e.need.startswith("card:"), e.need == "cure_learnt"
        gives = self.party.gold // POINT if stats else 0
        visited: list[str] = []
        worked = self._work("ambrosia")
        cards = set(self.view().cards)
        spent = 0
        for _ in CARDS:
            if stats and visited and not gives:
                break
            self.at = Spot(AMBROSIA, *AMBROSIA_LANDING) if not visited else self.at
            steps = next(worked, None)
            if steps:
                yield steps
            card = self._next_shrine(visited, stats, cure)
            if card is None:
                found = yield from self._look_for_a_shrine(visited)
                if found is None:
                    continue
                card = found
            self.party.keys -= _doors(visited + [card]) - _doors(visited)
            visited.append(card)
            spot = world().book.spots(f"shrine:{card}")[0]
            self.at = spot
            self._found(f"shrine:{card}", spot)
            if gives:
                n = self._give(card, gives, visited, cure)
                gives, spent = gives - n, spent + n
            for m in self._living():
                do_search(m, spot.x, spot.y, AMBROSIA)
        for steps in worked:
            yield steps
        if self.party.keys < 1:
            self.keys_to_leave_failed += 1
        self.party.keys -= 1  # the water door
        new = [c for c in CARDS if c in self.view().cards and c not in cards]
        self.notes.append("shrines: " + (", ".join(visited) or "none") + (f"; {spent} points bought" if stats else ""))
        if new:
            self.notes.append("Cards: " + ", ".join(new))
        return spent > 0 if stats else bool(new)

    def _stat(self, card: str) -> str:
        """The one sold at that shrine."""
        return shrine_stat(world().book.spots(f"shrine:{card}")[0].x)

    def _short(self, card: str) -> list[int]:
        """Points each member still wants at that shrine."""
        stat = self._stat(card)
        return [short.get(stat, 0) for short in stats_short(self.party.members)]

    def _cures(self, card: str) -> list[int]:
        """Of those, the points that bring the cure the soonest."""
        return [cure.get(self._stat(card), 0) for cure in cure_points(self.party.members)]

    def _opens(self, visited: list[str], card: str) -> bool:
        return self.party.keys - (_doors(visited + [card]) - _doors(visited)) >= 1

    def _next_shrine(self, visited: list[str], stats: bool, cure: bool) -> str | None:
        """The next shrine the party knows and wants, in the buying order; on
        the trip for the cure, those that bring it first."""
        cards = self.view().cards
        want = [
            c for c in CARDS
            if c not in visited and self.book.spots(f"shrine:{c}") and self._opens(visited, c)
            and (any(self._short(c)) if stats else c not in cards)
        ]  # fmt: skip
        return min(want, key=lambda c: (not (cure and any(self._cures(c))), BUYING_ORDER.index(self._stat(c))), default=None)

    def _look_for_a_shrine(self, visited: list[str]) -> Iterator[int]:
        """Through the unknown: it costs steps, and keys on wrong doors."""
        unseen = [c for c in CARDS if not self.book.spots(f"shrine:{c}")]
        if not unseen:
            return None
        yield from self._road(round(100 * self.rng.uniform(0.5, 1.5)))
        self.party.keys -= min(self.rng.randint(1, 2), max(0, self.party.keys - 1))
        card = self.rng.choice(unseen)
        return card if self._chance(600) and self._opens(visited, card) else None

    def _give(self, card: str, points: int, visited: list[str], cure: bool) -> int:
        """As hands/ambrosia_jobs ``_give``: the cure first, and nothing for
        anybody else while it wants gold at a shrine still to come, which gets its share."""
        after = self._next_shrine(visited, True, cure)
        if cure and after and any(self._cures(after)):
            both = {c: sum(self._cures(c)) for c in (card, after)}
            return self._offer(card, points_given(self._cures(card), cure_shares(both, points).get(card, 0)))
        spent = self._offer(card, points_given(self._cures(card), points)) if cure else 0
        return spent + self._offer(card, points_given(self._short(card), points - spent))

    def _offer(self, card: str, given: list[int]) -> int:
        for m, n in zip(self.party.members, given):
            while n:  # one digit at a time, from the purse of the one who gives
                part = min(n, OFFERING_MOST)
                purse = m.gold
                m.gold = part * POINT
                offer(self.party, m, self._stat(card), part)
                m.gold = purse
                self.party.gold -= part * POINT
                n -= part
        return sum(given)

    # --- the end ---
    def _set_out(self, e: Errand) -> Iterator[int]:
        yield from self._work("set_out")
        self.passed = not self._fails("set_out") and any(m.marks[MARK_SLOTS.index("snake")] for m in self._living())
        return self.passed

    def _enter_castle(self, e: Errand) -> Iterator[int]:
        self.at = Spot(CASTLE, *_castle_door())
        end = self.paper["castle"]
        for steps in self._work("castle"):
            self._risk(end["hurt"] / PARTS, end["died"] / PARTS, 0)
            yield steps
        if self._chance(end["wiped"]):
            for m in self._living():
                m.hp, m.status = 0, Status.DEAD
            return False
        if self._fails("castle"):
            for m in self._living():
                m.hp = max(1, int(m.hp * self.rng.uniform(0.2, 0.7)))
            self.notes.append("driven back")
            return False
        self.won = True
        return True

    # --- finding out ---
    def _talk(self, e: Errand) -> Iterator[int]:
        """Those the party gets to speak. Who is behind a locked door waits for
        a trip of its own, which is taken to use up all the keys and the gold
        for bribes that it packs."""
        gate = self.at
        mid = self._go_in()
        way = self.planner.tree.ways[e.way]
        yield from self._work(way.cost)
        behind = way.spot == "locked"
        if behind:
            self.party.keys -= min(self._packs(e, "keys"), self.party.keys)
            self.party.gold -= min(self._packs(e, "gold"), self.party.gold)
            self._through.add(mid)
            self._enter(mid)
        for person in [p for p in self._unheard[mid] if p.locked == behind]:
            if not self._fails("talk"):
                self._learn(person.facts)
                self._unheard[mid].remove(person)
        left = {p.locked for p in self._unheard[mid]}
        if mid not in self._through and any(s.map_id == mid for s in world().behind):
            left.add(True)
        if behind not in left:
            self.book.cross_off("locked" if behind else "untalked", gate)
            if not behind and left:
                self.book.add("locked", gate)
        return True

    def _buy_lines(self, kind: str, e: Errand) -> Iterator[int]:
        """The next line, if the gold reserved pays it, and on while the gold
        lasts; all of them heard, there is no more to be had anywhere."""
        yield from self._work("town")
        if not self._lets_in(e):
            return False
        price, dead = self.book.next_line(kind), kept(self.view().members)  # their raising is kept back
        if price > min(e.reserved, self.party.gold - dead):
            return False
        while price and price <= self.party.gold - dead:
            self.party.gold -= price
            self.book.note_line(kind, price)
            self._learn(world().lines[kind][price])
            price = self.book.next_line(kind)
        if not price:
            for spot in self.book.spots(kind):
                self.book.cross_off(kind, spot)
        return True

    def _pub_line(self, e: Errand) -> Iterator[int]:
        return (yield from self._buy_lines("pub", e))

    def _oracle_line(self, e: Errand) -> Iterator[int]:
        return (yield from self._buy_lines("oracle", e))

    def _pray(self, e: Errand) -> Iterator[int]:
        yield from self._work("town")
        self._learn(facts_in("YELL 'EVOCARE'"))
        return True

    def _explore(self, e: Errand) -> Iterator[int]:
        """One part of Sosaria. Either the party looks all of it over, sees
        what is there and crosses it off, or it does not get round and has to
        come again: the dice say which, whatever is there. Dawn is seldom
        there to be seen, and not waited for."""
        kind = self.planner.tree.ways[e.way].spot
        yield from self._work("explore")
        covered = not self._fails("explore")
        for what, spot in hidden(e.spot, kind == "unseen_sea"):
            if not self._fails("dawn_found") if what == "dawn" else covered:
                self._found(what, spot)
                if self._passable(spot):  # not what is seen out at sea
                    self.at = spot
        if covered:
            self.book.cross_off(kind, e.spot)
        return True

    def _explore_dungeon(self, e: Errand) -> Iterator[int]:
        """One level of the top three, or two of those below; a gem for each,
        while there are any."""
        way, gate = self.planner.tree.ways[e.way], self.at
        mid = self._go_in()
        top = self.planner.tree.top_levels  # those of ``unexplored``; the rest are ``undelved``
        levels, n = (range(top), 1) if way.spot == "unexplored" else (range(top, LEVELS), 2)
        left = [z for z in levels if (mid, z) not in self._levels]
        self.at = Spot(mid, *ENTRY_SQUARE, left[0])
        yield from self._work(way.cost)
        for z in left[:n]:
            if self.party.gems:  # a member peers first
                self.party.gems -= 1
            self._levels.add((mid, z))
            self._learn(world().writing[mid, z])
            for kind, spot in _in_dungeons():
                if (spot.map_id, spot.z) == (mid, z):
                    self._found(kind, spot)
                    if kind == "time_lord":
                        self._learn(facts_in(TIME_LORD))
        if len(left) <= n:
            self.book.cross_off(way.spot, gate)
        return True

    def _dawn_wizard(self, e: Errand) -> Iterator[int]:
        """The wizard in the way is heard, then fought, and the powders go
        against the guards after it: hearing him never fails here, only what
        comes after. Once the one behind him has told his line there is
        nothing more to come for."""
        self._go_in()
        yield from self._work("dawn")
        self._learn(facts_in(BLOCKING))
        self.party.powder -= min(self.party.powder, self._packs(e, "time_stops"))
        if not self._fails("dawn"):
            self._learn(facts_in(WIZARD))
            self.book.cross_off("dawn", e.spot)
        return True

    # --- the whole of it ---
    def play(self, max_errands: int) -> Log:
        log = Log()
        while len(log.lines) < max_errands:
            if not self._living():
                log.wiped = True
                break
            view = self.view()
            e = self.planner.now(view, self.book)
            if e is None:
                log.won = True
                break
            why, began, gold, alive, notes = self.planner.why(), self.clock, view.gold, len(self._living()), len(self.notes)
            level = self._level()
            trip = next((t for t in self._trips if t.errand is e), None)
            if trip is None:
                self._trips.append(trip := Trip(e, self.outing(e)))
            elif trip.there and trip.stood != self.at:
                trip.outing = _then(self._walk(trip.stood), trip.outing)
            result = self._carry_out(e, trip.outing)
            trip.stood = self.at
            self._trips = [t for t in self._trips if any(t.errand is w for w in self.planner.errands)]
            log.lines.append(
                Line(began, e.way, e.need, why, level, gold, alive, result, e.spot, _name(e.spot),
                     self.clock - began, "; ".join(self.notes[notes:]))
            )  # fmt: skip
        log.steps = self.clock
        return log

    def _carry_out(self, e: Errand, outing: Iterator[int]) -> str:
        """On with it until it ends or the planner names another. After its
        last stretch it is not asked: the errand is over, and would only be
        gone back to for nothing."""
        while True:
            self._last = False
            try:
                steps = next(outing)
            except StopIteration as end:
                if not self._living():
                    return "wiped"
                self.planner.over(end.value, self.view(), self.book, 0)
                return end.value
            self.clock += steps
            self.planner.tick(steps)
            if not self._living():
                return "wiped"
            if not self._last and self.planner.now(self.view(), self.book) is not e:
                waits = any(x is e for x in self.planner.errands)
                return "interrupted" if waits else "failed"


#: The guard against a game on paper that never ends: one that takes more is
#: neither won nor wiped. A discovery party whose HP outgrows its healer's
#: magic casts it out and rests it back hundreds of times, and still ends.
MOST_ERRANDS = 9000


def play(seed: int, discovery: bool, party: Party, max_errands: int = MOST_ERRANDS) -> Log:
    """One game of a new ``party`` to its end: won, wiped, or neither after ``max_errands``."""
    return Game(seed, discovery, party).play(max_errands)
