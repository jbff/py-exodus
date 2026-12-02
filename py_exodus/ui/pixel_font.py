"""Pixel alphabets drawn as data, for the victory ending.

No font files: every glyph is a small bitmap written out below (``#`` is
ink) and drawn with whole-pixel rectangles, so the lettering is clean and
evenly spaced at any integer scale.

- ``BLOCK``: 5x7 capitals, digits and punctuation (the victory page).
- ``TINY``: 3x5 capitals and digits (the small class and level line).
- ``LOGO``: 6x10 heavy capitals and digits for the banner words; drawn with
  :func:`render_banner` in the colours of the pyExodus title art.
- ``SERIF``: a 7x12 slab-serif face with both cases (the epilogue). Every
  glyph is 7 wide, so LairWare's 20-column lines keep their justified edges.
- :func:`c64_font`: the C64 original's 8x8 font, in capitals, loaded from
  ``assets/data/c64_font.json`` (the message panel with ``--font c64``).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pygame

Colour = tuple[int, int, int]


class PixelFont:
    """A bitmap face: ``glyphs`` maps a character to its rows of ``#``/``.``."""

    def __init__(
        self,
        name: str,
        height: int,
        glyphs: dict[str, tuple[str, ...]],
        spacing: int = 1,
        space_width: int | None = None,
        upper_only: bool = False,
        fallback: str | None = None,
    ) -> None:
        self.name = name
        self.height = height
        self.spacing = spacing
        self.upper_only = upper_only
        self.glyphs = dict(glyphs)
        #: Drawn for a character the face has no glyph for (else a blank).
        self.fallback = fallback
        for ch, rows in self.glyphs.items():
            if len(rows) != height or len({len(r) for r in rows}) != 1:
                raise ValueError(f"{name}: glyph {ch!r} is not a {height}-row grid")
        widths = [len(rows[0]) for rows in self.glyphs.values()]
        self.space_width = space_width if space_width is not None else max(widths)

    def _key(self, ch: str) -> str:
        return ch.upper() if self.upper_only else ch

    def has(self, ch: str) -> bool:
        """Whether ``ch`` can be drawn (a space always can)."""
        return ch == " " or self._key(ch) in self.glyphs

    def missing(self, text: str) -> set[str]:
        """The characters of ``text`` this face has no glyph for."""
        return {ch for ch in text if not self.has(ch)}

    def _rows(self, ch: str) -> tuple[str, ...] | None:
        rows = self.glyphs.get(self._key(ch))
        if rows is None and ch != " " and self.fallback is not None:
            rows = self.glyphs.get(self.fallback)
        return rows

    def _advance(self, ch: str) -> int:
        rows = self._rows(ch)
        return len(rows[0]) if rows is not None else self.space_width

    def width(self, text: str) -> int:
        """Width of ``text`` in font pixels (no trailing spacing)."""
        if not text:
            return 0
        return sum(self._advance(ch) for ch in text) + self.spacing * (len(text) - 1)

    def ink(self, text: str) -> set[tuple[int, int]]:
        """The inked (x, y) font pixels of ``text``. A character without a
        glyph is drawn as the face's fallback, or left blank without one."""
        out: set[tuple[int, int]] = set()
        x = 0
        for ch in text:
            rows = self._rows(ch)
            if rows is not None:
                for y, row in enumerate(rows):
                    for dx, cell in enumerate(row):
                        if cell == "#":
                            out.add((x + dx, y))
            x += self._advance(ch) + self.spacing
        return out

    def render(self, text: str, colour: Colour, scale: int = 1) -> pygame.Surface:
        """``text`` in one colour on a transparent surface, each font pixel
        a ``scale`` x ``scale`` square."""
        return _render(self, text, tuple(colour[:3]), int(scale))


@lru_cache(maxsize=512)
def _render(font: PixelFont, text: str, colour: Colour, scale: int) -> pygame.Surface:
    surf = pygame.Surface(
        (max(1, font.width(text) * scale), font.height * scale), pygame.SRCALPHA
    )
    for x, y in font.ink(text):
        surf.fill(colour, (x * scale, y * scale, scale, scale))
    return surf


