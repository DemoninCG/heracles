# Archived Research Branches — Summary

During the 2026-12-25 cleanup, the repository's historical research branches were deleted so that `master` is the sole branch. All 8 merged/superseded branches (`heracles-3.6`, `exact/v3.2`, `heracles-v3`, `heracles-v3.1`, `heracles-v3.2`, `opt/v3.1-efficiency`, `review/stockfish-labels`, `tune/x01`) had their commits preserved on `master`, in release tags (`v3.0`–`v3.2`), or in their child branches.

This document preserves the key findings, numbers, and artifacts from the **three unmerged historical branches** (`approx/v3.2`, `method/m1`, `review/search-ideas`) before their deletion. Untracked experiment directories from those former worktrees were also archived locally in `heracles/build/archive/experiments-2026-12-25.tar.xz` (ignored by git).

---

## 1. `approx/v3.2` — Controlled Approximation & Graph-History Studies (A01–A16)

**Scope:** 35 commits (2026-12-17 to 2026-12-18) branching from `be3baf4` (Heracles 3.2), investigating whether controlled search/TT approximations or graph-history guards could improve playing strength on the 68000.

### Summary of Experiments & Outcomes

| Stage | Idea Tested | Result | Decision |
|---|---|---|---|
| **A01–A03** | Pre-eval 1-ply-short `TT_LOWER` lower bound (`ts >= beta + 200`, returning `beta`), early vs. deferred placements, and margin-only clipping postmortem | Looked cheap in shadow traces, but both live placements lost time on late targets. Margin-only clipping on already-successful cutoffs reproduced 29/46 move changes at fixed counts. | **Parked** (keep release default) |
| **A04 (T)** | Return shallow lower-bound score directly | Pooled priced ticks vs. 3.2: **−2.73% [−8.99, +3.14]**; equal-tick ply `+0.026` | **Rejected** |
| **A05 (Q)** | Cheaper stand-pat evaluation | Pooled ticks: **−2.85% [−9.04, +2.08]**; equal-tick ply `−0.068` | **Rejected** |
| **A06 (R)** | Quiet-to-quiescence scout shortcut | Pooled ticks: **−0.87% [−5.31, +2.90]**; equal-tick ply `+0.094` | **Rejected** |
| **A07 / A08 (H)** | Reduce scout node by 1 ply on a weak shallow-upper-bound ordering hint | Explore: **+12.24%** ticks / **+0.688** plies; Independent verify: **+20.71% [+13.35, +27.47]** ticks / **+0.880** plies. **Lost cyclic 40/2 match vs. shipped 3.2:** `23–60–45` (**41.41%**, paired 95% CI `35.93–46.88%`). | **Rejected** — major methodological lesson: nominal depth gain (+0.88 ply) masked shallower search of critical replies |
| **A09–A12** | X01 port checks, single-ply restoration postmortems, warm-state crossing, and TT/eval cache alias diagnosis | Traced warm-state divergences to TT/eval aliases (including different-board aliases with identical 64-bit hash pairs) and showed original 3.2 depth advantage survives without older turns' scores. | **Paused broad shortcuts** |
| **A13** | Cached refutations (checking whether a sibling already had a cutting TT entry before full search) | Free oracle covered **6.58% / 6.36%** of ordinary work across two 16-opening blocks, but the nominated full-list selector at `depth >= 7` retained only **0.68% / 0.42%** after modeled fees, failing the doubled-cost gate. | **Parked** |
| **A14** | Same-board cached-move draw conflicts (graph history interaction) | Only `0.097%` of direct TT returns triggered a draw conflict, yet conflicts appeared on **901 / 1,706** ordinary turns; rejecting them on the current turn changed **5.25% / 5.33%** of submissions (and **23.85% / 22.80%** when accumulated across turns). A live move-hint check caught **99.58% / 97.18%** of conflicts. | **Advanced to A15 direction check** |
| **A15–A16** | Independent 5-piece Syzygy WDL grading of the live draw-hint guard (`G`) on 1,001 non-trivial decisions from 2,048 X01–3.2 legs (`102,400` counts) | X01 already preserved the best theoretical outcome in **995 / 1,001** cases. Guard `G` changed `96 / 1,001` moves but only **3 theoretical outcomes**: `1` loss→draw (`0471-0`) and `2` wins→draws (`0092-1`, `0336-0`). **A16 postmortem:** even perfect detection of genuine conflicts (`E`, no false alarms) still lost the win in `0092-1` while restoring `0336-0` and keeping `0471-0`. | **Inconclusive; kept X01** |

