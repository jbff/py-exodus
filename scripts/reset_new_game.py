#!/usr/bin/env python3
"""Reset the save (party.json) and write a tested party at Level 1 to the
roster, in the game's save folder (py_exodus.paths.save_dir): the Optimized
Party, which goes with Autoplay 2.0, or with ``--autoplay-version 1.0`` the
Standard Party."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from py_exodus.autoplay.party_gen import PARTY_LABELS, STANDARD_PARTIES, generate_standard_party
from py_exodus.save_system import SaveSystem
from py_exodus.settings import OPTION_BY_KEY

DEFAULT = OPTION_BY_KEY["autoplay_version"].default


def reset_new_game(saves_dir: Path | None = None, autoplay: str = DEFAULT) -> None:
    """Remove party.json and write that autoplay's standard party as the roster."""
    from py_exodus.paths import save_dir

    target_dir = saves_dir or save_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    party_file = target_dir / "party.json"
    if party_file.exists():
        party_file.unlink()
        print(f"Removed {party_file}")
    else:
        print(f"No existing {party_file} to remove")

    roster = generate_standard_party(autoplay)
    roster_file = target_dir / "roster.json"
    SaveSystem.save_roster(roster, roster_file)
    print(f"Wrote the {PARTY_LABELS[autoplay]} to {roster_file}:")
    for i, c in enumerate(roster, start=1):
        print(
            f"  {i}. {c.name} ({c.race.value} {c.profession.value}) "
            f"L{c.level} HP={c.hp}/{c.max_hp} MP={c.mp} gold={c.gold} food={c.food}"
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--autoplay-version", choices=STANDARD_PARTIES, default=DEFAULT, help=f"whose party ({DEFAULT})")
    reset_new_game(autoplay=ap.parse_args().autoplay_version)
