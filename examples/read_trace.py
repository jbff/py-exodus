"""The story of one game, from its trace: each new goal, with the party's
levels, gold and food at the time, and how it ended.

    uv run python examples/read_trace.py traces/batch/trace_7.jsonl.gz
"""
import gzip
import json
import sys

goal, last = None, {}
with gzip.open(sys.argv[1], "rt") as trace:
    for line in trace:
        row = json.loads(line)
        if row["t"] == "s" and row.get("living"):  # a dead party is sent back to the menu
            last = row
            if row.get("goal") != goal:
                goal = row.get("goal")
                levels = "/".join(str(n) for n in row["lv"])
                print(
                    f"step {row['step']:>7,}  levels {levels:<11}  gold {row['gold']:>5}"
                    f"  food {min(row['food']):>4}  {goal}"
                )
        elif row["t"] == "end":
            print(f"{row['outcome']}   the last goal: {last.get('goal')}, on map {last.get('map')}")