@lru_cache(maxsize=64)
def render_banner(
    font: PixelFont,
    text: str,
    scale: int,
    stretch: int = 1,
    top: Colour = (238, 238, 119),
    bottom: Colour = (255, 119, 119),
    outline: Colour = (136, 0, 0),
) -> pygame.Surface:
    """A banner word in the style of the pyExodus title art: the top half of
    each letter in ``top``, the bottom half in ``bottom``, a one-pixel
    ``outline`` all round. ``stretch`` enlarges the letters before the
    outline goes on; ``scale`` is the size of one finished pixel."""
    ink = {
        (x * stretch + i, y * stretch + j)
        for x, y in font.ink(text)
        for i in range(stretch)
        for j in range(stretch)
    }
    w = font.width(text) * stretch + 2
    h = font.height * stretch + 2
    surf = pygame.Surface((w * scale, h * scale), pygame.SRCALPHA)
    for x, y in ink:
        surf.fill(outline, (x * scale, y * scale, 3 * scale, 3 * scale))
    half = font.height * stretch // 2
    for x, y in ink:
        surf.fill(top if y < half else bottom, ((x + 1) * scale, (y + 1) * scale, scale, scale))
    return surf


def _face(height: int, top: int, data: str) -> dict[str, tuple[str, ...]]:
    """Parse ``char row row ...`` lines; rows start ``top`` rows down and the
    grid is padded with blank rows to ``height``."""
    out: dict[str, tuple[str, ...]] = {}
    for line in data.strip().splitlines():
        ch, *rows = line.split()
        blank = "." * len(rows[0])
        grid = [blank] * top + rows
        grid += [blank] * (height - len(grid))
        out[ch] = tuple(grid)
    return out


BLOCK = PixelFont("block", 7, _face(7, 0, """
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .###. #...# #.... #.... #.... #...# .###.
D ####. #...# #...# #...# #...# #...# ####.
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .###. #...# #.... #.### #...# #...# .###.
H #...# #...# #...# ##### #...# #...# #...#
I .###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.
J ..### ...#. ...#. ...#. ...#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# ##..# #.#.# #..## #...# #...# #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# ##.## #...#
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
0 .###. #...# #..## #.#.# ##..# #...# .###.
1 ..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ##### ...#. ..#.. ...#. ....# #...# .###.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 ..##. .#... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. .#... .#... .#...
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ...#. .##..
! ..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..
? .###. #...# ....# ...#. ..#.. ..... ..#..
: ..... .##.. .##.. ..... .##.. .##.. .....
, ..... ..... ..... ..... .##.. ..#.. .#...
. ..... ..... ..... ..... ..... .##.. .##..
- ..... ..... ..... ##### ..... ..... .....
' ..#.. ..#.. .#... ..... ..... ..... .....
"""), upper_only=True, fallback="?")

TINY = PixelFont("tiny", 5, _face(5, 0, """
A .#. #.# ### #.# #.#
B ##. #.# ##. #.# ##.
C .## #.. #.. #.. .##
D ##. #.# #.# #.# ##.
E ### #.. ##. #.. ###
F ### #.. ##. #.. #..
G .## #.. #.# #.# .##
H #.# #.# ### #.# #.#
I ### .#. .#. .#. ###
J ..# ..# ..# #.# .#.
K #.# #.# ##. #.# #.#
L #.. #.. #.. #.. ###
M #.# ### ### #.# #.#
N ##. #.# #.# #.# #.#
O .#. #.# #.# #.# .#.
P ##. #.# ##. #.. #..
Q .#. #.# #.# ### .##
R ##. #.# ##. #.# #.#
S .## #.. .#. ..# ##.
T ### .#. .#. .#. .#.
U #.# #.# #.# #.# ###
V #.# #.# #.# #.# .#.
W #.# #.# ### ### #.#
X #.# #.# .#. #.# #.#
Y #.# #.# .#. .#. .#.
Z ### ..# .#. #.. ###
0 ### #.# #.# #.# ###
1 .#. ##. .#. .#. ###
2 ##. ..# .#. #.. ###
3 ##. ..# .#. ..# ##.
4 #.# #.# ### ..# ..#
5 ### #.. ##. ..# ##.
6 .## #.. ### #.# ###
7 ### ..# .#. .#. .#.
8 ### #.# ### #.# ###
9 ### #.# ### ..# ##.
- ... ... ### ... ...
. ... ... ... ... .#.
"""), upper_only=True, space_width=2)

