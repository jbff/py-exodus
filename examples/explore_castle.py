"""A one-off question, answered by a small simulation: how much longer is the
way through the Castle of Death for a party that has never seen it?

    uv run python examples/explore_castle.py

To see it happen, run examples/watch_castle.py.

It uses the game's own map and line of sight, with no monsters about. One
party knows the way. The others see only what is in view, and head for the
nearest place they can't see past.
"""
import random
import statistics
from collections import deque

from headless import Game

from py_exodus.constants import Transport
from py_exodus.screens.overworld import can_move_to
from py_exodus.world.field_of_view import compute_fov
from py_exodus.world.loader import load_map

PANELS = {(30, 12), (31, 12), (32, 12), (33, 12)}  # where the four Cards go
STEPS = [(0, -1), (0, 1), (-1, 0), (1, 0)]

game = Game()
for m in game.party.members:
    m.marks = [1, 1, 1, 1]  # Fire for the lava, Force for the fields
castle = load_map(2, game.sm.asset_mgr)
castle.npcs = []
gate = next(p for p in load_map(0, game.sm.asset_mgr).portals if p.dest_map_id == 2)
start = (gate.start_x, gate.start_y)


def beside(square):
    for dx, dy in STEPS:
        x, y = square[0] + dx, square[1] + dy
        if 0 < x < castle.width - 1 and 0 < y < castle.height - 1:  # the edge is the way out
            yield x, y


OPEN = {
    (x, y)
    for x in range(castle.width)
    for y in range(castle.height)
    if can_move_to(castle, x, y, Transport.FOOT, party=game.party)
}


def way(here, wanted, known=None):
    """The shortest way over known squares to one that ``wanted`` accepts."""
    came, queue = {here: None}, deque([here])
    while queue:
        square = queue.popleft()
        if square != here and wanted(square):
            path = []
            while square != here:
                path.append(square)
                square = came[square]
            return path[::-1]
        for n in beside(square):
            if n not in came and n in OPEN and (known is None or n in known):
                came[n] = square
                queue.append(n)
    return None


def explorer(seed):
    """A party that knows only what it has seen, one step at a time: each
    step's square, every square seen so far, and the way it means to go."""
    dice, here, known = random.Random(seed), start, set()
    while here not in PANELS:
        known |= compute_fov(castle, *here)
        path = way(here, PANELS.__contains__, known)
        if path is None:
            dice.shuffle(STEPS)  # equal choices fall by the dice
            path = way(here, lambda s: any(n not in known for n in beside(s)), known)
        if path is None:
            raise RuntimeError("nowhere left to look")
        yield here, known, path
        here = path[0]


if __name__ == "__main__":
    print("knows the way:", len(way(start, PANELS.__contains__)), "steps")
    walks = [sum(1 for _ in explorer(seed)) for seed in range(20)]
    print(f"exploring: {min(walks)} to {max(walks)} steps, median {statistics.median(walks):.0f} (20 tries)")
