#!/usr/bin/env python3
"""The party tournament: which four classes do best with Autoplay 2.0?

    uv run python scripts/tournament.py pool
    uv run python scripts/tournament.py play --seeds 3000-3001 --workers 64 --out traces/tournament/round1
    uv run python scripts/tournament.py rank traces/tournament/round1 --best 200 --to round2.txt
    uv run python scripts/tournament.py play --seeds 3002-3009 --workers 64 --out traces/tournament/round2 --line-ups round2.txt

``pool`` prints the ideal character of each class, and how many line-ups
they make (line_ups.py, which also says how a line-up is named).

``play`` plays every line-up, or those in the file, on each of the seeds, in
Discovery (``--walkthrough``: with everything known). Each line-up has a
folder of its own, with a file a game as ap2_batch.py writes them, so its
``wipes`` and the other tools read them. The games are shuffled, line-ups and
seeds together, the same way each time: so those that have ended at any
moment are a fair sample of the round, and the wins so far, told with each
game, can be set beside a batch of ``--party randomish``. A game that has
ended is not played again, so a round that was cut off goes on.

``rank`` puts the best first: the most games won, then the fewest turns its
won games took on average. It can be asked while a round is still being
played; line-ups that have not played as many games as the others come last. ``--best N --to FILE`` writes the N
best, for the next round. Give each round new seeds: the best of one round
were partly lucky on its seeds.
"""
from __future__ import annotations

import argparse
import multiprocessing
import random
import statistics
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ap2_batch  # noqa: E402  (first: it points the saves at a temp folder)
import line_ups  # noqa: E402

from py_exodus.world.chests import disarm_factor  # noqa: E402


def pool() -> str:
    text = ["  class        race    sex  STR DEX INT WIS  magic  dodges a trap, of 256: at first, raised"]
    for letter in line_ups.CLASSES:
        one, (raised,) = line_ups.ideal(letter), line_ups.openers(letter)
        text.append(
            f"{letter} {one.profession.value:<12} {one.race.value:<7} {one.sex.value:<3} "
            f"{one.strength:4}{one.dexterity:4}{one.intelligence:4}{one.wisdom:4}  {one.max_mp:5}  "
            f"{disarm_factor(one):22}{raised:8}"
        )
    return "\n".join([*text, f"{len(line_ups.line_ups())} line-ups of four with a healer"])


@dataclass(frozen=True)
class Standing:
    name: str
    played: int
    won: int
    turns: float  # of its won games, on average; of all, if it won none

    @property
    def order(self) -> tuple:
        # With no win, whoever lasted longer is the better.
        return -self.played, -self.won, self.turns if self.won else -self.turns, self.name


def standings(folder: Path) -> list[Standing]:
    """The line-ups of a round, the best first."""
    table = []
    for of_one in sorted(p for p in folder.iterdir() if p.is_dir()):
        ends = [e for p in sorted(of_one.glob("seed*.jsonl")) if (e := ap2_batch.ended(p))]
        won = [e["turn"] for e in ends if e["end"] == "reached"]
        if ends:
            table.append(Standing(of_one.name, len(ends), len(won), statistics.mean(won or [e["turn"] for e in ends])))
    return sorted(table, key=lambda s: s.order)


def _wins(won: int, played: int) -> str:
    return f"{won} of {played} games won" + (f" ({100 * won / played:.0f}%)" if played else "")


def rank(table: list[Standing], shown: int) -> str:
    text = [f"{len(table)} line-ups: {_wins(sum(s.won for s in table), sum(s.played for s in table))}"]
    for place, s in enumerate(table[:shown], start=1):
        text.append(f"{place:4}  {s.name}  {s.won:3} of {s.played:3} won, {s.turns:9,.0f} turns")
    if short := sum(s.played < table[0].played for s in table):
        text.append(f"{short} line-ups have not played as many games as the first")
    return "\n".join(text)


def _one(game: tuple[str, int, Path, bool]) -> tuple[str, dict]:
    name, seed, out, discovery = game
    return name, ap2_batch.play(seed, out / name, discovery, ap2_batch.MOST_TURNS, name)


def games_of(names: Sequence[str], seeds: Sequence[int]) -> list[tuple[str, int]]:
    """Every line-up on every seed, shuffled, the same way each time."""
    games = [(name, seed) for seed in seeds for name in names]
    random.Random(0).shuffle(games)
    return games


def play(names: Sequence[str], seeds: Sequence[int], out: Path, workers: int, discovery: bool) -> None:
    for name in names:
        (out / name).mkdir(parents=True, exist_ok=True)
    left = [(name, seed, out, discovery) for name, seed in games_of(names, seeds)
            if not ap2_batch.ended(ap2_batch.game_file(out / name, seed))]  # fmt: skip
    won = 0
    with multiprocessing.Pool(workers, maxtasksperchild=1) as games:
        for played, (name, told) in enumerate(games.imap_unordered(_one, left), start=1):
            won += told["end"] == "reached"
            print(f"{name} seed {told['seed']}: {told['end']}, turn {told['turn']:,}, {told['cpu']} s; {_wins(won, played)}", flush=True)


def _names(path: Path) -> list[str]:
    names = path.read_text(encoding="utf-8").split()
    if wrong := [n for n in names if not line_ups.is_line_up(n)]:
        raise argparse.ArgumentTypeError(f"not line-ups: {' '.join(wrong)}")
    return names


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("pool")
    p = sub.add_parser("play")
    p.add_argument("--seeds", type=ap2_batch.watch_ap2.watch_hands._seeds, required=True, help="7, or 0-99")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--line-ups", type=lambda text: _names(Path(text)), help="a file with their names (all of them)")
    p.add_argument("--walkthrough", action="store_true", help="the party knows the map and the quest")
    p = sub.add_parser("rank")
    p.add_argument("folder", type=Path)
    p.add_argument("--best", type=int, help="only the N best")
    p.add_argument("--to", type=Path, help="write their names to this file")
    args = ap.parse_args(argv)
    if args.do == "pool":
        print(pool())
    elif args.do == "play":
        play(args.line_ups or line_ups.line_ups(), args.seeds, args.out, args.workers, not args.walkthrough)
        print(rank(standings(args.out), 30))
    else:
        table = standings(args.folder)
        best = table[: args.best]
        print(rank(table, len(best)))
        if args.to:
            args.to.write_text("".join(f"{s.name}\n" for s in best), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
