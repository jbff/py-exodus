"""A frozen traced run leaves evidence (user 2026-12-02: a run froze and
was killed; its trace was cut mid-line with no stack)."""
from __future__ import annotations

import gzip
import json
import time

from py_exodus.autoplay.tracer import RunTracer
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


def test_the_trace_is_readable_while_the_run_is_live(tmp_path, monkeypatch):
    from py_exodus.autoplay import tracer as tr

    monkeypatch.setattr(tr, "FLUSH_EVERY", 0.0)
    t = RunTracer(enabled=True, out_dir=tmp_path)
    t._emit({"t": "s", "step": 1})
    rows = []
    with gzip.open(t.path, "rt") as f:  # not closed: a kill would leave this
        try:
            for line in f:
                rows.append(json.loads(line))
        except EOFError:  # no gzip trailer yet, as in a killed run
            pass
    assert rows[-1] == {"t": "s", "step": 1}
    t.end("QUIT")
