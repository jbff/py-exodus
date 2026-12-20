"""What a step onto lava or into a force field does."""
from __future__ import annotations

from typing import TYPE_CHECKING

from py_exodus.audio import cue
from py_exodus.c64_text import INVALID_MOVE
from py_exodus import audio as sfx
from py_exodus.constants import TileAttrib, Transport

if TYPE_CHECKING:
    from py_exodus.assets import TileDef
    from py_exodus.entities.party import Party

# Plain ints: see assets._UNWALKABLE.
_SNAKE = int(TileAttrib.SNAKE)
_CREATUREUNWALKABLE = int(TileAttrib.CREATUREUNWALKABLE)


def lets_in(tile: TileDef, transport: Transport, party: Party | None = None) -> bool:
    """Whether the tile itself lets the party onto it, whoever or whatever is
    there (renderer ``can_move_to`` asks about that too).

    LairWare ValidDir (UltimaMain.c:3178-3192), user ruling 2026-11-25
    (ledger T-05): on foot the force field passes only when every member
    carries the Mark of Force (marks[3]). The refused step's 99 to the
    first unmarked member is applied by the move handler
    (OverworldScreen._apply_force_field_block, the town's equivalent)."""
    if transport == Transport.SHIP:
        return tile.sailable and not int(tile.attribs) & _SNAKE
    if transport == Transport.HORSE:
        return tile.walkable and not int(tile.attribs) & _CREATUREUNWALKABLE
    if tile.rule == "energy":
        return all_members_mark_of_force(party)
    return tile.walkable


# --- Mark of Force passage (LairWare ValidDir, UltimaMain.c:3178-3192) ---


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
    """True when stepping on lava burns nobody: every member who is
    neither dead nor ashes carries the Mark of Fire (``marks[1]``). Each one
    without it takes the burn (``step_onto``), so one member's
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
        message_logger(INVALID_MOVE)  # the move fails (C64 $7136 -> $51F5)
    cue(sfx.FORCE_FIELD)  # UltimaMain.c:3180
    cue(sfx.HIT)  # UltimaMain.c:3185, the member struck
    unmarked[0].apply_damage(99, False)
    return True


# --- Lava (LairWare ValidDir, UltimaMain.c:3194-3207) ---


def step_onto(party: Party | None, tile: TileDef | None) -> None:
    """The party steps onto ``tile``: lava burns every living member who
    lacks the Mark of Fire for 50 (UltimaMain.c:3197-3203; dead members and
    ashes are skipped). ``PartyDeathException`` from a wipe propagates."""
    if party is None or tile is None or not tile.burns:
        return
    cue(sfx.SWOOSH)  # the step onto lava: the original's $F8 ($717B)
    for member in list(party.members):
        if not member.is_disabled() and member.marks[1] == 0:
            cue(sfx.HIT)  # UltimaMain.c:3203, each member burned
            member.apply_damage(50, False)
