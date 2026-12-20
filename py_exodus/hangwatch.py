"""Freeze diagnostics for traced runs.

A frozen game writes no Python error: the window stops answering and the
desktop kills it. While a trace is on, the main loop calls ``beat()`` each
frame. If no beat comes for ``timeout`` seconds, faulthandler writes every
thread's stack to ``hang_<stamp>.txt`` beside the trace, again each
``timeout`` seconds while the freeze lasts, so a killed run still shows
where it stuck. A crash in C (a segfault) is written there too. The file is
removed on a clean exit when nothing was written.
"""
from __future__ import annotations

import faulthandler
import time
from pathlib import Path
from typing import IO

#: Seconds without a frame before the stacks are written.
HANG_TIMEOUT = 15.0
#: Re-arm the timer at most this often (seconds).
_REARM_EVERY = 1.0


class HangWatch:
    def __init__(self, out_dir: Path | str, timeout: float = HANG_TIMEOUT) -> None:
        self.out_dir = Path(out_dir)
        self.timeout = timeout
        self.path: Path | None = None
        self._file: IO[str] | None = None
        self._armed_at = 0.0
        self._failed = False

    def beat(self) -> None:
        """One frame went by: push the deadline back."""
        now = time.monotonic()
        if self._file is not None and now - self._armed_at < _REARM_EVERY:
            return
        if self._file is None:
            if self._failed:
                return
            # A folder that cannot be written (full disk, read-only) leaves
            # the watch off: a diagnostic never ends the game.
            try:
                self.out_dir.mkdir(parents=True, exist_ok=True)
                stamp = time.strftime("%Y%m%d-%H%M%S")
                self.path = self.out_dir / f"hang_{stamp}.txt"
                self._file = open(self.path, "w", encoding="utf-8")
            except OSError:
                self._failed = True
                self.path = None
                return
            faulthandler.enable(file=self._file, all_threads=True)
        faulthandler.dump_traceback_later(self.timeout, repeat=True, file=self._file)
        self._armed_at = now

    def close(self) -> None:
        if self._file is None:
            return
        faulthandler.cancel_dump_traceback_later()
        faulthandler.disable()
        try:
            self._file.close()
        except OSError:
            pass
        self._file = None
        if self.path is not None and self.path.exists() and self.path.stat().st_size == 0:
            self.path.unlink()
