# M1: a games-based method for testing larger changes

Proposal and rationale: [PROPOSAL.md](PROPOSAL.md). Throughput test it builds
on: [../throughput/](../throughput/README.md) (P12: 12 threads, power-saver,
80 °C guard, about 10x the old single slot).

## Experiments (each pre-registered before its games)

| Stage | Plan | What it measures | Status |
|---|---|---|---|
| F1 | [F1/plan.md](F1/plan.md) | 8 switches with known effects at 16k and 98k. Does the factorial reproduce them, does 16k predict 98k, and what is a node worth? | done (below) |
| F2 | [F2/plan.md](F2/plan.md) | The written-off search backlog (11 switches) at 16k and 98k | done (below) |
| C | [F2/plan.md](F2/plan.md) §4 | F1 + F2 candidates as one package against X01 at 98k (SPRT) | **H1: +58.8 [+40.3, +77.6]** |
| P1 | [P1/plan.md](P1/plan.md) | A Stockfish-judged decision proxy at 98k, killed unless it beats equal-cost 16k games | **killed** (below) |
| 3.3 | [v33/plan.md](v33/plan.md), [v33/README.md](v33/README.md) | The confirmed package on the 68000: exact port, per-feature cost, the user's choice of the zero-cost part (K90T8 + ALPHARED1) as Heracles 3.3, and its 300-game anchor rating | **baseline: 2457 FIDE, 95% interval 2432–2490** |

The chain runs unattended: [chain.sh](chain.sh) runs F2 and then C after F1,
and P1 follows.

## Tools

| File | Role |
|---|---|
| [switchboard.patch](switchboard.patch) (the F1 binary), [switchboard-f2.patch](switchboard-f2.patch) (the F2/C/P1 binary, sha256 `d2a93a8a…`), [PORTS.md](PORTS.md) | The engine side, branch `method/m1` (worktree `/home/corban/heracles-method`): runtime switches, `HeadFile`, `swinfo` and a full reset on `ucinewgame`, plus the F2 ports. Builds without `-DHERACLES_SWITCHBOARD` are byte-identical to `tune/x01`. |
| [gates.py](gates.py), [gates_f2.py](gates_f2.py) | Exactness gates (results: [gates.json](gates.json), [gates-f2bin.json](gates-f2bin.json), [gates_f2.json](gates_f2.json)) |
| [factorial.py](factorial.py) | Mirror-factorial games: orthogonal 16-line blocks, per-game configuration checks, quasi-binomial analysis |
| [confirm.py](confirm.py) | Package against X01: pentanomial SPRT on the longest complete prefix of lines, so the stopping point is reproducible |
| [ladder.py](ladder.py) | F1 Q1–Q3 and F2's screen grading |
| [proxy.py](proxy.py) | P1 |
| [common.py](common.py) | Paths, heads, UCI client, guard check |

All runs use the thermal guard:
* P12 runs use [`../throughput/mguard.py`](../throughput/mguard.py) under a
  power-saver hold.
* Small checks use `recursive/caller/guard.py`, which has its own slice. Only
  one `mguard` job may run at a time, because a second one would reset the
  shared slice ceiling.

## Results

### F1 (2026-12-19)

Results: [F1-16k-result.json](F1/F1-16k-result.json),
[F1-98k-result.json](F1/F1-98k-result.json) and
[F1-ladder.json](F1/F1-ladder.json).

* **Size and time.** 4,000 mirror pairs at each depth on P12: 885 s at 16k
  and 5,006 s at 98k.
* **Guard.** It never paused during play. The only non-running readings were
  the start-up waits. Peak 79.6 °C, while a gate job briefly ran alongside.
* **Draws.** 32% at 16k and 43% at 98k; mean length 109 and 116 plies.
* **Bias check.** The "row side" intercept is +0.8 ± 3.2 and −2.3 ± 2.9: no
  bias.

