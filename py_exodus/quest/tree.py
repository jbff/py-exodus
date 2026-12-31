"""The quest tree: needs, the ways to meet them, and the emergencies.

All of it is data (``assets/data/quest_tree.toml``). This file only reads it
and refuses a slip, naming the node it is in.
"""
from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass, field, replace
from itertools import chain
from pathlib import Path
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import EXP_A_LEVEL, MARK_LEVEL, MAX_PARTY_MEMBERS, SOSARIA, STAT_MOST, TOP_LEVEL, Spell, Status
from py_exodus.entities import risk
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA
from py_exodus.entities.upkeep import (
    CURE, HEAL, RAISE, RECALL, STATUS_WORDS, chest_gold_hand, chest_gold_spell, fee, healer_prices, rations_eaten,
)  # fmt: skip
from py_exodus.quest.view import (
    Spot, Test, View, chest_refill, heal_magic, magic_to_set_out, measure, poison_takes, refill_turns, rest_turns,
)  # fmt: skip
from py_exodus.special_commands import BRIBE

SORTS = ("earned", "packed", "learned")
LAST_RESORT = "hunt"  # the way taken when every way is closed, its own gate or not
#: A pack's bar, of food each, for an outing: the rations its steps eat and
#: the starving line, to come back over it. "steps": for one that stays on
#: Sosaria by a town; a party under the line already packs what its steps
#: eat, and one with no way to that food but the like of the outing goes
#: with what it has. "trip": for one into a place, where one
#: turn in four counts. "rest": a rest's
#: own, the rations its turns eat and the starving line, to end over it; with
#: no way to that food the rest is closed: hunger would end it unfinished.
STEPS, TRIP, REST = "steps", "trip", "rest"
#: A pack's bar of gems for a visit below ground: one for each of its levels
#: whose plan is not known (View.unmapped).
UNMAPPED = "unmapped"
#: A pack's bar of food for such a visit: the need's own, and what the
#: gremlins known on its way will take (View.robbed).
ROBBED = "robbed"
#: A pack's bar of magic: what the party sets out with to be full of it at a dungeon's door.
FULL = "full"
#: A pack's bar of gold for a line of a pub or an oracle: the price of the
#: cheapest the party has not heard (Book.next_line).
LINE = "line"
#: A pack's bars of gold for a healer who raises one who is dead, or from
#: ashes: his fee.
BACK = {"raising": STATUS_WORDS[Status.DEAD], "recalling": STATUS_WORDS[Status.ASHES]}
#: A pack's bar of magic for a cast that heals: that of the heals it is asked for.
HEALS = "heals"
#: A pack's bar of HP for a poisoned party's way to its cure: what the poison
#: takes till there, over the line of near death; one with no magic in hand
#: for a heal goes with what it has.
POISON_TOLL = "poison"
#: A gate's bar: what the way itself is asked for, as much and for whom: the
#: experience for the level somebody has to have.
ASKED = "asked"
#: The bars sized for what the way is asked (Tree.rested), not by the way alone.
PER_ASK = (REST, HEALS, ASKED)
CHEST_MAGIC = "open_mp"  # the need of the magic for the chest spell


@dataclass(frozen=True)
class Ask:
    """A need as one way asks for it; what is None is the need's own test."""

    need: str
    at_least: int | None = None
    who: str | None = None
    outing: str | None = None  # a bar's word: STEPS, TRIP, POISON_TOLL, UNMAPPED, ROBBED, FULL, LINE, BACK (packed), REST, HEALS or ASKED (rested)
    said: str = field(default="", compare=False, repr=False)  # as the file has it, for a slip

    @property
    def may_lack(self) -> bool:
        """The way sets out without it if nothing but its like leads to it:
        an outing by a town eats what there is."""
        return self.outing in (STEPS, POISON_TOLL)


@dataclass(frozen=True)
class Need:
    id: str
    label: str
    sort: str  # one of SORTS
    ways: tuple[str, ...]  # none: nothing can be done about it
    test: Test | None = None  # none: learned, unmet whenever it is asked for
    # Met in pieces, over several outings: the column of the cost table's
    # outcomes that says what one brings, and how many of it make up one unit
    # of the test.
    counted: str | None = None
    piece: int = 1
    spare: int = 0  # percent bought beyond the bar, to be eaten on the way
    short: str | None = None  # for the panel, where the label is too long
    heard: tuple[str, ...] = ()  # facts, for the panel: with none of them it is no goal to name; none: named always


