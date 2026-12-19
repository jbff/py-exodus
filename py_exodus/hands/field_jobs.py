"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, stepping out of a shot's reach, fighting the shooter whose reach
the party is in, and opening a chest."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from py_exodus.combat.magic import SANCTU_HEAL
from py_exodus.constants import Spell, Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import SHOOTERS, in_reach, kills, under_fire
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, forget_served
from py_exodus.hands.route import Route, find
from py_exodus.hands.shops import hurt
from py_exodus.hands.town_jobs import fed_first
from py_exodus.world import grounds


@dataclass(frozen=True)
class Prayer:
    """A spell of the Cleric's book, cast on one member: its letter and its
    magic are the game's."""

    spell: Spell
    #: How badly a member needs it, with the order's amount; 0: not at all.
    lack: Callable[[Member, int], float]

    @property
    def letter(self) -> str:
        return self.spell.code.lower()

    @property
    def cost(self) -> int:
        return self.spell.cost


#: The chest spell: it opens the chest under the caster with no trap, and
#: fails one time in four, its magic spent and the chest left.
CHEST_SPELL = Prayer(Spell.APPAR_UNEM, lambda m, _: 0)

#: By need; of two that would do, the first is cast. The big heal, dear for what
#: it gives, is for those who lack more than the small one can give.
SPELLS = {
    "hp": (
        Prayer(Spell.SANCTU_MANI, lambda m, percent: hurt(m, percent) * (m.max_hp - m.hp > SANCTU_HEAL[1])),
        Prayer(Spell.SANCTU, hurt),
    ),
    "cured": (Prayer(Spell.ALCORT, lambda m, _: m.status == "poisoned"),),
    "alive": (Prayer(Spell.SURMANDUM, lambda m, _: m.status == "dead"),),
    "opened": (CHEST_SPELL,),  # cast on no member: open_cast
}


