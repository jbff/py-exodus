"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, stepping out of a shot's reach, and opening a chest."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from py_exodus.combat.magic import SANCTU_HEAL
from py_exodus.constants import Spell, Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import in_reach, kills, under_fire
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


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, near ``order.spot``: a town's gate or any square of Sosaria
    the party can stand on. Any fight counts, one on the way there too.

    Its prey is every hostile monster in sight, a pirate or a dragon as any
    other (the user, 2026-12-19). It attacks any beside it, even one in the
    water. Else Go walks it beside the nearest prey, all of them its goals in
    one walk, so it keeps the way it chose while they move, unless the shots
    on the way could kill (fire.kills). Prey in sight with no way to it is
    passed by: the hunt walks on, and something else will come along (the
    user, 2026-12-19).

    Else it walks its round (world/grounds.py), a leg at a time, and never
    passes in place: round the spot's own ground, the land in range of it
    and of the towns that share it that no pirate can reach; then on to the
    ground of each town it can walk to with no step in a pirate's reach
    (the user, 2026-12-18: patrol away from the coast), and back. Every
    monster on Sosaria walks straight at the party and stops at the first
    water or mountains, and the game keeps it until it dies: a party that
    stayed by one town would meet only those with a clear way, and in the
    end none. On the way a step in a pirate's reach counts ten, and one in a
    shot's reach what the shots may take (fire.py); no step is onto a gate.
    A spot with no ground to walk fails: no ground. Where nothing comes, the
    hunt does not end by itself: the planner's budget for the errand ends it,
    and the next begins by the town nearest to where the round has come."""
    if order.memory.get("fought"):
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    legs, shore = _round(order, chart)
    off = frozenset({(p.x, p.y) for p in (order.spot, *order.places) if p.map_id == SOSARIA})  # into a town
    prey = {(f.x, f.y) for f in sight.figures if f.hostile}
    attacked = _attack(sight, chart, prey)
    if attacked:
        return attacked
    goals = _beside(sight, chart, prey) - off
    if _unhurt(sight, chart, goals, off):
        return Walk(SOSARIA, tuple(sorted(goals)), off=off, wary=shore, trip="prey")
    return _leg(order, (sight.x, sight.y), legs, off, shore) or Failed("no ground")


def _leg(
    order: Order, here: Square, legs: list[set[Square]], off: frozenset[Square], shore: frozenset[Square]
) -> Walk | None:
    """The walk to the leg of the round that is next: once the party stands
    on one, the one after it. Go answers whether it can be walked. None: the
    round has no two squares to walk between."""
    if len(set().union(*legs)) < 2:
        return None
    leg = order.memory.get("leg", 0) % len(legs)  # a hunt saved before the round had these legs
    if here in legs[leg]:  # that leg walked: on to the next
        leg += 1
    order.memory["leg"] = next(k % len(legs) for k in range(leg, leg + len(legs)) if legs[k % len(legs)] - {here})
    goals = legs[order.memory["leg"]] - {here}
    # trip: only so that each leg has a Go of its own (hands.py).
    return Walk(SOSARIA, tuple(sorted(goals)), off=off, wary=shore, trip=f"leg {order.memory['leg']}")


def _round(order: Order, chart: Chart) -> tuple[list[set[Square]], frozenset[Square]]:
    """The round's legs and the land in a pirate's reach, as the chart had
    them when the hunt began."""
    if "round" not in order.memory:
        spot = (order.spot.x, order.spot.y)
        places = tuple((p.x, p.y) for p in order.places if p.map_id == SOSARIA)
        order.memory["shore"] = grounds.shore(chart, grounds.landmass(chart, spot))
        order.memory["round"] = grounds.round_(chart, spot, places, order.memory["shore"])
    legs = [{tuple(at) for at in leg} for leg in order.memory["round"]]
    return legs, frozenset(tuple(at) for at in order.memory["shore"])


def step_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of every shot's reach (fire.py): to the nearest square in sight
    the party can stand on, where a rest may pass turns."""
    if not in_reach(sight, (sight.x, sight.y), chart):
        return Done()
    craft = Transport(sight.craft)
    out = tuple(at for at in sight.seen if chart.open_to(SOSARIA, *at, craft) and not in_reach(sight, at, chart))
    return Walk(SOSARIA, out) if out else Failed("no way")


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