@dataclass(frozen=True)
class Way:
    id: str
    label: str
    does: str  # the routine that carries it out
    cost: str  # key in the cost table
    spot: str | None = None  # the kind of place it is done at
    #: The kind of place for a need it meets better elsewhere: a ship is hunted for along the coast.
    where: dict[str, str] | None = None
    knows: tuple[str, ...] = ()  # facts
    needs: tuple[Ask, ...] = ()  # earned gates, in order
    pack: tuple[Ask, ...] = ()  # checked once, at the door
    yields: tuple[str, ...] = ()  # need ids
    #: The need it meets again and again as it goes, whatever it is for: a raid opens the chests it comes to.
    takes: str | None = None
    near: int | None = None  # steps; farther than this, the way is closed
    #: The turns each percent of max HP that the levels due would add is worth
    #: (View.hp_gain): where the visit takes more, its walk and all, the way is closed.
    gain_steps: int | None = None
    depth: int | None = None  # the levels of a dungeon its visit walks, from the top; none: all of them
    prey: int = 0  # gold: what a hunt's walk up to its prey is worth, for the shots on the way
    buys: str | None = None  # priced by the piece: its name in the cost table
    #: It only shares this out: what an equal share leaves short is still to be bought, by its name there, and is part of its price.
    shares: str | None = None
    # What it sells is worth having whatever the bar. A party at the counter
    # with gold to spare buys on, up to this, keeping the gold for the dead
    # (entities/upkeep.py); in an emergency one with too little, and no way
    # to earn the rest, buys what its gold reaches.
    # A party that buys anything else in that shop stocks up on it too.
    # UNMAPPED: the gems of the visit that wants the most (Planner._stock).
    stock: int | str | None = None
    each: bool = False  # one outing does, at its price for every member short
    #: It meets an ask no further than this bar: the healer of a party that
    #: saves up for its dead serves only the nearly dead, and a party short
    #: of the food for a whole rest rests till nobody is near death.
    up_to: int | None = None
    #: What one outing puts at risk, in gold, whatever its trip may cost: a
    #: last resort's. It is part of its price, and the danger it is taken for
    #: must cost more if left unmet (entities/risk ``worth``).
    stakes: int = 0
    #: What one outing brings of a counted need it yields, where the game says
    #: it, in the place of the cost table's median (a chest's gold).
    brings: dict[str, int] | None = None
    #: The dangers it runs into, of the view's tolls. It is worth them for
    #: the gold it brings (entities/risk.py), and whatever they cost when a
    #: danger needs that gold: a chance of death beats a sure one.
    risks: tuple[str, ...] = ()
    #: The facts that, all known, send the party there: from then on it comes before the need's other ways, if it is open.
    sent_by: tuple[str, ...] = ()
    short: str | None = None  # for the panel, where the label is too long
    shorts: dict[str, str] | None = None  # the same, for a need it has other words for
    ends_in_rest: bool = False  # as long as the rest it ends in, though it doesn't pack the food for all of it

    def place(self, need: str | None) -> str | None:
        """The kind of place it is done at for ``need``."""
        return (self.where or {}).get(need, self.spot)

    def words(self, need: str | None) -> str:
        """What the panel calls it when it is done for ``need``."""
        return (self.shorts or {}).get(need) or self.short or self.label

    @property
    def rests(self) -> bool:
        """It is a rest: it packs the food of its own turns, and its length
        is theirs (Tree.rest_length), not the cost table's."""
        return self.ends_in_rest or any(a.outing == REST for a in self.pack)

    @property
    def sized(self) -> bool:
        """It costs more the more is asked of it: it buys by the piece, or
        has a bar sized for the ask."""
        return bool(self.buys or self.shares) or any(a.outing in PER_ASK for a in self.needs + self.pack)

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
    best: str | None = None  # it is met by this way only, and only while no other of its need's costs less
    state: str | None = None  # for the panel: the party's plight, "Poisoned"
    short: str | None = None  # for the panel: what it wants, "Cure"


