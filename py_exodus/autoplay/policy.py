"""Pluggable autoplay decision policy (ClassicPolicy vs GeneralPolicy).

Class-agnostic navigation, combat queueing, and UI driving live in
``controller.py``; class-specific decisions (spell-caster selection, chest
opening, shrine stat ordering, trip-1 gold budgeting, and free-spell XP
tiebreaking) are routed through an :class:`AutoPlayPolicy`.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import Profession, Spell, Status

if TYPE_CHECKING:
    from py_exodus.entities.party import Party


class AutoPlayPolicy(Protocol):
    """Interface for class- and capability-dependent autoplay decisions."""

    name: str
    prefer_low_xp_free_spell: bool

    def find_spell_caster(
        self,
        party: Party,
        spell: Spell,
        min_mp: int | None = None,
        reserve_mp: int = 0,
        exclude_alcort_savers: bool = False,
    ) -> tuple[int, Profession] | None: ...

    def cast_prefix(self, profession: Profession, spell: Spell) -> str: ...

    def dungeon_light_caster(self, party: Party) -> tuple[int, str] | None: ...

    def alcort_wisdom_gap(self, party: Party) -> int | None: ...

    def party_has_alcort(self, party: Party) -> bool: ...

    def alcort_coming(self, party: Party, map_id: int) -> bool: ...

    def chest_opener(self, party: Party, raid: bool = False) -> tuple[str, int] | None: ...

    def mana_chest_caster(self, party: Party) -> Any | None: ...

    def shrine_plan(self, party: Party) -> tuple[tuple[int, str, str, int], ...]: ...

    def return_trip_steps(self, party: Party) -> int: ...

    def next_shrine_goal(
        self, party: Party, steps: int | None = None
    ) -> tuple[int, str, str, int] | None: ...

    def return_trip_cost(self, party: Party) -> int: ...

    def ambrosia_trip_gold(self, party: Party, needed_keys: int = 0) -> int: ...

    def raid_gold_target(self, party: Party, cap: int) -> int: ...

    def combat_healers(self, party: Party) -> list[Any]: ...

    def rod_healers(self, party: Party) -> list[Any]: ...

    def member_needs_shrine_stat(self, member: Any, stat_attr: str, cap_attr: str) -> bool: ...


# Who takes chests with G once no APPAR UNEM caster is left alive (user
# ruling 2026-11-22): the Thief (LairWare's +128 disarm bonus), then the
# Fighter, then anyone else, the Wizard last.
_CLASSIC_G_OPENER_ORDER = (Profession.THIEF, Profession.FIGHTER, Profession.CLERIC)

# A Thief dodges a trap when rand(256) < DEX + 129 (world/chests
# disarm_factor), so (127 - DEX) / 256 of the trapped chests (half of
# them) go off: DEX 25 40%, 60 26%, 75 20%, 99 11%. Without ALCORT a
# poison or gas trap (1/4 of the traps) ends the raid for a cure, so at
# ~40 chests a raid only DEX 99 (1.4% a chest, about 4 raids in 10 cut
# short) is near APPAR UNEM; anything lower cuts most raids.
_CLASSIC_THIEF_GET_DEX = 99
_CLASSIC_SPELL_PROFS: dict[Spell, tuple[Profession, ...]] = {
    Spell.ALCORT: (Profession.CLERIC, Profession.DRUID),
    Spell.SANCTU_MANI: (Profession.CLERIC, Profession.DRUID),
    Spell.SURMANDUM: (Profession.CLERIC, Profession.DRUID),
    Spell.ANJU_SERMANI: (Profession.CLERIC, Profession.DRUID),
    Spell.SANCTU: (Profession.CLERIC, Profession.PALADIN, Profession.DRUID),
    Spell.APPAR_UNEM: (Profession.CLERIC, Profession.PALADIN, Profession.DRUID),
    Spell.LORUM: (Profession.WIZARD,),
    Spell.LUMINAE: (Profession.CLERIC,),
}


class ClassicPolicy:
    """Default policy preserving exact legacy autoplay behavior."""

    name: str = "classic"
    prefer_low_xp_free_spell: bool = False

    def find_spell_caster(
        self,
        party: Party,
        spell: Spell,
        min_mp: int | None = None,
        reserve_mp: int = 0,
        exclude_alcort_savers: bool = False,
    ) -> tuple[int, Profession] | None:
        profs = _CLASSIC_SPELL_PROFS.get(spell)
        need = (spell.cost if min_mp is None else min_mp) + reserve_mp
        for i, m in enumerate(party.members):
            if m.is_disabled():
                continue
            if (
                exclude_alcort_savers
                and m.profession in (Profession.CLERIC, Profession.DRUID)
                and m.max_mp >= 35
            ):
                continue
            ok = (m.profession in profs) if profs is not None else spell.can_cast(m.profession)
            if ok and m.mp >= need:
                return (i + 1, m.profession)
        return None

    def cast_prefix(self, profession: Profession, spell: Spell) -> str:
        books = get_castable_spell_types(profession)
        if len(books) == 2:
            return "c" if spell.spell_type == "cleric" else "w"
        return ""

    def dungeon_light_caster(self, party: Party) -> tuple[int, str] | None:
        from py_exodus.autoplay import planner

        wiz = self.find_spell_caster(party, Spell.LORUM, min_mp=10)
        if wiz is not None:
            return (wiz[0], f"{wiz[0]}c")
        cleric = next(
            (
                i + 1
                for i, m in enumerate(party.members)
                if not m.is_dead()
                and m.profession == Profession.CLERIC
                and m.mp - 15 >= min(m.max_mp, planner.DESCEND_MP)
            ),
            None,
        )
        if cleric is not None:
            return (cleric, f"{cleric}d")
        return None

    def alcort_wisdom_gap(self, party: Party) -> int | None:
        from py_exodus.autoplay import planner

        gaps = []
        for m in party.members:
            if m.is_dead():
                continue
            if m.profession == Profession.CLERIC:
                need = 35
            elif m.profession == Profession.DRUID:
                need = 70
            else:
                continue
            if m.max_mp >= 35:
                return 0
            if planner.stat_cap(m, "max_wis") >= need:
                gaps.append(max(0, need - m.wisdom))
        return min(gaps) if gaps else None

    def party_has_alcort(self, party: Party) -> bool:
        return any(
            not m.is_dead()
            and m.profession in (Profession.CLERIC, Profession.DRUID)
            and m.max_mp >= 35
            for m in party.members
        )

    def alcort_coming(self, party: Party, map_id: int) -> bool:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_dead()]
        casters = [
            m for m in living
            if m.profession in (Profession.CLERIC, Profession.DRUID) and m.max_mp >= 35
        ]
        if not casters:
            return False
        surface = map_id in (0, 13)

        def turns(m) -> int:
            need = max(0, 35 - m.mp)
            rate = 2 if m.profession == Profession.DRUID else 1
            return -(-need // rate) * (1 if surface else 4)

        wait = min(turns(m) for m in casters)
        return all(
            m.hp > wait + planner.ALCORT_WAIT_MARGIN
            for m in living
            if m.status == Status.POISONED
        )

    def mana_chest_caster(self, party: Party) -> Any | None:
        return next(
            (
                m
                for m in party.members
                if not m.is_dead()
                and m.profession in (Profession.CLERIC, Profession.PALADIN, Profession.DRUID)
                and m.max_mp >= 5
            ),
            None,
        )

    def chest_opener(self, party: Party, raid: bool = False) -> tuple[str, int] | None:
        from py_exodus.autoplay import planner

        if raid and planner.THIEF_OPENS_RAID_CHESTS:
            thief = next(
                (
                    m for m in party.members
                    if m.profession == Profession.THIEF and not m.is_disabled()
                ),
                None,
            )
            can_alcort = any(
                not m.is_disabled()
                and m.profession in (Profession.CLERIC, Profession.DRUID)
                and m.max_mp >= 35
                for m in party.members
            )
            if thief is not None and (can_alcort or thief.dex >= _CLASSIC_THIEF_GET_DEX):
                return ("get", party.members.index(thief) + 1)
        caster = self.find_spell_caster(party, Spell.APPAR_UNEM, min_mp=5)
        if caster is not None:
            return ("cast", caster[0])
        if self.mana_chest_caster(party) is not None:
            return None
        living = [i + 1 for i, m in enumerate(party.members) if not m.is_dead()]
        if not living:
            return None

        def rank(idx: int) -> tuple[int, int]:
            prof = party.members[idx - 1].profession
            order = _CLASSIC_G_OPENER_ORDER
            first = order.index(prof) if prof in order else (
                len(order) + 1 if prof == Profession.WIZARD else len(order)
            )
            return (first, idx)

        return ("get", min(living, key=rank))

    def shrine_plan(self, party: Party) -> tuple[tuple[int, str, str, int], ...]:
        from py_exodus.autoplay import planner

        out: list[tuple[int, str, str, int]] = []
        for profs, stat_attr, cap_attr, target in planner.shrine_plan():
            for i, m in enumerate(party.members):
                if m.is_dead() or m.profession not in profs:
                    continue
                out.append((i, stat_attr, cap_attr, min(target, planner.stat_cap(m, cap_attr))))
        return tuple(out)

    def return_trip_steps(self, party: Party) -> int:
        from py_exodus.autoplay import planner

        cutoff_group = planner.return_trip_steps()
        count = 0
        for profs, _stat_attr, _cap_attr, _target in planner.shrine_plan()[:cutoff_group]:
            for m in party.members:
                if not m.is_dead() and m.profession in profs:
                    count += 1
        return count

    def next_shrine_goal(
        self, party: Party, steps: int | None = None
    ) -> tuple[int, str, str, int] | None:
        for i, stat_attr, cap_attr, goal in self.shrine_plan(party)[:steps]:
            if getattr(party.members[i], stat_attr, 0) < goal:
                return (i, stat_attr, cap_attr, goal)
        return None

    def return_trip_cost(self, party: Party) -> int:
        stats = {
            (i, attr): getattr(m, attr, 0)
            for i, m in enumerate(party.members)
            for attr in ("strength", "dexterity", "intelligence", "wisdom")
        }
        cost = 0
        for i, stat_attr, _cap_attr, goal in self.shrine_plan(party)[: self.return_trip_steps(party)]:
            if stats[(i, stat_attr)] < goal:
                cost += (goal - stats[(i, stat_attr)]) * 100
                stats[(i, stat_attr)] = goal
        return cost

    def ambrosia_trip_gold(self, party: Party, needed_keys: int = 0) -> int:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_dead()]
        shrine_gold = (
            planner.AMBROSIA_SHRINE_BUDGET if self.next_shrine_goal(party) is not None else 1500
        )
        if (
            planner.THIEF_OPENS_RAID_CHESTS
            and self.next_shrine_goal(party) is not None
            and any(m.profession == Profession.DRUID for m in living)
            and not any(m.profession == Profession.CLERIC for m in living)
        ):
            gap = self.alcort_wisdom_gap(party) or 0
            shrine_gold += max(0, gap - 10) * 100
        food_gold = planner.entry_food_gold(living)
        keys_short = max(0, planner.AMBROSIA_CARD_KEYS - sum(m.keys for m in living))
        return shrine_gold + food_gold + 50 * keys_short

    def raid_gold_target(self, party: Party, cap: int) -> int:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_dead()]
        has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
        trip = planner.return_trip_gold(party) if has_all_cards else 0
        return min(trip + planner.RAID_TRIP_MARGIN, planner.RETURN_TRIP_MAX_GOLD) if trip else cap

    def combat_healers(self, party: Party) -> list[Any]:
        from py_exodus.autoplay import planner

        return [
            m for m in party.members
            if not m.is_dead() and m.profession in planner._COMBAT_HEALERS and m.max_mp >= 10
        ]

    def rod_healers(self, party: Party) -> list[Any]:
        from py_exodus.autoplay import planner

        return [
            m for m in party.members
            if not m.is_dead() and m.profession in planner._ROD_HEALERS and m.max_mp >= 10
        ]

    def member_needs_shrine_stat(self, member: Any, stat_attr: str, cap_attr: str) -> bool:
        from py_exodus.autoplay import planner

        if member.is_dead():
            return False
        prof = getattr(member, "profession", None)
        if stat_attr == "wisdom" and prof not in planner._CLERIC_CASTERS:
            return False
        if stat_attr == "intelligence" and prof not in planner._WIZARD_CASTERS:
            return False
        return getattr(member, stat_attr, 0) < planner.stat_cap(member, cap_attr)


CLASSIC_POLICY = ClassicPolicy()


def policy_by_name(name: str) -> AutoPlayPolicy:
    """Resolve an autoplay policy name ('classic' or 'general')."""
    key = name.strip().lower()
    if key == "classic":
        return CLASSIC_POLICY
    if key == "general":
        from py_exodus.autoplay.general import GENERAL_POLICY

        return GENERAL_POLICY
    raise ValueError(f"Unknown autoplay policy: {name!r} (expected 'classic' or 'general')")
