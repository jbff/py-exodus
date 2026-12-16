"""docs/tinkering.md stays true: its examples run, and the scripts, modules,
options and links it names exist."""
from __future__ import annotations

import gzip
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUIDE = (ROOT / "docs" / "tinkering.md").read_text(encoding="utf-8")
EXAMPLES = ROOT / "examples"
COMMANDS = re.findall(r"^uv run python (.+)$", GUIDE, re.M)


def run(*args: object, **extra: str) -> str:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(EXAMPLES), **extra}
    done = subprocess.run(
        [sys.executable, *map(str, args)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def write_trace(folder: Path, seed: int, outcome: str) -> Path:
    folder.mkdir(exist_ok=True)
    step = {"t": "s", "step": 1, "goal": "OUTFIT", "lv": [1, 1, 1, 1], "gold": 600, "food": [150] * 4, "map": 0, "living": 4}
    path = folder / f"trace_{seed}.jsonl.gz"
    with gzip.open(path, "wt") as f:
        for row in (step, {"t": "end", "outcome": outcome}):
            f.write(json.dumps(row) + "\n")
    return path


def test_the_guides_python_runs(tmp_path):
    blocks = re.findall(r"```python\n(.*?)```", GUIDE, re.S)
    assert blocks
    for block in blocks:
        script = tmp_path / "block.py"
        script.write_text(block, encoding="utf-8")
        assert "OverworldScreen" in run(script)


def test_lord_british_gives_the_levels_the_guide_shows():
    out = run(EXAMPLES / "meet_lord_british.py")
    shown = re.search(r"^inside:.*?EXPERIENCE MORE!$", GUIDE, re.S | re.M).group()
    assert shown in out


def test_dragons_are_harder_for_a_young_party():
    out = run(EXAMPLES / "fight_odds.py", "--monster", "dragon", "--fights", 3, "--levels", "1,10")
    young, grown = (int(n) for n in re.findall(r"won +(\d+)%", out))
    assert young < grown


def test_the_castle_explorer_gives_the_guides_numbers():
    out = run(EXAMPLES / "explore_castle.py")
    assert re.search(r"^knows the way:.*\nexploring:.*$", GUIDE, re.M).group() in out


def test_the_watched_explorer_says_what_it_is_doing():
    out = run(EXAMPLES / "watch_castle.py", "--delay", 0)
    assert "to the edge of what it has seen" in out
    assert "it sees the panels!" in out
    assert "It reached the panels in 349 steps." in out


def test_the_explorer_walks_the_real_castle():
    # The script stops if the game ever puts the party elsewhere than it meant.
    out = run(EXAMPLES / "watch_castle.py", "--window", "--delay", 0, "--seed", 3, SDL_VIDEODRIVER="dummy")
    assert "It reached the panels" in out


def test_a_window_opens_on_the_real_display_after_a_game_without_one():
    # "offscreen" stands in for a real display: anything but the dummy driver.
    code = (
        "from headless import Game; import pygame; Game(); Game(window=True).show(0);"
        "print(pygame.display.get_driver())"
    )
    assert run("-c", code, SDL_VIDEODRIVER="offscreen").split()[-1] == "offscreen"


def test_comparing_batches_names_the_seeds_that_changed(tmp_path):
    for seed, before, after in ((1, "WON@100", "WON@140"), (2, "WIPED@5", "WON@90")):
        write_trace(tmp_path / "before", seed, before)
        write_trace(tmp_path / "after", seed, after)
    out = run(EXAMPLES / "compare_batches.py", tmp_path / "before", tmp_path / "after")
    assert "seed 2: WIPED at 5 -> WON at 90" in out
    assert "seed 1:" not in out
    assert "won in both: +40 steps" in out


def test_reading_a_trace_tells_its_goals_and_its_end(tmp_path):
    out = run(EXAMPLES / "read_trace.py", write_trace(tmp_path, 7, "WON@9"))
    assert "OUTFIT" in out and "WON@9" in out


def test_reading_a_trace_leaves_out_what_follows_a_wipe(tmp_path):
    path = write_trace(tmp_path, 7, "WIPED@9")
    rows = gzip.open(path, "rt").read().splitlines()
    after = {**json.loads(rows[0]), "goal": "SETUP_PARTY", "living": 0}
    with gzip.open(path, "wt") as f:
        f.write("\n".join([rows[0], json.dumps(after), rows[1]]) + "\n")
    out = run(EXAMPLES / "read_trace.py", path)
    assert "SETUP_PARTY" not in out and "the last goal: OUTFIT" in out


@pytest.mark.parametrize("command", COMMANDS)
def test_the_commands_name_real_files_and_options(command):
    words = command.split()
    module = words[0] == "-m"
    target = words[1] if module else words[0]
    if target == "pytest":
        assert all((ROOT / w).exists() for w in words if w.startswith("tests/"))
        return
    path = ROOT / (target.replace(".", "/") + ".py" if module else target)
    source = path.read_text(encoding="utf-8")
    for word in words:
        if word.startswith("--"):
            assert f'"{word}"' in source, f"{path.name} has no {word}"


def test_every_script_is_listed_and_every_listed_script_exists():
    table = GUIDE.split("## Every script")[1].split("## ")[0]
    listed = set(re.findall(r"`(\w+\.py)`", table))
    assert listed == {p.name for p in (ROOT / "scripts").glob("*.py")}


def test_the_contents_links_lead_to_headings():
    anchors = {h.lower().replace(" ", "-") for h in re.findall(r"^## (.+)$", GUIDE, re.M)}
    assert set(re.findall(r"\]\(#([\w-]+)\)", GUIDE)) <= anchors
