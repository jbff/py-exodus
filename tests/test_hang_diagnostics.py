"""A frozen traced run leaves evidence (user 2026-12-02: a run froze and
was killed; its trace was cut mid-line with no stack)."""
from __future__ import annotations

import time

from py_exodus.hangwatch import HangWatch


def test_a_freeze_writes_the_stacks(tmp_path):
    w = HangWatch(tmp_path, timeout=0.3)
    w.beat()
    # No beats: frozen. Wait for the watch to write, not for a time.
    while w.path.stat().st_size == 0:
        time.sleep(0.05)
    w.close()
    text = w.path.read_text()
    assert "test_a_freeze_writes_the_stacks" in text


def test_a_clean_run_leaves_no_hang_file(tmp_path):
    w = HangWatch(tmp_path, timeout=3600)
    for _ in range(3):
        w.beat()
    w.close()
    assert not list(tmp_path.glob("hang_*.txt"))