def _on_ambrosia(view: View) -> bool:
    """Where one turn in four ages the party, with no town around it."""
    return view.at.map_id == MAP_NAME_TO_ID["AMBROSIA"]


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
    fountain_near: int = 0  # the most steps a fountain is walked to
    share_gain: int = 0  # food uneven: an equal share would bring the hungriest this much
    region: int = 0  # squares across each part of Sosaria that is looked over as one
    taster_pct: int = 0  # percent of their most HP: over it, the fittest tastes a fountain of no known kind

    def packed(
        self, ask: Ask, walk: int, steps: int, view: View, spot: Spot | None = None, depth: int | None = None, line: int = 0,
        slow: int = 0, visit: tuple[int, int] | None = None, does: str = "",
    ) -> Ask:  # fmt: skip
        """The ask as a way packs it that is ``walk`` steps off and takes
        ``steps``: the food for an outing is what those steps eat
        (entities/upkeep) and the starving line, so that no hunger breaks
        into it; in a place its steps eat a quarter, and so do the ``slow``
        steps before the walk, off Ambrosia (Costs.leaving). ``visit``: the turns the food
        for it is packed for, on Sosaria and off it (Costs.packed), in place of ``steps``. A party under the line
        already has none to come back over: the food of a hunt for the
        grocer's bill is what the hunt eats. The gems of a visit through
        the door ``spot``: one for each of its top ``depth`` levels (none:
        all) whose plan is not known; its food, and a trip's, with what the gremlins known
        there take from who ``does`` that. The magic for a dungeon: what the walk there over
        Sosaria, its ``walk``, does not bring back by itself; none for a party in it already. The gold for a line: its price, ``line``.
        A rest's food is sized for what it is asked (``rested``)."""
        if ask.outing == UNMAPPED:
            return replace(ask, at_least=view.unmapped(spot, depth))
        if ask.outing == ROBBED:
            return replace(ask, at_least=self.test_of(ask).at_least + view.robbed(does, spot, depth))
        if ask.outing == FULL:
            inside = spot is not None and spot.map_id == view.at.map_id
            return replace(ask, at_least=0 if inside else magic_to_set_out(view, walk))
        if ask.outing == LINE:
            return replace(ask, at_least=line)
        if ask.outing in BACK:
            return replace(ask, at_least=fee(BACK[ask.outing]))
        if ask.outing == POISON_TOLL:
            return replace(ask, at_least=min(100, self.near_death + poison_takes(view, walk, steps)))
        if ask.outing not in (STEPS, TRIP):
            return ask
        on, off = visit or ((0, steps) if ask.outing == TRIP else (steps, 0))
        eaten = rations_eaten(walk + on, off + slow)
        if ask.outing == TRIP:
            return replace(ask, at_least=self.starving + eaten + view.robbed(does, spot, depth))
        over = measure(view, self.test_of(replace(ask, at_least=self.starving)))
        return replace(ask, at_least=self.starving * over + eaten)

    def rested(self, ask: Ask, view: View, asked: Ask, way: Way, slow: int = 0) -> Ask:
        """The ask as ``way`` packs it when it is ``asked`` for. A rest: the food
        of the turns it takes the party to meet that (quest/view
        ``rest_turns``), and the starving line, to end over it; on Ambrosia
        that of the ``slow`` steps to its way out too (Costs.leaving), as the
        line is no food for a grocer that far off. A cast that
        heals: the magic of the heals (quest/view ``heal_magic``). A gate for
        what the way is asked: as much of it, and for the same members."""
        if ask.outing == ASKED:
            test = self.test_of(asked, way)
            return replace(ask, at_least=test.at_least, who=test.who)
        if ask.outing == HEALS:
            return replace(ask, at_least=heal_magic(view, self.test_of(asked, way)))
        if ask.outing != REST:
            return ask
        # The raw turns on Sosaria, on purpose: the x4 off it (``slowed``) is
        # only the clock, and the food eaten is the same.
        turns = rest_turns(view, self.test_of(asked, way))
        if turns == math.inf:  # a rest that never meets it is closed by its length
            return ask
        return replace(ask, at_least=self.starving + rations_eaten(int(turns), slow))

    def open_to(self, way: Way, view: View, asked: Ask) -> bool:
        """Whether the party as it is could take ``way`` for ``asked`` where it
        stands: all it needs is so and all it packs is in hand, a rest's food
        as that rest eats it (``rested``). The one test of "could it rest?":
        the planner's own, for whoever else asks (the player, of the squares
        a shooter can hit)."""
        asks = (self.rested(a, view, asked, way) for a in chain(way.needs, way.pack))  # a rest is worked out last
        return all(measure(view, self.test_of(a)) for a in asks)

    def rest_length(self, way: Way, view: View, asked: Ask) -> float:
        """The turns ``way``, a rest, takes for ``asked``: the game's
        (quest/view ``rest_turns``), four times as many on Ambrosia,
        where one turn in four counts (in a town: ``slowed``); no end of them if it never meets it. It is
        the whole rest's for one that stops at "up_to" as well: what it
        leaves is still to be healed, so it is no cheaper than it is."""
        return rest_turns(view, self.test_of(asked)) * (AGE_EVERY_OFF_SOSARIA if _on_ambrosia(view) else 1)

    def refills(self, way: Way, view: View, asked: Ask, outings: int = 1) -> int:
        """The turns a cast that heals waits for its magic between castings
        (quest/view ``refill_turns``), as long as a rest is where the party
        is. In a town they are priced as outside, like every rest there
        (``slowed``). And those that bring back what the chest spell takes
        (quest/view ``chest_refill``), wherever the party stands: four times as
        many off Sosaria."""
        if any(a.need == CHEST_MAGIC for a in way.pack):
            return chest_refill(view, outings) * (1 if view.at.map_id == SOSARIA else AGE_EVERY_OFF_SOSARIA)
        if not any(a.outing == HEALS for a in way.pack):
            return 0
        return refill_turns(view, self.test_of(asked, way)) * (AGE_EVERY_OFF_SOSARIA if _on_ambrosia(view) else 1)

    def slowed(self, way: Way, view: View) -> int:
        """How many times its price in turns ``way`` takes where the party
        is: a rest is taken in the town it is in, four turns for one. The
        price stays the one outside, as the food is the same and it is taken
        there on purpose (the user, 2026-12-25)."""
        return AGE_EVERY_OFF_SOSARIA if way.does in ("rest", "rest_safe") and measure(view, Test("in_town")) else 1

    def alike(self, way: Way) -> frozenset[str]:
        """The ways that do what ``way`` does, itself among them, and every
        way that may go without what it packs: none of them leads to what
        ``way`` may lack (to hunt for the food to hunt with)."""
        return frozenset(w.id for w in self.ways.values() if w.does == way.does or any(a.may_lack for a in w.pack))

    def test_of(self, ask: Ask, way: Way | None = None) -> Test | None:
        """The need's own test, with what the ask says in its place; and no
        further than ``way`` meets it (``Way.up_to``)."""
        test = self.needs[ask.need].test
        if test is None:
            return None
        bar = test.at_least if ask.at_least is None else ask.at_least
        if way and way.up_to is not None:
            bar = min(bar, way.up_to)
        return Test(test.measure, bar, ask.who or test.who)


