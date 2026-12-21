"""The one place the quest planner reads a real Party."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import (
    STAT_MOST,
    ArmorType,
    Profession,
    Spell,
    Transport,
    WeaponType,
)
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
from py_exodus.entities.stat_targets import (
    CASTER_DEX,
    MELEE_DEX,
    MELEE_STR,
    SECOND_DEX,
    SECOND_STR,
)
from py_exodus.quest.view import CARDS, EXOTIC_KINDS, Member, Spot, View, kept, no_trips

_MELEE = (Profession.FIGHTER, Profession.BARBARIAN, Profession.PALADIN, Profession.RANGER)
_DEX_SECOND = (Profession.THIEF, Profession.LARK)
_HYBRIDS = (Profession.DRUID, Profession.ILLUSIONIST, Profession.ALCHEMIST)


def _targets(profession: Profession) -> dict[str, int]:
    """Shrine stat targets (the combat sweet spot and the casters' stat)
    as (stat -> wanted), before the race cap."""
    if profession in _MELEE:
        return {"strength": MELEE_STR, "dexterity": MELEE_DEX}
    if profession in _DEX_SECOND + _HYBRIDS:
        return {"strength": SECOND_STR, "dexterity": SECOND_DEX}
    if profession == Profession.CLERIC:
        return {"strength": SECOND_STR, "dexterity": CASTER_DEX, "wisdom": STAT_MOST}
    return {"strength": SECOND_STR, "dexterity": CASTER_DEX, "intelligence": STAT_MOST}  # Wizard


_CASTLE = MAP_NAME_TO_ID["EXODUS"]  # the Castle of Death
_CAPS = {"strength": "max_str", "dexterity": "max_dex", "intelligence": "max_int", "wisdom": "max_wis"}


def stats_short(c: Any) -> dict[str, int]:
    """Shrine points still wanted: per stat, the target (capped by the race)
    less what the member has. A member who is dead or in ashes wants none."""
    if c.is_disabled():
        return {}
    wanted = {stat: min(want, getattr(c.race, _CAPS[stat])) for stat, want in _targets(c.profession).items()}
    return {stat: max(0, want - int(getattr(c, stat))) for stat, want in wanted.items()}


def _can(c: Any, spell: Spell) -> bool:
    return spell.castable_with(c.profession, int(c.max_mp))


def _member(c: Any) -> Member:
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
        ready_to_rise=not c.is_disabled() and c.lord_british_refusal() is None,
        held_back=not c.is_disabled() and c.lord_british_refusal() == "mark",
        gold=int(c.gold),
        armed=c.weapon != WeaponType.NONE,
        armoured=c.armor != ArmorType.NONE,
        can_heal=_can(c, Spell.SANCTU),
        can_heal_well=_can(c, Spell.SANCTU_MANI),
        can_cure=_can(c, Spell.ALCORT),
        can_raise=_can(c, Spell.SURMANDUM),
        can_open=_can(c, Spell.APPAR_UNEM),
        mp_a_turn=mana_a_tick(c.profession),
        marks=frozenset(n for n, v in zip(MARK_SLOTS, c.marks) if v),
        exotics=frozenset(name for name, has in zip(EXOTIC_KINDS, exotics) if has),
        stats_short=sum(stats_short(c).values()),
    )


#: By smith: who may use a piece, and where a Character has the one in use
#: and the others.
_HELD = dict(zip(SMITH_KINDS, ((can_ready, "weapon", "weapons"), (can_wear, "armor", "armors"))))


def ranked(smith: str) -> tuple[Any, ...]:
    """The smith's kind of gear, the best first, and nothing last."""
    best = SMITH_GEAR[smith].best
    return (*best, type(best[0]).NONE)


def holders(living: list[Any], smith: str) -> dict[int, Holder]:
    """What each of the living has of it, by their place among them."""
    may_use, used, pack = _HELD[smith]
    return {
        i: Holder(
            frozenset(p for p in SMITH_GEAR[smith].best if may_use(c.profession, p)),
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


def _gear(living: list[Any], smith: str, gold: int) -> tuple[bool, bool, bool]:
    """Whether each uses the best there is for them, whether the smith would
    buy something that is left once they do, and whether ``gold`` buys one
    of them a better piece from him (entities/gear ``settled``)."""
    before = holders(living, smith)
    after = settled(ranked(smith), before)
    spare = any(piece in SMITH_GEAR[smith].sold for h in after.values() for piece in h.pack)
    kitted = all(h.used == before[i].used for i, h in after.items())
    return kitted, spare, better(living, smith, [h.used for h in after.values()], gold) is not None


def better(living: list[Any], smith: str, best: list[Any], gold: int) -> tuple[int, Any] | None:
    """What ``gold`` buys from the smith, for whom of the living (an index)
    and which piece: the best that betters what one has (``best``), for the
    one with the worst. None: it buys nobody anything better."""
    may_use, rank, prices = _HELD[smith][0], ranked(smith).index, smith_prices(smith)
    members = {i: ({p for p in prices if may_use(c.profession, p)}, own) for i, (c, own) in enumerate(zip(living, best))}
    return to_buy(rank, prices, members, gold)


def view_of(
    party: Any, at: Spot, signals: frozenset[str] = frozenset(), *, moored: bool = False,
    tolls: dict[str, int] | None = None, trips: Callable[[str, Spot | None], float] = no_trips,
    below: Callable[[Spot | None], int | None] = View.below, over: Callable[[Spot | None], int | None] = View.over,
) -> View:  # fmt: skip
    """``moored``: the party has left a ship where it can go back to it.
    ``tolls``: what the dangers in sight may cost (View.tolls). ``trips``:
    what a trip below ground may (View.trips). ``below``: the turns of the way
    there below ground (View.below). ``over``: those of a walk over Sosaria
    by moongate (View.over)."""
    members = tuple(party.members)
    seen = tuple(_member(m) for m in members)
    living, gold = [m for m in members if not m.is_disabled()], int(party.gold) - kept(seen)
    gear = {smith: _gear(living, smith, gold) for smith in SMITH_KINDS}
    return View(
        members=seen,
        gold=int(party.gold),
        torches=int(party.torches),
        keys=int(party.keys),
        gems=int(party.gems),
        cards=frozenset(n for n in CARDS if any(m.cards[CARD_SLOTS.index(n)] > 0 for m in members)),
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
        done=frozenset(name for name, so in (("win", party.exodus_defeated), ("at_castle", at.map_id == _CASTLE)) if so),
    )
