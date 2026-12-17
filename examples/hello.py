"""Write on the world, in lava.

    uv run python examples/hello.py
"""
from headless import Game

FONT = {"H": "101 101 111 101 101", "E": "111 100 110 100 111", "L": "100 100 100 100 111",
        "O": "111 101 101 101 111", "W": "10001 10001 10101 10101 01010", "R": "110 101 110 101 101",
        "D": "110 101 101 101 110", " ": "0 0 0 0 0"}

game = Game(seed=1, at=(5, 22), window=True)
world, tile = game.screen.game_map, game.sm.asset_mgr.get_tile_by_name
game.screen.creatures.clear()
for x in range(64):
    for y in range(12, 30):
        world.set_tile(x, y, tile("grass"))

x = 5
for letter in "HELLO WORLD":
    rows = FONT[letter].split()
    for y, row in enumerate(rows):
        for dx, dot in enumerate(row):
            if dot == "1":
                world.set_tile(x + dx, 17 + y, tile("lava"))
                game.show(0.04)
    x += len(rows[0]) + 1
    for _ in range(len(rows[0]) + 1):
        game.press("right")
        game.show(0.05)
game.show(2)
