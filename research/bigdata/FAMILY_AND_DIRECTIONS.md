# Family Pricing Experiments, Honest Hardware Accounting, and Future Architectural Directions

**Date:** 2026-12-29  
**Scope:** Follow-on phase to [FRONTIERS.md](FRONTIERS.md), directly responding to the independent audit in [research/referee/README.md](../referee/README.md) and the hardware bounds in [research/boot/README.md](../boot/README.md).  
**Integrity note:** `heracles/engine/`, `heracles/mac/`, `heracles/releases/3.6/`, `research/simple/`, `research/referee/`, and the reserved confirmation books (`second`, `confirm`) remain completely untouched. All live matches below were played on the referee's unseen TWIC 1570–1577 book (`research/referee/starts.jsonl.gz`, paired color-reversed, cluster-aware 95% confidence intervals).

---

## 1. Executive Summary & Honest Status

Following the referee's **"Price Families, Not Positions"** breakthrough, we solved the referee's Kill-Test #1 (`make_move` / `in_check` / `see_ge` elimination), pushed offline Family Judge RMSE from `94.7 cp` down to `74.8 cp` on `214,252` held-out TWIC families, built two full C++20/C11 search drivers (`family_v2.exe` and `joint_family.exe`), measured real cycle-accurate MC68000 kernel timings on `maxplus.exe --core interp`, and ran **36 live matches** (`16k` and `65k` counts) on `research/referee/starts.jsonl.gz`.

**The unvarnished headline after stripping out an accounting error we caught in our own mid-phase runs:**

