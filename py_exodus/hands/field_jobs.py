"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, stepping out of a shot's reach, opening a chest, and stepping through
a moongate to see where it leads; and the turn on a shooter that follows the
party, on any walk."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Set
from dataclasses import dataclass, replace
from functools import lru_cache, partial

from py_exodus.combat.magic import PRAYER_HEALS, healing_spells
from py_exodus.constants import Spell, Transport, sosaria_offset, sosaria_steps
from py_exodus.entities import risk
from py_exodus.entities.party import HEAL_EVERY
from py_exodus.entities.upkeep import hp_at
from py_exodus.hands import gates, look_round
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import REACH, Member, Sight
from py_exodus.hands.fire import foes, in_reach, met, shot_in_sight, toll, under_fire
from py_exodus.hands.go import KEYS, adrift, stays_aboard
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, forget_served
from py_exodus.hands.route import CHANGES, Route, find
from py_exodus.hands.sea import afloat
from py_exodus.hands.shops import LACKS, ashes, hurt, poisoned
from py_exodus.hands.town_jobs import fed_first
from py_exodus.world import grounds
from py_exodus.world.shots import SHOOTERS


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

    def castable_by(self, m: Member, magic: int) -> bool:
        """``m`` may cast it, and ``magic`` pays for it."""
        return self.letter in m.prayers and magic >= self.spell.cost


#: The chest spell: it opens the chest under the caster with no trap, and
#: fails as combat/magic's ``_appar_unem_fizzle`` has it, its magic spent
#: and the chest left.
CHEST_SPELL = Prayer(Spell.APPAR_UNEM, lambda m, _: 0)


def _heals(spell: Spell) -> Prayer:
    """The prayer, for the hurt it is one of the ``healing_spells`` for."""
    return Prayer(spell, lambda m, percent: hurt(m, percent) * (spell in healing_spells(m.max_hp - m.hp)))


_HEALS = tuple(map(_heals, sorted(PRAYER_HEALS, key=lambda spell: -spell.cost)))

#: By need; of two that would do, the first is cast (combat/magic
#: ``healing_spells``: the dear one, where it is one of them).
SPELLS = {
    "hp": _HEALS,
    "lasting": tuple(Prayer(s.spell, lambda m, percent, s=s: s.lack(m, percent) * poisoned(m)) for s in _HEALS),
    "cured": (Prayer(Spell.ALCORT, poisoned),),
    "alive": (Prayer(Spell.SURMANDUM, LACKS["alive"]),),
    "opened": (CHEST_SPELL,),  # cast on no member: open_cast
}


