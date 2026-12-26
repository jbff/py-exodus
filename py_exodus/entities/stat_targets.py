"""The stats autoplay buys at the shrines, said once: the numbers for both
autoplays, and for Autoplay 2.0 who buys what, and in which order.

The combat sweet spot: strength and dexterity for fighters, a little less
for those who fight second, dexterity enough to hit for the casters, and a
caster's own stat to the game's most (``constants.STAT_MOST``).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import cache
from itertools import product

from py_exodus.constants import RACE_CAPS, STAT_MOST, Profession, Race, Spell, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.gear import can_ready

MELEE_STR, MELEE_DEX = 66, 74
SECOND_STR, SECOND_DEX = 55, 60
CASTER_DEX = 40  # to hit, for everyone
#: Magic first: with a healer's and a wizard's, every later trip comes sooner.
BUYING_ORDER = ("wisdom", "intelligence", "dexterity", "strength")


def targets(party: Sequence[Character]) -> list[dict[str, int]]:
    """By member, the stats to buy and how far, no further than the race can
    have them. Where nobody's Wisdom gives magic point for point, the one
    who can have the most magic for the cure buys it (``_cure``). The dead
    count: they are raised again."""
    return _targets(tuple((c.profession, c.race, c.intelligence, c.wisdom) for c in party))


@cache
def _targets(party: tuple[tuple[Profession, Race, int, int], ...]) -> list[dict[str, int]]:
    """Their classes and races say it all, but by which stat a Druid comes to
    the cure: that hangs on the Intelligence and the Wisdom they have."""
    wanted = [_own(profession) for profession, *_ in party]
    if party and not any("wisdom" in w for w in wanted):
        cures = [_cure(*who) for who in party]
        # Of two as good, the one with fewer stats to buy.
        healer = max(range(len(party)), key=lambda i: (cures[i][0], -len(cures[i][1])))
        wanted[healer] = {**wanted[healer], **cures[healer][1]}
    return [{stat: min(n, _cap(race, stat)) for stat, n in w.items()} for (_, race, *_), w in zip(party, wanted)]


def stats_short(party: Sequence[Character]) -> list[dict[str, int]]:
    """By member, the points still wanted of each stat they are short of. A
    member who is dead or in ashes wants none."""
    return [
        {} if c.is_disabled() else {stat: n - getattr(c, stat) for stat, n in w.items() if n > getattr(c, stat)}
        for c, w in zip(party, targets(party))
    ]


def cure_to_come(party: Sequence[Character]) -> bool:
    """Nobody has the magic for ALCORT, and somebody will, once they have
    the stats they are to buy. The dead count here too."""
    if any(Spell.ALCORT.castable_with(c.profession, int(c.max_mp)) for c in party):
        return False
    grown = (
        (c.profession, *(max(getattr(c, stat), w.get(stat, 0)) for stat in ("intelligence", "wisdom")))
        for c, w in zip(party, targets(party))
    )
    return any(Spell.ALCORT.castable_with(who[0], _magic(*who)) for who in grown)


def cure_points(party: Sequence[Character]) -> list[dict[str, int]]:
    """By member, the points that bring the party its cure the soonest: of
    those they are to buy, the fewest that give one of the living the magic
    for ALCORT. All empty but that member's, and that too with the cure
    learnt, or when nobody living comes to it."""
    points: list[dict[str, int]] = [{} for _ in party]
    if cure_to_come(party):
        ways = {i: _to_the_cure(c.profession, c.intelligence, c.wisdom, short.get("intelligence", 0), short.get("wisdom", 0))
                for i, (c, short) in enumerate(zip(party, stats_short(party)))}  # fmt: skip
        first = min((i for i, way in ways.items() if way), key=lambda i: sum(ways[i]), default=None)
        if first is not None:
            points[first] = {stat: n for stat, n in zip(("intelligence", "wisdom"), ways[first]) if n}
    return points


@cache
def _to_the_cure(profession: Profession, intelligence: int, wisdom: int, *short: int) -> tuple[int, ...] | None:
    """The fewest points of Intelligence and of Wisdom, no more than they are
    ``short`` of each, that give the magic for ALCORT; None: not even all do."""
    ways = sorted(product(*(range(n + 1) for n in short)), key=sum)
    magic = ((way, _magic(profession, intelligence + way[0], wisdom + way[1])) for way in ways)
    return next((way for way, most in magic if Spell.ALCORT.castable_with(profession, most)), None)


def cure_shares(cure: Mapping[str, int], points: int) -> dict[str, int]:
    """What ``points`` buy now of the points of each stat that bring the
    ``cure``: each goes to the stat furthest short, so two are raised
    together, and a Ranger, whose magic is the lower half, has some with the
    first of them. Asked again at the second shrine with what is left, it
    says the same. A stat that gets none is left out."""
    left = dict(cure)
    for _ in range(min(points, sum(left.values()))):
        left[max(left, key=left.__getitem__)] -= 1
    return {stat: n - left[stat] for stat, n in cure.items() if n > left[stat]}


def _cap(race: Race, stat: str) -> int:
    return getattr(race, RACE_CAPS[stat])


@cache
def _own(profession: Profession) -> dict[str, int]:
    """What the class buys whoever else is in the party. One with a stat that
    gives magic point for point buys that, and less to fight with."""
    parts = zip(("intelligence", "wisdom"), _with(profession, STAT_MOST, STAT_MOST).mp_max_parts())
    full = {stat: STAT_MOST for stat, magic in parts if magic == STAT_MOST}
    if full:
        return {"strength": SECOND_STR, "dexterity": CASTER_DEX, **full}
    if can_ready(profession, WeaponType.SWORD_P2):  # any +2 weapon tells the fighters from the rest
        return {"strength": MELEE_STR, "dexterity": MELEE_DEX}
    return {"strength": SECOND_STR, "dexterity": SECOND_DEX}


@cache
def _cure(profession: Profession, race: Race, intelligence: int, wisdom: int) -> tuple[int, dict[str, int]]:
    """The most magic the member can have for ALCORT, and the least to buy for
    it, or for all of it if that is less: of Wisdom, or of Intelligence, or of
    both (a Ranger's magic is the lower of two parts). Where either will do (a
    Druid's is the higher), the one that takes fewer points from what they have."""
    if not Spell.ALCORT.castable_with(profession, STAT_MOST):
        return 0, {}

    def magic(stats: tuple[str, ...], n: int) -> int:
        have = {stat: min(n, _cap(race, stat)) for stat in stats}
        return _magic(profession, have.get("intelligence", 0), have.get("wisdom", 0))

    ways = (("wisdom",), ("intelligence",), ("wisdom", "intelligence"))
    most = magic(max(ways, key=lambda way: min(Spell.ALCORT.cost, magic(way, STAT_MOST))), STAT_MOST)  # of equals, the first
    enough = min(Spell.ALCORT.cost, most)
    bars = (dict.fromkeys(way, next(n for n in range(STAT_MOST + 1) if magic(way, n) >= enough))
            for way in ways if magic(way, STAT_MOST) >= enough)  # fmt: skip
    has = {"intelligence": intelligence, "wisdom": wisdom}
    return most, min(bars, key=lambda bar: sum(max(0, n - has[stat]) for stat, n in bar.items()))  # of equals, the first


@cache
def _magic(profession: Profession, intelligence: int, wisdom: int) -> int:
    """The most magic points somebody of the class has with those stats."""
    return _with(profession, intelligence, wisdom).compute_max_mp()


def _with(profession: Profession, intelligence: int, wisdom: int) -> Character:
    """Somebody of the class with those stats, to ask the game's rules of."""
    return Character(profession=profession, intelligence=intelligence, wisdom=wisdom)
