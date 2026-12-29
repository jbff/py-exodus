"""The clue table: every fact there is to learn, and the lines that tell it.

All of it is data (``assets/data/clues.json``), its one home. A line is read
as a player reads it: upper case, with runs of white space as one space, so
a line the log broke over two still matches.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from py_exodus.assets import AssetManager

_DATA = json.loads(AssetManager().resolve_path("data", "clues.json").read_text(encoding="utf-8"))

#: Every fact, with its short note for the Book, in the table's order.
NOTES: dict[str, str] = dict(_DATA["facts"])
FACTS: tuple[str, ...] = tuple(NOTES)
#: A fragment of a line as the game shows it, and the facts it carries.
CLUES: tuple[tuple[str, tuple[str, ...]], ...] = tuple((frag, tuple(facts)) for frag, facts in _DATA["clues"])
#: The facts that, all known, send the party somewhere, the place by its name on Sosaria
#: (assets.MAP_NAME_TO_ID), and the kind of spot (book.SPOT_KINDS) it finds out about there.
SENDS: tuple[tuple[tuple[str, ...], str, str], ...] = tuple((tuple(facts), name, kind) for facts, name, kind in _DATA["sends"])

_WS = re.compile(r"\s+")


def _plain(text: str) -> str:
    return _WS.sub(" ", text.upper()).strip()


_READ = tuple((_plain(frag), frag, facts) for frag, facts in CLUES)


def read(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """Each fragment of the table found in ``text``, with its facts, in the
    table's order."""
    return list(_read(text))


@lru_cache(maxsize=64)
def _read(text: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The same text is read at every look until the next key, so what it
    says is kept: it hangs on the text and the table alone."""
    plain = _plain(text)
    return tuple((frag, facts) for norm, frag, facts in _READ if norm in plain)
