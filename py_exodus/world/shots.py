"""The shots of Sosaria's pirates and dragons: the game's own values, read by
the game (screens/overworld.py, ``_lw_monster_shoot`` and
``_lw_bomb_party``) and by everyone who judges a shot. Each has one place:
here.

Half the time, on its turn, a shooter on the party's screen fires toward the
party, a square at a time on each axis, ``SHOT_RANGE`` squares at most. A
shot that reaches the party hurts every living member: the C64 bomb on the
surface, one of ``SURFACE_HITS``.
"""
from __future__ import annotations

from py_exodus.constants import VIEWPORT_TILES
from py_exodus.world.chests import ROLLS, bomb_hits

# LairWare map values 0x3C and 0x74 (UltimaMisc.c:1224, 1242).
SHOOTERS = ("pirate", "dragon")
# GetXY values 0x08, 0x46, 0x48 stop the shot (screen tiles, tile * 2).
BLOCKERS = ("mountains", "wall", "blank")
SHOT_RANGE = 3  # squares a shot flies
CANNON_RANGE = 3  # and one of the party's own, from its ship
#: Squares each way of the party: a shooter fires only from the 11x11 screen.
SHOT_VIEW = VIEWPORT_TILES // 2
#: Rolls of ``ROLLS`` on which a shooter fires: half its turns.
FIRES = 128
#: What a hit takes from each living member, one for each roll (8 to 85).
SURFACE_HITS = bomb_hits(0)
#: The most a hit takes from each living member: a shot, or a chest's bomb on Sosaria.
SURFACE_MOST = max(SURFACE_HITS)
