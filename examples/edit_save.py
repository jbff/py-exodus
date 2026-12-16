"""Look into a saved game, change it, or mend its checksum.

    uv run python examples/edit_save.py party.json
    uv run python examples/edit_save.py party.json --gold 500 --level 10 --out rich.json
    uv run python examples/edit_save.py party.json --fix

--fix is for a save you changed in an editor: it puts the right checksum back,
in party.json or roster.json. It and --out are the only ways this writes.
"""
import argparse
import json
from pathlib import Path

from py_exodus.save_system import SaveSystem

ap = argparse.ArgumentParser()
ap.add_argument("save", type=Path)
ap.add_argument("--gold", type=int, help="gold for each member")
ap.add_argument("--food", type=int, help="food for each member")
ap.add_argument("--level", type=int, help="everyone's level, with the HP that goes with it")
ap.add_argument("--at", type=int, nargs=2, metavar=("X", "Y"), help="the party's square on Sosaria")
out = ap.add_mutually_exclusive_group()
out.add_argument("--out", type=Path, help="write the result to this file")
out.add_argument("--fix", action="store_true", help="write the result back to the save itself")
args = ap.parse_args()

save = json.loads(args.save.read_text(encoding="utf-8"))
if isinstance(save, dict):
    save = save.get("payload", save)  # take it out of its wrapper

party = save if isinstance(save, dict) else None  # a roster is a list of characters
for m in party["members"] if party else save:
    if args.gold is not None:
        m["gold"] = args.gold
    if args.food is not None:
        m["food"] = args.food
    if args.level is not None:
        m["level"], m["exp"] = args.level, 100 * (args.level - 1)
        m["hp"] = m["max_hp"] = 100 * args.level + 50
    print(f"{m['name']:<13} level {m['level']:>2}  HP {m['hp']}/{m['max_hp']}  gold {m['gold']}  food {m['food']}")

if party:
    if args.at:
        party["x"], party["y"] = args.at
    print(f"at {party['x']},{party['y']} on turn {party['moves']}")
    # Older saves hold totals too. Left behind by a change, they would be added on top.
    party.pop("gold", None)
    party.pop("food", None)

target = args.save if args.fix else args.out
if target:
    SaveSystem.save_data(save, target)
    print("wrote", target)