def cast(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody lacks ``order.need``. The worst off comes first, of those there
    is magic for. Ashes are past a raising. With the magic in hand spent on
    it, the order is done: the planner looks again (a rest for the magic, or
    another way). With none to spend at all, it fails. A cast is a turn where
    the party stands: none in a shot's reach (``shot_at``)."""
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
        burnt = order.need == "alive" and any(map(ashes, sight.members))
        return Failed("ashes") if burnt else Done()
    casts = [(i, s) for i, s in lacks if _caster(sight, s)]
    if not casts:
        return Done() if order.memory.get("cast") else Failed("no magic")
    who, spell = max(casts, key=lacks.__getitem__)
    caster = _caster(sight, spell)
    asked = *_casting(sight, caster, spell), ("cast:target", str(who))
    return shot_at(sight, chart) or fed_first(order, sight) or attempt(order, Do("c", asked, trials[who, spell]))


def _casting(sight: Sight, caster: int, spell: Prayer) -> tuple[tuple[str, str], ...]:
    """What the game asks of whoever casts it: who, from which book if they have two, and which."""
    book = (("cast:discipline", "c"),) if len(sight.members[caster - 1].books) > 1 else ()
    return ("cast:member", str(caster)), *book, ("cast:letter", spell.letter)


def _caster(sight: Sight, spell: Prayer) -> int | None:
    """Who has the most magic of those who can cast it now."""
    able = {i: m.mp for i, m in sight.living.items() if spell.castable_by(m, m.mp)}
    return max(able, key=able.__getitem__, default=None)


def rest(order: Order, sight: Sight, chart: Chart) -> Next:
    """In a town or castle where the party is in one, and else on Sosaria:
    out of a dungeon first. A town takes four times the turns for the same
    food, but nobody attacks there (the user, 2026-12-25). Never a turn
    passed in a shot's reach (``shot_at``)."""
    end = rest_here(order, sight, chart)
    out = isinstance(end, Do) and sight.place == "dungeon"
    return out and enter(order, sight, chart, SOSARIA) or end


def rest_safe(order: Order, sight: Sight, chart: Chart) -> Next:
    """The rest of a party with someone near death: in a town or castle it
    knows, when the way to its gate is shorter than the rest is long (the
    user, 2026-12-25). Nobody attacks there; out on Sosaria the first
    fight finishes a party that weak (16 such rests in 400 games met 29
    fights, and 5 members died in them; 25 in towns met none). Else, and
    once it is in, as any rest. Looked at afresh at every turn."""
    end = rest(order, sight, chart)
    if not isinstance(end, Do) or sight.place != "surface" or sight.map_id != SOSARIA:
        return end
    living = sight.living.values()
    turns = HEAL_EVERY * max(hp_at(order.amount, m.max_hp, poisoned(m)) - m.hp for m in living)
    off = frozenset((x, y) for _, x, y in order.sites)
    way = _way(sight, chart, set(order.towns - off), off)
    return _into(order, sight, chart, way, off) if way and len(way.squares) < turns else end


def rest_here(order: Order, sight: Sight, chart: Chart) -> Next:
    """Where the party stands, below ground too: beside a chest, where no
    fight starts, and which is gone for whoever leaves."""
    return shot_at(sight, chart) or _rest(order, sight)


def shot_at(sight: Sight, chart: Chart) -> Failed | None:
    """A turn taken where the party stands, a pass or a cast, is never taken
    in a shot's reach: the shooters close in at every turn, and never leave.
    The tree's ways that take one pack ``out_of_reach``: the party steps out first."""
    if adrift(sight):  # nor aboard with the whirlpool in sight, which drifts onto the ship
        return Failed("by the whirlpool")
    return Failed("in reach") if sight.place == "surface" and in_reach(sight, (sight.x, sight.y), chart) else None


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
    if order.need == "hp" and any(map(poisoned, living)):
        return Failed("poisoned")  # poison eats what a rest heals; magic it leaves
    if rested(living, order.amount):
        return Done()
    if not rested([replace(m, hp=m.max_hp, mp=m.max_mp) for m in living], order.amount):
        return Failed("no magic")  # not even after the longest rest
    if not all(m.food for m in living):
        return Failed("hungry")
    return Do("space")


def _casters(living: Iterable[Member], need: str) -> list[Member]:
    """Those who can cast a spell for it once they have rested."""
    return [m for m in living if any(s.castable_by(m, m.max_mp) for s in SPELLS[need])]


#: By need: have the living enough of it? The names mean what the planner
#: means by them.
_RESTED: dict[str, Callable[[Iterable[Member], int], bool]] = {
    "hp": lambda living, percent: not any(hurt(m, percent) for m in living),
    "mp_pct": lambda living, percent: all(100 * m.mp >= percent * m.max_mp for m in living),
    "heal_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "hp")),
    "cure_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "cured")),
    "raise_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "alive")),
    "open_mp": lambda living, mp: any(m.mp >= mp for m in _casters(living, "opened")),
    # A small pool need only be full.
    "full_mp": lambda living, mp: all(m.mp >= min(mp, m.max_mp) for m in living),
}


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, on the hunting circuit ``order.spot`` names: the square it
    begins at, as the planner picked it from the book, or else any square of
    Sosaria, which stands for the circuit nearest to it. Any fight counts,
    one on the way there too.

    Its prey is every monster in sight it may fight (fire.foes), on Sosaria a
    pirate or a dragon as any other (the user, 2026-12-19). It attacks any beside it, even one in the
    water. Else Go walks it beside the nearest prey, all of them its goals in
    one walk, so it keeps the way it chose while they move; to prey a step
    hid, where ``memory`` saw it, till that is seen empty. The shots on the
    way are weighed as any risk (entities/risk.py): what they may cost
    (fire.toll) against the gold the order says it is worth (``order.prey``). Prey not worth
    its shots, or with no way to it, is passed by: the hunt walks on, and
    something else will come along (the user, 2026-12-19).

    Else it walks the hunting circuit that begins nearest the spot
    (world/grounds.py), from a waypoint to the next and round again, and
    never passes in place. Every monster on Sosaria walks straight at the
    party and stops at the first water or mountains, and the game keeps it
    until it dies: a circuit goes by where they stop. No step is onto a gate. Where nothing comes, the hunt
    does not end by itself: the planner's budget for the errand ends it, and
    the planner sets the hunt aside on that circuit: the next is on another.

    With no way to the circuit it walks towards it, to the frontier square
    nearest the next waypoint (look_round.py): so a new party sees its home
    ground by hunting on it. With no frontier square either it waits where
    it stands for a monster to come. So a party whose ship the whirlpool took from an isle has a way
    off it: the frigate of a pirate it beats. On Ambrosia the way out is by
    such a frigate too. With no pirate known it goes along the water of the
    way out and looks round for one (look_round.way_out), and with nothing
    left to look at waits there for one to come into sight, out of every
    shot's reach if it can (``_wait``)."""
    if order.memory.get("fought"):
        return Done()
    prey = {(f.x, f.y) for f in foes(sight) if not (order.shy and f.name in SHOOTERS)}
    way = enter(order, sight, chart, SOSARIA)
    if way and sight.place == "surface":
        attacked, wait = _attack(sight, chart, prey), _wait(order, sight, chart)
        if not isinstance(way, Walk):
            return attacked or wait
        return replace(way, instead=attacked) if attacked else _or_else(way, wait)
    if way:
        return way
    off, shore = _land(order, chart)
    attacked = _attack(sight, chart, prey)
    if attacked:
        return attacked
    hidden = _last_seen(order, sight)  # asked at every look: prey in sight that is passed by is forgotten
    prey = prey or hidden
    goals = _stands(sight, chart, prey) - off
    route = _way(sight, chart, goals, off, shore, frozenset(prey))
    if route and risk.worth(toll(sight, route.squares, chart), order.prey):
        order.memory["prey_seen"] = sorted(map(list, prey))
        return Walk(SOSARIA, tuple(sorted(goals)), off=off, wary=shore, prey=frozenset(prey), trip="prey")
    leg = leg_of(order, (sight.x, sight.y), grounds.circuit((order.spot.x, order.spot.y)).waypoints, off, shore)
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT, sight.seen)
    seek = look_round.walk(sight, chart, edge, towards=leg.goals[0], off=off, wary=shore, instead=leg.instead)
    return replace(leg, instead=seek or leg.instead)


