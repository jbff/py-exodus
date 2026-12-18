"""The jobs done out of doors or wherever the party is: casting, resting,
hunting, stepping out of a shot's reach, walking through one, and fighting
a shooter."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import cache

from py_exodus.constants import Spell, Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SIZE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Member, Sight
from py_exodus.hands.fire import SHOOTERS, ashore, in_reach, kills, under_fire
from py_exodus.hands.go import KEYS, in_the_way
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, forget_served
from py_exodus.hands.route import find
from py_exodus.hands.shops import hurt
from py_exodus.hands.town_jobs import fed_first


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


_SMALL_HEAL = 30  # hit points at most

#: By need; of two that would do, the first is cast. The big heal, dear for what
#: it gives, is for those who lack more than the small one can give.
SPELLS = {
    "hp": (
        Prayer(Spell.SANCTU_MANI, lambda m, percent: hurt(m, percent) * (m.max_hp - m.hp > _SMALL_HEAL)),
        Prayer(Spell.SANCTU, hurt),
    ),
    "cured": (Prayer(Spell.ALCORT, lambda m, _: m.status == "poisoned"),),
    "alive": (Prayer(Spell.SURMANDUM, lambda m, _: m.status == "dead"),),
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


_RANGE = 8  # steps from a town's gate: near enough to duck in
_LINK = 2 * _RANGE  # two towns whose ranges meet share their ground
_PATIENCE = 150  # turns without a fight
_LET_BE = frozenset({"pirate"})  # monsters that are never attacked
#: The round of the hunting ground: its edge north, east, south and west of
#: the towns' middle, ``_RIM`` steps deep.
_LEGS = ((0, -1), (1, 0), (0, 1), (-1, 0))
_RIM = 2


def hunt(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight, near ``order.spot``: a town's gate or any square of Sosaria.
    Any fight counts, one on the way there too.

    Its ground is the land in range of the spot and of the towns of
    ``order.places`` that share it, that no pirate can reach (fire.py). The
    party stays in range, counted in steps as if nothing were in the way,
    and off the gates. It goes up to the nearest monster in range that it
    can walk to, and attacks any beside it, even one in the water. Else it
    walks a round of the ground, from town to town: every monster on Sosaria walks straight at the party, so one that
    stands still meets only those with a clear way, and those all at once.
    Off the ground a step counts ten. It passes only where it can walk
    nowhere and a monster is in sight, to wait for it to come. With nothing
    to go up to, a town with no ground fails: no ground. It does not step
    into a shot's reach; when its only way does, it fails: under fire."""
    if order.memory.get("fought"):
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    here, gates = (sight.x, sight.y), _gates(order)
    ground = _ground(order, chart, gates)
    if min(_steps(here, gate) for gate in gates) > _RANGE:
        return Walk(SOSARIA, tuple(sorted(ground))) if ground else Failed("no ground")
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
    blocked = (in_the_way(sight, prey) - prey) | _edge(gates) | set(gates)
    coast = _in_range(gates) - ground
    legs = _legs(gates, ground)
    leg = order.memory.get("leg", 0)
    if here in legs[leg]:  # that leg walked: on to the next
        leg = order.memory["leg"] = (leg + 1) % len(_LEGS)
    goals = [prey] + [legs[(leg + i) % len(_LEGS)] - {here} for i in range(len(_LEGS))]
    for i, squares in enumerate(goals):
        route = find(chart, SOSARIA, here, squares, craft=sight.craft, blocked=blocked | under_fire(sight, chart),
                     wary=coast)
        if route:  # one step, and a new look: they move at every turn
            if i:  # a leg that can't be walked now is passed over
                order.memory["leg"] = (leg + i - 1) % len(_LEGS)
            return Do(beside[route.squares[0]])
    if any(find(chart, SOSARIA, here, squares, craft=sight.craft, blocked=blocked) for squares in goals):
        return Failed("under fire")
    return Do("space") if prey else Failed("no way" if ground else "no ground")


def _gates(order: Order) -> tuple[Square, ...]:
    """The spot, and the gates of the towns that share its ground."""
    spot = (order.spot.x, order.spot.y)
    near = {(p.x, p.y) for p in order.places if p.map_id == SOSARIA and 0 < _steps(spot, (p.x, p.y)) <= _LINK}
    return spot, *sorted(near)


def _ground(order: Order, chart: Chart, gates: tuple[Square, ...]) -> set[Square]:
    """The land in range out of every pirate's reach, as the chart had it
    when the hunt began."""
    if "ground" not in order.memory:
        order.memory["ground"] = sorted(
            at for at in _in_range(gates)
            if chart.open_to(SOSARIA, *at, Transport.FOOT) and not chart.takes_away(SOSARIA, *at) and ashore(chart, at)
        )  # fmt: skip
    return {tuple(at) for at in order.memory["ground"]}


