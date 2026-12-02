"""The C64 original's wireframe dungeon view (``--dungeon c64``).

Adopted from the c64-u3 research project's ``classic_dungeon_ddrw_pygame.py``
(at its commit de4998d): a pure-pygame port of DDRW.bin ($1800-$1FFF), the
1983 C64 Ultima III dungeon renderer. That project checked it pixel for pixel
against the original 6502 code run in an emulator (40 of 40 views
identical); ``tests/test_dungeon_c64.py`` keeps one hash per view, taken
from the 6502 run on this port's own dungeon maps (the same bytes as the
C64's MAPM-MAPS).

Nothing is loaded at runtime: the original's perspective tables (view-slot
offsets, wall and door polygons, ladders, chests) are carried below as
numbers. The drawing code is kept as adopted; only this header is new and
the module's self-test (which read the C64 disk files) is replaced by the
pytest.

Grid: 256 cells (row-major ``y * 16 + x``, or 16 rows of 16) in the
original's dungeon bytes: $80 wall, $A0 secret door (drawn as a wall), $C0
door, $10 ladder up, $20 ladder down, $40 chest. Facing 0 north (y - 1),
1 east, 2 south, 3 west. The view is 176 x 176, white lines on black;
unlit, it is all black, as on the C64 ($4C, the torch).
"""
import pygame

# Relative (dx, dy) offsets for the 32 perspective view slots ($1960 / $1980)
_DX = [0, -1, 1, -1, 0, 1, -2, -1, 1, 2, -2, -1, 0, 1, 2, -3, -2, -1, 1, 2, 3, -3, -2, -1, 0, 1, 2, 3, -2, -1, 1, 2]
_DY = [0, 0, 0, -1, -1, -1, -1, -1, -1, -1, -2, -2, -2, -2, -2, -2, -2, -2, -2, -2, -2, -3, -3, -3, -3, -3, -3, -3, -3, -3, -3, -3]

# Wall (0..31) & Door-cutout (32..63) vertical-hatch polygon table ($1D00-$1EFF)
# Each entry: (x, y_top, y_bot, dx, step_top, step_bot, count)
_POLY = [
    (0, 0, 128, 2, 255, 255, 65),
    (1, 0, 128, 2, 1, 1, 16),
    (127, 0, 128, 254, 1, 1, 16),
    (0, 32, 96, 2, 255, 255, 16),
    (32, 32, 96, 2, 255, 255, 33),
    (128, 32, 96, 254, 255, 255, 16),
    (1, 32, 96, 2, 2, 2, 16),
    (33, 32, 96, 2, 1, 1, 8),
    (95, 32, 96, 254, 1, 1, 8),
    (127, 32, 96, 254, 2, 2, 16),
    (0, 48, 80, 2, 255, 255, 16),
    (32, 48, 80, 2, 255, 255, 8),
    (48, 48, 80, 2, 255, 255, 17),
    (96, 48, 80, 254, 255, 255, 8),
    (128, 48, 80, 254, 255, 255, 16),
    (1, 48, 80, 2, 4, 4, 16),
    (33, 48, 80, 2, 2, 2, 8),
    (49, 48, 80, 2, 1, 1, 4),
    (79, 48, 80, 254, 1, 1, 4),
    (95, 48, 80, 254, 2, 2, 8),
    (127, 48, 80, 254, 4, 4, 16),
    (0, 56, 72, 2, 255, 255, 16),
    (32, 56, 72, 2, 255, 255, 8),
    (48, 56, 72, 2, 255, 255, 4),
    (56, 56, 72, 2, 255, 255, 9),
    (80, 56, 72, 254, 255, 255, 4),
    (96, 56, 72, 254, 255, 255, 8),
    (128, 56, 72, 254, 255, 255, 16),
    (49, 56, 72, 2, 2, 2, 4),
    (57, 56, 72, 2, 1, 1, 4),
    (71, 56, 72, 254, 1, 1, 4),
    (79, 56, 72, 254, 2, 2, 4),
    (32, 32, 128, 2, 255, 255, 33),
    (2, 32, 128, 2, 2, 1, 8),
    (126, 32, 128, 254, 2, 1, 8),
    (1, 48, 96, 2, 255, 255, 8),
    (49, 48, 96, 2, 255, 255, 16),
    (127, 48, 96, 254, 255, 255, 8),
    (12, 46, 91, 2, 4, 2, 6),
    (38, 46, 91, 2, 2, 1, 3),
    (90, 46, 91, 254, 2, 1, 3),
    (116, 46, 91, 254, 4, 2, 6),
    (17, 56, 80, 2, 255, 255, 5),
    (35, 56, 80, 2, 255, 255, 5),
    (59, 56, 80, 2, 255, 255, 6),
    (93, 56, 80, 254, 255, 255, 5),
    (111, 56, 80, 254, 255, 255, 5),
    (14, 54, 77, 2, 8, 4, 4),
    (38, 54, 77, 2, 4, 2, 2),
    (52, 54, 77, 2, 2, 1, 1),
    (76, 54, 77, 254, 2, 1, 1),
    (90, 54, 77, 254, 4, 2, 2),
    (114, 54, 77, 254, 8, 4, 4),
    (17, 60, 72, 2, 255, 255, 3),
    (37, 60, 72, 2, 255, 255, 3),
    (51, 60, 72, 2, 255, 255, 3),
    (61, 60, 72, 2, 255, 255, 4),
    (77, 60, 72, 254, 255, 255, 3),
    (91, 60, 72, 254, 255, 255, 3),
    (127, 60, 72, 254, 255, 255, 3),
    (52, 63, 70, 2, 1, 2, 1),
    (60, 63, 70, 2, 1, 1, 1),
    (68, 63, 70, 254, 1, 1, 1),
    (76, 63, 70, 254, 1, 2, 1),
]

