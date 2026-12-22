"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, stepping out of a shot's reach, opening a chest, and stepping through
a moongate to see where it leads; and the turn on a shooter that follows the
party, on any walk."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Set
from dataclasses import dataclass, replace
from functools import lru_cache, partial

from py_exodus.combat.magic import PRAYER_HEALS, healing_spells
from py_exodus.constants import VIEWPORT_TILES, Spell, Transport, sosaria_steps
from py_exodus.entities import risk
from py_exodus.hands import below, gates, look_round
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import chasers, in_reach, toll, under_fire
from py_exodus.hands.go import KEYS, in_the_way
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, forget_served
from py_exodus.hands.route import Route, Ways, find
from py_exodus.hands.shops import LACKS, ashes, hurt, poisoned
from py_exodus.hands.town_jobs import fed_first
from py_exodus.world import grounds, moons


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

    def castable_by(self, m: Member, magic: int) -> bool:
        """``m`` may cast it, and ``magic`` pays for it."""
        return self.letter in m.prayers and magic >= self.cost


#: The chest spell: it opens the chest under the caster with no trap, and
#: fails as combat/magic's ``_appar_unem_fizzle`` has it, its magic spent
#: and the chest left.
CHEST_SPELL = Prayer(Spell.APPAR_UNEM, lambda m, _: 0)


def _heals(spell: Spell) -> Prayer:
    """The prayer, for the hurt it is one of the ``healing_spells`` for."""
    return Prayer(spell, lambda m, percent: hurt(m, percent) * (spell in healing_spells(m.max_hp - m.hp)))


#: By need; of two that would do, the first is cast (combat/magic
#: ``healing_spells``: the dear one, where it is one of them).
SPELLS = {
    "hp": tuple(map(_heals, sorted(PRAYER_HEALS, key=lambda spell: -spell.cost))),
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
    book = (("cast:discipline", "c"),) if len(members[caster].books) > 1 else ()
    asked = ("cast:member", str(caster)), *book, ("cast:letter", spell.letter), ("cast:target", str(who))
    return shot_at(sight, chart) or fed_first(order, sight) or attempt(order, Do("c", asked, trials[who, spell]))


def _caster(sight: Sight, spell: Prayer) -> int | None:
    """Who has the most magic of those who can cast it now."""
    able = {i: m.mp for i, m in sight.living.items() if spell.castable_by(m, m.mp)}
    return max(able, key=able.__getitem__, default=None)


def rest(order: Order, sight: Sight, chart: Chart) -> Next:
    """Outside: out of a town or a dungeon first, as the game ages the party
    at every turn on Sosaria and only at every 4th anywhere else. Never a
    turn passed in a shot's reach (``shot_at``)."""
    end = rest_here(order, sight, chart)
    if isinstance(end, Do) and sight.place == "dungeon":
        return Walk(sight.map_id, below.way_out(chart.levels, sight.map_id))
    return Walk(sight.map_id, chart.ways_out(sight.map_id)) if isinstance(end, Do) and sight.place == "town" else end


def rest_here(order: Order, sight: Sight, chart: Chart) -> Next:
    """Where the party stands, below ground too: beside a chest, where no
    fight starts, and which is gone for whoever leaves."""
    return shot_at(sight, chart) or _rest(order, sight)


def shot_at(sight: Sight, chart: Chart) -> Failed | None:
    """A turn taken where the party stands, a pass or a cast, is never taken
    in a shot's reach: the shooters close in at every turn, and never leave.
    The tree's ways that take one pack ``out_of_reach``: the party steps out first."""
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
    "healers_mp": lambda living, mp: all(m.mp >= min(mp, m.max_mp) for m in _casters(living, "hp")),
}


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, on the hunting circuit ``order.spot`` names: the square it
    begins at, as the planner picked it from the book, or else any square of
    Sosaria, which stands for the circuit nearest to it. Any fight counts,
    one on the way there too.

    Its prey is every hostile monster in sight, a pirate or a dragon as any
    other (the user, 2026-12-19). It attacks any beside it, even one in the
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
    until it dies: a circuit goes by where they stop. On the way a step in a
    pirate's reach counts ``route._WARY``, and one in a shot's reach what the shots may
    take (fire.py); no step is onto a gate. Where nothing comes, the hunt
    does not end by itself: the planner's budget for the errand ends it, and
    the planner sets the hunt aside on that circuit: the next is on another.

    With no way to the circuit it walks towards it, to the frontier square
    nearest the next waypoint (look_round.py): so a new party sees its home
    ground by hunting on it. With no frontier square either it waits where
    it stands for a monster to come. So a party whose ship the whirlpool took from an isle has a way
    off it: the frigate of a pirate it beats. On Ambrosia the way out is by
    such a frigate too. With no pirate known it waits there for one to come
    into sight, out of every shot's reach if it can (``_wait``)."""
    if order.memory.get("fought"):
        return Done()
    prey = {(f.x, f.y) for f in sight.figures if f.hostile}
    way = enter(order, sight, chart, SOSARIA)
    if way and sight.place == "surface":
        return replace(way, instead=_attack(sight, chart, prey) or _wait(order, sight, chart))
    if way:
        return way
    off, shore = _land(order, chart)
    attacked = _attack(sight, chart, prey)
    if attacked:
        return attacked
    prey = prey or {at for at in map(tuple, order.memory.pop("prey_seen", ())) if at not in sight.seen}
    goals = _beside(sight, chart, prey) - off
    route = _way(sight, chart, goals, off, shore, frozenset(prey))
    if route and risk.worth(toll(sight, route.squares, chart), order.prey):
        order.memory["prey_seen"] = sorted(map(list, prey))
        return Walk(SOSARIA, tuple(sorted(goals)), off=off, wary=shore, prey=frozenset(prey), trip="prey")
    leg = leg_of(order, (sight.x, sight.y), grounds.circuit((order.spot.x, order.spot.y)).waypoints, off, shore)
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT, sight.seen)
    seek = look_round.walk(sight, chart, edge, towards=leg.goals[0], off=off, wary=shore, instead=leg.instead)
    return replace(leg, instead=seek or leg.instead)