def _stands(sight: Sight, chart: Chart, prey: Set[Square]) -> set[Square]:
    """Where the party can fight ``prey`` from as it goes now, on foot or
    aboard: beside it, but not where another ship lies, which none sails onto."""
    return chart.beside(sight.map_id, prey, Transport(sight.craft)) - {(f.x, f.y) for f in sight.figures if f.name == "frigate"}


def _last_seen(order: Order, sight: Sight) -> set[Square]:
    """Where the monsters the job walks to were last seen, but the squares
    seen now, which are empty: a step of the way may hide them."""
    return {at for at in map(tuple, order.memory.pop("prey_seen", ())) if at not in sight.seen}


def engage(order: Order, sight: Sight, chart: Chart) -> Next:
    """The shooter in sight the party can get at is fought, so that it is gone
    (the user, 2026-12-23): one fight, or none if it can't be got at any
    more. One a step hid is gone for where it was last seen."""
    if order.memory.get("fought"):
        return Done()
    off = frozenset((x, y) for _, x, y in order.sites) if sight.map_id == SOSARIA else frozenset()
    to = to_a_shooter(sight, chart, off, _last_seen(order, sight))
    if isinstance(to, Walk):
        order.memory["prey_seen"] = sorted(map(list, to.prey))
    return to or Done()