# Ladder coordinates ($1F00-$1FA7): (x_left, x_right, y_left, y_right, rung1_y, rung2_y)
_LADDER = [
    (48, 80, 16, 16, 32, 52),
    (0, 16, 0, 16, 32, 52),
    (112, 128, 16, 0, 32, 52),
    (24, 32, 40, 0, 48, 58),
    (56, 72, 40, 40, 48, 58),
    (96, 104, 0, 40, 48, 58),
    (0, 8, 0, 40, 48, 58),
    (32, 40, 0, 40, 48, 58),
    (88, 96, 40, 0, 48, 58),
    (120, 128, 40, 0, 48, 58),
    (28, 32, 52, 0, 56, 61),
    (44, 48, 52, 0, 56, 61),
    (60, 68, 52, 52, 56, 61),
    (80, 84, 0, 52, 56, 61),
    (96, 100, 0, 52, 56, 61),
    (0, 4, 0, 52, 56, 61),
    (32, 36, 0, 52, 56, 61),
    (48, 52, 0, 52, 56, 61),
    (76, 80, 52, 0, 56, 61),
    (92, 96, 52, 0, 56, 61),
    (124, 128, 52, 0, 56, 61),
]

# Chest coordinates ($1FAC-$1FFF): (x0, x1, y_top, y_bot)
_CHEST = [
    (48, 80, 104, 120),
    (0, 16, 104, 120),
    (112, 128, 104, 120),
    (24, 32, 84, 92),
    (56, 72, 84, 92),
    (96, 104, 84, 92),
    (0, 8, 84, 92),
    (32, 40, 84, 92),
    (88, 96, 84, 92),
    (120, 128, 84, 92),
    (28, 32, 74, 78),
    (44, 48, 74, 78),
    (60, 68, 74, 78),
    (80, 84, 74, 78),
    (96, 100, 74, 78),
    (12, 20, 74, 78),
    (32, 36, 74, 78),
    (48, 52, 74, 78),
    (76, 80, 74, 78),
    (92, 96, 74, 78),
    (108, 116, 74, 78),
]


