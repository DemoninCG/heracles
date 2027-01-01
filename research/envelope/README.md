# Conventional ROM-Floppy Evaluator Baseline (`M0`–`M5` and `W0`–`W5`)

> **Larger sample, later on 28 December.** `W5a_T_3M` scored **+6 [−17, +29]** at 16,384 equal counts on 256 pairs, against +40.9 on 64 below. The measured 3.6 profile also puts the network at about 40% of the time, where the cost model here assumes 51%. See [rootwise](../rootwise/README.md).

27 December 2026 · Diagnostic 1 + Conventional Baseline · Completed

With the 27 December 2026 ROM-only floppy baseline ([boot/README.md](../boot/README.md)), reclaiming Heracles 3.6's 62 KiB compressed network frees **~737 KiB of floppy space** (`754,900 B`) and **~2.0–2.5 MiB of reallocatable RAM** on an unmodified 4 MiB Macintosh Plus. Before designing novel 68000-native architectures, this study measures what **conventional computer-chess NNUE scaling** (wider L1, king buckets, sparse 68000-native L2, and O(1) `visibility/`-computable threat features) actually earns inside that exact hardware envelope — at equal search counts and at modeled 68000 equal time.

## 1. Dataset, pipeline, and verification

- **Dataset (`env_data.bin`, [sf_dataset.cpp](sf_dataset.cpp), [build_data.py](build_data.py))**: `3,813,743` positions (`3,674,848` train / `138,895` val, split by 6-ply opening signature) extracted across all 48 TWIC archives (`1538..1585`, 427,422 GM games; **149,914 games matching any of 2,616 forbidden 6-ply match/book FENs excluded**): `1,659,491` spaced quiet GM positions + `2,154,252` 1–2-random-ply Q-settled off-policy positions, dual-labeled with Stockfish 19 static evaluation and cold Heracles 3.6 H112 evaluation.
- **Searched-label subset (`env_searched.bin`, [sf_search_label.py](sf_search_label.py))**: `326,293` phase-balanced positions (`11,552` val) relabeled with Stockfish 19 search (`go nodes 1000`).
- **Scale & calibration ([train_env.c](train_env.c), [check_tempo.c](check_tempo.c))**: Regression of Heracles 3.6 on Stockfish 19 (`sf_v / 3.5`) showed `SF19 * 0.75` matches 3.6's piece weights (`[115.6, 373.2, 393.1, 582.6, 1095.1]` vs `[112.3, 363.7, 383.2, 560.1, 1084.3]`) and searched-score spread (`ratio = 0.753` on `|sf| <= 400`). Training uses `0.75 * sf_eval` with dual-scale WDL loss (`0.80 * WDL(550) + 0.20 * WDL(1600)`), followed by exact `net8.py`-style per-bucket positional gain and side-to-move tempo calibration to Heracles 3.6.
- **Harness & positive control ([play_env.c](play_env.c))**: Swaps only `nnue_eval_board()` inside `research/simple/` (exact behavioral parity with Heracles 3.6 at fixed counts; verified bit-identical on `ENV_MODEL=H`). Loading Heracles 3.6's own `x1.net` weights into `EnvNet` (`x1_check_cal`) matched 3.6 to `r = 0.997–0.999` across all 8 buckets and scored **50.78% (+5.4 Elo [−51.1, +62.2])** in a 32-pair 16k sanity match (`matches.jsonl`).

## 2. Size audit and 68000 cost model (`size_audit.py`)

Every architecture fits inside the 737 KiB floppy and 4 MiB RAM envelope. Modeled 68000 clocks per count are anchored to Heracles 3.6's measured `8,800 clocks/count` (`890.17 counts/s` = `4,300` search + `0.477 × 9,500` NNUE miss), pricing Finny-table refreshes (+1,050 edge-bank loss + 400 refresh for KB8), 3-bit quantized `D0–D7` SWAR-32 sparse L2 (+2,860), and incremental `visibility/` attack tables + threat L0 adds (+1,200). These are **modeled** 68000 speeds (assuming well-optimized 68000 implementations), not measured emulator timings.

