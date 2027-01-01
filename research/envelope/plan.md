# Conventional ROM-Floppy Architecture Baselines (4.0 Envelope)

27 December 2026 · Following the independent review and [methodology pivot](../methodology.md).

## Question

The [ROM-only floppy](../../floppy/README.md) unlocked **693 KiB of free disk** (~755 KiB total after reclaiming Heracles 3.6's ~62 KiB network) and **~1.5–2.5 MiB of reallocatable RAM** (given 3.5 §13 showed 512 KiB TT ≈ 1–2 MiB TT at 98k counts). Meanwhile, [evaluation](../evaluation/README.md) showed Stockfish 19's static evaluator beats Heracles 3.6 by **+424 Elo at equal counts**, **+282 Elo at 1/4 counts**, and **+98 Elo at 1/8 counts**, and [choice](../choice/README.md) showed that coherent use of a stronger evaluator everywhere (`S16-always`, 63.28%) beats every selective two-evaluator routing scheme by 12–35 pp.

Before committing to a novel non-standard architecture, we must establish a **quantitative, controlled baseline of what conventional computer-chess techniques gain when allowed to use the new ROM-only envelope**—measured both at equal search counts and at modeled MC68000 equal time, against frozen Heracles 3.6.

## Target Hardware Envelope & 68000 Cost Model

Reference incumbent: Heracles 3.6 runs at **890.17 counts/s** (~8,800 clocks/count; ~795 counts/s / ~9,850 clocks/count without optional edge/capture caches). On `openings_6ply.fen` at 160k counts, 3.6 executes **0.477 actual NNUE misses per count** (~76,290 misses per 160k counts). At ~9,500 clocks per H112 miss (~4,000 incremental update + ~5,500 sparse readout), non-NNUE search overhead is **~4,300 clocks/count** and NNUE overhead is **~4,500 clocks/count**.

Every candidate architecture is explicitly priced in:
1. **Disk bytes** (compressed; budget ≤ 755 KiB).
2. **RAM bytes** (expanded weights + Finny tables + LUTs; budget ≤ 2,048 KiB while keeping ≥ 512 KiB TT + 256–512 KiB eval cache/TT-eval).
3. **Modeled MC68000 clocks/count** (charging L0 width, Finny bucket-crossing refresh rate, dropped edge bank if king-bucketed, sparse register-resident `D0–D7` SWAR-32 L2 bursts, and O(1) `visibility/` incremental attack lookups for threat features).

## Controlled Training Corpus (Zero Leakage)

All conventional architectures are trained from scratch on the **exact same clean SF19-distilled corpus** (`data/env_data.bin`, ~4–5M positions):
- Sources: quiet positions from TWIC 1538–1585 (ply ≥ 10, not in check, neither previous nor next move is a capture/promotion, strict exclusion of every 6-ply opening cluster appearing in `openings_6ply.fen`, `screen`, `second`, or `confirm`), plus a ~25–30% slice of Heracles search/Q-search settled leaves (quiet stand-pat stops from release match histories) to cover material imbalances and search-tree states.
- Target: exact Stockfish 19 static evaluation (`Eval::evaluate` with `optimism = 0`, scaled by `1 / 3.5` into Heracles cp), trained with Heracles' WDL sigmoid squared error (`KS = ln(10)/400`) and keeping Heracles' exact `b->mat` residual skip.
- Validation split: strictly separated by 6-ply opening cluster (~5% held out for validation + calibration).

## Controlled Architecture Ladder

| ID | Architecture | Disk (est.) | RAM (est.) | Modeled 68k clocks/count | Purpose |
|---|---|---:|---:|---:|---|
| **`M0`** | `(768 → 112)×2 → 8×1` (SCReLU, exact 3.6 shape) | ~62 KiB | 627 KiB | **1.00×** (8,800) | Isolates clean SF19 distillation vs 3.6's BIG20 `x1` net |
| **`M1`** | `(768 → 224)×2 → 8×1` (2× wider L1) | ~125 KiB | 1,254 KiB | **~1.45×** | Pure L1 width scaling (conventional baseline) |
| **`M2a`** | `KB4-Pawn`: 4 king regions on pawn rows, shared other pieces, `H112` | ~95 KiB | 711 KiB | **~1.05×** | Tests [evaluation](../evaluation/README.md)'s untested 84 KiB proposal |
| **`M2b`** | `KB8-H112`: 8 symmetric king buckets (factorized `W_shared + Δ_k`), Finny tables | ~350–450 KiB | ~1,380 KiB | **~1.18×** | Full-width king buckets (never tested in 3.5, which shrank to H80) |
| **`M3`** | `H112 → 16 L2 → 1` (8 phase stacks; sparse `D0–D7` SWAR-32 3-bit quantized L2) | ~110 KiB | ~690 KiB | **~1.28×** | Tests 68000-native register-resident multi-layer nonlinearity |
| **`M4`** | `KB8-H112 → 16 L2 → 16 L3 → 1` (Stockfish-small-style for 68K) | ~400–500 KiB | ~1,450 KiB | **~1.48×** | Conventional combined king-buckets + deep head |
| **`M5`** | `KB8-H112 + Compact Threats → 16 L2 → 1` (threats via O(1) `visibility/` line codes) | ~500–600 KiB | ~1,600 KiB | **~1.60×** | Adds Stockfish 18/19-style attack/threat inputs jointly into L0 |

## Evaluation Gates

1. **Offline metrics (held-out val + 4-ply settled pair benchmark):** SF19 WDL RMSE, fraction of SF19–H112 gap closed, and 4-ply Q-settled pair ordering agreement against independent referees (Reckless + Viridithas from `verdicts/`).
2. **Calibration:** Match phase-bucket gain and mean side-to-move tempo on validation boards before playing games (avoiding the §11 tempo-bias confound); also test uncalibrated SF/3.5 scale.
3. **Host games inside `research/simple/` vs frozen Heracles 3.6:**
   - Coarse screen: 128 reversed pairs on `openings_6ply.fen` `[100..228)` at 16,384 counts (equal counts AND modeled equal 68000 clocks).
   - High-work confirmation: 128–256 pairs at **65,536–98,304 counts** (equal counts AND modeled equal 68000 clocks) on disjoint openings before recommending any architecture for 68000 porting or using it as the baseline for novel-architecture comparisons.
