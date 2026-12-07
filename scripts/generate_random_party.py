#!/usr/bin/env python3
"""Generate a constrained random 4-member Level 1 party for py-exodus.

Constraints:
- At least 1 Wizard-book caster.
- At least 1 member whose (race, profession) can reach ALCORT (35 MP Cleric).
- Optimal 50-point starting stats per race/class/role.
- Best eventual trap-evader placed in slot 1.

Usage:
    uv run python scripts/generate_random_party.py --seed 42
    uv run python scripts/generate_random_party.py --seed 42 --out my_roster.json
    uv run python scripts/generate_random_party.py --seed 42 --apply
"""
from __future__ import annotations

import argparse
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from py_exodus.autoplay.general import potential_disarm_factor
from py_exodus.autoplay.party_gen import (
    RosterFull,
    can_reach_alcort,
    generate_random_party,
    install_new_party,
)
from py_exodus.save_system import SaveSystem


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a constrained random Level 1 party.")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed for reproducible generation")
    ap.add_argument(
        "--no-duplicates",
        action="store_true",
        help="Disallow duplicate professions in the party",
    )
    ap.add_argument("--out", type=Path, default=None, help="Write roster JSON to this path")
    ap.add_argument(
        "--apply",
        action="store_true",
        help="Add the four to the roster and form them into the party (the party in use is dispersed to the roster first)",
    )
    args = ap.parse_args()

    seed = args.seed if args.seed is not None else random.randrange(2**31)
    roster = generate_random_party(random.Random(seed), allow_duplicates=not args.no_duplicates)

    print(f"Generated random party (seed={seed}):")
    for c in roster:
        alcort = "ALCORT" if can_reach_alcort(c.race, c.profession) else "-"
        print(
            f"  slot {c.roster_slot}: {c.name:<8s} ({c.sex.value}, {c.race.value:<6s} {c.profession.value:<11s}) "
            f"STR={c.str:2d} DEX={c.dex:2d} INT={c.int:2d} WIS={c.wis:2d} "
            f"MP={c.max_mp:2d} max_disarm={potential_disarm_factor(c):3d} {alcort}"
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
