"""Watch explore_castle.py's explorer find its way through the Castle of Death.

    uv run python examples/watch_castle.py             the map, in the terminal
    uv run python examples/watch_castle.py --window    the game itself, in a window

In the terminal, the map fills in as the party sees it, with what it is doing
underneath. In the window it is the real game: the explorer picks each step
and presses the arrow key for it. The castle's monsters are taken out, so
nothing interrupts the walk.
"""
import argparse
import sys
import time

from explore_castle import OPEN, PANELS, castle, explorer, gate
from headless import Game

ap = argparse.ArgumentParser()
ap.add_argument("--window", action="store_true", help="show the game itself")
ap.add_argument("--seed", type=int, default=0, help="another seed takes another way")
ap.add_argument("--delay", type=float, default=0.05, help="seconds a step")
args = ap.parse_args()

KEYS = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}
COLOURS = {"lava": (205, 70, 20), "energy_field": (70, 90, 230), "water": (25, 45, 110),
           "grass": (45, 100, 45), "floor": (105, 100, 95), "locked_door": (150, 100, 40)}
WALL, UNSEEN, TRAIL, PARTY, GOAL = (165, 155, 145), (12, 12, 16), (225, 190, 70), (255, 255, 255), (80, 255, 120)


def doing(step, here, known, path):
    """What the party is doing, in words."""
    seen = 100 * len(known & OPEN) / len(OPEN)
    aim = "it sees the panels! Going to" if path[-1] in PANELS else "to the edge of what it has seen, at"
    return f"step {step:>3}  at {here}  seen {seen:2.0f}% of the floor  {aim} {path[-1]}"


def colour(square, here, known, trail, goal):
    if square == here:
        return PARTY
    if square == goal:
        return GOAL
    if square in trail:
        return TRAIL
    if square not in known:
        return UNSEEN
    return COLOURS.get(castle.get_tile(*square).name, WALL)


def draw(here, known, trail, goal):
    """The whole castle, two squares to a character: the upper half and the lower."""
    lines = []
    for y in range(0, castle.height, 2):
        line = ""
        for x in range(castle.width):
            top, low = (colour((x, y + n), here, known, trail, goal) for n in (0, 1))
            line += "\x1b[38;2;{};{};{}m\x1b[48;2;{};{};{}m▀".format(*top, *low)
        lines.append(line + "\x1b[0m")
    return "\n".join(lines)


game = None
if args.window:
    game = Game(window=True, at=(gate.x, gate.y))
    for m in game.party.members:
        m.marks = [1, 1, 1, 1]
        m.hp = m.max_hp = 2550  # the castle throws fireballs
    game.press("e")
    game.screen.game_map.npcs.clear()

terminal = sys.stdout.isatty() and not args.window
if terminal:
    print("\x1b[2J\x1b[?25l", end="")  # a clean page, no cursor
trail, goal, step = set(), None, 0
try:
    for step, (here, known, path) in enumerate(explorer(args.seed), start=1):
        if terminal:
            print("\x1b[H" + draw(here, known, trail, path[-1]))
            print("\n" + doing(step, here, known, path) + "\x1b[K", flush=True)
            time.sleep(args.delay)
        elif path[-1] != goal:  # a line whenever it changes its mind
            print(doing(step, here, known, path), flush=True)
        trail.add(here)
        goal = path[-1]
        if game:
            game.show(args.delay)
            game.press(KEYS[path[0][0] - here[0], path[0][1] - here[1]])
            if game.where()[1:] != path[0]:
                raise RuntimeError(f"the game stopped the party at {game.where()}")
    print(f"It reached the panels in {step} steps.")
    if game:
        game.show(3 if args.delay else 0)
except KeyboardInterrupt:
    pass
finally:
    if terminal:
        print("\x1b[?25h", end="")
