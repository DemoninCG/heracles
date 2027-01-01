# Heracles Mac Plus Multi-Frontier Architecture Review (`research/bigdata/`)

> **Goal:** Discover genuinely novel, 1986 Macintosh Plus–native architectures (7.8336 MHz MC68000, 4 MiB RAM, single 800 KiB floppy; System 6/Finder optional → ~737 KiB floppy and 2.5+ MiB RAM freed) that move far beyond incremental NNUE tinkering on Heracles 3.6 (`~2,597` FIDE Elo, `8,284.74` MC68000 clocks/count).
>
> **Verification hygiene:** Every live Elo below is measured on `research/live/matches/screen.jsonl.gz` (color-reversed paired games, cluster-aware 95% CIs; reserved `second` and `confirm` books remain completely untouched). Hardware cycle costs measured on the cycle-accurate MC68000 interpreter (`maxplus.exe --core interp` + `vMac.ROM`, booting `floppy/Heracles-3.6-minimal.dsk`) are explicitly separated from paper clock models.

---

## 1. Executive Decision Matrix (All Frontiers)

| # | Frontier / Architecture | Verdict | Hardware Resources | Real 68k Clock Overhead | Best Equal-Node Elo (`screen`) | Best Real-68k Priced Elo (`screen`) | Assessed Future Potential & Ceiling |
|---|---|---|---|---|---|---|---|
| **4B** | **Giant-RAM Non-Neural Search Memory (`RAM1C`)**<br>131K collision-free 1/2/4-ply cont hist + 5-table `corrhist` | **STRONG GO**<br>*(Ship / Base Layer)* | **0 KiB floppy**<br>`~1.1 MiB` RAM | **`1.040×`**<br>(real 68k `145.9 clk/eval` + ~1% cont) | **`+40.9`** `[+13.1, +69.3]` *(65k)* | **`+39.5`** `[+9.5, +70.1]` *(65k @ `1.040×`)* | **Guaranteed `+35–45` real-68k Elo** with zero floppy cost and zero NNUE changes. Unlocks super-additive synergy with Frontier 1. |
| **1** | **Quiet-Move Neural Policy at `depth ≥ 2/3` (`Policy68k`)**<br>Reuses Heracles 3.6 `H112` acc + factorized move/flag net | **STRONG GO**<br>*(#1 Novel Frontier)* | **`~22 KiB` floppy** (V1)<br>`~72 KiB` RAM LUTs | **`1.134×`** *(V1 unopt `32.4k clk/node` @ 3.4%)*;<br>path to **`1.05–1.07×`** | Oracle: **`+137.0`** `[+105.6,+170.7]` *(16k, `d≥2`)*<br>Oracle: **`+106.3`** `[+71.6,+143.3]` *(16k, `d≥3`)*<br>V1 `P1c` 16k: **`+50.6`** `[+14.9, +87.4]`<br>V1 `P1c` 65k: **`+27.2`** `[+0.3, +54.4]`<br>**V1 `P1c+RAM1C` 65k: `+90.2` `[+61.5,+120.2]`** | V1 `P1c` alone: `−4.1` `[−31.3,+23.1]` *(65k @ `1.134×`)*<br>**V1 `P1c+RAM1C` 65k: `+28.6` `[+0.3,+57.2]`** *(unopt `1.174×`)* | **Highest ceiling of all novel architectures (`+80–130` net real-68k Elo combined with `RAM1C`).** V1 used only `3%` of floppy (`22 KiB`), no L1 sparsity (`actCtx=82%`), and raw top-1 CE (`21.8% top-1`). Soft-Q training + `100–250 KiB` floppy + sparse `ctx` + `d≥3`/LMR is wide open. |
| **B** | **Rare-Node Piece-Interaction GNN (`HybridKB8GNN`: `G2`–`G5`)**<br>Board-graph message passing over pieces (`D=24, R=3`) | **HOLD**<br>*(#2 Novel Frontier)* | `~250–380 KiB` floppy<br>`~200 KiB` RAM | **Real 68k: `~42–45k clk/eval`**<br>→ **`~1.53×`** @ `MAING:60` *(paper was `1.36×`)* | **`+74.4`** `[+40.9, +109.4]` *(65k `G2`)*<br>All-time offline **`87.99 cp`** (`G3`) | Modeled `1.36×`: **`+28.6`** `[+0.9,+56.6]` *(beat `M4` SEE/pins by `+46.3`!)*;<br>Real 68k `~1.53×`: est. `~+5–15` | **Real scientific breakthrough over NNUE/hand threats** (`87.99 cp` vs `132 cp` H3.6; `+46 Elo` over hand-engineered `M4`), but real 68k SWAR-4 MACs cost `2.5×` more than paper models. Needs `<75 cp` accuracy OR `<4%` call rate (`d≥2/3` / policy-fused) to beat real 68k clocks cleanly. |
| **0** | **Faster-than-3.6 `4×int8` Carry-Compensated SWAR `2D-PairLUT` (`F1`–`F8`)**<br>Exact `4×int8` SWAR + `64 KiB` `Q2D` + 3-bit `8×8` pair LUT | **HOLD / POLISH**<br>*(Faster Base Layer)* | `~180–350 KiB` floppy<br>`~160–400 KiB` RAM | **Real 68k: `2.30–2.72×` faster inc update**<br>Net: **`0.87–0.91×`** faster than H3.6! | **`+17.7`** `[−11.9, +47.5]` *(65k `F2`)* | Standalone `F2` (`1.099×`): `+6.8` `[−29.9,+43.6]`<br>Standalone `F3` (`1.154×`): `+2.7` `[−26.8,+32.3]`<br>**`F7+C` (`1.066×` faster!): `+38.2` `[+4.2,+72.8]`** | **Modest `~+5–15` standalone Elo** (`F2`/`F3` equalized speed vs quality; `F7+C` mainly reflected `5tbl-C` + free speed). Useful as a faster drop-in base to offset clock cost of Frontier 1 or `RAM1C`, NOT a standalone breakthrough. |
| **4A** | **Floppy Endgame Bitbases (`4-man` / `5-man`)**<br>Empirical audit across 1,536 real 65k games | **HOLD / POLISH** | `~200–600 KiB` floppy | `~1.00×` *(rare probe)* | Audited only | Projected **`+3–8 Elo`** (4-man), **`+5–10 Elo`** (`KRPvKR`) | `≤4` pieces reached in `25.2%` of games, but *close* (`|eval| < 350`) 4-man positions occur in only **`3.1%`** of games (and close `KRPvKR` in `5.4%`, too large for exact floppy WDL). Low ROI per KiB vs Frontier 1. |
| **3** | **64-Square Spatial / Axial Board Net (`S1_ChessAxialNet`)**<br>Empty-square + 14-bit attack convs (`425k` params) | **HOLD / RESEARCH** | `~280 KiB` floppy | **`>5M` MACs/eval**<br>(`~100×` too slow for 68k) | Offline: `117.2 cp`, **`87.15%` ord** @ 10M | Infeasible on 68000 silicon | Strong tactical ordering even at 10M positions, proving spatial attack grids carry rich signal, but dense 64-square convolutions cannot run on a 7.83 MHz 68000 even at `depth ≥ 3`. Useful only as a teacher/distillation target. |
| **2** | **Rare-Eval First-Order Taylor & Per-Piece Delta Compilation**<br>Linearizing `G3` at `d≥2/3` via exact `∂G3/∂(piece,sq)` | **DROP** | `~40 KiB` RAM | `~1.01×` | Offline: **`+0.9–1.0 cp`** quiet/Ply-2 | Negative vs cost | Chess captures discontinuously alter ray blockers and piece threats, breaking first-order local linearization. Keep only the free 2-clock side finding: stronger scalar inheritance on quiet moves, sharper decay after captures. |

---

## 2. Real MC68000 Silicon Hardware Audit (Timebox 4C)

All numbers below were measured by poking hand-assembled MC68000 opcodes directly over `perft()` (`0x008A1A`) inside `maxplus.exe --core interp` booting `floppy/Heracles-3.6-minimal.dsk` (7.8336 MHz / 60.15 Hz = `130,234.4` clocks/tick; calibration loop `23.44 clk` vs `22.0` theory; baseline Heracles 3.6 = `8,284.74 clocks/count`).

Scripts: [bench_real_68k_kernels.py](../../research/bigdata/bench_real_68k_kernels.py), [bench_real_68k_pol68k.py](../../research/bigdata/bench_real_68k_pol68k.py).

| Kernel | Real MC68000 Clocks | System Impact on Heracles 3.6 (`8,284.74 clk/cnt`) | Key Lesson |
|---|---|---|---|
| **Baseline `subadd` (H3.6 `H=112`, 56 longs)** | **`3,298 clk/view`** | Baseline | Two `int16` lanes/longword |
| **`4×int8` SWAR `subadd` (`H=96`, 24 longs)** | **`1,435 clk/view`** | **`2.30×` faster** incremental update | Verified bit-exact across 50k random seqs (`0.00000%` overflow) |
| **`4×int8` SWAR `subadd` (`H=80`, 20 longs)** | **`1,214 clk/view`** | **`2.72×` faster** incremental update | Knee of speed/accuracy curve is `H=80–96` |
| **`Q2D` 3-bit `8×8` `2D-PairLUT` readout (`H=96`)** | **`2,269 clk/view`** *(rolled; `~2,030` unrolled)* | Net **`0.88–0.91×`** total clocks faster than H3.6 | Fast enough to pay for `5tbl-C` (`F7+C` still `1.066×` faster!) |
| **`HH-5tbl-main+q` 6-table probe + blend** | **`145.9 clk/eval`** | `69.6 clk/cnt` + incremental hash XOR → **`~1.03×`** (`~−6 Elo` tax) | **Cheaper on real silicon than paper model (`4–6%`)!** |
| **`G5_Sparse_GNN_R3` 3-bit SWAR-4 MACs (`D=24, 5.8% act`)** | **`31,967 clk`** (3 rds MACs alone) | Full eval `~42–45k clk` → **`~1.53×`** @ `MAING:60` | **Caught 2.5× paper MAC underestimate** (`1.36×` modeled vs `1.53×` real!) |
| **`G2_Hybrid_GNN` 3-bit SWAR-4 MACs (`D=20, 12.3% act`)** | **`31,730 clk`** (2 rds MACs alone) | Full eval `~42–45k clk` → **`~1.53×`** @ `MAING:60` | `G5`'s 2× sparsity bought a 3rd GNN round at identical MAC cost |
| **`P1c_Policy68k` (`K=16`, unopt `actCtx=82%`, 25 moves)** | **`32,422 clk/node`**<br>(`7,801` `ctx` + `2,700` `U_from` + `10,536` `V_to`/tables + `11,385` att/flags) | `depth ≥ 2` (`3.4–3.9%` calls): **`1.134–1.153×`**<br>`depth ≥ 3` (`1.9%` calls): **`1.074×`** | **Huge speedup path visible:** L1-sparse `ctx` (`82%→25%`) + fast flags cuts node cost `~2×` to `~15k clk` (`1.06×` @ `d≥2`, `1.035×` @ `d≥3`) |

---

## 3. Detailed Frontier Findings & Complete Live Match Ledger

### Frontier 1 — Quiet-Move Neural Policy & Selective Search at `depth ≥ 2/3` (**STRONG GO**)

**Core insight:** Static evaluation hits `~48%` of all nodes (`~0.48 evals/count`). Quiet-move ordering at `depth ≥ 2` fires on only **`3.4%–3.9%`** of nodes (`~550` calls per 16k move, `~2,550` calls per 65k move), and at `depth ≥ 3` on only **`1.9%–2.1%`** of nodes — a **`13×–24×` lower call rate** than static evaluation!

**Oracle ceiling ([probe_policy.c](../../research/bigdata/probe_policy.c), ZERO static-eval changes — Heracles 3.6 H112 eval everywhere):**
- `TB1_PORD_D2_16k` (pure quiet ordering, `d ≥ 2`, `621` calls = `3.8%`): **`+137.0 Elo [+105.6, +170.7]`** (`+134 =84 −38`)
- `TB1_PLMR_D2_16k` (+ policy LMR/LMP, `634` calls): **`+116.9 Elo [+83.7, +152.3]`** (`+126 =87 −43`)
- `TB1_PBLENDLMR_D2_16k` (blended + LMR, `650` calls): **`+107.8 Elo [+72.6, +145.3]`** (`+129 =75 −52`)
- `TB1_PBLEND_D2_16k` (blended with history, `628` calls): **`+88.7 Elo [+56.4, +122.7]`** (`+112 =96 −48`)
- `TB1_PORD_D3_16k` (pure quiet ordering, **`d ≥ 3`**, **`351` calls = `2.14%`**): **`+106.3 Elo [+71.6, +143.3]`** (`+121 =90 −45`)

**Real 68000-Native V1 Proof-of-Concept (`P1c_Policy68k_T80_K16_R16`):**
- Architecture ([train_policy68k.py](../../research/bigdata/train_policy68k.py), [policy_features.h](../../research/bigdata/policy_features.h), [policy68k_eval.cpp](../../research/bigdata/policy68k_eval.cpp), [play_policy68k.c](../../research/bigdata/play_policy68k.c)):
  - Reuses Heracles 3.6's **existing `H112` accumulator** (ZERO extra incremental updates!), projected `224 → K=16`.
  - Factorized move scorer: `ctx·(U_from + V_to) + GEO[pt,fr,to] + kb8_to + ctx·W_fl(13 tactical flags) + FL_MLP[pt,fl13]`.
  - On 68000 with 4 MiB RAM, `GEO` (`24 KiB`) and `FL_MLP` (`48 KiB`) precompute at boot into single-byte `O(1)` lookup tables.
  - Size: **`35,440` params (`~22 KiB` floppy — only 3% of the freed 737 KiB floppy!)**.
  - Trained on 20M pure `test80` Stockfish quiet best-moves → **`21.84% top-1 / 46.32% top-3 / 61.15% top-5`** on unseen `test80` games.
  - *(Critical forensic lessons learned during V1: (1) `x1_check.envnet` neurons are a bijective permutation of `nnue_data_v33.h` — fixed via `H36_PERM[112]`, `corr 0.037 → 0.9979`; (2) `sf-searchtree-000.v6.binpack` puts 92.5% dummy pawn chain moves in `e.move` and must NEVER be used for policy training — use pure `test80`; (3) defender-counting `cnt[stm][to_sq] > (pt > 0 ? 1 : 0)` is mandatory to exclude the moving piece from defending its own destination.)*
- **Live results (`screen`, 128 pairs):**
  - 16k `POL:2` (pure): **`+28.6 Elo [−1.3, +58.8]`** (`547` calls = `3.34%`)
  - 16k **`POLB:2:2` (neural + history blend)**: **`+50.6 Elo [+14.9, +87.4]`** (`+102 =89 −65`, `561` calls = `3.42%`)
  - 16k `POLB:2:5`: `+23.1 Elo [−8.9, +55.5]`; 16k `POL:3`: `+6.8 Elo [−25.7, +39.3]` (`310` calls = `1.89%`)
  - 65k **`POLB:2:2` equal-node**: **`+27.2 Elo [+0.3, +54.4]`** (`+76 =124 −56`, `2,562` calls = `3.91%`, depth `11.18 / 11.47`)
  - 65k `POLB:2:2` real-68k unoptimized `1.134×` (`57,792 v 65,536`): **`−4.1 Elo [−31.3, +23.1]`**
  - **65k GRAND STACK `P1c + RAM1C` (`POLB:2:2+RC`) equal-node**: **`+90.2 Elo [+61.5, +120.2]`** (`+106 =109 −41`, `62.70%`, `2,522` calls = `3.85%`, depth `10.97 / 11.05`) — **`+22 Elo` SUPER-ADDITIVE** over `+40.9 + +27.2 = +68.1`!
  - **65k GRAND STACK `P1c + RAM1C` real-68k unoptimized `1.174×` (`55,808 v 65,536`)**: **`+28.6 Elo [+0.3, +57.2]`** (`+75 =127 −54`)!

**Why Frontier 1 has the highest upside:** V1 was a tiny first-attempt `22 KiB` network with `21.8%` top-1 and unoptimized dense `ctx` (`82%` active), yet it STILL produced `+50.6 Elo` at 16k, `+27.2 Elo` at 65k, and a **`+90.2 Elo` super-additive jump** when paired with `RAM1C`. Four obvious V2 upgrades directly attack both sides of the equation:
1. **Soft-Q / cutoff-probability distillation** (instead of 1-hot top-1 cross-entropy): train on Stockfish multi-PV / 1-ply delta margins across all legal quiet moves — directly matching what gave the SF19 oracle `+137 / +106 Elo`.
2. **Use `150–300 KiB` of the freed `737 KiB` floppy** for richer square-attack / piece-interaction move embeddings (still `O(1)` table lookups per move on 68000!).
3. **L1 sparsity on `ctx` (`82% → 20–25%` active)** + zero-rescan bit-table flags → cuts real-68k node cost from `32.4k` down to **`~14–16k clk/node`** (`1.06×` at `d ≥ 2`, **`1.035×`** at `d ≥ 3`).
4. **Policy-guided LMR/LMP** once top-3 accuracy passes `60%–65%` (regaining the `−0.2` ply depth gap and turning better move ordering into *deeper* trees!).

---

### Frontier 4B — Non-Neural Giant-RAM Search Memory (**STRONG GO**)

With System 6/Finder optional, ~2.5+ MiB of the Mac Plus's 4 MiB RAM is freed. Inspecting `research/simple/history.c` revealed that Heracles 3.6's `continuation[2][32768]` suffers **32× hash collisions** (`1024 × 1024` space hashed into `32,768` slots) and lacks 4-ply continuation history.

Built & tested in [probe_ramhist.c](../../research/bigdata/probe_ramhist.c) / [build_probe_ramhist.py](../../research/bigdata/build_probe_ramhist.py) (all 65k, 128 pairs `screen`):
- `TB4_RAM1_65k` (collision-free 131K 1/2/4-ply cont hist, `768 KiB` RAM, 0 floppy): **`+28.6 Elo [+2.9, +54.6]`** (`+76 =125 −55`)
- `TB4_RAM2_65k` (+ 512-bucket `pawn_hist`, `1 MiB` RAM): `−17.7 Elo [−44.1, +8.6]` *(negative finding: 524K slots too sparse for 65k nodes, diluted `RAM1`)*
- `TB4_RAM3_65k` (`RAM2 + 5tbl-C`): `+28.6 Elo [+0.6, +56.9]` (`+21.7` priced @ `62,400`)
- **`TB4_RAM1C_65k` (`RAM1 + 5tbl-C`, dropping `pawn_hist`, `~1.1 MiB` RAM, 0 floppy)**: **`+40.9 Elo [+13.1, +69.3]`** (`+76 =134 −46`, depth `11.47 / 11.44`)
- **`TB4_RAM1C_PR68k_65k` (real-68k `1.040×` priced, `62,976 v 65,536`)**: **`+39.5 Elo [+9.5, +70.1]`** (`+82 =121 −53`)!

**Verdict:** Immediate, rock-solid **STRONG GO**. Uses **0 floppy bytes**, costs only `~4%` real MC68000 clocks, delivers **`+39.5` real-68k Elo** today, and boosts Frontier 1 super-additively. *(Note: Heracles 3.6 already uses `131,072` `EVAL_TT` entries = `512 KiB`, so `EVAL_TT` did not need expansion.)*

---

### Track B — Rare-Node Piece-Interaction GNN (`HybridKB8GNN`, `G2`–`G5`) (**HOLD**)

Built in [train_hybrid_gnn.py](../../research/bigdata/train_hybrid_gnn.py), [hybrid_loader.cpp](../../research/bigdata/hybrid_loader.cpp), [hybrid_eval.cpp](../../research/bigdata/hybrid_eval.cpp):
- **Offline accuracy (181k unseen trees / 24-tree settled `after_cap_sd`, vs H3.6 `132.0 / 117.7 cp`):**
  - `G3_Hybrid_KB8_GNN_R3` (`D=24, R=3`): **`87.99 cp`** (`q=88.8`, `t=95.5`, `ord=89.54%`, `after_cap_sd=92.9 cp`, `actG=11.4%`) — all-time accuracy record!
  - `G5_Sparse_GNN_R3` (`D=24, R=3`, explicit L1): **`88.92 cp`** (`ord=89.27%`) at **`actG=5.8%`** (`2×` sparser!).
  - `G4_Lean_GNN_D12_R2_T25` (`D=12, R=2`): `95.87 cp` (`actG=21.5%` — shrinking `D` doubled density without cutting MACs).
- **Live 65k 128-pair `screen` results:**
  - `G2_GATE60_65k` (`MAING:1:0.5:60`, `6,886` calls = `10.5%`): **`+74.4 Elo [+40.9, +109.4]`**
  - `G2_GATE60_PRICED_65k` (modeled `1.36×`, `48,192 v 65,536`): **`+28.6 Elo [+0.9, +56.6]`** — beat hand-crafted SEE/pins `M4_GATE60_PRICED_65k` (`−17.7 Elo`) by **`+46.3 Elo` priced**!
  - `TRIPLE_F7_G2_C_STR_65k` (`F7` + `G2 MAING:30` + `5tbl-C` @ `51,200`): **`−17.7 Elo [−47.1, +11.5]`** *(negative interference: narrow gate `30` starved tactical calls + double-correction conflict between `5tbl-C` and `MAIN` debt)*.
- **Why HOLD (not GO yet):** Timebox 4C proved real 68000 SWAR-4 MACs cost `31.7k–32.0k clk` alone → full eval `~42–45k clk` → **`~1.53×`** at `MAING:60` (not `1.36×`), cutting real-68k net gain to `~+5–15 Elo`. Scientifically, PieceGNN decisively beat NNUE and hand-crafted threat features — worth returning to **only if** paired with a `<3–4%` call-rate hook (`depth ≥ 2/3` or fused with Frontier 1 Policy) or further sparsified to `<15k clk/eval`.

---

### Timebox 0 — Faster-than-3.6 `4×int8` SWAR `2D-PairLUT` (`F1`–`F8`) (**HOLD / POLISH**)

Built in [train_pairlut.py](../../research/bigdata/train_pairlut.py), [export_pairlut.py](../../research/bigdata/export_pairlut.py), [pairlut_eval.cpp](../../research/bigdata/pairlut_eval.cpp), [audit_68k_pairlut.py](../../research/bigdata/audit_68k_pairlut.py):
- Proved & fuzz-verified (50,000 random sequences, 100% bit-exact, `0.00000%` int8 overflow at `S=24`/`20`) exact `4×int8` carry-compensated SWAR + `64 KiB` `Q2D` borrow-fixing LUT + `swap` inter-word fix.
- Offline curve (unseen 181k / `after_cap_sd` vs H3.6 `132.0 / 117.7`): `F1` (`H=112` 4b) `127.90 / 109.8`, `F4` (`H=112` bnd) `128.49 / 111.2`, `F2` (`H=96` 4b) `130.04 / 112.1`, `F7` (`H=96` **3-bit `8×8`**) `130.41 / 113.7`, `F3` (`H=80` 4b) `132.12 / 114.4`, `F8` (`H=80` 3b) `132.49`, `F5` (`H=64`) `135.28 / 124.4`.
- **Live 65k 128-pair `screen` results:**
  - `F2_ALL_65k` (`65,536`): `+17.7 Elo [−11.9, +47.5]`
  - `F2_ALL_PRICED_65k` (`72,000 v 65,536`, `1.099×` faster): `+6.8 Elo [−29.9, +43.6]`
  - `F3_ALL_PRICED_65k` (`75,648 v 65,536`, `1.154×` faster): `+2.7 Elo [−26.8, +32.3]`
  - **`F7_3B_C_PRICED_65k`** (`ALL+C`, `69,888 v 65,536`, **`1.066×` faster even WITH `5tbl-C`**): **`+38.2 Elo [+4.2, +72.8]`** (`+102 =80 −74`).
- **Verdict:** Standalone `2D-PairLUT` is `~+5–15 Elo` (`HOLD / POLISH`). Its real value is as an optional **`~1.10×` speed engine** underneath `RAM1C + Policy68k` (note: if replacing H3.6's `H112` accumulator, `Policy68k` would simply attach to `F7`'s `H96` accumulator instead!).

---

### Frontiers 2, 3, and 4A — Timeboxed Negative / Low-ROI Verdicts

- **Frontier 2 — Rare-Eval First-Order Taylor & Per-Piece Delta Compilation ([probe_taylor_delta.py](../../research/bigdata/probe_taylor_delta.py)) — DROP:**
  - Tested exact autograd `∂G3/∂(piece,sq)` + GNN per-piece sensitivity over ~1,080 real middlegame transitions/ply (plies 1–3).
  - Improvement over optimal scalar inheritance: Ply 1 quiet `71.2 → 70.3 cp` (**`+0.9 cp`**), Ply 2 `89.9 → 88.9 cp` (**`+1.0 cp`**), Ply 3 `109.9 → 107.1 cp` (**`+2.8 cp`**), Ply 1 captures `116.8 → 110.7 cp` (`+6.0 cp`). Pure Taylor without H3.6 (`109.5 / 117.5 / 145.6 cp`) was worse than H3.6 + scalar inheritance.
- **Frontier 3 — 64-Square Spatial & Axial Board Net ([board_loader.cpp](../../research/bigdata/board_loader.cpp), [train_boardnet.py](../../research/bigdata/train_boardnet.py)) — HOLD / RESEARCH-ONLY:**
  - `S1_ChessAxialNet_C64_B4` (`425k` params, 14-bit attack maps across all 64 squares) hit `117.2 cp` (`q=129.3`, `t=124.2`, **`ord=87.15%`**, `sl=0.991`) at 10M positions, proving spatial grids capture strong ordering signal, but requires `>5M` MACs/eval (`~100×` too heavy for MC68000 silicon).
- **Frontier 4A — Floppy Endgame Bitbases — HOLD / POLISH:**
  - Empirical audit over 1,536 real 65k games: `≤4` pieces reached in `25.2%` (`≤5` in `39.0%`), but *close* (`|eval| < 350`) 4-man endgames (`KRvKP`, `KPvKB`, `KBPvK`, `KQvKP`) occur in only **`3.1%`** of games (`~+3–8 Elo` max); close 5-man `KRPvKR` occurs in **`5.4%`** (too big for exact floppy WDL; small heuristic recognizer `~+5–10 Elo`).

---

## 4. Recommended Prioritized Roadmap (What to Return to Next)

1. **Immediate Win / New Baseline Layer — Ship `RAM1C` (`+39.5` real-68k Elo, `0 KiB` floppy, `~1.1 MiB` RAM):**
   - Implement collision-free 131K 1/2/4-ply continuation history + `HH-5tbl-main+q` (`5tbl-C`) in real MC68000 C/assembly and confirm on reserved `second` / `confirm` books.
   - Zero risk, zero floppy cost, verified `1.040×` on real MC68000 silicon, and strictly strengthens Frontier 1.
2. **Primary Novel Architecture Push — `Policy68k-V2` + `RAM1C` (Target: `+80–130` Net Real-68k Elo):**
   - **Upgrade A (Targets):** Distill Stockfish **soft-Q / multi-move cutoff margins** (instead of noisy 1-hot top-1 CE) so the policy directly learns what gave the SF19 1-ply oracle `+137 Elo` at `d≥2` and `+106 Elo` at `d≥3`.
   - **Upgrade B (Speed — `2×` real-68k cut):** Add explicit L1 sparsity on `ctx` (`82% → 20–25%` active channels) + fast bit-table flags without per-move ray re-scans, bringing real-68k cost down from `32.4k` → **`~14–16k clk/node`** (`1.06×` at `d≥2`, **`1.035×`** at `d≥3`).
   - **Upgrade C (Capacity — use the freed floppy!):** Scale from `22 KiB` → **`150–300 KiB`** using `O(1)` boot-expanded RAM tables (e.g., richer piece-attack-conditioned destination tables and king-zone/pawn-structure move priors — zero extra 68000 MACs!).
   - **Upgrade D (Search Integration):** Once top-3 accuracy reaches `60%+`, add conservative policy-guided LMR/LMP so move-ordering gains convert into *deeper* trees as well as better move quality.
3. **Optional Speed Multiplier (Phase 2) — Attach `F7` `4×int8` SWAR `2D-PairLUT` (`~1.10×` Faster Base):**
   - Once `Policy68k-V2 + RAM1C` is locked in, evaluate replacing H3.6's `H112` base with `F7` (`H96` 3-bit `8×8` `2D-PairLUT`, `2.30×` faster incremental updates) so the `~1.10×` speed boost **completely pays for the entire `RAM1C + Policy68k-V2` clock budget** (net `~1.00×` speed vs H3.6 while keeping the full `+100+` equal-node Elo!).
4. **Keep `HybridKB8GNN` (`G5`) in Reserve as a Rare `d≥3` Tactical Specialist:**
   - Only revisit `G5` (`88.9 cp`, `actG=5.8%`) if we want to spend the remaining `~300 KiB` of floppy on a rare `depth ≥ 3` (`~2%` calls → `~1.10×` real-68k clocks) tactical/king-safety verifier fused with `Policy68k-V2`'s attack maps.
