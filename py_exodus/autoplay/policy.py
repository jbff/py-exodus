"""Autoplay's party-dependent decisions (PartyPolicy).

Who casts, who opens chests, what the shrines are for and what a trip
costs are answered from each living member's spell reach,
``world/chests.disarm_factor`` and race stat caps, not from fixed
professions, so any party of races and classes is played. On the standard
Thief / Fighter / Cleric / Wizard party every answer is the one the
profession-keyed engine it replaced gave (40 full games compared row for
row, 2026-12-07).
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import STAT_MOST, Profession, Spell, Status
from py_exodus.entities.stat_targets import (
    CASTER_DEX,
    MELEE_DEX,
    MELEE_STR,
    SECOND_DEX,
    SECOND_STR,
)
from py_exodus.world.chests import disarm_factor

if TYPE_CHECKING:
    from py_exodus.entities.party import Party

_HALF_THIEF_PROFS = (
    Profession.BARBARIAN,
    Profession.ILLUSIONIST,
    Profession.RANGER,
    Profession.ALCHEMIST,
)
def hold_all_cards(members) -> bool:
    """``members`` hold the four cards between them."""
    return all(any(m.cards[i] > 0 for m in members) for i in range(4))


_MELEE_FIRST = (Profession.FIGHTER, Profession.BARBARIAN, Profession.PALADIN, Profession.RANGER)
_DEX_SECOND = (Profession.THIEF, Profession.LARK)
_CASTER_HYBRIDS = (Profession.DRUID, Profession.ILLUSIONIST, Profession.ALCHEMIST)
_PURE_CASTERS = (Profession.CLERIC, Profession.WIZARD)
_PRE_ALCORT_GET_FACTOR = 228  # 99-DEX Thief (99 + 129)


def class_disarm_bonus(profession: Profession | None) -> int:
    """Trap-evasion / steal class bonus matching ``world.chests.disarm_factor``."""
    if profession == Profession.THIEF:
        return 0x80 + 1
    if profession in _HALF_THIEF_PROFS:
        return 0x40 + 1
    return 0


def potential_disarm_factor(member: Any) -> int:
    """Maximum ``disarm_factor`` this member can reach at their race DEX cap."""
    from py_exodus.autoplay import planner

    return class_disarm_bonus(getattr(member, "profession", None)) + planner.stat_cap(
        member, "max_dex"
    )


def alcort_member_steps(member: Any) -> list[tuple[str, str, int]] | None:
    """Shrine ``(stat_attr, cap_attr, target)`` steps for ``member`` to reach
    ALCORT (35 MP in the Cleric book), or ``None`` if unreachable given their
    race stat caps.

    Handles every Cleric-book class:
    - Cleric: WIS 35 (all races)
    - Paladin / Illusionist: WIS 70 (all races except Elf)
    - Druid: WIS 70 or INT 70 (all races, including Elf via INT 70)
    - Ranger: both INT 70 and WIS 70 (Human, Bobbit, Fuzzy)
    """
    from py_exodus.autoplay import planner

    prof = getattr(member, "profession", None)
    if not isinstance(prof, Profession) or not Spell.ALCORT.can_cast(prof):
        return None
    if prof == Profession.CLERIC:
        return [("wisdom", "max_wis", 35)] if planner.stat_cap(member, "max_wis") >= 35 else None
    if prof in (Profession.PALADIN, Profession.ILLUSIONIST):
        return [("wisdom", "max_wis", 70)] if planner.stat_cap(member, "max_wis") >= 70 else None
    if prof == Profession.DRUID:
        # Prefer WIS when both reach 70 (matches ClassicPolicy / Bobbit Druid),
        # or pick the cheaper stat when both qualify; Elf qualifies via INT 70.
        candidates: list[tuple[int, int, tuple[str, str, int]]] = []
        if planner.stat_cap(member, "max_wis") >= 70:
            candidates.append((max(0, 70 - getattr(member, "wisdom", 0)), 0, ("wisdom", "max_wis", 70)))
        if planner.stat_cap(member, "max_int") >= 70:
            candidates.append((max(0, 70 - getattr(member, "intelligence", 0)), 1, ("intelligence", "max_int", 70)))
        if not candidates:
            return None
        candidates.sort()
        return [candidates[0][2]]
    if prof == Profession.RANGER:
        if planner.stat_cap(member, "max_int") >= 70 and planner.stat_cap(member, "max_wis") >= 70:
            return [("intelligence", "max_int", 70), ("wisdom", "max_wis", 70)]
        return None
    return None


def _alcort_member_gap(member: Any) -> tuple[int, list[tuple[str, str, int]]] | None:
    steps = alcort_member_steps(member)
    if steps is None:
        return None
    if member.max_mp >= 35:
        return (0, steps)
    gap = sum(max(0, target - getattr(member, stat, 0)) for stat, _cap, target in steps)
    return (gap, steps)


class PartyPolicy:
    """The decisions that depend on who is in the party."""


    def find_spell_caster(
        self,
        party: Party,
        spell: Spell,
        min_mp: int | None = None,
        reserve_mp: int = 0,
        exclude_alcort_savers: bool = False,
    ) -> tuple[int, Profession] | None:
        need = (spell.cost if min_mp is None else min_mp) + reserve_mp
        candidates: list[tuple[tuple[int, int, int], int, Profession]] = []
        for i, m in enumerate(party.members):
            if m.is_disabled():
                continue
            if (
                exclude_alcort_savers
                and Spell.ALCORT.can_cast(m.profession)
                and m.max_mp >= 35
            ):
                continue
            if spell.can_cast(m.profession) and m.mp >= need:
                regen = 2 if m.profession == Profession.DRUID else 1
                candidates.append(((regen, m.mp, -i), i + 1, m.profession))
        if not candidates:
            return None
        candidates.sort(reverse=True)
        _, idx, prof = candidates[0]
        return (idx, prof)

    def cast_prefix(self, profession: Profession, spell: Spell) -> str:
        books = get_castable_spell_types(profession)
        if len(books) == 2:
            return "c" if spell.spell_type == "cleric" else "w"
        return ""

    def dungeon_light_caster(self, party: Party) -> tuple[int, str] | None:
        from py_exodus.autoplay import planner

        # Prefer pure-mage LORUM casters (non-healers) so healers keep MP for
        # combat Sanctu; if a healer casts LORUM, enforce the DESCEND_MP reserve.
        lorum_candidates: list[tuple[tuple[int, int, int, int], int, Profession]] = []
        for i, m in enumerate(party.members):
            if m.is_disabled() or not Spell.LORUM.can_cast(m.profession):
                continue
            is_healer = Spell.SANCTU.can_cast(m.profession) and m.max_mp >= 10
            if is_healer:
                if m.mp - 10 < min(m.max_mp, planner.DESCEND_MP):
                    continue
            elif m.mp < 10:
                continue
            regen = 2 if m.profession == Profession.DRUID else 1
            lorum_candidates.append(((0 if is_healer else 1, regen, m.mp, -i), i + 1, m.profession))
        if lorum_candidates:
            lorum_candidates.sort(reverse=True)
            _, idx, prof = lorum_candidates[0]
            prefix = self.cast_prefix(prof, Spell.LORUM)
            return (idx, f"{idx}{prefix}c")
        best: tuple[tuple[int, int, int], int, Profession] | None = None
        for i, m in enumerate(party.members):
            if m.is_disabled() or not Spell.LUMINAE.can_cast(m.profession):
                continue
            if m.mp - 15 >= min(m.max_mp, planner.DESCEND_MP):
                regen = 2 if m.profession == Profession.DRUID else 1
                key = (regen, m.mp, -i)
                if best is None or key > best[0]:
                    best = (key, i + 1, m.profession)
        if best is not None:
            _, idx, prof = best
            prefix = self.cast_prefix(prof, Spell.LUMINAE)
            return (idx, f"{idx}{prefix}d")
        return None

    def _best_alcort_plan(
        self, party: Party
    ) -> tuple[int, int, list[tuple[str, str, int]]] | None:
        """Return ``(gap, member_idx, steps)`` for the cheapest living ALCORT caster."""
        best: tuple[int, int, list[tuple[str, str, int]]] | None = None
        for i, m in enumerate(party.members):
            if m.is_disabled():
                continue
            res = _alcort_member_gap(m)
            if res is None:
                continue
            gap, steps = res
            if best is None or (gap, i) < (best[0], best[1]):
                best = (gap, i, steps)
        return best

    def alcort_wisdom_gap(self, party: Party) -> int | None:
        best = self._best_alcort_plan(party)
        return best[0] if best is not None else None

    def party_has_alcort(self, party: Party) -> bool:
        return any(
            not m.is_disabled()
            and Spell.ALCORT.can_cast(m.profession)
            and m.max_mp >= 35
            for m in party.members
        )

    def alcort_coming(self, party: Party, map_id: int) -> bool:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_disabled()]
        casters = [
            m for m in living
            if Spell.ALCORT.can_cast(m.profession) and m.max_mp >= 35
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
                if not m.is_disabled()
                and Spell.APPAR_UNEM.can_cast(m.profession)
                and m.max_mp >= 5
            ),
            None,
        )

    def _best_potential_opener_idx(self, party: Party) -> int | None:
        best: tuple[tuple[int, int, int], int] | None = None
        for i, m in enumerate(party.members):
            if m.is_disabled():
                continue
            key = (potential_disarm_factor(m), disarm_factor(m), -i)
            if best is None or key > best[0]:
                best = (key, i)
        return best[1] if best is not None else None

    def _best_current_opener(self, party: Party) -> int | None:
        best: tuple[tuple[int, int, int, int], int] | None = None
        for i, m in enumerate(party.members):
            if m.is_disabled():
                continue
            non_mage = 0 if m.profession == Profession.WIZARD else 1
            key = (disarm_factor(m), non_mage, m.max_hp, -i)
            if best is None or key > best[0]:
                best = (key, i + 1)
        return best[1] if best is not None else None

    def chest_opener(self, party: Party, raid: bool = False) -> tuple[str, int] | None:
        from py_exodus.autoplay import planner

        if raid and planner.THIEF_OPENS_RAID_CHESTS:
            opener_idx = self._best_current_opener(party)
            if opener_idx is not None:
                opener = party.members[opener_idx - 1]
                can_alcort = any(
                    not m.is_disabled()
                    and Spell.ALCORT.can_cast(m.profession)
                    and m.max_mp >= 35
                    for m in party.members
                )
                if can_alcort or disarm_factor(opener) >= _PRE_ALCORT_GET_FACTOR:
                    return ("get", opener_idx)
        caster = self.find_spell_caster(party, Spell.APPAR_UNEM, min_mp=5)
        if caster is not None:
            return ("cast", caster[0])
        if self.mana_chest_caster(party) is not None:
            return None
        fallback = self._best_current_opener(party)
        return ("get", fallback) if fallback is not None else None

    #: What the shrine plan is worked out from, per member (with whether
    #: the member is out): the same values give the same plan.
    _PLAN_ATTRS = (
        "profession", "race", "strength", "dexterity", "intelligence", "wisdom",
        "max_mp", "max_str", "max_dex", "max_int", "max_wis",
    )
    _plan_cache: tuple[Any, Any] | None = None

    def _build_shrine_plan(
        self, party: Party
    ) -> tuple[tuple[tuple[int, str, str, int], ...], int]:
        """The shrine plan and its return-trip cutoff. The planner asks
        several times a step and the answer changes only when a stat, a
        status or the party does, so the last one is kept."""
        from py_exodus.autoplay import planner

        attrs = self._PLAN_ATTRS
        key: Any = [planner.THIEF_OPENS_RAID_CHESTS]
        for m in party.members:
            c = getattr(m, "character", m)
            key.append((m.is_disabled(), *[getattr(c, a, None) for a in attrs]))
        key = tuple(key)
        cached = self._plan_cache
        try:
            if cached is not None and cached[0] == key:
                return cached[1]
        except Exception:  # values that will not compare: work it out
            key = None
        result = self._shrine_plan_uncached(party)
        self._plan_cache = (key, result) if key is not None else None
        return result

    def _shrine_plan_uncached(
        self, party: Party
    ) -> tuple[tuple[tuple[int, str, str, int], ...], int]:
        from py_exodus.autoplay import planner

        plan: list[tuple[int, str, str, int]] = []
        living_idx = [i for i, m in enumerate(party.members) if not m.is_disabled()]

        def add(i: int, stat: str, cap_attr: str, target: int) -> None:
            m = party.members[i]
            plan.append((i, stat, cap_attr, min(target, planner.stat_cap(m, cap_attr))))

        # 1 & 2 (Trip 1 when THIEF_OPENS_RAID_CHESTS): ALCORT caster, then best trap-evader DEX
        alcort = self._best_alcort_plan(party)
        if planner.THIEF_OPENS_RAID_CHESTS:
            if alcort is not None:
                _gap, alcort_idx, steps = alcort
                for stat, cap_attr, target in steps:
                    add(alcort_idx, stat, cap_attr, target)
            opener_idx = self._best_potential_opener_idx(party)
            if opener_idx is not None:
                add(opener_idx, "dexterity", "max_dex", STAT_MOST)

        # 3. Full Cleric WIS to cap (and ALCORT if THIEF_OPENS_RAID_CHESTS is False)
        for i in living_idx:
            if party.members[i].profession == Profession.CLERIC:
                add(i, "wisdom", "max_wis", STAT_MOST)
        if not planner.THIEF_OPENS_RAID_CHESTS and alcort is not None:
            _gap, alcort_idx, steps = alcort
            if party.members[alcort_idx].profession != Profession.CLERIC:
                for stat, cap_attr, target in steps:
                    add(alcort_idx, stat, cap_attr, target)

        # 4. Hit accuracy: DEX 40 for everyone (melee -> dex-second -> cleric -> wizard -> rest)
        for group in (
            _MELEE_FIRST,
            _DEX_SECOND,
            (Profession.CLERIC,),
            (Profession.WIZARD,),
            _CASTER_HYBRIDS,
        ):
            for i in living_idx:
                if party.members[i].profession in group:
                    add(i, "dexterity", "max_dex", CASTER_DEX)

        # 5. Full Wizard AoE thresholds (NOXUM 50, UNSPEAKABLE 75)
        for target in (50, 75):
            for i in living_idx:
                if party.members[i].profession == Profession.WIZARD:
                    add(i, "intelligence", "max_int", target)

        # 6. Combat offense sweet spot (STR 66/55, DEX 74/60; hybrids prioritize combat)
        for i in living_idx:
            if party.members[i].profession in _MELEE_FIRST:
                add(i, "strength", "max_str", MELEE_STR)
        for i in living_idx:
            if party.members[i].profession in _DEX_SECOND + _CASTER_HYBRIDS:
                add(i, "strength", "max_str", SECOND_STR)
        for i in living_idx:
            if party.members[i].profession in _MELEE_FIRST:
                add(i, "dexterity", "max_dex", MELEE_DEX)
        for i in living_idx:
            if party.members[i].profession in _DEX_SECOND + _CASTER_HYBRIDS:
                add(i, "dexterity", "max_dex", SECOND_DEX)

        # 7. Full Wizard INT cap
        for i in living_idx:
            if party.members[i].profession == Profession.WIZARD:
                add(i, "intelligence", "max_int", STAT_MOST)

        return_cutoff = len(plan)

        # 8. Leftover-gold steps: STR to cap for everyone, then DEX 74 for non-pure-casters
        for i in living_idx:
            add(i, "strength", "max_str", STAT_MOST)
        for i in living_idx:
            if party.members[i].profession not in _PURE_CASTERS:
                add(i, "dexterity", "max_dex", MELEE_DEX)

        return tuple(plan), return_cutoff

    def shrine_plan(self, party: Party) -> tuple[tuple[int, str, str, int], ...]:
        return self._build_shrine_plan(party)[0]

    def return_trip_steps(self, party: Party) -> int:
        return self._build_shrine_plan(party)[1]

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
        plan, cutoff = self._build_shrine_plan(party)
        cost = 0
        for i, stat_attr, _cap_attr, goal in plan[:cutoff]:
            if stats[(i, stat_attr)] < goal:
                cost += (goal - stats[(i, stat_attr)]) * 100
                stats[(i, stat_attr)] = goal
        return cost

    def ambrosia_trip_gold(self, party: Party, needed_keys: int = 0) -> int:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_disabled()]
        has_goal = self.next_shrine_goal(party) is not None
        shrine_gold = planner.AMBROSIA_SHRINE_BUDGET if has_goal else 1500
        if planner.THIEF_OPENS_RAID_CHESTS and has_goal:
            gap = self.alcort_wisdom_gap(party) or 0
            shrine_gold += max(0, gap - 10) * 100
        food_gold = planner.entry_food_gold(living)
        keys_short = max(0, planner.AMBROSIA_CARD_KEYS - sum(m.keys for m in living))
        return shrine_gold + food_gold + 50 * keys_short

    def raid_gold_target(self, party: Party, cap: int) -> int:
        from py_exodus.autoplay import planner

        living = [m for m in party.members if not m.is_disabled()]
        has_all_cards = hold_all_cards(living)
        if has_all_cards:
            trip = planner.return_trip_gold(party)
            if not trip and getattr(party, "discovery_active", False):
                from py_exodus.autoplay import discovery

                clues = discovery.lines_cost(party)
                if clues:  # discovery mode: the lines left, and what an errand keeps
                    return min(cap, clues + discovery.ORACLE_ERRAND_KEEP + planner.RAID_TRIP_MARGIN)
            return min(trip + planner.RAID_TRIP_MARGIN, planner.RETURN_TRIP_MAX_GOLD) if trip else cap
        return max(cap, self.ambrosia_trip_gold(party) + planner.RAID_TRIP_MARGIN)

    def combat_healers(self, party: Party) -> list[Any]:
        return [
            m
            for m in party.members
            if not m.is_disabled()
            and Spell.SANCTU.can_cast(m.profession)
            and m.max_mp >= 10
        ]

    def rod_healers(self, party: Party) -> list[Any]:
        return self.combat_healers(party)

    def member_needs_shrine_stat(self, member: Any, stat_attr: str, cap_attr: str) -> bool:
        from py_exodus.autoplay import planner

        if member.is_disabled():
            return False
        prof = getattr(member, "profession", None)
        if not isinstance(prof, Profession):
            return False
        books = get_castable_spell_types(prof)
        if stat_attr == "wisdom" and "cleric" not in books:
            return False
        if stat_attr == "intelligence" and "wizard" not in books:
            return False
        return getattr(member, stat_attr, 0) < planner.stat_cap(member, cap_attr)


POLICY = PartyPolicy()
