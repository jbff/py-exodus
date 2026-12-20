"""The quest tree: needs, the ways to meet them, and the emergencies.

All of it is data (``assets/data/quest_tree.json``). This file only reads it
and refuses a slip, naming the node it is in.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable

from py_exodus.assets import AssetManager
from py_exodus.constants import EXP_A_LEVEL, MARK_LEVEL, MAX_PARTY_MEMBERS, TOP_LEVEL, Spell
from py_exodus.entities.upkeep import (
    CURE, FOOD, HEAL, RAISE, RECALL, chest_gold_hand, chest_gold_spell, healer_prices, rations_eaten,
)  # fmt: skip
from py_exodus.quest.book import FACTS, SPOT_KINDS
from py_exodus.quest.view import SIGNALS, TOLLS, Test, View, check, rest_turns
from py_exodus.special_commands import BRIBE

SORTS = ("earned", "packed", "learned")
LAST_RESORT = "hunt"  # the way taken when every way is closed, its own gate or not
#: A pack's bar, of food each, for an outing. "steps": the rations its steps
#: eat, for one that stays by a town; a party with no way to that food but
#: the like of the outing goes with what it has. "trip": those and the starving line, to come back over
#: it, for one into a place, where one turn in four counts. "rest": a rest's
#: own, the rations its turns eat and the starving line, to end over it.
STEPS, TRIP, REST = "steps", "trip", "rest"


@dataclass(frozen=True)
class Ask:
    """A need as one way asks for it; what is None is the need's own test."""

    need: str
    at_least: int | None = None
    who: str | None = None
    outing: str | None = None  # STEPS, TRIP or REST: its bar is the food for the outing (packed, rested)

    @property
    def may_lack(self) -> bool:
        """The way sets out without it if nothing but its like leads to it:
        an outing by a town, or a rest, eats what there is."""
        return self.outing in (STEPS, REST)


@dataclass(frozen=True)
class Need:
    id: str
    label: str
    sort: str  # one of SORTS
    test: Test | None  # None: learned, unmet whenever it is asked for
    ways: tuple[str, ...]  # none: nothing can be done about it
    # Met in pieces, over several outings: the column of the cost table's
    # outcomes that says what one brings, and how many of it make up one unit
    # of the test.
    counted: str | None = None
    piece: int = 1
    spare: int = 0  # percent bought beyond the bar, to be eaten on the way
    short: str | None = None  # for the panel, where the label is too long


@dataclass(frozen=True)
class Way:
    id: str
    label: str
    does: str  # the routine that carries it out
    cost: str  # key in the cost table
    spot: str | None = None  # the kind of place it is done at
    knows: tuple[str, ...] = ()  # facts
    needs: tuple[Ask, ...] = ()  # earned gates, in order
    pack: tuple[Ask, ...] = ()  # checked once, at the door
    yields: tuple[str, ...] = ()  # need ids
    near: int | None = None  # steps; farther than this, the way is closed
    depth: int | None = None  # the levels of a dungeon its visit walks, from the top; none: all of them
    buys: str | None = None  # priced by the piece: its name in the cost table
    # What it sells is worth having whatever the bar. A party at the counter
    # with gold to spare buys on, up to this, keeping the gold for the dead
    # (entities/upkeep.py); in an emergency one with too little, and no way
    # to earn the rest, buys what its gold reaches.
    stock: int | None = None
    each: bool = False  # one outing does, at its price for every member short
    #: What one outing brings of a counted need it yields, where the game says
    #: it, in the place of the cost table's median (a chest's gold).
    brings: dict[str, int] | None = None
    #: The dangers it runs into, of the view's tolls. It is worth them for
    #: the gold it brings (entities/risk.py), and whatever they cost when a
    #: danger needs that gold: a chance of death beats a sure one.
    risks: tuple[str, ...] = ()
    short: str | None = None  # for the panel, where the label is too long

    @property
    def sized(self) -> bool:
        """It costs more the more is asked of it: it buys by the piece, or it
        is a rest, which packs the food of its turns."""
        return bool(self.buys) or any(a.outing == REST for a in self.pack)

    @property
    def counter(self) -> bool:
        """There is something to pay for."""
        return any(a.need == "gold" for a in self.pack)


