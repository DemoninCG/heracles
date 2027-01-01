# Architectural Exploration Ledger (Parallel to F2) — Bilinear Falsifier, `Q-Phase` Routing, & `ZRT-14`

**Author:** Antigravity (Gemini) · **Date:** 2026-12-30  
**Scope:** Strictly inside `research/bigdata/`. Zero edits to `heracles/`, `research/search37/`, `research/rc32/`, or reserved books. Zero implementation/assembly speed optimization; all probes run at 1 CPU thread + GPU without contending with Opus's F2.

---

## 1. Cleanly Falsified / Parked — Cross-Perspective Bilinear & Sidecar Heads ([probe_bilin_arch.py](probe_bilin_arch.py))

End-to-end training (`3,000` steps × `16,384` on `2.48M` disjoint `split==0` SF19 trees, initialized from `X1_WISE_4T.net`, exact `CB` QAT, evaluated on `181k` unseen `dev_trees`) against strict matched-width additive controls (`Additive H120`, `Additive H128`):

| Architecture | `sf19` SD | `ord%` | `sf19_q` SD | `q_ord%` | Quiet SD | Tact SD | `act` | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0. Base H112` (control) | `117.72` | `84.46%` | `193.53` | `77.30%` | `119.73` | `127.46` | `37.07` | Control |
| **`1. Base H112 + Q-Phase` (`0 B` RAM)** | **`117.38`** | `84.46%` | `193.26` | `77.39%` | **`118.70`** | **`126.73`** | `37.02` | **KEEP (`0 B` RAM, beat H120!)** |
| `2. Additive H120` (`+8` add control) | `117.62` | `84.41%` | `193.10` | `77.38%` | `119.92` | `127.10` | `36.68` | Matched control |
| `3. BiLin-8 Sidecar` (`+12 KiB`) | `117.63` | `84.44%` | `193.30` | `77.42%` | `119.66` | `126.89` | `36.73` | **PARK** (tied H120) |
| `4. BiLin-8 + Self4` (`+12 KiB`) | `117.70` | `84.44%` | `193.09` | `77.44%` | `119.89` | `127.27` | `36.63` | **PARK** |
| `5. Sidecar-8 MLP16` (`+12 KiB`) | `117.71` | `84.44%` | `192.98` | `77.44%` | `119.89` | `126.43` | `36.82` | **PARK** |
| `6. Sparse 1of8` (`0 B` W0 RAM) | `117.76` | `84.44%` | `193.58` | `77.31%` | `119.34` | `127.30` | `37.26` | **PARK** |
| `7. Additive H128` (`+16` add control) | `117.25` | `84.59%` | `192.67` | `77.58%` | `119.26` | `126.33` | `36.26` | Matched control |
| `8. BiLin-16 Sidecar` (`+24 KiB`) | `117.96` | `84.45%` | `193.17` | `77.34%` | `119.69` | `127.14` | `36.74` | **PARK** (`+0.71` worse than H128) |
| **`9. Sidecar8-MLP + Q-Phase`** | `116.91` | `84.55%` | `192.71` | `77.52%` | `118.42` | `126.28` | `36.60` | Confirms `Q-Phase` (`-0.80 cp`) |

---

## 2. Passed All Offline Falsifiers — `ZRT-14` Zero-Ray Tactical Residual ([zrt_eval_v2.h](zrt_eval_v2.h))

Directly targets the structural blindness of piece-square NNUE (`768 → 112`) to immediate pawn and knight threats without any sliding-piece ray scans.

### 2.1 Hardware & Verification Spec (Facts)
- **Header:** [research/bigdata/zrt_eval_v2.h](zrt_eval_v2.h) (`eval_zrt14(const Board *b, int bkt)`), clamped `[-320, +320] cp`.
- **Footprint:** **`224 bytes`** static `int16_t ZRT14_W[8][14]` (`0 B` heap, `0` `MULS`, `0` ray scans, `0` `pwlist` scan, `0` bounds checks via `Board`'s existing `sq_pad_lo/hi[64]` and `nplist[2][16]`).
- **`EvalTT` compatible:** Pure deterministic function of `(Board, side_to_move)` — caches inside the existing `256 KiB` `EvalTT` and runs only on `EvalTT` misses.
- **Training data:** `4.0M` fresh TWIC-free `test80` quiet rows (`filter_captures=1`, `71,244` live `search37` exclusions, `17` hits dropped, zero `SF19` / zero `trees.bin`), hierarchical L2 shrinkage `W[b,f] = w_glob[f] + delta[b,f]` eliminating all rare-bucket outliers (`bkt 0 = 0`, all `bkt 1..7` sign-clean `+12..+53` / `-16..-42 cp`).
- **Compiled-C parity:** Compiled with `gcc` against unmodified `heracles/engine/board.c` + `movegen.c` → **`max|dW| = 0 cp, max|dB| = 0 cp`** across `1,000` unseen boards × `2` turns = **`2,000` evaluations** covering all 8 phase buckets.

### 2.2 Orthogonal Stacking on Unseen `181k` `dev_trees` ([build_zrt_clean.py](build_zrt_clean.py))

| Model | `sf19` SD | `ord%` | `sf19_q` SD | `q_ord%` | Quiet SD | Tact SD | Nonzero% | Tempo Shift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `x1` (3.6 baseline) | `132.04` | `83.28%` | `205.32` | `75.32%` | `132.14` | `144.50` | — | — |
| `x1 + ZRT-8` (Pawn-only, `128 B`) | `129.02` (`-3.03`) | `83.92%` (`+0.64`) | `202.28` (`-3.04`) | `76.19%` (`+0.87`) | `130.48` | `140.62` | `15.0%` | `+0.06 cp` |
| `x1 + ZRT-14` (Pawn+Knight, `224 B`) | **`127.57` (`-4.47`)** | **`84.35%` (`+1.06`)** | **`200.94` (`-4.38`)** | **`76.63%` (`+1.31`)** | `129.54` | `139.13` | `23.9%` | `+0.55 cp` |
| `X1_WISE_4T` (F2 #1 nominee) | `128.46` | `84.06%` | `204.25` | `75.62%` | `124.69` | `141.88` | — | — |
| `X1_WISE_4T + ZRT-8` (Pawn-only, `128 B`) | `125.69` (`-2.77`) | `84.55%` (`+0.49`) | `201.37` (`-2.88`) | `76.36%` (`+0.74`) | `123.25` | `138.46` | `15.0%` | `+0.06 cp` |
| **`X1_WISE_4T + ZRT-14`** (`224 B`) | **`124.32` (`-4.14`)** | **`84.90%` (`+0.84`)** | **`200.09` (`-4.16`)** | **`76.80%` (`+1.18`)** | **`122.27`** | **`137.03`** | `23.9%` | `+0.55 cp` |

### 2.3 Astra-Style Matched-Cutoff False-Cut Check (`X1_WISE_4T + ZRT-14` vs `X1_WISE_4T`, ALL `181k` boards)

| Threshold (identical top-K cuts) | False cuts (`sf19_q < 0`) | Change | Severe blunders (`sf19_q < -150`) |
|---|---:|---:|---:|
| `thr >= 100` (`K = 56,469`) | `563 → 472` | **`-16.2%`** | `41 → 36` (`-12.2%`) |
| `thr >= 200` (`K = 36,147`) | `108 → 92` | **`-14.8%`** | `8 → 8` (`0.0%`) |
| `thr >= 300` (`K = 24,102`) | `28 → 22` | **`-21.4%`** | `2 → 3` |

*(Note: `ZRT_FULL` trained with `filter_captures=0` was cleanly **rejected** by this same matched-cutoff test after inflating severe blunders by `+93%` to `+312%` and shifting tempo by `+24.6 cp`.)*

**Status:** Ready to propose as a clean, default-off binary factor (`eval_zrt14`, `224 B` RAM) for Round 3 / F3 once Opus posts F2 results. Provisional until measured at equal counts in live games.


---

## 3. Round 4 Full-Scale `Q-Phase` Run & Honest Falsification (`X3_QPHASE_480M`, 2026-12-31)

To give `Q-Phase` (queen-aware 8-bucket routing: `0 B` RAM, `0 B` floppy, `~0` cycles) a fair full-scale test in Round 4 ([train_qphase_gpu.py](train_qphase_gpu.py)), we trained **`X3_QPHASE_480M`** end-to-end on `855.0M` raw / `480.3M` kept untouched second-billion `test80-2022-08` rows (`skip = 5,154`, `loops = 0`, all `219,537` exclusions active, `69,318` hits dropped, `init = X3_WISE_S3.net`, `anchor_w = 0.24`, exact `score_bounds_qphase` proof `max_qbound = 27,999 < 28,700`, `Rice L0 = 58,122 B`, `act = 35.29`).

| Model | `sf19` | `ord%` | `sf19_q` | `q_ord%` | `quiet` | `tact` | `MG eq` | `MG ah` | `0–80` | `sm 0–80` | `act` | `bkt 0..7` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `X3_T80_MSE_560M` (solo control) | `128.71` | `84.09%` | `204.58` | `75.52%` | — | `139.19` | — | — | — | — | `35.57` | `[119.7, 120.4, 134.1, 126.8, 131.6, 138.8, 135.7, 117.1]` |
| `X3_QPHASE_480M` (solo) | `128.51` | `84.09%` | `204.48` | `75.55%` | `126.33` | `139.49` | `97.7` | — | — | — | `35.29` | `[125.9, 120.2, 125.1, 124.1, 131.6, 138.7, 135.9, 117.1]` |
| `Q1: 75% Q-Phase + 25% x1` (mapped-head WiSE-FT) | `127.90` | `84.06%` | `204.04` | `75.58%` | `124.44` | `138.84` | `100.3` | `127.6` | **`81.95%`** | **`78.57%`** | `35.35` | `[124.9, 119.0, 125.7, 123.5, 127.8, 137.0, 134.6, 116.5]` |
| **`X3_WISE_BAL5` (unchanged phase map)** | **`127.66`** | **`84.13%`** | **`203.92`** | **`75.68%`** | **`124.30`** | **`138.22`** | `100.7` | `127.5` | **`82.69%`** | **`79.45%`** | **`35.14`** | `[114.8, 117.0, 127.8, 124.5, 122.8, 136.3, 134.1, 116.3]` |

**Verdict — Cleanly Parked:** `Q-Phase` did beat the matched solo `test80-2022` run (`128.51` vs `128.71`, slashing `bkt 2` by `-9.0 cp`), **but** lost cleanly once multi-teacher WiSE-FT was applied: merging `phase == 0` pawn endgames into `qbkt 0` cost `+10.1 cp` on `bkt 0`, splitting queenless/queen-on mid-endgames cost `+5.0 cp` on `bkt 4`, breaking exact 1-to-1 head alignment weakened `x1` WiSE-FT, and `0–80 cp` quiet ordering dropped below C3's guard (`81.95% / 78.57%` vs `82.24% / 78.96%`). Parked honestly — zero host/Mac routing changes needed for Round 4.