def load(path: Path | None = None) -> Tree:
    """Read and check the tree; ValueError names the node with a slip."""
    path = path or AssetManager().resolve_path("data", "quest_tree.toml")
    return build(tomllib.loads(path.read_text(encoding="utf-8")))


def build(data: dict[str, Any]) -> Tree:
    """The checked tree of the file's ``data``."""
    from py_exodus.quest.tree_check import check_top, check_tree  # they read the tree's own kinds

    check_top(data)
    lines = {name: data[name] for name in LINES}
    # The food the whole party holds when each has the starving line.
    bars = {**lines, "starving_all": lines["starving"] * MAX_PARTY_MEMBERS, **game_bars()}
    tree = Tree(
        needs={i: _node(Need, i, d, bars) for i, d in data["needs"].items()},
        ways={i: _node(Way, i, d, bars) for i, d in data["ways"].items()},
        emergencies=tuple(_node(Emergency, d.get("id"), d, bars) for d in data["emergencies"]),
        root=data["root"],
        **lines,
    )
    check_tree(tree)
    return tree


#: Who a condition is for, as the file says it.
WHO = {"the living": "living", "everyone": "everyone", "anyone": "any", "all but one": "all_but_one", "all but two": "all_but_two"}
_CONDITION = re.compile(rf"(\S+)(?: at least (\S+))?(?: for ({'|'.join(WHO)}))?")
#: The bars a pack may have beside numbers: each worked out for its trip.
WORDS = (STEPS, TRIP, POISON_TOLL, UNMAPPED, ROBBED, FULL, LINE, *BACK, *PER_ASK)