LOGO = PixelFont("logo", 10, _face(10, 0, """
A ..##.. .####. ##..## ##..## ##..## ###### ###### ##..## ##..## ##..##
B #####. ###### ##..## ##..## #####. #####. ##..## ##..## ###### #####.
C .####. ###### ##..## ##.... ##.... ##.... ##.... ##..## ###### .####.
D ####.. #####. ##.### ##..## ##..## ##..## ##..## ##.### #####. ####..
E ###### ###### ##.... ##.... #####. #####. ##.... ##.... ###### ######
F ###### ###### ##.... ##.... #####. #####. ##.... ##.... ##.... ##....
G .####. ###### ##..## ##.... ##.### ##.### ##..## ##..## ###### .####.
H ##..## ##..## ##..## ##..## ###### ###### ##..## ##..## ##..## ##..##
I ###### ###### ..##.. ..##.. ..##.. ..##.. ..##.. ..##.. ###### ######
J ....## ....## ....## ....## ....## ....## ##..## ##..## ###### .####.
K ##..## ##.### ##.##. ####.. ###... ###... ####.. ##.##. ##.### ##..##
L ##.... ##.... ##.... ##.... ##.... ##.... ##.... ##.... ###### ######
M ##..## ###### ###### ###### ##..## ##..## ##..## ##..## ##..## ##..##
N ##..## ###.## ###.## ###### ###### ##.### ##.### ##..## ##..## ##..##
O .####. ###### ##..## ##..## ##..## ##..## ##..## ##..## ###### .####.
P #####. ###### ##..## ##..## ###### #####. ##.... ##.... ##.... ##....
Q .####. ###### ##..## ##..## ##..## ##..## ##.#.# ##..#. ###### .###.#
R #####. ###### ##..## ##..## ###### #####. ##.##. ##.##. ##..## ##..##
S .####. ###### ##..## ##.... ####.. ..#### ....## ##..## ###### .####.
T ###### ###### ..##.. ..##.. ..##.. ..##.. ..##.. ..##.. ..##.. ..##..
U ##..## ##..## ##..## ##..## ##..## ##..## ##..## ##..## ###### .####.
V ##..## ##..## ##..## ##..## .#..#. .####. .####. ..##.. ..##.. ..##..
W ##..## ##..## ##..## ##..## ##..## ##..## ###### ###### ###### ##..##
X ##..## ##..## ##..## .####. ..##.. ..##.. .####. ##..## ##..## ##..##
Y ##..## ##..## ##..## ##..## .####. ..##.. ..##.. ..##.. ..##.. ..##..
Z ###### ###### ....## ...### ..###. .###.. ###... ##.... ###### ######
0 .####. ###### ##..## ##..## ##..## ##..## ##..## ##..## ###### .####.
1 ..##.. .###.. ####.. ..##.. ..##.. ..##.. ..##.. ..##.. ###### ######
2 .####. ###### ##..## ....## ...### ..###. .###.. ###... ###### ######
3 .####. ###### ##..## ....## ..###. ..###. ....## ##..## ###### .####.
4 ...### ..#### .##.## ##..## ##..## ###### ###### ....## ....## ....##
5 ###### ###### ##.... #####. ###### ....## ....## ##..## ###### .####.
6 .####. ###### ##.... #####. ###### ##..## ##..## ##..## ###### .####.
7 ###### ###### ....## ...##. ...##. ..##.. ..##.. .##... .##... .##...
8 .####. ###### ##..## ##..## .####. .####. ##..## ##..## ###### .####.
9 .####. ###### ##..## ##..## ###### .##### ....## ....## ###### .####.
, .. .. .. .. .. .. ## ## .# #.
! ## ## ## ## ## ## ## .. ## ##
"""), upper_only=True, space_width=4)

