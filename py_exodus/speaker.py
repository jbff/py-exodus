"""Ultima III's 1-bit speaker, rendered: the moments the cone flips, in
cycles of the C64's NTSC clock, become 44.1 kHz 16-bit samples.

The cone has two positions. Each sample is the share of its time the cone
spent out, so a flip between two samples lands between them; the result is
AC-coupled and low-passed as the C64's output stage does (a high-pass near
28 Hz, a low-pass near 14 kHz). The game renders its sound effects with it
(sound_effects.py), and the title its dissolves (screens/intro.py,
title_dissolve.py).
"""
from __future__ import annotations

import io
import wave

import numpy as np

CLOCK_HZ = 1_022_727.0  # NTSC C64
SAMPLE_RATE = 44_100
HIGH_PASS_HZ = 28.0
LOW_PASS_HZ = 14_000.0
#: Output scale: the cone's full swing maps to this fraction of 16-bit full
#: scale before filtering (a fixed gain, so loudness follows the original's
#: duty and density rather than per-file normalisation).
GAIN = 0.75
#: Silence kept after the last flip, for the AC-coupled tail.
TAIL_S = 0.02


def _biquad(x: np.ndarray, b: tuple[float, float, float], a: tuple[float, float]) -> np.ndarray:
    y = np.empty_like(x)
    b0, b1, b2 = b
    a1, a2 = a
    x1 = x2 = y1 = y2 = 0.0
    for i, xi in enumerate(x.tolist()):
        yi = b0 * xi + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, xi, y1, yi
        y[i] = yi
    return y


def _butter2(cutoff: float, high: bool) -> tuple[tuple[float, float, float], tuple[float, float]]:
    """A 2nd-order Butterworth section (bilinear transform)."""
    k = np.tan(np.pi * cutoff / SAMPLE_RATE)
    q = 1 / np.sqrt(2)
    norm = 1 / (1 + k / q + k * k)
    if high:
        b = (norm, -2 * norm, norm)
    else:
        b = (k * k * norm, 2 * k * k * norm, k * k * norm)
    a = (2 * (k * k - 1) * norm, (1 - k / q + k * k) * norm)
    return b, a


def sample_count(length: int) -> int:
    """The samples a sound of ``length`` cycles comes to, tail included."""
    return int(np.ceil((length + int(TAIL_S * CLOCK_HZ)) * SAMPLE_RATE / CLOCK_HZ)) + 1


def render(flips: list[int], length: int) -> np.ndarray:
    """The cone's two positions (0 and 1, starting at rest) area-averaged
    into 44.1 kHz samples, then AC-coupled and low-passed. int16."""
    n = sample_count(length)
    # The integral of the level over time, sampled at the sample edges.
    edges = np.arange(n + 1) * (CLOCK_HZ / SAMPLE_RATE)
    # The integral is piecewise linear between flips: level 0 until the
    # first flip lifts the cone, 1 until the next, and so on.
    times = np.concatenate(([0.0], np.asarray(flips, dtype=np.float64), [float(edges[-1])]))
    levels = np.arange(len(times) - 1) % 2
    acc = np.concatenate(([0.0], np.cumsum(levels * np.diff(times))))
    area = np.interp(edges, times, acc)
    level = np.diff(area) / (CLOCK_HZ / SAMPLE_RATE)
    hp = _butter2(HIGH_PASS_HZ, True)
    lp = _butter2(LOW_PASS_HZ, False)
    out = _biquad(_biquad(level, *hp), *lp) * GAIN
    return np.clip(np.round(out * 32767), -32768, 32767).astype(np.int16)


def wav_bytes(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(samples.astype("<i2").tobytes())
    return buf.getvalue()
