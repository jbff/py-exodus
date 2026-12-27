"""Every value has one place: docs/analysis/ap2-every-value-has-one-place.md.

The doc's table names each value's home. A value is defined there and
nowhere else, and no module, script or test writes a listed value's number
again under a name of its own, unless the doc lists that number as a
different value. The old autoplay (py_exodus/autoplay/) is left out: its
copies go with it.

What it reads: names given a number, or a tuple of numbers or of words, at
a module's top level; and the bars of the quest tree. A number written
inside a function, or a value computed from others, is out of its reach:
the doc is the rule there.
"""
from __future__ import annotations

import ast
import re
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "analysis" / "ap2-every-value-has-one-place.md"
TREE = ROOT / "assets" / "data" / "quest_tree.toml"
OLD_AUTOPLAY = ROOT / "py_exodus" / "autoplay"
SCANNED = [
    path
    for path in (
        *sorted((ROOT / "py_exodus").rglob("*.py")),
        *sorted((ROOT / "scripts").glob("*.py")),
        *sorted((ROOT / "tests").glob("*.py")),
    )
    if OLD_AUTOPLAY not in path.parents and path.name != "__init__.py"
]


def _section(title: str) -> list[list[str]]:
    """The rows of the table under ``title``, as lists of cells."""
    text = DOC.read_text(encoding="utf-8")
    start = text.index(title)
    end = text.find("\n## ", start + 1)
    lines = text[start : end if end > 0 else None].splitlines()
    rows = [line.strip("|").split("|") for line in lines if line.startswith("| ")]
    return [[c.strip() for c in row] for row in rows[1:]]  # the header is not a row


def _named(cell: str) -> list[tuple[Path, str]]:
    """The (module, name) pairs in a cell: ``pkg/module.NAME`` (a module of
    py_exodus, or of scripts/ or tests/), and a bare ``NAME`` after it lives
    in the same module."""
    found, module = [], None
    for token in re.findall(r"`([^`]+)`", cell):
        if "." in token:
            path, token = token.rsplit(".", 1)
            home = ROOT if path.startswith(("scripts/", "tests/")) else ROOT / "py_exodus"
            module = home / f"{path}.py"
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
            if node.value is not None:
                defined.update(_given(target, node.value))
    return defined


def _given(target: ast.AST, value: ast.AST) -> dict[str, ast.AST]:
    """Each name of ``target`` with its value: ``A, B = 1, 2`` gives A 1 and
    B 2; any other unpacking gives each name the whole."""
    if isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
        return {k: v for t, item in zip(target.elts, value.elts) for k, v in _given(t, item).items()}
    return {name.id: value for name in ast.walk(target) if isinstance(name, ast.Name)}


def _value(node: ast.AST | None) -> int | float | tuple | None:
    """A number written as one, or a tuple of numbers or of words, such as
    ``(11, 30)`` or ``("kings", "fire")``."""
    if isinstance(node, ast.Tuple):
        items = [_value(item) if not _word(item) else item.value for item in node.elts]
        return tuple(items) if items and None not in items else None
    ok = isinstance(node, ast.Constant) and type(node.value) in (int, float)
    return node.value if ok else None


