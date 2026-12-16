"""The one place the quest planner reads a real Party."""
from __future__ import annotations

from typing import Any

from py_exodus.constants import ArmorType, Profession, Spell, Transport, WeaponType
from py_exodus.quest.view import CARDS, Member, Spot, View

# Card and mark slots in a Character, in the game's own order.
_CARD_SLOTS = ("death", "sol", "moons", "love")  # cards[0..3]
_MARK_SLOTS = ("kings", "fire", "snake", "force")  # marks[0..3]

_MELEE = (Profession.FIGHTER, Profession.BARBARIAN, Profession.PALADIN, Profession.RANGER)
_DEX_SECOND = (Profession.THIEF, Profession.LARK)
_HYBRIDS = (Profession.DRUID, Profession.ILLUSIONIST, Profession.ALCHEMIST)


def _targets(profession: Profession) -> dict[str, int]:
    """Shrine stat targets (the combat sweet spot and the casters' stat)
    as (stat -> wanted), before the race cap."""
    if profession in _MELEE:
        return {"strength": 66, "dexterity": 74}
    if profession in _DEX_SECOND + _HYBRIDS:
        return {"strength": 55, "dexterity": 60}
    if profession == Profession.CLERIC:
        return {"strength": 55, "dexterity": 40, "wisdom": 99}
    return {"strength": 55, "dexterity": 40, "intelligence": 99}  # Wizard


_CAPS = {"strength": "max_str", "dexterity": "max_dex", "intelligence": "max_int", "wisdom": "max_wis"}


def stats_short(c: Any) -> dict[str, int]:
    """Shrine points still wanted: per stat, the target (capped by the race)
    less what the member has. A member who is dead or in ashes wants none."""
    if c.is_disabled():
        return {}
    wanted = {stat: min(want, getattr(c.race, _CAPS[stat])) for stat, want in _targets(c.profession).items()}
    return {stat: max(0, want - int(getattr(c, stat))) for stat, want in wanted.items()}


def _can(c: Any, spell: Spell) -> bool:
    return spell.can_cast(c.profession) and int(c.max_mp) >= spell.cost


def _member(c: Any) -> Member:
    # Both Exotics, each readied or in the pack (the rule the game's end needs).
    exotics = (c.weapon == WeaponType.EXOTIC or c.weapons.get(WeaponType.EXOTIC, 0) > 0) and (
        c.armor == ArmorType.EXOTIC or c.armors.get(ArmorType.EXOTIC, 0) > 0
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
        # Geared: wearing armour and holding a weapon (better than nothing).
        geared=c.armor != ArmorType.NONE and c.weapon != WeaponType.NONE,
        # No shop deals in Exotics.
        spares=any(n > 0 and kind.name not in ("NONE", "EXOTIC") for gear in (c.weapons, c.armors) for kind, n in gear.items()),
        can_heal=_can(c, Spell.SANCTU),
        can_cure=_can(c, Spell.ALCORT),
        can_raise=_can(c, Spell.SURMANDUM),
        marks=frozenset(n for n, v in zip(_MARK_SLOTS, c.marks) if v),
        exotics=exotics,
        stats_short=sum(stats_short(c).values()),
    )


def view_of(
    party: Any, at: Spot, signals: frozenset[str] = frozenset(), *, moored: bool = False
) -> View:
    """``moored``: the party has left a ship where it can go back to it."""
    members = tuple(party.members)
    return View(
        members=tuple(_member(m) for m in members),
        gold=int(party.gold),
        torches=int(party.torches),
        keys=int(party.keys),
        gems=int(party.gems),
        cards=frozenset(n for n in CARDS if any(m.cards[_CARD_SLOTS.index(n)] > 0 for m in members)),
        ship=moored or party.transport == Transport.SHIP,
        at=at,
        signals=frozenset(signals),
    )
