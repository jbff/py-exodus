#!/usr/bin/env python3
"""Write the C64 Ultima III character set to ``assets/data/c64_font.json``.

The C64 release keeps its 8x8 font at $B400 of the running game's memory:
96 glyphs of 8 bytes, the top row first and the left pixel in the high
bit. The game prints a character by its code (ASCII $20-$5F as is; lower
case $60-$7F is masked with AND #$1F, so 'a'-'z' are glyphs $01-$1A).

The input is a 64 KiB dump of the game's RAM, made from your own copy of
the game (the c64-u3 research project's ``u3gold_game_ram.bin``); it is
never shipped. The output keeps each glyph as eight rows of ``#`` (ink)
and ``.``, one glyph per line, indexed by its C64 code.

Usage: python scripts/extract_c64_font.py GAME_RAM.bin
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FONT_ADDR = 0xB400
GLYPHS = 96
OUT = Path(__file__).resolve().parent.parent / "assets" / "data" / "c64_font.json"


def glyph_rows(data: bytes, code: int) -> list[str]:
    return [
        "".join("#" if data[FONT_ADDR + code * 8 + y] & (0x80 >> x) else "." for x in range(8))
        for y in range(8)
    ]


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    data = Path(argv[1]).read_bytes()
    if len(data) != 0x10000:
        print(f"Not a 64 KiB RAM dump: {argv[1]}")
        return 2
    glyphs = [glyph_rows(data, code) for code in range(GLYPHS)]
    head = {
        "source": "Ultima III: Exodus (C64, 1983): the character set at $B400",
        "size": [8, 8],
        "note": "glyphs[code]: top row first, '#' is ink; 'a'-'z' are codes 1-26",
    }
    lines = ["{"]
    lines += [f"  {json.dumps(k)}: {json.dumps(v)}," for k, v in head.items()]
    lines.append('  "glyphs": [')
    lines += [
        f"    {json.dumps(rows)}{',' if i < GLYPHS - 1 else ''}" for i, rows in enumerate(glyphs)
    ]
    lines += ["  ]", "}"]
    OUT.write_text("\n".join(lines) + "\n")
    print(f"Wrote {GLYPHS} glyphs to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