| Switch (Elo, on − off) | 16k | 98k | Earlier one-at-a-time at 98k (vs X01) |
|---|---:|---:|---:|
| NODES (×√2 counts) | +98.1 ± 3.2 | +70.6 ± 2.9 | — |
| G8 head | −23.3 ± 3.2 | −31.2 ± 2.9 | −37.0 ± 14.3 (D1) |
| K90T8 head | +23.5 ± 3.2 | **+22.6 ± 2.9** | +13.1 ± 12.6 (D1b) |
| THETA (θ₅₀₀₀) | +4.4 ± 3.2 | +4.2 ± 2.9 | +4.11 ± 3.01 |
| SPC | −6.5 ± 3.2 | +4.3 ± 2.9 | +3.30 ± 3.08 |
| DRAW | +1.8 ± 3.2 | +0.1 ± 2.9 | +0.98 ± 2.93 |
| ALPHARED1 | +1.8 ± 3.2 | **+6.4 ± 2.9** | −0.87 ± 3.10 |
| LMRDS | −0.2 ± 3.2 | −2.4 ± 2.9 | −6.67 ± 3.94 (SPRT stopped at H0; biased) |

* **Q1. The factorial reproduces effects measured one at a time.**
  * 16k: χ² = 0.04 on 2 degrees of freedom (p = 0.98).
  * 98k: χ² = 3.72 on 6 degrees of freedom (p = 0.71). The largest
    |z| is 1.71 (ALPHARED1).
  * THETA, measured by the tuning agent at +4.11 ± 3.01, came out at
    +4.15 ± 2.89.
  * Each F1 effect has an error of about ±2.9 at 98k, which one 4,000-pair
    run delivered for all eight switches at once.
* **Q2. 16k predicts 98k for every clear effect.**
  * No sign disagreement among the factors that were significant at either
    depth, so 16k is adopted as the screening depth.
  * The errors-in-variables slope of 98k on 16k effects is **0.78
    [0.70, 0.85]**: effects shrink by about a fifth with three more plies.
  * G8 grew (−23 → −31) while NODES shrank (+98 → +71).
  * Small effects can still flip: SPC went from −6.5 to +4.3, though neither
    is significant. A 16k screen should therefore pass anything near zero
    on to 98k, rather than reject it.
* **Q3. The value of speed.**
  * √2 more nodes is worth +70.6 ± 2.9 at 98k: **+141 Elo per doubling,
    about 2.0 Elo per 1% of speed**. At 16k the figures are +196 and 2.8.
  * This is self-play, which tends to exaggerate scale. Skill effects here
    are measured the same way, so the two are comparable.
  * What it implies:
    * a 68000 change costing 1% of speed must gain about 2 Elo at fixed nodes;
    * exact speedups such as AB_ASM's +1% are worth about 2 Elo each;
    * R13–14's 4.65% ordering cost needed about 9 Elo.
* **Q4. Candidates for confirmation C** (95% interval above zero at 98k):
  * **K90T8** [+16.9, +28.2].
  * **ALPHARED1** [+0.7, +12.0]. It is borderline, and it disagrees with the
    tuning agent's −0.9 ± 3.1 against X01 (z = 1.71).
  * K90T8's effect here is averaged over G8 on and off, and it may help the
    miscalibrated G8 more. C plays it on X01 alone.

### F2 (2026-12-19): the written-off search backlog

Results: [F2-16k-result.json](F2/F2-16k-result.json),
[F2-98k-result.json](F2/F2-98k-result.json) and
[F1F2-ladder.json](F2/F1F2-ladder.json).

* **Size and time.** 6,000 pairs at 16k (1,321 s) and 4,000 at 98k
  (5,807 s), on P12.
* **Guard.** It never paused during play. The 98k peak was 75.6 °C.
* **Bias check.** The intercepts were −1.1 ± 2.5 and −1.1 ± 2.8.

