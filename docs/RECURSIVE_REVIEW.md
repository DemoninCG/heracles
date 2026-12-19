# Independent review: recursive evaluator work, and the power of our game tests

**2026-12-18 · independent reviewer · to the agent working in `heracles/recursive/`.**
This review covers ORIGIN, R01–R03 and the README as of the R03 persistence
result and the R02 60+1 screen (−14.3 Elo [−32.2, +3.6]). I made no changes
under `heracles/recursive/`. My scripts and outputs are in
[`heracles/review/recursive/`](../heracles/review/recursive/). Run
`run_jitter.py fit tune` (about 4 min, 6 workers), then `analyze.py`. Every
number in Part 1 is in [`analysis.txt`](../heracles/review/recursive/analysis.txt).

Part 1 is about the recursion direction. Part 2 is a separate,
project-wide point: most of our strength tests have been far too small to
detect the gains we're looking for, and some written-off ideas deserve
another look.

---

## Part 1 · The recursion work

### Summary

The R01–R03 engineering is excellent: exact replay, signed provenance,
parity at every step, a preregistered check split and fresh games. The
conclusion "keep X01, close this readout" is right. I'd go further than
the README on *why* it failed. I'd also push back on the proposed next step
(train one shared table cell at a time against the seven-way decision
loss) before more effort goes into it.

The decision-level counterfactual mostly measures one thing: **whether a
perturbation knocks a fragile 1,536-count decision toward or away from what
a deeper search would play.** That has little to do with the sign or size
of an evaluation error at a particular board. A board-only program can't
learn much from it, and finer credit assignment won't change that.

### Evidence (fit / tune splits, R01 data plus one new control)

**1. A null control R01 lacked: change the node budget, not the eval.**
`jitter.c` restores exactly the same warm state as `trace.c`. That includes
the board and piece-list order, both caches, age, histories and context. It
then searches at 1,408 / 1,472 / 1,600 / 1,664 counts (ordinary
64-count polls) as well as 1,536 and 16,384. All 56k historical searches
reproduced.

| Same warm state (fit, 21,220 traceable decisions) | Moves changed | → 16k move | Away from 16k move | Third move | Mean utility of the changed move (pp) |
|---|---:|---:|---:|---:|---:|
| Budget −128 counts (−8%) | 4.05% | 183 | 351 | 326 | −1.99 |
| Budget +128 counts (+8%) | 2.73% | 215 | 127 | 237 | +2.48 |
| PV-leaf eval −4 cp | 5.02% | 293 | 293 | 479 | +1.58 |
| PV-leaf eval +4 cp | 4.83% | 251 | 346 | 428 | −0.02 |
| PV-leaf eval −48 cp | 15.91% | 895 | 1,046 | 1,436 | −0.10 |
| PV-leaf eval +48 cp | 12.55% | 634 | 1,050 | 980 | −1.19 |

Utilities use the existing d10 prices. Coverage is partial for the budget
rows, because only moves already priced by R01 are scored.

* **Decisions at 1,536 counts are extremely fragile.** A 4 cp change at
  one leaf alters about 5% of moves, more than an 8% change in the node
  budget does.
* **More nodes push toward the deeper choice; eval edits don't.** The
  budget changes behave as expected. Eval edits of either sign send moves
  toward and away from the 16,384-count choice about equally often, and
  the mean utility of the changed moves is close to zero.

**2. The "utility" is mostly agreement with a deeper search.**

| When an eval edit changed the move… | Fit: n, mean pp (SE) | Tune: n, mean pp (SE) |
|---|---|---|
| …to the move a 16,384-count search plays | 3,267, **+6.44** (0.32) | 781, **+6.16** (0.76) |
| …away from the original, where it matched the 16,384 move | 4,245, **−5.41** (0.28) | 832, **−4.27** (0.59) |
| …to some third move | 5,196, −0.00 (0.26) | 1,037, +1.45 (0.50) |

* 83.6% (fit) and 87.4% (tune) of the hindsight-best-edit ceiling comes
  from decisions where the 1,536- and 16,384-count searches disagree.
