"""The one place the quest planner reads a real Party."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection
from functools import cache, lru_cache
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import ArmorType, Spell, Transport, WeaponType
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS
from py_exodus.entities.party import mana_a_tick
from py_exodus.entities.gear import (
    SMITH_GEAR,
    SMITH_KINDS,
    Holder,
    can_ready,
    can_wear,
    settled,
    smith_prices,
    to_buy,
)
from py_exodus.entities.stat_targets import cure_to_come, stats_short
from py_exodus.quest.view import CARDS, EXOTIC_KINDS, Member, Spot, View, kept, no_trips

_CASTLE = MAP_NAME_TO_ID["EXODUS"]  # the Castle of Death


def _can(c: Any, spell: Spell) -> bool:
    return spell.castable_with(c.profession, int(c.max_mp))


def _member(c: Any, short: dict[str, int]) -> Member:
    # Each Exotic readied or in the pack (the rule the game's end needs).
    exotics = (
        c.weapon == WeaponType.EXOTIC or c.weapons.get(WeaponType.EXOTIC, 0) > 0,
        c.armor == ArmorType.EXOTIC or c.armors.get(ArmorType.EXOTIC, 0) > 0,
    )
    return Member(
        level=int(c.level),
        hp=int(c.hp),
        max_hp=int(c.max_hp),
        mp=int(c.mp),
        max_mp=int(c.max_mp),
        food=int(c.food),
        alive=not c.is_disabled(),
        ashes=c.is_disabled() and not c.is_dead(),
        poisoned=c.status.name == "POISONED",
        ready_to_rise=0 if c.is_disabled() else c.levels_due(),
        held_back=not c.is_disabled() and c.lord_british_refusal() == "mark",
        gold=int(c.gold),
        armed=c.weapon != WeaponType.NONE,
        armoured=c.armor != ArmorType.NONE,
        can_heal=_can(c, Spell.SANCTU),
        can_heal_well=_can(c, Spell.SANCTU_MANI),
        can_cure=_can(c, Spell.ALCORT),
        can_raise=_can(c, Spell.SURMANDUM),
        can_stop=Spell.ALTAIR.castable_with(c.profession, int(c.mp)),
        can_open=_can(c, Spell.APPAR_UNEM),
        mp_a_turn=mana_a_tick(c.profession),
        marks=frozenset(n for n, v in zip(MARK_SLOTS, c.marks) if v),
        exotics=frozenset(name for name, has in zip(EXOTIC_KINDS, exotics) if has),
        stats_short=sum(short.values()),
    )


#: By smith: who may use a piece, and where a Character has the one in use
#: and the others.
_HELD = dict(zip(SMITH_KINDS, ((can_ready, "weapon", "weapons"), (can_wear, "armor", "armors"))))


def ranked(smith: str) -> tuple[Any, ...]:
    """The smith's kind of gear, the best first, and nothing last."""
    best = SMITH_GEAR[smith].best
    return (*best, type(best[0]).NONE)


@cache
def _allowed(profession: Any, smith: str) -> frozenset[Any]:
    """What the class may use of it."""
    return frozenset(p for p in SMITH_GEAR[smith].best if _HELD[smith][0](profession, p))


def holders(living: list[Any], smith: str) -> dict[int, Holder]:
    """What each of the living has of it, by their place among them."""
    _, used, pack = _HELD[smith]
    return {
        i: Holder(
            _allowed(c.profession, smith),
            getattr(c, used),
            tuple(p for p, n in getattr(c, pack).items() for _ in range(n)),
        )
        for i, c in enumerate(living)
    }


def equip(living: list[Any], smith: str, after: dict[int, Holder]) -> None:
    """Each has what ``after`` says: the paper game's readying."""
    _, used, pack = _HELD[smith]
    for i, h in after.items():
        setattr(living[i], used, h.used)
        setattr(living[i], pack, dict(Counter(h.pack)))


@lru_cache(maxsize=64)
def _gear(held: tuple[Holder, ...], smith: str, gold: int) -> tuple[bool, bool, bool]:
    """Whether each uses the best there is for them, whether the smith would
    buy something that is left once they do, and whether ``gold`` buys one
    of them a better piece from him (entities/gear ``settled``). Worked out
    once for what the living ``held`` have, asked for at every look."""
    after = settled(ranked(smith), dict(enumerate(held)))
    spare = any(piece in SMITH_GEAR[smith].sold for h in after.values() for piece in h.pack)
    kitted = all(h.used == held[i].used for i, h in after.items())
    return kitted, spare, _better(smith, {i: (h.allowed, h.used) for i, h in after.items()}, gold) is not None


def better(living: list[Any], smith: str, best: list[Any], gold: int) -> tuple[int, Any] | None:
    """What ``gold`` buys from the smith, for whom of the living (an index)
    and which piece: the best that betters what one has (``best``), for the
    one with the worst. None: it buys nobody anything better."""
    return _better(smith, {i: (_allowed(c.profession, smith), own) for i, (c, own) in enumerate(zip(living, best))}, gold)


def _better(smith: str, members: dict[int, tuple[Collection[Any], Any]], gold: int) -> tuple[int, Any] | None:
    return to_buy(ranked(smith).index, smith_prices(smith), members, gold)


def view_of(
    party: Any, at: Spot, signals: frozenset[str] = frozenset(), *, moored: bool = False,
    tolls: dict[str, int] | None = None, trips: Callable[[str, Spot | None], float] = no_trips,
    below: Callable[[Spot | None], int | None] = View.below, over: Callable[[Spot | None, str | None], int | None] = View.over,
    known: frozenset[str] = frozenset(), fed_for_gate: Callable[[], bool] = View.fed_for_gate,
) -> View:  # fmt: skip
    """``known``: what the party has done that only whoever looks can tell
    (the Castle's plan), for ``done``.
    ``moored``: the party has left a ship where it can go back to it.
    ``tolls``: what the dangers in sight may cost (View.tolls). ``trips``:
    what a trip below ground may (View.trips). ``below``: the turns of the way
    there below ground (View.below). ``over``: those of a walk over Sosaria
    by moongate (View.over). ``fed_for_gate``: whether it has the food for a
    step through one (View.fed_for_gate)."""
    # Asked of the characters, not through the party's hold on them: at every look.
    members = tuple(getattr(m, "character", m) for m in party.members)
    seen = tuple(map(_member, members, stats_short(members)))
    living, gold = [m for m in members if not m.is_disabled()], int(party.gold) - kept(seen)
    gear = {smith: _gear(tuple(holders(living, smith).values()), smith, gold) for smith in SMITH_KINDS}
    done = {"win": party.exodus_defeated, "at_castle": at.map_id == _CASTLE, "cure_learnt": not cure_to_come(members)}
    return View(
        members=seen,
        gold=int(party.gold),
        torches=int(party.torches),
        keys=int(party.keys),
        gems=int(party.gems),
        powders=int(party.powder),
        cards=frozenset(n for n in CARDS if any(m.cards[CARD_SLOTS.index(n)] > 0 for m in living)),
        ship=moored or party.transport == Transport.SHIP,
        kitted=all(kitted for kitted, _, _ in gear.values()),
        spares=frozenset(smith for smith, (_, spare, _) in gear.items() if spare),
        buys=frozenset(smith for smith, (_, _, buys) in gear.items() if buys),
        at=at,
        signals=frozenset(signals),
        tolls=tolls or {},
        trips=trips,
        below=below,
        over=over,
        fed_for_gate=fed_for_gate,
        done=frozenset(name for name, so in done.items() if so) | known,
    )
