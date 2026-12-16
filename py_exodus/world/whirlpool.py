"""Sosaria's one whirlpool."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Whirlpool:
    """Where it is and how it drifts: LairWare's WhirlX, WhirlY, WhirlDX and
    WhirlDY, kept and saved apart from the monsters (UltimaMisc.c:844-847,
    913-917). It starts where the Sosaria resource (MAPS 420) has it."""

    x: int = 47
    y: int = 17
    dx: int = 1
    dy: int = 1

    @property
    def pos(self) -> tuple[int, int]:
        return self.x, self.y

    def send_away(self) -> None:
        """GoWhirlPool's parking place once it has taken a ship
        (UltimaMain.c:3047-3048), so it doesn't take the next at once."""
        self.x, self.y = 2, 62

    def to_dict(self) -> dict[str, int]:
        return asdict(self)

    def sprite(self) -> dict[str, Any]:
        """It as the map views draw a creature."""
        return {
            "name": "Whirlpool", "tile_name": "whirlpool", "tile": "whirlpool",
            "x": self.x, "y": self.y, "dir": [self.dx, self.dy],
        }
