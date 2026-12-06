#!/usr/bin/env python3
"""Generate a TRULY random 4-member Level 1 party for py-exodus.

Unlike scripts/generate_random_party.py (which guarantees a Wizard-book
caster, an ALCORT-capable member and the best trap-evader in slot 1, and
uses the tuned starting-stat table), nothing here is constrained except the
game's own character-creation rules:

- race, profession and sex are each picked uniformly at random;
- the 50 starting points are split uniformly at random over STR/DEX/INT/WIS,
  each stat between 5 and 25 (and within the race's cap, which is never
  below 25).

Such a party may have no casters, no healer, or no way to ever cast ALCORT,
so expect some wipes or stalls.

Usage:
    uv run python scripts/generate_truly_random_party.py --seed 42
    uv run python scripts/generate_truly_random_party.py --seed 42 --out my_party.json
    uv run python scripts/generate_truly_random_party.py --seed 42 --apply

Then play it, e.g.:
    uv run python -m py_exodus.autoplay.batch --seeds 0 --workers 1 \\
        --policy general --party-file my_party.json --out-dir traces/truly-random
"""
from __future__ import annotations

import argparse
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.paths import party_save_path, roster_save_path
from py_exodus.save_system import SaveSystem

TOTAL_POINTS = 50
MIN_STAT = 5
MAX_STAT = 25

_NAMES = (
    "ALDRIC", "BRYNN", "CAELUM", "DARIA", "ELARA", "FENRIS", "GWEN", "HALDEN",
    "ISOLDE", "JORIN", "KESTREL", "LYRA", "MAREN", "NERO", "ORIN", "PETRA",
    "QUINN", "ROWAN", "SABLE", "TORIN", "ULRIC", "VESPER", "WREN", "YARA",
)


def random_stats(rng: random.Random) -> tuple[int, int, int, int]:
    """Uniformly random (str, dex, int, wis), each 5..25, summing to 50.

    Stars-and-bars: split the 30 points above the 5-point floors into four
    parts with random cut points, rejecting any split that gives a stat more
    than 20 extra points (a stat over 25).
    """
    extra = TOTAL_POINTS - 4 * MIN_STAT  # 30
    cap = MAX_STAT - MIN_STAT  # 20
    while True:
        cuts = sorted(rng.randint(0, extra) for _ in range(3))
        parts = (cuts[0], cuts[1] - cuts[0], cuts[2] - cuts[1], extra - cuts[2])
        if all(p <= cap for p in parts):
            return tuple(MIN_STAT + p for p in parts)  # type: ignore[return-value]


def generate_truly_random_party(rng: random.Random) -> list[Character]:
    """Four fully random Level 1 characters (no composition constraints)."""
    names = rng.sample(_NAMES, 4)
    roster: list[Character] = []
    for slot in range(1, 5):
        race = rng.choice(list(Race))
        prof = rng.choice(list(Profession))
        sex = rng.choice(list(Sex))
        s, d, it, w = random_stats(rng)
        ok, err = Character.validate_creation(race, prof, s, d, it, w)
        assert ok, err
        c = Character(
            names[slot - 1], sex, race, prof,
            strength=s, dexterity=d, intelligence=it, wisdom=w,
            gold=150, roster_slot=slot,
        )
        c.give_starting_kit()
        roster.append(c)
    return roster


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a TRULY random Level 1 party.")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed for reproducible generation")
    ap.add_argument("--out", type=Path, default=None, help="Write roster JSON to this path")
    ap.add_argument(
        "--apply",
        action="store_true",
        help="Remove active party.json and write roster.json in py_exodus.paths.save_dir()",
    )
    args = ap.parse_args()

    seed = args.seed if args.seed is not None else random.randrange(2**31)
    roster = generate_truly_random_party(random.Random(seed))

    print(f"Generated TRULY random party (seed={seed}):")
    for c in roster:
        print(
            f"  slot {c.roster_slot}: {c.name:<8s} ({c.sex.value}, {c.race.value:<6s} {c.profession.value:<11s}) "
            f"STR={c.str:2d} DEX={c.dex:2d} INT={c.int:2d} WIS={c.wis:2d} MP={c.max_mp:2d}"
        )

    if args.out is not None:
        SaveSystem.save_roster(roster, args.out)
        print(f"Wrote roster to {args.out}")

    if args.apply:
        pf = party_save_path()
        if pf.exists():
            pf.unlink()
            print(f"Removed {pf}")
        rf = roster_save_path()
        SaveSystem.save_roster(roster, rf)
        print(f"Wrote roster to {rf}")


if __name__ == "__main__":
    main()
