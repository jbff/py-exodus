"""Did a change help? Two batches of the same seeds, side by side.

    uv run python examples/compare_batches.py traces/before traces/after

Totals can hide a swap (three seeds saved, three others lost), so this lists
every seed whose result changed.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from autoplay_atlas import read_rows  # noqa: E402


def results(folder: str) -> dict[int, tuple[str, int]]:
    """Each seed's result and the step it came at."""
    out = {}
    for path in Path(folder).glob("trace_*.jsonl.gz"):
        ends = [row for row in read_rows(path) if row.get("t") == "end"]
        if ends:
            result, step = ends[-1]["outcome"].split("@")
            out[int(path.name.split("_")[1].split(".")[0])] = result, int(step)
    return out


before, after = results(sys.argv[1]), results(sys.argv[2])
seeds = sorted(before.keys() & after.keys())
print(f"{len(seeds)} seeds in both")
for name, batch in (("before", before), ("after", after)):
    wins = [batch[s][1] for s in seeds if batch[s][0] == "WON"]
    print(f"  {name:<7} {len(wins)} won, median win {statistics.median(wins) if wins else 0:,.0f} steps")
for s in seeds:
    if before[s][0] != after[s][0]:
        print(f"  seed {s}: {before[s][0]} at {before[s][1]:,} -> {after[s][0]} at {after[s][1]:,}")
both = [after[s][1] - before[s][1] for s in seeds if before[s][0] == after[s][0] == "WON"]
if both:
    print(f"  won in both: {statistics.median(both):+,.0f} steps (median)")
