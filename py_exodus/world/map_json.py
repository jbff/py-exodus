"""Reads and checks the map files in ``assets/maps/``.

What happens to a map at load (tile remaps, leaving out empty townspeople)
is the loader's and ``map_build``'s work.
"""
from __future__ import annotations

import json
from pathlib import Path


def read_map_struct(path: Path, *fields: str) -> dict:
    """Read a JSON map file, which must have ``tiles`` and ``fields``.

    Raises FileNotFoundError if the path is missing, ValueError if a field is.
    """
    if not path.exists():
        raise FileNotFoundError(f"Map JSON not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        struct = json.load(f)

    if not isinstance(struct, dict):
        raise ValueError(f"Invalid map JSON (expected an object): {path}")
    for field in ("tiles", *fields):
        if field not in struct:
            raise ValueError(f"Map JSON {path.name} is missing required field {field}")
    return struct
