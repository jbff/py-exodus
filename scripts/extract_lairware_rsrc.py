"""Extract LairWare resources the port needs from MainResources.rsrc.

Run once: python3 scripts/extract_lairware_rsrc.py
Writes assets/data/lairware_intro.json with:
  DEMO  the View's 512-step script: 512 "where" bytes then 512 "what" bytes
  SGNT  the "by Lord British" signature stroke data
and assets/sound/Dissolve.wav, the intro's dissolve noise (see
write_dissolve_wav).
The .rsrc is a data-fork Mac resource file (Inside Macintosh: More Toolbox
Essentials, Resource Manager file format).
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

SRC = Path("refs/ultima3/Resources/English.lproj/MainResources.rsrc")
OUT = Path("assets/data/lairware_intro.json")
DISSOLVE = Path("assets/sound/Dissolve.wav")
BASERES = 400


def read_resources(data: bytes) -> dict[tuple[str, int], bytes]:
    data_off, map_off, _data_len, _map_len = struct.unpack(">IIII", data[:16])
    type_list_off, name_list_off = struct.unpack(">HH", data[map_off + 24 : map_off + 28])
    tl = map_off + type_list_off
    (n_types,) = struct.unpack(">H", data[tl : tl + 2])
    out: dict[tuple[str, int], bytes] = {}
    for t in range(n_types + 1):
        rtype, n, ref_off = struct.unpack(">4sHH", data[tl + 2 + 8 * t : tl + 10 + 8 * t])
        for r in range(n + 1):
            ref = tl + ref_off + 12 * r
            rid, _name, attr_off = struct.unpack(">hhI", data[ref : ref + 8])
            off = data_off + (attr_off & 0xFFFFFF)
            (length,) = struct.unpack(">I", data[off : off + 4])
            out[(rtype.decode("mac_roman"), rid)] = data[off + 4 : off + 4 + length]
    return out


def write_dissolve_wav(snd: bytes, out: Path = DISSOLVE) -> None:
    """The intro's dissolve noise. FadeOnExodusUltima
    (UltimaGraphics.c:1006-1030) loads 'snd ' BASERES, an 8-bit sampled
    sound, and plays it once per dissolve pass: 43 passes (pass -32767
    step 1536 to 32768), one every 5 ticks. Written as those 43 bursts at
    the sample's own rate, each in its 5-tick slot, the sample unchanged.
    """
    import wave

    hdr = 0x14  # bufferCmd's offset to the sound header (format 1)
    length, rate_fixed = struct.unpack(">II", snd[hdr + 4 : hdr + 12])
    rate = rate_fixed >> 16  # 11127 Hz (Fixed 16.16)
    sample = snd[hdr + 22 : hdr + 22 + length]
    slot = round(rate * 5 / 60)
    burst = sample[:slot] + bytes([0x80]) * max(0, slot - len(sample))
    passes = len(range(-32767, 32768, 1536))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)  # 8-bit, unsigned as the Mac's
        w.setframerate(rate)
        w.writeframes(burst * passes)
    print("wrote", out, passes, "bursts at", rate, "Hz")


def main() -> int:
    res = read_resources(SRC.read_bytes())
    want = {}
    for kind in ("DEMO", "SGNT"):
        ids = sorted(rid for (t, rid) in res if t == kind)
        if not ids:
            print(f"no {kind} resource", file=sys.stderr)
            return 1
        rid = BASERES if BASERES in ids else ids[0]
        want[kind] = list(res[(kind, rid)])
        print(kind, rid, len(want[kind]), "bytes")
    OUT.write_text(json.dumps(want, separators=(",", ":")) + "\n")
    print("wrote", OUT)
    write_dissolve_wav(res[("snd ", BASERES)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