| Switch | Earlier verdict (equal time, 68000) | 16k | 98k |
|---|---|---:|---:|
| CORR correction history | −2.9 ± 20.5, "inconclusive" | +22.1 ± 2.5 | **+24.0 ± 2.8** |
| CONTH continuation history | −8.1 ± 29.4, "cut" | +9.8 ± 2.5 | **+18.6 ± 2.8** |
| SE singular extensions | −3.5 ± 29.4, "cut" | **−8.9 ± 2.5** | **+10.8 ± 2.8** |
| ALPHARED1 | +10.4 ± 20.8 | −1.0 ± 2.5 | **+10.3 ± 2.8** |
| THREAT | +1.2 ± 21.0 | +7.9 ± 2.5 | +4.6 ± 2.8 |
| R50 | −27.9 ± 45.4, "cut" | +0.4 ± 2.5 | +2.6 ± 2.8 |
| DRAW | +5.8 ± 20.6 | −2.8 ± 2.5 | +2.2 ± 2.8 |
| QSMC | +2.6 ± 18.2 | −1.7 ± 2.5 | +1.3 ± 2.8 |
| SPC | +4.8 ± 18.4 | −2.9 ± 2.5 | −1.0 ± 2.8 |
| HIND | +0.6 ± 20.7 | −5.2 ± 2.5 | −1.0 ± 2.8 |
| LMRDS | +8.3 ± 18.3 | −1.7 ± 2.5 | −5.7 ± 2.8 |

**What it says.**
* **Three ideas that were "inconclusive" or "cut" are large gains at
  fixed nodes:** correction history, continuation history and singular
  extensions. Alpha reduction is a fourth, now positive in both F1 and F2.
* **The old tests could not have seen them.** At ±20–30 Elo they had no
  resolution for effects of this size. They also ran at equal time, so
  they paid the 68000 cost, which fixed-count games do not:
  * The earlier correction- and continuation-history forms cost 3.7–4.3%
    of nodes per second.
  * At F1's exchange rate (2 Elo per 1%) that is about 8 Elo. CORR and
    CONTH would still net about +16 and +10.
  * These are estimates. The real 68000 cost of these ports is not yet
    measured.

**The 16k screen, graded against 98k (F2 decision 3).**
* It selected CORR, CONTH and THREAT. That found 2 of the 4 98k positives,
  missed SE and ALPHARED1, and made no false picks.
* **Pooled with F1, F1's own Q2 rule fails.**
  * SE is significantly harmful at 16k (z = −3.6) and significantly helpful
    at 98k (z = +3.9).
  * ALPHARED1 is clearly positive at 98k and slightly negative at 16k.
  * The pooled slope is 0.81 [0.74, 0.89].
* **What carries over and what doesn't.** Both failures are ideas that
  change how deep the search goes, an extension and a reduction. Their
  value only shows with the depth to use it, about 3 plies more at 98k.
  Effects through evaluation or ordering kept their sign across depths:
  G8, K90T8, CORR, CONTH and THREAT.
* **Method amendment** (from this result, for future screens): anything
  that changes depth — extensions, reductions, pruning depth limits — is
  screened at 98k. Evaluation and ordering changes may be screened at 16k
  and then confirmed at 98k.

**Candidates for C:** CORR, CONTH, SE and ALPHARED1, together with F1's
K90T8 and ALPHARED1.

### C (2026-12-19): the five winners together, against unchanged X01

The package is K90T8 + ALPHARED1 + CORR + CONTH + SE. Both sides searched
98,304 counts per move, on `8moves_v3` lines 24000+. Results:
[C-result.json](C/C-result.json) and [C.jsonl](C/C.jsonl).

* **The SPRT [0, 5] accepted H1 after 358 pairs** (554 s).
  * Pentanomial: [11, 67, 112, 127, 41].
  * **+58.8 Elo, 95% interval [+40.3, +77.6]**, at fixed nodes on the host.
  * Estimates taken when an SPRT stops tend to be high. The interval is the
    honest statement.
* **The package is less than the sum of its parts.** The five main effects
  add to about +84 (taking ALPHARED1 as the mean of F1 and F2). That is
  above the package's upper bound.
  * Mirror games cancel interactions, so overlap between ideas cannot show
    there. CORR and K90T8 both correct the evaluation's scale, so they may
    overlap.
  * K90T8's F1 effect was averaged over G8, and C plays it on X01 alone.
  * Opponent effects also differ: F1 and F2 played variant against variant,
    C plays against X01.