def chase(walk: Walk, sight: Sight, chart: Chart) -> Walk | Do | None:
    """Instead of ``walk``, on any walk but one up to prey: the shooters
    that follow the party, firing (fire.chasers), are prey it turns on. It
    attacks one beside it; else walks up to them as the hunt does, if the
    shots on that way are worth what theirs would cost the walk it is on,
    every step of it in their reach as they follow (entities/risk.py). With
    no way of its own by land to weigh, it turns on them. None: it walks on."""
    prey = frozenset() if walk.prey or walk.map_id != sight.map_id else chasers(sight, chart)
    if not prey:
        return None
    if attacked := _attack(sight, chart, set(prey)):
        return attacked
    goals = _beside(sight, chart, set(prey)) - walk.off
    route = _way(sight, chart, goals, walk.off, walk.wary, prey)
    own = _way(sight, chart, set(walk.goals), walk.off, walk.wary)
    followed = risk.shots([m.hp for m in sight.living.values()], len(own.squares)) if own else None
    if route and (followed is None or risk.worth(toll(sight, route.squares, chart), followed)):
        return Walk(sight.map_id, tuple(sorted(goals)), off=walk.off, wary=walk.wary, prey=prey, trip="chaser")
    return None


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
    the party can stand on, where a rest may pass turns. No shot flies but
    on the surface."""
    if sight.place != "surface" or not in_reach(sight, (sight.x, sight.y), chart):
        return Done()
    craft = Transport(sight.craft)
    out = tuple(at for at in sight.seen if chart.open_to(sight.map_id, *at, craft) and not in_reach(sight, at, chart))
    return Walk(sight.map_id, out) if out else Failed("no way")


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


def _beside(sight: Sight, chart: Chart, prey: set[Square]) -> set[Square]:
    """The squares the party can stand on to attack any of ``prey``."""
    craft = Transport(sight.craft)
    return {
        at for x, y in prey for dx, dy in KEYS
        if chart.open_to(sight.map_id, *(at := chart.on_map(sight.map_id, x + dx, y + dy)), craft)
    }  # fmt: skip


def to_a_chest(sight: Sight, chart: Chart) -> Route | None:
    """The cheapest way onto a chest lying on Sosaria in sight: from aboard,
    ashore too. A chest in a town is the town's. Whether its shots are worth the chest is the
    planner's to weigh (fire.toll). Below ground the chest in reach is the
    one seen underfoot: G and the chest spell open no other."""
    if sight.place == "dungeon":
        return Route((), 0) if sight.underfoot == "chest" else None
    chests = {at for at, name in sight.seen.items() if name == "chest"} if sight.place == "surface" else set()
    return _way(sight, chart, chests, ships=frozenset())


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
    book = (("cast:discipline", "c"),) if len(sight.members[caster - 1].books) > 1 else ()
    asked = ("cast:member", str(caster)), *book, ("cast:letter", CHEST_SPELL.letter)
    return _open(order, sight, chart, Do("c", asked, _OPEN))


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
    chest it walks to is the one ordered opened: one the way hides is still
    there (chests never leave Sosaria), so it walks on to where it saw it,
    and is done there only if none lies there."""
    if order.memory.get("tries", {}).get(_OPEN):
        return Done()
    if sight.place == "dungeon" and not sight.lit:
        return Failed("dark")
    route, seen = to_a_chest(sight, chart), order.memory.get("chest")
    if route is None and (not seen or sight.place != "surface" or [sight.x, sight.y] == seen):
        return Done()
    if isinstance(opening, Failed) or (route and not route.squares):
        return opening
    goal = route.squares[-1] if route else tuple(seen)
    order.memory["chest"] = list(goal)  # plain data, so the order can be saved
    return Walk(sight.map_id, (goal,))