*Detailed discussions also appear in [AGENT_DISCUSSION_3_2.md](AGENT_DISCUSSION_3_2.md) and [TRIED_IDEAS.md](TRIED_IDEAS.md).*

---

## 2. `method/m1` (including ancestor `tune/x01`) — X01 Port Ledger, SPSA, Data Scaling, `AB_ASM` & Heracles 3.3 Source

**Scope:** 18 commits (2026-12-17 to 2026-12-20) branching from `be3baf4` (Heracles 3.2):
- Commits 1–17 formed `tune/x01` (ending at `5eca709`).
- Commit 18 (`ff127dd`) was the locked **Heracles 3.3** source (`K90T8` readout + `ALPHARED1` + M1 host switchboard). Its complete release artifacts, source archive, and patch (`method-m1-v3.3.patch`) are already preserved on `master` in [`heracles/releases/3.3/`](../heracles/releases/3.3/) and [`heracles/review/measurement/method/v33/`](../heracles/review/measurement/method/v33/README.md).

### Key Findings Preserved from `heracles/exact32/README.md` & `heracles/tune/README.md`

1. **X01 Exact Speed Ports on Shipped 3.2 (`heracles/exact32/`):**
   - Ported the verified exact speedups (`Forest` book, `D16` off-board twin/move picker, `D28/D37` shared edge differences, `D32 J` neuron permutation, `D40 G` horizon gateway, `D49 Y` direct threshold SEE, `D56 P` 2-way TT writer, `D63 D` 64-node countdown poll) onto shipped 3.2 with 100% move/TT parity and increased floppy free space from `7,680` to `13,824` bytes (`d756cb41...` app fork).
   - **60+1s Max Plus match vs. stock 3.2 (1,024 color-reversed TWIC pairs, 2,048 games):** `1,160 / 2,048` (**56.64%**, **+46.4 [+33.5, +59.4] Elo**; White `60.35%`, Black `52.93%`; 0 flags/illegal moves), with **+12.63% / +12.74%** first-turn speed gain.
   - Fixed a C undefined-behavior history indexing bug (`index -4` on high halfmove clock with no preceding moves) in the repetition scan.

2. **SPSA Stage 1 of Search Constants (`HERACLES_TUNE`, 29 UCI parameters):**
   - Ran 5,000 fishtest-style SPSA pairs on `8moves_v3` at 100k nodes (`theta5000`).
   - Confirmation host SPRT vs. X01 defaults at 100k nodes (3,000 pairs cap): **+4.11 Elo [−1.79, +10.01]** (pentanomial `[142, 727, 1211, 758, 162]`, LLR `0.89`). Verdict: *inconclusive-positive*; deferred to joint retuning once stronger search features landed (later realized in 3.5 SPSA and 3.6 R5–R8 tuning).

