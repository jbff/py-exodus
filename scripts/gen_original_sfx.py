#!/usr/bin/env python3
"""Regenerate Ultima III's original sound effects as WAV files.

Every sound effect in Ultima III (Apple II, and the C64 port, which
emulates the Apple's speaker on the SID) is a 1-bit speaker: the program
flips the speaker cone between two positions, and the pitch, timbre and
length of a sound are nothing but the time between flips, set by delay
loops counted in CPU cycles. This script re-implements each sound's
algorithm (its click counts, delay loops, sweeps and noise) in Python,
computes the time of every flip in cycles of the C64's NTSC clock
(1,022,727 Hz) and renders the resulting square wave at 44.1 kHz, 16-bit
mono, through C64-style output filtering (an AC-coupling high-pass near
28 Hz and a low-pass near 14 kHz).

The algorithms and their cycle counts are read off the game's machine code
(the sound dispatcher's routines $FF..$F6, the parameterised warble $FD,
the spell sparkle, the whirlpool siren and the title's static and
dissolve). Nothing of the original is loaded or emulated here: the delay
loops are written out as cycle sums. Noise comes from a seeded PRNG
(the original reads the video raster), so the exact noise differs but
every run of this script writes the same files.

The sound designs are Origin Systems'; this code is py-exodus's (MIT).

Usage:
    python scripts/gen_original_sfx.py            # write assets/sound/u3_*.wav
    python scripts/gen_original_sfx.py --out DIR  # write elsewhere
    python scripts/gen_original_sfx.py --list     # names, flips and lengths
"""
from __future__ import annotations

import argparse
import io
import random
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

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

SPELL_LETTERS = "ABCDEFGHIJKLMNOP"


# --- the speaker and its cycle clock ----------------------------------------------


CYCLES_PER_LINE = 65  # NTSC VIC-II
LINES = 263


