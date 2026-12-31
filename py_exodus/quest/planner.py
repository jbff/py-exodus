"""The planner: what the party does next, and why.

One rule, for every node of the tree: take the first unmet need of the quest
that has an open way, then its cheapest way, and go down to the first thing
that way still lacks. The errand being done and those that wait for it are a
stack. One that has set out is finished; only a higher emergency interrupts
it, and the party then goes back to it. Those that only wait give way when a
need earlier in the quest can be met.

Everything particular is in the data. No node is named here but the last
resort, gold, and finding out.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from typing import Iterable, NamedTuple

from py_exodus.constants import SOSARIA
from py_exodus.entities.upkeep import FOOD, LINE_SELLERS, bill, chest_gold_hand, pieces_for, rations_eaten
from py_exodus.lots import Lots
from py_exodus.quest.book import GROUND, TOLD, TOWN, Book
from py_exodus.quest.costs import HERE, Costs, at_the_counter, level_of
from py_exodus.quest.tree import FULL, LAST_RESORT, PER_ASK, POISON_TOLL, UNMAPPED, Ask, Emergency, Need, Tree, Way
from py_exodus.quest.view import (
    AMBROSIA, Spot, View, at_stake, bar_reached, heads, kept, measure, rest_turns, shared_out, shortfall, unmet, worth,
)  # fmt: skip

GOLD = "gold"
NO_PATH: frozenset[str] = frozenset()
LEARN = Ask("learn")  # what an unknown fact or place comes down to

#: A way that failed is set aside this many times the errand's estimate, and
#: never more than these steps, or until this much more gold (500: the
#: planner's own figure, the same as a raising's price only by chance).
ASIDE_TIMES, ASIDE_STEPS, ASIDE_GOLD = 10, 2000, 500
#: An errand may take this many times its estimate, and never less than this.
BUDGET_TIMES, BUDGET_LEAST = 4, 200


@dataclass
class Errand:
    way: str
    need: str  # or, for an emergency met by ways of its own, the emergency
    spot: Spot | None
    steps: int  # this one outing's estimate, there and done
    amount: int = 0  # the bar its need has to reach: buy up to this
    spent: int = 0
    reserved: int = 0  # gold no other errand may count on
    emergency: str | None = None  # the one it is done for
    out: bool = False  # it has passed its door
    inside: int | None = None  # the map it was interrupted in
    also: list[list] = field(default_factory=list)  # [need, bar] of each thing the same shop sells to stock

    @property
    def budget(self) -> int:
        return max(BUDGET_LEAST, BUDGET_TIMES * self.steps)


class _Look(NamedTuple):
    """What holds for a way in this choice whatever the path to it."""

    free: list[Spot | None]  # none, though it is open: the place is not known
    spot: Spot | None  # the nearest
    needs: list[Ask]  # unmet; and a gate sized per ask, met or not
    items: list[Ask]  # short, but for gold; and a bar sized per ask (tree.PER_ASK), short or not
    gold: list[Ask]


class _Plan(NamedTuple):
    """A way as it stands: open, and what it still lacks, each with the plan
    that would meet it."""

    way: str
    spot: Spot | None
    cost: int  # of all the outings it takes, with its gold and all it lacks
    gold: int  # it must carry, and pay for what is on its list
    spends: int  # that, and the gold of its gates
    needs: list[tuple[Ask, "_Plan"]]  # gates unmet, in order
    shop: list[tuple[Ask, "_Plan"]]  # gold if there is too little, then items

    @property
    def ready(self) -> bool:
        """It lacks nothing."""
        return not self.needs and not self.shop


class Planner:
    def __init__(self, tree: Tree, costs: Costs, lots: Lots | None = None) -> None:
        self.tree = tree
        self.costs = costs
        self._lots = lots or Lots()  # for places as near as each other
        self.errands: list[Errand] = []  # the last is being done
        self._clock = 0  # in the game's turns
        # (way, spot, whether that is only where the party stood) -> the book's
        # changes, level and gold when it failed, and the clock when it is back.
        self._aside: dict[tuple[str, Spot, bool], tuple[int, int, int, int]] = {}
        # Emergencies being served, each over a lower one, and how many
        # errands were waiting when it set in.
        self._served: list[tuple[Emergency, int]] = []
        end = tree.ways[tree.needs[tree.root].ways[0]]
        self._end = end
        # Needs whose ways cost more the more is asked.
        self._sized = {n.id for n in tree.needs.values() if n.counted or any(tree.ways[w].sized for w in n.ways)}
        # Good for one choice (``_look``).
        self._looks: dict[tuple[str, str | None], _Look | None] = {}
        self._reach: dict[str, frozenset[str]] = {}
        self._memo: dict[tuple, tuple[_Plan | None, float]] = {}

    # --- what the caller uses ---
    def now(self, view: View, book: Book) -> Errand | None:
        """The errand to carry out. None only once the quest is won.

        The loop must end. A pass that chooses sends out an errand, which is
        returned unless a higher emergency puts its own on top, of which there
        are only so many, or it takes what is here, each once, or it had waited and is over its budget already
        (ticks between two errands go to the one that waits). An errand is put
        back at its door once for each time it was interrupted. Every other
        pass takes an errand or an emergency off the stack and puts none on."""
        self._look(view, book)
        if not self._unmet(Ask(self.tree.root)):
            self.errands, self._served = [], []
            return None
        while True:
            if self._alarm():
                continue
            errand = self.errands[-1] if len(self.errands) > self._base() else None
            if errand is None:
                self._begin()
            elif errand.spent > errand.budget:
                self._fail()
            elif errand.inside not in (None, self._view.at.map_id):
                # Interrupted on a map the party has left since: another errand, which waits at its door to be packed.
                self.errands[-1] = replace(errand, out=False, inside=None)
            elif errand.out:
                errand.inside = None
                if not self._takes(errand):
                    return errand
            else:
                self._go_on()

    def goal(self, view: View, book: Book) -> Need | None:
        """The need of the quest that an errand would be sent out for now, with
        none under way and no emergency. It sends none. None once the quest is won."""
        self._look(view, book)
        if not self._unmet(Ask(self.tree.root)):
            return None
        first = self._first()
        return self.tree.needs[first[0].need if first else self.tree.root]

    def over(self, result: str, view: View, book: Book, keys: int, here: bool = False) -> None:
        """The errand being done has ended, ``keys`` after the last tick, and no turn (``here``: failed for where it stands)."""
        if result not in ("done", "failed"):
            raise ValueError(f"an errand ends done or failed, not {result!r}")
        if not self.errands:
            raise ValueError("there is no errand to be over")
        self._look(view, book)
        self.tick(keys, 0)
        if result == "failed":
            self.tick(int(not self.errands[-1].spent))  # one at least, or what is set aside might stay so for ever
            self._fail(here)
        else:
            self.errands.pop()

    def relieved(self, view: View, book: Book) -> bool:
        """The last errand is for an emergency, and that is over: a step out
        of the fire heals nobody, and is what it was for."""
        self._look(view, book)
        return self._base() == len(self.errands) - 1 and bool(self._served) and self._passed(self._served[-1][0])

    def tick(self, steps: int, turns: int | None = None) -> None:
        """Steps gone by in the errand being done, and the game's turns, by
        which a way that failed is set aside: one a step unless said. In a
        real game ``steps`` are the keys, which its budget counts."""
        self._clock += steps if turns is None else turns
        if self.errands:
            self.errands[-1].spent += steps

    def why(self) -> str:
        """From the errand being done up to the need of the quest."""
        if not self.errands:
            return ""  # before the first, and once the quest is won
        said = [self.tree.ways[self.errands[-1].way].label]
        said += [r.label if r.label.startswith("to ") else f"for {r.label}" for r in self.reasons()]
        return ", ".join(said)

    def reasons(self) -> list[Need | Emergency]:
        """The same: at each errand, the emergency served there or its need."""
        served = {depth: e for e, depth in self._served}
        return [served.get(i) or self.tree.needs[self.errands[i].need] for i in reversed(range(len(self.errands)))]

    def to_dict(self) -> dict:
        return {
            "errands": [asdict(e) for e in self.errands],
            "served": [[e.id, depth] for e, depth in self._served], "clock": self._clock,
            "aside": [[*key, *aside] for key, aside in self._aside.items()],
        }

    def from_dict(self, d: dict) -> None:
        """What this tree does not have is dropped, with every errand above."""
        by_id = {e.id: e for e in self.tree.emergencies}
        known = self.tree.needs.keys() | by_id.keys()
        gone = [i for i, e in enumerate(d["errands"]) if e["way"] not in self.tree.ways or e["need"] not in known]
        gone += [depth for name, depth in d["served"] if name not in by_id]
        left = min(gone, default=len(d["errands"]))
        self.errands = [Errand(**{**e, "spot": _spot(e["spot"])}) for e in d["errands"][:left]]
        self._served = [(by_id[name], depth) for name, depth in d["served"] if name in by_id and depth <= left]
        self._clock = d["clock"]
        self._aside = {(way, _spot(spot), stood): tuple(aside) for way, spot, stood, *aside in d["aside"]}

    # --- the stack of errands ---
    def _alarm(self) -> bool:
        """Serve the highest emergency set off, if it is above the one being
        served and something can be done about it."""
        for emergency in self.tree.emergencies:
            if self._served and emergency is self._served[-1][0]:
                return False
            plan = self._relief(emergency) if self._set_off(emergency) else None
            if plan:
                left = self.errands[-1] if self.errands else None
                if left and left.inside is None:
                    left.inside = self._view.at.map_id
                self._served.append((emergency, len(self.errands)))
                self._send(self._ask_of(emergency), plan)
                return True
        return False

    def _takes(self, errand: Errand) -> bool:
        """Something its way takes as it goes is here: the errand for that is
        on top. Unlike an emergency's, it is part of the errand, whatever
        that is for."""
        takes = self.tree.ways[errand.way].takes
        if takes is None or not self._unmet(ask := Ask(takes)):
            return False
        plan = self._choose(ask, NO_PATH, self._purse(), self._served[-1][0] if self._served else None)
        if plan:
            errand.inside = self._view.at.map_id
            self._send(ask, plan)
        return plan is not None

    def _begin(self) -> None:
        """Nothing is being done, for the emergency served or for the quest: choose afresh."""
        if self._served:
            emergency, _ = self._served[-1]
            plan = self._relief(emergency)
            if plan:
                self._send(self._ask_of(emergency), plan)
            else:
                self._served.pop()
            return
        if first := self._first():
            self._send(*first)
            return
        way = self.tree.ways[LAST_RESORT]
        gate = Spot(SOSARIA, *self.costs.gate(self._view.at))  # on the spot, but never inside a town
        here = gate if gate in self._book.spots(TOWN) else self._view.at
        spot = self._nearest(way, (s for s in self._known(way) if not self._is_aside(way, s))) or here
        self.errands.append(Errand(way.id, self.tree.root, spot, self._steps(way, spot), out=True))

    def _first(self) -> tuple[Ask, _Plan] | None:
        """The first unmet need of the quest that has an open way, and that way."""
        plans = ((ask, self._choose(ask, NO_PATH, self._purse(), None)) for ask in filter(self._unmet, self._quest()))
        return next(((ask, plan) for ask, plan in plans if plan), None)

    def _quest(self) -> tuple[Ask, ...]:
        """What the end of the quest needs, in order; then what it asks the
        party to know, as of any way (``_look_at``); then the end itself."""
        learn = () if self._book.knows(*self._end.knows) else (LEARN,)
        return (*self._end.needs, *learn, Ask(self.tree.root))

    def _go_on(self) -> None:
        """An errand that waited is the last again: it sets out, or sends the
        party for the next thing it lacks."""
        if waiting := self._look_over():
            self._send(*waiting, self.errands[-1])

    def _look_over(self) -> tuple[Ask, _Plan] | None:
        """Look at the errands that wait, from the one all the others are
        for. One whose need is met is dropped and one whose way has closed
        fails, each with those above it. All are dropped if the quest has an
        earlier need with an open way: ``_begin`` then takes that one. An
        emergency has one need: there all give place to a way out that lacks
        nothing and costs less than the one they wait for. If all stand, what
        the last is asked for, and its plan."""
        base, urgent = self._base(), self._served[-1][0] if self._served else None
        asks = [a for a in self._quest() if self._unmet(a)]
        if self._served:
            emergency, _ = self._served[-1]
            asks = [] if self._passed(emergency) else [self._ask_of(emergency)]
        for ask in asks:
            if ask.need == self.errands[base].need:
                break
            if self._choose(ask, NO_PATH, self._purse(), urgent):
                self.errands.clear()
                return None
        path, gold = NO_PATH, self._purse()
        for i, errand in enumerate(self.errands[base:], base):
            ask = next((a for a in asks if a.need == errand.need), None)
            if ask is None:
                del self.errands[i:]
                return None
            # In an emergency the last goes to the place nearest the party now, not where it began to wait.
            keep = None if urgent and errand is self.errands[-1] else errand.spot
            plan = self._plan(self.tree.ways[errand.way], ask, path, gold, urgent, keep=keep)
            if plan is None:
                del self.errands[i + 1 :]
                self._fail()
                return None
            if urgent and i == base and not plan.ready:
                other = self._relief(urgent)
                if other and other.ready and other.cost < plan.cost:
                    del self.errands[base:]
                    return None
            asks = [a for a, _ in plan.needs + plan.shop]
            path |= {errand.way}
            # What earns gold for it may spend the gold reserved for it.
            earns = self.errands[i + 1 : i + 2] and self.errands[i + 1].need == GOLD
            # A gate is planned with the gold its way has reserved, as when chosen.
            gold = self._purse() if earns else max(0, gold - (0 if plan.needs else errand.reserved))
        return ask, plan

    def _send(self, ask: Ask, plan: _Plan, errand: Errand | None = None) -> None:
        """Put the plan on the stack (``errand``, if it is there already) and
        above it the first thing it lacks, down to what lacks nothing, which sets out."""
        if errand is None:
            serving = self._served[-1][0].id if self._served else None
            errand = Errand(plan.way, ask.need, None, 0, emergency=serving)
            self.errands.append(errand)
        way = self.tree.ways[plan.way]
        errand.spot = self._at_a_post(way, ask.need) or plan.spot
        self._aside.pop((way.id, errand.spot, False), None)  # taken up again there: no longer set aside
        test = self.tree.test_of(ask, way) if ask.need in self.tree.needs else None
        errand.amount = test.at_least if test else 0
        errand.steps = self._steps(way, errand.spot, ask) * self.tree.slowed(way, self._view)
        errand.out = plan.ready
        errand.reserved = plan.gold  # from the start, also while its gates are seen to
        if errand.out:
            if way.buys:  # what it goes for, from the whole purse, but for an emergency's own gold; what is bought beside it, with what nobody has reserved
                free = self._view.gold - sum(e.reserved for e in self.errands if e is not errand)
                held = sum(e.reserved for e in self.errands[self._base():] if e is not errand) if self._served else 0
                errand.amount = self._stocked(way, ask, plan.spot, self._view.gold - held, plan.gold)  # the shop its gold was figured for
                errand.also = self._beside(way, free - plan.gold)
            return
        lack, first = (plan.needs or plan.shop)[0]
        if not plan.needs and lack.need != GOLD:
            errand.reserved -= first.spends  # to be paid for this item
        self._send(lack, first)

    def _fail(self, here: bool = False) -> None:
        """The last errand ends. If it was out, its way is set aside at the
        spot in the book. If it waited, or failed ``here``, the place did nothing
        wrong: it is set aside only while the party stands where it does."""
        errand = self.errands.pop()
        way, spot = self.tree.ways[errand.way], errand.spot if errand.out and not here else None
        until = self._clock + min(ASIDE_STEPS, ASIDE_TIMES * errand.steps)
        stand = (self._book.changes, self._level, self._view.gold, until)
        self._aside[way.id, spot or self._view.at, spot is None] = stand
        self._aside = {k: aside for k, aside in self._aside.items() if self._clock < aside[3]}
        self._look(self._view, self._book)

    def _purse(self, urgent: Emergency | None = None) -> int:
        """The gold the errands have to count on. What an emergency is served
        with is all there is; the quest's own have what is left once a
        raising for each of the dead is kept back (design 4.8: what a party
        short of that gold has is reserved for the raising, and only an
        emergency may spend it)."""
        return self._view.gold if urgent or self._served else self._spare(self._view.gold)

    def _spare(self, gold: int) -> int:
        """What is left of ``gold`` with a raising for each of the dead kept back."""
        return max(0, gold - kept(self._view.members))

    def _base(self) -> int:
        """How many errands wait for the emergency served. It owes them nothing."""
        return self._served[-1][1] if self._served else 0

    # --- emergencies ---
    def _set_off(self, e: Emergency) -> bool:
        off = not measure(self._view, e.off) if e.off else e.signal in self._view.signals
        return off and not any(map(self._unmet, e.needs))

    def _passed(self, e: Emergency) -> bool:
        if e.fill and not any(map(self._unmet, e.needs)):
            return measure(self._view, e.fill)
        return not self._set_off(e)

    def _ask_of(self, e: Emergency) -> Ask:
        return Ask(e.need or e.id, *((e.fill.at_least, e.fill.who) if e.fill else ()))

    def _relief(self, e: Emergency) -> _Plan | None:
        """The cheapest open way out; None as well when it is over. Its own
        ways are open only when they lack nothing: none sends the party
        shopping in an emergency."""
        if self._passed(e):
            return None
        ask, gold = self._ask_of(e), self._view.gold
        if not e.ways:
            return self._best(e, ask, gold) if e.best else self._choose(ask, NO_PATH, gold, e)
        plans = (self._plan(self.tree.ways[w], ask, NO_PATH, gold, e) for w in e.ways)
        return min((p for p in plans if p and p.ready), key=lambda p: p.cost, default=None)

    def _best(self, e: Emergency, ask: Ask, gold: int) -> _Plan | None:
        """Its one way, unless another of the need's costs less: the first
        that does settles it, and the rest are not looked at. One done where
        the party stands comes before any walk is worked out: it may cost
        less than the one way does with no walk at all, or with the least."""
        way = self.tree.ways[e.best]
        others = [self.tree.ways[w] for w in self.tree.needs[ask.need].ways if w != way.id]
        least = self.costs.do(way.cost, self._level)
        for walk in (lambda: 0, lambda: self._least_walk(way, ask)):
            least += walk()
            if any(self._plan(w, ask, NO_PATH, gold, e, least) for w in others if w.spot is None):
                return None
        plan = self._plan(way, ask, NO_PATH, gold, e)
        return None if plan and any(self._plan(w, ask, NO_PATH, gold, e, plan.cost) for w in others) else plan

    def _least_walk(self, way: Way, ask: Ask) -> int:
        """No walk to a place known for the way is shorter."""
        moongates = self._book.gates().values()
        return min((self.costs.at_least(self._view.at, s, moongates) for s in self._known(way, ask.need) if s), default=0)

    # --- needs and ways ---
    def _look(self, view: View, book: Book) -> None:
        """Start a choice, with nothing remembered from the last."""
        self._view, self._book = view, book
        self._level = level_of(m.level for m in view.members if m.alive)
        self._looks, self._raids, self._reach, self._memo = {}, {}, {}, {}

    def _look_at(self, way: Way, need: str | None = None) -> _Look | None:
        """The way, for ``need``: where it is done may hang on it. None if it
        is closed by any path: set aside, or too far."""
        key = way.id, way.place(need)
        if key in self._looks:
            return self._looks[key]
        look, known, near = None, self._known(way, need), self._reach_of(way)
        far = self._travel if way.gain_steps is None else lambda s, _: self._steps(way, s)  # the levels due pay for the whole visit
        free = [s for s in known if not self._is_aside(way, s) and far(s, way.spot) <= near]
        free = [s for s in free if self._risk(way, s) < math.inf]  # those it knows a way to
        heard = self._book.spots(TOLD)
        told = [s for s in free if s in heard]
        if not self._is_aside(way, None) and (free or (not known and way.near is None)):
            look = self._look_for(way, known, free, self._nearest(way, told or free))
        self._looks[key] = look
        return look

    def _look_for(self, way: Way, known: tuple[Spot | None, ...], free: list[Spot | None], spot: Spot | None) -> _Look:
        """The way as it is done at ``spot``."""
        learn = [] if known and self._book.knows(*way.knows) else [LEARN]
        needs = [*learn, *(a for a in way.needs if a.outing in PER_ASK or self._unmet(a))]
        steps = self._steps(way, spot)
        walk = self._travel(spot, way.spot)
        line = self._book.next_line(way.spot) if way.spot in LINE_SELLERS else 0
        slow = self._leaving(spot)  # the way off Ambrosia eats as a place does
        terms = (self._view, spot, way.depth, line, slow, self.costs.packed(way.cost, self._level), way.does)
        over = self._overland(spot, way.spot) if any(a.outing == FULL for a in way.pack) else 0
        pack = [self.tree.packed(a, over if a.outing == FULL else walk - slow, steps - walk, *terms) for a in way.pack]
        items = [a for a in pack if a.need != GOLD and (a.outing in PER_ASK or self._unmet(a))]
        return _Look(free, spot, needs, items, [a for a in pack if a.need == GOLD])

    def _raided(self, way: Way, ask: Ask, look: _Look) -> _Look:
        """A visit that is counted by the chests the party knows (View.haul)
        is for the dungeon where it meets ``ask`` in the fewest steps; any
        other way as it is looked at."""
        if len(look.free) < 2 or not self._is_counted(way, look):
            return look
        spot = min(look.free, key=lambda s: self._outings(way, ask, s)[1] * (self._steps(way, s) + self._risk(way, s)))
        if (key := (way.id, spot)) not in self._raids:
            self._raids[key] = look if spot == look.spot else self._look_for(way, tuple(look.free), look.free, spot)
        return self._raids[key]

    def _is_counted(self, way: Way, look: _Look) -> bool:
        return any(self._view.haul(way.does, spot, way.depth) for spot in look.free)

    def _haul(self, way: Way, spot: Spot | None) -> tuple[int, int] | None:
        """The steps of a visit there, each chest opened, and its chests, where they are counted."""
        if not (haul := self._view.haul(way.does, spot, way.depth)):
            return None
        walk, chests = haul
        return walk + chests * self.costs.do("open_hand", self._level), chests

    def _reach_of(self, way: Way) -> float:
        """The most steps the way is walked, by its own bar, or the most turns its visit takes, by what the levels due are worth."""
        if way.gain_steps is not None:
            return way.gain_steps * self._view.hp_gain
        return math.inf if way.near is None else way.near

    def _unmet(self, ask: Ask) -> bool:
        test = self.tree.test_of(ask)
        return test is None or not measure(self._view, test)

    def _choose(
        self, ask: Ask, path: frozenset[str], gold: int, urgent: Emergency | None, limit: float = math.inf
    ) -> _Plan | None:
        """The cheapest open way to meet ``ask``, if it costs less than
        ``limit``; the first in the tree of those that cost the same. But a
        way a clue sends the party to (``sent_by``), when it is open, is
        taken before the others, whatever they cost (the user, 2026-12-30).

        ``path`` is the ways already being looked at above this need, which
        are closed to it, so what is remembered must say what the path was.
        Only the part of it that this need could come down to now can make a
        difference, and that part is in the key. In an emergency the whole
        path is: it is looked at step by step and little is chosen twice, so
        finding that part takes far longer than it saves. A way found is the cheapest
        whatever the limit; none found holds only up to the limit it had."""
        key = (ask if ask.need in self._sized else ask.need, gold, urgent, path if urgent else path and path & self._reachable(ask.need))
        found, tried = self._memo.get(key, (None, 0))
        if found is None and limit > tried:
            ways = [self.tree.ways[name] for name in self.tree.needs[ask.need].ways]
            sent = (self._plan(w, ask, path, gold, urgent) for w in ways if w.sent_by and self._book.knows(*w.sent_by))
            found = next(filter(None, sent), None)
            for way in ways if found is None else ():
                best = found.cost if found else limit
                found = self._plan(way, ask, path, gold, urgent, best) or found
            self._memo[key] = (found, limit)
        return found if found and found.cost < limit else None

    def _reachable(self, need: str) -> frozenset[str]:
        """Every way this need could come down to as things stand."""
        if need in self._reach:
            return self._reach[need]
        found, todo = set(), [need]
        while todo:
            for name in self.tree.needs[wanted := todo.pop()].ways:
                look = self._look_at(self.tree.ways[name], wanted)
                if look and name not in found:
                    found.add(name)
                    todo += [a.need for a in look.needs + look.items + look.gold]
                    todo += [a.need for a in way.pack] if self._is_counted(way := self.tree.ways[name], look) else []  # at any dungeon
        self._reach[need] = frozenset(found)
        return self._reach[need]

    def _plan(
        self, way: Way, ask: Ask, path: frozenset[str], gold: int, urgent: Emergency | None, limit: float = math.inf,
        keep: Spot | None = None,
    ) -> _Plan | None:  # fmt: skip
        """The way as it stands for a party with ``gold`` to count on, or
        None if it is closed or costs ``limit`` or more. ``urgent``: in an
        emergency, this one, the gold in hand costs no steps. ``keep``: the spot it has."""
        look = self._look_at(way, ask.need)
        # To learn something first in order to learn: that would do by itself.
        # So an errand to learn that comes to lack a fact or a place while it
        # waits is dropped, and the party finds out by the cheapest way.
        if look is None or way.id in path or (ask.need == LEARN.need and LEARN in look.needs):
            return None
        look = self._raided(way, ask, look)
        danger = urgent.off if urgent and ask.need == GOLD else None  # one that needs its gold
        if way.risks or way.stakes:
            gain = unmet(self._view, danger) if danger else (way.brings or {}).get(GOLD, 0)
            if not worth(self._view, way, gain):
                return None  # it may cost more than the gold it brings, or than the danger left unmet
        spot = keep if keep in look.free else look.spot
        steps = self._steps(way, spot, ask)
        if way.buys:  # by the lot: as many as the party is short of, and those it uses up till then
            used = self._used(way, spot)
            price = bill(way.buys, shortfall(self._view, self.tree.test_of(ask)), used)
        else:
            price = sum(a.at_least for a in look.gold)
        brings, outings = self._outings(way, ask, spot)
        visits, fees = (1, heads(self._view, self.tree.test_of(ask, way))) if way.each else (outings, 1)
        # In an emergency the gold in hand is free, and only the fees it pays
        # count, one at least. Each way of a chain counts the same gold as free,
        # which only touches the comparison of costs.
        later = self._left_to_buy(way, ask)
        owed = price + later - self._view.gold if urgent else price * fees + later
        cost = visits * (steps + self._risk(way, spot)) + self.costs.gold_turns(owed, self._level)
        cost += self.tree.refills(way, self._view, ask, outings)  # the magic that comes back, between castings or after them
        if cost >= limit:
            return None
        below = path | {way.id}
        plans = []
        out = self._leaving(MAINLAND) if way.rests else 0  # a rest on Ambrosia ends with the food to leave it
        items = [i for i in (self.tree.rested(a, self._view, ask, way, out) for a in look.items) if self._unmet(i)]
        gates = [g for g in (self.tree.rested(a, self._view, ask, way) for a in look.needs) if self._unmet(g)]
        for lack in gates + items:
            plan = self._choose(lack, below, gold, urgent, limit - cost)
            if plan and lack in items and ask.need == GOLD and self._kept_home(way, lack) and self._rest_eats(plan, lack) > brings:
                continue  # a rest whose food costs more than the outing brings: it sets out as it is
            if plan is None and (not lack.may_lack or self._choose(lack, self.tree.alike(way), gold, urgent)):
                return None  # but what may be lacking, with no way to it but the like, is gone without
            cost += plan.cost if plan else 0
            plans += [(lack, plan)] if plan else []
        needs, shop = plans[: len(gates)], plans[len(gates) :]
        total = price * (1 if urgent else fees) + sum(plan.spends for _, plan in shop)  # by the head: every head
        toll = sum(plan.spends for _, plan in needs)
        if ask.need == GOLD and total >= brings:
            return None  # it would earn no more than it spends, round and round
        if total > gold:
            # In all, with what is spoken for; but to earn it, all may be spent.
            lack = Ask(GOLD, self._view.gold + total - gold)
            plan = self._choose(lack, below, self._purse(urgent), urgent, limit - cost)
            earner = plan and self.tree.ways[plan.way]  # no way to the rest, or one that risks more than it brings:
            staked = earner is None or at_stake(self._view, earner) > (earner.brings or {}).get(GOLD, 0)
            wants = earner and any(a.need in way.yields for a in earner.pack)  # it packs itself what this one sells: a hunt, food
            if urgent and way.stock and (staked or wants):  # what the gold reaches is bought
                test, rest = self.tree.test_of(ask), total - price
                bar = bar_reached(self._view, test, 0, test.at_least, pieces_for(way.buys, gold - rest) - used)
                short = shortfall(self._view, replace(test, at_least=bar))
                # Before a hunt only by those who starve now, and only what is worth the walk to the hungriest.
                held = bar_reached(self._view, test, 0, bar, 0)
                worth_it = self._set_off(urgent) and bar >= held + self.tree.share_gain
                if short and (staked or worth_it):
                    total = rest + bill(way.buys, short, used)
                    return _Plan(way.id, spot, cost, total, total + toll, needs, shop)
            if plan is None:
                return None
            cost += plan.cost
            shop.insert(sum(a.outing == POISON_TOLL for a, _ in shop), (lack, plan))  # to live comes before the gold
        return _Plan(way.id, spot, cost, total, total + toll, needs, shop)

    def _left_to_buy(self, way: Way, ask: Ask) -> int:
        """The gold for what an equal share of the food leaves short of what is asked."""
        return bill(way.shares, shortfall(shared_out(self._view), self.tree.test_of(ask)), 0) if way.shares else 0

    def _stocked(self, way: Way, ask: Ask, spot: Spot | None, gold: int, paid: int) -> int:
        """The bar it buys up to as it sets out: what its plan pays for, and on up to its stock with gold to spare."""
        test, used = self.tree.test_of(ask), self._used(way, spot)
        bar = bar_reached(self._view, test, 0, test.at_least, pieces_for(way.buys, paid) - used)
        top = max(bar, self._stock(way)) if bar == test.at_least else bar
        return bar_reached(self._view, test, bar, top, pieces_for(way.buys, self._spare(gold)) - used)

    def _stock(self, way: Way) -> int:
        """How many of what it sells the party keeps. Of the gems: as many as
        the visit takes that wants the most, of those the party is ready for."""
        if way.stock != UNMAPPED:
            return way.stock or 0
        visits = [w for w in self.tree.ways.values() if any(a.outing == UNMAPPED for a in w.pack) and not any(map(self._unmet, w.needs))]
        return max((self._view.unmapped(s, w.depth) for w in visits for s in self._book.spots(w.spot)), default=0)

    def _beside(self, way: Way, gold: int) -> list[list]:
        """What else the shop sells to stock, each with the bar it buys up to
        with ``gold`` to spare, a raising for each of the dead kept back;
        none in an emergency."""
        gold, also = self._spare(gold), []
        for other in self.tree.ways.values() if way.spot and not self._served else ():
            if other.stock and other.spot == way.spot and other is not way:
                test = self.tree.test_of(Ask(other.yields[0]))
                test = replace(test, at_least=bar_reached(self._view, test, 0, self._stock(other), pieces_for(other.buys, max(0, gold))))
                if short := shortfall(self._view, test):
                    also.append([other.yields[0], test.at_least])
                    gold -= bill(other.buys, short, 0)
        return also

    def _used(self, way: Way, spot: Spot | None) -> int:  # of what it sells, till the party holds what it bought
        walk, slow = self._travel(spot, way.spot), self._leaving(spot)
        return self.costs.used(way.cost, way.buys, self._level, self._view.living, self._view.at, spot, walk, slow)

    def _kept_home(self, way: Way, lack: Ask) -> bool:
        """Whether ``way``'s own needs keep home a party in the emergency of
        what ``lack`` asks: only then may a rest for it be gone without."""
        lines = {e.off for e in self.tree.emergencies if e.need == lack.need and e.off}
        return any(self.tree.test_of(a) in lines for a in way.needs)

    def _rest_eats(self, plan: _Plan, lack: Ask) -> int:
        """The gold's worth of food that ``plan`` eats, if it is a rest for what an outing packs."""
        if not self.tree.ways[plan.way].rests:
            return 0
        turns = rest_turns(self._view, self.tree.test_of(lack))
        return 0 if turns == math.inf else rations_eaten(int(turns)) * self._view.living * self.costs.price(FOOD)

    def _outings(self, way: Way, ask: Ask, spot: Spot | None) -> tuple[int, int]:
        """What one outing brings of what is asked, and how many it takes. A
        way that brings none of it is dear, not closed. A raid brings the gold
        of its dungeon's chests, and experience by its length."""
        need = self.tree.needs.get(ask.need)
        if need is None or need.counted is None or way.rests:  # a rest goes on till it is met
            return 1, 1
        brings = (way.brings or {}).get(need.id) or self.costs.outcome(way.cost, self._level)[need.counted]
        if haul := self._haul(way, spot):
            steps, chests = haul
            brings = chests * chest_gold_hand() if need.id == GOLD else round(brings * steps / self.costs.do(way.cost, self._level))
        brings = max(1, brings)
        short = shortfall(self._view, self.tree.test_of(ask)) * need.piece
        return brings, max(1, math.ceil(short / brings))

    # --- places ---
    def _known(self, way: Way, need: str | None = None) -> tuple[Spot | None, ...]:
        """Every spot it can be done at, for ``need``. A way with no kind of place has one, None."""
        return (None,) if way.spot is None else self._book.spots(way.place(need))

    def _nearest(self, way: Way, spots: Iterable[Spot | None]) -> Spot | None:
        spots = self._lots.mixed(spots, lambda s: (s.x, s.y))
        return min(spots, key=lambda s: self._travel(s, way.spot) + self._risk(way, s), default=None)

    def _risk(self, way: Way, spot: Spot | None) -> float:  # of the trip there (View.trips) and the way's own stakes, as
        return self.costs.gold_turns(self._view.trips(way.id, spot) + way.stakes, self._level)  # turns; no end: no way

    def _at_a_post(self, way: Way, need: str | None = None) -> Spot | None:
        """A place of this way's own kind by the gate where a waiting errand
        is to be done, if there is one."""
        gates = [self.costs.gate(e.spot) for e in reversed(self.errands[self._base() : -1]) if e.spot]
        free = [s for s in self._look_at(way, need).free if s]
        if way.spot == GROUND and gates:  # no hunting ground is at a gate: the one nearest it
            return min(free, key=lambda s: self.costs.travel(Spot(SOSARIA, *gates[0]), s), default=None)
        near = [s for s in free if self.costs.gate(s) in gates]
        return min(near, key=lambda s: (gates.index(self.costs.gate(s)), self._travel(s, way.spot)), default=None)

    def _leaving(self, spot: Spot | None) -> int:
        on_ambrosia = (v := self._view).at.map_id == AMBROSIA  # from anywhere else no way has to be worked out
        return self.costs.leaving(v.at, spot, v.below(spot) if on_ambrosia else None)

    def _travel(self, spot: Spot | None, kind: str | None = None) -> int:
        return self.costs.travel((v := self._view).at, spot, v.below(spot), v.over(spot, kind)) if spot else 0

    def _overland(self, spot: Spot | None, kind: str | None) -> int:
        """The part of the walk to ``spot`` that is over Sosaria."""
        if spot is None:
            return 0
        gates = (Spot(SOSARIA, *self.costs.gate(s)) for s in (self._view.at, spot))
        return self.costs.travel(*gates, None, self._view.over(spot, kind))

    def _steps(self, way: Way, spot: Spot | None, ask: Ask | None = None) -> float:
        if way.rests:  # its own length, for what it is asked (no ask yet: none)
            return self.tree.rest_length(way, self._view, ask) if ask else 0
        if haul := self._haul(way, spot):
            return self._travel(spot, way.spot) + haul[0]
        there = way.counter and at_the_counter(way.cost, self._view.at, spot)
        return self._travel(spot, way.spot) + self.costs.do(HERE if there else way.cost, self._level)

    def _is_aside(self, way: Way, spot: Spot | None) -> bool:
        """At ``spot`` or, with none, while the party stands where it does."""
        changes, level, gold, until = self._aside.get((way.id, spot or self._view.at, spot is None), (-1, 0, 0, 0))
        same = (changes, level) == (self._book.changes, self._level)
        return same and self._view.gold < gold + ASIDE_GOLD and self._clock < until


MAINLAND = Spot(SOSARIA, 0, 0)  # any spot off Ambrosia: the way out is the same for all


def _spot(values: Iterable[int] | None) -> Spot | None:
    return None if values is None else Spot(*values)
