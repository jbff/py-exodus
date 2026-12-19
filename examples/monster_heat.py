"""An experiment: where do Sosaria's wandering monsters get stuck?

    uv run python examples/monster_heat.py --runs 20000 --picture heat.png

The game keeps a wandering monster until it dies, 32 at most, and each one
walks straight at the party until water or mountains stop it. So they pile
up, and where depends on where the party is. Each run puts the party on a
square of the mainland, standing or walking about, lets the game spawn and
move its monsters for a few hundred turns, and notes every monster that can
no longer step: land monsters, pirates and the other sea monsters apart.

The spawning and the stepping are the game's own: every turn is one call of
the Sosaria screen's turn of the monsters. Three things are set aside: a
monster that reaches the party is taken off with no fight (the game's
NOFIGHT cheat), nobody shoots, and the party is put on its square with no
key pressed, so no food is eaten and the moons stand still.

It prints the map with the piles on it (0 to 9, the hottest square a 9),
how well two halves of the runs agree, and for each hunting circuit of
assets/data/hunting_circuits.json how many stuck monsters its walk brings
on screen, and the circuits on the map. ``--picture`` saves the map as a PNG: red for land monsters,
yellow for pirates, blue for the other sea monsters.
"""
from __future__ import annotations

import argparse
import math
import multiprocessing
import os
import random
from collections import Counter, deque
from pathlib import Path

from headless import Game

from py_exodus import debug
from py_exodus.constants import SIZE, VIEWPORT_TILES, Transport
from py_exodus.screens.overworld import can_move_to
from py_exodus.world.grounds import Circuit, circuits
from py_exodus.world.monster_step import SEA_KINDS

Square = tuple[int, int]
LAYERS = ("land", "pirates", "sea")
START = (44, 20)  # where a new party stands: the mainland is what it can walk to
BLOCK = 8  # the party's place is kept by blocks of this many squares
VIEW = VIEWPORT_TILES // 2  # squares on screen each way from the party
BESIDE = ((0, -1), (-1, 0), (1, 0), (0, 1))
PAINT = {"land": (255, 40, 40), "pirates": (255, 230, 40), "sea": (60, 140, 255)}
GLYPHS = {"water": "~", "grass": ".", "brush": ",", "forest": "&", "mountains": "^"}


def sosaria(level: int = 5) -> Game:
    """The game on Sosaria with monsters that only spawn and step. The
    party's level decides which types the game lets wander."""
    game = Game(seed=0)
    for m in game.party.members:
        m.level = level
    debug.CHEATS.nofight = True
    game.screen._lw_monster_shoot = lambda c: None
    return game


def mainland(game: Game) -> dict[Square, list[Square]]:
    """Every square a party on foot can walk to from ``START``, each with
    the squares a step leads to (the game's own rule)."""
    gmap = game.screen.game_map
    steps: dict[Square, list[Square]] = {START: []}
    queue = deque([START])
    while queue:
        x, y = queue.popleft()
        for dx, dy in BESIDE:
            to = ((x + dx) % SIZE, (y + dy) % SIZE)
            if can_move_to(gmap, *to, transport=Transport.FOOT):
                steps[x, y].append(to)
                if to not in steps:
                    steps[to] = []
                    queue.append(to)
    return steps


def ways(steps: dict[Square, list[Square]], goal: Square) -> dict[Square, Square]:
    """From every square, the next one on a shortest walk to ``goal``."""
    to, queue = {goal: goal}, deque([goal])
    while queue:
        at = queue.popleft()
        for beside in steps[at]:
            if beside not in to:
                to[beside] = at
                queue.append(beside)
    return to


def walk(steps: dict[Square, list[Square]], waypoints: list[Square]) -> list[Square]:
    """The squares of a closed walk by ``waypoints``, in order, and back."""
    loop: list[Square] = []
    for a, b in zip(waypoints, waypoints[1:] + waypoints[:1]):
        to = ways(steps, b)
        while a != b:
            a = to[a]
            loop.append(a)
    return loop


def stuck(game: Game) -> list[tuple[str, Square]]:
    """The monsters that can't step now, by the game's own step: the layer
    of each and its square."""
    screen = game.screen
    gmap = screen.game_map
    found = []
    for c in screen.creatures:
        kind = str(c["tile_name"]).lower()
        if screen._lw_monster_step(c, screen.asset_mgr.get_creature(kind), gmap.width, gmap.height) is None:
            layer = "pirates" if kind == "pirate" else "sea" if kind in SEA_KINDS else "land"
            found.append((layer, (c["x"], c["y"])))
    return found