@dataclass(frozen=True)
class Emergency:
    """Set off by ``signal``, or when ``off`` fails, but only while its
    ``needs`` are met. Over when ``fill`` is met or, with no ``fill``, when
    what set it off has passed. With ``ways`` of its own it is met by those
    only, and by none that lacks anything."""

    id: str
    label: str
    signal: str | None = None
    off: Test | None = None
    fill: Test | None = None
    need: str | None = None  # what it wants, if that is a need
    ways: tuple[str, ...] = ()  # its own, or some of the need's; none: all of those
    needs: tuple[Ask, ...] = ()  # gates
    state: str | None = None  # for the panel: the party's plight, "Poisoned"
    short: str | None = None  # for the panel: what it wants, "Cure"


@dataclass(frozen=True)
class Tree:
    needs: dict[str, Need]
    ways: dict[str, Way]
    emergencies: tuple[Emergency, ...]  # highest first
    root: str
    starving: int = 0  # food each: under it the living starve
    near_death: int = 0  # percent of a member's HP: under it they are near death
    fit: int = 0  # percent of a member's HP: healed up to it before a fight, and after near death
    fed: int = 0  # food each: starving ends there
    depths_level: int = 0  # the level a trip into a dungeon's depths wants
    depths_torches: int = 0  # and its torches
    top_torches: int = 0  # the torches a trip to the top of a dungeon wants
    top_levels: int = 0  # how many levels the top of a dungeon is
    ambrosia_food: int = 0  # food each a trip to Ambrosia wants
    fountain_near: int = 0  # the most steps a fountain is walked to
    share_gain: int = 0  # food uneven: an equal share would bring the hungriest this much

    def packed(self, ask: Ask, walk: int, steps: int) -> Ask:
        """The ask as a way packs it that is ``walk`` steps off and takes
        ``steps``: the food for an outing is what those steps eat
        (entities/upkeep), and for a trip into a place the starving line too.
        A rest's food is sized for what it is asked (``rested``)."""
        if ask.outing not in (STEPS, TRIP):
            return ask
        bar = self.starving + rations_eaten(walk, steps) if ask.outing == TRIP else rations_eaten(walk + steps)
        return replace(ask, at_least=bar)

    def rested(self, ask: Ask, view: View, asked: Ask) -> Ask:
        """The ask as a rest packs it that is ``asked`` for: the food of the
        turns it takes the party to meet that (quest/view ``rest_turns``),
        and the starving line, to end over it."""
        if ask.outing != REST:
            return ask
        return replace(ask, at_least=self.starving + rations_eaten(rest_turns(view, self.test_of(asked))))

    def food_for(self, way: Way, steps: int) -> int:
        """The food each that ``way`` packs for an outing by a town
        ("steps") of ``steps`` in all on Sosaria; 0 if it packs none such."""
        return max((self.packed(a, steps, 0).at_least for a in way.pack if a.outing == STEPS), default=0)

    @property
    def grocer(self) -> Way | None:
        """The way that sells food."""
        return next((w for w in self.ways.values() if w.buys == FOOD), None)

    def alike(self, way: Way) -> frozenset[str]:
        """The ways that do what ``way`` does, itself among them, and every
        way that may go without what it packs: none of them leads to what
        ``way`` may lack (to hunt for the food to hunt with, or to rest for it)."""
        return frozenset(w.id for w in self.ways.values() if w.does == way.does or any(a.may_lack for a in w.pack))

    def test_of(self, ask: Ask) -> Test | None:
        """The need's own test, with what the ask says in its place."""
        test = self.needs[ask.need].test
        if test is None:
            return None
        return Test(
            test.measure,
            test.at_least if ask.at_least is None else ask.at_least,
            ask.who or test.who,
        )