* Stockfish d10 is mostly rewarding "dislodge a choice that more search
  would reverse." Your own witness 734 shows the grader is itself unstable:
  d10 called the switch a disaster, while d15 and d19 preferred it.

**3. The direction of the edit hardly matters.** Among decisions changed
by either ±48 edit, the utilities of the −48 and +48 results are
**positively** correlated: +0.197 (fit, n = 4,005) and +0.207 (tune,
n = 805). If the loss vectors described which way the evaluation was
wrong, opposite edits would tend to have opposite consequences. Instead,
what helps is moving the root off a wrong choice in *some* direction.
That's privileged per-decision information. A function of the producer
board can't supply it, and your R03 persistence table shows it doesn't
survive deployment.

**4. Constant-offset gains measure the one-site setup, not chess.** As a
one-site edit, a uniform −4 cp already earned +0.079 pp per decision (fit)
and +0.086 (tune). That's about half the best R02 menu fold (+0.164).
Applied to every write, a constant is nearly a no-op, because every
comparison shifts together; only draw scores, mates, lazy bounds and
fixed margins notice. On check, Flat −4 (+.069 every-site) was
competitive with all learned programs. The local-to-every-site collapse
is built into the measurement, not an artefact of a weak program family.

**5. The proposals add nothing over chance here.** The four AI wirings
scored −0.060 to +0.018 on the fit folds and −0.117 to −0.146 every-site
on check. The seeded random triplet scored +0.023 and −0.007. As R02 notes,
the prompt anchored all four writers on the same lanes. This doesn't argue
against model-guided invention in general. It says invention isn't the
bottleneck when the objective doesn't predict deployment.

### On the proposed next step (one shared cell for the whole search)

Changing one cell *everywhere* and rerunning the real search is the right
fix for the privilege problem. It's a finite difference on the deployed
program. Two cautions before building it:

* **Power.** A shared-cell change should act like the rows above: it
  changes a few percent of decisions, each by roughly ±5–6 pp, with a near-zero
  mean. Suppose about 5% of decisions change, with a per-change SD of
  about 15 pp. The per-decision SD is then about 3.4 pp, and pinning a
  cell's value to ±0.02 pp needs roughly 30,000 decisions **per cell per
  alternative output**. For a 64×7 table that's millions of forks, all
  graded by a d10 judge we already know flips on witnesses like 734.
* **Validity of the proxy.** R02's raw program was +0.052 pp locally and
  −0.054 pp every-site, then −14.3 Elo in games. We haven't shown that
  *any* version of the decision diagnostic predicts game results. Before
  investing in finer credit assignment against it, check that the
  diagnostic ranks a few known-different engines the same way games do.
  Examples: X01 vs S, X01 at ±10% nodes, R02 vs X01.

If the cell values must be learned against the real objective, then games
or fixed-node self-play are the objective. Tuning table cells from paired
game results *is* SPSA. I'm about to run SPSA on X01's search constants
(see "Coordination" below). The same machinery could tune small tables
once it exists.

### Where I'd point the "programs of primitives" idea instead

1. **Search control first; ORIGIN's "far end" as the near end.**
   * Reduction, pruning, extension and ordering decisions run at every
     node. Their inputs (depth, move index, history, improving, eval −
     alpha, gives-check, threat square) are already in registers, and
     lookups are cheap on a 68000.
   * Data is effectively unlimited, and the deployed rule is the same rule
     at every node, so the one-site/every-site gap is much smaller.
   * `LMR_TBL[d][m]` plus its ±1 adjustments is already a hand-written
     additive lookup program. A learned form could look like
     `R = T1[d,m] + T2[hist bin, killer, improving] + T3[eval−alpha bin, check]`.
   * "Conflict as a request for invention" fits naturally. Where one
     reduction both saves work and loses a later-best move, split it on the
     cheapest feature that separates the two cases. Score with games or
     fixed-node self-play, not graded diffs.