def _legs(gates: tuple[Square, ...], ground: set[Square]) -> list[set[Square]]:
    """The ground's edge on each side of the towns' middle."""
    offsets = [_offset(gates[0], gate) for gate in gates]
    middle = tuple((p + round(sum(d) / len(gates))) % SIZE for p, d in zip(gates[0], zip(*offsets)))
    legs = []
    for ux, uy in _LEGS:
        side = {
            at: _steps(middle, at) for at in ground
            if (d := _offset(middle, at)) and d[0] * ux + d[1] * uy >= max(abs(d[0] * uy), abs(d[1] * ux))
        }  # fmt: skip
        far = max(side.values(), default=0)
        legs.append({at for at, steps in side.items() if steps >= far - _RIM})
    return legs


def _offset(a: Square, b: Square) -> Square:
    """From ``a`` to ``b`` the short way, on Sosaria, which goes round."""
    return ((b[0] - a[0] + SIZE // 2) % SIZE - SIZE // 2, (b[1] - a[1] + SIZE // 2) % SIZE - SIZE // 2)


def _steps(a: Square, b: Square) -> int:
    """Between two squares of Sosaria, as if nothing were in the way."""
    return sum(map(abs, _offset(a, b)))


@cache
def _in_range(gates: tuple[Square, ...]) -> frozenset[Square]:
    return frozenset(
        ((gx + dx) % SIZE, (gy + dy) % SIZE)
        for gx, gy in gates for dx in range(-_RANGE, _RANGE + 1) for dy in range(-_RANGE, _RANGE + 1)
        if abs(dx) + abs(dy) <= _RANGE
    )  # fmt: skip


@cache
def _edge(gates: tuple[Square, ...]) -> frozenset[Square]:
    """The squares just out of range."""
    far = _RANGE + 1
    ring = {
        ((gx + dx) % SIZE, (gy + dy) % SIZE)
        for gx, gy in gates for dx in range(-far, far + 1) for dy in (abs(dx) - far, far - abs(dx))
    }  # fmt: skip
    return frozenset(ring - _in_range(gates))


def step_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out of every shot's reach (fire.py): to the nearest square in sight
    the party can stand on."""
    if not in_reach(sight, (sight.x, sight.y), chart):
        return Done()
    craft = Transport(sight.craft)
    out = tuple(at for at in sight.seen if chart.open_to(SOSARIA, *at, craft) and not in_reach(sight, at, chart))
    return Walk(SOSARIA, out) if out else Failed("no way")


def walk_through(order: Order, sight: Sight, chart: Chart) -> Next:
    """To ``order.spot``, the place of the errand it serves (its square on
    Sosaria, or its town's gates), through the reach of shots that bars every
    other way, as little as it can. Before each step it checks that the
    shots of the rest of the way kill nobody: else it fails, would kill.
    With no reach on the way as it sets out, there is nothing to walk
    through."""
    spot, here, set_out = order.spot, (sight.x, sight.y), order.memory.get("through", False)
    if spot is None or sight.map_id != SOSARIA:  # once on its way, a gate took it in
        return Done() if set_out else Failed("elsewhere")
    goals = [(spot.x, spot.y)] if spot.map_id == SOSARIA else list(chart.ways_in(spot.map_id))
    if here in goals:
        return Done() if set_out else Failed("no reach on the way")
    route = find(chart, SOSARIA, here, goals, craft=sight.craft, wary=under_fire(sight, chart))
    if route is None:
        return Failed("no way")
    if not set_out and not any(in_reach(sight, at, chart) for at in route.squares):
        return Failed("no reach on the way")
    if kills(sight, route.squares, chart):
        return Failed("would kill")
    order.memory["through"] = True
    return Walk(SOSARIA, tuple(goals), through=True)


def engage(order: Order, sight: Sight, chart: Chart) -> Next:
    """One fight with a shooter in sight (a pirate, or a dragon): the party
    goes beside it, through its reach, and attacks it. One that comes beside
    the party starts the fight itself."""
    if order.memory.get("fought"):
        return Done()
    shooters = {(f.x, f.y) for f in sight.figures if f.name in SHOOTERS}
    if sight.map_id != SOSARIA or not shooters:
        return Failed("nobody to fight")
    here = (sight.x, sight.y)
    beside = {chart.on_map(SOSARIA, here[0] + dx, here[1] + dy): key for (dx, dy), key in KEYS.items()}
    attacked = next((key for at, key in beside.items() if at in shooters), None)
    if attacked:
        return Do("a", (("attack:direction", attacked),))
    craft = Transport(sight.craft)
    goals = {
        at for x, y in shooters for dx, dy in KEYS
        if chart.open_to(SOSARIA, *(at := chart.on_map(SOSARIA, x + dx, y + dy)), craft)
    }  # fmt: skip
    return Walk(SOSARIA, tuple(sorted(goals)), through=True) if goals else Failed("no way")
