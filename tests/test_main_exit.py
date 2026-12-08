"""How ``main`` ends: exit code 0 after a clean run, the error itself after
a crash."""
import types

import pytest

from py_exodus import __main__ as entry


class _App:
    def __init__(self, error=None):
        self.error = error
        self.cleaned = False
        self.state_machine = types.SimpleNamespace()

    def run(self):
        if self.error is not None:
            raise self.error

    def cleanup(self):
        self.cleaned = True


def _main(monkeypatch, tmp_path, app):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    monkeypatch.setattr(entry, "GameApp", lambda **kwargs: app)
    entry.main([])


def test_a_clean_run_exits_with_code_0(monkeypatch, tmp_path):
    app = _App()
    with pytest.raises(SystemExit) as done:
        _main(monkeypatch, tmp_path, app)
    assert done.value.code == 0
    assert app.cleaned


def test_ctrl_c_is_a_clean_end(monkeypatch, tmp_path):
    app = _App(KeyboardInterrupt())
    with pytest.raises(SystemExit) as done:
        _main(monkeypatch, tmp_path, app)
    assert done.value.code == 0
    assert app.cleaned


def test_a_crash_is_not_hidden_behind_exit_code_0(monkeypatch, tmp_path):
    """The exit used to sit in the ``finally``: it replaced the error, so a
    crashed game closed with no traceback and exit code 0."""
    app = _App(RuntimeError("boom"))
    with pytest.raises(RuntimeError, match="boom"):
        _main(monkeypatch, tmp_path, app)
    assert app.cleaned