def _word(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is str


HOMES = [pair for row in _section("## The values") for pair in _named(row[1])]
SAME_BY_CHANCE = {pair for row in _section("## Same number or name") for pair in _named(row[1])}


def test_the_doc_names_values():
    assert len(HOMES) > 30


def test_each_value_is_defined_in_its_home():
    missing = [f"{m.relative_to(ROOT)}: {name}" for m, name in HOMES if name not in _module_level(m)]
    assert not missing, missing


def test_each_name_by_chance_is_defined_where_the_doc_says():
    missing = [f"{m.relative_to(ROOT)}: {name}" for m, name in SAME_BY_CHANCE if name not in _module_level(m)]
    assert not missing, missing


def test_each_constant_is_defined_in_one_place_only():
    homes = {name: m for m, name in HOMES if name.isupper()}
    again = [
        f"{name}: {homes[name].relative_to(ROOT)} and {path.relative_to(ROOT)}"
        for path in SCANNED
        for name in _module_level(path).keys() & homes.keys()
        if path != homes[name] and (path, name) not in SAME_BY_CHANCE
    ]
    assert not again, again


def _repeats(paths: list[Path]) -> list[str]:
    """Each number (or tuple) in ``paths`` that writes a listed value again,
    or takes a listed name."""
    listed: dict[int | float | tuple, str] = {}
    for m, name in HOMES:
        value = _value(_module_level(m).get(name))
        if value is not None:
            listed.setdefault(value, f"{m.relative_to(ROOT)}: {name}")
    names = {name for _, name in HOMES}
    return [
        f"{path.name}: {name} = {value} repeats {listed.get(value, name)}"
        for path in paths
        for name, node in _module_level(path).items()
        if (value := _value(node)) is not None
        and (path, name) not in HOMES
        and (path, name) not in SAME_BY_CHANCE
        and (value in listed or name in names)
    ]


def test_no_number_repeats_a_listed_value():
    repeats = _repeats(SCANNED)
    assert not repeats, repeats


def test_no_tuple_of_words_is_written_twice():
    """A tuple of two or more words is a value of its own, listed or not:
    written in two places, it is one value with two homes."""
    where = defaultdict(list)
    for path in SCANNED:
        for name, node in _module_level(path).items():
            value = _value(node)
            words = isinstance(value, tuple) and len(value) > 1 and all(type(v) is str for v in value)
            if words and (path, name) not in SAME_BY_CHANCE:
                where[value].append(f"{path.relative_to(ROOT)}: {name}")
    twice = {value: places for value, places in where.items() if len(places) > 1}
    assert not twice, twice


def test_a_copy_in_a_tuple_is_caught(tmp_path):
    copy = tmp_path / "copy.py"
    copy.write_text(
        '_HEALS = (11, 30)\n_SPAN = (1, 2, 3, 4, 5, 6, 7)\n_SHOT = ("pirate", "dragon")\n', encoding="utf-8"
    )
    assert [r.split(" =")[0] for r in _repeats([copy])] == ["copy.py: _HEALS", "copy.py: _SHOT"]


def test_the_games_figures_are_pinned_here_only():
    """The game's own figures that the planner reads, as the game has them
    today: the one test that writes them. Every other test reads them where
    they live, so a change to the game shows here once, and nowhere else."""
    from py_exodus import constants
    from py_exodus.entities.upkeep import chest_gold_hand, chest_gold_spell, healer_prices
    from py_exodus.special_commands import BRIBE
    from py_exodus.world.chests import ROLLS

    assert healer_prices() == {"CURE": 100, "FULLHEAL": 200, "RESURRECT": 500, "RECALL": 900}
    assert (BRIBE, ROLLS, chest_gold_spell(), chest_gold_hand()) == (100, 256, 45, 41)
    assert (constants.TOP_LEVEL, constants.MARK_LEVEL, constants.EXP_A_LEVEL) == (25, 5, 100)


# --- the quest tree ---------------------------------------------------------------

#: A bar of 1 is "at least one": a yes, not a line.
YES = 1


def _tree_bars(data: dict) -> dict[tuple[str, int], set[str]]:
    """Each number the tree writes as a bar, by the measure (or the field) it
    is a bar of, with the nodes it is written in."""
    nodes = [*data["needs"].items(), *data["ways"].items(), *((e["id"], e) for e in data["emergencies"])]
    bars = defaultdict(set)
    for node, fields in nodes:
        tests = [fields.get(k) for k in ("test", "off", "fill")] + fields.get("needs", []) + fields.get("pack", [])
        for test in filter(None, tests):
            name, _, bar = test.partition(" at least ")
            bar = bar.split(" ")[0]
            if bar.isdecimal() and int(bar) != YES:
                bars[name, int(bar)].add(node)
        for field in ("near", "piece", "stock", "spare"):
            if type(fields.get(field)) is int:
                bars[field, fields[field]].add(node)
    return bars


def _tree_by_chance() -> dict[tuple[str, int], set[str]]:
    """The doc's bars written in more than one node on purpose: a bar, such
    as ``level`` 3, and the nodes."""
    listed = {}
    for row in _section("## Same bar in the tree"):
        measure = re.findall(r"`([^`]+)`", row[0])[0]
        listed[measure, int(row[0].rsplit(" ", 1)[1])] = set(re.findall(r"`([^`]+)`", row[1]))
    return listed


def test_a_bar_written_in_two_nodes_is_a_named_line():
    """A number the tree writes as the same bar in two or more nodes is one
    value: it is a line, written once at the tree's top (tree.LINES), unless
    the doc lists it as different values that are equal by chance."""
    bars = _tree_bars(tomllib.loads(TREE.read_text(encoding="utf-8")))
    twice = {bar: nodes for bar, nodes in bars.items() if len(nodes) > 1}
    assert twice == _tree_by_chance()


def test_a_bar_written_twice_is_caught():
    data = {"needs": {"a": {"test": "food at least 50 for the living"}}, "ways": {"b": {"pack": ["food at least 50 for everyone"]}}}
    data["emergencies"] = [{"id": "c", "fill": "food at least 1"}, {"id": "d", "fill": "food at least 1"}]
    assert _tree_bars(data) == {("food", 50): {"a", "b"}}
