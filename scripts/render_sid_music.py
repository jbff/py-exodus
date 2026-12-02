#!/usr/bin/env python3
"""Render Ultima III's original C64 music as loop-exact OGG files.

The C64 *Ultima III: Exodus* (1983) plays its music, composed by Kenneth W.
Arnold, on the SID chip: a small driver (the ``MUSI`` overlay, $9A00) steps
a byte-code score once per 60 Hz interrupt. Zero page $58 holds the song
playing and $59 the song to play when it ends; each voice's score ends in
an end-of-voice command ($82), and when every voice has ended the driver
loads song $59 and starts it from its first note ($9CAC). There is no jump
command, so a song the game keeps ($58 = $59) loops by restarting, and a
song it plays once ($58 only, as for Lord British) is followed by $59.

This script takes a PSID file of that driver, made from your own copy of
the game (it is never shipped), and, for each of the original's songs:

1. Finds the song's exact length N, in driver ticks: a small 6502 emulator
   runs the driver's init and play routines and records the tick on which
   the song ends and restarts ($9CAC). As a check it hashes the driver's
   whole state (zero page, the driver and its scores, the SID registers)
   every tick: the state recurs with period N, from a tick no later than
   the first restart, so from the second pass on the music is exactly
   periodic. (The first pass differs only in the SID's power-on state: no
   song has an intro that does not repeat.)
2. Measures the renderer's tick: sidplayfp runs a calibration tune whose
   play routine starts a tone every 60 ticks, and a straight line
   through the onsets gives the sample of every tick (sidplayfp's NTSC
   interrupt comes every ~735.32 samples at 44.1 kHz, not the nominal
   734.98, so a cut by nominal time would drift by up to 0.06 s over the
   overworld song; its output wanders off the line by up to ~3 ms, which
   the seam's crossfade covers).
3. Renders the song with sidplayfp (reSIDfp, MOS 6581, NTSC) with $59 set
   to the song itself, as the game plays it, and cuts the second pass,
   ticks [N, 2N): exactly one loop, with the release of the last notes of
   the pass before carried into its start; its last 20 ms crossfade into
   the 20 ms before its start, so the file loops seamlessly.
   Lord British's song ($08), which the original only ever plays once, is
   rendered with $59 = 0 and cut from its first note to its natural end.
4. Normalises loudness to the MIDI soundtrack (``assets/sound``): every
   song gets the same gain, set so the median song's loudness (EBU R128)
   matches the median MIDI track's, with the loudest peak kept below
   -1 dBFS.
5. Encodes mono OGG Vorbis to ``assets/music/sid/song_XX.ogg`` (XX = the
   game's song number in hex, the number LairWare's port also uses), and
   writes ``loops.json`` with each song's length in ticks and samples.

Song $0F, which the C64's title screen selects, is not rendered: it is
ten seconds of rest (no voice is ever gated on), the title's marker for
"the last song has ended, start the next".

The tick is the C64 KERNAL's NTSC interrupt (CIA 1 timer A, 60 Hz), which
the game's music interrupt ($0314) runs on: the PSID asks for the CIA
timer.

The music is Origin Systems' / Kenneth W. Arnold's; this script is
py-exodus's own code (MIT).

Making the .sid: on the C64 disk, the music is the ``MUSI`` file, stored
compressed. Unpack it (run the game in an emulator and save memory
$9A00-$AFFF once the music has loaded, or decompress the file) and wrap
that image in a PSID v2 file whose data covers $9A00 (load address $9A00
or below; any init and play addresses: only the bytes from $9A00 on are
read, and the script checks that they begin with the driver's
``LDA $0314; STA $032E``). SID ripping tools that write PSID files do
this. The script brings its own init and play routines.

Usage:
    python scripts/render_sid_music.py path/to/your_musi.sid
    U3_MUSI_SID=path/to/your_musi.sid python scripts/render_sid_music.py
    python scripts/render_sid_music.py --out DIR --quality 3
    python scripts/render_sid_music.py --lengths-only   # emulate, no render

Needs sidplayfp (2.x) and ffmpeg (with libvorbis) on the PATH, and numpy
and soundfile.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
#: The environment variable that may name the .sid instead of the argument.
SID_ENV = "U3_MUSI_SID"
DEFAULT_OUT = ROOT / "assets" / "music" / "sid"
MIDI_DIR = ROOT / "assets" / "sound"

#: The original's songs ($58 values) and what the game plays each for.
SONGS: dict[int, str] = {
    0x01: "Sosaria (the overworld)",
    0x02: "towns",
    0x03: "castles",
    0x04: "dungeons",
    0x05: "combat",
    0x06: "shops",
    0x07: "Castle of Death (Exodus's castle)",
    0x08: "Lord British",
    0x0A: "shrines, the Time Lord, fountains, the rod, a peer at a gem, the end",
    0x0B: "Ambrosia",
}
#: Songs the original only ever plays once: cut to their natural end.
ONE_SHOT = frozenset({0x08})

SAMPLE_RATE = 44_100
#: Nominal NTSC tick (for estimates only; cuts use the measured tick).
NOMINAL_TICK_SECONDS = 17045 / 1_022_727.14

DRIVER_BASE = 0x9A00
DRIVER_SIGNATURE = bytes.fromhex("ad14038d2e03")  # $9A00: LDA $0314; STA $032E
DRIVER_RESET = 0x9A18  # SID set-up and song table
DRIVER_PLAY = 0x9AAF  # one tick (past the keyboard-mute check)
DRIVER_SONG_END = 0x9CAC  # every voice has ended: load song $59
WRAPPER_BASE = 0x99E0

#: Loudness: keep the loudest sample of any song below this (dBFS).
PEAK_CEILING_DB = -1.0
#: Release kept after a one-shot song's last tick, at most (seconds).
ONE_SHOT_TAIL = 3.0
#: Calibration: the tone starts and stops every this many ticks, for
#: this many seconds.
CAL_EVERY = 30
CAL_SECONDS = 300
#: The most a calibration onset may stray from the fitted line (seconds).
MAX_WANDER = 0.005
#: The loop's seam: its last samples fade into the samples just before
#: its first, so the end runs on into the start (seconds).
SEAM = 0.020


# --- a 6502 -----------------------------------------------------------------


class CPU6502:
    """The documented NMOS 6502 instruction set over a flat 64K of RAM
    (no I/O: writes to the SID land in RAM, which is all the driver needs).
    Decimal mode is not implemented (the driver clears it)."""

    def __init__(self, mem: bytearray) -> None:
        self.m = mem
        self.a = self.x = self.y = 0
        self.sp = 0xFD
        self.pc = 0
        self.c = self.z = self.i = self.d = self.v = self.n = 0
        self._build()

    # flags
    def _p(self) -> int:
        return (self.c | self.z << 1 | self.i << 2 | self.d << 3 | 0x30
                | self.v << 6 | self.n << 7)

    def _setp(self, p: int) -> None:
        self.c, self.z, self.i = p & 1, p >> 1 & 1, p >> 2 & 1
        self.d, self.v, self.n = p >> 3 & 1, p >> 6 & 1, p >> 7 & 1

    def _nz(self, v: int) -> int:
        v &= 0xFF
        self.z = int(v == 0)
        self.n = v >> 7
        return v

    def _push(self, v: int) -> None:
        self.m[0x100 | self.sp] = v & 0xFF
        self.sp = (self.sp - 1) & 0xFF

    def _pull(self) -> int:
        self.sp = (self.sp + 1) & 0xFF
        return self.m[0x100 | self.sp]

    def _w(self, a: int) -> int:
        return self.m[a & 0xFFFF] | self.m[(a + 1) & 0xFFFF] << 8

    # addressing: each returns an effective address (None: accumulator/implied)
    def _imm(self):
        a = self.pc
        self.pc = (self.pc + 1) & 0xFFFF
        return a

    def _zp(self):
        a = self.m[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return a

    def _zpx(self):
        return (self._zp() + self.x) & 0xFF

    def _zpy(self):
        return (self._zp() + self.y) & 0xFF

    def _abs(self):
        a = self._w(self.pc)
        self.pc = (self.pc + 2) & 0xFFFF
        return a

    def _absx(self):
        return (self._abs() + self.x) & 0xFFFF

    def _absy(self):
        return (self._abs() + self.y) & 0xFFFF

    def _indx(self):
        z = (self._zp() + self.x) & 0xFF
        return self.m[z] | self.m[(z + 1) & 0xFF] << 8

    def _indy(self):
        z = self._zp()
        return ((self.m[z] | self.m[(z + 1) & 0xFF] << 8) + self.y) & 0xFFFF

    # operations
    def _adc(self, v: int) -> None:
        if self.d:
            raise NotImplementedError("decimal mode")
        r = self.a + v + self.c
        self.v = int(((self.a ^ r) & (v ^ r) & 0x80) != 0)
        self.c = int(r > 0xFF)
        self.a = self._nz(r)

    def _cmp(self, reg: int, v: int) -> None:
        r = reg - v
        self.c = int(r >= 0)
        self._nz(r)

    def _branch(self, cond: bool) -> None:
        off = self.m[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        if cond:
            self.pc = (self.pc + (off - 256 if off & 0x80 else off)) & 0xFFFF

    def _build(self) -> None:
        m = self.m
        modes = {
            "imm": self._imm, "zp": self._zp, "zpx": self._zpx, "zpy": self._zpy,
            "abs": self._abs, "absx": self._absx, "absy": self._absy,
            "indx": self._indx, "indy": self._indy,
        }
        ops: dict[int, object] = {}

        def load(reg):
            def f(mode):
                def op():
                    setattr(self, reg, self._nz(m[mode()]))
                return op
            return f

        def store(reg):
            def f(mode):
                def op():
                    m[mode()] = getattr(self, reg)
                return op
            return f

        def alu(kind):
            def f(mode):
                def op():
                    v = m[mode()]
                    if kind == "ora":
                        self.a = self._nz(self.a | v)
                    elif kind == "and":
                        self.a = self._nz(self.a & v)
                    elif kind == "eor":
                        self.a = self._nz(self.a ^ v)
                    elif kind == "adc":
                        self._adc(v)
                    elif kind == "sbc":
                        self._adc(v ^ 0xFF)
                    elif kind == "cmp":
                        self._cmp(self.a, v)
                    elif kind == "cpx":
                        self._cmp(self.x, v)
                    elif kind == "cpy":
                        self._cmp(self.y, v)
                    elif kind == "bit":
                        self.z = int((self.a & v) == 0)
                        self.n, self.v = v >> 7, v >> 6 & 1
                return op
            return f

        def rmw(kind):
            def calc(v):
                if kind == "asl":
                    self.c = v >> 7
                    return self._nz(v << 1)
                if kind == "lsr":
                    self.c = v & 1
                    return self._nz(v >> 1)
                if kind == "rol":
                    c, self.c = self.c, v >> 7
                    return self._nz(v << 1 | c)
                if kind == "ror":
                    c, self.c = self.c, v & 1
                    return self._nz(v >> 1 | c << 7)
                if kind == "inc":
                    return self._nz(v + 1)
                return self._nz(v - 1)  # dec

            def f(mode):
                if mode is None:
                    def op():
                        self.a = calc(self.a)
                    return op

                def op():
                    a = mode()
                    m[a] = calc(m[a])
                return op
            return f

        table = {
            "lda": (load("a"), {"imm": 0xA9, "zp": 0xA5, "zpx": 0xB5, "abs": 0xAD,
                                "absx": 0xBD, "absy": 0xB9, "indx": 0xA1, "indy": 0xB1}),
            "ldx": (load("x"), {"imm": 0xA2, "zp": 0xA6, "zpy": 0xB6, "abs": 0xAE,
                                "absy": 0xBE}),
            "ldy": (load("y"), {"imm": 0xA0, "zp": 0xA4, "zpx": 0xB4, "abs": 0xAC,
                                "absx": 0xBC}),
            "sta": (store("a"), {"zp": 0x85, "zpx": 0x95, "abs": 0x8D, "absx": 0x9D,
                                 "absy": 0x99, "indx": 0x81, "indy": 0x91}),
            "stx": (store("x"), {"zp": 0x86, "zpy": 0x96, "abs": 0x8E}),
            "sty": (store("y"), {"zp": 0x84, "zpx": 0x94, "abs": 0x8C}),
            "bit": (alu("bit"), {"zp": 0x24, "abs": 0x2C}),
            "cpx": (alu("cpx"), {"imm": 0xE0, "zp": 0xE4, "abs": 0xEC}),
            "cpy": (alu("cpy"), {"imm": 0xC0, "zp": 0xC4, "abs": 0xCC}),
            "inc": (rmw("inc"), {"zp": 0xE6, "zpx": 0xF6, "abs": 0xEE, "absx": 0xFE}),
            "dec": (rmw("dec"), {"zp": 0xC6, "zpx": 0xD6, "abs": 0xCE, "absx": 0xDE}),
        }
        group1 = {"ora": 0x00, "and": 0x20, "eor": 0x40, "adc": 0x60,
                  "cmp": 0xC0, "sbc": 0xE0}
        g1modes = {"indx": 0x01, "zp": 0x05, "imm": 0x09, "abs": 0x0D,
                   "indy": 0x11, "zpx": 0x15, "absy": 0x19, "absx": 0x1D}
        for name, base in group1.items():
            table[name] = (alu(name), {k: base + v for k, v in g1modes.items()})
        group2 = {"asl": 0x00, "rol": 0x20, "lsr": 0x40, "ror": 0x60}
        g2modes = {"zp": 0x06, "abs": 0x0E, "zpx": 0x16, "absx": 0x1E}
        for name, base in group2.items():
            table[name] = (rmw(name), {k: base + v for k, v in g2modes.items()})
            ops[base + 0x0A] = rmw(name)(None)
        for _name, (maker, codes) in table.items():
            for mode, code in codes.items():
                ops[code] = maker(modes[mode])

        def setreg(**kw):
            def op():
                for k, v in kw.items():
                    setattr(self, k, v)
            return op

        ops.update({
            0x18: setreg(c=0), 0x38: setreg(c=1), 0x58: setreg(i=0), 0x78: setreg(i=1),
            0xB8: setreg(v=0), 0xD8: setreg(d=0), 0xF8: setreg(d=1),
            0xEA: lambda: None,
        })

        def tr(src, dst, flags=True):
            def op():
                v = getattr(self, src)
                setattr(self, dst, self._nz(v) if flags else v)
            return op

        ops.update({
            0xAA: tr("a", "x"), 0x8A: tr("x", "a"), 0xA8: tr("a", "y"), 0x98: tr("y", "a"),
            0xBA: tr("sp", "x"), 0x9A: tr("x", "sp", False),
        })

        def incdec(reg, d):
            def op():
                setattr(self, reg, self._nz(getattr(self, reg) + d))
            return op

        ops.update({0xE8: incdec("x", 1), 0xCA: incdec("x", -1),
                    0xC8: incdec("y", 1), 0x88: incdec("y", -1)})

        def pha():
            self._push(self.a)

        def pla():
            self.a = self._nz(self._pull())

        def php():
            self._push(self._p() | 0x10)

        def plp():
            self._setp(self._pull())

        def jmp():
            self.pc = self._w(self.pc)

        def jmpi():
            a = self._w(self.pc)
            self.pc = self.m[a] | self.m[(a & 0xFF00) | ((a + 1) & 0xFF)] << 8

        def jsr():
            t = self._w(self.pc)
            ret = (self.pc + 1) & 0xFFFF
            self._push(ret >> 8)
            self._push(ret)
            self.pc = t

        def rts():
            lo = self._pull()
            self.pc = ((self._pull() << 8 | lo) + 1) & 0xFFFF

        def rti():
            self._setp(self._pull())
            lo = self._pull()
            self.pc = self._pull() << 8 | lo

        ops.update({0x48: pha, 0x68: pla, 0x08: php, 0x28: plp, 0x4C: jmp,
                    0x6C: jmpi, 0x20: jsr, 0x60: rts, 0x40: rti})
        ops.update({
            0x10: lambda: self._branch(not self.n), 0x30: lambda: self._branch(bool(self.n)),
            0x50: lambda: self._branch(not self.v), 0x70: lambda: self._branch(bool(self.v)),
            0x90: lambda: self._branch(not self.c), 0xB0: lambda: self._branch(bool(self.c)),
            0xD0: lambda: self._branch(not self.z), 0xF0: lambda: self._branch(bool(self.z)),
        })
        self.ops = ops

    def call(self, addr: int, a: int = 0, watch: int | None = None,
             limit: int = 2_000_000) -> bool:
        """JSR to ``addr`` and run until it returns. True if the PC reached
        ``watch`` on the way."""
        sentinel = 0xFFF0
        self.a = a
        self._push((sentinel - 1) >> 8)
        self._push(sentinel - 1)
        self.pc = addr
        hit = False
        ops, m = self.ops, self.m
        for _ in range(limit):
            pc = self.pc
            if pc == sentinel:
                return hit
            if pc == watch:
                hit = True
            op = m[pc]
            self.pc = (pc + 1) & 0xFFFF
            fn = ops.get(op)
            if fn is None:
                raise RuntimeError(f"illegal opcode ${op:02X} at ${pc:04X}")
            fn()
        raise RuntimeError(f"routine ${addr:04X} did not return")


# --- PSID -------------------------------------------------------------------


def read_driver(sid_path: Path) -> bytes:
    """The MUSI driver and its scores ($9A00 on) from a PSID file."""
    raw = sid_path.read_bytes()
    if raw[:4] not in (b"PSID", b"RSID"):
        raise SystemExit(f"{sid_path}: not a PSID file")
    data_offset = struct.unpack(">H", raw[6:8])[0]
    load = struct.unpack(">H", raw[8:10])[0]
    body = raw[data_offset:]
    if load == 0:
        load, body = body[0] | body[1] << 8, body[2:]
    if not load <= DRIVER_BASE < load + len(body):
        raise SystemExit(f"{sid_path}: no data at ${DRIVER_BASE:04X}")
    driver = body[DRIVER_BASE - load:]
    if not driver.startswith(DRIVER_SIGNATURE):
        raise SystemExit(f"{sid_path}: not Ultima III's MUSI driver at ${DRIVER_BASE:04X}")
    return bytes(driver)


INIT_ADDR = WRAPPER_BASE
PLAY_ADDR = WRAPPER_BASE + 20


def wrapper(loop: bool = True) -> bytes:
    """Init and play routines at $99E0, for a PSID player and for the
    emulator. init(A = song) disables the BASIC ROM over the scores, sets
    the driver up and selects the song ($58); then, as the game does, the
    song to follow ($59) is the song itself (a song the game keeps) or,
    with ``loop`` False, song 0 (silence: a song played once). play steps
    one tick."""
    init = bytes([
        0x48,              # PHA
        0xA9, 0x36,        # LDA #$36
        0x85, 0x01,        # STA $01: RAM at $A000-$BFFF
        0x20, DRIVER_RESET & 0xFF, DRIVER_RESET >> 8,  # JSR $9A18
        0x68,              # PLA
        0x85, 0x58,        # STA $58: the song
        *((0x85, 0x59, 0xEA, 0xEA) if loop else (0xA9, 0x00, 0x85, 0x59)),
        0xA9, 0xFF,        # LDA #$FF
        0x85, 0x5A,        # STA $5A: load it on the first tick
        0x60,              # RTS
    ])
    play = bytes([
        0xA9, 0x36,        # LDA #$36
        0x85, 0x01,        # STA $01
        0x4C, DRIVER_PLAY & 0xFF, DRIVER_PLAY >> 8,  # JMP $9AAF
    ])
    assert len(init) == PLAY_ADDR - INIT_ADDR
    out = init + play
    return out + bytes(DRIVER_BASE - WRAPPER_BASE - len(out))


def psid(load: int, init: int, play: int, songs: int, payload: bytes,
         title: str = "", author: str = "", released: str = "") -> bytes:
    """A PSID v2: NTSC, MOS 6581, every song on the CIA timer (the
    KERNAL's 60 Hz)."""
    flags = (0b10 << 2) | (0b01 << 4)  # NTSC, 6581

    def pad(s: str) -> bytes:
        b = s.encode("latin-1")[:31]
        return b + bytes(32 - len(b))

    hdr = struct.pack(
        ">4sHHHHHHHI32s32s32sHBBH", b"PSID", 2, 0x7C, 0, init, play, songs, 1,
        (1 << songs) - 1, pad(title), pad(author), pad(released), flags, 0, 0, 0,
    )
    return hdr + struct.pack("<H", load) + payload


def music_psid(driver: bytes, loop: bool) -> bytes:
    """The driver with our wrapper: 16 songs, PSID song n is $58 = n - 1."""
    return psid(WRAPPER_BASE, INIT_ADDR, PLAY_ADDR, 16, wrapper(loop) + driver,
                "Ultima III: Exodus", "Kenneth W. Arnold", "1983 Origin Systems")


def calibration_psid() -> bytes:
    """A tune with a held triangle whose play routine starts and stops its
    oscillator (frequency ~1 kHz or 0) every CAL_EVERY ticks, starting it
    on the first tick. Frequency acts at once; a gate would not (the
    6581's envelope can delay an attack by up to ~30 ms)."""
    init = bytes([
        0xA9, 0x0F, 0x8D, 0x18, 0xD4,   # volume 15
        0xA9, 0x00, 0x8D, 0x05, 0xD4,   # attack/decay 0
        0xA9, 0xF0, 0x8D, 0x06, 0xD4,   # sustain 15, release 0
        0xA9, 0x11, 0x8D, 0x04, 0xD4,   # triangle, gate on
        0xA9, 0x01, 0x85, 0xFB,         # count: flip on the first tick
        0xA9, 0x00, 0x85, 0xFC,         # frequency high byte: 0 (still)
        0x60,
    ])
    play = bytes([
        0xC6, 0xFB, 0xD0, 0x0D,         # DEC count; BNE out
        0xA9, CAL_EVERY, 0x85, 0xFB,    # count = CAL_EVERY
        0xA5, 0xFC, 0x49, 0x40, 0x85, 0xFC, 0x8D, 0x01, 0xD4,  # frequency ^= $40xx
        0x60,
    ])
    return psid(0x1000, 0x1000, 0x1000 + len(init), 1, init + play)


# --- loop lengths -------------------------------------------------------------


def song_length(driver: bytes, song: int, max_ticks: int = 60 * 60 * 10) -> tuple[int, int]:
    """The song's length in ticks (the tick on which it first ends and
    restarts), and the first tick from which the driver's whole state
    repeats with that period. Checked: that tick is no later than the
    first restart, so the second pass on is exactly periodic."""
    mem = bytearray(0x10000)
    mem[WRAPPER_BASE:DRIVER_BASE] = wrapper(loop=True)
    mem[DRIVER_BASE:DRIVER_BASE + len(driver)] = driver
    cpu = CPU6502(mem)
    cpu.call(INIT_ADDR, a=song)
    ends: list[int] = []
    states: dict[bytes, int] = {}
    for tick in range(max_ticks):
        if cpu.call(PLAY_ADDR, watch=DRIVER_SONG_END):
            ends.append(tick)
        state = hashlib.blake2b(
            bytes(mem[0:0x100]) + bytes(mem[DRIVER_BASE:0xB000]) + bytes(mem[0xD400:0xD419]),
            digest_size=16,
        ).digest()
        if state in states:
            first = states[state]
            if not ends or first > ends[0] or tick - first != ends[0]:
                raise RuntimeError(
                    f"song ${song:02X}: state at tick {first} recurs at {tick}, "
                    f"song ends at {ends}: not a plain restart"
                )
            return ends[0], first
        states[state] = tick
    raise RuntimeError(f"song ${song:02X} did not repeat in {max_ticks} ticks")


# --- rendering ----------------------------------------------------------------


def render(sid_file: Path, song: int, seconds: float, wav: Path) -> np.ndarray:
    """sidplayfp's render of PSID song ``song`` (1-based), mono float."""
    subprocess.run(
        [
            "sidplayfp", "--residfp", "-mof", "-vnf", f"-f{SAMPLE_RATE}", "-p16", "-m",
            f"-o{song}", f"-t{seconds:.3f}", "-q", f"-w{wav}", str(sid_file),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    data, sr = sf.read(str(wav), dtype="float64")
    if sr != SAMPLE_RATE:
        raise RuntimeError(f"sidplayfp wrote {sr} Hz")
    if data.ndim > 1:
        data = data.mean(axis=1)
    return data


class TickClock:
    """The sample of each tick in sidplayfp's renders: sample(t) =
    first + t * per_tick, fitted to the calibration tune's steps."""

    def __init__(self, tmp: Path) -> None:
        cal = tmp / "calibration.sid"
        cal.write_bytes(calibration_psid())
        x = render(cal, 1, CAL_SECONDS, tmp / "calibration.wav")
        # The tone's onsets: where its sample-to-sample swing first rises
        # past half its usual swing after a rest.
        swing = np.abs(np.diff(x))
        width = 8
        swing = np.convolve(swing, np.ones(width) / width, mode="valid")
        loud = np.flatnonzero(swing > 0.5 * float(np.percentile(swing, 90)))
        rest = int(0.25 * CAL_EVERY * NOMINAL_TICK_SECONDS * SAMPLE_RATE)
        steps = [int(loud[0])] + [int(b) for a, b in zip(loud[:-1], loud[1:]) if b - a > rest]
        ticks = np.arange(len(steps)) * 2 * CAL_EVERY
        onsets = np.asarray(steps, dtype=float)
        # sidplayfp's output wanders off a straight line by up to ~3 ms
        # (now and then an interval comes ~65 samples long or short), so
        # the line is the best estimate of every tick, good to ~3 ms; the
        # loop's seam is crossfaded (SEAM).
        self.per_tick, self.first = (float(v) for v in np.polyfit(ticks, onsets, 1))
        resid = onsets - (self.first + self.per_tick * ticks)
        self.residual = float(np.max(np.abs(resid)))
        nominal = NOMINAL_TICK_SECONDS * SAMPLE_RATE
        if (len(onsets) < 100 or self.residual > MAX_WANDER * SAMPLE_RATE
                or abs(self.per_tick / nominal - 1) > 0.01):
            raise RuntimeError(f"tick calibration failed: {self.per_tick} samples, "
                               f"residual {self.residual}")

    def sample(self, tick: int) -> int:
        return round(self.first + tick * self.per_tick)


def first_onset(x: np.ndarray, threshold: float = 1e-3) -> int:
    idx = np.flatnonzero(np.abs(x) > threshold)
    return int(idx[0]) if idx.size else 0


def natural_end(x: np.ndarray, start: int, floor: float = 0.003) -> int:
    """Where the release of the last notes has died away: the first 10 ms
    window, at or after ``start``, that begins 0.2 s below ``floor`` RMS
    (about -50 dBFS; the idle 6581 hums, and now and then clicks, below
    and past it)."""
    w = int(0.010 * SAMPLE_RATE)
    quiet = 20
    tail = x[start:]
    tail = tail[: len(tail) // w * w]
    loud = np.sqrt(np.mean(tail.reshape(-1, w) ** 2, axis=1)) > floor
    for i in range(len(loud) - quiet + 1):
        if not loud[i:i + quiet].any():
            return start + i * w
    return start + len(tail)


def envelope_match(a: np.ndarray, b: np.ndarray) -> float:
    """How alike two passes are, note for note: the correlation of their
    loudness envelopes (5 ms windows). The waveforms themselves differ
    pass to pass (the SID's oscillators run free), the notes do not."""
    k = min(len(a), len(b))
    w = int(0.005 * SAMPLE_RATE)
    k -= k % w
    ea = np.sqrt(np.mean(a[:k].reshape(-1, w) ** 2, axis=1))
    eb = np.sqrt(np.mean(b[:k].reshape(-1, w) ** 2, axis=1))
    return float(np.corrcoef(ea, eb)[0, 1])


def loudness_lufs(path: Path) -> float:
    """Integrated loudness (EBU R128) by ffmpeg's ebur128 filter."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128",
         "-f", "null", "-"],
        check=True, capture_output=True, text=True,
    ).stderr
    tail = out[out.rfind("Integrated loudness"):]
    for line in tail.splitlines():
        line = line.strip()
        if line.startswith("I:"):
            return float(line.split()[1])
    raise RuntimeError(f"no loudness for {path}")


def encode(x: np.ndarray, path: Path, quality: float, tmp: Path) -> None:
    wav = tmp / (path.stem + ".wav")
    sf.write(str(wav), x, SAMPLE_RATE, subtype="PCM_16")
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav),
         "-c:a", "libvorbis", "-q:a", str(quality), "-ac", "1", "-map_metadata", "-1",
         "-fflags", "+bitexact", "-flags:a", "+bitexact", str(path)],
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("sid", nargs="?", type=Path, default=None,
                    help=f"the MUSI PSID file made from your copy of the game "
                    f"(or set {SID_ENV})")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--quality", type=float, default=3.0, help="Vorbis -q (default 3)")
    ap.add_argument("--lengths-only", action="store_true",
                    help="print each song's length and stop")
    args = ap.parse_args(argv)
    if args.sid is None:
        env = os.environ.get(SID_ENV)
        if not env:
            ap.error(f"give the MUSI .sid file (or set {SID_ENV})")
        args.sid = Path(env)

    driver = read_driver(args.sid)
    lengths: dict[int, int] = {}
    for song in SONGS:
        n, periodic_from = song_length(driver, song)
        lengths[song] = n
        print(f"  ${song:02X} {n:6d} ticks {n * NOMINAL_TICK_SECONDS:7.2f} s "
              f"(state periodic from tick {periodic_from})  {SONGS[song]}")
    if args.lengths_only:
        return 0
    for tool in ("sidplayfp", "ffmpeg"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} is not on the PATH")

    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        clock = TickClock(tmp)
        print(f"  sidplayfp tick: {clock.per_tick:.4f} samples "
              f"({SAMPLE_RATE / clock.per_tick:.4f} Hz), first at sample {clock.first:.1f}, "
              f"onsets within {clock.residual:.0f} samples of the line")
        looped = tmp / "u3_musi_loop.sid"
        looped.write_bytes(music_psid(driver, loop=True))
        once = tmp / "u3_musi_once.sid"
        once.write_bytes(music_psid(driver, loop=False))
        cuts: dict[int, np.ndarray] = {}
        checks: dict[int, float] = {}
        for song, n in lengths.items():
            seconds = (3 * n + 60) * clock.per_tick / SAMPLE_RATE + 1.0
            if song in ONE_SHOT:
                x = render(once, song + 1, seconds, tmp / f"{song:02x}.wav")
                start = first_onset(x)
                end = natural_end(
                    x[:clock.sample(n) + int(ONE_SHOT_TAIL * SAMPLE_RATE)], clock.sample(n)
                )
                cut = x[start:end].copy()
                fade = min(len(cut), int(0.01 * SAMPLE_RATE))
                cut[len(cut) - fade:] *= np.linspace(1.0, 0.0, fade)
            else:
                # Three passes: the second is the loop, the third checks it.
                x = render(looped, song + 1, seconds, tmp / f"{song:02x}.wav")
                a, b, c = clock.sample(n), clock.sample(2 * n), clock.sample(3 * n)
                cut = x[a:b].copy()
                checks[song] = envelope_match(cut, x[b:c])
                # The seam: the end crossfades into what precedes the start
                # in the render (the same notes, a pass earlier), so the
                # last sample leads into the first.
                k = int(SEAM * SAMPLE_RATE)
                w = np.linspace(0.0, 1.0, k)
                cut[-k:] = cut[-k:] * (1.0 - w) + x[a - k:a] * w
            cuts[song] = cut

        # One gain for all: the median song at the median MIDI loudness.
        midi = sorted(loudness_lufs(p) for p in MIDI_DIR.glob("*.ogg"))
        target = float(np.median(midi)) if midi else -18.0
        levels = {}
        for song, cut in cuts.items():
            p = tmp / f"lvl_{song:02x}.wav"
            sf.write(str(p), cut, SAMPLE_RATE, subtype="FLOAT")
            levels[song] = loudness_lufs(p)
        gain_db = target - float(np.median(list(levels.values())))
        peak = max(float(np.max(np.abs(c))) for c in cuts.values())
        peak_db = 20 * np.log10(peak) + gain_db
        if peak_db > PEAK_CEILING_DB:
            gain_db -= peak_db - PEAK_CEILING_DB
        gain = 10 ** (gain_db / 20)
        print(f"  MIDI median {target:.1f} LUFS; SID median "
              f"{np.median(list(levels.values())):.1f} LUFS; gain {gain_db:+.1f} dB")

        manifest = {
            "source": "Ultima III: Exodus (C64, 1983), music by Kenneth W. Arnold",
            "renderer": "sidplayfp reSIDfp, MOS 6581, NTSC; scripts/render_sid_music.py",
            "sample_rate": SAMPLE_RATE,
            "samples_per_tick": round(clock.per_tick, 4),
            "songs": {},
        }
        for song, cut in cuts.items():
            path = args.out / f"song_{song:02x}.ogg"
            encode(cut * gain, path, args.quality, tmp)
            entry = {
                "name": SONGS[song],
                "ticks": lengths[song],
                "samples": len(cut),
                "seconds": round(len(cut) / SAMPLE_RATE, 3),
                "loops": song not in ONE_SHOT,
                "lufs": round(levels[song] + gain_db, 1),
            }
            manifest["songs"][f"{song:02x}"] = entry
            check = f"  pass 2 vs 3: {checks[song]:.4f}" if song in checks else ""
            print(f"  {path.name}: {entry['seconds']:7.2f} s  {path.stat().st_size:8d} bytes"
                  f"  {entry['lufs']:6.1f} LUFS{check}")
        (args.out / "loops.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
