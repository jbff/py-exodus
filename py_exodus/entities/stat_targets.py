"""The stats autoplay buys at the shrines, said once for both autoplays.

The combat sweet spot: strength and dexterity for fighters, a little less
for those who fight second, dexterity enough to hit for the casters, and a
caster's own stat to the game's most (``constants.STAT_MOST``).
"""
from __future__ import annotations

MELEE_STR, MELEE_DEX = 66, 74
SECOND_STR, SECOND_DEX = 55, 60
CASTER_DEX = 40  # to hit, for everyone
