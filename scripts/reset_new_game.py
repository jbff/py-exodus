#!/usr/bin/env python3
"""Reset the save (party.json) and restore the optimal Level 1 starter roster,
in the game's save folder (py_exodus.paths.save_dir)."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from py_exodus.autoplay.batch import PARTY_SETUP
from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.save_system import SaveSystem


def reset_new_game(saves_dir: Path | None = None) -> None:
    """Remove party.json and write a fresh optimal 4-member roster."""
    from py_exodus.paths import save_dir

    target_dir = saves_dir or save_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    party_file = target_dir / "party.json"
    if party_file.exists():
        party_file.unlink()
        print(f"Removed {party_file}")
    else:
        print(f"No existing {party_file} to remove")

    roster = [
        Character(
            name, Sex(sex), Race[race], Profession[prof],
            strength=st, dexterity=dx, intelligence=it, wisdom=ws,
            roster_slot=slot,
        )
        for slot, (name, sex, race, prof, st, dx, it, ws) in enumerate(PARTY_SETUP, start=1)
    ]
    # The C64's kit, as the roster screen gives (user ruling 2026-12-04): a
    # Dagger and Cloth owned but not readied.
    for c in roster:
        c.give_starting_kit()
    roster_file = target_dir / "roster.json"
    SaveSystem.save_roster(roster, roster_file)
    print(f"Restored optimal L1 roster to {roster_file}:")
    for i, c in enumerate(roster, start=1):
        print(
            f"  {i}. {c.name} ({c.race.value} {c.profession.value}) "
            f"L{c.level} HP={c.hp}/{c.max_hp} MP={c.mp} gold={c.gold} food={c.food}"
        )


if __name__ == "__main__":
    reset_new_game()
