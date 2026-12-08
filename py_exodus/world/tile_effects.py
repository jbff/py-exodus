"""Tile-rule effects and Mark of Force passage.

- ``apply_effect`` fans out unconditionally: every living member takes the
  effect as-is. GREMLINS drains 2 food (floored at 0); LAVA/FIRE deal a
  flat 50 through ``apply_damage`` unless the member carries the Mark of
  Fire (``marks[1]``) (USER-DIRECTED GBC-RULES DEVIATION, 2026-11-14: GBC
  funcs5.c:1287-1310; LairWare corroborates flat 50); POISON/POISONFIELD
  set POISONED (no damage); ELECTRICITY is a no-op.
- ``apply_effect_rolled`` rolls per member (LAVA/FIRE/GREMLINS 1-in-2,
  POISON/POISONFIELD 1-in-5). Only combat calls it, for the member who
  stepped onto the tile.
- On foot the party may only enter a ``dispelable`` (field) tile with the
  Mark of Force (``marks[3]``).
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

from py_exodus import debug
from py_exodus.audio import cue
from py_exodus.constants import Status, TileEffect
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.assets import TileDef
    from py_exodus.entities.party import Party

#: Default die used when a caller passes no explicit ``random.Random``.
#: Tests may replace this attribute to make rolls deterministic.
_rng = random.Random()


def _rolled(n: int, rng: random.Random | None) -> bool:
    """True one time in n."""
    source = rng if rng is not None else _rng
    return source.randrange(n) == 0




# --- Mark of Force passage (LairWare ValidDir, UltimaMain.c:3178-3192) ---


def party_has_mark_of_force(party: Party | None) -> bool:
    """True when any party member, living or dead, carries ``marks[3]``."""
    if party is None:
        return False
    return any(m.marks[3] == 1 for m in party.members)


def all_members_mark_of_force(party: Party | None) -> bool:
    """Force-field passage: every member carries the Mark of Force
    (``marks[3]``, C64 ``$10``), the dead and ashes included.

    User ruling 2026-12-04 (ledger T-05), the C64 ($713C-$7178): every
    member ``0..party_size-1`` is checked in party order, alive or not.
    LairWare's GoodPlace leak (a marked member before the unmarked one lets
    the party through) is not ported.
    """
    if party is None:
        return False
    return all(m.marks[3] == 1 for m in party.members)


def lava_is_safe(party: Party | None) -> bool:
    """True when stepping on lava or fire burns nobody: every member who is
    neither dead nor ashes carries the Mark of Fire (``marks[1]``). Each one
    without it takes the burn (``apply_effect_to_member``), so one member's
    Mark does not make lava a walking tile for a route planner."""
    if party is None:
        return False
    return all(m.marks[1] > 0 for m in party.members if not m.is_disabled())


def force_field_blockers(party: Party | None, tile) -> list:
    """The unmarked members barring a force-field entry, in party order,
    the dead included, else [].

    Non-empty exactly when ``tile`` is the ENERGY (force) field and the
    all-marked passage fails (``all_members_mark_of_force`` above), the
    same condition the walkability gate refuses on (renderer ``can_move_to``
    foot branch). Only the first of them is struck.
    """
    if party is None or tile is None:
        return []
    if getattr(tile, "rule", "") != "energy":
        return []
    if all_members_mark_of_force(party):
        return []
    return [m for m in list(party.members) if m.marks[3] != 1]


def apply_force_field_strike(party: Party | None, tile, message_logger=None) -> bool:
    """Refuse a force-field entry and strike, then True.

    The C64 ($713C-$7178; user ruling 2026-12-04, ledger T-05): the first
    member in party order without the Mark of Force, dead or alive, takes
    99 and the move fails, on every try. Every refused step into the field
    funnels here (overworld, town): INVALID MOVE! (the C64 has no field message) goes to
    ``message_logger`` (when given) and that member takes 99 through
    ``apply_damage``.
    ``PartyDeathException`` from a wipe PROPAGATES; the caller catches it and
    routes its own death check (``check_party_death``).
    """
    unmarked = force_field_blockers(party, tile)
    if not unmarked:
        return False
    if message_logger is not None:
        message_logger("INVALID MOVE!")  # the move fails (C64 $7136 -> $51F5)
    cue(sfx.FORCE_FIELD)  # UltimaMain.c:3180
    cue(sfx.HIT)  # UltimaMain.c:3185, the member struck
    unmarked[0].apply_damage(99, False)
    return True


# --- Applying a tile effect ---


def apply_effect_to_member(
    member, effect: TileEffect, rng: random.Random | None = None
) -> None:
    """Apply a tile effect to one member.

    Damage/food deltas route through ``PartyMember.apply_damage`` so the
    Task 2 death-flow chokepoint raises ``PartyDeathException`` on a wipe.
    Only living members are touched: LairWare's ValidDir lava hurts only
    'G' and 'P' members (UltimaMain.c:3197-3199), so dead members and ashes
    are skipped.
    """
    if member.is_disabled():
        return

    if effect == TileEffect.GREMLINS:
        # Floored at 0.
        if not debug.CHEATS.supplies:  # SUPPLIES: food never drops
            member.food = max(0, member.food - 2)
    elif effect in (TileEffect.LAVA, TileEffect.FIRE):
        if member.marks[1] == 0:  # Mark of Fire absorbs the burn
            cue(sfx.HIT)  # UltimaMain.c:3203, each member burned
            # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): flat 50
            # (GBC funcs5.c:1287-1310; LW corroborates flat 50).
            member.apply_damage(50, False)
    elif effect in (TileEffect.POISON, TileEffect.POISONFIELD):
        if member.status != Status.POISONED and not debug.blocks_poison():
            member.status = Status.POISONED
    # NONE and ELECTRICITY have no effect.


def apply_effect(
    party: Party | None, effect: TileEffect, rng: random.Random | None = None
) -> list:
    """Apply a tile effect to the party unconditionally.

    Fans out to every living member with no party-level die (the rolled
    form is ``apply_effect_rolled`` below, used only by combat). Damage
    routes through ``apply_damage``, which raises ``PartyDeathException``
    on a wipe.
    """
    if party is None:
        return []
    if effect == TileEffect.NONE:
        return []

    applied: list = []
    for member in list(party.members):
        apply_effect_to_member(member, effect, rng)
        applied.append(member)
    return applied


def apply_effect_rolled(
    party: Party | None, effect: TileEffect, rng: random.Random | None = None
) -> list:
    """The die-rolled form — LAVA/FIRE/GREMLINS 1-in-2, POISON/POISONFIELD
    1-in-5, ELECTRICITY unconditional — rolled per member inside the loop.
    Only combat uses it. Returns the members the effect was applied to;
    raises ``PartyDeathException`` when damage wipes the party.
    """
    if party is None or effect == TileEffect.NONE:
        return []

    applied: list = []
    for member in list(party.members):
        if effect in (TileEffect.LAVA, TileEffect.FIRE, TileEffect.GREMLINS):
            if not _rolled(2, rng):
                continue
        elif effect in (TileEffect.POISON, TileEffect.POISONFIELD):
            if not _rolled(5, rng):
                continue
        # ELECTRICITY is always dispatched (and is a member-level no-op).
        apply_effect_to_member(member, effect, rng)
        applied.append(member)
    return applied


def apply_rule_effect(
    party: Party | None, tile: TileDef, rng: random.Random | None = None
) -> list:
    """Apply the tile-rule effect of ``tile`` to the party, through the
    unconditional ``apply_effect`` fan-out."""
    effect = getattr(tile, "effect", TileEffect.NONE)
    if effect == TileEffect.NONE:
        return []
    if effect in (TileEffect.LAVA, TileEffect.FIRE):
        cue(sfx.SWOOSH)  # the step onto lava: the original's $F8 ($717B)
    return apply_effect(party, effect, rng)
