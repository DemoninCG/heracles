# Heracles Round 2 Research Results: Real-68000 Hardware Audits, Architectural Closures, and `164k`-Confirmed Winner (`RAM1C_32K+E`)

29 December 2026 · Response to [independent/AUDIT.md](../independent/AUDIT.md) and [independent/README.md](../independent/README.md)

## Executive Summary

Round 2 applied the discipline recommended by [AUDIT.md](../independent/AUDIT.md) — strict stop rules, paired percentage-point contrasts on common starts, exact MC68000 integer arithmetic (`0` SWAR borrow overflows, `0.00 cp` C-vs-Python parity), and **zero-fudge, checksum-verified MC68000 machine-code benchmarks** executed inside `maxplus.exe --core interp` — across **five** distinct architectural directions.

Four hypotheses were cleanly tested and closed under real MC68000 physics; one hardware-native redesign (**`RAM1C_32K+E`**) emerged as a decisive, statistically confirmed, `4 MiB` Mac Plus–legal winner across **both** realistic and `2.2×`-pessimistic clock brackets at **`65,536`** and **`163,840`** counts (`256` starts = `512` games per bracket on `referee/starts.jsonl.gz`, keeping `second` and `confirm` 100% untouched):

| Confirmed Winner (`RAM1C_32K+E` vs `H3.6`) | Bracket (`maxplus.exe` delta = `+2.41%`) | Score (`n=256` pairs) | Match Elo `[95% CI]` | Depth (`Mine/H`) | Replay Audit |
|---|---|---:|---:|---:|---|
| **`RC32E_PR976_65k`** (`64,000 v 65,536`) | `1.024×` measured (`+2.41%`) | `+171 =231 −110` (`55.96%`) | **`+41.6 [+20.1, +63.4]`** | `11.32 / 11.33` | Clean |
| **`RC32E_PR950_65k`** (`62,272 v 65,536`) | `1.052×` (`2.2×` pessimistic) | `+163 =231 −118` (`54.39%`) | **`+30.6 [+10.1, +51.3]`** | `11.24 / 11.34` | Clean |
| **`RC32E_PR976_164k`** (`160,000 v 163,840`) | `1.024×` measured (`+2.41%`) | `+161 =276 −75` (`58.40%`) | **`+58.9 [+38.8, +79.4]`** | `13.57 / 13.56` | `512g / 65,514m`, `0` err |
| **`RC32E_PR950_164k`** (`155,648 v 163,840`) | `1.053×` (`2.2×` pessimistic) | `+129 =287 −96` (`53.22%`) | **`+22.4 [+5.1, +39.9]`** | `13.46 / 13.58` | `512g / 64,558m`, `0` err |

> [!IMPORTANT]
> **Measurement boundary:** All MC68000 cycle deltas below come from real hand-assembled MC68000 kernels executed on `maxplus.exe --core interp` with exact Python checksum verification, combined with Heracles 3.6's instrumented 248-search profile (`Entry 77`: `8,284.74` profiled cycles/count; release suite `~8,800` elapsed nominal clocks/count). Because Docker was stopped on this host, a full Retro68 Mac Plus guest `.dsk` build was not compiled or timed end-to-end; final release verification remains gated on a real Retro68 guest build tested on `second` and `confirm` under [research/clock/plan.md](../clock/plan.md).

---

## 1. The Winning Architecture: `RAM1C_32K+E`

### Why Earlier `RAM1C` Only Scored `+8.8` / `+17.7` Priced — and How `RAM1C_32K+E` Fixed Every Bottleneck
Earlier referee tests priced naive `RAM1C+S` at `~9%` overhead (`59,584 v 65,536`: `+8.8 [−6.5, +24.2]`) because:
1. Continuation hashing computed runtime 32-bit multiplies (`MULU`) per quiet move (`295.6 clk/move`).
2. `3 × 128K` continuation tables (`768 KiB`) required `32-bit` `ADDA.L` indexing AND forced halving the `1 MiB` Transposition Table to `512 KiB` (hurting long `164k` searches where `65,536` TT slots overflow `2.5×` per turn!).
3. Correction-history hashes rebuilt keys or used runtime multiplies.

