"""The C64 original's words, shared by every screen.

USER RULING (2026-12-02): the C64 text (``u3gold``) is the authority for
what the game prints, where it reads right; LairWare stays the rules
authority. The strings here are the ones more than one module prints; the
ledger (docs/superpowers/plans/c64-text-ledger.md) lists every change and
each extraction error corrected.
"""
from __future__ import annotations

from py_exodus.constants import ArmorType, WeaponType

# ULT3 one-line answers.
WHAT = "WHAT?"  # $50F5
WHAT_ARROW = "<-WHAT?"  # $520F
NOT_HERE = "NOT HERE!"  # $521E
INVALID_MOVE = "INVALID MOVE!"  # $51F5
INCAPACITATED = "INCAPACITATED!"  # $5312
NO_SUCH_PLAYER = "NO SUCH PLAYER!"  # $6529
NONE_LEFT = "NONE LEFT!"  # $5F74
NO_EFFECT = "NO EFFECT!"  # $61DA
FAILED = "FAILED!"  # $6612
WATCH_OUT = "WATCH OUT!"  # $6632
NOT_ENOUGH_GOLD = "NOT ENOUGH GOLD!"  # $636A
DIRECT = "DIRECT-"  # $54B4, $59F1, $65F8, $669C
DIR = "DIR-"  # $61EE (the Other command's direction)

#: Weapon names, C64 table $88F9 in WeaponType order. The table's first
#: entry reads ``HAND``; the Ztats line ``02-HANDS-(A)`` ($6CC6) spells it
#: HANDS, which is kept (extraction or table truncation).
WEAPON_NAMES: dict[WeaponType, str] = dict(zip(WeaponType, (
    "HANDS", "DAGGER", "MACE", "SLING", "AXE", "BOW", "SWORD", "2-H-SWD",
    "+2 AXE", "+2 BOW", "+2 SWD", "GLOVES", "+4 AXE", "+4 BOW", "+4 SWD",
    "EXOTIC",
)))

#: Armour names, C64 table $895E in ArmorType order.
ARMOUR_NAMES: dict[ArmorType, str] = dict(zip(ArmorType, (
    "SKIN", "CLOTH", "LEATHER", "CHAIN", "PLATE", "+2 CHAIN", "+2 PLATE",
    "EXOTIC",
)))


def weapon_name(kind) -> str:
    try:
        return WEAPON_NAMES[WeaponType(kind)]
    except (ValueError, KeyError):
        return str(getattr(kind, "name", kind)).upper()


def armour_name(kind) -> str:
    try:
        return ARMOUR_NAMES[ArmorType(kind)]
    except (ValueError, KeyError):
        return str(getattr(kind, "name", kind)).upper()
