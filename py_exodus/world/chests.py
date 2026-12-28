"""Shared treasure-chest pipeline used by the overworld, town, and dungeon screens.

Rules: LairWare GetChest / GetChestBooty (UltimaMain.c:1583-1740); the trap
order, damage and evade follow the C64 ($5B15-$5C37, $7425; user ruling
2026-12-02). The chest-object bookkeeping
(``take_chest_object``) and the 50% trap roll agree with LairWare.
"""
from __future__ import annotations

import random
from functools import cache
from typing import TYPE_CHECKING, Any

from py_exodus.c64_text import armour_name, weapon_name
from py_exodus.audio import cue
from py_exodus import debug, special_commands
from py_exodus.constants import MOST_GOLD, Status
from py_exodus.entities.party import PartyDeathException
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.entities.party import Party, PartyMember


ROLLS = 256  # the game's roll of a byte, 0-255


class ChestNotFound(Exception):
    """Raised when a Get (G) finds no chest where it looked; callers log "NOT HERE!"."""


class ChestOpenResult(list):
    """The chest's log lines, carrying the credited gold total (``result.gold``)
    and the item-drop lines (``result.item_lines``).

    A ``list`` subclass so existing callers that iterate or compare the lines
    keep working unchanged while the dungeon state reads the gold figure for
    its event payload.
    """

    def __init__(self) -> None:
        super().__init__()
        self.gold: int = 0
        self.item_lines: list[str] = []


def floor_tile():
    """The floor an opened or stolen chest tile becomes (LairWare
    ``PutXYVal(0x20, ...)``: tile 8)."""
    from py_exodus.assets import TileDef

    return TileDef(index=8, name="floor", rule="floors")


def take_chest_object(party: Party, x: int, y: int, game_map: Any = None) -> dict:
    """Pop the chest dynamic object exactly at (x, y) and return it.

    The chest object must sit exactly at (x, y): there is no adjacency scan.
    Raises ChestNotFound when no chest object is there.
    """
    from py_exodus.entities.party import objects_on  # noqa: F811

    objs = party.dynamic_objects if game_map is None else objects_on(party, game_map)
    for obj in objs:
        if obj.get("tile") == "chest" and obj.get("x", -1) == x and obj.get("y", -1) == y:
            party.dynamic_objects.remove(obj)
            return obj
    raise ChestNotFound("NOT HERE!")


def open_chest(
    party: Party,
    member: PartyMember,
    dungeon: bool = False,
    disarmed: bool = False,
) -> ChestOpenResult:
    """Open the chest the caller located: roll traps unless disarmed, credit gold.

    Mutates ``member.gold`` / ``member.hp`` / ``member.status`` (and, for a Gas
    trap, the rest of the party) and returns the log lines the screen should add.
    ``disarmed=True`` is the APPAR_UNEM path and skips the trap roll entirely but
    still rolls the item drops (LW's trap cases 0/1/3 all fall into the same
    GetChestBooty rolls, UltimaMain.c:1683-1733; the sprung-Bomb case 2 is the
    lone early return — see ``_chest_trap``).
    ``dungeon`` distinguishes the caller: the dungeon and surface routes share
    the same trap and gold rules.
    """
    lines = ChestOpenResult()
    if not disarmed:
        trap_lines, bomb_sprung = _chest_trap(party, member)
        lines.extend(trap_lines)
        if bomb_sprung:
            # LW case 2 (UltimaMain.c:1655-1663) returns unconditionally after
            # BombTrap — no GetChestBooty gold or item drops, wipe or not.
            return lines

    lines.gold = chest_booty(member, lines)
    return lines


def chest_booty(member: PartyMember, lines: ChestOpenResult | None = None) -> int:
    """LairWare GetChestBooty (UltimaMain.c:1684-1726), shared by G, the
    disarmed APPAR UNEM path and a successful Steal (GetChest(2, ...)).

    Gold is the C64's ``rand(100) | $30`` made BCD by $7037 ($5C43-$5C4A),
    which the GBC writes as ``make_rnd(0x64) | 0x30``, less 100 when over
    100 (menucmd.c:1156-1158, dungfun2.c:651-652): 48-63 or 12-27 (user
    ruling 2026-12-02; LairWare's 30-100). Added with AddGold's cap (MOST_GOLD). Then ``RandNum(0, 255) > 63`` ends it (75%);
    otherwise a weapon roll ``w = RandNum(0, 255)``: when ``w < 128`` the
    weapon is ``(RandNum(0, 255) & w) & 7`` and a nonzero one is the find
    (Dagger..2-Handed Sword). With no weapon, the armour roll works the same
    way with ``& 3`` (Cloth..Chain). AddItem caps a stack at 99
    (UltimaMisc.c:504-508). Returns the gold; appends the log lines.
    """
    if lines is None:
        lines = ChestOpenResult()
    # GetChestBooty's Creak dropped (user ruling 2026-12-01).
    gold = booty_gold(random.randrange(ROLLS))
    if member.gold + gold > MOST_GOLD:
        cue(sfx.ERROR)  # AddGold overflowing, UltimaMain.c:1695-1698
    member.gold = max(0, min(MOST_GOLD, member.gold + gold))
    lines.append(f"GOLD+{gold}")  # C64 $5C3A
    lines.gold = gold

    lines.item_lines = _chest_item_drops(member)
    lines.extend(lines.item_lines)
    return gold