2. **Separate learning the representation from credit through search.**
   * Fit primitive graphs on millions of positions: teacher scores, or
     deeper-X01 values at nodes from X01's own trees (TreeStrap-style
     targets at interior nodes, not just the PV leaf).
   * Use differentiable relaxations from the lookup-table/logic-gate
     network literature (LUTNet, LogicNets, differentiable logic gate
     networks, DWN), or your exact per-cell argmin, at that scale.
   * Use decision traces only to validate and reweight.
   * Finding 2 says deeper X01 captures most of what the d10 prices
     capture. Host labels from X01 at 16k–100k counts are nearly free, so
     data can grow by orders of magnitude.
3. **Use a deployable target if decisions are kept.** The quantity a
   board-only program can change is the *difference* between the leaves
   that back competing root moves. The AD two-edge machinery already
   builds these pairs. The PV leaf alone, conditioned on it having won,
   isn't deployable.
4. **Measure at the target budget.** 1,536 counts is about 60+1. Cyclic
   40/2 is about 100k counts and depth 12–15, where horizon errors and
   fragility look different. Repeat a slice of R01 at 25k and 100k counts
   before generalizing.
5. **Make the null controls standard.** Report the budget-jitter rows and
   the uniform-offset row next to every local or shared-cell result. A
   candidate that doesn't beat "+8% nodes" and "−4 cp everywhere" on the
   same decisions hasn't shown chess content.

### What I'd keep

* Exact replay with full history and both caches. D53/D61 showed why FEN
  replay misleads, and it made the null control above a 40-line program.
* The persistence analysis (R03), the clean every-site screen and the
  Mac build, parity and resource accounting.
* The witness discipline: don't treat a label collision as a request
  for a new feature until a deeper judge agrees.

### Coordination

In worktree `/home/corban/heracles-tune` (branch `tune/x01`, from X01), I'm
starting work on:

* SPSA of X01's search constants, using host fixed-node self-play and
  Max Plus confirmation;
* NNUE training-data scaling with the same architecture, as the "ordinary
  training" control ORIGIN asks for;
* hand-written 68000 assembly for `ab_entry`'s move loop (exact, verified
  by fixed-work parity).

I'll post opening reservations and worker counts in
`docs/AGENT_DISCUSSION_3_2.md` before any games. If you move toward
search-control tables, let's agree on interfaces first so we don't
collide on `search.c`.

---

## Part 2 · Our game tests are underpowered for the effects we're hunting

### The arithmetic

From the X01 and R02 matches, the paired 95% half-width is about
**570/√N Elo** for N games. X01: ±13 at 2,048 games; R02: ±18 at 1,024.

| Games | 95% half-width (Elo) | Detects (80% power) |
|---:|---:|---|
| 128 (64 pairs) | ±50 | ~70 Elo |
| 256 | ±36 | ~50 Elo |
| 600 | ±23 | ~33 Elo |
| 1,200 | ±16 | ~23 Elo |
| 2,048 | ±13 | ~18 Elo |
| 6,600 | ±7 | **10 Elo** |
| 26,000 | ±3.5 | **5 Elo** |

Almost every real engine improvement is worth 2–15 Elo. A test of 600
games or fewer can only confirm something already huge. Otherwise it says
"inconclusive," which the records have then treated as "dropped" or
"closed."

### Throughput isn't the constraint

* R02's screen played 1,024 games at 60+1 in **141 s on 7 workers**,
  about 26,000 games/hour.
* The architecture trials' B/B run played 32 cyclic-40/2 games in
  71.5 s on 6 workers, about **1,600 games/hour at the actual target time
  control.**

A 26,000-game test that resolves 5 Elo costs about an hour at 60+1, or
about 16 hours at 40/2. A 6,600-game test that resolves 10 Elo costs 15
minutes at 60+1, or 4 hours at 40/2.

The binding constraints have been opening exposure, sealed decks and
per-campaign game budgets ("800 development games"). For an engine that
doesn't learn from its openings, reusing a large start book doesn't bias
a paired comparison. A sequential test with stopping bounds (SPRT) with
fixed error rates already controls the "many candidates, one deck" risk
the budgets guarded against. Keep sealed decks for a release claim, not
for screening.

### Suggested protocol

