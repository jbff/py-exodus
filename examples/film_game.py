"""Film a whole game, or any part of one, as autoplay plays it.

    uv run python examples/film_game.py 7 game.mp4 --from 5000 --to 6000
    uv run python examples/film_game.py 7 start.mp4 --to 300 --speed 4

The seed and the party choose the game, as they do for a batch, so you can film
exactly what a trace told you about: --from and --to are the trace's own steps.
It opens no window. It needs ffmpeg.
"""
import argparse
import os
import subprocess
import tempfile

os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PY_EXODUS_SAVE_DIR"] = tempfile.mkdtemp(prefix="py-exodus-")

import headless  # noqa: E402, F401  (finds the game)
import pygame  # noqa: E402

from py_exodus.autoplay.batch import run_seed  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("seed", type=int)
ap.add_argument("out", help="the film, such as game.mp4")
ap.add_argument("--from", dest="first", type=int, default=0, metavar="STEP", help="start filming here")
ap.add_argument("--to", type=int, default=200_000, metavar="STEP", help="stop here (the game's end, if you leave it out)")
ap.add_argument("--speed", type=int, default=1, help="4 is four times as fast")
party = ap.add_mutually_exclusive_group()
party.add_argument("--party-file")
party.add_argument("--random-party", action="store_true")
party.add_argument("--truly-random-party", action="store_true")
ap.add_argument("--discovery", action="store_true", help="autoplay knows only what it has seen")
args = ap.parse_args()

SIZE = 960, 720
picture = pygame.Surface(SIZE)
film = subprocess.Popen(
    ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*SIZE), "-r", "30",
     "-i", "-", "-pix_fmt", "yuv420p", args.out],
    stdin=subprocess.PIPE,
)
frames = 0


def watch(sm, step: int) -> bool:
    """The batch runner asks this 60 times a second of the game's time: stop here?"""
    global frames
    if step >= args.first:
        frames += 1
        if frames % (2 * args.speed) == 0:
            sm.render(picture)
            film.stdin.write(pygame.image.tobytes(picture, "RGB"))
    return step >= args.to


end = run_seed(
    args.seed, tempfile.mkdtemp(), party_file=args.party_file, random_party=args.random_party,
    truly_random_party=args.truly_random_party, discovery=args.discovery, stop_at=watch,
)
film.stdin.close()
film.wait()
print(f"{args.out}: {frames // (2 * args.speed) / 30:.0f} seconds. The game: {end['outcome']}")