def booty_gold(roll: int) -> int:
    """A chest's gold for one roll of 0-255: the C64's ``rand(100) | $30``
    ($46ED), less 100 when over 100 ($7037: the hundreds drop out)."""
    gold = (roll % 100) | 0x30
    return gold - 100 if gold > 100 else gold


#: The most gold a chest holds.
MOST_BOOTY = max(map(booty_gold, range(ROLLS)))


#: A chest is trapped one time in this many; the trap's kind, of TRAPS, is
#: ``trap_kind`` of two rolls of 0-255.
TRAPPED = 2
TRAPS = ("ACID TRAP!", "POISON TRAP!", "BOMB TRAP!", "GAS TRAP!")
TRAP_ACID, TRAP_POISON, BOMB, TRAP_GAS = range(len(TRAPS))  # the bomb leaves no booty


def trap_kind(a: int, b: int) -> int:
    """The C64's ``(rand & rand) & 3``: acid 9/16, poison 3/16, bomb 3/16, gas 1/16."""
    return (a & b) & 0x03


@cache
def trap_odds() -> dict[int, float]:
    """The chance that a chest has a trap of each kind: one in ``TRAPPED``
    is trapped, of kind ``trap_kind``."""
    kinds = [trap_kind(a, b) for a in range(ROLLS) for b in range(ROLLS)]
    return {kind: kinds.count(kind) / len(kinds) / TRAPPED for kind in set(kinds)}


def _chest_item_drops(member: PartyMember) -> list[str]:
    """LairWare GetChestBooty's item rolls (UltimaMain.c:1702-1726)."""
    if random.randrange(ROLLS) > 63:
        return []
    wpn = random.randrange(ROLLS)
    if wpn < 128:
        wpn = (random.randrange(ROLLS) & wpn) & 0x07
        if wpn != 0:
            weapon = special_commands.WEAPON_ORDER[wpn]
            special_commands.add_item(member.weapons, weapon, getattr(member, "weapon", None))
            return [f"AND A {weapon_name(weapon)}"]  # C64 $5C78
    arm = random.randrange(ROLLS)
    if arm < 128:
        arm = (random.randrange(ROLLS) & arm) & 0x03
        if arm != 0:
            armor = special_commands.ARMOR_ORDER[arm]
            special_commands.add_item(member.armors, armor, getattr(member, "armor", None))
            return [f"AND {armour_name(armor)}"]  # C64 $5CAF
    return []


def disarm_factor(member: Any) -> int:
    """The trap-evade threshold: :func:`steal_disarm_fails` dodges when a
    byte roll is under it (C64 $7425, GBC testplayerdex2 menucmd.c:975-996).
    DEX, plus $80 for a Thief and $40 for a Barbarian, Illusionist, Ranger
    or Alchemist, each with the 1 the C64's ``ADC`` carries in from the
    matching ``CMP`` (+129, +65): the same odds as LairWare's ``RandNum(0,
    255) > factor`` failing (UltimaMisc.c:510-529). The Alchemist's bonus is
    LairWare's, the NES's and the GBC's, not the C64's (user ruling
    2026-12-02: kept, ledger C-27)."""
    from py_exodus.constants import Profession

    factor = int(getattr(member, "dex", 0) or 0)
    profession = getattr(member, "profession", None)
    if profession == Profession.THIEF:
        factor += 0x80 + 1
    elif profession in (Profession.BARBARIAN, Profession.ILLUSIONIST,
                        Profession.RANGER, Profession.ALCHEMIST):
        factor += 0x40 + 1
    return factor


def steal_disarm_fails(member: Any) -> bool:
    """The C64 $7425 check: the trap goes off unless ``rand < factor``
    (``CMP $53; BCS`` fails). A 25-DEX Thief dodges 154 in 256, a 25-DEX
    Fighter 25 in 256."""
    return random.randrange(ROLLS) >= disarm_factor(member)


def c64_bomb_damage(level: int, rng: Any = None) -> int:
    """One member's share of the C64 bomb ($5BBF-$5BCF, shared by the chest
    bomb, the dungeon pit trap, the town fireball and a cannon hit): two
    decimal-mode subtracts at $7049, ``rand & $77`` (BCD: 0-7, 10-17 ..
    70-77) and ``($23 + 1) << 3`` with $23 the dungeon level (0 on the
    surface), whose bytes $08 $10 $18 .. $40 read as BCD are 8, 10, 18,
    20, 28, 30, 38, 40. LairWare read both as binary (0-119 plus
    (level + 1) * 8); user ruling 2026-12-02: the C64 wins."""
    roll = rng.randint(0, ROLLS - 1) if rng is not None else random.randrange(ROLLS)
    return c64_bomb(level, roll)