def cast(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody lacks ``order.need``. The worst off comes first, of those there
    is magic for. Ashes are past a raising. With the magic in hand spent on
    it, the order is done: the planner looks again (a rest for the magic, or
    another way). With none to spend at all, it fails."""
    if order.need not in SPELLS:
        return Failed("not built")
    members = dict(enumerate(sight.members, 1))
    lacks = {
        (i, s): lack for i, m in members.items() for s in SPELLS[order.need] if (lack := s.lack(m, order.amount))
    }
    trials = {(i, s): f"{s.letter} for {i}, lacking {lack}" for (i, s), lack in lacks.items()}
    if any(" for " in trial for trial in order.memory.get("tries", {})):
        order.memory["cast"] = True  # a spell's last key was taken: the magic in hand is going to it
    forget_served(order, trials.values())
    if not lacks:
        ashes = order.need == "alive" and any(m.status == "ashes" for m in sight.members)
        return Failed("ashes") if ashes else Done()
    casts = [(i, s) for i, s in lacks if _caster(sight, s)]
    if not casts:
        return Done() if order.memory.get("cast") else Failed("no magic")
    who, spell = max(casts, key=lacks.__getitem__)
    caster = _caster(sight, spell)
    book = (("cast:discipline", "c"),) if len(members[caster].books) > 1 else ()
    asked = ("cast:member", str(caster)), *book, ("cast:letter", spell.letter), ("cast:target", str(who))
    return fed_first(order, sight) or attempt(order, Do("c", asked, trials[who, spell]))


def _caster(sight: Sight, spell: Prayer) -> int | None:
    """Who has the most magic of those who can cast it now."""
    able = {i: m.mp for i, m in sight.living.items() if spell.letter in m.prayers and m.mp >= spell.cost}
    return max(able, key=able.__getitem__, default=None)


def rest(order: Order, sight: Sight, chart: Chart) -> Next:
    """Outside: out of a town first, as the game ages the party at every turn
    on Sosaria and only at every 4th anywhere else. Never a turn passed in a
    shot's reach: the shooters close in at every turn, and never leave."""
    if sight.place == "surface" and in_reach(sight, (sight.x, sight.y), chart):
        return Failed("in reach")
    end = _rest(order, sight)
    return Walk(sight.map_id, chart.ways_out()) if isinstance(end, Do) and sight.place == "town" else end


def rest_in(order: Order, sight: Sight, chart: Chart) -> Next:
    """In a town or castle, where no monster comes and no shot flies, and
    healing is four times as slow."""
    end = _rest(order, sight)
    return Failed("not in a town") if isinstance(end, Do) and sight.place != "town" else end


def _rest(order: Order, sight: Sight) -> Next:
    """Passes turns until the living have ``order.amount`` of ``order.need``."""
    rested = _RESTED.get(order.need)
    if not rested:
        return Failed("not built")
    living = sight.living.values()
    if rested(living, order.amount):
        return Done()
    if not rested([replace(m, hp=m.max_hp, mp=m.max_mp) for m in living], order.amount):
        return Failed("no magic")  # not even after the longest rest
    if not all(m.food for m in living):
        return Failed("hungry")
    if any(m.status == "poisoned" for m in living):
        return Failed("poisoned")
    return Do("space")


def _casters(living: Iterable[Member], need: str) -> list[Member]:
    """Those who can cast a spell for it once they have rested."""
    return [m for m in living if any(s.letter in m.prayers and m.max_mp >= s.cost for s in SPELLS[need])]


#: By need: have the living enough of it? The names mean what the planner
#: means by them.
_RESTED: dict[str, Callable[[Iterable[Member], int], bool]] = {
    "hp": lambda living, percent: all(100 * m.hp >= percent * m.max_hp for m in living),
    "mp_pct": lambda living, percent: all(100 * m.mp >= percent * m.max_mp for m in living),
    "heal_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "hp")),
    "cure_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "cured")),
    "raise_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "alive")),
    "open_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "opened")),
    # A small pool need only be full.
    "healers_mp": lambda living, mp: all(m.mp >= min(mp, m.max_mp) for m in _casters(living, "hp")),
}


_PATIENCE = 150  # turns without a fight


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, near ``order.spot``: a town's gate or any square of Sosaria
    the party can stand on. Any fight counts, one on the way there too.

    Its ground is the land in range of the spot and of the towns of
    ``order.places`` that share it, that no pirate can reach (world/grounds.py). The
    party stays in range, counted in steps as if nothing were in the way,
    and off the gates. Its prey is every hostile monster in sight, a pirate
    or a dragon as any other (the user, 2026-12-19). It attacks any beside
    it, even one in the water. Else Go walks it beside the nearest prey, all
    of them its goals in one walk, so it keeps the way it chose while they
    move, unless the shots on the way could kill (fire.kills). Off the ground a
    step counts ten, and in a shot's reach what the shots may take (fire.py).
    Else it walks a round of the ground, from town to town, a leg at a time:
    every monster on Sosaria walks straight at the party, so one that stands
    still meets only those with a clear way, and those all at once. Prey in
    sight with no way to it is passed by: the hunt walks on, and something
    else will come along (the user, 2026-12-19). A town with no ground
    fails: no ground."""
    if order.memory.get("fought"):
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    here, gates = (sight.x, sight.y), _gates(order)
    ground = _ground(order, chart, gates)
    if min(grounds.steps(here, gate) for gate in gates) > grounds.RANGE:
        return Walk(SOSARIA, tuple(sorted(ground))) if ground else Failed("no ground")
    if order.memory.get("last_turn") != sight.turn:  # those of other orders don't count
        order.memory["last_turn"] = sight.turn
        order.memory["hunted"] = order.memory.get("hunted", 0) + 1
    if order.memory["hunted"] > _PATIENCE:
        return Failed("nothing came")

    prey = {(f.x, f.y) for f in sight.figures if f.hostile}
    attacked = _attack(sight, chart, prey)
    if attacked:
        return attacked
    off = grounds.edge(gates) | set(gates)  # out of range, and into a town
    coast = grounds.in_range(gates) - ground
    goals = _beside(sight, chart, prey) - off
    if _unhurt(sight, chart, goals, off):
        return Walk(SOSARIA, tuple(sorted(goals)), off=off, wary=frozenset(coast), trip="prey")
    legs = ground and grounds.legs(gates, ground)
    return _leg(order, here, legs, off, frozenset(coast)) or Failed("no way" if ground else "no ground")


def _leg(
    order: Order, here: Square, legs: list[set[Square]], off: frozenset[Square], coast: frozenset[Square]
) -> Walk | None:
    """The walk to the leg of the round that is next: once the party stands
    on one, the one after it. Go answers whether it can be walked. None: no
    leg has a square to go to."""
    leg = order.memory.get("leg", 0)
    if legs and here in legs[leg]:  # that leg walked: on to the next
        leg += 1
    for k in (k % len(legs) for k in range(leg, leg + len(legs))):
        if legs[k] - {here}:
            order.memory["leg"] = k
            # trip: only so that each leg has a Go of its own (hands.py).
            return Walk(SOSARIA, tuple(sorted(legs[k] - {here})), off=off, wary=coast, trip=f"leg {k}")
    return None


def _gates(order: Order) -> tuple[Square, ...]:
    """The spot, and the gates of the towns that share its ground."""
    places = tuple((p.x, p.y) for p in order.places if p.map_id == SOSARIA)
    return grounds.gates((order.spot.x, order.spot.y), places)


def _ground(order: Order, chart: Chart, gates: tuple[Square, ...]) -> set[Square]:
    """The ground, as the chart had it when the hunt began."""
    if "ground" not in order.memory:
        order.memory["ground"] = grounds.ground(chart, gates)
    return {tuple(at) for at in order.memory["ground"]}


def step_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of every shot's reach (fire.py): to the nearest square in sight
    the party can stand on, where a rest may pass turns."""
    if not in_reach(sight, (sight.x, sight.y), chart):
        return Done()
    craft = Transport(sight.craft)
    out = tuple(at for at in sight.seen if chart.open_to(SOSARIA, *at, craft) and not in_reach(sight, at, chart))
    return Walk(SOSARIA, out) if out else Failed("no way")


def engage(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight with a shooter in sight (a pirate or a dragon): the party
    goes beside one, through its reach, and attacks it, unless the shots on
    the way could kill (fire.kills). Every square beside one is a goal of
    the one walk, so Go keeps the way it chose. One that comes beside the
    party starts the fight itself. Fought, it is gone for good: no monster
    ever leaves."""
    if order.memory.get("fought"):
        return Done()
    shooters = _shooters(sight)
    if not shooters:
        return Failed("nobody to fight")
    attacked = _attack(sight, chart, shooters)
    if attacked:
        return attacked
    goals = _beside(sight, chart, shooters)
    return Walk(SOSARIA, tuple(sorted(goals))) if _unhurt(sight, chart, goals) else Failed("would kill")


def _attack(sight: Sight, chart: Chart, prey: set[Square]) -> Do | None:
    """The attack on prey beside the party, if there is any."""
    here = (sight.x, sight.y)
    beside = {chart.on_map(SOSARIA, here[0] + dx, here[1] + dy): key for (dx, dy), key in KEYS.items()}
    attacked = next((key for at, key in beside.items() if at in prey), None)
    return Do("a", (("attack:direction", attacked),)) if attacked else None


def _beside(sight: Sight, chart: Chart, prey: set[Square]) -> set[Square]:
    """The squares the party can stand on to attack any of ``prey``."""
    craft = Transport(sight.craft)
    return {
        at for x, y in prey for dx, dy in KEYS
        if chart.open_to(SOSARIA, *(at := chart.on_map(SOSARIA, x + dx, y + dy)), craft)
    }  # fmt: skip


def to_a_chest(sight: Sight, chart: Chart) -> Route | None:
    """The cheapest way onto a chest lying on Sosaria in sight, if the shots
    on it kill nobody. A chest in a town is the town's."""
    chests = {at for at, name in sight.seen.items() if name == "chest"} if sight.place == "surface" else set()
    return _unhurt(sight, chart, chests)


def _unhurt(sight: Sight, chart: Chart, goals: set[Square], off: frozenset[Square] = frozenset()) -> Route | None:
    """The cheapest way to one of ``goals``, never on ``off``, if the shots
    on it kill nobody."""
    if (sight.x, sight.y) in goals:
        return Route((), 0)
    fire = under_fire(sight, chart)
    route = goals and find(chart, SOSARIA, (sight.x, sight.y), goals, craft=sight.craft, blocked=off, fire=fire)
    return route if route and not kills(sight, route.squares, chart) else None


def _shooters(sight: Sight) -> set[Square]:
    return {(f.x, f.y) for f in sight.figures if f.name in SHOOTERS} if sight.map_id == SOSARIA else set()


_OPEN = "open"  # the trial of the one try at a chest


def open_cast(order: Order, sight: Sight, chart: Chart) -> Next:
    """APPAR UNEM on the nearest chest it can reach (``to_a_chest``), cast
    by whoever has the most magic of those who can cast it now."""
    caster = _caster(sight, CHEST_SPELL)
    if caster is None:
        return _open(order, sight, chart, Failed("no magic"))
    book = (("cast:discipline", "c"),) if len(sight.members[caster - 1].books) > 1 else ()
    asked = ("cast:member", str(caster)), *book, ("cast:letter", CHEST_SPELL.letter)
    return _open(order, sight, chart, Do("c", asked, _OPEN))


def open_hand(order: Order, sight: Sight, chart: Chart) -> Next:
    """G on the nearest chest it can reach, by the living member best at
    dodging its trap (``Member.disarm``)."""
    opener = max(sight.living, key=lambda i: sight.living[i].disarm, default=None)
    opening = Do("g", (("get:member", str(opener)),), _OPEN) if opener else Failed("nobody living")
    return _open(order, sight, chart, opening)


def _open(order: Order, sight: Sight, chart: Chart, opening: Do | Failed) -> Next:
    """One try at a chest: then it is done, whatever came of it, and the
    planner looks again. Done too when no chest in sight can be reached."""
    if order.memory.get("tries", {}).get(_OPEN):
        return Done()
    route = to_a_chest(sight, chart)
    if route is None:
        return Done()
    if isinstance(opening, Failed) or not route.squares:
        return opening
    return Walk(SOSARIA, route.squares[-1:])
