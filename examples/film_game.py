"""Film a whole game, or any part of one, as autoplay plays it.

    uv run python examples/film_game.py 7 game.mp4 --from 5000 --to 6000
    uv run python examples/film_game.py 7 start.mp4 --to 300 --speed 4
    uv run python examples/film_game.py 7 old.mp4 --autoplay 1.0 --to 300

The seed and the party choose the game, as they do for a batch, so you can film
exactly what a batch told you about. --from and --to count as that autoplay's
batches do: the game's turns for Autoplay 2.0 (scripts/ap2_batch.py), the
trace's own steps for Autoplay 1.0 (py_exodus.autoplay.batch).
It opens no window. It needs ffmpeg.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PY_EXODUS_SAVE_DIR"] = tempfile.mkdtemp(prefix="py-exodus-")

import headless  # noqa: E402, F401  (finds the game)
import pygame  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("seed", type=int)
ap.add_argument("out", help="the film, such as game.mp4")
ap.add_argument("--autoplay", choices=("2.0", "1.0"), default="2.0", help="which autoplay plays (2.0)")
ap.add_argument("--from", dest="first", type=int, default=0, metavar="N", help="start filming at this turn (1.0: step)")
ap.add_argument("--to", type=int, default=200_000, metavar="N", help="stop here (the game's end, if you leave it out)")
ap.add_argument("--speed", type=int, default=1, help="4 is four times as fast")
party = ap.add_mutually_exclusive_group()
party.add_argument("--party-file", help="Autoplay 1.0 only")
party.add_argument("--random-party", action="store_true")
party.add_argument("--truly-random-party", action="store_true", help="Autoplay 1.0 only")
ap.add_argument("--discovery", action="store_true", help="autoplay knows only what it has seen")
args = ap.parse_args()
if args.autoplay == "2.0" and (args.party_file or args.truly_random_party):
    ap.error("--party-file and --truly-random-party are for --autoplay 1.0")

SIZE = 960, 720
FPS = 30
KEY_TIME = 0.08  # seconds a key of Autoplay 2.0's stays on film: the game's own pace
picture = pygame.Surface(SIZE)
film = subprocess.Popen(
    ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*SIZE), "-r", str(FPS),
     "-i", "-", "-pix_fmt", "yuv420p", args.out],
    stdin=subprocess.PIPE,
)
due = 0.0  # the film's frames still to write
written = 0


def shoot(sm, seconds: float) -> None:
    """The game as it stands, on film for this long."""
    global due, written
    due += seconds * FPS / args.speed
    if due >= 1:
        sm.render(picture)
        frame = pygame.image.tobytes(picture, "RGB")
        while due >= 1:
            film.stdin.write(frame)
            due, written = due - 1, written + 1


def play_2() -> str:
    """Its batches press a key a frame; the film gives each key its time."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import watch_ap2

    def shown(sm, pressed: bool) -> None:
        if sm.current_screen.party.moves < args.first:
            return
        sm.autoplay_controller = SimpleNamespace(discovery=args.discovery)  # the panel names the mode
        shoot(sm, KEY_TIME if pressed else watch_ap2.FRAME)

    how = ["--win", "--turns", str(args.to), "--party", "randomish" if args.random_party else "standard"]
    how += ["--discovery"] * args.discovery
    game = watch_ap2.opening(args.seed, watch_ap2.arguments(how), watch_ap2.load_assets(), shown)
    ends = {"reached": "WON", "dead": "WIPED", "neither": "STOPPED"}
    return f"{ends[game.end]}@{game.turns}"


def play_1() -> str:
    from py_exodus.autoplay.batch import FRAME_DT, run_seed

    def watch(sm, step: int) -> bool:
        """The batch runner asks this 60 times a second of the game's time: stop here?"""
        if step >= args.first:
            shoot(sm, FRAME_DT)
        return step >= args.to

    return run_seed(
        args.seed, tempfile.mkdtemp(), party_file=args.party_file, random_party=args.random_party,
        truly_random_party=args.truly_random_party, discovery=args.discovery, stop_at=watch,
    )["outcome"]


end = play_2() if args.autoplay == "2.0" else play_1()
film.stdin.close()
film.wait()
print(f"{args.out}: {written / FPS:.0f} seconds. The game: {end}")
