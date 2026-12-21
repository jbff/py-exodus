"""The stats autoplay buys at the shrines, said once: the numbers for both
autoplays, and for Autoplay 2.0 who buys what, and in which order.

The combat sweet spot: strength and dexterity for fighters, a little less
for those who fight second, dexterity enough to hit for the casters, and a
caster's own stat to the game's most (``constants.STAT_MOST``).
"""
from __future__ import annotations

from collections.abc import Sequence
from functools import cache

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
    whose Wisdom gives the most buys it for the cure (``_cure``). The dead
    count: they are raised again."""
    wanted = [_own(c.profession) for c in party]
    if party and not any("wisdom" in w for w in wanted):
        cures = [_cure(c.profession, c.race) for c in party]
        # Of two as good, the one with fewer stats to buy.
        healer = max(range(len(party)), key=lambda i: (cures[i][0], -len(cures[i][1])))
        wanted[healer] = {**wanted[healer], **cures[healer][1]}
    return [{stat: min(n, _cap(c.race, stat)) for stat, n in w.items()} for c, w in zip(party, wanted)]


def stats_short(party: Sequence[Character]) -> list[dict[str, int]]:
    """By member, the points still wanted of each stat they are short of. A
    member who is dead or in ashes wants none."""
    return [
        {} if c.is_disabled() else {stat: n - getattr(c, stat) for stat, n in w.items() if n > getattr(c, stat)}
        for c, w in zip(party, targets(party))
    ]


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
def _cure(profession: Profession, race: Race) -> tuple[int, dict[str, int]]:
    """The most magic such a member's Wisdom can ever give, and the least to
    buy for ALCORT, or for all of it if that is less. Where Wisdom alone gives
    none (the magic is the lower of two parts), Intelligence goes with it."""
    most = _cap(race, "wisdom")
    if _with(profession, 0, most).mp_max_parts()[1] is None:
        return 0, {}
    alone = _with(profession, 0, most).compute_max_mp() > 0

    def magic(n: int) -> int:
        return _with(profession, 0 if alone else min(n, _cap(race, "intelligence")), n).compute_max_mp()

    enough = min(Spell.ALCORT.cost, magic(most))
    n = next(n for n in range(most + 1) if magic(n) >= enough)
    return magic(most), dict.fromkeys(("wisdom",) if alone else ("wisdom", "intelligence"), n)


def _with(profession: Profession, intelligence: int, wisdom: int) -> Character:
    """Somebody of the class with those stats, to ask the game's rules of."""
    return Character(profession=profession, intelligence=intelligence, wisdom=wisdom)