def to_a_shooter(sight: Sight, chart: Chart, off: frozenset[Square], last_seen: Set[Square] = frozenset()) -> Walk | Do | None:
    """The attack on a pirate or a dragon in sight, or the walk up to one,
    as the party goes now: ashore to a pirate that lies by the coast; and
    on foot on a ship's square also as aboard, or a party that changes
    ships on its way to one would think better of it in between. As on
    a hunt, whoever stands beside the party is fought on the way. Never
    onto ``off``, the moongates' sites. Its shots are no reason against it:
    it is no hazard, but prey (the user, 2026-12-23). With none
    in sight, to where one was ``last_seen``. None: there is none it can
    get at, or it is on no surface."""
    if sight.place != "surface":
        return None
    prey = frozenset((f.x, f.y) for f in foes(sight) if f.name in SHOOTERS) or frozenset(last_seen)
    crafts = [sight.craft]
    if sight.craft != Transport.SHIP and afloat(chart, sight.map_id, (sight.x, sight.y)):
        crafts.append(Transport.SHIP)
    for going in (replace(sight, craft=craft) for craft in crafts):
        goals = _stands(going, chart, prey) - off
        if _way(going, chart, goals, off, prey=prey):
            attack = _attack(sight, chart, {(f.x, f.y) for f in foes(sight)})
            return attack or Walk(sight.map_id, tuple(sorted(goals)), off=off, prey=prey, trip="shooter")
    return None


def _or_else(walk: Walk, last: Walk | Do) -> Walk:
    """The walk, with what comes after all it has to do instead."""
    return replace(walk, instead=_or_else(walk.instead, last) if isinstance(walk.instead, Walk) else last)


def _wait(order: Order, sight: Sight, chart: Chart) -> Walk | Do:
    """A step out of every shot's reach, if there is somewhere to stand, and
    else a turn passed."""
    out = step_out(order, sight, chart)
    return replace(out, trip="out of reach", instead=Do("space")) if isinstance(out, Walk) else Do("space")


def leg_of(
    order: Order, here: Square, waypoints: tuple[Square, ...], off: frozenset[Square], shore: frozenset[Square], waits: bool = True
) -> Walk:
    """The walk to the waypoint that is next, on a circuit of the hunt or
    the whirlpool's loop: once the party stands on one, the one after it."""
    leg = order.memory.get("leg", 0) % len(waypoints)  # a hunt saved on a circuit of more waypoints
    order.memory["leg"] = (leg + (here == waypoints[leg])) % len(waypoints)
    trip = f"leg {order.memory['leg']}"  # only so that each leg has a Go of its own (hands.py)
    instead = Do("space") if waits else None
    return Walk(SOSARIA, (waypoints[order.memory["leg"]],), off=off, wary=shore, trip=trip, instead=instead)


def _land(order: Order, chart: Chart) -> tuple[frozenset[Square], frozenset[Square]]:
    """The gates of the land the party walks, and its squares in a pirate's
    reach, as the chart has them now: it may have grown since the hunt began."""
    return _gates_and_shore(chart, (order.spot.x, order.spot.y), chart.land(SOSARIA))


@lru_cache(maxsize=4)
def _gates_and_shore(
    chart: Chart, spot: Square, land: tuple[str | None, ...]
) -> tuple[frozenset[Square], frozenset[Square]]:
    """Of the land around ``spot``: worked out once for ``land``, Sosaria as it is known."""
    mass = grounds.landmass(chart, spot)
    return frozenset(grounds.gates(chart, mass)), frozenset(grounds.shore(chart, mass))