def step_through(order: Order, sight: Sight, chart: Chart) -> Next:
    """Through a moongate to a number whose site is not known: with
    ``order.spot``, one of that site's, waited for as long as it takes; with
    none, the one that stands open in sight. The party walks beside the site,
    and steps onto it only when the next turn carries it to no site it knows
    (gates.may_try).

    Till it must go on to be there in time, it waits on one square near the
    site (``_near``): out of every shot's reach, and on no site it knows, but
    for this one if none of its gates carries it to one before. It stays on
    the first such square it comes to: from the next one a shooter may be in
    sight that this one hides, and it would go to and fro. From any other
    square near the site it goes to the best one (``_shelter``). With none to
    be had in time, as in a closed valley, it waits beside the site in the
    reach: on the site it would be carried off, and be no wiser.

    Done once it knows more of where the site's gates lead than when it set
    out, whoever stepped through. It fails "shut" when the gate in sight will
    lead nowhere new any more, or "no way"."""
    if way := enter(order, sight, chart, SOSARIA):
        return way
    known, here = {n: (x, y) for n, x, y in order.sites}, (sight.x, sight.y)
    knew, site = order.memory.setdefault("knew", sorted(known)), _site(order, sight, known)
    if site is None:
        return Failed("shut")
    number, at = site
    if not known.keys().isdisjoint(set(gates.web()[number]).difference(knew)):
        return Done()
    phase, stands, fire = moons.celestial(*sight.moons), gates.beside(chart, at), under_fire(sight, chart)
    way = None if here == at else gates.way_over(sight, chart, here, stands, fire, sites=known)
    far = gates.length(known, here, way, phase) + 1 if way else sosaria_steps(here, at)  # none by land or gate: a ship's
    if order.spot is None and gates.opened(sight) != at:
        return Failed("shut")
    news = gates.news(known, number, phase, far, None if order.spot else gates.OPEN)
    if not news:
        return Failed("no way" if order.spot else "shut")
    on, (due, opens) = far <= 1 and gates.may_try(known, number, phase), min(news)
    near = _near(chart, at)
    if due > max(far, 1) and here in near:  # not due yet, if it goes on
        till = ((phase + n) % moons.PHASES for n in range((opens - phase) % moons.PHASES))
        sites = frozenset(known.values()) - ({at} if all(gates.may_try(known, number, p) for p in till) else set())
        if here not in fire | sites:
            return Do("space")
        if cover := _shelter(sight, chart, at, near, sites, fire, due):
            return Walk(SOSARIA, (cover,), off=sites - {here}, trip="shelter")
    stands = {at} if on else stands
    return Do("space") if here in stands else Walk(SOSARIA, tuple(sorted(stands)), trip="on" if on else "beside")


def _near(chart: Chart, site: Square) -> frozenset[Square]:
    """The site and the land no more steps from it than the view reaches.
    The map tells it, not the eye: what is hidden on one square is in sight
    from the next, and a square across a mountain may be a journey away."""
    near = frozenset({site})
    for _ in range(VIEWPORT_TILES // 2):
        near = near.union(*(gates.beside(chart, at) for at in near))
    return near


def _shelter(
    sight: Sight, chart: Chart, site: Square, near: Set[Square], sites: Set[Square], fire: Set[Square], due: int
) -> Square | None:
    """The square in sight to wait on for the gate of ``site``, ``due`` in so
    many turns: ``near`` it, in no ``fire`` and on none of the ``sites``, with
    the least way there, near all along, and on to the site, the shots
    counted. Each step there must leave a phase's turns to spare: the moons
    don't show how many of them are gone, and a step taken is not to be
    thought too late at the next look."""
    out = Ways(chart, SOSARIA, (sight.x, sight.y), craft=sight.craft, blocked=sites | in_the_way(sight), fire=fire)
    back = Ways(chart, SOSARIA, site, blocked=sites, fire=fire)
    ways = ((at, out.to({at}), back.to({at})) for at in (near & sight.seen.keys()) - fire - sites)
    return min(
        ((there.steps + on.steps, at) for at, there, on in ways
         if there and on and near >= set(there.squares)
         and moons.TURNS_PER_PHASE * len(there.squares) + len(on.squares) < due),
        default=(0, None),
    )[1]  # fmt: skip


def _site(order: Order, sight: Sight, known: gates.Sites) -> tuple[int, Square] | None:
    """The number and the square of the site the order is for: the spot's,
    or that of the gate that stood open in sight at the first look."""
    if order.spot:
        return next(((n, at) for n, at in known.items() if at == (order.spot.x, order.spot.y)), None)
    if "gate" not in order.memory and (at := gates.opened(sight)):
        order.memory["gate"] = [sight.moons[0], *at]
    number, *at = order.memory.get("gate", (None,))
    return None if number is None else (number, tuple(at))
