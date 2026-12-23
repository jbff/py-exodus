"""The wall: the planner's side of Autoplay 2.0 never sees the game's maps,
its screens or the old autoplay; ``fill`` and ``sim``, which see the maps,
read nothing of the old one either; and the planner knows no node by name."""
import ast
from pathlib import Path

import pytest

import py_exodus.quest
from py_exodus.quest import tree

QUEST = Path(py_exodus.quest.__file__).parent
WALLED = ("view", "book", "tree", "costs", "planner")
OLD = "py_exodus.autoplay"
BARRED = ("py_exodus.world", "py_exodus.screens", OLD)
EVERY = sorted(p.stem for p in QUEST.glob("*.py"))


def _imports(source: str) -> set[str]:
    """Every module named, with ``from a import b`` as both a and a.b."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join(["py_exodus.quest".rsplit(".", node.level - 1)[0], base]).rstrip(".")
            names |= {base} | {f"{base}.{a.name}" for a in node.names}
    return names


def _barred(source: str, barred: tuple[str, ...] = BARRED) -> list[str]:
    return sorted(n for n in _imports(source) if any(n == b or n.startswith(b + ".") for b in barred))


@pytest.mark.parametrize("name", WALLED)
def test_the_wall_holds(name):
    assert _barred((QUEST / f"{name}.py").read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("name", EVERY)
def test_nothing_reads_the_old_autoplay(name):
    assert _barred((QUEST / f"{name}.py").read_text(encoding="utf-8"), (OLD,)) == []


def test_the_notebooks_filler_and_the_paper_game_are_looked_at():
    assert {"fill", "sim", *WALLED} <= set(EVERY)


@pytest.mark.parametrize(
    "line",
    (
        "import py_exodus.world.map",
        "from py_exodus import screens",
        "from py_exodus.autoplay.services import HEALERS",
        "from ..world import loader",
        "from .. import autoplay",
    ),
)
def test_the_wall_sees_every_form_of_import(line):
    assert _barred(line)


def test_the_planner_names_no_node():
    t = tree.load()
    nodes = {*t.needs, *t.ways, *(e.id for e in t.emergencies)} - {"hunt", "gold", "learn", t.root}
    source = ast.parse((QUEST / "planner.py").read_text(encoding="utf-8"))
    said = {n.value for n in ast.walk(source) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not said & nodes