def _condition(said: str, bars: dict[str, int], words: tuple[str, ...] = ()) -> tuple[str, int | str | None, str | None]:
    """The name, the bar and the who of a condition (the form is explained at
    the top of the file); None: it leaves that out. One of ``words`` stays a word."""
    read = _CONDITION.fullmatch(str(said))
    if read is None:
        raise TypeError(f"can't read {said!r}: write NAME, NAME at least AMOUNT, or either and for {', '.join(WHO)}")
    name, bar, who = read.groups()
    if bar is not None and bar not in words:
        if not bar.isdecimal() and bar not in bars:
            raise TypeError(f"unknown amount {bar!r} in {said!r}")
        bar = int(bar) if bar.isdecimal() else bars[bar]
    return name, bar, WHO.get(who)


def _test(said: str, bars: dict[str, int]) -> Test:
    name, bar, who = _condition(said, bars)
    return Test(name, 1 if bar is None else bar, who or "party", said)


def _ask(said: str, bars: dict[str, int], words: tuple[str, ...] = ()) -> Ask:
    name, bar, who = _condition(said, bars, words)
    return Ask(name, None, who, bar, said) if isinstance(bar, str) else Ask(name, bar, who, said=said)


def _number(v: Any, bars: dict[str, int]) -> Any:
    return bars.get(v, v) if isinstance(v, str) else v


# How a field is read, where the file's own value will not do.
_READ = {
    **dict.fromkeys(("test", "off", "fill"), _test),
    "needs": lambda v, bars: tuple(_ask(a, bars, (ASKED,)) for a in v),
    "pack": lambda v, bars: tuple(_ask(a, bars, WORDS) for a in v),
    "brings": lambda v, bars: {need: _number(n, bars) for need, n in v.items()},
    **dict.fromkeys(("piece", "near", "depth", "up_to", "stakes", "prey"), _number),
    **dict.fromkeys(("ways", "knows", "risks", "yields", "heard", "sent_by"), lambda v, bars: tuple(v)),
}


#: Bars the tree names once.
LINES = (
    "starving", "near_death", "fit", "fed", "depths_level", "depths_torches", "top_torches", "top_levels",
    "fountain_near", "share_gain", "region", "taster_pct",
)


def game_bars() -> dict[str, int]:
    """Bars the game has already, by the names the tree writes them with:
    the healer's prices, the magic of the healing and chest spells, two and six bribes,
    the levels Lord British stops at, the experience a level takes, a
    chest's gold, by the spell and by hand, what a lost game counts for,
    and the hit points two shots of a pirate or dragon cannot take."""
    prices = healer_prices()
    spells = {"sanctu": Spell.SANCTU, "alcort": Spell.ALCORT, "surmandum": Spell.SURMANDUM, "appar_unem": Spell.APPAR_UNEM}
    return {
        "cure": prices[CURE], "heal": prices[HEAL], "raise": prices[RAISE], "recall": prices[RECALL],
        **{name: spell.cost for name, spell in spells.items()},
        "most_magic": STAT_MOST,  # no pool is larger
        "two_bribes": 2 * BRIBE,
        "six_bribes": 6 * BRIBE,  # the most a trip behind a town's locked doors took in the trials
        "top_level": TOP_LEVEL,
        "mark_level": MARK_LEVEL,
        "exp_a_level": EXP_A_LEVEL,
        "chest_gold_spell": chest_gold_spell(),
        "chest_gold_hand": chest_gold_hand(),
        "lost_game": risk.lost_game(),
        "two_shots": risk.two_shots(),  # more hit points than two shots can take
    }


def _node(cls: type, node: str, fields: dict[str, Any], bars: dict[str, int]) -> Any:
    try:
        read = {k: _READ[k](v, bars) if k in _READ else v for k, v in fields.items()}
        return cls(**{**read, "id": node})
    except TypeError as e:  # a field unknown, missing or of the wrong shape
        raise ValueError(f"{node}: {e}") from e