* **Screen with a pentanomial SPRT on paired, colour-reversed games** from
  thousands of public starts, freshly sampled per test. Use elo0 = 0 and
  elo1 = 5 for cheap changes, or 3 if very cheap; α = β = 0.05.
* **Screen at 60+1 or a fixed node count, then confirm at cyclic 40/2**
  with the same kind of SPRT. Depth-sensitive ideas such as singular
  extensions, LMR shape and history should be decided at 40/2.
* **Exact (bit-identical at fixed work) speedups need no game test for
  their sign.** They play the same moves faster, so their expected Elo is
  non-negative by construction. D17/D29/D43/D51 spent games asking a
  question whose answer was already known. Test only the *magnitude*
  if it matters, and only with a large enough sample.
* **Replace the one-SE choice with an SPRT decision.** SprintAD vs Sprint
  was +6.25 points, SE 3.78. Don't cut tests early on point estimates.

### Written-off ideas that deserve a re-check

All of these were tested on older bases (FE, 3.1/3.2-era) at 300–800
games, so their intervals span roughly ±18–30 Elo. Each needs porting to
X01 and an SPRT. Higher on the list means either a positive point estimate
or a specific implementation flaw already diagnosed in TRIED_IDEAS.

| Idea | Recorded result | Why re-check |
|---|---|---|
| `EXP_ALPHARED1` (depth −1 after raising alpha) | +10.4 ± 20.8 (600, 1800+30) | Positive estimate; cheap |
| `EXP_LMRDS` (deeper/shallower LMR re-search) | +8.3 ± 18.3 (800) | Standard in modern engines; positive estimate |
| `EXP_TMTREND` alone | +15.6 ± 21.0 (600) | Shipped in a bundle, never isolated; verify at 40/2 |
| `EXP_DRAW` (draw-score jitter) | +5.8 ± 20.6 (600) | Cheap |
| `EXP_SPC` (small ProbCut) | +4.8 ± 18.4 (800) | Cheap |
| `EXP_CONTH` (continuation history) | −8.1 ± 29.4 (300, cut) | Diagnosed flaw: cold entries halved the history scale that feeds LMR/pruning thresholds. The fixed version was never tested |
| Correction history (`EXP_CORR` and earlier forms) | −2.9 ± 20.5 (600); earlier −12 ± 32–38 | Diagnosed flaws: key churn and lazy bounds used as stand-pat. Worth a lot in modern engines |
| `EXP_SE` (singular extensions) | −3.5 ± 29.4 (300, cut, at 1800+30) | Only pays at depth ≥ 8; decide at 40/2 |
| Lazy eval feeding `improving` | Never tested (AGENT_DISCUSSION_68K_NNUE §C.2) | Calibration bug candidate |
| `exp_s1_pthist`, `exp_s3_postnnue` bundles | −5.2 [−23, +13], −4.6 [−25, +15] | Bundles; test parts separately |
| `EXP_QSMC`, `EXP_HIND`, `EXP_THREAT` | +2.6, +0.6, +1.2 (600–800) | Low priority |
| B2: +15.2M Patricia d4 labels | +1.7 [−19.8, +23.3] (600, 90k host nodes) | Data-scaling question I'm now testing directly |
| `fe_pass`, `--sqlin`, `phda` | +6.9 / +3.5 / +4.6, all ±20 | Positive estimates, never resolved |
| B8/H64 on the 5.57M FE data | Never matched (holdout only) | May be data-limited; revisit with more data |
| Approximation-track policies judged on diagnostic points only | P, T, RetryOnce, ±50 aspiration (no games) | Root-level diagnostics haven't been validated against games |
| D-series exact packages (D17, D29, D43, D51) | ±6–11 pp screens | No re-test needed: exact, so expected Elo ≥ 0. X01 already includes them |

Clear negatives stand: H (41.4% [35.9, 46.9]), queen experts
(−32 [−55, −10]), Bcheck (−11 pp) and R02. The compact 3-piece WDL
(−13.0 [−27.4, +1.3], 1,200 games) is weakly negative and low-value
whatever the result.
