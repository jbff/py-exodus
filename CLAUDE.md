# py-exodus: working rules

## Keep the README in sync

Whenever a change makes anything in `README.md` out of date (features,
controls, command-line flags, rules decisions, autoplay behaviour, batch
results, branch or workflow), update `README.md` in the same commit, or in
a follow-up commit pushed with it. Don't wait to be asked. Keep it an
overview: short, no rule-by-rule detail, no test count, and never a
`refs/` path or a local path. Call it "py-exodus", never "the port".

## Rules authority

- The decisions in the README's "Rules decisions" table, and those
  recorded in `docs/superpowers/plans/lw-parity-ledger.md`, stand.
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
- `rc1` is in development (user, 2026-12-16): move it to `master`'s HEAD after
  each push (`git tag -f rc1 HEAD && git push -f origin rc1`) until RC 1 is
  released. `beta5` and `v1.0.0-beta.5` (released 2026-12-10) are frozen.
