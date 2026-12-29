"""The maps the party remembers (user 2026-12-21): every town, castle, dungeon
level and both lands. A map fills in with what the party sees of it, or all at
once, for good, when a gem (or Vieda) shows it.

It lives in the notebook (``party.discovery``), each fact in one place:
Sosaria's tiles seen in ``seen``, a dungeon's cells and its levels peered in
``dseen`` and ``peered`` (dungeon_knowledge), and here ``tseen`` (map id ->
tiles seen, a 64x64 bit set as hex) for the towns, castles and Ambrosia, and
``mapped`` (ids of the maps shown whole).

Only the mini-map and the notebook's boxes (ui/clue_marks.py) read ``tseen``
and ``mapped``. Discovery autoplay decides
by neither, so it plays the same with them or without.
"""
from __future__ import annotations

from py_exodus.autoplay import discovery

SOSARIA, AMBROSIA = 0, 13
SIZE = discovery.SOSARIA_SIZE
_BYTES = SIZE * SIZE // 8


def seen_hex(nb: dict | None, map_id: int) -> str:
    """The tiles seen on a 64x64 map, as the notebook keeps them."""
    if not nb:
        return ""
    return (nb.get("seen") if map_id == SOSARIA else nb.get("tseen", {}).get(str(map_id))) or ""


def bits(text: str) -> bytearray:
    return bytearray.fromhex(text) if len(text) == 2 * _BYTES else bytearray(_BYTES)


def is_mapped(nb: dict | None, map_id: int) -> bool:
    """The whole map has been shown. Discovery autoplay notes its own gem on
    Ambrosia (``ambrosia_peered``)."""
    if not nb:
        return False
    return map_id in nb.get("mapped", ()) or (map_id == AMBROSIA and bool(nb.get("ambrosia_peered")))


def note_mapped(nb: dict, map_id: int) -> None:
    if not is_mapped(nb, map_id):
        nb.setdefault("mapped", []).append(map_id)


def note_seen(nb: dict, map_id: int, tiles) -> None:
    """Mark ``tiles`` of a town, a castle or Ambrosia seen (Sosaria's go
    through ``discovery.see``, which finds places by them)."""
    old = seen_hex(nb, map_id)
    b = bits(old)
    for x, y in tiles:
        if 0 <= x < SIZE and 0 <= y < SIZE:
            i = y * SIZE + x
            b[i >> 3] |= 1 << (i & 7)
    new = b.hex()
    if new != old:
        nb.setdefault("tseen", {})[str(map_id)] = new