1. **Kill-Test #1 (`FAMH`) is cleanly solved.** Replacing ~21× `see_ge` + ~21× `make_move` + ~21× `in_check` per family with one shared `policy_attack_maps_cnt()` call, an 8-ray pin-mask, an O(1) discovered-check + battery-behind-mover check, and lazy `see_ge` on only the `10.9%` (`~3.1`/family) contested squares lost **0.0 Elo** (`+52.0 [+30.0, +74.4]` vs referee's `+52.0 [+28.1, +76.3]`, identical `57.42%` win rate).
2. **Equal-node Family Pricing scales impressively:** `F2_J10_SP_65k` (`M4` + 128 O(1) board threats + `delta16_sp` on `H3.6` base) scored **`+104.9 Elo [+82.4, +128.3]`** at `65,536` equal counts (`25.5%` fewer NNUE evals), and with `RAM1C` at `16k` (`F2_J10_SP_RC_16k`) hit **`+144.9 Elo [+120.7, +170.6]`** (`28.4%` fewer evals, matching the referee's full SF19 oracle).
3. **HOWEVER, under 100% hardware-honest single-accumulator MC68000 pricing, current `price_family()` has a `4 : 1` clock deficit.** It spends **`45,000–63,000 clk/fam`** to save only **`~11,800 clk/fam`** of skipped Heracles 3.6 NNUE evaluations (`26%` of `3,314 clk/cnt`). On the referee's measured `249–318 Elo/doubling` speed curve, that `1.28×–1.45×` net slowdown puts every family pricer in a **`−90` to `−140 Elo` clock hole** before it wins a single Elo of chess strength.
4. **Critical accounting correction on two earlier 65k runs:** Our two highest-scoring priced 65k runs — `F2_J5_SP_PR68k_65k` (`+40.2 Elo` at `53,248 v 65,536`) and `F2_J10_SP_PR68k_65k` (`+34.7 Elo` at `48,960 v 65,536`) — **were over-credited**: they ran on `H3.6` base while reading `F7`/`M4` accumulators in the Judge, yet their budgets credited `F7` base's `−870 clk/cnt` speedup and treated `F7`/`M4` accumulators as free. Once we enforced a single-accumulator `H3.6`-native engine (`Joint_K16_H36[_T3]`), every `d≥1` run landed between **`−43.0` and `+17.7 Elo`** priced, and our strongest 100%-honest priced 65k result was **`+27.9 Elo [+7.6, +48.4]`** (`JFH36_D2_RCS_PR68k_65k`, `52,736 v 65,536`, `~44 KiB` floppy, `4 MiB` RAM — of which **`~+22 Elo` came from `RAM1C+S`**).
5. **Why we are pausing to review:** Over the last several iterations we fell into tweaking Judge layer widths (`16→8`, `24→16`, `32→16`), calibration modes (`per-bkt` vs `global`), and `ctx` wiring inside a `50,000 clk/fam` envelope. Small `±5,000 clk/fam` tweaks cannot escape a `4:1` clock hole. The data now points strongly toward stepping back to pursue higher-leverage architectural shifts — especially **surfing *with* the `250–318 Elo/doubling` slope via a faster `0.78×–0.85×` base evaluator + `677 KiB` zero-runtime-cost floppy L0 bucketing + shift/XOR-hashed `RAM1C+S`**, or **re-architecting family pricing down to `< 12,000–15,000 clk/fam` (`~1.00×–1.05×`)** after decomposing which parts of `price_family()` actually earn Elo per 1,000 clocks.

---

## 2. Hard Platform & Referee Constraints Adopted

All budgets and conclusions below obey the measured Macintosh Plus limits:

- **CPU:** 7.8336 MHz MC68000 (`Heracles 3.6` baseline = **`8,284.74 clk/cnt`**; NNUE ≈ `40%` = **`3,314 clk/cnt`**; `MULS` ≈ 70 cycles, `ADD.L` register-to-register = 6–8 cycles, indexed byte/word LUT loads = 14–18 cycles).
- **Floppy (`Heracles-3.6-minimal.dsk`, ROM-only boot):** `125,862` bytes used → **`677 KiB` (`693,248` bytes) free** ([research/boot/README.md](../boot/README.md)).
- **RAM (`4 MiB` total):**
  - Keeping full `1 MiB` TT + `512 KiB` eval cache: **`319 KiB` (`318,978` bytes) free application heap** (`~188 KiB` safe before risking optional caches).
  - With `+S` (halving TT → `512 KiB` and eval cache → `256 KiB`, verified by the referee at **`+9.5 [−11.4, +30.5]` Elo**, i.e., `0` Elo cost at 65k): **`~1,087 KiB` free RAM**.
- **RAM compatibility constraint:** `RAM1C` needs **`885 KiB`** RAM (`131K` collision-free 1/2/4-ply continuation history + 5-table corrhist). Therefore:
  - `H3.6` base (`0` extra RAM) + `RAM1C` (`885 KiB`) + compact family tables (`55–170 KiB`) = **`940–1,055 KiB ≤ 1,087 KiB`** → **FITS in 4 MiB via `+S`**.
  - `F7` (`96 KiB` 3-bit `2D-PairLUT` + `~576 KiB` folded `KB8` `H=96` int8 L0 = `~672 KiB` RAM) + `RAM1C` (`885 KiB`) = **`~1,557 KiB > 1,087 KiB`** → **DOES NOT FIT together in 4 MiB RAM** unless the fast base is shrunk (e.g., `H=64` `4×int8` folded `KB8` ≈ `384 KiB` + `64 KiB` 3-bit LUT = `448 KiB` RAM, leaving `~639 KiB` for a trimmed `RAM1C`, or `KB4` folded = `192 KiB` RAM leaving full `885 KiB` `RAM1C`!).
- **Real Elo/speed slope (`research/referee/exchange.py`):** For `9–25%` speed perturbations around Heracles 3.6, the slope is **`249–318 Elo/doubling`** (much steeper than the `141 Elo/doubling` global curve; `173` at half counts `65k`, `162` at `164k`). Therefore, linear extrapolations from `141` are banned — every architecture must be verified via actual node-handicapped priced matches.
- **Honest `RAM1C` clock cost (`research/referee/ramcost.py`):** Measured **`+8.7%` net clocks** on real 68000 silicon (of which roughly a third comes from a naive `MULS` hash that can be replaced with a 4-cycle shift/XOR, projecting `~+5%` once optimized; all priced runs below use the conservative `+8.7%` figure).

---

## 3. Technical Milestones Completed

### 3.1 Kill-Test #1 Solved: `FAMH` (Zero `make_move`, Zero `in_check`, `9×`-Reduced Lazy `see_ge`)

Implemented in [fam_v2_eval.cpp](fam_v2_eval.cpp), [family_v2_play.py](family_v2_play.py), and reused identically in [joint_family_eval.cpp](joint_family_eval.cpp):

- Verified **100% bit-exact search parity** with the referee's `family2.exe` in `FAM:J` mode (`["b1c3",22,7,16384,616,5781]`).
- **Why pure zero-SEE (`FAMF`) failed (`+52.0 → +17.0 Elo`, `−35 Elo`):** Forensic auditing across 50,000 families showed `100%` of `FAMF`'s false unsafes (`8,600` moves) came from:
  1. Marking `cnt[en][to] > other_def` as losing (which falsely flagged safe pawn pushes and equal exchanges as `-900 cp` blunders), and
  2. Pieces moving along a ray directly in front of a friendly battery slider (`R`/`Q`), where `other_def` was `0` before the move.
- **How `FAMH` solved it with 0.0 Elo loss:**
  1. Single shared `policy_attack_maps_cnt()` (`att[2][64]`, `cnt[2][64]`) + 8-ray pin-mask around own king (eliminates illegal pinned moves without `make_move`).
  2. Direct check (`fl` bit 12) + O(1) discovered-check ray scan (`0` check classification errors out of `17,672` moves).
  3. 6-line battery-behind-mover check when `other_def == 0` and moving along an orthogonal/diagonal ray.
  4. **Lazy `see_ge`** called ONLY on the `10.9%` (`~3.1` moves/family) genuinely ambiguous contested squares (`en_to != 0 && !(en_to & cheap_mask) && other_def > 0`) — a `9×` reduction in `see_ge` calls with **zero `make_move` and zero `in_check`**.
- **Verification (`256` TWIC starts, `16,384` nodes):**
  - Referee full-SEE `fam-J-frozen`: `+52.0 [+28.1, +76.3]` (`57.42%`)
  - Pure O(1) `F2_NOSEE_16k` (`FAMF:J`): `+17.0 [−5.0, +39.1]` (`52.44%`)
  - **`F2_FAMH_16k` (`FAMH:J`)**: **`+52.0 [+30.0, +74.4]`** (`57.42%`, `26.3%` fewer evals) — **exact parity**.

### 3.2 Offline Family Judge Progression (`94.7 cp → 74.8 cp`) & The Blind-Spot Discovery

All offline judges were trained on the referee's `2,170,215` real-search training families (`pilot.load()`, `held == 0`) and evaluated on the `214,252` held-out unseen families in `research/referee/build/full0..2.bin`.

**Key feature discovery (`−20.4 cp` on Stockfish parent alone):** Because `mean(SF19(quiet_children))` is an *after-quiet-move* quantity (turn flips to opponent without capturing any threatened piece), `SF19(parent)` alone still had `89.5 cp` error against `SF19(quiet_children)`, whereas `SF19(parent) + 128 O(1) board-threat/fork features` (computed from the exact same `att[2][64]`/`cnt[2][64]` map) dropped linearly to **`69.1 cp`**.

**Second key discovery (`M4 T3` natural sparsity):** `M4`'s tactical threat accumulator (`H_tac = 48` per view = `96` dims, `694 × 48` int8 = `32.5 KiB` floppy) is naturally **`16.3%` active** (`15.6 / 96` nonzero channels), making it very cheap to compute on demand at family nodes (`5,431 clk/fam` on real 68000 silicon).

**Third key discovery (overall RMSE vs blind-spot RMSE):** On a 5,000-family audit of `full0.bin` comparing all deployed C++ judges directly:

| Model (C++ verified on `full0.bin`) | Inputs to Judge | Overall `SF19` RMSE | Close-Game RMSE (`\|H3.6\|<150`) | **Blind-Spot RMSE** (`\|SF19−H3.6\|>150`) | `corr(drop)` | `DeltaSD` | Live `16k` Equal Elo (`H3.6` base) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `judge-frozen32f` (referee) | `H3.6` (`224`) + `78` fl → `32→16` | `92.3 cp` | `74.6 cp` | `138.4 cp` | `0.6324` | `51.47 cp` | `+52.0` (`n=256`) |
| `J1_H36_16_8.fj2` | `H3.6` (`224`) + `128` thr + `78` fl → `16→8` | `86.8 cp` | — | `126.6 cp` | — | `51.47 cp` | `+37.5` (`n=256`) |
| `J1_H36_32_16.fj2` | `H3.6` (`224`) + `128` thr + `78` fl → `32→16` | `85.9 cp` | — | `125.8 cp` | — | `51.47 cp` | *(not played)* |
| `J1_H36_T3_16_8.fj2` | `H3.6` (`224`) + `M4 T3` (`96`) + thr + fl → `16→8` | `81.6 cp` | — | `116.2 cp` | — | `51.47 cp` | `+34.7` (`n=256`) |
| `J1_H36_T3_24_16.fj2` | `H3.6` (`224`) + `M4 T3` (`96`) + thr + fl → `24→16` | `82.7 cp`* | — | — | — | `51.47 cp` | *(not played)* |
| **`J1_H36_T3_32_16.fj2`** | `H3.6` (`224`) + `M4 T3` (`96`) + thr + fl → `32→16` | **`78.5 cp`** | — | **`110.9 cp`** | — | `51.47 cp` | **`+69.4`** (`n=256`) |
| `Joint_K16_H36.jfam` (per-bkt / glob) | Shared `ctx[16]` (`H3.6`+thr) + `h36_sc` + thr + fl → `24→16` | `81.7 / 80.3 cp` | `66.3 cp` | `120.4 cp` | `0.7004` | `52.11 cp` | `+23.1 / +103.4` (`n=128`; **`−11.5 / −43.0` @ 51k!**) |
| `Joint_K16_H36_T3.jfam` (per-bkt / glob) | Shared `ctx[16]` (`H3.6`+`T3`+thr) + `h36_sc` + thr + fl → `24→16` | `75.9 / 74.7 cp` | `62.8 cp` | `110.7 cp` | `0.7393` | `52.09 cp` | `+36.8 / +74.4` (`n=128`) |
| `Joint_K16_F7.jfam` | Shared `ctx[16]` (`F7 KB8`+thr) + `f7_sc` + thr + fl → `24→16` | `79.8 cp` | `63.4 cp` | `111.7 cp` | `0.7072` | `52.06 cp` | `+50.6` (`n=128`) |
| **`Joint_K16_F7_T3.jfam`** | Shared `ctx[16]` (`F7 KB8`+`T3`+thr) + `f7_sc` + thr + fl → `24→16` | **`75.9 cp`** | `62.5 cp` | **`103.6 cp`** | `0.7194` | `52.40 cp` | **`+88.0`** (`n=256`) |
| **`J5_PreF7_Frz_Thr.fj2`** | `F7 KB8` (`192`) + `128` thr + `78` fl → `64→32` | `81.1 cp` | `63.1 cp` | `113.5 cp` | `0.6902` | `51.47 cp` | **`+85.9`** (`n=256`) |
| **`J10_M4_32_16.fj3`** | `M4` (`KB8+T3` L2/L3 `60`) + `128` thr + `78` fl → `32→16` | **`73.4 cp`** | **`60.6 cp`** | **`100.5 cp`** | `0.7303` | `51.47 cp` | **`+73.7`** (`+104.9` @ 65k!) |

*\*`J1_H36_T3_24_16.fj2` value is on the full 214k `full0..2.bin` test set (where `32_16` scored `82.1 cp` and `16_8` scored `83.7 cp`); all other rows in this table are C++ outputs on `full0.bin[:5000]`.*

Also verified offline on `214,252` families:
- Fine-tuning `KB8` (`663k` weights) on `2.1M` TWIC families **overfits** (`83.2 cp` frozen pretrained `F7` → `86.3 cp` fine-tuned; training `KB8` from scratch got `99.3 cp`).
- L1-sparse `delta16_sp.pol68k` achieves `53.63 cp` within-family SD (vs `52.98 cp` dense) at only **`32.2%` active context channels (`5.2 / 16`)**.
- Linear-only Family Judge (`J11_Lin`, `F7 + M4 T3 + thr + fl`) plateaued at `95.4 cp` — confirming nonlinearity is essential for threat-board interactions.

---

## 4. Real MC68000 Silicon Micro-Benchmarks (`maxplus.exe --core interp`)

Measured using exact 68000 assembly kernels in [bench_real_68k_family.py](bench_real_68k_family.py) and [bench_real_68k_joint.py](bench_real_68k_joint.py) against `Heracles 3.6` baseline (`8,284.74 clk/cnt`, `NNUE = 3,314 clk/cnt`):

### 4.1 Per-Family Component Breakdown

| Component inside `price_family()` | Measured Real-68k Clocks/Family | Share of `~51k` Budget | Notes |
| :--- | ---: | :---: | :--- |
| Shared `att[2][64]` + `cnt[2][64]` + 8-ray pin-mask | **`10,119`** | `20%` | Rebuilt from scratch at every family node |
| 25-move fast flags + `3.1` lazy `see_ge` + key/sort | **`4,970`** | `10%` | `2,000` flags + `2,170` lazy SEE + `800` sort |
| `128` O(1) board-threat / fork summary | **`4,540`** | `9%` | Single pass over pieces + 64 squares |
| `delta16_sp` (`ctx[16]` + 25-move delta loop, `5.2` act) | **`14,161`** | `28%` | `~5,600` `ctx` + `~8,561` 25-move loop |
| `M4 T3` sparse threat accum (`25` active × `12` longs) | **`5,431`** | `11%` | Optional (`32.5 KiB` floppy; `16.3%` active) |
| Direct Judge head (`146` active rows → `16→8` / `24→16` / `32→16`) | **`12,006` / `17,054` / `23,493`** | `23–37%` | `24` units = `6` longs (`d0–d5` 1 pass); `32` units = 2 passes |
| **Alternative:** Joint shared-`ctx` (`Joint_K16_H36` / `+T3`, incl. `750` lazy parent) | **`43,939` / `49,851`** total | — | Saves separate `ctx`, but loses live Elo at `65k` |

### 4.2 Honest Single-Accumulator Clock Multipliers (Native `H3.6` Base)

Empirical 65k rates: `d≥1` calls `fam_rate = 0.073` and saves `26.0%` of H3.6 evals (`−862 clk/cnt`, or `28.3%` = `−938 clk/cnt` with `RAM1C+S`); `d≥2` calls `fam_rate = 0.043` and saves `18.9–20.1%` (`−626` to `−666 clk/cnt`).

| 100% Hardware-Honest Native `H3.6` Configuration | Floppy (`int8`) | Extra RAM | Clocks/Fam | `d≥1` Mult (`65k` cap) | `d≥1 + RAM1C+S` (`+8.7%`) | `d≥2 + RAM1C+S` (`+8.7%`) |
| :--- | :---: | :---: | ---: | :---: | :---: | :---: |
| `Joint_K16_H36` (no `T3`) | `~44 KiB` | `~57–130 KiB` | `43,939` | `1.284×` (`51,008`) | `1.362×` (`48,128`) | `1.243×` (`52,736`) |
| `Joint_K16_H36_T3` (`+M4 T3`) | `~78 KiB` | `~95–170 KiB` | `49,851` | `1.337×` (`49,024`) | `1.414×` (`46,336`) | `1.274×` (`51,456`) |
| `J1_H36_16_8` + `delta16_sp` (no `T3`) | `~40 KiB` | `~60–130 KiB` | `44,901` | `1.292×` (`50,752`) | `1.369×` (`47,872`) | `1.240×` (`52,864`) |
| `J1_H36_T3_16_8` + `delta16_sp` (`+T3`) | `~75 KiB` | `~95–170 KiB` | `51,226` | `1.347×` (`48,640`) | `1.425×` (`46,016`) | `1.273×` (`51,456`) |
| `J1_H36_T3_24_16` + `delta16_sp` (`+T3`, 1-pass `d0–d5`) | `~80 KiB` | `~105–185 KiB` | `56,275` | `1.392×` (`47,104`) | `1.470×` (`44,608`) | `1.299×` (`50,432`) |
| `J1_H36_T3_32_16` + `delta16_sp` (`+T3`, 2-pass) | `~84 KiB` | `~115–200 KiB` | `62,714` | `1.449×` (`45,248`) | `1.526×` (`42,944`) | `1.333×` (`49,152`) |

**The structural takeaway:** Even the leanest `44,000 clk/fam` pricer spends **`3.7×` more clocks per family than the NNUE evaluations it skips** (`44,000` spent vs `11,800` saved), imposing a **`1.28×–1.45×` net slowdown (`−90` to `−140 Elo` hole)**.

---

## 5. Complete Live Match Results (`research/referee/starts.jsonl.gz`)

All scores below are paired color-reversed games vs exact `Heracles 3.6` (`H`), with cluster-aware 95% confidence intervals computed directly from `research/bigdata/matches/*.jsonl.gz`.

### 5.1 65,536-Count Matches (`256` Unseen TWIC Starts = `512` Games Each)

| Match | Policy / Model | Cap vs `H` | W-D-L | Score | **Elo [95% CI]** | Depth (`Ch/H`) | Eval Save | Accounting Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `F2_J10_SP_65k` | `FAMH:J` (`J10_M4` + `delta16_sp`, `H3.6` base) | `65536 v 65536` (`1.000×`) | `+233 =196 −83` | `64.65%` | **`+104.9 [+82.4, +128.3]`** | `10.54/11.07` | `25.5%` | Equal-node ceiling |
| `F2_J5_SP_PR68k_65k` | `FAMH:J` (`J5_PreF7` + `delta16_sp`, `H3.6` base) | `53248 v 65536` (`1.231×`) | `+174 =223 −115` | `55.76%` | `+40.2 [+19.4, +61.3]` | `10.25/11.22` | `26.0%` | **Over-credited** (credited `F7` base speed on `H3.6` base!) |
| `F2_J10_SP_PR68k_65k` | `FAMH:J` (`J10_M4` + `delta16_sp`, `H3.6` base) | `48960 v 65536` (`1.339×`) | `+176 =211 −125` | `54.98%` | `+34.7 [+11.7, +58.0]` | `9.90/11.16` | `26.0%` | **Over-credited** (credited `F7` base speed on `H3.6` base!) |
| **`JFH36_D2_RCS_PR68k_65k`** | `JFAM+RC+S:D2` (`Joint_K16_H36`, `d≥2`, `4 MiB`) | `52736 v 65536` (`1.243×`) | `+167 =219 −126` | `54.00%` | **`+27.9 [+7.6, +48.4]`** | `10.54/11.18` | `20.1%` | **100% honest** (`~+22` Elo from `RAM1C+S`) |
| `JFH36_GLOB_D2_RCS_PR68k_65k` | `JFAM+RC+S:D2` (`Joint_K16_H36_glob`, `d≥2`) | `52736 v 65536` (`1.243×`) | `+167 =209 −136` | `53.03%` | **`+21.1 [+0.6, +41.6]`** | `10.40/11.01` | `20.0%` | **100% honest** |
| `JFH36_T3_D1_RCS_PR68k_65k` | `JFAM+RC+S` (`Joint_K16_H36_T3`, `d≥1`) | `46336 v 65536` (`1.414×`) | `+167 =204 −141` | `52.54%` | `+17.7 [−5.5, +41.0]` | `10.26/11.25` | `28.3%` | **100% honest** |
| `JFH36_GLOB_D1_RCS_PR68k_65k` | `JFAM+RC+S` (`Joint_K16_H36_glob`, `d≥1`) | `48128 v 65536` (`1.362×`) | `+149 =234 −129` | `51.95%` | `+13.6 [−7.8, +35.0]` | `10.34/11.20` | `28.3%` | **100% honest** |
| `JFH36_D2_PR68k_65k` | `JFAM:D2` (`Joint_K16_H36`, `d≥2`, full TT) | `56384 v 65536` (`1.162×`) | `+142 =236 −134` | `50.78%` | `+5.4 [−15.8, +26.7]` | `10.80/11.25` | `18.9%` | **100% honest** |
| `JFH36_D1_RCS_PR68k_65k` | `JFAM+RC+S` (`Joint_K16_H36`, `d≥1`) | `48128 v 65536` (`1.362×`) | `+147 =215 −150` | `49.71%` | `−2.0 [−25.8, +21.7]` | `10.45/11.29` | `28.3%` | **100% honest** |
| `JFH36_D1_PR68k_65k` | `JFAM` (`Joint_K16_H36`, `d≥1`, full TT) | `51008 v 65536` (`1.285×`) | `+134 =227 −151` | `48.34%` | `−11.5 [−33.6, +10.5]` | `10.23/11.24` | `26.6%` | **100% honest** |
| `JFH36_GLOB_D1_PR68k_65k` | `JFAM` (`Joint_K16_H36_glob`, `d≥1`, full TT) | `51008 v 65536` (`1.285×`) | `+121 =207 −184` | `43.85%` | `−43.0 [−68.7, −17.7]` | `9.96/11.03` | `26.2%` | **100% honest** (blunder rate `19.1%` vs `13.1%`!) |

### 5.2 Key 16,384-Count Equal-Node Matches (`256` Starts Unless Noted)

| Match | Configuration | Starts | Score | **Elo [95% CI]** | Eval Save | Key Takeaway |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `F2_J10_SP_RC_16k` | `H3.6` + `J10_M4` + `delta16_sp` + `RAM1C` | `256` | `69.73%` | **`+144.9 [+120.7, +170.6]`** | `28.4%` | Matches referee SF19 oracle (`+146.5`) |
| `DIAG_JFH36_GLOB_16k` | `H3.6` + `Joint_K16_H36_glob` | `128` | `64.45%` | `+103.4 [+71.4, +137.2]` | `26.0%` | **Warning:** collapsed to `−43.0` at `51k v 65k`! |
| `DIAG_JF_T3_H36_D1_16k` | `H3.6` + `Joint_K16_F7_T3` (`d≥1`) | `256` | `62.40%` | **`+88.0 [+65.0, +111.8]`** | `25.7%` | Contrast with `+38.2` on `F7` base (`−50 Elo`!) |
| `F2_FAMH_J5F7_16k` | `H3.6` + `J5_PreF7` + `delta64` | `256` | `62.11%` | **`+85.9 [+61.7, +110.8]`** | `25.8%` | Strongest non-`T3` judge on `H3.6` base |
| `F2_FAMH_D64_RC_16k` | `H3.6` + `frozen32f` + `delta64` + `RAM1C` | `256` | `61.72%` | `+83.0 [+59.5, +107.2]` | `29.0%` | `RAM1C` stacks `+28–71 Elo` equal-node |
| `F2_J10_SP_16k` | `H3.6` + `J10_M4` + `delta16_sp` | `256` | `60.45%` | `+73.7 [+50.5, +97.5]` | `25.6%` | Grew `+31.2 Elo` from 16k → 65k (`+104.9`) |
| **`F2_J1H36_T3_32_16_16k`** | `H3.6` + `J1_H36_T3_32_16` + `delta16_sp` | `256` | `59.86%` | **`+69.4 [+44.4, +95.3]`** | `25.9%` | Best single-acc `H3.6` judge (`+35` over `16→8`!) |
| `DIAG_JF_T3_H36_D2_16k` | `H3.6` + `Joint_K16_F7_T3` (`d≥2`) | `256` | `59.28%` | `+65.2 [+41.9, +89.1]` | `16.5%` | `40%` fewer family calls (`618` vs `1022`) |
| `F2_FAMH_D64_16k` | `H3.6` + `frozen32f` + `delta64` | `256` | `57.91%` | `+55.4 [+32.0, +79.4]` | `26.2%` | `+3.4 Elo` over `delta16` |
| `F2_FAMH_16k` | `H3.6` + `frozen32f` + `delta16` (`FAMH`) | `256` | `57.42%` | **`+52.0 [+30.0, +74.4]`** | `26.3%` | Exact match to referee full-SEE (`+52.0`) |
| `JF_T3_F7_D1_16k` | **`F7` base** + `Joint_K16_F7_T3` (`d≥1`) | `256` | `55.47%` | `+38.2 [+12.5, +64.3]` | `24.5%` | **Unexplained `−50 Elo` drop vs `H3.6` base** |
| `F2_J1H36_16_8_16k` | `H3.6` + `J1_H36_16_8` + `delta16_sp` | `256` | `55.37%` | `+37.5 [+15.8, +59.4]` | `26.4%` | Narrow `16→8` MLP starves threat interactions |
| `F2_J1H36_T3_16_8_16k` | `H3.6` + `J1_H36_T3_16_8` + `delta16_sp` | `256` | `54.98%` | `+34.7 [+11.4, +58.3]` | `25.9%` | `−34.7 Elo` below `32→16`! |
| `JF_K16_F7_D1_16k` | **`F7` base** + `Joint_K16_F7` (`d≥1`) | `256` | `54.59%` | `+32.0 [+7.0, +57.3]` | `24.7%` | Same `F7`-base interaction penalty |
| `F2_NOSEE_16k` | `H3.6` + `frozen32f` + `delta16` (`FAMF`, 0 SEE) | `256` | `52.44%` | `+17.0 [−5.0, +39.1]` | `26.4%` | Pure O(1) loses `−35 Elo` |
| `JF_T3_F7CAL_D1_16k` | **`F7` base** + per-bkt `F7`-calibrated `Joint_T3` | `256` | `51.95%` | `+13.6 [−10.9, +38.2]` | `24.1%` | Per-bkt calibration hurt by `−25 Elo` |
| **`DIAG_H_F7_16k`** | **`F7_fcal.plut` base alone (no family)** | `256` | `49.61%` | **`−2.7 [−29.6, +24.2]`** | `−1.4%` | **Equal to `H3.6` while running `10.5%` faster (`0.895×`)!** |

---

## 6. Deep Structural Analysis: Five Underlying Patterns & Open Questions

Stepping back from individual runs, five structural phenomena stand out for an independent reviewer to inspect:

1. **The `4 : 1` Clock Hole Makes Incremental Judge Tuning Futile:**
   At `fam_rate = 0.073`, every `10,000 clk/fam` costs `~−32 Elo`. Spending `45,000–63,000 clk/fam` to save `~11,800 clk/fam` of skipped evals creates a `−90` to `−140 Elo` hole. Even a massive `+105 Elo` equal-node judge (`F2_J10_SP_65k`) can only barely break `+10` to `+35 Elo` net — and only if its accumulator were free! To win big (`+60` to `+100+` priced Elo) via family pricing, `price_family()` would need to drop by **`3×–4×` (to `< 12,000–15,000 clk/fam`)**, NOT by `10%`.

2. **We Never Decomposed Elo-per-1,000-Clocks Inside `price_family()`:**
   Almost **`34,000 clk/fam`** (`~−108 Elo` worth of clocks!) is spent *before the Judge even executes*: `10,119 clk` for `att+cnt` + pin-mask, `14,161 clk` for `delta16_sp`, `4,970 clk` for move flags + `3.1` lazy `see_ge` + sort, and `4,540 clk` for `128` board threats. Yet the referee proved `78%` of quiet-move error variance (`115 cp` vs `61 cp`) is the **single shared scalar `level`**. We never tested how much Elo survives if we rip out `delta16_sp` (`−14,161 clk/fam`!) and rely on O(1) PSQT + `RAM1C` ContHist + simple move flags, or if we skip rebuilding `att+cnt` (`−10,119 clk/fam`!).

3. **The Unexplained `F7 + Family` `−50 Elo` Anomaly (Ensembling vs Base Defect):**
   - `F7` alone (`DIAG_H_F7_16k`): **`−2.7 Elo`**
   - `Joint_K16_F7_T3` on `H3.6` base: **`+88.0 Elo`**
   - `Joint_K16_F7_T3` on `F7` base: **`+38.2 Elo`** (and per-bucket calibration to `F7`'s child mean/std dropped it further to `+13.6 Elo`, likely due to `b0–b7` phase-boundary cliffs or `F7`'s negative tempo offsets `ct[0] = −33.15`, `ct[5] = −13.93`).
   - **Critical open question:** Is `H3.6` base + `F7/M4`-judge gaining a **free `~+35–50 Elo` ensembling bonus** (different networks on captures/qsearch vs quiet children) that *cannot* be preserved in any single-accumulator engine, OR is there a fixable defect in `F7_fcal.plut` (`ratio = 0.83×` spread in middlegame `b4–b6`, `corr = 0.947` vs `H3.6`, `ct[0] = −33 cp`)?

4. **Why `Joint_K16_H36` Broke Down at `65k` (`16k → 65k` Inversion):**
   - `Joint_K16_H36` squeezed the Judge through the L1-sparse `ctx[16]` (`5–6` active channels) and placed `0.85–0.93` skip weight directly on Heracles 3.6's own scalar `h36_sc`.
   - At `16k` (`128` starts), `DIAG_JFH36_GLOB_16k` spiked to `+103.4 Elo` (large sampling noise + shallow tactical horizon), then **collapsed to `−43.0 Elo` (`19.1%` >250 cp blunders vs `13.1%` for `J5_PreF7`) at `51,008 v 65,536`** — whereas `J10_M4` *grew* `+31.2 Elo` from `16k` (`+73.7`) to `65k` (`+104.9`).
   - Lesson for methodology: **`128`-start `16k` runs have `±33 Elo` 95% CIs and can severely misrank `65k` scaling** when a model alters horizon blunder rates. Direct-accumulator `32→16` (`J1_H36_T3_32_16`) jumped `+34.7 Elo` over `16→8` (`+69.4` vs `+34.7` at `n=256`), confirming narrow bottlenecks (`ctx[16]` or `16→8`) starve nonlinear tactical interactions.

5. **The Massive Strategic Asymmetry of the `249–318 Elo/Doubling` Slope:**
   - **Slow architectures (`1.35×` clocks)** start in a **`−110 Elo` hole** — requiring `+160 Elo` equal-node just to net `+50 Elo`.
   - **Fast architectures (`0.78×–0.85×` clocks)** start with a **`+60` to `+90 Elo` FREE TAILWIND** — even `+0 Elo` equal-node nets `+60–90 Elo`, and `+20 Elo` equal-node nets **`+80–110 Elo`!**
   - `F7` (`4×int8` SWAR `KB8 H=96` `2D-PairLUT`) already proved `−2.7 Elo` equal-node at **`0.895×` clocks** (`−10.5%`), using a first-draft `3-bit` model trained on `env_eval`-calibrated data rather than TWIC-aligned data and using only `~37%` of our `677 KiB` free floppy.

---

## 7. Proposed Future Architectural Directions (For Independent Review)

Rather than tuning the current `50,000 clk/fam` pricer, we propose four genuinely distinct architectural paths, ordered by estimated real-68k Elo return per unit of complexity:

### Direction A (Highest Leverage): Radical Speed-First `4×int8` SWAR Evaluator (`0.75×–0.85×` Clocks) + `677 KiB` Zero-Runtime-Cost Floppy Bucketing + Shift/XOR `RAM1C+S`

- **Core thesis:** Surf *with* the `249–318 Elo/doubling` slope instead of fighting against it. Heracles 3.6 spends `~40%` of all clocks in NNUE (`H=112`, `int16`, 768 plain features). Cutting NNUE clocks by `35–50%` cuts total engine clocks by `14–20%` (`0.80×–0.86×` = **`+55 to +90 Elo` speed tailwind**).
- **Architecture:**
  1. Shrink the `4×int8` SWAR accumulator to **`H=64` (`16` longs) or `H=80` (`20` longs)** with **`2D-PairLUT`** (zero multiplies: for `H=64`, `P=32` pairs × `2` halves × `8` buckets × `64` entries × `2` bytes = **`64 KiB` RAM for `3-bit` `8×8`**, or **`256 KiB` RAM for `4-bit` `16×16`**).
  2. **CRITICAL RAM WIN:** An `H=64` `3-bit` `2D-PairLUT` (`64 KiB` LUT) + `KB4`/`KB8` folded `int8` L0 (`192–384 KiB`) uses **`256–448 KiB` total RAM** (vs `~672 KiB` for `F7` `H=96` `KB8`), so **it CAN coexist with `RAM1C+S` inside `4 MiB` Mac Plus RAM** (either full `885 KiB` `RAM1C` with `KB4`, or `~639 KiB` `RAM1C` with `KB8`)!
  3. **Pour the `677 KiB` free floppy into ZERO-RUNTIME-COST L0 input bucketing:** On incremental `make_move`, a 16-bucket L0 table (`KB16` king buckets, or `KB8 × Queen-Presence`, or `KB8 × Castling/Pawn-Endgame`) costs **zero extra cycles** whenever the bucket doesn't change, and only refreshes on king-bucket/queen transitions. Combined with cleaner Stockfish-searchtree + TWIC-aligned training and exact `b->mat` / zero-tempo-bug calibration, the goal is **`≥ +15–30 Elo` equal-node** at **`H=64`/`H=80`**, stacking on top of **`+55–85 Elo` speed tailwind** + **`+20–30 Elo` net from shift/XOR-hashed `RAM1C+S` (`~+5%` clocks)** → target **`+90 to +130+ Elo` real-68k-priced!**
- **First kill-test (timeboxed):**
  1. Real-68k silicon benchmark (`maxplus.exe --core interp`) of `H=48`, `H=64`, `H=80` `4×int8` SWAR `2D-PairLUT` (including exact `KB8`/`KB16` refresh frequencies on real search trees) to confirm whether `0.78×–0.85×` total engine clocks is genuinely achievable.
  2. Equal-node 65k test on `referee/starts.jsonl.gz` of `H=64`/`H=80` with `KB16` / `KB8×Q` trained on clean Stockfish + `test80` + TWIC data (calibrated on `x_tr`, not `env_eval`) to verify `≥ 0` to `+25 Elo` equal-node vs Heracles 3.6.

### Direction B: Re-Architect Family Pricing Down to Clock-Neutral (`< 12,000–15,000 clk/fam`, `~1.00×–1.05×`)

- **Core thesis:** Family pricing only wins big on the 68000 if `price_family()` costs roughly **no more than the `~11,800 clk/fam` of NNUE evaluations it skips**.
- **Mandatory prerequisite (10-minute diagnostic before building anything):** Run a clean 3-part Elo-per-clock ablation of `family_v2` at `65k` (or `256`-start `16k` + `65k`):
  1. **Drop `delta16_sp` (`−14,161 clk/fam`!):** Keep the Judge's `level`, replace neural `delta[i]` with O(1) PSQT + `RAM1C` ContHist + simple threat flags (`~2,000 clk/fam`). How much of `+85`–`+105 Elo` survives?
  2. **Drop `att+cnt` rebuild (`−10,119 clk/fam`!):** Use only `H3.6` accumulator + cheap `see_ge`/board features (or incremental attack bitboards/maps) to test whether `att+cnt` is truly paying its `−32 Elo` clock bill.
  3. **Ultra-cheap `level` head (`~3,000–5,000 clk/fam`):** Can a **`2D-PairLUT` family-drop head** (reading the *exact same* `4×int8` SWAR base accumulator as Direction A, with a second pre-baked LUT predicting `mean(quiet_children)` directly in **32 table lookups = `~1,800 clk`**, ZERO matrix multiplies!!) replace the `23,000 clk` Judge MLP?!
- **Why that `2D-PairLUT` Family-Drop Head is genuinely novel:** If Direction A's `H=64` `4×int8` SWAR accumulator already lives in RAM, evaluating a **second `64 KiB` `2D-PairLUT` trained specifically to predict `mean(SF19(quiet_children))`** (plus a tiny `12`-feature hanging-piece scalar!) costs **`< 3,000 clk/fam`** — meaning **skipping `3.5` child NNUE evaluations (`~7,000–11,000 clk/fam`) makes Family Pricing *NET FASTER THAN NOT PRICING FAMILIES AT ALL* (`< 1.00×` clocks!!)**!

### Direction C: Resolve the `F7 + Family` `−50 Elo` Anomaly (One Controlled Experiment)

- Before attempting to stack Direction A (`4×int8` SWAR fast base) with Direction B (ultra-cheap family pricing), run ONE controlled 2-match diagnostic (`256` starts):
  - `H3.6`-trained judge (`J1_H36_T3_32_16`) on `F7` base vs on `H3.6` base, and `F7`-trained judge (`J5_PreF7`) on `F7` base vs on `H3.6` base.
- This `2 × 2` table cleanly separates **ensembling** (off-diagonal beats diagonal) from an **`F7` base / qsearch defect** (both judges lose on `F7` base).

### Direction D: Zero-Middlegame-Clock `677 KiB` Floppy & Low-Cost Search Additions (Guaranteed Additive Layer)

Regardless of which primary architecture wins, two low-risk, near-zero-clock additions remain ready to stack:
1. **Shift/XOR-hashed `RAM1C+S` (`~+5%` clocks instead of `+8.7%`):** Already proved `+22` to `+56 Elo` net priced on top of family pricing even at `+8.7%`; removing the `MULS` hash makes it even cleaner (`+25` to `+40 Elo` net priced).
2. **Zero-middlegame-clock floppy tables (`200–400 KiB` of the `677 KiB` free floppy):** 4-man endgame bitbases beyond KPK (`KBNK`, `KPPK`, `KRPKR`, `KBPK`, `KQPKQ`), compressed opening book for startpos play, and O(1) `24 KiB` (`6 × 64 × 64`) precomputed quiet-move prior / LMR tables.

---

## 8. Questions for the Independent Reviewer

1. **Speed-First vs Family-First:** Given the steep `249–318 Elo/doubling` slope and our `4:1` clock deficit in current family pricing, do you agree that **Direction A (`0.78×–0.85×` `H=64`/`H=80` `4×int8` SWAR `KB16` `2D-PairLUT` + shift/XOR `RAM1C+S`)** is now the highest-expected-value primary bet — or do you see a way to make **Direction B (`< 12k clk/fam` family pricing, e.g., a `~2,000 clk` `2D-PairLUT` family-level head + O(1) quiet ordering)** win even bigger?
2. **Ensembling Trap:** Do you suspect the `+85` to `+105 Elo` equal-node scores of `J5_PreF7` / `J10_M4` / `Joint_K16_F7_T3` on `H3.6` base are partially an **un-implementable two-network ensembling artifact** (which vanished when we put `F7` underneath `Joint_K16_F7_T3`), and is the `2 × 2` diagnostic in Direction C the right test to settle it?
3. **Training Data & Scale Alignment:** Why did `F7_fcal.plut` have `−2.7 Elo` equal-node vs `H3.6` despite `KB8` and `1.3B` `test80` + `sf-searchtree` positions? Is `3-bit` (`8` levels) quantization the bottleneck, or `env_eval` calibration (`ct[0] = −33 cp`, `0.83×` middlegame spread), or Leela `test80` vs Stockfish/TWIC distribution mismatch?
4. **Alternative Unexplored 68000-Native Architectures:** Are there entirely different ways to exploit `677 KiB` floppy + `~1 MiB` RAM (`+S`) on a 7.83 MHz 68000 (where indexed memory lookups are cheap and multiplies are expensive) that neither `FRONTIERS.md` nor this document has considered?

---

## 9. File & Reproducibility Index

- **Prior round summary:** [FRONTIERS.md](FRONTIERS.md)
- **Referee review & dataset:** [research/referee/README.md](../referee/README.md), [research/boot/README.md](../boot/README.md)
- **Family V2 driver & evaluator (`FAMH`, `.fj2`/`.fj3`):** [family_v2_play.py](family_v2_play.py), [fam_v2_eval.cpp](fam_v2_eval.cpp)
- **Unified Joint Family driver & evaluator (`JFAM`, `+F7`, `+RC+S`, `:D2`):** [joint_family_play.py](joint_family_play.py), [joint_family_eval.cpp](joint_family_eval.cpp)
- **Training & export scripts:** [train_family_judge.py](train_family_judge.py), [train_family_judge_v2.py](train_family_judge_v2.py), [train_judge_m4.py](train_judge_m4.py), [train_judge_m4_export.py](train_judge_m4_export.py), [train_judge_lean_t3.py](train_judge_lean_t3.py), [train_joint_family.py](train_joint_family.py), [export_joint_family.py](export_joint_family.py), [export_joint_h36.py](export_joint_h36.py), [export_j1_h36.py](export_j1_h36.py)
- **Real MC68000 silicon micro-benchmarks:** [bench_real_68k_kernels.py](bench_real_68k_kernels.py), [bench_real_68k_family.py](bench_real_68k_family.py), [bench_real_68k_joint.py](bench_real_68k_joint.py)
- **Match logs (`36` referee-book matches):** `research/bigdata/matches/F2_*.jsonl.gz`, `research/bigdata/matches/JF*.jsonl.gz`, `research/bigdata/matches/DIAG_*.jsonl.gz`
- **Exported models:** `research/bigdata/models/F7_fcal.plut`, `delta16_sp.pol68k`, `J5_PreF7_Frz_Thr.fj2`, `J10_M4_32_16.fj3`, `Joint_K16_F7[_T3].jfam`, `Joint_K16_H36[_T3][_glob].jfam`, `J1_H36[_T3]_{16_8,24_16,32_16}.fj2`