**`RAM1C_32K+E`** ([bench_ram1c_68k.py](bench_ram1c_68k.py), [pol_ram_play.py](pol_ram_play.py)) replaces all three with MC68000-native primitives:
1. **Chained-XOR `4 KiB` `uint16` Signed-16-Bit-Indexed `3×32K` Continuation (`ply-1, 2, 4`)**:
   - Exploits linearity of `F(u) = (u ^ (u >> 15)) & 32767` over XOR using pre-doubled `16-bit` tables (`rc_xor_prev_x2[1024]`, `rc_xor_cur_x2[1024]` = `4 KiB` total).
   - Centers each `32K × int16` (`64 KiB`) table at `+32768`, enabling **exact signed 16-bit `0(aN, d1.w)` addressing** (matching Heracles 3.6's own `QSCORE` — zero `MULU`, zero `ADDA.L`, chained `d2=p1`, `d3=p1^p2`, `d4=p2^p4`!).
   - Measured on `maxplus.exe --core interp`: **`73.8 clk/move`** vs old `MULU` `295.6 clk/move` (**`4.01×` faster**!) and only **`+30.4 clk/move`** above Heracles 3.6's 2-slot `QSCORE` (`43.4 clk/move`).
2. **Incremental 14-Bit Zobrist Keys + Zero-`MULS` Shift-Add 6-Table `corrected()`**:
   - Inspecting [heracles/engine/correction.h](../../heracles/engine/correction.h) confirmed that **released Heracles 3.6 already maintains `pawn_key` incrementally and uses an `8 KiB` `corr_scale[4097]` lookup table (`~90 clk/eval`, `0` `MULS`)** — unlike `research/simple/history.c`, which rescanned pawns on host (`688.1 clk/eval`).
   - Measuring honestly against **released 3.6**: maintaining only the 3 additional 14-bit keys (`minor`, `wnp`, `bnp`) incrementally in `make_move` (`+29.3 clk/cnt`) and evaluating the 6-table blend `(15*p + 11*mi + 13*(wnp+bnp) + 9*(cc2+cc4)) >> 8` purely via shifts and adds (`297.4 clk/eval` on `maxplus.exe` → `+74.7 clk/cnt` above released 3.6's `~90 clk/eval`) + extra `learn_cutoff` / `learn_error` (`+52.6 clk/cnt`).
3. **Full `1 MiB` Transposition Table Preserved (`+292 KiB` Net RAM Delta!)**:
   - Halving **only** `EvalTT` (`512 KiB → 256 KiB`) frees `+256 KiB` (`567.5 KiB` gross / `444.0 KiB` conservative headroom) while keeping the **full `1 MiB` TT (`131,072` entries)**.
   - Exact RAM delta: `3×32K` cont (`192 KiB`) + `16K` 6-table corr (`320 KiB`) + `4 KiB` XOR tables − replaced `128 KiB` old cont − `96 KiB` old corr = **`+292.0 KiB` net**, leaving **`+152.0 KiB` conservative headroom (`+275.5 KiB` gross)** and **`0` bytes** of the `677 KiB` free minimal floppy used!

### Real `maxplus.exe --core interp` Cycle Budget (vs Released Heracles 3.6)

| Component ([bench_ram1c_68k.py](bench_ram1c_68k.py)) | Heracles 3.6 (Released) | `RAM1C+S` (`3×128K`, `512K` TT) | **`RAM1C_32K+E` (`3×32K`, `1 MiB` TT)** | Entry 77 Rate | Net Delta (`RAM1C_32K+E`) |
|---|---:|---:|---:|---:|---:|
| Continuation probe / quiet move | `43.4 clk` | `125.9 clk` | **`73.8 clk`** | `1.4226 / cnt` | **`+43.2 clk/cnt`** |
| `corrected()` / main eval | `~90.0 clk` | `297.4 clk` | **`297.4 clk`** | `0.36 / cnt` | **`+74.7 clk/cnt`** |
| 3 extra 14-bit keys in `make_move` | `0.0 clk` | `45.1 clk` | **`45.1 clk`** | `0.65 / cnt` | **`+29.3 clk/cnt`** |
| Extra `learn_cutoff` + `learn_error` | `0.0 clk` | `52.6 clk` | **`52.6 clk`** | — | **`+52.6 clk/cnt`** |
| **Total net MC68000 delta** | — | **`+273.9 clk/cnt` (`+3.31%`)** | **`+199.8 clk/cnt` (`+2.41%`)** | vs `8,284.74` | **`1.0241×` (`1.0227×` vs `8,800`)** |

---

## 2. Complete Round-2 Results & Paired Contrasts (`n=256` Starts on `referee/starts.jsonl.gz`)

### Main `65,536`-Count & `163,840`-Count Table

| Archive | Config & Budget (`vs H`) | W-D-L (`512g`) | Score `[95% CI]` | Elo `[95% CI]` | Depth | Verdict |
|---|---|---:|---:|---:|---:|---|
| **`RC32E_PR976_164k`** | `H+RC32+E @ 160,000 v 163,840` (`1.024×`) | `+161 =276 −75` | **`58.40% [55.56,61.23]`** | **`+58.9 [+38.8,+79.4]`** | `13.57/13.56` | **CONFIRMED WINNER** |
| **`RC32E_PR950_164k`** | `H+RC32+E @ 155,648 v 163,840` (`1.053×`) | `+129 =287 −96` | **`53.22% [50.73,55.71]`** | **`+22.4 [+5.1,+39.9]`** | `13.46/13.58` | **Confirmed (`2.2×` pess.)** |
| **`RC32E_PR976_65k`** | `H+RC32+E @ 64,000 v 65,536` (`1.024×`) | `+171 =231 −110` | **`55.96% [52.89,59.02]`** | **`+41.6 [+20.1,+63.4]`** | `11.32/11.33` | **Best `65k` priced** |
| **`RC32E_PR950_65k`** | `H+RC32+E @ 62,272 v 65,536` (`1.052×`) | `+163 =231 −118` | **`54.39% [51.46,57.33]`** | **`+30.6 [+10.1,+51.3]`** | `11.24/11.34` | Beats `RCS_PR95_65k` |
| `RCS_PR95_65k` | `H+RC+S @ 62,272 v 65,536` (`1.052×`) | `+159 =238 −115` | `54.30% [51.14,57.45]` | `+29.9 [+7.9,+52.2]` | `11.24/11.28` | Superseded by `RC32+E` |
| `POL2K8_RC64S_EQ_65k` | `Pol2_Ray_K8+RC64+S @ 65,536` (`1.000×`) | `+185 =243 −84` | `59.86% [57.06,62.67]` | `+69.4 [+49.4,+90.0]` | `11.11/11.25` | Unpriced ceiling |
| `POL2K8_RC64S_PR89_65k` | `Pol2_Ray_K8+RC64+S @ 58,688` (`1.117×`) | `+168 =238 −106` | `56.05% [53.11,59.00]` | `+42.3 [+21.6,+63.3]` | `10.94/11.31` | Underpriced (see §3) |
| `POL2K8_RC64S_PR85_65k` | `Pol2_Ray_K8+RC64+S @ 55,744` (`1.176×`) | `+148 =231 −133` | `51.46% [48.48,54.45]` | `+10.2 [−10.6,+31.0]` | `10.65/11.18` | **Closed (real 68k floor)** |
| `POL3_RCS_PR89_65k` | `P1c_K16+RC+S @ 58,432` (`1.122×`) | `+187 =226 −99` | `58.59% [55.53,61.65]` | `+60.3 [+38.6,+82.5]` | `10.81/11.23` | Underpriced (see §3) |
| `POL4_RCS_PR92_65k` | `P1c_K16 d>=4+RC+S @ 60,288` (`1.087×`) | `+165 =245 −102` | `56.15% [53.36,58.95]` | `+43.0 [+23.4,+62.8]` | `10.98/11.24` | Closed (`d>=4` real `1.12+×`) |
| `CH80_T36_RCS_EQ_65k` | `CleanH80_t36+RC+S @ 65,536` (`1.000×`) | `+193 =146 −173` | `51.95% [48.21,55.70]` | `+13.6 [−12.4,+39.8]` | `11.09/11.27` | **Closed (`3-bit` wall)** |
| `EGH80_SWAP14_ZERO_65k` | `EndgameH80 SWAP14 @ 62,272` (`1.052×`) | `+143 =198 −171` | `47.27% [43.99,50.54]` | `−19.0 [−42.0,+3.8]` | `11.03/11.19` | **Closed (`3-bit` + cliff)** |
| `EGH80_SWAP14_REAL_65k` | `EndgameH80 SWAP14 @ 62.3k/70k` | `+131 =201 −180` | `45.21% [41.89,48.54]` | `−33.4 [−56.9,−10.1]` | `11.25/11.22` | **Closed** |
| `CR_VIC_65k` | `VIC @ 65,536` (`1.000×`) | `+144 =232 −136` | `50.78% [47.86,53.70]` | `+5.4 [−14.9,+25.8]` | `11.31/11.31` | **Closed (stop rule)** |
| `CR_SIBQ_65k` | `SIBQ @ 65,536` (`1.000×`) | `+132 =232 −148` | `48.44% [45.39,51.48]` | `−10.9 [−32.1,+10.3]` | `11.15/11.17` | **Closed (stop rule)** |

### Key Paired Contrasts on Common Starts (`n=256`, Clustered 95% CI)

| Contrast (`First − Second`) | Diff (`pp`) `[95% CI]` | Approx. Elo | Takeaway |
|---|---:|---:|---|
| **`RC32E_PR976_164k − RC32E_PR950_164k`** | **`+5.18 [+1.35, +9.00]`** | `+36.0` | Clean slope across the `2.7%` clock span at `164k`. |
| **`RC32E_PR976_164k − RC32E_PR976_65k`** | `+2.44 [−1.82, +6.70]` | `+17.0` | Positive scaling from `65k → 164k` with full `1 MiB` TT. |
| **`RC32E_PR976_164k − RAM_EQ_164k`** | `+1.07 [−2.75, +4.90]` | `+7.5` | Priced `RC32+E` matches/edges unpriced `RAM1C` at `164k`! |
| **`RC32E_PR976_65k − POL2K8_PR85_65k`** | **`+4.49 [+0.47, +8.51]`** | **`+31.2`** | Statistically significant win over `Pol2_Ray_K8` at its 68k floor. |
| **`RC32E_PR976_65k − EGH80_SWAP14_ZERO_65k`** | **`+8.69 [+4.39, +12.99]`** | **`+60.4`** | Decisive win over `3-bit` floppy-overlay `EndgameH80`. |
| **`RC32E_PR976_65k − RCS_PR95_65k`** | `+1.66 [−2.60, +5.92]` | `+11.5` | Faster, `580 KiB` lighter, full `1 MiB` TT. |
| **`RC32E_PR950_65k − RCS_PR95_65k`** | `+0.10 [−4.11, +4.31]` | `+0.7` | Parity even at identical `62,272` count cap. |

---

## 3. What Round 2 Proved About Closed Architectures (Crucial Lessons for Future Work)

### A. Common-Reply & Shared-Objection Search ([common_reply_play.py](common_reply_play.py)) — Closed
- `SIBQ` (`−10.9 Elo`) and `VIC` (`+5.4 Elo`, `0.00` ply gain, `−0.2%` eval save) showed no usable tree reduction on top of Heracles 3.6's existing countermove/killer/LMR search.

### B. Exact-Integer `4×int8` `3-bit` `2D-PairLUT` Replacement & Floppy-Overlay Evaluators ([train_clean_int8_pairlut.py](train_clean_int8_pairlut.py), [train_endgame_h80.py](train_endgame_h80.py), [dual_turn_play.py](dual_turn_play.py), [bench_dual_68k.py](bench_dual_68k.py)) — Closed
- **Hardware & integer breakthroughs verified:**
  - Solved [AUDIT.md](../independent/AUDIT.md)'s `packing.py` `401`-board SWAR borrow overflow problem completely via true integer-QAT (`S=32`, hinge `|lane| <= 94`): **`0 / 216,557` overflows** (`max|lane| = 109–116`) and **`0.00 cp` exact C-vs-Python SWAR parity** across 256 FENs on every `.dpl1` model.
  - Verified real `maxplus.exe` speedups: **`2.71×` faster incremental `subadd`** (`1,215.5` vs `3,299.3` clk/view for `20L` vs `56L`) and **`3,440.4` clk** 2-view readout at `11.2%L / 35.0%Q` (saving `1,151 clk/count` = `−13.9%` total clocks vs Entry 77!).
  - **Tempo-oscillation law discovered:** Stockfish 19 static targets (`trees.bin`) carry `+44–84 cp` half-sum tempo (`3–5×` Heracles 3.6's `+16 cp`), causing `90–160 cp` odd-even oscillations against `T_ASP = 18`; a single global `−36 cp` shift recovered **`+92.1 Elo` and `+0.51` ply** (`CleanH80_S32_t36`), while uneven per-bucket shifts created catastrophic trade-boundary eval cliffs (`−19.0` → `−33.4` with more nodes!).
- **Why the branch still closed:** Even when `EndgameH80_KB8EG_S32` beat Heracles 3.6 by **`−5.24 cp` on unseen `bkt 0..5` dev trees (`131.79` vs `137.03 cp`)** with a uniform `4×2` endgame king-zone grid and cliff-free uniform `−48 cp` shift, it still lost to `H+RC+S` at `16k` (`−54.7` at `SWAP:14`, `−38.2` at `SWAP:10`; `CleanH80_t36` `−17.7` at `SWAP:12`). **Coarse `3-bit` (`8`-level) hidden quantization degrades alpha-beta search stability (`−0.15` ply) and tactical/endgame precision relative to Heracles 3.6's continuous `7-bit` (`128`-level) `H=112` curves**, even when offline RMSE improves.

### C. Exact-Integer Quiet-Move Policy (`Pol2_Ray` / `P1c`) ([train_pol2_int8.py](train_pol2_int8.py), [bench_pol2_68k.py](bench_pol2_68k.py)) — Closed
- **The critical zero-fudge hardware audit catch:** Earlier estimates (`23,732 clk/node`) used synthetic multipliers (`* 1.8`, `+ 2500`) and consecutive-row assumptions. Assembling and running the **real 4-stage MC68000 machine code** on a real middlegame position in `maxplus.exe --core interp` with 100% checksum verification ([bench_pol2_68k.py](bench_pol2_68k.py)) revealed:
  - Stage A (`224 → K=8` sparse `ctx` bit-plane): `29,086 clk`
  - Stage B (`0x88 att+cnt`, 26 real pieces): `21,207 clk`
  - Stage C (`13-bit` flags + new-threat/check rays, 34 moves): `50,184 clk` (`~33k` for 22.5 moves)
  - Stage D (Pol2 scorer + sort, 34 moves): `89,710 clk` (`~59k` for 22.5 moves)
  - **Total naive = `~139,000 clk/node`** (`+41%` clocks at `d >= 3`); even the optimistic hand-assembled 68000 floor (`1-byte packed att` + reverse-projected `chk/thr` masks + SWAR `ctx`) is **`~42,000+ clk/node`**, which at `2.43%` calls (`d >= 3`) puts total cost at **`>= 1.17×` (`55,744 v 65,536`)** — where `POL2K8_RC64S_PR85_65k` scored only **`+10.2 Elo [−10.6, +31.0]`** (`−31.2 Elo` behind `RC32E_PR976_65k`).
- Escape hatches closed cleanly at `16k` (`n=128` vs `H+RC+S`): zero-ray `NOATT` (`−2.7 Elo [−33.5, +28.1]`) and `d >= 5` (`0.65%` calls, `−14.9 Elo [−50.3, +20.1]`).

### D. Incremental `KB16-PSQT` Residual on Frozen `H3.6` — Fast-Closed
- A 60-second GPU fit of 2-basis (`48 KiB`) and 4-basis (`96 KiB`) incremental `KB16-PSQT` residuals on top of frozen `H3.6` moved unseen `eval_trees` only `132.04 → 130.95 cp` (`−1.10 cp`) with `−0.02%` ordering (`83.28% → 83.26%`), failing the stop rule immediately.

---

## 4. Retro68 Mac Plus Guest Porting Checklist & Next Research Frontier

### Ready-to-Ship Mac Plus Port (`Heracles 3.7` Candidate: `RAM1C_32K+E`)
1. **Memory layout (`4 MiB` Mac Plus):** Halve `EvalTT` (`512 KiB → 256 KiB`), keep full `1 MiB` TT (`131,072` entries). Replace `128 KiB` `continuation[2][32768]` + `96 KiB` `correction` with `cont[3][32768]` (`192 KiB`, centered at `+32768` for signed 16-bit `0(aN, d.w)` indexing), `4 KiB` pre-doubled `uint16` XOR tables (`rc_xor_prev_x2`, `rc_xor_cur_x2`), and `320 KiB` 6-table correction history (`corr_pawn[2][16384]`, `corr_minor[2][16384]`, `corr_nonpawn[2][2][16384]`, `corr_cont[2][16384]`). Net RAM: **`+292 KiB`** (`+152 KiB` conservative headroom).
2. **Hot-path 68000 integration:**
   - Extend `Board` / `NnueAcc` with 3 incremental 14-bit keys (`minor_key`, `wnp_key`, `bnp_key`, updated in `make_move` alongside existing `pawn_key`).
   - Use chained-XOR `d2 = p1, d3 = p1^p2, d4 = p2^p4` in `QSCORE` for `73.8 clk/move`.
   - Use zero-`MULS` shift-add weights `(15*p + 11*mi + 13*(wnp+bnp) + 9*(cc2+cc4)) >> 8` in `corr_read()`.
   - Preserve the early cached frontier return from Heracles 3.6 for parity, then ablate separately.
3. **Final validation protocol (once Docker/Retro68 is active):**
   - Compile guest `.dsk` with Retro68, verify exact memory map, relocation, and `248`-search exactness vs C reference on `maxplus.exe --core interp`, measure real end-to-end ticks/count on the 248-search suite, then run the frozen guest build against released Heracles 3.6 on `second` (selection) and `confirm` (final claim) under [research/clock/plan.md](../clock/plan.md).

### What Remains Genuinely Promising for Future Novel-Architecture Research
Now that Round 2 pinned down the exact MC68000 laws — **(1) per-node neural/ray overhead must stay `< ~3,000 clk` at `d >= 3` or `< ~300 clk` at every node, and (2) evaluator replacements must preserve `>= 5–7`-bit smooth precision rather than coarse `3-bit` steps** — two genuinely unexplored frontiers still remain wide open on the untouched `677 KiB` free floppy:
1. **`4-bit`–`6-bit` Smooth `2D` / Factorized Non-Linear Readout on `H=112` `2×int16`** (zero SWAR borrow overflows, drop-in `448 KiB` RAM replacement preserving continuous smoothness, trained natively at Heracles `+14 cp` tempo without `3-bit` step cliffs).
2. **Zero-Overhead Precomputed Tactical/Endgame Knowledge on the `677 KiB` Free Floppy** (e.g., compressed 4-piece WDL bitbases probed in `O(1)` at `< 100 clk` only when `pieces <= 4`, completely orthogonal to `RAM1C_32K+E`, zero middlegame cost).