def load(path: Path | None = None) -> Tree:
    """Read and check the tree; ValueError names the node with a slip."""
    path = path or AssetManager().resolve_path("data", "quest_tree.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    lines = {name: data.get(name, 0) for name in LINES}
    # The food the whole party holds when each has the starving line.
    bars = {**lines, "starving_all": lines["starving"] * MAX_PARTY_MEMBERS, **game_bars()}
    tree = Tree(
        needs={i: _node(Need, i, d, bars) for i, d in data["needs"].items()},
        ways={i: _node(Way, i, d, bars) for i, d in data["ways"].items()},
        emergencies=tuple(_node(Emergency, d.get("id"), d, bars) for d in data["emergencies"]),
        root=data["root"],
        **lines,
    )
    _known("root", "need", [tree.root], tree.needs)
    for need in tree.needs.values():
        _check_need(tree, need)
    for way in tree.ways.values():
        _check_way(tree, way)
    ids = [e.id for e in tree.emergencies]
    for emergency in tree.emergencies:
        if ids.count(emergency.id) > 1:
            raise ValueError(f"{emergency.id}: an emergency listed twice")
        _check_emergency(tree, emergency)
    for need in tree.needs.values():
        for way in need.ways:
            if need.id not in tree.ways[way].yields:
                raise ValueError(f"{need.id}: its way {way!r} does not yield it")
        if need.sort == "packed" and not _sound(tree, need):
            raise ValueError(f"{need.id}: a packed need that comes down to no free way")
    return tree


def _packed(entry: list) -> Ask:
    """A pack's entry. Its bar may be the word for an outing's food; the lines'
    names are numbers by now, so any other word is misspelt."""
    bar = entry[1] if len(entry) > 1 else None
    if not isinstance(bar, str):
        return Ask(*entry)
    if bar not in (STEPS, TRIP, REST):
        raise TypeError(f"unknown bar {bar!r} in the pack")
    return Ask(entry[0], None, *entry[2:], outing=bar)


# How a field is read, where JSON's own value will not do.
_READ = {
    "test": lambda v: v and Test(*v),
    "off": lambda v: v and Test(*v),
    "fill": lambda v: v and Test(*v),
    "needs": lambda v: tuple(Ask(*a) for a in v),
    "pack": lambda v: tuple(map(_packed, v)),
    "ways": tuple,
    "knows": tuple,
    "risks": tuple,
    "yields": tuple,
}


_BARRED = ("test", "off", "fill", "needs", "pack", "brings", "piece", "near", "depth")  # the fields with bars
#: Bars the tree names once.
LINES = (
    "starving", "near_death", "fit", "fed", "depths_level", "depths_torches", "top_torches", "top_levels",
    "ambrosia_food", "fountain_near", "share_gain",
)


def game_bars() -> dict[str, int]:
    """Bars the game has already, by the names the tree writes them with:
    the healer's prices, the magic of the healing and chest spells, a bribe,
    the levels Lord British stops at, the experience a level takes and a
    chest's gold, by the spell and by hand."""
    prices = healer_prices()
    spells = {"sanctu": Spell.SANCTU, "alcort": Spell.ALCORT, "surmandum": Spell.SURMANDUM, "appar_unem": Spell.APPAR_UNEM}
    return {
        "cure": prices[CURE], "heal": prices[HEAL], "raise": prices[RAISE], "recall": prices[RECALL],
        **{name: spell.cost for name, spell in spells.items()},
        "two_heals": 2 * Spell.SANCTU.cost,  # a healer rested enough for two
        "bribe": BRIBE,
        "top_level": TOP_LEVEL,
        "mark_level": MARK_LEVEL,
        "exp_a_level": EXP_A_LEVEL,
        "chest_gold_spell": chest_gold_spell(),
        "chest_gold_hand": chest_gold_hand(),
    }


def _bars(v: Any, lines: dict[str, int]) -> Any:
    """A test, or a list of asks, with each bar written with a line's name
    made that number; or what a way brings, by need."""
    if isinstance(v, str):  # a need's piece, a way's near or depth
        return lines.get(v, v)
    if isinstance(v, dict):
        return {need: lines.get(x, x) for need, x in v.items()}
    if not isinstance(v, list):
        return v
    if v and isinstance(v[0], list):
        return [_bars(a, lines) for a in v]
    return [lines.get(x, x) if i == 1 and isinstance(x, str) else x for i, x in enumerate(v)]


def _node(cls: type, node: str, fields: dict[str, Any], lines: dict[str, int] | None = None) -> Any:
    try:
        fields = {k: _bars(v, lines or {}) if k in _BARRED else v for k, v in fields.items()}
        read = {k: _READ[k](v) if k in _READ else v for k, v in fields.items()}
        return cls(**{**read, "id": node})
    except TypeError as e:  # a field unknown, missing or of the wrong shape
        raise ValueError(f"{node}: {e}") from e


def _known(node: str, what: str, names: Iterable[str], known: Iterable[str]) -> None:
    for name in names:
        if name not in known:
            raise ValueError(f"{node}: unknown {what} {name!r}")


def _check_test(tree: Tree, node: str, test: Test) -> None:
    if type(test.at_least) is not int:
        raise ValueError(f"{node}: {test.at_least!r} is not a whole number")
    try:
        check(test)
    except KeyError as e:
        raise ValueError(f"{node}: unknown measure {test.measure!r}") from e
    except ValueError as e:
        raise ValueError(f"{node}: {e}") from e
    head, _, done = test.measure.partition(":")
    if head == "done":
        _known(node, "need", [done], tree.needs)


def _check_need(tree: Tree, need: Need) -> None:
    _known(need.id, "sort", [need.sort], SORTS)
    _known(need.id, "way", need.ways, tree.ways)
    if (need.test is None) != (need.sort == "learned"):
        raise ValueError(f"{need.id}: only a learned need has no test")
    if need.test:
        _check_test(tree, need.id, need.test)
    if type(need.spare) is not int:
        raise ValueError(f"{need.id}: 'spare' is a whole number")
    if type(need.piece) is not int:
        raise ValueError(f"{need.id}: 'piece' is a whole number")


def _check_asks(tree: Tree, node: str, asks: Iterable[Ask]) -> None:
    for ask in asks:
        _known(node, "need", [ask.need], tree.needs)
        test = tree.test_of(ask)
        if test:
            _check_test(tree, node, test)
        elif ask != Ask(ask.need):
            raise ValueError(f"{node}: {ask.need!r} has no test to change")


def _check_way(tree: Tree, way: Way) -> None:
    if way.spot is not None:
        _known(way.id, "spot kind", [way.spot], SPOT_KINDS)
    _known(way.id, "fact", way.knows, FACTS)
    _known(way.id, "need", way.yields, tree.needs)
    _check_asks(tree, way.id, way.needs + way.pack)
    if (way.buys is None) == (Ask("gold") in way.pack):
        raise ValueError(f"{way.id}: 'buys' and a bare gold go together")
    if way.near is not None and type(way.near) is not int:
        raise ValueError(f"{way.id}: 'near' is a whole number")
    if way.depth is not None and (type(way.depth) is not int or way.depth < 1):
        raise ValueError(f"{way.id}: 'depth' is a whole number of levels")
    if way.stock is not None and (way.buys is None or type(way.stock) is not int):
        raise ValueError(f"{way.id}: 'stock' is a whole number, for what is bought by the piece")
    for need, amount in (way.brings or {}).items():
        if need not in way.yields or tree.needs[need].counted is None or type(amount) is not int:
            raise ValueError(f"{way.id}: it brings a whole number of a counted need it yields, not {need!r}")
    _known(way.id, "toll", way.risks, TOLLS)
    if way.risks and "gold" not in (way.brings or {}):
        raise ValueError(f"{way.id}: a way with risks says the gold it brings")
    if way.each and (way.each is not True or not any(a.need == "gold" and a.at_least for a in way.pack)):
        raise ValueError(f"{way.id}: 'each' is true or left out, for a way with a price of its own")


def _check_emergency(tree: Tree, e: Emergency) -> None:
    if (e.signal is None) == (e.off is None):
        raise ValueError(f"{e.id}: set off by a signal or by a test, one of the two")
    if e.need is None and not e.ways:
        raise ValueError(f"{e.id}: met by a need, by ways of its own, or by some of the need's")
    if e.signal is not None:
        _known(e.id, "signal", [e.signal], SIGNALS)
    if e.need is not None:
        _known(e.id, "need", [e.need], tree.needs)
    _known(e.id, "way", e.ways, tree.ways)
    for way in e.ways:
        if e.need and e.need not in tree.ways[way].yields:
            raise ValueError(f"{e.id}: its way {way!r} does not yield {e.need!r}")
    _check_asks(tree, e.id, e.needs)
    for test in (e.off, e.fill):
        if test:
            _check_test(tree, e.id, test)


def _sound(tree: Tree, need: Need, asked: tuple[str, ...] = ()) -> bool:
    """It has the last resort, which is taken whatever it needs or packs (it
    settles needs that go in a circle), or a way with no ``needs`` whose
    every packed need is itself sound, without going round in a circle
    (``asked``: the needs above)."""
    asked = (*asked, need.id)
    return any(
        way.id == LAST_RESORT
        or (not way.needs and all(a.need not in asked and _sound(tree, tree.needs[a.need], asked) for a in way.pack))
        for way in (tree.ways[w] for w in need.ways)
    )
