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

from py_exodus.autoplay.party_gen import (
    RosterFull,
    generate_truly_random_party,
    install_new_party,
)
from py_exodus.save_system import SaveSystem


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a TRULY random Level 1 party.")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed for reproducible generation")
    ap.add_argument("--out", type=Path, default=None, help="Write roster JSON to this path")
    ap.add_argument(
        "--apply",
        action="store_true",
        help="Add the four to the roster and form them into the party (the party in use is dispersed to the roster first)",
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
        try:
            rf = install_new_party(roster)
        except RosterFull as exc:
            print(f"Not applied. {exc}")
        else:
            print(f"Added to the roster and formed into the party ({rf.parent})")


if __name__ == "__main__":
    main()