#: The serif face: capitals and digits stand on row 8, the small letters are
#: six rows high (3-8), and tails hang down to row 11.
_SERIF_TALL = """
A ...#... ..###.. ..#.##. ..#.##. .#..##. .#####. .#...## .#...## ###.###
B #####.. .##..#. .##..#. .##..#. .####.. .##..#. .##..#. .##..#. #####..
C ..####. .##...# ##....# ##..... ##..... ##..... ##....# .##...# ..####.
D #####.. .##..#. .##...# .##...# .##...# .##...# .##...# .##..#. #####..
E ######. .##...# .##.... .##.#.. .####.. .##.#.. .##.... .##...# ######.
F ####### .##...# .##.... .##.#.. .####.. .##.#.. .##.... .##.... ####...
G ..####. .##...# ##....# ##..... ##..... ##..### ##...#. .##..#. ..###..
H ###.### .##..#. .##..#. .##..#. .#####. .##..#. .##..#. .##..#. ###.###
I ..####. ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ..####.
J ..##### ....##. ....##. ....##. ....##. ....##. #...##. #...##. .####..
K ###.### .##..#. .##.#.. .###... .####.. .##.##. .##..#. .##..## ###..##
L ####... .##.... .##.... .##.... .##.... .##.... .##.... .##...# #######
M ##...## .##.##. .##.##. .#.#.#. .#.#.#. .#...#. .#...#. .#...#. ###.###
N ##..### .##..#. .##..#. .#.#.#. .#.#.#. .#..##. .#..##. .#...#. ###..#.
O ..###.. .##..#. ##....# ##....# ##....# ##....# ##....# .##..#. ..###..
P ######. .##...# .##...# .##...# .#####. .##.... .##.... .##.... ####...
Q ..###.. .##..#. ##....# ##....# ##....# ##....# ##....# .##..#. ..####. .....##
R ######. .##...# .##...# .##...# .#####. .##.#.. .##..#. .##..#. ###..##
S .####.# ##...## ##....# .###... ..###.. ....### #....## ##...## #.####.
T ####### #..##.# ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ..####.
U ###.### .##..#. .##..#. .##..#. .##..#. .##..#. .##..#. .##..#. ..###..
V ###.### .##..#. .##..#. .##..#. ..##.#. ..###.. ..###.. ...#... ...#...
W ###.### .#...#. .#...#. .#...#. .#.#.#. .#.#.#. .##.##. .##.##. .#...#.
X ###.### .##..#. ..###.. ...##.. ...##.. ..###.. .#..##. .#..##. ###.###
Y ###.### .##..#. .##..#. ..###.. ...##.. ...##.. ...##.. ...##.. ..####.
Z ####### #...##. ....##. ...##.. ..##... ..##... .##.... .##...# #######
0 ..###.. .##.##. ##...## ##...## ##...## ##...## ##...## .##.##. ..###..
1 ...##.. ..###.. .####.. ...##.. ...##.. ...##.. ...##.. ...##.. .######
2 .#####. ##...## #....## ....##. ...##.. ..##... .##.... ##....# #######
3 .#####. ##...## .....## ....##. ..####. .....## .....## ##...## .#####.
4 ....##. ...###. ..####. .#..##. #...##. ####### ....##. ....##. ...####
5 ####### ##..... ##..... ######. .....## .....## .....## ##...## .#####.
6 ..####. .##.... ##..... ######. ##...## ##...## ##...## ##...## .#####.
7 ####### #....## ....##. ....##. ...##.. ...##.. ..##... ..##... ..##...
8 .#####. ##...## ##...## ##...## .#####. ##...## ##...## ##...## .#####.
9 .#####. ##...## ##...## ##...## .###### .....## .....## ....##. .####..
b ###.... .##.... .##.... .####.. .##..#. .##..#. .##..#. .##..#. #####..
d ...###. ....##. ....##. ..####. .#..##. .#..##. .#..##. .#..##. ..#####
f ...###. ..##..# ..##... .#####. ..##... ..##... ..##... ..##... .####..
h ###.... .##.... .##.... .####.. .##..#. .##..#. .##..#. .##..#. ###.###
i ....... ...##.. ....... ..###.. ...##.. ...##.. ...##.. ...##.. ..####.
j ....... ....##. ....... ...###. ....##. ....##. ....##. ....##. ....##. ....##. .#..##. ..###..
k ###.... .##.... .##.... .##.### .##.#.. .###... .####.. .##.##. ###.###
l ..###.. ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ..####.
t ....... ..#.... ..##... .#####. ..##... ..##... ..##... ..##..# ...###.
! ...##.. ...##.. ...##.. ...##.. ...##.. ...##.. ....... ...##.. ...##..
? .#####. ##...## .....## ....##. ...##.. ...##.. ....... ...##.. ...##..
' ...##.. ...##.. ..#.... ....... ....... ....... ....... ....... .......
"""
_SERIF_SMALL = """
a .####.. #...##. ..####. .##.##. ##..##. .###.##
c ..####. .##..#. .##.... .##.... .##..#. ..###..
e ..###.. .##..#. .#####. .##.... .##..#. ..###..
g ..##### .#..##. .#..##. .#..##. .#..##. ..####. ....##. .#..##. ..###..
m #####.. .#.#.#. .#.#.#. .#.#.#. .#.#.#. ##.#.##
n #####.. .##..#. .##..#. .##..#. .##..#. ###.###
o ..###.. .##..#. .##..#. .##..#. .##..#. ..###..
p #####.. .##..#. .##..#. .##..#. .##..#. .####.. .##.... .##.... ####...
q ..###.# .#..##. .#..##. .#..##. .#..##. ..####. ....##. ....##. ...####
r ###.##. .###..# .##.... .##.... .##.... ####...
s ..####. .##..#. ..##... ....##. .#..##. .####..
u ###.##. .##..#. .##..#. .##..#. .##..#. ..#####
v ###.### .##..#. .##..#. ..###.. ..###.. ...#...
w ##.#.## .#.#.#. .#.#.#. .#.#.#. ..#.#.. ..#.#..
x ###.### .##.#.. ..##... ..###.. .#..##. ###.###
y ###.### .##..#. .##..#. ..###.. ..###.. ...#... ...#... .#.#... .##....
z .###### .#..##. ...##.. ..##... .##..#. ######.
- ....... ....... .#####. ....... ....... .......
: ...##.. ...##.. ....... ....... ...##.. ...##..
. ....... ....... ....... ....... ...##.. ...##..
, ....... ....... ....... ....... ..##... ..##... ...#... ..#....
"""
SERIF = PixelFont(
    "serif", 12, {**_face(12, 0, _SERIF_TALL), **_face(12, 3, _SERIF_SMALL)}
)


