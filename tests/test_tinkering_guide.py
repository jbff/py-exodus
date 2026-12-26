"""docs/tinkering.md stays true: its examples run, and the scripts, modules,
options and links it names exist."""
from __future__ import annotations

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from py_exodus.world.grounds import circuits

ROOT = Path(__file__).resolve().parent.parent
GUIDE = (ROOT / "docs" / "tinkering.md").read_text(encoding="utf-8")
EXAMPLES = ROOT / "examples"
COMMANDS = re.findall(r"^uv run python (.+)$", GUIDE, re.M)


def run(*args: object, **extra: str) -> str:
    path = os.pathsep.join([str(EXAMPLES), str(ROOT)])  # this tree's package, not an installed one
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": path, **extra}
    done = subprocess.run(
        [sys.executable, *map(str, args)], cwd=ROOT, env=env, capture_output=True, text=True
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
        assert "headless" in block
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


def test_the_monster_heat_map_is_drawn(tmp_path):
    """A tiny case: the three maps, a line for every hunting circuit, and
    the picture where it was asked for."""
    picture = tmp_path / "heat.png"
    out = run(EXAMPLES / "monster_heat.py", "--runs", 4, "--turns", 20, "--workers", 1, "--picture", picture)
    assert all(f"\n{layer}: " in out for layer in ("land", "pirates", "sea"))
    assert all(re.search(rf"^{re.escape(c.name)} +\d+ ", out, re.M) for c in circuits())
    assert picture.read_bytes().startswith(b"\x89PNG")


def test_a_fight_can_be_watched():
    out = run(EXAMPLES / "watch_fight.py", "--monster", "orc", "--count", 2, "--level", 10, "--speed", 1000,
              SDL_VIDEODRIVER="dummy")
    assert out.splitlines()[-1].startswith("won with [")


def look_at(example: str, ending: str, *args: str) -> str:
    """An example that opens the window, with nobody to watch it: no waiting,
    and Esc after 400 pictures."""
    code = (
        "import headless, runpy, sys\n"
        f"sys.argv = {[example, *args]!r}\n"
        "seen = []\n"
        "def show(self, seconds=0):\n"
        "    seen.append(self)\n"
        "    if len(seen) == 400: raise SystemExit\n"
        "headless.Game.show = show\n"
        "try: runpy.run_path({!r}, run_name='__main__')\n"
        "except SystemExit: pass\n"
        "game = seen[0]\n"
    ).format(str(EXAMPLES / example))
    return run("-c", code + ending, SDL_VIDEODRIVER="dummy")


@pytest.mark.parametrize("autoplay, controller", [((), "Ap2Controller"), (("1.0",), "AutoPlayController")])
def test_autoplay_fights_the_ambush(autoplay, controller):
    out = look_at("ambush.py", "print(type(game.sm.autoplay_controller).__name__, type(game.screen).__name__, len(seen))", *autoplay)
    assert out.split()[-3:] == [controller, "CombatScreen", "400"]


def test_hello_world_is_written_in_lava():
    out = look_at("hello.py", "print(sum(t.name == 'lava' for t in game.screen.game_map.tiles))")
    assert int(out.split()[-1]) > 100


@pytest.mark.parametrize("tileset", ["ega", "c64"])
def test_christmas_comes_to_sosaria(tileset):
    code = (
        "import christmas\n"
        f"show, painted = christmas.Show({tileset!r}), 0\n"
        "for wait in show.script():\n"
        "    show.time += wait\n"
        "    show.draw()\n"
        "    painted = max(painted, len(show.squares))\n"
        "print(painted, *(show.squares[column, christmas.GIFT_ROW] for _, _, column, _ in christmas.CHILDREN))"
    )
    out = run("-c", code, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    assert out.splitlines()[-1] == "121 horse frigate castle dragon"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("autoplay, end", [("2.0", "STOPPED@30"), ("1.0", "MOMENT@30")])
def test_a_game_can_be_filmed(tmp_path, autoplay, end):
    out = run(EXAMPLES / "film_game.py", 7, tmp_path / "game.mp4", "--from", 5, "--to", 30, "--autoplay", autoplay)
    assert end in out
    assert (tmp_path / "game.mp4").stat().st_size > 10_000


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


def write_batch(folder: Path, *ends: tuple[int, str, int, str]) -> None:
    """A batch of scripts/ap2_batch.py's, of which only the ends are read; ``""`` for a game cut off."""
    folder.mkdir()
    for seed, how, turn, digest in ends:
        end = {"kind": "end", "seed": seed, "end": how, "turn": turn, "digest": digest}
        (folder / f"seed{seed:03}.jsonl").write_text(json.dumps(end)[: None if how else -5] + "\n")


def test_comparing_batches_of_autoplay_2_counts_in_turns(tmp_path):
    write_batch(tmp_path / "before", (1, "reached", 100, "a"), (2, "dead", 5, "b"), (3, "reached", 70, "c"), (4, "", 1, "d"))
    write_batch(tmp_path / "after", (1, "reached", 140, "x"), (2, "reached", 90, "y"), (3, "reached", 70, "c"), (4, "dead", 1, "d"))
    out = run(EXAMPLES / "compare_batches.py", tmp_path / "before", tmp_path / "after")
    assert "3 seeds ended in both" in out and "the same game, key for key: 1" in out
    assert "seed 2: dead at 5 -> reached at 90" in out and "seed 1:" not in out
    assert "won in both: +20 turns (median), 0 sooner, 1 later" in out


def test_steps_are_not_compared_with_turns(tmp_path):
    write_trace(tmp_path / "before", 1, "WON@100")
    write_batch(tmp_path / "after", (1, "reached", 140, "x"))
    done = subprocess.run([sys.executable, EXAMPLES / "compare_batches.py", tmp_path / "before", tmp_path / "after"],
                          capture_output=True, text=True, cwd=ROOT)
    assert done.returncode == 1 and "counts in steps, the second in turns" in done.stderr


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
    if module and not path.exists():  # a package is run by its __main__
        path = path.with_suffix("") / "__main__.py"
    source = path.read_text(encoding="utf-8")
    for word in words:
        if word.startswith("--"):
            assert f'"{word}"' in source, f"{path.name} has no {word}"


def test_every_script_is_listed_and_every_listed_script_exists():
    table = GUIDE.split("## Every script")[1].split("## ")[0]
    listed = set(re.findall(r"`(\w+\.py)`", table))
    assert listed == {p.name for p in (ROOT / "scripts").glob("*.py")}


def test_the_contents_links_lead_to_headings():
    headings = re.findall(r"^###? (.+)$", GUIDE, re.M)
    anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
    assert set(re.findall(r"\]\(#([\w-]+)\)", GUIDE)) <= anchors


# --- File formats -----------------------------------------------------------


@pytest.fixture
def own_assets(tmp_path, pygame_setup):
    """A copy of assets/ to change: (edit a file, load what it makes)."""
    from py_exodus.assets import AssetManager

    folder = tmp_path / "assets"
    for part in ("data", "maps", "graphics"):
        shutil.copytree(ROOT / "assets" / part, folder / part)

    def edit(name, change):
        path = folder / name
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def load():
        assets = AssetManager(assets_dir=folder)
        assets.load_all()
        return assets

    return edit, load


@pytest.fixture
def saves(tmp_path):
    from py_exodus.autoplay.batch import build_party
    from py_exodus.save_system import SaveSystem

    party = build_party()
    SaveSystem.save_game(party, tmp_path / "party.json")
    SaveSystem.save_roster([m.character for m in party.members], tmp_path / "roster.json")
    return tmp_path


def test_edit_save_writes_a_changed_copy(saves):
    from py_exodus.save_system import SaveSystem

    save, rich = saves / "party.json", saves / "rich.json"
    before = save.read_text()
    run(EXAMPLES / "edit_save.py", save, "--gold", 500, "--level", 10, "--out", rich)
    run(EXAMPLES / "edit_save.py", save, "--gold", 500)  # only looks
    assert save.read_text() == before
    party = SaveSystem.load_game(rich)
    assert [m.gold for m in party.members] == [500] * 4
    assert [(m.level, m.max_hp) for m in party.members] == [(10, 1050)] * 4


def test_edit_save_mends_a_party_changed_by_hand(saves):
    from py_exodus.save_system import SaveChecksumError, SaveSystem

    save = saves / "party.json"
    doc = json.loads(save.read_text())
    doc["payload"]["members"][0]["gold"] = 500
    save.write_text(json.dumps(doc))
    with pytest.raises(SaveChecksumError):
        SaveSystem.load_game(save)
    run(EXAMPLES / "edit_save.py", save, "--fix")
    assert [m.gold for m in SaveSystem.load_game(save).members] == [500] + [
        m["gold"] for m in doc["payload"]["members"][1:]
    ]


def test_edit_save_mends_a_roster_changed_by_hand(saves):
    from py_exodus.save_system import SaveChecksumError, SaveSystem

    save = saves / "roster.json"
    doc = json.loads(save.read_text())
    doc["payload"][1]["keys"] = 7
    save.write_text(json.dumps(doc))
    with pytest.raises(SaveChecksumError):
        SaveSystem.load_roster(save)
    run(EXAMPLES / "edit_save.py", save, "--fix")
    roster = SaveSystem.load_roster(save)
    assert len(roster) == 4 and roster[1].keys == 7


def test_the_guide_names_every_field_of_a_save():
    from py_exodus.autoplay.batch import build_party

    party = build_party()
    part = GUIDE.split("### Saves")[1].split("### Settings")[0]
    for field in [*party.to_dict(), *party.members[0].character.to_dict()]:
        assert f"`{field}`" in part, field


def test_changing_a_line_and_a_control_number_changes_a_townsperson(own_assets):
    from py_exodus.world.loader import load_map

    edit, load = own_assets

    def change(yew):
        yew["conversations"][0] = "HELLO, TINKERER!"
        yew["npcs"] = [{"tile": 21, "underlying": 1, "x": 3, "y": 32, "ctrl": n} for n in (1, 65, 129, 193)]

    edit("maps/yew.json", change)
    people = load_map(4, load()).npcs
    assert {p.conversation for p in people} == {"HELLO, TINKERER!"}
    assert [p.movement for p in people] == ["FIXED", "WANDER", "FOLLOW_AVATAR", "ATTACK_AVATAR"]


def test_changing_a_monster_does_what_the_guide_says(own_assets):
    from py_exodus.autoplay.batch import build_party
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import load_conflict_map

    edit, load = own_assets

    def fight(**changes):
        def change(data):
            next(c for c in data["creatures"] if c["tile"] == "orc").update(changes)

        edit("data/creatures.json", change)
        assets = load()
        arena = CombatScreen(
            party=build_party(), combat_map=load_conflict_map("cnflct_g.json", assets), creature_tile="orc",
            asset_mgr=assets, monster_count=8, context_map_id=0,
        ).arena
        return arena.monsters

    assert len({m.hp for m in fight()}) > 1  # rolled
    assert {(m.hp, m.exp) for m in fight(hp=321, exp=77)} == {(321, 77)}


def test_a_shops_price_comes_from_its_file(own_assets):
    edit, load = own_assets
    edit("data/shops.json", lambda d: d["classes"]["FOOD"]["items"][0].update(price=3))
    assert {i.price for v in load().vendor_classes["FOOD"].vendors for i in v.items} == {3}


def test_the_guides_dungeon_numbers_are_the_games():
    from py_exodus.world.map import DungeonTile as D
    from py_exodus.world.map_build import build_dungeon_map

    part = GUIDE.split("### Dungeons")[1].split("### Battlefields")[0]
    listed = {int(n) for n in re.findall(r"^\| (\d+) \| [A-Z]", part, re.M)} - {0, 1, 2, 3}
    used = {
        n
        for name in ("perinian", "dardin", "mine", "fire", "m", "p", "time")
        for level in json.loads((ROOT / "assets" / "maps" / f"{name}.json").read_text())["tiles"]
        for row in level
        for n in row
    }
    assert used - {0, 1, 2, 3} <= listed

    tiles = [[[0] * 16 for _ in range(16)] for _ in range(8)]
    tiles[0][0][:8] = [2, 2, 2, 2, 5, 5, 5, 5]
    built = build_dungeon_map(None, {"tiles": tiles, "level_texts": [""] * 8}, None)
    assert built.tiles[0][0][:8] == [
        D.FOUNTAIN_POISON, D.FOUNTAIN_HEAL, D.FOUNTAIN_ACID, D.FOUNTAIN_CURE,
        D.MARK_FORCE, D.MARK_FIRE, D.MARK_SNAKE, D.MARK_KINGS,
    ]  # fmt: skip


def test_the_guide_mentions_every_data_file():
    formats = GUIDE.split("## File formats")[1]
    for path in (ROOT / "assets" / "data").iterdir():
        assert path.name in formats, path.name


FIELDS_IN = {
    "creatures.json": ("### Monsters", "### Shops", lambda d: d["creatures"], {"id", "name"}),
    "maps.json": ("### The list of maps", "### Tiles and tile sets", lambda d: d["maps"], set()),
    "tiles.json": ("### Tiles and tile sets", "### Monsters", lambda d: d["tiles"], {"index"}),
}


@pytest.mark.parametrize("name", FIELDS_IN)
def test_the_guide_names_every_field_of_the_data_files(name):
    start, end, rows, plain = FIELDS_IN[name]
    part = GUIDE.split(start)[1].split(end)[0]
    data = json.loads((ROOT / "assets" / "data" / name).read_text(encoding="utf-8"))
    for field in {key for row in rows(data) for key in row} - plain:
        assert f"`{field}`" in part, field


def test_the_guide_mentions_every_example():
    for path in EXAMPLES.glob("*.py"):
        assert f"`examples/{path.name}`" in GUIDE, path.name
