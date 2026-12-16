# Relic cleanup: what is left of gdx-exodus

**Goal:** take out what came from gdx-exodus (and, through it, from Ultima IV
engines) and no longer does anything, without changing how the game plays.

**Survey, 2026-12-16:** the old Java project read against this code; an
unused-code scan of `py_exodus`, `scripts` and `examples`; the enums, tile
rules and dungeon tiles counted against the shipped data.

## Rules

1. Nothing goes because it looks old. Each item needs a reason it can't
   happen: no reader, no writer, or no data that reaches it. (`wont_attack`
   looked unused in one search and was read under another name.)
2. Work in a separate checkout, one batch per commit.
3. After every batch: the full suite, then seeds 1-3 before and after. The
   traces must be the same row for row, apart from the start time and the line
   numbers in `why`. Batches 2, 3 and 5 also run three discovery seeds.
4. A test that only tests the removed thing goes with it. A test that fails for
   any other reason stops the batch.
5. Old saves keep loading. The loader's handling of them stays.
6. Anything that would change play isn't cleanup: it goes in
   `docs/analysis/open-questions.md`.

## Done: batch 0 (`74463a4`)

Unused fields in the data files and saves, the no-attack flag and its random
walk, the whirlpool's entry among the monsters.

## Batch 1: dead code and scripts (safe)

- `scripts/convert_maps.py`: can't run any more; both readers it needs are gone.
- `_parse_bool` and `_parse_int` in `assets.py` (they read XML).
- `TileDef.combat_map`, `combat_map_id`, `combat_map_fname` and
  `TILE_COMBAT_MAP_IDS`: the battlefield is picked in `overworld.py`.
- The rest of the scan's 71 names, each checked by hand. Some are only used by
  tests, some are kept on purpose (`Game.picture` in the examples).
- Comments that still speak of XML, `.ult` files and decoders.

## Batch 2: things Ultima III doesn't have

- **Auras:** Horn, Jinx, Protection and Negate. Nothing ever sets them, yet
  casting, fights and Auto-Combat check for Jinx or Negate. Only Quickness is
  real (it is Negate Time), so the aura can become a plain turn counter.
- **Dungeon tiles:** water, ceiling, ceiling and floor holes, orb, light, altar,
  moongate; poison, energy and fire fields; the plain fountain; the locked
  door. No dungeon has one. Check first that nothing creates one in play.
- **Tile rules no tile has:** shallows, swamp, hills, lcb, lcb_entrance, door,
  secret_door, poison, spacers.
- **Tiles 101-103:** ankh, boulders, altar. Check no map or code uses one.

## Batch 3: second names for the same thing

`startx`/`start_x`, `nochest`/`no_chest`, `max_health`/`max_hp`,
`max_mana`/`max_mp`, `torchduration`/`torch_duration`, `active_player`, and the
`getattr(x, "a") or getattr(x, "b")` guesses they caused. One name each.

## Batch 4: the Java folder layout

`src/main/resources/assets` is still the default assets path in `assets.py`,
`audio.py` and `__main__.py`, and in about 30 test files. Make it `assets`.
Check a packaged build still finds its files.

## Batch 5: map leftovers

- `source` in every map file, and the "kind" guessed from which fields are there:
  `maps.json` already says the type.
- `width` and `height` on maps: keep in code, as tests build small ones.

## Not in this cleanup

- **The whirlpool in the monsters' list.** About 20 places have to skip it.
  LairWare keeps it apart. Worth doing, but it touches saves and the current
  autoplay, which 1.0 leaves alone.
- **`no_chest`.** LairWare decides by the ground (a monster on water leaves no
  chest), not by the kind of monster. Compare the two before touching it.
- **The `autoplay-2` branch.** It takes these changes when master is next merged
  into it.
