"""The player's wall: it alone knows both the planner and the hands. It
imports nothing of the old autoplay and sends no key itself; neither half
imports it."""
import ast
from pathlib import Path

import pytest

import py_exodus.hands
import py_exodus.player
import py_exodus.quest

PLAYER = sorted(Path(py_exodus.player.__file__).parent.glob("*.py"))
HALVES = sorted(
    [*Path(py_exodus.quest.__file__).parent.glob("*.py"), *Path(py_exodus.hands.__file__).parent.glob("*.py")]
)
SENDS = ("handle_event", "KEYDOWN", "submit_input", "handle_char", "press")


def _imports(source, package):
    """Every module named, with ``from a import b`` as both a and a.b."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parents = package.split(".")[: len(package.split(".")) + 1 - node.level]
                base = ".".join([*parents, *([base] if base else [])])
            names |= {base} | {f"{base}.{a.name}" for a in node.names}
    return names


def _under(names, package):
    return sorted(n for n in names if n == package or n.startswith(package + "."))


@pytest.mark.parametrize("path", PLAYER, ids=lambda p: p.name)
def test_the_player_never_imports_the_old_autoplay(path):
    assert _under(_imports(path.read_text(encoding="utf-8"), "py_exodus.player"), "py_exodus.autoplay") == []


@pytest.mark.parametrize("path", HALVES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_neither_half_imports_the_player(path):
    package = f"py_exodus.{path.parent.name}"
    assert _under(_imports(path.read_text(encoding="utf-8"), package), "py_exodus.player") == []


@pytest.mark.parametrize("path", PLAYER, ids=lambda p: p.name)
def test_the_player_sends_no_key(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    said = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    said |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not said & set(SENDS)


@pytest.mark.parametrize(
    "line, package, barred",
    [
        ("import py_exodus.autoplay.nav", "py_exodus.player", "py_exodus.autoplay"),
        ("from py_exodus import autoplay", "py_exodus.player", "py_exodus.autoplay"),
        ("from ..autoplay import nav", "py_exodus.player", "py_exodus.autoplay"),
        ("from ..player import player", "py_exodus.quest", "py_exodus.player"),
        ("from .. import player", "py_exodus.hands", "py_exodus.player"),
    ],
)
def test_the_check_sees_every_form_of_import(line, package, barred):
    assert _under(_imports(line, package), barred)


def test_both_halves_are_looked_at():
    assert {p.parent.name for p in HALVES} == {"quest", "hands"} and len(PLAYER) == 6  # with the pen
