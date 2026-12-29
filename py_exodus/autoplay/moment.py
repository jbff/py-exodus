"""Play this moment: take a seed over where autoplay got into trouble.

Plays a seed headless, as the batch does, to a decision point (the first
death, or ``--step N``), and saves the game there in a folder of its own,
never the player's. ``--play`` then opens the game on that folder: Journey
Onward starts from the moment, and the game is recorded (your keys) in the
folder's ``traces``. Run it again to start the same moment over, or with
``--resume`` alone to go on with the last one played.

    uv run python -m py_exodus.autoplay.moment --seed 43290 --discovery --play
    uv run python -m py_exodus.autoplay.moment --resume

A save resumes on Sosaria, so the moment is the first turn at or after the
decision point with the party on the surface, out of combat.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

#: The environment as given: importing the batch sets SDL's dummy drivers (no
#: window, no sound), which the game opened by ``--play`` must not inherit.
_ENV = dict(os.environ)

from py_exodus.autoplay.batch import run_seed  # noqa: E402


def game_env(folder: Path | str) -> dict[str, str]:
    """The environment to open the game in, on the save in ``folder``."""
    return {**_ENV, "PY_EXODUS_SAVE_DIR": str(folder)}


def trace_flags(folder: Path) -> list[str]:
    """The flags that record the game opened, in the moment's own folder."""
    return ["--trace", "--trace-dir", str(folder / "traces")]


def _on_the_surface(sm) -> bool:
    """The party stands on Sosaria with a command to give."""
    from py_exodus.screens.overworld import OverworldScreen

    screen = sm.current_screen
    return (
        type(screen) is OverworldScreen
        and str(screen.map_id) == "0"
        and not getattr(screen.text_log, "is_waiting_for_input", False)
    )


def make_moment(
    seed: int,
    out_dir: Path | str,
    *,
    step: int | None = None,
    max_steps: int = 200_000,
    **party_args: Any,
) -> dict[str, Any] | None:
    """Save seed ``seed``'s game at the moment, in a folder under
    ``out_dir``; None when the game ended before there was one.
    ``party_args`` are ``batch.run_seed``'s (the party, ``discovery``)."""
    from py_exodus.paths import PARTY_FILE, save_dir
    from py_exodus.save_system import SaveSystem
    from py_exodus.settings import SETTINGS_FILE, load_settings, save_settings

    out = Path(out_dir)
    if out.resolve() == save_dir().resolve():
        raise ValueError(f"{out} is the game's own save folder: give another")
    settings = load_settings()  # the player's look and sound
    found: dict[str, Any] = {}

    def stop_at(sm, steps: int) -> bool:
        party = getattr(sm.current_screen, "party", None)
        if party is None:
            return False
        if not found.get("due"):
            found["due"] = steps >= step if step is not None else any(
                m.is_disabled() for m in party.members
            )
        if not (found["due"] and _on_the_surface(sm)):
            return False
        screen = sm.current_screen
        folder = out / f"{seed}-{steps}"
        SaveSystem.save_game(
            party, folder / PARTY_FILE,
            extra={"overworld": screen.world_block()},
        )
        found.update(folder=folder, step=steps, moves=party.moves, gold=party.gold, members=[
            f"{m.name} (level {m.level}, HP {m.hp}/{m.max_hp}, food {m.food}, {m.status.value})"
            for m in party.members
        ])
        return True

    run_seed(seed, out, max_steps=max_steps, stop_at=stop_at, **party_args)
    if "folder" not in found:
        return None
    settings["autoplay_mode"] = "discovery" if party_args.get("discovery") else "walkthrough"
    save_settings(settings, found["folder"] / SETTINGS_FILE)
    del found["due"]
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--resume", action="store_true", help="open the last moment again, as its game was left")
    ap.add_argument("--step", type=int, default=None, help="the moment: this autoplay step (default: the first death)")
    ap.add_argument("--max-steps", type=int, default=200_000, help="give up looking after this many steps")
    ap.add_argument("--out-dir", type=Path, default=Path("traces/moments"))
    ap.add_argument("--party-file", type=Path, default=None, help="load starting 4-member roster JSON")
    ap.add_argument("--random-party", action="store_true", help="the batch's sensible random party for the seed")
    ap.add_argument("--truly-random-party", action="store_true", help="the batch's fully random party for the seed")
    ap.add_argument("--discovery", action="store_true", help="play in discovery mode")
    ap.add_argument("--play", action="store_true", help="open the game on it at once")
    args = ap.parse_args(argv)

    if args.resume:
        saves = sorted(args.out_dir.glob("*/party.json"), key=lambda p: p.stat().st_mtime)
        if not saves:
            print("No moment to go on with.")
            return 1
        return _open_game(saves[-1].parent.resolve())
    if args.seed is None:
        ap.error("--seed or --resume is needed")
    print(f"Playing seed {args.seed} to the moment...", flush=True)
    got = make_moment(
        args.seed, args.out_dir, step=args.step, max_steps=args.max_steps,
        party_file=args.party_file, random_party=args.random_party,
        truly_random_party=args.truly_random_party, discovery=args.discovery,
    )
    if got is None:
        print("The game ended, or ran out of steps, before the moment came.")
        return 1
    folder = got["folder"].resolve()
    print(f"Step {got['step']}, {got['moves']} moves, {got['gold']} gold:")
    for line in got["members"]:
        print(f"  {line}")
    print(f"Stopped {'at the step asked for' if args.step is not None else 'after the first death'}, "
          "with the party on the surface, and saved there.")
    resume = "uv run python -m py_exodus.autoplay.moment --resume"
    if args.play:
        print("Your keys are recorded. Q saves. To start the moment over, run this same command again.")
        print(f"To go on with your game later: {resume}")
        return _open_game(folder)
    print(f"To play it: {resume}")
    return 0


def _open_game(folder: Path) -> int:
    print(f"Opening {folder.name}: choose Journey Onward in the game's window.", flush=True)
    command = [sys.executable, "-m", "py_exodus", "--autoplay-version", "1.0"]
    return subprocess.run(command + trace_flags(folder), env=game_env(folder)).returncode


if __name__ == "__main__":
    raise SystemExit(main())