@cache
def bomb_hits(level: int) -> tuple[int, ...]:
    """What the bomb takes from each member on dungeon level ``level``,
    counted from 0 as the game's z is (the top level and the surface are
    both 0), one for each roll."""
    return tuple(c64_bomb(level, roll) for roll in range(ROLLS))


def c64_bomb(level: int, roll: int) -> int:
    """The bomb's share for one roll of 0-255 (:func:`c64_bomb_damage`)."""
    from py_exodus.combat.resolver import from_bcd

    level_byte = ((int(level) + 1) << 3) & 0xFF
    return from_bcd(roll & 0x77) + from_bcd(level_byte)


def _chest_trap(party: Party, member: PartyMember) -> tuple[list[str], bool]:
    """A chest's trap, the C64's way ($5B15-$5C37).

    Returns ``(trap_lines, bomb_sprung)``; ``bomb_sprung`` ends open_chest
    before the booty rolls.

    Half the chests are trapped. The type comes first, ``(rand & rand) &
    3`` (9/16 Acid, 3/16 Poison, 3/16 Bomb, 1/16 Gas), and its name is
    printed; then the evade check ($5C19 -> $7425, :func:`steal_disarm_fails`)
    prints TRAP EVADED! and goes to the booty, or the trap goes off:
      0 Acid  — the opener loses ``rand & $37`` read as BCD (0-7, 10-17,
                20-27, 30-37)                                ($5B5B)
      1 Poison— the opener is poisoned                         ($5B85)
      2 Bomb  — every Good or Poisoned member takes
                :func:`c64_bomb_damage`; no gold or items follow, wipe or
                not ($5BA0-$5BA6)
      3 Gas   — every living member is poisoned, no damage     ($5BEC)
    """
    if random.randrange(TRAPPED) != 0:  # hasTrap = rand.nextInt(2) == 0
        return [], False

    which_trap = trap_kind(random.randrange(ROLLS), random.randrange(ROLLS))
    name = TRAPS[which_trap]

    if not steal_disarm_fails(member):  # C64 $5C19 -> $7425
        cue(sfx.FAIL)  # the $FA chirp, $5C32
        return [name, "TRAP EVADED!"], False  # C64 $5C1F

    if which_trap == TRAP_POISON:
        if member.status != Status.POISONED and not debug.blocks_poison():
            member.status = Status.POISONED
        cue(sfx.HIT)  # $F7, $5B7D
        return [name], False  # C64 $5B66

    if which_trap == BOMB:  # $5BA9
        # Party-wide through the apply_damage chokepoint, living members only
        # ($7410). A wipe is caught here, as the acid trap's is, so BOMB
        # TRAP! still reaches the log (the death had no named cause); the
        # calling screen's death check ends the game. $5BA6 jumps past the
        # booty: gold and item drops never follow a sprung bomb.
        try:
            for m in party.members:
                if m.is_disabled():  # Good or Poisoned only: ashes stay ashes
                    continue
                cue(sfx.HIT)  # $F7, $5BB7
                m.apply_damage(c64_bomb_damage(party.dungeon_level))
        except PartyDeathException:
            pass
        return [name], True  # C64 $5B91

    if which_trap == TRAP_GAS:  # poisons the whole party, no damage
        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): Gas trap poisons every living member (GBC menucmd.c:1077-1147; LW UltimaMain.c:1665-1681 case 3)
        # Same status write as the POISON branch above — a party-wide loop
        # instead of the opener alone, skipping dead members.
        # LW poisons CheckAlive members only (UltimaMain.c:1672-1679): the
        # dead and the ashes are untouched.
        for m in party.members:
            if not m.is_disabled():
                cue(sfx.HIT)  # $F7, $5BFD
                if not debug.blocks_poison():
                    m.status = Status.POISONED
        return [name], False  # C64 $5BDE

    cue(sfx.HIT)  # $F7, $5B53
    _apply_fire_lava(member)  # FIRE (Acid Trap): the opening member only
    return [name], False  # C64 $5B3E


def _apply_fire_lava(member: PartyMember) -> None:
    """The C64 acid trap ($5B5B-$5B60): ``rand & $37`` goes straight into
    the BCD subtract at $7049, so 0-7, 10-17, 20-27 or 30-37 HP (32
    values, mean 18.5) on the opener; LairWare read it as binary, 0-55.
    No Mark of Fire immunity."""
    if member.is_disabled():
        return
    try:
        member.apply_damage(acid(random.randrange(ROLLS)))
    except PartyDeathException:
        pass


def acid(roll: int) -> int:
    """The acid's share for one roll of 0-255 (:func:`_apply_fire_lava`)."""
    from py_exodus.combat.resolver import from_bcd

    return from_bcd(roll & 0x37)
