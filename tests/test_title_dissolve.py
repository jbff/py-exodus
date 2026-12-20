"""The title's dissolve, as the C64 ran it (EXOD $844A): one click for every
8-pixel strip drawn, so the picture and its sound come from the same dice."""
from __future__ import annotations

import numpy as np
import pytest

from py_exodus import title_dissolve as td
from py_exodus.speaker import CLOCK_HZ


def lit(rows: int, cols: int, fill: float = 0.5, seed: int = 1) -> np.ndarray:
    return np.random.default_rng(seed).random((rows, cols)) < fill


def test_strips_are_8_pixels_wide_and_lit_by_any_pixel():
    px = np.zeros((2, 20), dtype=bool)  # 2 rows, 20 pixels: 3 strips a row
    px[0, 9] = True
    px[1, 19] = True
    s = td.strips(px)
    assert s.shape == (2, 3)
    assert s.tolist() == [[False, True, False], [False, False, True]]


@pytest.mark.parametrize("step, passes", [(8, 32), (4, 64)])
def test_the_passes_then_two_solid_ones(step, passes):
    m = lit(10, 12)
    d = td.plan(m, step, np.random.default_rng(0))
    assert len(d.passes) == passes + 2 == len(d.seconds)
    assert all((p == m).all() for p in d.passes[-2:])  # the solid passes draw it all
    assert all(not (p & ~m).any() for p in d.passes)  # nothing unlit is ever drawn


def test_one_click_per_strip_drawn_in_a_dissolving_pass():
    m = lit(10, 12)
    d = td.plan(m, 8, np.random.default_rng(0))
    assert len(d.flips) == sum(int(p.sum()) for p in d.passes[:-2])
    assert d.flips == sorted(d.flips)


def test_each_pass_draws_more_as_its_threshold_rises():
    m = np.ones((40, 30), dtype=bool)
    d = td.plan(m, 8, np.random.default_rng(0))
    drawn = [int(p.sum()) for p in d.passes[:-2]]
    assert drawn[0] < drawn[15] < drawn[-1]
    # chance (T + 1) / 256: the first pass about 1 in 256, the last all but
    assert drawn[0] <= 20 and drawn[-1] >= 0.95 * m.size


def test_the_c64s_cycle_costs_space_the_clicks():
    """Each strip costs what the C64 spent on it: 44 cycles blank, 91 lit
    but not drawn, 120 drawn (122 when the roll equals the threshold), and
    each row its header and trailer; the click falls at the same point of
    every strip drawn."""
    m = np.array([[True, False, True, True, True]])
    rolls = np.array([[0, 0, 200, 8, 3]])  # threshold 8: draw, blank, skip, draw (equal), draw
    drawn, flips, cycles = td.run_pass(m, rolls, 8, 1000)
    assert drawn.tolist() == [[True, False, False, True, True]]
    first = 1000 + td.ROW_HEAD + td.CLICK_AT
    assert flips == [first, first + td.DRAWN + td.BLANK + td.SKIPPED,
                     first + td.DRAWN + td.BLANK + td.SKIPPED + td.DRAWN_EQUAL]
    assert cycles == td.ROW_HEAD + td.DRAWN + td.BLANK + td.SKIPPED + td.DRAWN_EQUAL + td.DRAWN + td.ROW_TAIL


def test_the_sound_lasts_as_long_as_the_picture():
    m = lit(20, 30)
    d = td.plan(m, 8, np.random.default_rng(0))
    assert sum(d.seconds) == pytest.approx(d.length / CLOCK_HZ)
    assert d.flips[-1] < d.length


def test_every_showing_rolls_fresh_dice():
    m = lit(20, 30)
    a = td.plan(m, 8, np.random.default_rng(1))
    b = td.plan(m, 8, np.random.default_rng(2))
    assert a.flips != b.flips


def test_the_logos_take_about_as_long_as_the_c64s():
    """py-exodus's own title art, through the C64's routine: about as long
    as the C64's dissolves of its own art (6.6 s and 5.6 s)."""
    import pygame

    from py_exodus.screens import intro

    for art, step, c64 in ((intro.TITLE_ART, 8, 6.6), (intro.ULTIMA_ART, 4, 5.6)):
        img = pygame.image.load(f"assets/graphics/{art}")
        d = td.plan(td.strips(td.lit_pixels(img)), step, np.random.default_rng(0))
        assert c64 * 0.5 < sum(d.seconds) < c64 * 1.5, art
