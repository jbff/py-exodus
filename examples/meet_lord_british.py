"""Set a scene and play it key by key: a Thief with 450 experience asks Lord
British for levels.

    uv run python examples/meet_lord_british.py
"""
from headless import Game

game = Game(seed=1)
thief = game.party.members[0]
thief.exp = 450  # the scene: enough for level 5, and not a step of hunting

game.party.x, game.party.y = 45, 18  # on the castle's own square
game.press("e")
print("inside:", game.where())

# Put the party a step below the throne, to spare the walk.
castle = game.screen
lord = next(n for n in castle.game_map.npcs if n.tile_index == 19)
castle.avatar_x, castle.avatar_y = lord.x, lord.y + 1
game.said()

for _ in range(6):
    before = thief.level
    game.press("t", "1", "up")  # Talk, member 1, north
    print(f"level {before} -> {thief.level}   ", " / ".join(game.said()[-2:]))
