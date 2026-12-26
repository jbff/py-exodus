"""Did a change help? Two batches of the same seeds, side by side.

    uv run python examples/compare_batches.py traces/before traces/after

It reads the games of either autoplay's batches: those of
scripts/ap2_batch.py in the game's turns, Autoplay 1.0's own in its steps.
Totals can hide a swap (three seeds saved, three others lost), so this lists
every seed whose result changed.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

WON = "WON", "reached"


def results(folder: str) -> tuple[str, dict[int, tuple[str, int, str | None]]]:
    """What the batch counts in, and each seed's result, when it came and,
    in turns only, the whole game's digest."""
    out = {}
    if games := sorted(Path(folder).glob("seed*.jsonl")):
        from ap2_batch import ended

        for end in filter(None, map(ended, games)):
            out[end["seed"]] = end["end"], end["turn"], end["digest"]
        return "turns", out
    from autoplay_atlas import read_rows

    for path in Path(folder).glob("trace_*.jsonl.gz"):
        ends = [row for row in read_rows(path) if row.get("t") == "end"]
        if ends:
            result, step = ends[-1]["outcome"].split("@")
            out[int(path.name.split("_")[1].split(".")[0])] = result, int(step), None
    return "steps", out


(unit, before), (other, after) = results(sys.argv[1]), results(sys.argv[2])
seeds = sorted(before.keys() & after.keys())
if seeds and unit != other:
    sys.exit(f"The first batch counts in {unit}, the second in {other}: play both with scripts/ap2_batch.py (--ap1 for Autoplay 1.0).")
print(f"{len(seeds)} seeds ended in both")
for name, batch in (("before", before), ("after", after)):
    wins = [batch[s][1] for s in seeds if batch[s][0] in WON]
    print(f"  {name:<7} {len(wins)} won, median win {statistics.median(wins) if wins else 0:,.0f} {unit}")
if unit == "turns":
    print(f"  the same game, key for key: {sum(before[s][2] == after[s][2] for s in seeds)}")
for s in seeds:
    if before[s][0] != after[s][0]:
        print(f"  seed {s}: {before[s][0]} at {before[s][1]:,} -> {after[s][0]} at {after[s][1]:,}")
both = [after[s][1] - before[s][1] for s in seeds if before[s][0] in WON and after[s][0] in WON]
if both:
    print(f"  won in both: {statistics.median(both):+,.0f} {unit} (median), "
          f"{sum(d < 0 for d in both)} sooner, {sum(d > 0 for d in both)} later")