3. **NNUE Training-Data Scaling (`FE` → `BIG10` → `BIG20`, same `H48` architecture):**
   - **Training noise baseline:** Retraining `FE` with the identical command (OpenMP reduction non-determinism) changed best moves on **48 / 200** positions at 100k nodes despite near-identical val MSE (`0.005090` vs `0.005094`), confirming move-change counts alone are a noisy proxy.
   - **Stage 1 (`BIG10`, 10.57M Stockfish 19 d8 + Patricia averaged positions vs. `FE` 5.57M, seed-matched, 3,000 pairs @ 100k nodes):** **+6.95 Elo [+0.28, +13.63]** (pentanomial `[243, 678, 1059, 756, 264]`, LLR `1.92`). Passed under the CI-excludes-zero amendment.
   - **Stage 2 (`BIG20`, 20.73M vs. `BIG10`, seed-matched):** **+2.03 Elo [−4.50, +8.56]** on `H48` — saturating on width 48, which motivated the subsequent **W1–W3 width expansion** to `H112` on `BIG20` in Heracles 3.4–3.6.

4. **Exact 68000 Codegen Sweep & Early `ab_entry.S` Prototype (`AB_ASM`):**
   - Profiled `ab_entry` at `24.98%` (ordinary) and `30.78%` (late) of guest PC samples; GCC 16.1 spilled hot locals (`pv_node`, `in_chk`, `mate_threat`, `legal`, `best_score`, `depth`, `threat_sq`) to stack slots across the move loop.
   - Compiler/C tweaks (299/299 bit-exact):
     - `-DSEARCH_I16` (16-bit search locals + `ply` copy): **+0.98% / +1.33% / +1.00%** guest ticks saved (ordinary / late / second).
     - `-fira-algorithm=priority`: `+0.23% / +0.45% / +0.28%` (interacted poorly with `SEARCH_I16`: `+0.38% / +0.70% / +0.38%`).
     - `-O2` / `-Os` / `-fno-inline-small-functions`: `−2.8% / −4.1% / −2.5%` regressions.
   - `AB_ASM` Steps 0–1 (imported GCC `ab_entry.S` + private pseudo-legal body): **+0.99% / +1.33% / +1.00%** exact. Confirmed that compiler levers cap around ~1% and that large speedups required full hand-written 68000 search assembly — directly inspiring the **Heracles 3.6 `core68k.S` rewrite** (`1.475×` speedup).

---

## 3. `review/search-ideas` (including ancestor `review/stockfish-labels`) — FE Labels & `EXP_*` Search Prototypes

**Scope:** 6 commits (2026-12-15) branching from `812b882` (Heracles 3.0):
- Commit 1 (`c234994`, former `review/stockfish-labels`): introduced the **`FE`** multi-teacher Stockfish 19 d8 + Patricia 5.1 quantile-mapped averaged NNUE (`+47.2 Elo` @ `360+6s`, `+50.1 Elo` @ `1800+30s` on real 68000 vs. 3.0). Shipped in **Heracles 3.1** (and superseded by `BIG20`/`x1` H112 nets in 3.4–3.6).
- Commits 2–6 (`85648ad`..`fcc35c7`): added opt-in compile-time prototypes for 12 search/eval ideas: `EXP_QSMC`, `EXP_SPC`, `EXP_DRAW`, `EXP_LMRDS`, `EXP_ALPHARED(1)`, `EXP_CORR` (pawn + continuation correction history), `EXP_SE` (singular extensions / multicut / negative extensions), `EXP_HIND` (hindsight depth), `EXP_TMTREND` (score-trend time management), `EXP_CONTH` (2-ply continuation history), `EXP_R50` (50-move eval damping), `EXP_THREAT` (pawn-threat quiet ordering), and `--sqlin` / `NNUE_SQLIN` (SCReLU + learned linear term folded into the boot-time LUT).
- **Disposition:** All screening results and theory notes are already recorded in [ENGINE_RESEARCH_SURVEY.md](ENGINE_RESEARCH_SURVEY.md), [AGENT_DISCUSSION_68K_NNUE.md](AGENT_DISCUSSION_68K_NNUE.md), and [TRIED_IDEAS.md](TRIED_IDEAS.md). Every surviving feature (`EXP_TMTREND` in 3.1; `ALPHARED1` in 3.3; `CORR`, `CONTH`, `SE` in 3.4–3.6) was cleanly re-ported and independently tested in the M1 switchboard and later releases on `master`.