| Model | Architecture | Disk (KiB / 737) | RAM (KiB) | Modeled 68k clocks (rel) | Priced 16k budget |
|---|---|---:|---:|---:|---:|
| `M0_H112` | 3.6 shape `(768→112)×2`, linear 3-basis LUT | 75.8 (OK) | 617 | 8,800 (1.00×) | 16,384 |
| `M1_H224` | 2× wider `(768→224)×2`, linear | 151.1 (OK) | 1,234 | 12,800 (1.45×) | 11,264 |
| `M2a_KB4P` | 4 king regions on pawns only (`evaluation/README` idea) | 108.1 (OK) | 702 | 9,300 (1.06×) | 15,488 |
| `M2b_KB8` | 8 symmetric king buckets, full width H112 (factorized) | 534.1 (OK) | 1,797 | 10,250 (1.16×) | 14,080 |
| `M3_H112_L2` | H112 → 16 L2 (3-bit SWAR-32) + skip | 76.9 (OK) | 673 | 11,660 (1.32×) | 12,352 |
| `M4_KB8_L2` | KB8-H112 → 16 L2 (Stockfish-small style) | 534.2 (OK) | 1,853 | 13,100 (1.49×) | 11,008 |
| `M5a_H112_T` | H112 + 864 O(1) `visibility/` threat inputs in L0 | 139.1 (OK) | 878 | 10,000 (1.14×) | 14,400 |
| `M5_KB8_T_L2` | Combined KB8 + Visibility Threats → 16 L2 | 597.2 (OK) | 2,114 | 14,300 (1.62×) | 10,112 |

## 3. Cold-start controlled ladder (`M0`–`M5`, identical 3.67M SF19 dataset)

All 8 models trained from scratch on `env_data.bin`, graded on the 1,151 independent Reckless+Viridithas 4-ply SEE pairs ([check_verdicts.py](check_verdicts.py)), and matched against `M0_H112` on `openings_6ply.fen[100:164]` (64 pairs / 128 games per arm, both equal 16k and 68k-priced 16k). For absolute context, cold-start `M0_H112` scored `35.16%` (**−106.3 Elo [−164.6, −53.4]**) against shipped Heracles 3.6 (which had 20.7M searched positions).

| Model | Val MSE (`H`=0.003992) | `cp_rmse` | Active L1 | 0-ply / 4-ply verdicts | Equal 16k vs `M0` | **68k-Priced 16k vs `M0`** |
|---|---:|---:|---:|---:|---:|---:|
| `M0_H112` | 0.002632 (+34.1%) | 64.55 | 44.7 / 224 | 61.56% / 82.10% | 0.0 (ref) | 0.0 (ref) |
| `M1_H224` | 0.002586 (+35.2%) | 63.96 | 80.0 / 448 | 62.64% / 82.19% | **−2.7** [−52.5, +47.0] | **−85.9** [−144.5, −31.7] |
| `M2a_KB4P` | 0.002702 (+32.3%) | 66.31 | 56.4 / 224 | 62.68% / **82.62%** | **+2.7** [−53.7, +59.3] | **−35.4** [−81.7, +9.7] |
| `M2b_KB8` | 0.003066 (+23.2%) | 70.78 | 39.8 / 224 | 62.12% / 82.49% | **−63.1** [−118.5, −10.8] | **−166.4** [−234.7, −108.3] |
| `M3_H112_L2` | 0.002554 (+36.0%) | 63.45 | 66.5 / 224 | 62.16% / 82.45% | **−24.5** [−82.1, +31.8] | **−130.7** [−186.0, −81.1] |
| `M4_KB8_L2` | 0.002920 (+26.9%) | 66.94 | 38.1 / 224 | 61.29% / 81.67% | **−121.4** [−177.5, −70.9] | **−194.5** [−270.4, −132.5] |
| `M5a_H112_T` | **0.002298 (+42.4%)** | **60.50** | 53.3 / 224 | **64.94%** / 81.49% | **−13.6** [−61.8, +34.1] | **+29.9** [−20.2, +81.4] |
| `M5_KB8_T_L2` | 0.002489 (+37.7%) | 61.68 | 32.4 / 224 | 64.68% / 82.32% | **−32.7** [−85.6, +18.8] | **−127.6** [−188.9, −73.1] |

Two findings stand out from the cold-start ladder:
1. **8 full king buckets (`774K–871K` params) overfit badly on 3.67M positions** (`tr 0.0014–0.0018` vs `val 0.0025–0.0031`), losing `−33` to `−121 Elo` even at equal counts.
2. **None of `H224`, `KB4P`, or `L2(16)` came close to paying back its 68000 speed tax** (`−35` to `−131 Elo` priced), even though `M1_H224`, `M2a_KB4P`, and `M3_H112_L2` did not overfit and slightly improved 4-ply verdicts.

## 4. Warm-starting directly from Heracles 3.6 (`x1.net`) vs shipped 3.6

To eliminate the cold-start / small-data handicap, we initialized directly from Heracles 3.6's 20.7M-trained `x1.net` (`--init x1_check.envnet`) and tested both the 326k searched dataset ([run_warm.py](run_warm.py)) and a clean, non-overfitting 5-epoch fine-tune on the full 3.67M `env_data.bin` ([run_warm3m.py](run_warm3m.py)), playing directly against Heracles 3.6 (`H`) on `openings_6ply.fen[100:164]` (64 pairs):

