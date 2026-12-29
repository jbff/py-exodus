#!/usr/bin/env python3
"""Play this moment: take a seed over where Autoplay 2.0 got into trouble.

    uv run python scripts/ap2_moment.py --seed 913 --play
    uv run python scripts/ap2_moment.py --seed 913 --discovery --play
    uv run python scripts/ap2_moment.py --resume

The old autoplay's tool (py_exodus/autoplay/moment.py) for the games of
Autoplay 2.0. It plays a seed without a window, key for key as
scripts/ap2_batch.py does, to a decision point (the first death, or ``--turn
N``: the batches count in the game's turns), and saves the game there in a
folder of its own, never the player's. ``--play`` then opens the game on that
folder: Journey Onward starts from the moment, F9 gives the party back to
Autoplay 2.0, and the game is recorded (your keys) in the folder's
``traces``. Run it again to start the same moment over, or with ``--resume``
alone to go on with the last one played.

A save resumes on Sosaria, so the moment is the first turn at or after the
decision point with the party on the surface, out of combat. When the party dies out before it is there again (in a town,
in a dungeon), the seed is played once more, to the last turn it stood there
before the first death. In discovery what the party has found out goes with it.

A seed is the batch's game only on the batch's version of the code.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from py_exodus.paths import PARTY_FILE, save_dir  # noqa: E402

#: The player's own save folder: ap2_batch points the saves at a temp one.
OWN = save_dir()

# Before ap2_batch: it keeps the environment as it was given, for game_env.
from py_exodus.autoplay.moment import _on_the_surface, game_env, trace_flags  # noqa: E402

import ap2_batch  # noqa: E402
import watch_ap2  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.save_system import SaveSystem  # noqa: E402
from py_exodus.settings import SETTINGS_FILE, load_settings, save_settings  # noqa: E402


@dataclass
class Moment:
    game: watch_ap2.Game  # how it went; its end is "stopped" when there is a moment
    folder: Path | None = None  # where it is saved; None: the game ended first
    dead: list[dict] = field(default_factory=list)  # each death of the seed's game up to where it was played
    before: bool = False  # it is the last on the surface before the first death, for want of one after


def make_moment(
    seed: int, out: Path, *, discovery: bool = False, turn: int | None = None, most: int = ap2_batch.MOST_TURNS,
    party: str = watch_ap2.STANDARD,
) -> Moment:
    """Save seed ``seed``'s game at the moment, in a folder under ``out``."""
    if out.resolve() == OWN.resolve():
        raise ValueError(f"{out} is the game's own save folder: give another")
    mode = "discovery" if discovery else "walkthrough"
    due, folder, stood = False, None, None  # stood: the last turn on the surface before it was due

    def stop_at(sm: Any, player: Player) -> bool:
        nonlocal due, folder, stood
        ours = getattr(sm.current_screen, "party", None)
        if ours is None:
            return False
        due = due or (any(m.is_disabled() for m in ours.members) if turn is None else ours.moves >= turn)
        if not _on_the_surface(sm):
            return False
        if not due:
            stood = ours.moves
            return False
        player.hands.stop(sm)  # the game's switches go back, as F9 does it
        if discovery:
            ours.autoplay2 = player.known()  # as the game's window saves it (ap2_controller.py)
        folder = out / f"{seed}-{mode}-{ours.moves}"
        SaveSystem.save_game(ours, folder / PARTY_FILE, extra={"overworld": sm.current_screen.world_block()})
        return True

    # Without --headless the notebook is kept too, for the mini map and F5.
    args = watch_ap2.arguments(["--win", "--turns", str(most), "--party", party] + ["--discovery"] * discovery)
    game = watch_ap2.opening(seed, args, watch_ap2.load_assets(), lambda sm, pressed: None, stop_at=stop_at)
    if folder is not None:
        look = load_settings(OWN / SETTINGS_FILE)  # the player's look and sound
        save_settings({**look, "autoplay_mode": mode}, folder / SETTINGS_FILE)
    elif turn is None and game.dead and stood is not None:
        again = make_moment(seed, out, discovery=discovery, turn=stood, most=most, party=party)
        return Moment(again.game, again.folder, game.dead, before=True)
    return Moment(game, folder, game.dead)


def death_line(death: dict) -> str:
    """A death, as the batches write it down."""
    at = death["at"]
    place = f" in {MAP_ID_TO_LABEL.get(at[0], at[0])} ({at[1]},{at[2]})" if at else ""
    errand = f", on the errand {death['way']}" if death["way"] else ""
    return f"Turn {death['turn']:,}, dead: the level {death['level']} {death['class']}{place}{errand} ({death['cause']})"


def open_game(folder: Path) -> int:
    print(f"Opening {folder.name}: choose Journey Onward in the game's window. F9 is Autoplay 2.0.", flush=True)
    command = [sys.executable, "-m", "py_exodus", "--autoplay-version", "2.0", *trace_flags(folder)]
    return subprocess.run(command, env=game_env(folder), cwd=ROOT).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--resume", action="store_true", help="open the last moment again, as its game was left")
    ap.add_argument("--turn", type=int, default=None, help="the moment: this turn of the game (default: the first death)")
    ap.add_argument("--max-turns", type=int, default=ap2_batch.MOST_TURNS, help="give up looking after this many turns")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "traces" / "ap2-moments")
    ap.add_argument("--discovery", action="store_true", help="the discovery batch's game of the seed")
    ap.add_argument("--party", type=watch_ap2.party_kind, default=watch_ap2.STANDARD, help="the batch's party of the seed")
    ap.add_argument("--play", action="store_true", help="open the game on it at once")
    args = ap.parse_args(argv)

    if args.resume:
        saves = sorted(args.out_dir.glob(f"*/{PARTY_FILE}"), key=lambda p: p.stat().st_mtime)
        if not saves:
            print("No moment to go on with.")
            return 1
        return open_game(saves[-1].parent.resolve())
    if args.seed is None:
        ap.error("--seed or --resume is needed")
    print(f"Playing seed {args.seed} to the moment...", flush=True)
    got = make_moment(args.seed, args.out_dir, discovery=args.discovery, turn=args.turn, most=args.max_turns,
                      party=args.party)
    game = got.game
    for death in got.dead:
        print(death_line(death))
    if got.folder is None:
        ended = {"reached": "The game was won", "dead": "The whole party was dead"}.get(game.end, "Stopped looking")
        print(f"{ended} at turn {game.turns:,}, before the moment came.")
        return 1
    if got.before:
        print("After the first death the party never stood on the surface again: this is its last turn there before it.")
    print(f"Saved at turn {game.turns:,}, with the party on the surface: {game.gold} gold.")
    print(game.state)
    resume = "uv run python scripts/ap2_moment.py --resume"
    if args.play:
        print("Your keys are recorded. Q saves. To start the moment over, run this same command again.")
        print(f"To go on with your game later: {resume}")
        return open_game(got.folder.resolve())
    print(f"To play it: {resume}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