def runs(job: tuple[int, int, int, int]) -> tuple[Counter, Counter]:
    """So many runs: a count by (layer, the party's block, the monster's
    square), and the runs by the party's block. The party's place is where
    it stood at the end."""
    seed, count, turns, level = job
    game = sosaria(level)
    screen, party = game.screen, game.party
    steps = mainland(game)
    land = sorted(steps)
    dice = random.Random(seed)
    random.seed(seed)  # the game's own dice
    hubs = dice.sample(land, min(48, len(land)))
    toward = {hub: ways(steps, hub) for hub in hubs}
    piles: Counter = Counter()
    ended: Counter = Counter()
    for run in range(count):
        screen.creatures = []
        at, hub = dice.choice(land), dice.choice(hubs)
        for _ in range(turns):
            if run % 2:  # every other run walks about, from hub to hub
                if at == hub:
                    hub = dice.choice(hubs)
                to = toward[hub][at]
                if not any((c["x"], c["y"]) == to for c in screen.creatures):
                    at = to
            party.x, party.y = at
            screen._update_creatures()
        block = (at[0] // BLOCK, at[1] // BLOCK)
        ended[block] += 1
        for layer, square in stuck(game):
            piles[layer, block, square] += 1
    return piles, ended


def simulate(count: int, turns: int, seed: int, workers: int, level: int = 5) -> tuple[Counter, Counter, float]:
    """All the runs, on ``workers`` cores: the piles, the runs by block,
    and how well the land piles of two halves of the runs agree (1: the
    same map)."""
    jobs = max(2, 2 * workers)
    each = max(1, count // jobs)
    todo = [(seed + i, each, turns, level) for i in range(jobs)]
    with multiprocessing.Pool(workers) if workers > 1 else _Inline() as pool:
        done = list(pool.map(runs, todo))
    piles: Counter = Counter()
    ended: Counter = Counter()
    halves = (Counter(), Counter())
    for i, (some, blocks) in enumerate(done):
        piles += some
        ended += blocks
        halves[i % 2].update(layer_of(some, "land"))
    return piles, ended, _agree(*halves)


class _Inline:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    map = staticmethod(lambda f, jobs: map(f, jobs))


def _agree(a: Counter, b: Counter) -> float:
    squares = sorted(set(a) | set(b))
    if len(squares) < 2:
        return 0.0
    ma, mb = sum(a.values()) / len(squares), sum(b.values()) / len(squares)
    cov = sum((a[s] - ma) * (b[s] - mb) for s in squares)
    va, vb = sum((a[s] - ma) ** 2 for s in squares), sum((b[s] - mb) ** 2 for s in squares)
    return cov / math.sqrt(va * vb) if va and vb else 0.0


def layer_of(piles: Counter, layer: str, blocks: set[Square] | None = None) -> Counter:
    """The piles of one layer by square; with ``blocks``, only of the runs
    whose party ended in one of them."""
    out: Counter = Counter()
    for (name, block, square), n in piles.items():
        if name == layer and (blocks is None or block in blocks):
            out[square] += n
    return out


def blocks_of(squares: list[Square]) -> set[Square]:
    return {(x // BLOCK, y // BLOCK) for x, y in squares}


def seen(heat: Counter, loop: list[Square], per: int) -> float:
    """Stuck monsters a run that the walk of ``loop`` brings on screen, for
    each 100 steps of it. ``per``: the runs ``heat`` was counted over."""
    on_screen = {
        ((x + dx) % SIZE, (y + dy) % SIZE)
        for x, y in loop for dx in range(-VIEW, VIEW + 1) for dy in range(-VIEW, VIEW + 1)
    }  # fmt: skip
    return 100 * sum(heat[s] for s in on_screen) / max(1, per) / max(1, len(loop))


def table(game: Game, piles: Counter, ended: Counter, loops: tuple[Circuit, ...] | None = None) -> list[str]:
    """A line a circuit: its length, the stuck land monsters its walk brings
    on screen per 100 steps over all the runs, the same over the runs whose
    party was by the first circuit (the default), and the pirates."""
    steps = mainland(game)
    loops = circuits() if loops is None else loops
    walks = {c.name: walk(steps, list(c.waypoints)) for c in loops}
    home = blocks_of(walks[loops[0].name])
    all_runs, home_runs = sum(ended.values()), sum(ended[b] for b in home)
    land, at_home, pirates = layer_of(piles, "land"), layer_of(piles, "land", home), layer_of(piles, "pirates")
    out = [f"{'circuit':<18} {'steps':>5} {'stuck seen/100':>14} {'from the default':>16} {'pirates/100':>11}"]
    for c in loops:
        loop = walks[c.name]
        out.append(
            f"{c.name:<18} {len(loop):>5} {seen(land, loop, all_runs):>14.2f} "
            f"{seen(at_home, loop, home_runs):>16.2f} {seen(pirates, loop, all_runs):>11.2f}"
        )
    return out


def text_map(game: Game, heat: Counter, marks: dict[Square, str] | None = None) -> list[str]:
    """Sosaria as text, the piles as 0 to 9 on a log scale (the hottest
    square a 9; under a hundredth of it, the land shows)."""
    gmap = game.screen.game_map
    gates = {(p.x, p.y) for p in gmap.portals}
    top = max(heat.values(), default=1)
    rows = ["    " + "".join(str(x // 10) for x in range(SIZE)), "    " + "".join(str(x % 10) for x in range(SIZE))]
    for y in range(SIZE):
        row = ""
        for x in range(SIZE):
            n = heat[x, y]
            if marks and (x, y) in marks:
                row += marks[x, y]
            elif (x, y) in gates:
                row += "T"
            elif n * 100 >= top:
                row += str(min(9, int(10 * math.log(n * 100 / top) / math.log(100))))
            else:
                row += GLYPHS.get(str(gmap.get_tile(x, y).name).lower(), "#")
        rows.append(f"{y:>3} {row}")
    return rows


def picture(game: Game, piles: Counter, path: Path, tile: int = 16) -> None:
    """Sosaria's tiles, dimmed, with the piles over them."""
    import pygame

    gmap, tiles = game.screen.game_map, game.screen.asset_mgr.tiles
    image = pygame.Surface((SIZE * tile, SIZE * tile))
    for y in range(SIZE):
        for x in range(SIZE):
            frames = tiles[gmap.get_tile(x, y).name]
            image.blit(pygame.transform.scale(frames[0], (tile, tile)), (x * tile, y * tile))
    dim = pygame.Surface(image.get_size())
    dim.set_alpha(150)
    image.blit(dim, (0, 0))
    for layer in LAYERS:
        heat = layer_of(piles, layer)
        top = max(heat.values(), default=1)
        for (x, y), n in heat.items():
            if n * 100 >= top:
                spot = pygame.Surface((tile, tile))
                spot.fill(PAINT[layer])
                spot.set_alpha(int(60 + 195 * math.log(n * 100 / top) / math.log(100)))
                image.blit(spot, (x * tile, y * tile))
    pygame.image.save(image, str(path))


def main(given: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=20000)
    ap.add_argument("--turns", type=int, default=300, help="turns a run (300)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--level", type=int, default=5, help="the party's level: which types wander (5)")
    ap.add_argument("--picture", type=Path, help="save the heat map as a PNG here")
    args = ap.parse_args(given)

    piles, ended, agree = simulate(args.runs, args.turns, args.seed, args.workers, args.level)
    game = sosaria(args.level)
    total = sum(ended.values())
    for layer in LAYERS:
        heat = layer_of(piles, layer)
        print(f"\n{layer}: {sum(heat.values()) / total:.2f} stuck a run of {args.turns} turns")
        print("\n".join(text_map(game, heat)))
    print(f"\n{total:,} runs; two halves of them agree to {agree:.3f} (1: the same map)")
    print("\n".join(table(game, piles, ended)))
    steps = mainland(game)
    marks = {at: c.name[0] for c in circuits() for at in walk(steps, list(c.waypoints))}
    print("\nthe circuits, each by its first letter")
    print("\n".join(text_map(game, Counter(), marks)))
    if args.picture:
        picture(game, piles, args.picture)
        print(f"picture: {args.picture}")


if __name__ == "__main__":
    main()
