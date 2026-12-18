"""An experiment: how do young parties fare against every wandering monster,
and which ones does the game let them meet?

    uv run python examples/tier_odds.py --fights 20 --levels 1,2,3

For each level, a fresh party (its starting gear) meets 8 of each of the 13
types that wander Sosaria, in the game's own fights, played by its own
Auto-Combat. Beside each type: how often the game rolls it at all, and whether
py-exodus's tier rule lets it spawn for a party of that level.

The tiers (overworld.py, user ruling 2026-12-18): the game rolls a type as the
C64 does, rand(0..12) AND rand(0..12), which favours the first types; a type
worth more experience than 4 + 3 x the party's average level is rolled again,
so from level 6 every type wanders.
Variants (Goblin, Troll, ...) are names only and fight as their type.
"""
import argparse
import statistics
from collections import Counter

from headless import Game

from py_exodus.entities.character import max_hp_at
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.world.loader import load_conflict_map

#: The spawn table's types, in its order (overworld._ORIGINAL_SPAWN_TABLE).
TYPES = ("orc", "thief", "skeleton", "fighter", "giant", "daemon", "serpent",
         "pincher", "wizard", "squid", "pirate", "dragon", "balron")
SEA = {"serpent", "squid", "pirate"}

ap = argparse.ArgumentParser()
ap.add_argument("--count", type=int, default=8)
ap.add_argument("--fights", type=int, default=20)
ap.add_argument("--levels", default="1,2,3")
args = ap.parse_args()

# How often the C64's roll gives each type, before any tier.
rolled = Counter(a & b for a in range(13) for b in range(13))


def game_party(level: int):
    party = Game(seed=0).party
    for m in party.members:
        m.level = level
    return party


def fight(level: int, monster: str, seed: int) -> tuple[bool, float, int]:
    game = Game(seed=seed)
    members = game.party.members
    for m in members:
        m.level, m.max_hp = level, max_hp_at(level)
        m.hp, m.mp = m.max_hp, m.max_mp
    before = sum(m.hp for m in members)
    screen = CombatScreen(
        party=game.party,
        combat_map=load_conflict_map("cnflct_m.json" if monster in SEA else "cnflct_g.json", game.sm.asset_mgr),
        creature_tile=monster,
        asset_mgr=game.sm.asset_mgr,
        monster_count=args.count,
        context_map_id=0,
    )
    game.sm.autoplay_enabled = True  # no waiting between blows
    game.sm.push_screen(screen)
    screen.auto_combat = True
    for _ in range(200_000):
        game.sm.update(1 / 60)
        if game.screen is not screen or game.party.is_party_dead():
            break
    lost = 100 * (before - sum(max(0, m.hp) for m in members)) / before
    return not game.party.is_party_dead(), lost, sum(m.is_disabled() for m in members)


for level in (int(n) for n in args.levels.split(",")):
    allowance = OverworldScreen.spawn_xp_allowance(game_party(level))
    open_types = [i for i, xp in enumerate(OverworldScreen.SPAWN_TYPE_XP) if xp <= allowance]
    open_rolls = sum(rolled[i] for i in open_types)
    print(f"\nLevel {level}: {args.count} of each, {args.fights} fights; tier lets in experience <= {allowance}")
    print(f"  {'monster':<9} {'xp':>3} {'rolled':>7} {'spawns':>7}   {'won':>4}  {'HP lost':>7}  {'dead/fight':>10}")
    for i, monster in enumerate(TYPES):
        results = [fight(level, monster, seed) for seed in range(args.fights)]
        won = 100 * sum(r[0] for r in results) / args.fights
        lost = statistics.median(r[1] for r in results)
        dead = sum(r[2] for r in results) / args.fights
        spawns = f"{100 * rolled[i] / open_rolls:5.1f}%" if i in open_types else "   no"
        print(f"  {monster:<9} {OverworldScreen.SPAWN_TYPE_XP[i]:>3} {100 * rolled[i] / 169:6.1f}% {spawns:>7}"
              f"   {won:3.0f}%  {lost:6.0f}%  {dead:10.1f}")
