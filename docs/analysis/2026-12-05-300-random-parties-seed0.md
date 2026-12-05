# 300 Random Parties on World Seed 0 (`GeneralPolicy`, 2026-12-05)

*Follow-up to `docs/analysis/2026-12-05-100-random-parties-seed0.md` adding Batch 2 (`party_seed 100–199`) and Batch 3 (`party_seed 200–299`), for 300 constrained random parties total on world seed `0`.*

## Experiment Setup

- **Commit:** `2dd4c05` (`GeneralPolicy` + `_ready_for_exodus` poison fix)
- **World seed:** `0` (canonical `Thief / Fighter / Cleric / Wizard` wins seed `0` in `61,669` steps under both `ClassicPolicy` and `GeneralPolicy`)
- **Raw summaries (gitignored):**
  - Batch 1 (`0–99`): `traces/100-parties-seed0/summary.json`
  - Batch 2 (`100–199`): `traces/100-parties-seed0-b2/summary.json`
  - Batch 3 (`200–299`): `traces/100-parties-seed0-b3/summary.json`

## Per-Batch & Combined Headline Results

| Batch | Party Seeds | Won | Wiped | Step Cap | Crashed | Median Win Steps | Median Win Moves |
|---|---|---:|---:|---:|---:|---:|---:|
| Batch 1 | `0–99` | 92 (92.0%) | 7 | 1 | 0 | 84,472 | — |
| Batch 2 | `100–199` | 90 (90.0%) | 10 | 0 | 0 | 83,635 | 54,675 |
| Batch 3 | `200–299` | 93 (93.0%) | 7 | 0 | 0 | 83,182 | 50,128 |
| **Combined** | **`0–299`** | **275 (91.7%)** | **24 (8.0%)** | **1 (0.3%)** | **0** | **83,525** | **53,344** *(B2+B3)* |

- **Overall win steps:** min `55,056` · median `83,525` · mean `85,082` · max `149,068`
- **Overall win moves (B2+B3, N=183):** min `30,899` · median `53,344` · mean `54,202` · max `105,946`

## Combined Class Performance (N=300, sorted by median winning steps)

| Class | Parties | Wins | Win % | Median Steps | Mean Steps |
|---|---:|---:|---:|---:|---:|
| Druid | 130 | 121 | 93.1% | **72,269** | 75,347 |
| Alchemist | 107 | 92 | 86.0% | 81,718 | 82,968 |
| Thief | 76 | 72 | **94.7%** | 82,449 | 84,694 |
| Illusionist | 89 | 82 | 92.1% | 82,661 | 85,065 |
| Wizard | 93 | 86 | 92.5% | 83,176 | 82,897 |
| Cleric | 101 | 96 | **95.0%** | 83,201 | 83,478 |
| Lark | 94 | 87 | 92.6% | 84,752 | 85,520 |
| Paladin | 107 | 94 | 87.9% | 85,913 | 87,190 |
| Barbarian | 77 | 68 | 88.3% | 89,518 | 89,686 |
| Ranger | 105 | 97 | 92.4% | 89,582 | 88,797 |
| Fighter | 86 | 81 | 94.2% | 94,287 | 94,403 |

## Key Patterns Confirmed at N=300

1. **Druid is an unmistakable ~19k–30k step speed multiplier:**
   - `0 Druids` (`N=170`): `90.6%` win · median `92,185` steps
   - `1 Druid` (`N=116`): `94.0%` win · median `73,261` steps
   - `2 Druids` (`N=14`): `85.7%` win · median `62,067` steps
2. **Full casters (`Cleric` + `Wizard`) maximize reliability + speed:**
   - `0 full casters` (`N=137`): `88.3%` win · median `84,025` *(nearly all late-game wipes at 129k–163k steps were 0-full-caster parties without a Cleric)*
   - `1 full caster` (`N=117`): `94.9%` win · median `84,752`
   - `2 full casters` (`N=37`): `94.6%` win · median `74,866`
   - `3 full casters` (`N=9`): `88.9%` win · median `77,681`
