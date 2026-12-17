"""Watch one battle, fought by the game's own Auto-Combat.

    uv run python examples/watch_fight.py --monster dragon --level 5

Esc closes it. fight_odds.py fights the same battle many times and counts.
"""
import argparse

from headless import Game

from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.world.loader import load_conflict_map

ap = argparse.ArgumentParser()
ap.add_argument("--monster", default="dragon", help="its tile's name: orc, skeleton, daemon, dragon ...")
ap.add_argument("--count", type=int, default=8)
ap.add_argument("--level", type=int, default=5, help="the party's level")
ap.add_argument("--seed", type=int, default=0, help="the dice: the same number is the same battle")
ap.add_argument("--speed", type=float, default=1, help="2 is twice as fast")
args = ap.parse_args()

game = Game(seed=args.seed, window=True)
members = game.party.members
for m in members:
    m.level, m.max_hp = args.level, 100 * args.level + 50
    m.hp, m.mp = m.max_hp, m.max_mp
fight = CombatScreen(
    party=game.party,
    combat_map=load_conflict_map("cnflct_g.json", game.sm.asset_mgr),
    creature_tile=args.monster,
    asset_mgr=game.sm.asset_mgr,
    monster_count=args.count,
    context_map_id=0,
)
game.sm.push_screen(fight)
fight.auto_combat = True
while game.screen is fight and not game.party.is_party_dead():
    game.wait(1 / 30)
    game.show(1 / 30 / args.speed)

print("lost" if game.party.is_party_dead() else "won", "with", [m.hp for m in members], "HP left")