def render_classic_dungeon_surface(
    grid,
    px,
    py,
    facing,
    lit=True,
    fg=(255, 255, 255),
    bg=(0, 0, 0),
    scale=1,
    target=None,
):
    """
    Render the authentic 1983 C64 Ultima III 176x176 wireframe dungeon viewport
    directly onto a pygame.Surface using only pygame drawing calls.

    Parameters
    ----------
    grid : bytes | bytearray | Sequence[int] | Sequence[Sequence[int]]
        16x16 dungeon level (256 flat bytes row-major y*16+x, or 16x16 2D list).
    px, py : int
        Player coordinates (0..15, wraps modulo 16).
    facing : int
        0=North, 1=East, 2=South, 3=West.
    lit : bool
        False renders pure blackness (unlit torch, matching $1806 LDA $4C).
    fg, bg : tuple[int, int, int]
        Foreground and background RGB colors.
    scale : int
        Integer nearest-neighbor scale factor (ignored if target is provided).
    target : pygame.Surface | None
        Optional pre-allocated 176x176 pygame.Surface to draw into.
    """
    surf = target if target is not None else pygame.Surface((176, 176))
    surf.fill(bg)
    if not lit:
        if target is None and scale > 1:
            return pygame.transform.scale(surf, (176 * scale, 176 * scale))
        return surf

    if len(grid) == 16 and not isinstance(grid[0], int):
        flat = [grid[r][c] for r in range(16) for c in range(16)]
    else:
        flat = grid

    def set_px(x, y):
        vx = (x & 0xFF) + 23
        vy = (y & 0xFF) + 24
        if 0 <= vx < 176 and 0 <= vy < 176:
            surf.set_at((vx, vy), fg)

    def draw_vline(x, y0, y1, erase=False):
        vx = (x & 0xFF) + 23
        if not (0 <= vx < 176):
            return
        start = y0 & 0xFF
        end = y1 & 0xFF
        if end <= start:
            return
        vy0 = max(0, start + 24)
        vy1 = min(176, end + 24)
        if vy1 > vy0:
            surf.fill(bg if erase else fg, (vx, vy0, 1, vy1 - vy0))

    def draw_line(x0, y0, x1, y1):
        """Exact port of DDRW.bin Bresenham line drawer ($1B7E-$1C10)."""
        x_cur, y_cur = x0 & 0xFF, y0 & 0xFF
        dx = x1 - x0
        if dx < 0:
            dx = -dx
            sx = -1
        else:
            sx = 1
        dy = y1 - y0
        if dy < 0:
            dy = -dy
            sy = -1
        else:
            sy = 1

        if dx >= dy:
            cnt = dx
            if cnt == 0:
                return
            err = cnt >> 1
            for _ in range(cnt):
                err += dy
                if err >= dx:
                    err -= dx
                    y_cur = (y_cur + sy) & 0xFF
                x_cur = (x_cur + sx) & 0xFF
                set_px(x_cur, y_cur)
        else:
            cnt = dy
            if cnt == 0:
                return
            err = cnt >> 1
            for _ in range(cnt):
                err += dx
                if err >= dy:
                    err -= dy
                    x_cur = (x_cur + sx) & 0xFF
                y_cur = (y_cur + sy) & 0xFF
                set_px(x_cur, y_cur)

    def draw_poly(slot):
        """Exact port of $19B7: vertical-hatched wall or black door cutout."""
        x, y_top, y_bot, dx, st_top, st_bot, count = _POLY[slot]
        if facing & 1:
            x = (x + 1) & 0xFF
        c_top = st_top
        c_bot = st_bot
        erase = (slot == 0x20)
        while True:
            draw_vline(x, y_top, y_bot, erase=erase)
            count = (count - 1) & 0xFF
            if count == 0:
                break
            x = (x + dx) & 0xFF
            c_top = (c_top - 1) & 0xFF
            if c_top == 0:
                c_top = st_top
                y_top = (y_top + 1) & 0xFF
            c_bot = (c_bot - 1) & 0xFF
            if c_bot == 0:
                c_bot = st_bot
                y_bot = (y_bot - 1) & 0xFF
            if dx != 1:
                c_top = (c_top - 1) & 0xFF
                if c_top == 0:
                    c_top = st_top
                    y_top = (y_top + 1) & 0xFF
                c_bot = (c_bot - 1) & 0xFF
                if c_bot == 0:
                    c_bot = st_bot
                    y_bot = (y_bot - 1) & 0xFF
        return 0xFF

    def draw_chest(slot):
        if slot >= 21:
            return
        x0, x1, y_top, y_bot = _CHEST[slot]
        if x0 >= 0x80:
            return
        for x in range(x0, x1):
            draw_vline(x, y_top, y_bot, erase=False)

    def draw_ladder(slot, is_down):
        if slot >= 21:
            return
        xl, xr, yl, yr, r1, r2 = _LADDER[slot]
        if xl >= 0x80:
            return
        if yl != 0:
            y = (0x7F - yl) if is_down else yl
            draw_line(xl, y, xl, 0x40)
            draw_line(xl + 1, y, xl + 1, 0x40)
        if yr != 0:
            y = (0x7F - yr) if is_down else yr
            draw_line(xr, y, xr, 0x40)
            draw_line(xr - 1, y, xr - 1, 0x40)
        y_r1 = (0x7F - r1) if is_down else r1
        draw_line(xl, y_r1, xr, y_r1)
        y_r2 = (0x7F - r2) if is_down else r2
        draw_line(xl, y_r2, xr, y_r2)

    def visit(slot):
        dx, dy = _DX[slot], _DY[slot]
        for _ in range(facing & 3):
            dx, dy = -dy, dx
        cx = (px + dx) & 0x0F
        cy = (py + dy) & 0x0F
        cell = flat[cy * 16 + cx]
        if cell < 0x80:
            if cell & 0x10:
                draw_ladder(slot, is_down=False)
            if cell & 0x20:
                draw_ladder(slot, is_down=True)
            if cell & 0x40:
                draw_chest(slot)
            return 0
        if cell < 0xC0:
            draw_poly(slot)
            return 0xFF
        draw_poly(slot)
        draw_poly(slot + 0x20)
        return 1 if slot == 0 else 0xFF

    # Exact visibility traversal ($180B-$18E0)
    r0 = visit(0)
    if r0 == 0:
        for s in (0x01, 0x03, 0x06, 0x0A, 0x0F, 0x15):
            if visit(s) >= 0x80:
                break
        for s in (0x02, 0x05, 0x09, 0x0E, 0x14, 0x1B):
            if visit(s) >= 0x80:
                break
    elif r0 >= 0x80:
        if target is None and scale > 1:
            return pygame.transform.scale(surf, (176 * scale, 176 * scale))
        return surf

    if visit(0x04) == 0:
        for s in (0x07, 0x0B, 0x10, 0x16):
            if visit(s) >= 0x80:
                break
        for s in (0x08, 0x0D, 0x13, 0x1A):
            if visit(s) >= 0x80:
                break
        if visit(0x0C) == 0:
            for s in (0x11, 0x17, 0x1C):
                if visit(s) >= 0x80:
                    break
            for s in (0x12, 0x19, 0x1F):
                if visit(s) >= 0x80:
                    break
            if visit(0x18) < 0x80:
                visit(0x1D)
                visit(0x1E)

    if target is None and scale > 1:
        return pygame.transform.scale(surf, (176 * scale, 176 * scale))
    return surf