3. **Slot-1 trap tier:**
   - Thief (`179–228`, `N=76`): `94.7%` win · median `82,449` (both safest and fastest)
   - Half-thief (`115–164`, `N=182`): `90.1%` win · median `83,195`
   - No bonus (`50–99`, `N=42`): `92.9%` win · median `86,215`
4. **Race presence:** Largely flat across all 300 runs (`83k–84.6k` median; Fuzzy slightly fastest at `81,954`; Human/Dwarf/Fuzzy ~93% win vs Bobbit 89.1%).

## Top 5 Fastest Wins Overall (N=300)

- **p116 (`55,056` steps / `32,018` moves):** Fuzzy Illusionist, Fuzzy Ranger, Bobbit Wizard, Bobbit Druid
- **p104 (`55,841` / `33,002`):** Fuzzy Alchemist, Elf Druid, Human Druid, Fuzzy Wizard
- **p055 (`55,914`):** Fuzzy Ranger, Elf Druid, Human Cleric, Human Wizard
- **p188 (`56,029` / `32,854`):** Fuzzy Thief, Fuzzy Druid, Fuzzy Cleric, Elf Ranger
- **p291 (`56,041` / `31,337`):** Fuzzy Alchemist, Dwarf Illusionist, Bobbit Cleric, Bobbit Lark
- *(Lowest game-move win recorded: **p239**, `57,091` steps / **`30,899` moves** — Fuzzy Illusionist, Elf Druid, Human Lark, Fuzzy Druid.)*

## Optimized Sample Rosters Created (untracked in repo root)

1. `pick-n300-balanced-roster.json` — Elf Thief (`15/25/5/5`), Dwarf Druid (`15/5/5/25`), Bobbit Cleric (`15/5/5/25`), Fuzzy Wizard (`15/5/25/5`)
2. `pick-n300-speed-roster.json` — Elf Thief (`15/25/5/5`), Dwarf Druid (`15/5/5/25`), Elf Druid (`15/5/25/5`), Fuzzy Wizard (`15/5/25/5`)
3. `pick-wizard-roster.json` — Elf Thief (`15/25/5/5`), Dwarf Ranger (`20/20/5/5`), Bobbit Druid (`15/5/5/25`), Fuzzy Wizard (`15/5/25/5`)
4. `pick-dual-druid-roster.json` — Elf Thief (`15/25/5/5`), Dwarf Ranger (`20/20/5/5`), Bobbit Druid (`15/5/5/25`), Elf Druid (`15/5/25/5`) *(won live play in `35,048` turns)*

## Open Cogitation for Future Agents

- **Secondary hybrid caster MP:** In multi-Druid / multi-hybrid parties, `GeneralPolicy._build_shrine_plan` currently raises only the single cheapest `ALCORT` caster's WIS/INT and leaves secondary half-casters at starting MP (e.g. 12 MP). That kept `pick-dual-druid-roster.json` fast (`35,048` turns), since 12 MP at 2 MP/turn covers `MITTAR`/`SANCTU`/`APPAR UNEM`, though raising a backup healer to 20 MP (`DESCEND_MP`) or 35 MP (backup `ALCORT`) could be an interesting future A/B experiment for safety vs. speed.
- **Walk-while-healing in towns (user idea 2026-12-05):** When entering a town/castle with both a town errand (buy food, sell/buy gear, talk to Lord British, raid chests) and a heal/cure need, autoplay currently sits at the gate `SPACE`/casting until healed and only then walks to the errand. Since MP regenerates while walking indoors too, walking toward the errand first and casting `SANCTU`/`ALCORT` opportunistically as MP comes in — saving any remaining `SPACE`/cast rest for right before exiting the town (unless a member is near death from poison or below Death Gulch's 100-HP raid safety floor) — would replace dead `SPACE` passes with productive movement and make watching autoplay less tedious.

