"""Ambrosia's shrines, the LairWare way (UltimaMain.c:1461-1484, UltimaMisc.c
Shrine()): no separate screen. Stand on a shrine and Enter: "Who enters?",
then "Offering*100-" a digit 0-9; the stat is set by the shrine's x position
(x & 3: Strength, Dexterity, Intelligence, Wisdom)."""
from __future__ import annotations

from py_exodus.constants import STAT_MOST

SHRINE_STATS: tuple[str, ...] = ("strength", "dexterity", "intelligence", "wisdom")
_RACE_CAP = {"strength": "max_str", "dexterity": "max_dex",
             "intelligence": "max_int", "wisdom": "max_wis"}

MSG_WHO = "Enter shrine!"
PROMPT_WHO = "WHO ENTERS?-"  # C64 $5992
PROMPT_OFFER = "OFFERING*100-"  # C64 SHNE $94BF
POINT = 100  # gold for one point of a stat (UltimaMisc.c:1071-1093)
MSG_INCAP = "INCAPACITATED!"
MSG_BEGONE = "THEN BE OFF!"  # C64 SHNE $94FB
MSG_CHEAT = "YOU CAN'T CHEAT THE GODS!"
MSG_SHAZAM = "SHAZAM!"


def shrine_stat(x: int) -> str:
    """LairWare ``shtype = xpos & 0x03``."""
    return SHRINE_STATS[x & 3]


def welcome(stat: str) -> str:
    return f"WELCOME TO THE SHRINE OF {stat.upper()}"  # C64 SHNE $940F


def offer(party, member, stat: str, amount: int) -> str:
    """Take ``amount`` hundred gold from the member and raise ``stat`` by
    ``amount``: capped at 99, then at the race's maximum (UltimaMisc.c:
    1071-1093; the full offering is charged even when the cap grants less).
    LW lifts the race cap once Exodus falls (``Party[16]``, :1091); the game
    ends there now (user ruling 2026-11-25), so the cap always holds.
    Returns the message to show."""
    if amount <= 0:
        return MSG_BEGONE
    char = getattr(member, "character", member)
    cost = amount * POINT
    if getattr(char, "gold", 0) < cost:
        return MSG_CHEAT
    char.adjust_gold(-cost)
    value = min(STAT_MOST, getattr(char, stat) + amount)
    cap = getattr(char.race, _RACE_CAP[stat])
    value = min(value, cap)
    setattr(char, stat, value)
    return MSG_SHAZAM