# --- The C64 original's 8x8 font (--font c64) -----------------------------------

#: The C64 release's character set, extracted to text by
#: scripts/extract_c64_font.py: 96 glyphs of 8x8, indexed by C64 code.
C64_FONT_FILE = ("data", "c64_font.json")
C64_GLYPHS = 96
#: Glyphs the C64 set has beyond its ASCII run: its solid block ($40, drawn
#: for '@'; here the prompt cursor) and its up and down arrows ($5D, $5C).
_C64_SYMBOLS = {"█": 0x40, "▲": 0x5D, "↑": 0x5D, "↓": 0x5C}
#: Characters the port prints that the C64 set lacks, drawn as a near one.
#: '[' ']' '\\' '^' '_' are the C64's own symbols at those codes, so they
#: are drawn as the brackets and marks the port means.
_C64_STANDINS = {
    "[": "(", "]": ")", "\\": "/", "^": "▲", "_": "█",
    "—": "-", "–": "-", "·": ".", "…": ".",
    "→": ">", "›": ">", "×": "X",
}


def c64_glyph_rows(path: str | Path | None = None) -> list[list[str]]:
    """The 96 glyphs of ``assets/data/c64_font.json``, by C64 code."""
    if path is None:
        from py_exodus.assets import AssetManager

        path = AssetManager._resolve_assets_dir().joinpath(*C64_FONT_FILE)
    return json.loads(Path(path).read_text())["glyphs"]


@lru_cache(maxsize=1)
def c64_font() -> PixelFont:
    """The C64 original's font as a PixelFont: ASCII ' '-'?' and 'A'-'Z' at
    their own codes. Text is drawn in capitals, as the C64 game prints it:
    its codes 1-26 (where the game's AND #$1F puts 'a'-'z') hold small
    capitals, an 'i' like ';' and an 'n' like a Cyrillic 'н', which read
    badly in the port's mixed-case lines, so they are kept in the data but
    not drawn."""
    rows = c64_glyph_rows()
    glyphs: dict[str, tuple[str, ...]] = {}
    for code in range(0x20, 0x40):
        glyphs[chr(code)] = tuple(rows[code])
    for code in range(0x41, 0x5B):
        glyphs[chr(code)] = tuple(rows[code])
    for ch, code in _C64_SYMBOLS.items():
        glyphs[ch] = tuple(rows[code])
    for ch, like in _C64_STANDINS.items():
        glyphs[ch] = glyphs[like]
    # Every glyph is 8 wide with its own gap, as on the C64's 40 columns.
    return PixelFont("c64", 8, glyphs, spacing=0, space_width=8, upper_only=True, fallback="?")