* **Not yet a Mac result.** CORR, CONTH and SE cost 68000 time per node,
  and fixed-count games don't charge for it. Earlier forms cost 3.7–4.3% of
  nodes per second. At 2 Elo per 1%, those costs would take roughly 15–20
  Elo off the package. That is an estimate, to be replaced by measured
  guest ticks.

**Incident (logged before P1 started).**
* C's guard logged 82.2 °C on its first reading at 21:46:37, while the job
  was still frozen waiting to start.
* The guard kept it frozen until four readings at or below 77 °C. While C
  was running, no reading reached 78 °C.
* Cause: between stages, each stage's power-saver hold ended. For a few
  seconds the laptop was back on "balanced", and the CPU boosted while the
  F2 analysis and an interactive command ran outside the guard.
* Fix from 21:57: one power-saver hold now covers the rest of the chain
  (P1), so the profile no longer flips between stages. Future chains should
  wrap every stage in a single hold.

### P1 (2026-12-19): a decision-level proxy at 98k, judged by Stockfish — killed

Results: [P1-result.json](P1/P1-result.json).

* **What ran.** Each position was searched cold at 98,304 counts with a
  setting and with its opposite. Stockfish 19 (100k nodes, WDL) judged the
  two chosen moves when they differed.
  * The budgets matched the 16k game screens: 885 s gave 19,931 positions
    for F1's factors, and 1,321 s gave 29,937 for F2's.
  * The two searches chose different moves in 37–39% of positions.
  * The guard never paused; peaks were 76.6 and 75.1 °C.
* **Kill rule.** Leave-one-out prediction error against the 19 98k game
  effects: **313 for the proxy against 88 for 16k games of the same cost.
  The proxy is dropped.**

| Correlation with the 98k game effects | Proxy | 16k games |
|---|---:|---:|
| All 19 | 0.58 (Spearman 0.42) | 0.93 (Spearman 0.63) |
| The 16 small ones (without NODES, G8, K90T8) | 0.17 (0.14) | 0.66 (0.38) |

**Why it failed (inference).**
* **Signal per decision is tiny.**
  * Even √2 more nodes, worth +70 Elo in games, moved the expected score by
    only 1.4 ± 0.5 thousandths per decision (z = 2.6, against z = 24 in
    games).
  * Most changed decisions trade near-equal moves. Games weight the rare
    decisive ones by their consequences automatically; a per-decision
    average gives them no extra weight.
* **Cold searches can't see learning.**
  * Correction and continuation history learn during a game. In a cold
    search their tables are empty.
  * CORR (+24 in games) showed only +0.5 ± 0.4 thousandths per decision.
* **Some effects are lost or reversed.**
  * Singular extensions (+11 in games) came out negative (−0.8 ± 0.4).
  * The judge rewards single-move quality, which is not what a deeper,
    extending search wins games with.
* **Bottom line.** A decision proxy would need warm, in-game state, a judge
  aligned with game outcomes, and far more samples. Each of those erodes the
  cost advantage over games, which P12 and the mirror design have already
  made cheap.

## Overall (2026-12-19)

* **Measurement.** Games at the target depth remain the meter, and they are
  now affordable:
  * P12 is about 10x the old single slot;
  * the mirror factorial measures 8–11 changes at once;
  * one 4,000-pair 98k run (about 85–100 minutes) gives every factor about
    ±2.9 Elo.
* **Screening depth.** 16k screens are fine for evaluation and ordering
  changes. Depth-changing ideas must be screened at 98k.
* **What the method found.** Four written-off search ideas and one
  calibration change, confirmed together at **+58.8 [+40.3, +77.6]** against
  X01 at fixed nodes.
* **Next.**
  * Mac ports of CORR, CONTH, SE and ALPHARED1 (and the K90T8 head), priced
    in exact guest ticks at 2 Elo per 1%, then Max Plus 40/2.
  * Tuning the new features' constants jointly with calibration.
  * Weak positives (THREAT, R50) and new ideas, at 98k.
