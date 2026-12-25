"""Risk: what a danger may cost the party, in gold, from the game's own odds.

One rule, read by the planner (a way with a risk) and by the hands (a walk
under fire): a danger is priced as the chance of each thing it may do, times
what that takes: a raising for a member who dies, a cure for one poisoned,
its price at the grocer's for food lost, and the game when nobody is left.
It is worth taking for what brings more
gold than that. A danger that must be met to live is not weighed here: a
chance of death beats a sure one, and whoever asks knows which it is.

The dangers priced: the shots of a walk through a shooter's reach
(world/shots.py), the trap of a chest opened by hand (world/chests.py), and
the traps and gremlins a way below ground crosses (world/dungeon.py).

A route has its own, smaller sum for a square that may hurt (a shot's reach,
a dungeon's trap): the hit points the party may expect to lose there, as
steps, at ``STEPS_A_HIT_POINT``.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence
from functools import cache
from math import ceil, comb, prod

from py_exodus.entities.upkeep import CURE, FOOD, fee, healer_prices, piece_prices

#: What a hit point the party may expect to lose on a square counts for on
#: a route, in steps: the one rate of every walk, above ground and below.
STEPS_A_HIT_POINT = 1

#: A lost game, in raisings: far more than raising everyone, as nobody is
#: left to pay for it. The rule's own figure.
LOST_IN_RAISINGS = 10


def worth(toll: int, brings: int) -> bool:
    """Whether a danger priced at ``toll`` is worth what brings ``brings``
    gold, or what keeps the party from a loss of ``brings`` (``sure``)."""
    return toll < brings


def sure(fees: int, wiped: bool) -> int:
    """What deaths that are sure cost, by the same prices: ``fees`` to bring
    the dead back, and the game if nobody is left (``wiped``)."""
    return fees + wiped * lost_game()


def undodged(disarm: int) -> float:
    """The chance that a trap is not dodged by a member who dodges it
    ``disarm`` times in ``ROLLS`` (chests.disarm_factor)."""
    from py_exodus.world.chests import ROLLS

    return 1 - min(disarm, ROLLS) / ROLLS


def shots(hps: Sequence[int], turns: int) -> int:
    """The toll of ``turns`` turns in a shooter's reach for living members
    with these hit points: on each a shot is fired ``FIRES`` times in
    ``ROLLS``, and a shot takes one of ``SURFACE_HITS`` from each of them."""
    from py_exodus.world.shots import FIRES, ROLLS

    fired = FIRES / ROLLS
    cases = (
        comb(turns, hits) * fired**hits * (1 - fired) ** (turns - hits) * _loss([_taken(hits, hp) for hp in hps])
        for hits in range(1, turns + 1)
    )
    return ceil(sum(cases))


def two_shots() -> int:
    """The hit points that two shots cannot take: one more than twice the
    most a shot takes. A member with as many is not killed on a walk up to
    a shooter that draws two volleys, and few draw more (the tree's
    ``shot_proof``)."""
    from py_exodus.world.shots import SURFACE_MOST

    return 2 * SURFACE_MOST + 1


def trap(hps: Sequence[int], opener: int, disarm: int, level: int = 0) -> int:
    """The toll of a chest opened by hand by the member at ``opener`` of
    these living, who dodges a trap ``disarm`` times in ``ROLLS``
    (chests.disarm_factor): one chest in ``TRAPPED`` has a trap, of a kind
    as ``trap_kind`` rolls it. The bomb takes one of its hits on the
    dungeon level ``level`` (``bomb_hits``; 0 on Sosaria too) from everyone
    and the acid its own from the opener; poison wants a cure for the
    opener, and gas one for everyone. The booty a bomb leaves none of is
    not counted here: it is out of what the chest brings
    (upkeep.chest_gold_hand)."""
    from py_exodus.world.chests import BOMB, ROLLS, TRAP_ACID, TRAP_GAS, TRAP_POISON, acid, trap_odds

    sprung = {kind: chance * undodged(disarm) for kind, chance in trap_odds().items()}
    burnt = [_struck(hp, tuple(map(acid, range(ROLLS)))) if i == opener else 0 for i, hp in enumerate(hps)]
    cure = healer_prices()[CURE]
    return ceil(
        sprung[BOMB] * _bombed(hps, level) + sprung[TRAP_ACID] * _loss(burnt)
        + sprung[TRAP_POISON] * cure + sprung[TRAP_GAS] * cure * len(hps)
    )  # fmt: skip


def crossing(hps: Sequence[int], disarm: int, traps: Sequence[int], gremlins: int, members: int) -> int:
    """The toll of a way below ground that crosses a trap on each of the
    levels ``traps`` (counted from 0) and ``gremlins`` squares of gremlins,
    for these living of a party of ``members``. A trap is dodged for
    everyone ``disarm`` times in ``ROLLS`` by the first member, or takes
    the bomb of its level from each of the living. Each is weighed as a
    chest's bomb is, at the hit points they have now: what one trap takes
    is not taken off before the next. Gremlins take their food from one
    member picked among them all, and nothing from a dead one: it is
    priced as the grocer sells it."""
    from py_exodus.world.dungeon import GREMLINS_TAKE

    bombs = sum(undodged(disarm) * _bombed(hps, level) for level in traps)
    return ceil(bombs + gremlins * GREMLINS_TAKE * piece_prices()[FOOD] * len(hps) / max(1, members))


def _bombed(hps: Sequence[int], level: int) -> float:
    """Gold for a bomb on dungeon level ``level`` among these living."""
    from py_exodus.world.chests import bomb_hits

    return _loss([_struck(hp, bomb_hits(level)) for hp in hps])


def _loss(falls: Sequence[float]) -> float:
    """Gold for one blow that kills each of the living with these chances,
    each by its own roll: a raising for each, and the game if all die."""
    return sum(falls) * fee("dead") + prod(falls) * lost_game()


def lost_game() -> int:
    """A lost game, in gold."""
    return LOST_IN_RAISINGS * fee("dead")


@cache
def _struck(hp: int, rolls: tuple[int, ...]) -> float:
    """The chance that one blow, which takes one of ``rolls``, takes ``hp`` or more."""
    return sum(roll >= hp for roll in rolls) / len(rolls)


@cache
def _taken(hits: int, hp: int) -> float:
    """The chance that ``hits`` shots take ``hp`` or more in all. The sums
    are worked out only where they can fall on either side of ``hp``."""
    from py_exodus.world.shots import SURFACE_HITS, SURFACE_MOST

    if hp > hits * SURFACE_MOST:
        return 0.0
    if hp <= hits * min(SURFACE_HITS):
        return 1.0
    return sum(chance for taken, chance in _sums(hits).items() if taken >= hp)


@cache
def _sums(hits: int) -> dict[int, float]:
    """What ``hits`` shots take in all, each sum with its chance."""
    from py_exodus.world.shots import SURFACE_HITS

    if not hits:
        return {0: 1.0}
    one = Counter(SURFACE_HITS)  # each hit a shot may take, and on how many rolls
    sums: dict[int, float] = defaultdict(float)
    for taken, chance in _sums(hits - 1).items():
        for hit, rolls in one.items():
            sums[taken + hit] += chance * rolls / len(SURFACE_HITS)
    return dict(sums)
