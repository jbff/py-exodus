"""The clue table: every fact there is to learn, and the lines that tell it.

All of it is data (``assets/data/clues.json``), its one home. A line is read
as a player reads it: upper case, with runs of white space as one space, so
a line the log broke over two still matches.
"""
from __future__ import annotations

import json
import re

from py_exodus.assets import AssetManager

_DATA = json.loads(AssetManager().resolve_path("data", "clues.json").read_text(encoding="utf-8"))

#: Every fact, with its short note for the Book, in the table's order.
NOTES: dict[str, str] = dict(_DATA["facts"])
FACTS: tuple[str, ...] = tuple(NOTES)
#: A fragment of a line as the game shows it, and the facts it carries.
CLUES: tuple[tuple[str, tuple[str, ...]], ...] = tuple((frag, tuple(facts)) for frag, facts in _DATA["clues"])

_WS = re.compile(r"\s+")


def _plain(text: str) -> str:
    return _WS.sub(" ", text.upper()).strip()


_READ = tuple((_plain(frag), frag, facts) for frag, facts in CLUES)


def read(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """Each fragment of the table found in ``text``, with its facts, in the
    table's order."""
    plain = _plain(text)
    return [(frag, facts) for norm, frag, facts in _READ if norm in plain]