@dataclass
class Speaker:
    """A cycle clock and the cycles at which the cone flips.

    Noise follows the original's source: the video raster line, which
    advances every 65 cycles, read after a delay that itself depends on the
    last value read. Only where the raster stands when a sound starts is
    random (seeded), so every run renders the same file."""

    rng: random.Random
    t: int = 0
    flips: list[int] = field(default_factory=list)
    phase: int = 0
    carry: int = 1
    prng: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.phase = self.rng.randrange(LINES * CYCLES_PER_LINE)
        self.prng = [self.rng.randrange(256) for _ in range(16)]

    def wait(self, cycles: int) -> None:
        self.t += cycles

    def toggle(self) -> None:
        """JSR to the toggle routine: JSR 6, JMP 3, PHA 3, LDA abs 4, EOR 2,
        STA abs 4, then STA $D418 (4), whose write lands on its 4th cycle;
        PLA 4 and RTS 6 follow. 36 cycles; the flip is at cycle 26."""
        self.flips.append(self.t + 25)
        self.t += 36

    def raster(self, at: int) -> int:
        """$D012: the low 8 bits of the raster line at cycle ``at``."""
        return ((at + self.phase) // CYCLES_PER_LINE) % LINES & 0xFF

    def noise(self) -> int:
        """$4E95: LDA $D012; ADC $D41B; RTS (20 cycles with the JSR).
        Oscillator 3 is held as a pulse of width 0, so it reads $FF and the
        ADC subtracts 1 unless the carry was set."""
        r = self.raster(self.t + 9)
        total = r + 0xFF + self.carry
        self.carry = 1 if total > 0xFF else 0
        self.t += 20
        return total & 0xFF

    def game_prng(self) -> int:
        """$91FE, the game's 16-byte additive generator: each byte from the
        15th down adds the last byte; then the whole is counted up by one.
        256 cycles with the JSR."""
        s = self.prng
        acc = s[15]
        c = 0
        for x in range(14, -1, -1):
            total = acc + s[x] + c
            c = 1 if total > 0xFF else 0
            acc = s[x] = total & 0xFF
        extra = 0
        for x in range(15, -1, -1):
            s[x] = (s[x] + 1) & 0xFF
            if s[x]:
                break
            extra += 2 + 3 + 7
        self.t += 256 + extra
        return s[0]


def dex_loop(n: int) -> int:
    """``DEX; BNE *-1`` from X=n (0 runs 256 times): 5 cycles a pass, the
    last branch not taken."""
    n = n or 256
    return 5 * n - 1


def delay_b812(a: int) -> int:
    """The BIOS delay ($B812 -> $B97A) for A=a, with its JSR/JMP: SEC, then
    for each value a..1: PHA, an inner SBC #1/BNE loop of that many passes,
    PLA, SBC #1, BNE."""
    cycles = 6 + 3 + 2  # JSR, JMP, SEC
    for v in range(a, 0, -1):
        cycles += 3 + (5 * v - 1) + 4 + 2 + 3
    return cycles - 1 + 6  # last BNE not taken; RTS


def invert_screen() -> int:
    """The screen-inverting pass ($5843, and the shrine's twin) that frames a
    spell's warble: 176 rows of 22 bytes, ~0.1 s of silence."""
    row = 4 + 3 + 4 + 3 + 2 + (22 * 26 - 1) + 2 + 2 + 3
    return 6 + 2 + 176 * row - 1 + 6


DISPATCH = 6 + 3 + 3 + 3 + 3 + 3  # JSR $470E, JMP, STA, LDA flag, BEQ, LDA id


# --- the routines -------------------------------------------------------------------


def sfx_error(sp: Speaker) -> None:
    """$FF: 16 flips, each after BIOS delay $30. The low error buzz."""
    sp.wait(DISPATCH + 2)
    for _ in range(16):
        sp.wait(2 + delay_b812(0x30))
        sp.toggle()
        sp.wait(2 + 3)


def sfx_what(sp: Speaker) -> None:
    """$FE: 48 flips, each after BIOS delay $18. The higher "WHAT?" beep."""
    sp.wait(DISPATCH + 2)
    for _ in range(48):
        sp.wait(2 + delay_b812(0x18))
        sp.toggle()
        sp.wait(2 + 3)


def sfx_warble(sp: Speaker, pitch: int, reps: int) -> None:
    """$FD(X=pitch, Y=reps): a pulse wave whose period stays near pitch+1
    loop passes while its duty sweeps: the high half (d1) shrinks from
    pitch as the low half (d2) grows from 1 to 26, each step repeated
    ``reps`` times, then back (d2 27 -> 1). 106 * reps flips."""
    sp.wait(DISPATCH + 4 + 4 + 4 + 4 + 2 + 4)
    d1, d2 = pitch, 1

    def step(d1: int, d2: int) -> None:
        sp.wait(4 + 3)  # LDA $4E0C, STA $73
        for _ in range(reps):
            sp.wait(4 + dex_loop(d1))
            sp.toggle()
            sp.wait(4 + dex_loop(d2))
            sp.toggle()
            sp.wait(5 + 3)  # DEC $73, BNE
        sp.wait(-1)  # the last BNE falls through

    while True:  # $4DBA: d1 down, d2 up to $1B
        step(d1, d2)
        d1 = (d1 - 1) & 0xFF
        d2 += 1
        if d2 == 0x1B:
            sp.wait(6 + 6 + 4 + 2 + 2)
            break
        sp.wait(6 + 6 + 4 + 2 + 3)
    while True:  # $4DE2: d2 down to 0, d1 up
        step(d1, d2)
        d2 -= 1
        d1 = (d1 + 1) & 0xFF
        if d2 == 0:
            sp.wait(6 + 6 + 4 + 2 + 2)
            break
        sp.wait(6 + 6 + 4 + 2 + 4)  # BNE $4DE2 back across a page
    sp.wait(6)


def sfx_forcefield(sp: Speaker) -> None:
    """$FC (X=$10): 128 flips, each after (noise & 15) + 16 (+carry) passes
    of a 19-cycle PHA/PLA loop. The force field's electric buzz."""
    sp.wait(DISPATCH + 3 + 2 + 3)
    for _ in range(128):
        r = sp.noise()
        n = (r & 0x0F) + 0x10 + sp.carry  # ADC $73 takes the noise's carry
        sp.carry = 0
        sp.wait(2 + 3 + 2 + (19 * n - 1))
        sp.toggle()
        sp.wait(5 + 3)


def sfx_cannon(sp: Speaker) -> None:
    """$FB: 251 flips; an INX loop from the countdown to 256, so the gaps
    widen (256, then 6, 7 ... 255 passes): a falling sweep. Cannons and
    ranged attacks."""
    sp.wait(DISPATCH + 2 + 3)
    count = 0xFB
    x = 0
    while True:
        sp.wait(5 * (256 - x) - 1)
        sp.toggle()
        count -= 1
        sp.wait(5 + 3)
        x = count
        sp.wait(2)
        if count == 0:
            break
        sp.wait(1)


def sfx_fail(sp: Speaker) -> None:
    """$FA: 160 flips with gaps of 160 down to 1 passes: a rising chirp.
    A failed spell, a theft, poison, gremlins, an evaded trap."""
    sp.wait(DISPATCH + 2 + 2 + 2)
    for y in range(0xA0, 0, -1):
        sp.wait(dex_loop(y))
        sp.toggle()
        sp.wait(2 + 2 + 2 + 3)


def sfx_swoosh(sp: Speaker) -> None:
    """$F8: 161 flips with gaps of (noise | n) passes, n falling $E0..$40:
    a noisy descending swoosh. A monster's blow, a step onto lava."""
    sp.wait(DISPATCH + 2 + 3 + 2 + 3)
    for n in range(0xE0, 0x3F, -1):
        r = sp.noise()
        sp.wait(3 + 2 + dex_loop(r | n))
        sp.toggle()
        sp.wait(5 + 3 + 3 + 3)
        sp.carry = 1  # CMP $15 while n >= $40


def _noise_burst(sp: Speaker, count: int) -> None:
    sp.wait(DISPATCH + 2 + 3 + 2 + 3 + 3)
    for _ in range(count):
        r = sp.noise()
        sp.wait(3 + 2 + dex_loop(r))
        sp.toggle()
        sp.wait(5 + 3)


def sfx_hit(sp: Speaker) -> None:
    """$F7: 255 flips at random gaps (0-255 passes): the white-noise hit."""
    _noise_burst(sp, 255)


def sfx_step(sp: Speaker) -> None:
    """$F6: 8 flips at random gaps: one footstep tick."""
    _noise_burst(sp, 8)


def step_gap(sp: Speaker) -> None:
    """The pause between footstep ticks: LDX #$FF / LDY #$20 and a nested
    DEX/DEY loop (32 passes of 256, the first of 255): ~40 ms."""
    sp.wait(2 + 2)
    for i in range(32):
        sp.wait(dex_loop(0xFF if i == 0 else 0) + 2 + 3)
    sp.wait(-1 + 2)


def sfx_walk(sp: Speaker) -> None:
    """A step on foot (and a combat move): two ticks."""
    sfx_step(sp)
    step_gap(sp)
    sfx_step(sp)


def sfx_ride(sp: Speaker) -> None:
    """A step on horseback: three ticks."""
    sfx_walk(sp)
    sp.wait(3 + 2 + 2)
    step_gap(sp)
    sfx_step(sp)


def sfx_sparkle(sp: Speaker, spell: int) -> None:
    """The spell sparkle ($5822): (spell & 15) * 2 + 8 bursts of 40 flips,
    each burst at one random gap (0-255 passes)."""
    sp.wait(6 + 3 + 2 + 3 + 2 + 2 + 2 + 3)
    for _ in range((spell & 0x0F) * 2 + 8):
        r = sp.game_prng()
        sp.wait(2)
        for _ in range(0x28):
            sp.wait(2 + dex_loop(r))
            sp.toggle()
            sp.wait(2 + 3)
        sp.wait(5 + 3)
    sp.wait(6)


def sfx_spell(sp: Speaker, spell: int) -> None:
    """A spell cast ($5806): the sparkle, the screen inverted, the warble
    $FD($60 + 8 * (spell & 15), $30), the screen restored. Spell letters A-P
    are 0-15 in both books."""
    sfx_sparkle(sp, spell)
    sp.wait(invert_screen())
    sp.wait(2 + 2 + 2 + 2 + 2 + 2 + 2 + 2 + 2 + 2)
    sfx_warble(sp, 0x60 + 8 * (spell & 0x0F), 0x30)
    sp.wait(invert_screen())


def sfx_siren(sp: Speaker) -> None:
    """The whirlpool siren ($75E0): 128 steps of 20 flips, the gap a
    12-cycle PHA/PLA loop of n passes, n rising $40..$BF: a long falling
    tone. A whirlpool swallows the ship, or a ship."""
    sp.wait(6 + 3 + 2 + 2 + 3)
    for n in range(0x40, 0xC0):
        sp.wait(2)
        for _ in range(0x14):
            sp.wait(3 + 12 * n - 1)
            sp.toggle()
            sp.wait(2 + 3)
        sp.wait(-1 + 5 + 3 + 2 + 3)
    sp.wait(6)


def raster_mod_ff(sp: Speaker) -> int:
    """The title's $85B9 with A=$FF: the raster line, less 255 while it is
    at least 255. LDA #$FF and the JSR included."""
    sp.wait(2 + 6 + 4 + 2 + 2)
    r = sp.raster(sp.t + 3)
    sp.wait(4)
    while True:
        sp.wait(4)
        if r < 0xFF:
            sp.wait(3)
            break
        sp.wait(2 + 2 + 4 + 3)
        r -= 0xFF
    sp.wait(6)
    return r


def sfx_intro_static(sp: Speaker) -> None:
    """The title's static ($8575): 1280 flips at random gaps of 0-254
    passes (the raster line mod 255)."""
    sp.wait(6 + 2 + 4 + 2 + 4)
    for _ in range(5 * 256):
        r = raster_mod_ff(sp)
        sp.wait(2 + dex_loop(r))
        sp.toggle()
        sp.wait(6 + 3)


def sfx_intro_dissolve(sp: Speaker) -> None:
    """The title's dissolve ($844A): one flip for each picture byte that
    lands this pass. Each byte costs about 75 cycles to skip or 115 to
    land, so one ~80 ms pass of the reveal is a crackle of a few hundred
    clicks."""
    n_bytes = 750
    land = 0.45  # the share of bytes that hold ink and land this pass
    for _ in range(n_bytes):
        if sp.rng.random() < land:
            sp.wait(79)
            sp.toggle()
        else:
            sp.wait(75)


def sfx_intro_sweep(sp: Speaker, start: int = 0x40) -> None:
    """$8596, defined in the title code but never called: (255 - p) / 4
    flips with gaps of (noise & 7) + p passes."""
    for _ in range((0xFF - start) >> 2):
        r = raster_mod_ff(sp)
        sp.wait(2 + 2 + 2 + 4 + dex_loop(((r & 7) + start) & 0xFF))
        sp.toggle()
        sp.wait(9)


# --- the catalogue -----------------------------------------------------------------


def _seq(*parts: Callable[[Speaker], None]) -> Callable[[Speaker], None]:
    def run(sp: Speaker) -> None:
        for part in parts:
            part(sp)
    return run


def _gap(cycles: int) -> Callable[[Speaker], None]:
    return lambda sp: sp.wait(cycles)


def _warble(pitch: int, reps: int) -> Callable[[Speaker], None]:
    return lambda sp: sfx_warble(sp, pitch, reps)


def _jsr_warble(pitch: int, reps: int) -> Callable[[Speaker], None]:
    """A helper that loads A/X/Y and tail-jumps to the dispatcher."""
    return _seq(_gap(6 + 2 + 2 + 2), _warble(pitch, reps))


@dataclass(frozen=True)
class Sound:
    name: str
    what: str
    render: Callable[[Speaker], None]
    #: Written to assets/sound (False: defined in the original but never
    #: played by it).
    shipped: bool = True


def catalogue() -> list[Sound]:
    sounds = [
        Sound("u3_error", "$FF buzz: an invalid move or command, not here, not enough", sfx_error),
        Sound("u3_what", "$FE beep: WHAT? (an unknown command)", sfx_what),
        Sound("u3_forcefield", "$FC: walking into a force field", sfx_forcefield),
        Sound("u3_cannon", "$FB: a cannon, a monster's ranged or breath attack", sfx_cannon),
        Sound("u3_fail", "$FA: a spell FAILED, theft, poison, gremlins, trap evaded", sfx_fail),
        Sound("u3_swoosh", "$F8: a monster's blow, a step onto lava", sfx_swoosh),
        Sound("u3_hit", "$F7: a hit, a trap, starving, damage", sfx_hit),
        Sound("u3_step", "$F6: one tick (the dungeon trap)", sfx_step),
        Sound("u3_walk", "2 x $F6: a step on foot, a combat move", sfx_walk),
        Sound("u3_ride", "3 x $F6: a step on horseback", sfx_ride),
    ]
    for slot in range(4):
        sounds.append(Sound(f"u3_attack{slot + 1}", f"$FD(${0xE0 + 8 * slot:02X},$06): party slot {slot + 1} attacks",
                            _warble(0xE0 + 8 * slot, 6)))
    for i, letter in enumerate(SPELL_LETTERS):
        sounds.append(Sound(f"u3_spell_{letter.lower()}",
                            f"sparkle x{i * 2 + 8} + $FD(${0x60 + 8 * i:02X},$30): spell {letter}",
                            (lambda n: lambda sp: sfx_spell(sp, n))(i)))
    sounds += [
        Sound("u3_shrine", "$FD($D8,$30): a shrine's SHAZAM!", _warble(0xD8, 0x30)),
        Sound("u3_combat_start", "$FD($F0,$10) x2, $FD($F0,$04), $FD($F0,$10): a fight opens",
              _seq(_jsr_warble(0xF0, 0x10), _jsr_warble(0xF0, 0x10), _warble(0xF0, 0x04),
                   _jsr_warble(0xF0, 0x10))),
        Sound("u3_victory", "$FD($80,$10) x3, $FD($60,$40): VICTORY!",
              _seq(_warble(0x80, 0x10), _jsr_warble(0x80, 0x10), _jsr_warble(0x80, 0x10),
                   _warble(0x60, 0x40))),
        Sound("u3_level_up", "$FD($80,$40): Lord British: THOU ART GREATER", _warble(0x80, 0x40)),
        Sound("u3_evocare", "$FD($C0,$40): Yell EVOCARE past the serpent", _warble(0xC0, 0x40)),
        Sound("u3_moongate", "$FD($C0,$20), the screen flashes, $FD($C0,$20) ($778F): a moongate; a whirlpool's far shore ($7782)",
              _seq(_warble(0xC0, 0x20), _gap(2 * invert_screen() + 40), _warble(0xC0, 0x20))),
        Sound("u3_monster_spell", "$FD($40,$40): a monster casts", _warble(0x40, 0x40)),
        Sound("u3_heal", "$FD($C0,$80): a temple heals, cures or raises", _warble(0xC0, 0x80)),
        Sound("u3_siren", "$75E0: a whirlpool takes the ship, A SHIP WAS DESTROYED", sfx_siren),
        Sound("u3_intro_static", "EXOD $8575: the title's static", sfx_intro_static),
        Sound("u3_intro_dissolve", "EXOD $84D5: one pass of the title's dissolve", sfx_intro_dissolve),
        Sound("u3_intro_sweep", "EXOD $8596: a noisy sweep, never called", sfx_intro_sweep, shipped=False),
        Sound("u3_warble_f9", "$F9 = $FD($E0,$06), never called", _warble(0xE0, 6), shipped=False),
    ]
    return sounds


def seed_for(name: str) -> int:
    """A fixed seed per sound (stable across Python runs, unlike hash())."""
    h = 2166136261
    for ch in name.encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h


def flips_for(sound: Sound) -> tuple[list[int], int]:
    """The flip cycles of ``sound`` and its length in cycles."""
    sp = Speaker(random.Random(seed_for(sound.name)))
    sound.render(sp)
    return sp.flips, sp.t


# --- rendering ---------------------------------------------------------------------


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


def render(flips: list[int], length: int) -> np.ndarray:
    """The cone's two positions (0 and 1, starting at rest) area-averaged
    into 44.1 kHz samples, then AC-coupled and low-passed. int16."""
    end = length + int(TAIL_S * CLOCK_HZ)
    n = int(np.ceil(end * SAMPLE_RATE / CLOCK_HZ)) + 1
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


def build(sound: Sound) -> bytes:
    flips, length = flips_for(sound)
    return wav_bytes(render(flips, length))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "assets" / "sound")
    ap.add_argument("--list", action="store_true", help="list the sounds, write nothing")
    ap.add_argument("--all", action="store_true", help="also write the sounds the original never plays")
    args = ap.parse_args(argv)
    for sound in catalogue():
        flips, length = flips_for(sound)
        line = f"{sound.name:<20} {len(flips):5d} flips {length / CLOCK_HZ * 1000:8.1f} ms  {sound.what}"
        if args.list:
            print(line)
            continue
        if not sound.shipped and not args.all:
            continue
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{sound.name}.wav").write_bytes(wav_bytes(render(flips, length)))
        print(line)


if __name__ == "__main__":
    main()
