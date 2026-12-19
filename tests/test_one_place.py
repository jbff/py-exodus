"""Every value has one place: docs/analysis/ap2-every-value-has-one-place.md.

The doc's table names each value's home. A value is defined there and
nowhere else, and no module of Autoplay 2.0 writes a listed value's number
again under a name of its own, unless the doc lists that number as a
different value.

What it reads: names given a number, or a tuple of numbers, at a module's
top level. A number written inside a function, or a value computed from
others, is out of its reach: the doc is the rule there.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "analysis" / "ap2-every-value-has-one-place.md"
SCANNED = [
    *sorted((ROOT / "py_exodus" / "quest").glob("*.py")),
    *sorted((ROOT / "py_exodus" / "hands").glob("*.py")),
    *sorted((ROOT / "py_exodus" / "player").glob("*.py")),
    ROOT / "py_exodus" / "world" / "grounds.py",
    *sorted((ROOT / "scripts").glob("watch_*.py")),
]
EVERYWHERE = [*sorted((ROOT / "py_exodus").rglob("*.py")), *sorted((ROOT / "scripts").glob("*.py"))]


def _section(title: str) -> list[list[str]]:
    """The rows of the table under ``title``, as lists of cells."""
    text = DOC.read_text(encoding="utf-8")
    start = text.index(title)
    end = text.find("\n## ", start + 1)
    lines = text[start : end if end > 0 else None].splitlines()
    rows = [line.strip("|").split("|") for line in lines if line.startswith("| ")]
    return [[c.strip() for c in row] for row in rows[1:]]  # the header is not a row


def _named(cell: str) -> list[tuple[Path, str]]:
    """The (module, name) pairs in a cell: ``pkg/module.NAME``, and a bare
    ``NAME`` after it lives in the same module."""
    found, module = [], None
    for token in re.findall(r"`([^`]+)`", cell):
        if "." in token:
            path, token = token.rsplit(".", 1)
            module = ROOT / "py_exodus" / f"{path}.py"
        if module is not None:
            found.append((module, token))
    return found


def _module_level(path: Path) -> dict[str, ast.AST]:
    """What a module defines at its top level: names given a value, functions
    and classes, each with the value it is given (or the def itself)."""
    defined: dict[str, ast.AST] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            defined[node.name] = node
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        for target in targets:
            for name in ast.walk(target):
                if isinstance(name, ast.Name) and node.value is not None:
                    defined[name.id] = node.value
    return defined


def _number(node: ast.AST | None) -> int | float | tuple | None:
    """A number written as one, or a tuple of them, such as ``(11, 30)``."""
    if isinstance(node, ast.Tuple):
        items = [_number(item) for item in node.elts]
        return tuple(items) if items and None not in items else None
    ok = isinstance(node, ast.Constant) and type(node.value) in (int, float)
    return node.value if ok else None


HOMES = [pair for row in _section("## The values") for pair in _named(row[1])]
SAME_BY_CHANCE = {pair for row in _section("## Same number or name") for pair in _named(row[1])}


def test_the_doc_names_values():
    assert len(HOMES) > 30


def test_each_value_is_defined_in_its_home():
    missing = [f"{m.relative_to(ROOT)}: {name}" for m, name in HOMES if name not in _module_level(m)]
    assert not missing, missing


def test_each_constant_is_defined_in_one_place_only():
    homes = {name: m for m, name in HOMES if name.isupper()}
    again = [
        f"{name}: {homes[name].relative_to(ROOT)} and {path.relative_to(ROOT)}"
        for path in EVERYWHERE
        if path.name != "__init__.py"
        for name in _module_level(path).keys() & homes.keys()
        if path != homes[name] and (path, name) not in SAME_BY_CHANCE
    ]
    assert not again, again


def _repeats(paths: list[Path]) -> list[str]:
    """Each number (or tuple of them) in ``paths`` that writes a listed
    value again, or takes a listed name."""
    listed: dict[int | float | tuple, str] = {}
    for m, name in HOMES:
        value = _number(_module_level(m).get(name))
        if value is not None:
            listed.setdefault(value, f"{m.relative_to(ROOT)}: {name}")
    names = {name for _, name in HOMES}
    return [
        f"{path.name}: {name} = {value} repeats {listed.get(value, name)}"
        for path in paths
        for name, node in _module_level(path).items()
        if (value := _number(node)) is not None
        and (path, name) not in HOMES
        and (path, name) not in SAME_BY_CHANCE
        and (value in listed or name in names)
    ]


def test_no_number_repeats_a_listed_value():
    repeats = _repeats(SCANNED)
    assert not repeats, repeats


def test_a_copy_in_a_tuple_is_caught(tmp_path):
    copy = tmp_path / "copy.py"
    copy.write_text("_HEALS = (11, 30)\n_SPAN = (1, 2, 3, 4, 5, 6, 7)\n", encoding="utf-8")
    assert [r.split(" =")[0] for r in _repeats([copy])] == ["copy.py: _HEALS"]
