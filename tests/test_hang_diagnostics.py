"""A frozen traced run leaves evidence (user 2026-12-02: a run froze and
was killed; its trace was cut mid-line with no stack)."""
from __future__ import annotations

import time

from py_exodus.hangwatch import HangWatch


def test_a_freeze_writes_the_stacks(tmp_path):
    w = HangWatch(tmp_path, timeout=0.3)
    w.beat()
    time.sleep(0.8)  # no beats: frozen
    w.close()
    text = w.path.read_text()
    assert "test_a_freeze_writes_the_stacks" in text


def test_a_clean_run_leaves_no_hang_file(tmp_path):
    w = HangWatch(tmp_path, timeout=5)
    for _ in range(3):
        w.beat()
    w.close()
    assert not list(tmp_path.glob("hang_*.txt"))
