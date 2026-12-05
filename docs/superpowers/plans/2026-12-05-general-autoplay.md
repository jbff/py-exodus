# Generalized Capability-Driven Autoplay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a capability-driven `GeneralPolicy` alongside the existing `ClassicPolicy` so arbitrary race/class/stat parties play cleanly while guaranteeing exact seed-for-seed parity on the canonical `Thief / Fighter / Cleric / Wizard` party, plus an optimal starting-stat table and random party generator.

**Architecture:** Extract the ~30 class-specific decision points in `planner.py`, `threats.py`, and `controller.py` behind an `AutoPlayPolicy` protocol (`py_exodus/autoplay/policy.py`), keeping `ClassicPolicy` as the default and implementing `GeneralPolicy` in `py_exodus/autoplay/general.py`. Add an opt-in `prefer_low_xp_free_spell` tiebreaker in `auto_combat.py`, a reusable random-party generator in `py_exodus/autoplay/party_gen.py` + `scripts/generate_random_party.py`, and policy/party CLI flags in `__main__.py` and `batch.py`.

**Tech Stack:** Python 3.14, pytest (`uv run pytest`), pygame-ce (headless dummy SDL driver in tests/batches).

**Spec:** [2026-12-05-general-autoplay-design.md](file:///sto/hom/prj/py-exodus/docs/superpowers/specs/2026-12-05-general-autoplay-design.md)

## Global Constraints

- Work on `master`; never force-push or rewrite history.
- No `Co-Authored-By` lines in commit messages; write detailed, descriptive commits for future agents.
- Never commit untracked top-level files (`alternative-roster.json`, `alternative-roster.json.win-moves.txt`).
- Tests and batches must never write to `~/.local/share/py-exodus` (`PY_EXODUS_SAVE_DIR` isolation).
- Keep `README.md` in sync with new CLI flags (`--autoplay-policy`, `batch.py --policy` / `--random-party` / `--party-seed` / `--party-file`).
- `ClassicPolicy` and `GeneralPolicy` must produce **exact seed-for-seed parity** on `batch.PARTY_SETUP` (`Elf Thief / Dwarf Fighter / Bobbit Cleric / Fuzzy Wizard`).
- Full `uv run pytest` must pass with exit code 0 before any push.

## Review Focus

1. **Elf Druid `ALCORT` via INT 70:** Elf `max_wis` is 50 (cannot reach 35 MP via WIS), but Druid `max_mp = max(INT, WIS) // 2` and Elf `max_int` is 75 — `GeneralPolicy` must recognize Elf Druid as `ALCORT`-capable via INT 70, budget it, and buy INT 70 at the Intelligence shrine. (Pinned in Task 2 & Task 5 tests.)
2. **Ranger dual-stat `ALCORT` (INT 70 + WIS 70) and `DEATH_GULCH_GOLD_CAP`:** A Ranger at `(5, 5, 20, 20)` has `gap = 100` (`ambrosia_trip_gold` ~14,700 gp > `DEATH_GULCH_GOLD_CAP = 9000`) — `GeneralPolicy.raid_gold_target` must raise the pre-cards raid target above 9,000 gp so raids don't stall. (Pinned in Task 2 tests.)
3. **Low-DEX-cap race (Bobbit, `max_dex = 50`) pre-`ALCORT` chest opening:** A Bobbit at DEX 50 must NOT trigger pre-`ALCORT` `G`-raids; only `disarm_factor >= 228` (99-DEX Thief) may `G`-raid before `ALCORT` is online. (Pinned in Task 2 tests.)
4. **Dual-book cast prefix (`C`/`W`) for Ranger as well as Druid:** Casting `ALCORT`, `APPAR_UNEM`, `SANCTU`, `LORUM`, or `LUMINAE` with a Ranger or Druid must emit the `C` or `W` book prefix in `controller.py`. (Pinned in Task 3 tests.)
5. **No-Wizard party `return_trip_steps`:** A party without `Profession.WIZARD` (e.g. Druid + Ranger + Paladin + Barbarian) must not raise `StopIteration` in `return_trip_steps` / `return_trip_cost`. (Pinned in Task 2 tests.)

---

### Task 1: `AutoPlayPolicy` Protocol & `ClassicPolicy`

**Files:**
- Create: `py_exodus/autoplay/policy.py`
- Test: `tests/test_autoplay_policy.py`

**Interfaces:**
- Consumes: `py_exodus.autoplay.planner`, `py_exodus.autoplay.threats`, `py_exodus.constants.Profession`, `py_exodus.constants.Spell`
- Produces:
  - `AutoPlayPolicy` (Protocol/base class in `py_exodus/autoplay/policy.py`) with:
    - `name: str`
    - `prefer_low_xp_free_spell: bool`
    - `find_spell_caster(self, party, spell: Spell, min_mp: int | None = None, reserve_mp: int = 0) -> tuple[int, Profession] | None`
    - `cast_prefix(self, profession: Profession, spell: Spell) -> str`
    - `dungeon_light_caster(self, party) -> tuple[int, str] | None` (returns `(1-based idx, queued_cast_text)` e.g. `(4, "4c")` or `(3, "3d")`)
    - `alcort_wisdom_gap(self, party) -> int | None`
    - `party_has_alcort(self, party) -> bool`
    - `alcort_coming(self, party, map_id: int) -> bool`
    - `chest_opener(self, party, raid: bool = False) -> tuple[str, int] | None`
    - `mana_chest_caster(self, party) -> Any | None`
    - `shrine_plan(self, party) -> tuple[tuple[int, str, str, int], ...]` (expanded per-member steps `(member_idx, stat_attr, cap_attr, target)`)
    - `return_trip_steps(self, party) -> int`
    - `next_shrine_goal(self, party, steps: int | None = None) -> tuple[int, str, str, int] | None`
    - `return_trip_cost(self, party) -> int`
    - `ambrosia_trip_gold(self, party, needed_keys: int = 0) -> int`
    - `raid_gold_target(self, party, cap: int) -> int`
    - `combat_healers(self, party) -> list[Any]`
    - `rod_healers(self, party) -> list[Any]`
    - `member_needs_shrine_stat(self, member, stat_attr: str, cap_attr: str) -> bool`
  - `ClassicPolicy(AutoPlayPolicy)` and singleton `CLASSIC_POLICY`
  - `policy_by_name(name: str) -> AutoPlayPolicy` (supports `"classic"`, `"general"`)

- [ ] **Step 1: Write the failing test**

Create `tests/test_autoplay_policy.py`:
```python
from py_exodus.autoplay import batch, planner, threats
from py_exodus.autoplay.policy import CLASSIC_POLICY, ClassicPolicy, policy_by_name
from py_exodus.constants import Spell


def test_classic_policy_matches_legacy_planner_on_standard_party():
    p = batch.build_party()
    pol = ClassicPolicy()
    assert pol.name == "classic"
    assert pol.prefer_low_xp_free_spell is False
    assert pol.alcort_wisdom_gap(p) == planner.alcort_wisdom_gap(p)
    assert pol.party_has_alcort(p) == threats.party_has_alcort(p)
    assert pol.ambrosia_trip_gold(p) == planner.ambrosia_trip_gold(p)
    assert pol.next_shrine_goal(p) == planner.next_shrine_goal(p)
    assert pol.return_trip_cost(p) == planner.return_trip_cost(p)
    assert pol.raid_gold_target(p, 9000) == planner.raid_gold_target(p, 9000)
    assert pol.cast_prefix(p.members[2].profession, Spell.ALCORT) == ""
    assert policy_by_name("classic") is CLASSIC_POLICY
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_autoplay_policy.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'py_exodus.autoplay.policy'`

- [ ] **Step 3: Implement `py_exodus/autoplay/policy.py`**

Implement `AutoPlayPolicy`, `ClassicPolicy` (delegating to the exact existing `planner.py`, `threats.py`, and `controller._chest_opener` rules), `CLASSIC_POLICY`, and `policy_by_name(name: str) -> AutoPlayPolicy` (lazily importing `GeneralPolicy` for `"general"`, raising `ValueError` on unknown names).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_autoplay_policy.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add py_exodus/autoplay/policy.py tests/test_autoplay_policy.py
git commit -m "autoplay: add AutoPlayPolicy interface and ClassicPolicy wrapper"
```

---

### Task 2: `GeneralPolicy` Capability-Driven Planner & Selector

**Files:**
- Create: `py_exodus/autoplay/general.py`
- Modify: `py_exodus/autoplay/policy.py` (hook `"general"` in `policy_by_name`)
- Test: `tests/test_autoplay_general_policy.py`

**Interfaces:**
- Consumes: `AutoPlayPolicy` (`py_exodus/autoplay/policy.py`), `chests.disarm_factor`, `magic.get_castable_spell_types`, `planner` constants (`AMBROSIA_SHRINE_BUDGET`, `RAID_TRIP_MARGIN`, `THIEF_OPENS_RAID_CHESTS`, `DESCEND_MP`, `ALCORT_WAIT_MARGIN`, `entry_food_gold`, `AMBROSIA_CARD_KEYS`, `stat_cap`), `Spell`, `Profession`
- Produces:
  - `GeneralPolicy(AutoPlayPolicy)` and singleton `GENERAL_POLICY`
  - Public helpers in `py_exodus/autoplay/general.py`:
    - `class_disarm_bonus(profession: Profession) -> int` (`+129` Thief, `+65` Barbarian/Ranger/Illusionist/Alchemist, `+0` others)
    - `potential_disarm_factor(member) -> int` (`class_disarm_bonus(m.profession) + m.race.max_dex`)
    - `alcort_member_steps(member) -> list[tuple[str, str, int]] | None` (returns shrine `(stat_attr, cap_attr, target)` steps for `member` to reach 35 MP in Cleric book, or `None` if impossible given race caps: handles Cleric WIS 35, Paladin/Illusionist WIS 70, Druid WIS 70 or Elf Druid INT 70, Ranger INT 70 + WIS 70)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_autoplay_general_policy.py` covering:
- `test_general_policy_matches_classic_on_standard_party`: compares `alcort_wisdom_gap`, `ambrosia_trip_gold`, `raid_gold_target`, `chest_opener` (raid True/False), `return_trip_cost`, `dungeon_light_caster`, and full step-by-step `next_shrine_goal` exhaustion between `ClassicPolicy` and `GeneralPolicy` on `batch.build_party()`.
- `test_elf_druid_reaches_alcort_via_intelligence`: Elf Druid (`max_wis=50, max_int=75`) has `alcort_member_steps` returning `[("intelligence", "max_int", 70)]`, `alcort_wisdom_gap == 45` (from INT 25), and `next_shrine_goal` targets `("intelligence", "max_int", 70)`.
- `test_ranger_alcort_requires_both_int_and_wis_and_raises_raid_cap`: Human Ranger at `(5, 5, 20, 20)` has `alcort_wisdom_gap == 100`, `ambrosia_trip_gold > 9000`, and `raid_gold_target(p, 9000) == ambrosia_trip_gold(p) + planner.RAID_TRIP_MARGIN`.
- `test_bobbit_dex_50_does_not_trigger_pre_alcort_g_raid`: Bobbit at DEX 50 (its race cap) without `ALCORT` falls back to `APPAR_UNEM` (`("cast", ...)`), not `("get", ...)`; once `party_has_alcort(p)` is True, best trap-evader opens with `("get", ...)`.
- `test_no_wizard_party_return_trip_steps_does_not_crash`: Party of `(Barbarian, Paladin, Druid, Ranger)` computes `return_trip_steps(p)` and `return_trip_cost(p)` cleanly without `StopIteration`, and hybrids buy combat stats (DEX 40 / STR 66 / DEX 74) rather than extra WIS/INT past `ALCORT`.
- `test_dual_book_cast_prefix_for_druid_and_ranger`: `cast_prefix(Profession.RANGER, Spell.ALCORT) == "c"` and `cast_prefix(Profession.RANGER, Spell.LORUM) == "w"`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_autoplay_general_policy.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'py_exodus.autoplay.general'`

- [ ] **Step 3: Implement `py_exodus/autoplay/general.py`**

Implement `GeneralPolicy` per Spec Section 5.2 (A–D), ensuring:
- Step 8 leftover DEX 74 applies only to non-pure-caster members (`prof not in (Profession.CLERIC, Profession.WIZARD)`) for exact T/F/C/W parity.
- Pre-`ALCORT` `G`-raid fires only when `chests.disarm_factor(opener) >= 228`.
- `find_spell_caster` checks `spell.can_cast(m.profession)` and tiebreaks by `(regen_rate, m.mp, -idx)` (matching standard party identically).
- `raid_gold_target` raises pre-cards cap to `max(cap, self.ambrosia_trip_gold(party) + planner.RAID_TRIP_MARGIN)`.
- `prefer_low_xp_free_spell = True`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_autoplay_general_policy.py tests/test_autoplay_policy.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add py_exodus/autoplay/general.py py_exodus/autoplay/policy.py tests/test_autoplay_general_policy.py
git commit -m "autoplay: implement capability-driven GeneralPolicy with standard-party parity"
```

---

### Task 3: Wire `AutoPlayPolicy` Through `planner.py`, `threats.py`, and `controller.py`

**Files:**
- Modify: `py_exodus/autoplay/planner.py` (accept optional `policy: AutoPlayPolicy | None = None` in `alcort_wisdom_gap`, `alcort_coming`, `next_shrine_goal`, `return_trip_cost`, `return_trip_gold`, `ambrosia_trip_gold`, `raid_gold_target`, `rod_plan`, `dungeon_turn_back`, `dungeon_may_resume`, `needs_shrine_stats`, `evaluate_goal`, `member_needs_shrine_stat`)
- Modify: `py_exodus/autoplay/threats.py` (accept optional `policy` in `party_has_alcort`)
- Modify: `py_exodus/autoplay/controller.py` (accept `policy: AutoPlayPolicy | None = None` in `AutoPlayController.__init__`, default `CLASSIC_POLICY`; route spell casting, dungeon light, chest opening, Ambrosia shrine/budget, and `evaluate_goal` calls through `self.policy`; set `state_machine.autoplay_prefer_low_xp_free_spell = self.policy.prefer_low_xp_free_spell`)
- Test: `tests/test_autoplay_general_controller.py`

**Interfaces:**
- Consumes: `AutoPlayPolicy`, `CLASSIC_POLICY`, `GENERAL_POLICY` from Tasks 1–2
- Produces: `AutoPlayController(..., policy: AutoPlayPolicy | None = None)` with full backward compatibility when `policy=None`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_autoplay_general_controller.py` testing `AutoPlayController(enabled=True, policy=GENERAL_POLICY)` on non-standard parties:
- `test_paladin_casts_alcort_and_appar_unem`: Dwarf Paladin (WIS 70, MP 35) casts `ALCORT` (`h<idx>`) on a poisoned ally and `APPAR_UNEM` (`b`) on a chest.
- `test_ranger_casts_alcort_and_lorum_with_book_prefix`: Human Ranger (INT 70, WIS 70, MP 35) queues `c` prefix for `ALCORT` (`<idx>ch<target>`) and `w` prefix for `LORUM` (`<idx>wc`) in a dark dungeon.
- `test_barbarian_opens_raid_chest_once_alcort_online`: Party with Elf Barbarian + Dwarf Paladin (WIS 70, no Thief/Cleric) uses `G` with the Barbarian on Death Gulch raid chests.
- `test_controller_sets_low_xp_free_spell_flag_on_state_machine`: `GeneralPolicy` sets `sm.autoplay_prefer_low_xp_free_spell = True`; `ClassicPolicy` sets `False`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_autoplay_general_controller.py -v`
Expected: FAIL (`AutoPlayController.__init__` doesn't accept `policy` yet)

- [ ] **Step 3: Wire `policy` through `planner.py`, `threats.py`, and `controller.py`**

Route all ~30 class-specific checks through `policy` (defaulting to `CLASSIC_POLICY` when `policy is None`). Replace `_cleric_cast` with a general `_cast_text(party, idx, spell, rest)` using `self.policy.cast_prefix(prof, spell)` so both Druid and Ranger emit `c`/`w` prefixes cleanly.

- [ ] **Step 4: Run tests and full existing autoplay test suite**

Run: `uv run pytest tests/test_autoplay_general_controller.py tests/test_autoplay_thief_get.py tests/test_autoplay_trip.py tests/test_autoplay_gold_budget.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add py_exodus/autoplay/planner.py py_exodus/autoplay/threats.py py_exodus/autoplay/controller.py tests/test_autoplay_general_controller.py
git commit -m "autoplay: route planner, threats, and controller decisions through AutoPlayPolicy"
```

---

### Task 4: Lowest-XP `REPOND` / `PONTORI` Tiebreaker in Auto-Combat

**Files:**
- Modify: `py_exodus/combat/auto_combat.py:248-265,632-660`
- Modify: `py_exodus/screens/combat_screen.py:895-905`
- Test: `tests/test_auto_combat_free_spell_xp.py`

**Interfaces:**
- Consumes: `state_machine.autoplay_prefer_low_xp_free_spell` (set by Task 3)
- Produces: `choose_auto_combat_action(..., prefer_low_xp_free_spell: bool = False)`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_auto_combat_free_spell_xp.py`:
- `test_lower_xp_caster_gets_repond_when_flag_enabled`: Party with Druid (exp 50, level 1) and Wizard (exp 200, level 2) facing orcs; when Wizard acts first with `prefer_low_xp_free_spell=True`, Wizard does NOT cast `REPOND` (defers to Druid), and Druid casts `REPOND`.
- `test_lower_xp_caster_gets_pontori_when_flag_enabled`: Same for Cleric vs Paladin against skeletons.
- `test_higher_xp_caster_casts_when_lower_xp_caster_is_dead`: If lower-XP caster is dead/disabled, higher-XP caster casts `REPOND`/`PONTORI` immediately.
- `test_flag_false_preserves_classic_first_caster_behavior`: With `prefer_low_xp_free_spell=False` (default), first acting caster casts `REPOND`/`PONTORI` regardless of XP.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_auto_combat_free_spell_xp.py -v`
Expected: FAIL (`unexpected keyword argument 'prefer_low_xp_free_spell'`)

- [ ] **Step 3: Implement `prefer_low_xp_free_spell` in `auto_combat.py` and `combat_screen.py`**

Add helper `_should_defer_free_spell(party, member, spell)` in `py_exodus/combat/auto_combat.py`: returns `True` if any other living, non-disabled member can cast `spell` (`_can_cast_spell(other, spell)`), has `other.level < 25`, and has `other.exp < member.exp`. Pass `prefer_low_xp_free_spell=bool(getattr(self.manager, "autoplay_prefer_low_xp_free_spell", False))` from `CombatScreen`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_auto_combat_free_spell_xp.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add py_exodus/combat/auto_combat.py py_exodus/screens/combat_screen.py tests/test_auto_combat_free_spell_xp.py
git commit -m "combat: defer REPOND/PONTORI to lower-XP caster when GeneralPolicy is active"
```

---

### Task 5: Optimal Starting Stats & Random Party Generator

**Files:**
- Create: `py_exodus/autoplay/party_gen.py`
- Create: `scripts/generate_random_party.py`
- Test: `tests/test_party_gen.py`

**Interfaces:**
- Consumes: `Character`, `Race`, `Profession`, `Sex`, `SaveSystem`, `potential_disarm_factor`, `alcort_member_steps` (from Task 2)
- Produces:
  - `optimal_starting_stats(race: Race, profession: Profession, *, primary_alcort: bool = False, primary_opener: bool = False) -> tuple[int, int, int, int]`
  - `can_reach_alcort(race: Race, profession: Profession) -> bool`
  - `generate_random_party(rng: random.Random, *, allow_duplicates: bool = True) -> list[Character]`
  - CLI `scripts/generate_random_party.py --seed N [--out PATH] [--apply]`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_party_gen.py`:
- `test_optimal_starting_stats_valid_for_all_race_class_combos`: Every `(Race, Profession)` × role flags passes `Character.validate_creation` and sums to 50.
- `test_standard_party_classes_match_canonical_stats`: Elf Thief `(15,25,5,5)`, Dwarf Fighter `(25,15,5,5)`, Bobbit Cleric `(15,5,5,25)`, Fuzzy Wizard `(15,5,25,5)`.
- `test_elf_druid_alcort_stats_maximize_int`: `optimal_starting_stats(Race.ELF, Profession.DRUID, primary_alcort=True) == (15, 5, 25, 5)`.
- `test_alcort_wins_when_same_member_is_both_alcort_and_opener`: `optimal_starting_stats(Race.HUMAN, Profession.RANGER, primary_alcort=True, primary_opener=True) == (5, 5, 20, 20)`.
- `test_generate_random_party_invariants_across_100_seeds`: For seeds `0..99`, every generated 4-member party has: valid 50-pt stats, ≥1 Wizard-book caster, ≥1 `can_reach_alcort` member, `roster_slot` 1..4, starting Dagger+Cloth kit, and slot 1 has `potential_disarm_factor == max(potential_disarm_factor(m) for m in members)`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_party_gen.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'py_exodus.autoplay.party_gen'`)

- [ ] **Step 3: Implement `py_exodus/autoplay/party_gen.py` and `scripts/generate_random_party.py`**

Implement the Spec Section 5.3 table and Section 5.4 generator. In `scripts/generate_random_party.py`, `--out` writes via `SaveSystem.save_roster`; `--apply` removes `party_save_path()` and writes `roster_save_path()` (using `py_exodus.paths`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_party_gen.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add py_exodus/autoplay/party_gen.py scripts/generate_random_party.py tests/test_party_gen.py
git commit -m "autoplay: add optimal starting-stat table and constrained random party generator"
```

---

### Task 6: CLI Flags, `README.md`, Standard-Party Parity Test & Random-Party Smoke Test

**Files:**
- Modify: `py_exodus/__main__.py` (`--autoplay-policy {classic,general}`, default `classic`)
- Modify: `py_exodus/autoplay/batch.py` (`--policy {classic,general}`, `--party-file`, `--random-party`, `--party-seed`; `run_seed(..., policy="classic", party_setup=None, party_file=None, random_party=False, party_seed=None)`)
- Modify: `README.md` (document new autoplay policy and batch party flags concisely)
- Test: `tests/test_autoplay_parity.py`

**Interfaces:**
- Consumes: `policy_by_name`, `generate_random_party`, `AutoPlayController(..., policy=...)`
- Produces: End-to-end CLI & batch support + seed-for-seed parity verification

- [ ] **Step 1: Write the failing parity & smoke tests**

Create `tests/test_autoplay_parity.py`:
- `test_standard_party_seed_parity_classic_vs_general(tmp_path)`: Run `batch.run_seed(seed=0, out_dir=..., max_steps=1500, policy="classic")` vs `policy="general"` on `PARTY_SETUP` and assert identical `steps`, `outcome`, final party stats/gold/exp/position, and trace event stream.
- `test_general_policy_random_party_batch_smoke(tmp_path)`: Run `batch.run_seed(seed=7, out_dir=..., max_steps=500, policy="general", random_party=True)` and assert no crash and `steps > 0` (also verify world RNG isn't perturbed by `--random-party`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_autoplay_parity.py -v`
Expected: FAIL (`run_seed` doesn't accept `policy` / `random_party` yet)

- [ ] **Step 3: Wire CLI flags in `__main__.py` and `batch.py`, and update `README.md`**

In `batch.py`:
- Derive per-seed random party from `random.Random(seed ^ 0x5A17C0DE)` (or `random.Random(party_seed)` when `--party-seed` is given) *without* touching global `random`.
- Load roster JSON via `SaveSystem.load_roster` when `--party-file` is given.
- Pass `policy=policy_by_name(policy)` to `AutoPlayController`.

- [ ] **Step 4: Run new tests + full test suite**

Run: `uv run pytest tests/test_autoplay_parity.py -v`
Then run full suite: `uv run pytest -q`
Expected: Exit code 0, all tests pass.

- [ ] **Step 5: Commit**

```bash
git add py_exodus/__main__.py py_exodus/autoplay/batch.py README.md tests/test_autoplay_parity.py
git commit -m "autoplay: wire --autoplay-policy and batch random-party flags with parity tests"
```
