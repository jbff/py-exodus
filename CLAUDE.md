# py-exodus: working rules

## Keep the README and the docs in sync

Whenever a change makes anything in `README.md` out of date (features,
controls, autoplay behaviour, batch results, branch or workflow), update
`README.md` in the same commit, or in a follow-up commit pushed with it.
Don't wait to be asked. Keep it an overview for players: short, no
rule-by-rule detail, no test count, and never a `refs/` path or a local
path. Call it "py-exodus", never "the port".

The same goes for the pages that say how things are now:
- `docs/tinkering.md`: command-line flags, tools, scripts, file formats
- `docs/autoplay-2-data.md`: Autoplay 2.0's data files
- `docs/rules-decisions.md`: which version's rule py-exodus follows
- `assets/data/ultima3.txt`: the Book of Lore's key list

## Rules authority

- The decisions in `docs/rules-decisions.md`, and those recorded in
  `docs/superpowers/plans/lw-parity-ledger.md`, stand.
- Race and class rules follow the 1983 Book of Lore over the 1983 code.
- Otherwise the C64 original and LairWare's Mac port (`refs/ultima3`) are
  the references. Where they differ and nothing above settles it, don't
  pick one: file it in `docs/analysis/open-questions.md` for the user to
  decide.
- Rule changes that can affect autoplay get a seed check: a couple of
  seeds first, a 100-seed set only when the user asks.

## Other standing rules

- Work on `master`. Never force-push or rewrite it.
- Push only after the full test suite passes with exit code 0
  (check the exit code itself, not a piped tail).
- No attribution lines (Co-Authored-By) in commit messages.
- Never commit `media/`, `traces/`, `.sid`/`.d64` files or original game
  binaries.
- Tests and batches never write the user's saves (`PY_EXODUS_SAVE_DIR`
  points at a temp dir).
- Tags: every tag is frozen except the one in development, which follows
  `master`'s HEAD after each push. Never move a frozen tag or create a new
  tag without asking the user.
- `beta1.1` is the tag in development (version 1.1.0b1): move it to `master`'s
  HEAD after each push. All others are frozen, among them `v1.0.1`, `v1.0.0`
  (the 1.0 release, 2026-12-17), `rc1`, `beta5` and `v1.0.0-beta.5`. A `v*`
  tag starts the release builds: never push one before the user says to release.
- Memory cap: run every batch, seed check, atlas run or other long Python
  job inside a memory-capped scope, so a runaway game takes down only
  itself and not the machine (it shares RAM with other services):
  `systemd-run --user --scope -p MemoryMax=16G -p MemorySwapMax=4G -- uv run python -m ...`
  A run from a snapshot (a `git archive` copy, as batches on a branch
  worktree are) keeps its own command after the `--`: that worktree's
  `.venv/bin/python`, with `PYTHONPATH` set to the snapshot, never
  `uv run` (it would build a new environment in the snapshot). The cap
  covers the whole job, all its workers together, and the full suite under
  `-n 16` too. Normal batch workers use about 100 MB each. If a job hits the cap, it
  is a bug to investigate (a run that grows to 10+ GB), not a reason to
  raise the cap.
