"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, and stepping out of a shot's reach."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from py_exodus.constants import Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SIZE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import in_reach, under_fire
from py_exodus.hands.go import KEYS, in_the_way
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, forget_served
from py_exodus.hands.route import find
from py_exodus.hands.shops import hurt
from py_exodus.hands.town_jobs import fed_first


@dataclass(frozen=True)
class Prayer:
    """A spell of the Cleric's book, cast on one member."""

    letter: str
    cost: int  # in MP
    #: How badly a member needs it, with the order's amount; 0: not at all.
    lack: Callable[[Member, int], float]


_SMALL_HEAL = 30  # hit points at most

#: By need; of two that would do, the first is cast. The big heal, dear for what
#: it gives, is for those who lack more than the small one can give.
SPELLS = {
    "hp": (
        Prayer("k", 50, lambda m, percent: hurt(m, percent) * (m.max_hp - m.hp > _SMALL_HEAL)),
        Prayer("c", 10, hurt),
    ),
    "cured": (Prayer("h", 35, lambda m, _: m.status == "poisoned"),),
    "alive": (Prayer("n", 65, lambda m, _: m.status == "dead"),),
}


def cast(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody lacks ``order.need``. The worst off comes first, of those there
    is magic for. Ashes are past a raising."""
    if order.need not in SPELLS:
        return Failed("not built")
    members = dict(enumerate(sight.members, 1))
    lacks = {
        (i, s): lack for i, m in members.items() for s in SPELLS[order.need] if (lack := s.lack(m, order.amount))
    }
    trials = {(i, s): f"{s.letter} for {i}, lacking {lack}" for (i, s), lack in lacks.items()}
    forget_served(order, trials.values())
    if not lacks:
        ashes = order.need == "alive" and any(m.status == "ashes" for m in sight.members)
        return Failed("ashes") if ashes else Done()
    casts = [(i, s) for i, s in lacks if _caster(sight, s)]
    if not casts:
        return Failed("no magic")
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
    on Sosaria and only at every 4th anywhere else."""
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
    # A small pool need only be full.
    "healers_mp": lambda living, mp: all(m.mp >= min(mp, m.max_mp) for m in _casters(living, "hp")),
}


_RANGE = 8  # steps from the hunt's centre
_PATIENCE = 150  # turns without a fight
_LET_BE = frozenset({"pirate"})  # monsters that are never attacked
#: A round of the hunting ground: north, east, south and west of its centre,
#: each leg reached at ``_FAR`` steps from the centre or more.
_LEGS = ((0, -1), (1, 0), (0, 1), (-1, 0))
_FAR = _RANGE - 3


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, near ``order.spot``: a town's gate or any square of Sosaria.
    Any fight counts, one on the way there too.

    The party stays in range, counted in steps as if nothing were in the way,
    and off the spot itself. It goes up to the nearest monster in range that it
    can walk to, and attacks any beside it, even one in the water. Else it
    walks a round of the ground: every monster on Sosaria walks straight at
    the party, so one that stands still meets only those with a clear way,
    and those all at once. It passes only where it can walk nowhere and a
    monster is in sight, to wait for it to come. It does not step into a
    shot's reach; when its only way does, it fails: under fire."""
    if order.memory.get("fought"):
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    here, centre = (sight.x, sight.y), (order.spot.x, order.spot.y)
    if _steps(here, centre) > _RANGE:
        return Walk(SOSARIA, (centre,))
    if order.memory.get("last_turn") != sight.turn:  # those of other orders don't count
        order.memory["last_turn"] = sight.turn
        order.memory["hunted"] = order.memory.get("hunted", 0) + 1
    if order.memory["hunted"] > _PATIENCE:
        return Failed("nothing came")

    prey = {(f.x, f.y) for f in sight.figures if f.hostile and f.name not in _LET_BE}
    beside = {chart.on_map(SOSARIA, here[0] + dx, here[1] + dy): key for (dx, dy), key in KEYS.items()}
    attacked = next((key for at, key in beside.items() if at in prey), None)
    if attacked:
        return Do("a", (("attack:direction", attacked),))
    blocked = (in_the_way(sight, prey) - prey) | _edge(centre) | {centre}
    leg = order.memory.get("leg", 0)
    if here in _leg(centre, leg):  # that leg walked: on to the next
        leg = order.memory["leg"] = (leg + 1) % len(_LEGS)
    goals = [prey] + [_leg(centre, (leg + i) % len(_LEGS)) - {here} for i in range(len(_LEGS))]
    for i, squares in enumerate(goals):
        route = find(chart, SOSARIA, here, squares, craft=sight.craft, blocked=blocked | under_fire(sight, chart))
        if route:  # one step, and a new look: they move at every turn
            if i:  # a leg that can't be walked now is passed over
                order.memory["leg"] = (leg + i - 1) % len(_LEGS)
            return Do(beside[route.squares[0]])
    if any(find(chart, SOSARIA, here, squares, craft=sight.craft, blocked=blocked) for squares in goals):
        return Failed("under fire")
    return Do("space") if prey else Failed("no way")


def _leg(centre: Square, leg: int) -> set[Square]:
    """The squares of a leg of the round: far out in range, on its side."""
    (x, y), (ux, uy) = centre, _LEGS[leg]
    return {
        ((x + dx) % SIZE, (y + dy) % SIZE)
        for dx in range(-_RANGE, _RANGE + 1) for dy in range(-_RANGE, _RANGE + 1)
        if _FAR <= abs(dx) + abs(dy) <= _RANGE and dx * ux + dy * uy >= max(abs(dx * uy), abs(dy * ux))
    }  # fmt: skip


def _steps(a: Square, b: Square) -> int:
    """Between two squares of Sosaria, which goes round."""
    return sum(min((p - q) % SIZE, (q - p) % SIZE) for p, q in zip(a, b))


def _edge(centre: Square) -> set[Square]:
    """The squares just out of range."""
    x, y = centre
    far = _RANGE + 1
    return {((x + dx) % SIZE, (y + dy) % SIZE) for dx in range(-far, far + 1) for dy in (abs(dx) - far, far - abs(dx))}


def step_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of every shot's reach (fire.py): to the nearest square in sight
    the party can stand on."""
    if not in_reach(sight, (sight.x, sight.y), chart):
        return Done()
    craft = Transport(sight.craft)
    out = tuple(at for at in sight.seen if chart.open_to(SOSARIA, *at, craft) and not in_reach(sight, at, chart))
    return Walk(SOSARIA, out) if out else Failed("no way")
