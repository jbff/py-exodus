"""What if you left Britain, and this was waiting outside?

    uv run python examples/ambush.py
    uv run python examples/ambush.py 1.0

Autoplay 2.0 (or 1.0) fights it out, and plays on if the party lives. Esc closes it.
"""
import sys

from headless import Game

from py_exodus.ap2_controller import Ap2Controller
from py_exodus.autoplay.controller import AutoPlayController

game = Game(seed=4, at=(46, 22), window=True)
for m in game.party.members:
    m.level, m.hp, m.max_hp, m.food = 25, 2550, 2550, 500

# A ring of monsters, three squares out.
ring = [(x, y) for x in range(-3, 4) for y in range(-3, 4) if 3 in (abs(x), abs(y))]
kinds = ["dragon", "balron", "daemon", "giant", "skeleton", "orc"]
for i, (x, y) in enumerate(ring):
    kind = kinds[i % len(kinds)]
    game.screen.creatures.append(
        {"name": kind.title(), "tile_name": kind, "tile": kind, "x": 46 + x, "y": 22 + y})
game.show(2)

# Now let autoplay deal with it.
autoplay = (AutoPlayController if "1.0" in sys.argv else Ap2Controller)(enabled=True, step_interval=0.12)
game.sm.autoplay_controller, game.sm.autoplay_enabled = autoplay, True
while not game.party.is_party_dead():
    autoplay.update(1 / 30, game.sm)
    game.wait(1 / 30)
    game.show(1 / 30)
