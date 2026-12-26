"""What a fight below ground takes from the party, by its level and the
dungeon's: the figures of ``fight_hp`` in
``costs_figures.TRAVEL``.

    uv run python scripts/fights_below.py [--fights 100] [--levels 5,9]

Real fights, by the game's own combat and the autoplay's fighters: a party
geared as the trials of the rods gear it (depths_trials.outfit), at full
health, meets the monster the game rolls on that dungeon level (an empty
square of it), and fights to the end. Counted: the hit points the living
lost, the party together, a dead member's whole; and the fights in which
someone died or was newly poisoned. The same seeds, the same fights.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import START
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.world.dungeon import DUNGEON_MONSTERS
from py_exodus.world.map import DungeonMap, DungeonTile

import depths_trials
import watch_ap2
import watch_hands

FRAMES = 60 * 600  # a fight that takes longer than ten minutes of the game's time has no end


def fight(level: int, z: int, seed: int, assets: AssetManager) -> tuple[int, int, int]:
    """The hit points lost, the dead, and the poisoned."""
    party, sm = watch_hands._new_game(1000 * z + seed, START, (0,) * 4, assets)
    depths_trials.outfit(party, depths_trials.Rod("kings", "PERINIAN", level), 1)
    screen = DungeonScreen(party=party, map_id=MAP_NAME_TO_ID["PERINIAN"], asset_mgr=assets, start_z=z)
    sm.push_screen(screen)
    had = [m.hp for m in party.members]
    # The game's own pick of the monster (DungeonState._encounter_roll).
    name = DUNGEON_MONSTERS[min(random.randint(0, 255) % (z + 2), 6)]
    screen._trigger_combat(name)
    hands = Hands(Chart.full(assets))
    hands.give(Order("rest", "hp", None, 100))
    for _ in range(FRAMES):
        if not any(isinstance(s, CombatScreen) for s in sm.screen_stack) or look(sm).over:
            break
        hands.step(sm)
        sm.update(watch_hands.FRAME)
    else:
        raise RuntimeError(f"no end: level {level}, dungeon level {z + 1}, seed {seed}")
    now = [0 if m.is_disabled() else m.hp for m in party.members]
    return sum(max(0, a - b) for a, b in zip(had, now)), now.count(0), sum(m.status.name == "POISONED" for m in party.members)


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ask.add_argument("--fights", type=int, default=100)
    ask.add_argument("--levels", default="9")
    ask = ask.parse_args()
    assets = watch_ap2.load_assets()
    for level in map(int, ask.levels.split(",")):
        for z in range(DungeonMap.levels):
            all_ = [fight(level, z, seed, assets) for seed in range(ask.fights)]
            lost = [x[0] for x in all_]
            print(f"level {level:>2}, dungeon level {z + 1}: {sum(lost) / len(lost):6.1f} HP a fight (most {max(lost)}), "
                  f"someone died {sum(x[1] > 0 for x in all_)}, poisoned {sum(x[2] > 0 for x in all_)}", flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
