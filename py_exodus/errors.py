"""Errors the game survives but must not hide (user 2026-12-09)."""
from __future__ import annotations

import sys
import traceback


def report(what: str) -> None:
    """Print ``py-exodus: <what>`` and the error being handled to stderr."""
    print(f"py-exodus: {what}", file=sys.stderr)
    traceback.print_exc()