def step_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of every shot's reach (fire.py): to the nearest square in sight
    the party can stand on, where a rest may pass turns: not beside the
    shooter, who would fight it there, and never a moongate's site: it would
    be carried off. No shot flies but on the surface."""
    whirl = [(f.x, f.y) for f in sight.figures if f.name == "whirlpool"] if adrift(sight) else []
    if sight.place != "surface" or not (whirl or in_reach(sight, (sight.x, sight.y), chart)):
        return Done()
    craft = Transport(sight.craft)
    sites = {(x, y) for _, x, y in order.sites} if sight.map_id == SOSARIA else set()
    stands = (at for at in sight.seen if at not in sites and chart.open_to(sight.map_id, *at, craft))
    far = lambda at: all(max(map(abs, sosaria_offset(w, at))) > REACH for w in whirl)  # out of the whirlpool's sight  # noqa: E731
    out = tuple(at for at in stands if far(at) and not in_reach(sight, at, chart) and not met(sight, at, chart))
    return Walk(sight.map_id, out) if out else Failed("no way")


def end_shooting(order: Order, sight: Sight, chart: Chart) -> Next:
    """Someone near death under a shooter's fire: whichever is nearer, the
    shooter, if the party can get at it, to fight it, or a town, to go in;
    or else, with no way to the shooter, a square out of its reach, or a
    town as near as that, or with no way to such a square (the user,
    2026-12-24). Of two as near it is the town, also with a monster beside
    the party, which is fought on the way to the shooter: one on the other
    side only steps after the party, and can't go in. Looked at afresh at
    every turn under fire; once out of it on the way to the town, the party
    goes on in (918 was out of reach after a step, and turned back into the
    fire). In the town it rests until nobody is near death (the user,
    2026-12-24), or as far as its food goes over the starving line; not
    poisoned, which is seen to first."""
    if sight.place == "town":
        if isinstance(heal := cast(order, sight, chart), Do):
            return heal  # the magic a rest gives back heals sooner than the rest
        living = sight.living.values()
        no_rest = any(map(poisoned, living)) or any(m.food < order.starving for m in living)
        return Done() if no_rest else rest_in(order, sight, chart)
    off = frozenset((x, y) for _, x, y in order.sites) if sight.map_id == SOSARIA else frozenset()
    if not shot_in_sight(sight, chart):
        on = order.memory.get("to_town") and _way(sight, chart, set(order.towns - off), off)
        return _into(order, sight, chart, on, off) if on else Done()
    order.memory["to_town"] = False
    fight = to_a_shooter(sight, chart, off)
    other = fight or step_out(order, sight, chart)
    towns = order.towns - off if sight.map_id == SOSARIA else frozenset()
    prey, stands = (other.prey, set(other.goals)) if isinstance(other, Walk) else (frozenset(), {(sight.x, sight.y)})
    into, up = (_way(sight, chart, goals, off, prey=prey) for goals in (set(towns), stands))
    if not into or up and isinstance(other, (Walk, Do)) and len(into.squares) > len(up.squares) + bool(fight):
        return other  # who is fought is a step on from where it is fought from
    order.memory["to_town"] = True
    return _into(order, sight, chart, into, off)


def _into(order: Order, sight: Sight, chart: Chart, way: Route, off: frozenset[Square]) -> Next:
    """On to the nearest town by ``way``, or in, at its gate."""
    return Walk(SOSARIA, tuple(sorted(order.towns - off)), off=off) if way.squares else go_back_in(order, sight, chart)


def go_home(order: Order, sight: Sight, chart: Chart) -> Next:
    """Back on the land of the hunting ground ``order.spot``: by foot, ship
    or moongate, as Go finds."""
    if way := enter(order, sight, chart, SOSARIA):
        return way
    land = grounds.landmass(chart, (order.spot.x, order.spot.y))
    if (sight.x, sight.y) in land and sight.craft != Transport.SHIP:
        return Done()
    return Walk(SOSARIA, tuple(sorted(land - set(grounds.gates(chart, land)))))


def go_back_in(order: Order, sight: Sight, chart: Chart) -> Next:
    """Into the town or castle at whose gate the party stands: the game
    gives Sosaria no turn for the going in, so no shot flies."""
    return attempt(order, Do("e", trial="enter"), "shut") if sight.place == "surface" else Done()


def _attack(sight: Sight, chart: Chart, prey: set[Square]) -> Do | None:
    """The attack on prey beside the party, if there is any."""
    here = (sight.x, sight.y)
    beside = {chart.on_map(sight.map_id, here[0] + dx, here[1] + dy): key for (dx, dy), key in KEYS.items()}
    attacked = next((key for at, key in beside.items() if at in prey), None)
    return Do("a", (("attack:direction", attacked),)) if attacked else None


def to_a_chest(
    sight: Sight, chart: Chart, hidden: Square | None = None, *, sites: gates.Sites = {}, grounds: Set[Square] = frozenset()
) -> Route | None:
    """The cheapest way onto a chest lying on Sosaria in sight, or on
    ``hidden``, where one was seen and the way hides it now: from aboard,
    ashore too, but not where the ship is not to be left for the whirlpool
    (``_kept_aboard``, by the moongates' ``sites`` and hunting ``grounds`` known). A chest in a town is the town's. Whether its shots are worth the chest is the
    planner's to weigh (fire.toll). Below ground the chest in reach is the
    one seen underfoot: G and the chest spell open no other."""
    if sight.place == "dungeon":
        return Route((), 0) if sight.underfoot == "chest" else None
    chests = {at for at, name in sight.seen.items() if name == "chest"} if sight.place == "surface" else set()
    if hidden and sight.place == "surface" and hidden not in sight.seen:
        chests.add(hidden)
    while (route := _way(sight, chart, chests, ships=frozenset())) and _kept_aboard(sight, chart, route, sites, grounds):
        chests.discard(route.squares[-1])
    return route


def _kept_aboard(sight: Sight, chart: Chart, route: Route, sites: gates.Sites, grounds: Set[Square]) -> bool:
    """Whether the whirlpool in sight can get to the ship that the ``route``
    to a chest leaves, before the party has opened the chest and is back
    aboard (go.stays_aboard: the one rule, the walk's own too)."""
    leaves = CHANGES[Transport.SHIP]
    if leaves not in route.squares:
        return False
    ashore = route.squares.index(leaves)
    ship = ((sight.x, sight.y), *route.squares)[ashore]
    return stays_aboard(sight, chart, ship, route.squares[ashore + 1 :], 1, sites, grounds)  # the turn that opens the chest


def _way(
    sight: Sight, chart: Chart, goals: set[Square], off: frozenset[Square] = frozenset(),
    wary: frozenset[Square] = frozenset(), prey: frozenset[Square] = frozenset(),
    ships: frozenset[Square] | None = None,
) -> Route | None:  # fmt: skip
    """The cheapest way to one of ``goals``, never on ``off``, as Go counts
    it for a walk up to the monsters on ``prey``. It keeps to the craft the party is in; given ``ships``, those it
    may board, it goes by sea where that craft has no way."""
    if (sight.x, sight.y) in goals:
        return Route((), 0)
    if not goals:
        return None
    here, fire = (sight.x, sight.y), under_fire(sight, chart, prey)
    look = partial(find, chart, sight.map_id, here, goals, craft=sight.craft, blocked=off, wary=wary, fire=fire)
    by_sea = bool(ships) or ships is not None and sight.craft == Transport.SHIP
    return look() or (look(ships=ships) if by_sea else None)


_OPEN = "open"  # the trial of the one try at a chest


def open_cast(order: Order, sight: Sight, chart: Chart) -> Next:
    """APPAR UNEM on the nearest chest it has a way to (``to_a_chest``), cast
    by whoever has the most magic of those who can cast it now."""
    caster = _caster(sight, CHEST_SPELL)
    if caster is None:
        return _open(order, sight, chart, Failed("no magic"))
    return _open(order, sight, chart, Do("c", _casting(sight, caster, CHEST_SPELL), _OPEN))


def open_hand(order: Order, sight: Sight, chart: Chart) -> Next:
    """G on the nearest chest it has a way to, by ``opener``."""
    opener = opener_of(sight)
    opening = Do("g", (("get:member", str(opener)),), _OPEN) if opener else Failed("nobody living")
    return _open(order, sight, chart, opening)


def opener_of(sight: Sight) -> int | None:
    """Who opens a chest by hand: the living member best at dodging its trap
    (``Member.disarm``, the game's own factor)."""
    return max(sight.living, key=lambda i: sight.living[i].disarm, default=None)


def _open(order: Order, sight: Sight, chart: Chart, opening: Do | Failed) -> Next:
    """One try at a chest: then it is done, whatever came of it, and the
    planner looks again. Done too when there is no way to a chest in sight.
    Below ground in the dark none can be seen, and it fails "dark". The
    chest it set out for, once the way hides it, is still there (chests never
    leave Sosaria): it stays among those it chooses from, at the price of the
    way from here, until its square is seen without one."""
    if order.memory.get("tries", {}).get(_OPEN):
        return Done()
    if sight.place == "dungeon" and not sight.lit:
        return Failed("dark")
    seen = order.memory.get("chest")
    sites = {n: (x, y) for n, x, y in order.sites}
    route = to_a_chest(sight, chart, seen and tuple(seen), sites=sites, grounds=order.grounds)
    if route is None:
        return Done()
    if isinstance(opening, Failed) or not route.squares:
        return opening
    goal = route.squares[-1]
    order.memory["chest"] = list(goal)  # plain data, so the order can be saved
    return Walk(sight.map_id, (goal,), stay=1)  # there, the turn that opens it, and back: no ship is left for the whirlpool


def step_through(order: Order, sight: Sight, chart: Chart) -> Next:
    """Through a moongate to a number whose site is not known: with
    ``order.spot``, one of that site's, waited for as long as it takes; with
    none, the one that stands open in sight. The party walks beside the site,
    and steps onto it only when the next turn carries it to no site it knows
    (gates.may_try). From a shooter it can't get at (another is fought first: ``engage``) it
    waits on or beside the site where no shot reaches, if anywhere: cover
    further off costs the reach twice. Done once it knows more of where the site's gates lead than when it
    set out, whoever stepped through. It fails "shut" when the gate in sight
    will lead nowhere new any more, or "no way"."""
    if way := enter(order, sight, chart, SOSARIA):
        return way
    known, here = {n: (x, y) for n, x, y in order.sites}, (sight.x, sight.y)
    knew, site = order.memory.setdefault("knew", sorted(known)), _site(order, sight, known)
    if site is None:
        return Failed("shut")
    number, at = site
    if not known.keys().isdisjoint(set(gates.web()[number]).difference(knew)):
        return Done()
    phase, stands = sight.phase, chart.beside(SOSARIA, {at})
    way = None if here == at else gates.way_over(sight, chart, here, stands, under_fire(sight, chart), sites=known, word=order.word)
    far = gates.length(known, here, way, phase) + 1 if way else sosaria_steps(here, at)  # none by land or gate: a ship's
    if order.spot is None and gates.opened(sight) != at:
        return Failed("shut")
    news = gates.news(known, number, phase, far, None if order.spot else gates.OPEN)
    if not news:
        return Failed("no way" if order.spot else "shut")
    on = far <= 1 and gates.may_try(known, number, phase)
    spots = {at} if on else stands
    if min(turn for turn, _ in news) > max(far, 1):  # not due yet, if it goes on
        safe = (stands | spots) - under_fire(sight, chart)
        spots = {here} if here in safe else safe or spots
    return Do("space") if here in spots else Walk(SOSARIA, tuple(sorted(spots)), trip="on" if on else "beside")


def _site(order: Order, sight: Sight, known: gates.Sites) -> tuple[int, Square] | None:
    """The number and the square of the site the order is for: the spot's,
    or that of the gate that stood open in sight at the first look."""
    if order.spot:
        return next(((n, at) for n, at in known.items() if at == (order.spot.x, order.spot.y)), None)
    if "gate" not in order.memory and (at := gates.opened(sight)):
        order.memory["gate"] = [sight.moons[0], *at]
    number, *at = order.memory.get("gate", (None,))
    return None if number is None else (number, tuple(at))
