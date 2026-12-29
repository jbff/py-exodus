"""The one place the quest planner reads a real Party."""
from __future__ import annotations

from collections.abc import Callable, Collection
from functools import cache, lru_cache
from typing import Any, NamedTuple

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import ArmorType, Spell, Transport, WeaponType
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS, while_unchanged
from py_exodus.entities.party import mana_a_tick
from py_exodus.entities.gear import (
    SMITH_GEAR,
    SMITH_KINDS,
    Holder,
    best_first,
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


@lru_cache(maxsize=64)
def _gear(held: tuple[Holder, ...], smith: str, gold: int, castle: bool) -> tuple[bool, bool, bool]:
    """Whether each uses the best there is for them, whether the smith would
    buy something that is left once they do, and whether ``gold`` buys one
    of them a better piece from him (entities/gear ``settled``); ``castle``:
    by what is best in the Castle of Death. Worked out
    once for what the living ``held`` have, asked for at every look."""
    ranked = best_first(smith, castle)
    after = settled(ranked, dict(enumerate(held)))
    spare = any(piece in SMITH_GEAR[smith].sold for h in after.values() for piece in h.pack)
    kitted = all(h.used == held[i].used for i, h in after.items())
    return kitted, spare, _better(smith, {i: (h.allowed, h.used) for i, h in after.items()}, gold, castle) is not None


def better(living: list[Any], smith: str, best: list[Any], gold: int) -> tuple[int, Any] | None:
    """What ``gold`` buys from the smith, for whom of the living (an index)
    and which piece: the best that betters what one has (``best``), for the
    one with the worst. None: it buys nobody anything better."""
    return _better(smith, {i: (_allowed(c.profession, smith), own) for i, (c, own) in enumerate(zip(living, best))}, gold)


def _better(
    smith: str, members: dict[int, tuple[Collection[Any], Any]], gold: int, castle: bool = False
) -> tuple[int, Any] | None:
    return to_buy(best_first(smith, castle).index, smith_prices(smith), members, gold)


class _People(NamedTuple):
    """What the view has of the members alone."""

    seen: tuple[Member, ...]
    held: dict[str, tuple[Holder, ...]]  # by smith, what the living have of it
    cards: frozenset[str]
    cure_learnt: bool


@while_unchanged
def _people(members: Any) -> _People:
    living = [m for m in members if not m.is_disabled()]
    return _People(
        seen=tuple(map(_member, members, stats_short(members))),
        held={smith: tuple(holders(living, smith).values()) for smith in SMITH_KINDS},
        cards=frozenset(n for n in CARDS if any(m.cards[CARD_SLOTS.index(n)] > 0 for m in living)),
        cure_learnt=not cure_to_come(members),
    )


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
    people, gold = _people([getattr(m, "character", m) for m in party.members]), int(party.gold)
    gear = {smith: _gear(held, smith, gold - kept(people.seen), at.map_id == _CASTLE) for smith, held in people.held.items()}
    done = {"win": party.exodus_defeated, "at_castle": at.map_id == _CASTLE, "cure_learnt": people.cure_learnt}
    return View(
        members=people.seen,
        gold=gold,
        torches=int(party.torches),
        keys=int(party.keys),
        gems=int(party.gems),
        powders=int(party.powder),
        cards=people.cards,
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