- **326k searched subset (`run_warm.py`)**: Preserved/improved 4-ply verdicts (`W0_search` `83.36%`, `W3_H112_L2` `83.41%` vs `H3.6` `83.32%`), whereas static SF19 lowered 4-ply verdicts (`W0_static` `81.54%`). However, 314k training rows overfit after epoch 1, leaving all searched warm-starts negative in live 16k games vs 3.6 (`W0_search` `−24.5`, `W3_H112_L2` `−19.0`, `W5a_H112_T` `−40.9`, `W2a_KB4P` `−57.5`, `W2b_KB8` `−112.3`).
- **Full 3.67M warm-start (`run_warm3m.py`, zero overfitting, direct vs Heracles 3.6)**:

| Model | Val MSE | `cp_rmse` | Active L1 | 0-ply / 4-ply verdicts | Equal 16k vs H3.6 | **68k-Priced 16k vs H3.6** |
|---|---:|---:|---:|---:|---:|---:|
| `W0_static` (3.6 shape control) | 0.002566 | 64.36 | 37.3 / 224 | 62.42% / 81.54% | **+13.6** [−37.0, +64.8] | +13.6 (1.00×) |
| `W2a_KB4P_3M` (+4-KB pawns) | 0.002522 | 63.80 | 37.4 / 224 | 62.42% / 81.67% | **−24.5** [−71.5, +21.6] | **−35.4** [−89.3, +16.8] |
| `W3_L2_3M` (+sparse 3-bit L2) | 0.002434 | 62.23 | 38.9 / 224 | 63.42% / 82.49% | **−13.6** [−58.5, +30.9] | **−54.7** [−111.5, −0.7] |
| **`W5a_T_3M` (+864 `visibility/` threats)** | **0.002140** | **59.07** | **36.9 / 224** | **66.55%** / 81.80% | **+40.9** [−13.3, +97.2] | **+24.5** [−25.3, +75.2] |

### High-depth fresh-opening check on the top conventional evaluator (`W5a_T_3M` at 65,536 counts)

On fresh disjoint openings (`openings_6ply.fen[200:264]`, 64 pairs / 128 games):
- **Equal counts (`65,536` vs `65,536`)**: `WDL = [52, 40, 36]`, `56.25%`, **+43.7 Elo [−3.9, +92.9]** — unlike the bolted-on `every:Risk` patch (which fell from `+56` at 16k to `+28.6` at 98k), jointly trained L0 threat features held their equal-count gain at 4× higher depth.
- **Modeled 68000 equal time (`57,664` vs `65,536`, pricing +13.6% clocks)**: `WDL = [38, 52, 38]`, `50.00%`, **+0.0 Elo [−46.4, +46.4]** — exactly break-even once priced for running threats unconditionally at every miss.

## 5. Bottom-line conventional baseline for future novel architectures

1. **Unconditional static NNUE scaling hits a hard 68000 compute-cost wall (~2.7 self-play Elo per 1% slowdown).** Even with 737 KiB of free floppy space and 2+ MiB of free RAM, conventional wider L1 (`H224`), king-bucketed (`KB4P`/`KB8`), and multi-layer (`L2`) networks scored **−35 to −195 Elo** when priced for their 68000 clock cost, and the single best conventional static model (`W5a_T_3M`, `139 KiB` disk / `878 KiB` RAM) broke even at **`+0.0 Elo [−46.4, +46.4]`** priced at 65k (`+43.7 Elo` unpriced).
2. **Every-node static neural scaling is NOT where the big Mac Plus Elo lives.** Contrast that break-even conventional ceiling with the two mechanisms that *did* break through the 68000 compute wall in our companion diagnostics:
   - **Per-search online adaptive evaluation in RAM** ([audit/README.md](../audit/README.md)): **+59.6 Elo [+25.9, +94.6]** at 98,304 counts on fresh openings (`HH-5tbl-main+q`) at 0 floppy bytes, ~256–320 KiB RAM, and ~1–2% estimated 68000 overhead — growing with depth.
   - **Boundary-gated selective evaluation** ([revisit/README.md](../revisit/README.md)): **+24.5 Elo [−3.0, +52.2]** priced at 98,304 counts (`Band48`, 6% measured 68000 slowdown).
3. **Target bar for Track B (novel 68000-native architectures):** Any genuinely novel architecture designed to use the 737 KiB floppy and 4 MiB RAM now has a clear quantitative baseline to beat: **Heracles 3.6**, the **~0 Elo priced conventional static NNUE ceiling**, and the **~+40 to +60 Elo online-adapted / boundary-gated baseline**.
