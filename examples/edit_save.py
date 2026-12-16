"""Look into a saved game, or change it.

    uv run python examples/edit_save.py party.json
    uv run python examples/edit_save.py party.json --gold 500 --level 10 --out rich.json

It writes only to the file given with --out. Without one it only looks.
"""
import argparse
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("save", type=Path)
ap.add_argument("--gold", type=int, help="gold for each member")
ap.add_argument("--food", type=int, help="food for each member")
ap.add_argument("--level", type=int, help="everyone's level, with the HP that goes with it")
ap.add_argument("--at", type=int, nargs=2, metavar=("X", "Y"), help="the party's square on Sosaria")
ap.add_argument("--out", type=Path)
args = ap.parse_args()

game = json.loads(args.save.read_text(encoding="utf-8"))
game = game.get("payload", game)  # take it out of its wrapper

for m in game["members"]:
    if args.gold is not None:
        m["gold"] = args.gold
    if args.food is not None:
        m["food"] = args.food
    if args.level is not None:
        m["level"], m["exp"] = args.level, 100 * (args.level - 1)
        m["hp"] = m["max_hp"] = 100 * args.level + 50
    print(f"{m['name']:<13} level {m['level']:>2}  HP {m['hp']}/{m['max_hp']}  gold {m['gold']}  food {m['food']}")
if args.at:
    game["x"], game["y"] = args.at
print(f"at {game['x']},{game['y']} on turn {game['moves']}")

if args.out:
    # The party's totals no longer match its members: without them the game adds them up again.
    game.pop("gold", None)
    game.pop("food", None)
    args.out.write_text(json.dumps(game, indent=2), encoding="utf-8")
    print("wrote", args.out)
