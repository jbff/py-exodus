"""An experiment: how does a party's level change its odds in a fight?

    uv run python examples/fight_odds.py --monster orc --count 8 --fights 50

Each fight is the game's own, played by its own Auto-Combat.
"""
import argparse
import statistics

from headless import Game

from py_exodus.entities.character import max_hp_at
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.world.loader import load_conflict_map

ap = argparse.ArgumentParser()
ap.add_argument("--monster", default="orc", help="its tile's name: orc, skeleton, daemon, dragon ...")
ap.add_argument("--count", type=int, default=8)
ap.add_argument("--fights", type=int, default=50)
ap.add_argument("--levels", default="1,3,5,10")
args = ap.parse_args()

print(f"{args.count} x {args.monster}, {args.fights} fights at each level")
for level in (int(n) for n in args.levels.split(",")):
    won, hurt, dead = 0, [], 0
    for seed in range(args.fights):
        game = Game(seed=seed)
        members = game.party.members
        for m in members:
            m.level, m.max_hp = level, max_hp_at(level)
            m.hp, m.mp = m.max_hp, m.max_mp
        before = sum(m.hp for m in members)
        fight = CombatScreen(
            party=game.party,
            combat_map=load_conflict_map("cnflct_g.json", game.sm.asset_mgr),
            creature_tile=args.monster,
            asset_mgr=game.sm.asset_mgr,
            monster_count=args.count,
            context_map_id=0,
        )
        game.sm.autoplay_enabled = True  # no waiting between blows
        game.sm.push_screen(fight)
        fight.auto_combat = True
        for _ in range(200_000):
            game.sm.update(1 / 60)
            if game.screen is not fight or game.party.is_party_dead():
                break
        won += not game.party.is_party_dead()
        dead += sum(m.is_disabled() for m in members)
        hurt.append(100 * (before - sum(m.hp for m in members)) / before)
    print(
        f"  level {level:>2}: won {100 * won / args.fights:3.0f}%   "
        f"HP lost {statistics.median(hurt):3.0f}% (median)   {dead / args.fights:.1f} dead a fight"
    )
