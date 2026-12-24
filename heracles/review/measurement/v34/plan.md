# Heracles 3.4 · first experiments (2026-12-20)

Baseline: `method/m1` **ff127dd89b762efc6fc463b621bb72fa9ae68870**
with `HERACLES_V33`. This is the K90T8 + ALPHARED1 player, not the default
in either checkout. Build isolated copies. **Every** fixed switch mask must
include `0x04`: `RC_ALPHARED1_ON` consults the mask instead of the release
define when `HERACLES_SB` is active. E.g. M1's fC = 0x20 is not 3.3 + CORR.
Use the existing [thermal protocol](../method/README.md#tools).

## C1 · Does CORR still help? (before games)

* Compare `0x24` with 3.3 directly, at 98,304 counts/move. Predict a positive
  effect smaller than the +24 Elo F2 effect on X01, because the new head
  can already correct some of the errors. Check both builds against the
  corresponding F2 switchboard settings on M1's gate before playing.
* Fixed **768** reversed pairs, `8moves_v3` zero-based lines [26000,26768)
  (public host development pool, outside F1/F2 and the played C prefix).
  No replacement, no interim decision. Two new processes per game; replay
  all moves from the opening, tune/match.py adjudication and legality checks.
  P12. Report W/D/L, pentanomial and paired 95% interval as in tune/sprt.py.
* A lower endpoint above zero establishes a host gain. Price total guest
  ticks per count against **3.3**; use 141 Elo/doubling only to prioritize
  candidates. No promotion without fresh equal-clock games on Max Plus.

## C2 / Q1 · Unchanged-tree probes (before sampling)

* Use 64 public starts [18000,18064), 6 consecutive 3.3 turns for each
  side at 98,304 counts. Replay these trajectories separately under full
  CORR; compare every iteration and submitted result to uninstrumented
  builds. First turn cold, report warm data separately. Count within
  openings; visits are not independent examples.
* C2: price key upkeep, reads and gravity on the Plus. For per-color
  non-pawn keys, predict the remaining error **after** CORR at eligible
  updates using past observations only. Include a no-extra-key control;
  separate repeated positions and hash aliasing. Check both adding the
  term and replacing continuation within its memory budget. Require lower
  held-out squared error across openings before spending guest RAM.
* Q1: on 3.3, after material and cache misses, only direct non-check,
  null-window qsearch with phase > 6, a real quiet move (exclude castles),
  valid parent and non-mate window. Compare negated parent and adding the
  mover's tapered positional from-minus-to at 64 and 32 cp. Report skips
  and false highs. Pilot a return of beta at the lower margin if fewer than
  1% of proposed skips disagree, else try the higher margin under the same
  rule. Never cache or learn from that estimate. Require a net guest time
  saving before a playing screen; price the PST increment against parent alone.
* C2 details: first 32 openings fit, last 32 check. Two 8192-entry signed
  word tables per side to move (64 KiB combined). Shadow updates use the
  original gravity rule on `best − corrected`, after collecting the prediction
  at **node entry**. Compare least-squares predictions of `best − raw` from
  intercept + pawn + continuation, adding both new terms or substituting
  them for continuation. Primary: warm eligible writes. Also report exact
  bounds only and exclude same-board last writers as a sensitivity check.
  These are selected search results, not ground truth. Q1 uses both halves.

## C3 / Q2 / N3 · pricing and screens

* Price ordinary + late + second by total ticks / total counts. Check all
  299 submissions against each variant's own host. C3 `key16` narrows only
  the switchboard key. `fast` also moves it into spare accumulator bytes,
  stores previous destinations directly, drops unused switches and narrows
  the update. Both must reproduce full's traces including every iteration
  with rescan checks on. `disabled` must reproduce base. `exactq` applies
  correction to full evaluations only; `main` leaves Q entirely uncorrected.
  Predict little change for exactq but loss of signal with main. Screen
  each against full and off on the same 384 evaluation-only development
  pairs [16000,16384) at 16,384 counts. If a pair of builds is identical
  on all 299 probes, first look for a difference in these games.
* Q2: price both eligible Q1 shortcuts at their qualifying margins. If
  faster than 3.3, screen the fastest at 98,304 counts [16400,16784).
* N3: fixed 512 pairs at 16,384 counts [17000,17512) for each comparison.
  Positional-only (+1/8 PeSTO PST) against 3.3; full (7/8 3.3 + 1/8
  PeSTO) against its scale control (7/8 3.3 + 1/8 3.3 material), and scale
  control against 3.3. All retain 3.3's bucket tempo calibration before
  blending. Predict little beyond calibration; a whole-board host rescan
  isolates strength. Also play full directly against 3.3. Only take a
  blend to 98k if positive against its control and stock; no port on
  inconclusive evidence alone.
* All host screens here are exploratory, use the same two fresh processes
  and adjudication as C1, and finish the specified sample. Intervals are
  pointwise. Do not pool across matches or select a winner on label loss.

## N1 / N2 · matched FE continuation

* Start from the exact FE 5.57M float model behind 3.3. Rather than
  re-running the 40-epoch original experiment, use a short matched
  fine-tune: eight epochs, 524,288 unit-weight examples, batches of 4096,
  same shuffle and Adam schedule in all arms, QA128 at 1.57, then K90T8.
  Predict that refresh helps; risk: too much early middlegame data or
  tactical noise. Require a game win vs the matched older data, plus
  improvement over 3.3, before another refresh.
* Warm roots from [15000,15160), 98,304 counts and six turns per side;
  sample only turns 2–6. Hold out the last 16 complete opening families.
  Reservoirs: uniform non-check main evaluations; within 24 cp of shallow
  reverse-futility decisions; **both** child boards when searched rivals
  return within 24 cp (including bounds). These are sampling rules, not
  labels. Replay uninstrumented submissions and iteration traces. Select
  65,536 unique boards (1/8 of the set) with seed 20261220, 4,096 more
  for checking. Exclude overlap in the NN inputs (placement + turn).
* Older player: same 458,752-row common tail from big_avg_part01, but
  replace the 65,536 by old-distribution positions from big_avg_part00.
  Label **both** replacements and the warm holdout again with Stockfish
  19 d8 and Patricia 5.1 d4. Same quantile map fitted to pooled training
  rows only, average in sigmoid space. Report warm and older checks
  separately (part02 for the latter). Only the new samples have game IDs;
  no family-level claim for historic data.
* N2: against the old-distribution control, train both MG/EG endpoints
  jointly with all H48 parameters. Use mover-relative, unmirrored PSTs,
  regularize toward zero, center by piece and phase to remove material
  constants. Compare integer raw scores to independent reconstruction.
  All arms inherit the same frozen calibration (zero additional games).
* 512 reversed pairs each at 16k [14000,14512) for refresh vs older,
  tapered vs older, and older vs 3.3. Evaluate refresh and/or tapered
  directly vs 3.3 if positive vs older. Advance only positive point
  estimates on both controls to a fresh 98k test. Single seed, pilot
  resolution; no claim that a null rules out full-scale retraining.

## C4 · add non-pawn history

C2 warm MSE change vs refitting the existing two inputs: −84.03
[−118.93,−49.13] adding, +29.64 [−1.50,+60.78] replacing. Only the
addition passes. Test at 3/4 strength per table (fit slopes 0.717 and
0.676). As in C2 use the entry pawn+continuation score, not the final
four-term prediction, as the learning baseline. Compare with fast on
512 reversed pairs [15400,15912), 16k. Price incremental keys and all
lookups on the Mac. Expect prediction gains to translate only partially
to games; require at least the speed price in the point estimate before
considering a 98k confirmation.

## R2 · equal-clock check of correction alone

If C1 clears zero and its point estimate exceeds `141 log2(fast/base)`
(tick cost per count), test `fast` directly against the archived 3.3
disk. Require 299 JIT, 51 interpreter (special), perft, boot, memory and
accelerator checks first. One fixed **160-pair** sample of fresh Max Plus
lines [27600,27760), cyclic 40/2 as in `method/v33/rt_match.py`. Both
colors, 2 MiB TT, new boots, no adjudication by score, 400-ply cap.
Report W/D/L, flags, illegal moves, paired 95% interval and node ratio.
A lower endpoint above zero with no illegals supports a timed advantage.
This is a limited-power check; an interval crossing zero is unresolved.
No FIDE extrapolation. A larger integrated candidate needs a fresh deck.

## Queue

* C3: 16-bit key equivalence, cheaper CORR, full-eval-only and main-only
  ablations; compare against full and off. Consider continuation history
  and singular extensions independently at 98k.
* N1: refresh a fixed share of the H48 training set from warm 3.3
  searches. Match teacher, weights, steps and seed to an older-distribution
  control. Keep game families separate. N2: train a two-endpoint residual
  jointly, keep material once. N3: compare PeSTO blends with calibration
  alone. Evaluation screens at 16k, confirm at 98k.
* T1: after freezing candidates, equal-budget calibration-only, search-only
  and joint tuning, with new openings for confirmation. The final test is
  cyclic 40/2 on Max Plus vs the archived 3.3 disk. Keep the reserved Mac
  and blind decks out of development.

## F3 · search ideas from the survey and the deferred features

Use the [engine survey](../../../../docs/ENGINE_RESEARCH_SURVEY.md)
§§3.12/4 for four cheap policies alongside the old two-ply continuation
history and singular-extension bundle. Keep ALPHARED1 and K90T8 always
on; keep CORR on if C1 clears the R2 gate. M1 mirror factorial with 768
pairs [13000,13768), seed 20261221, 98,304 counts, no interim decision.
Fit all main effects with M1's pair-robust errors; require a positive
lower endpoint before further investment and price vs the parent on
Max Plus. Interactions are a risk, never add effects for a package claim.

* `policy`: reward quiet moves by the decrease in static evaluation
  relative to the parent (sum in opposite perspectives), capped ±64.
* `soft`: return beta + 1/4 of excess on reverse futility, not the
  optimistic full score.
* `seehist`: change quiet SEE margin by −history/128.
* `no_null`: veto a null move with a shallow TT upper bound below beta
  **+ 32 cp**. Pre-game amendment: the first draft used beta, a no-op
  because 3.3 already limits `eval` to the TT upper bound. In practice
  this tests just the 32 cp band starting at beta.
* `CONTH`, `SE`: existing F2 definitions. Expect these two to transfer
  at equal counts but to be expensive. Of the new rules, predict the
  strongest effect from policy history.

## N4 and the 98k gates

The tuning worktree already chose BIG10 seed 2 (FE + about five million
more positions) against **retrained** FE. Test the outstanding transfer to
actual 3.3 with K90T8 and ALPHARED1. Export the archived float file,
QA128 ×1.57, 3.3's existing J order. Check the permutation, full LUTs,
lane bounds, and raw scores. Screen 512 reversed pairs [12000,12512)
to avoid the N1 sample. Use
16k as for the other N arms. Expect at most a small gain.

For the N arms clearing their 16k point-estimate gates, play 512 fresh
pairs each at 98,304 against stock using [11000,11512). Also use that
deck for a C3 ablation only if positive versus full and above its
estimated 98k price against stock; C4 needs ≥13.63 Elo versus fast to
qualify. The control-only older continuation and scale blend need to
clear zero at 95% at 16k to qualify independently. Shared deck for
comparability, pointwise intervals, no pooling. A positive 98k lower
endpoint and point estimate in excess of guest cost are necessary for
inclusion in a package. Consider Q2 by the same 98k criteria. An
integrated player will be checked on a different set of openings.

## T1 · matched calibration pilot

Freeze a separate calibration target: 3.3 with the **exact** C3 port
(`fast`), as suggested by the [calibration handoff](../descent/HANDOFF-calibration.md).
This tests whether tuning recovers value lost when combining CORR and
K90T8. The untuned arm missed the R2 gate, so even a win against it
requires a fresh test against 3.3. Hold this target fixed independently
of F3, new nets, and the C3 ablations. Do not transplant a winning tune
to another network or feature set.

* 98,304 counts throughout. Each SPSA arm sees the same 384 reversed
  pairs [9000,9384), with corresponding perturbations matched. Compare
  (A) neural gain/tempo above phase six, (B) reverse futility, razor,
  null reduction, futility, lazy margins and correction gain, (J) all
  controls jointly. Activation, lane, material and endgame code fixed.
* 24 batches of 16 orthogonal ± directions using common random column
  and sign permutations (seed 20261222). Unit steps, bounds and rounding
  in `calibrate.py`. In normalized units use `c = (1+k/4)^−.101`,
  `a = .075 (1+k/4)^−.602`, k from zero. Add `a/c` times the sum of
  perturbation signs × (plus points − minus points) over the batch,
  then clamp. Use the mean of the last 12 iterates, never the best
  training score. Audit every game's actual UCI settings and LUT checksum.
* Freeze all three. Test each versus untuned on [9400,9656), then
  J directly versus the higher scoring separate tune (A on ties) on
  [9700,10084). Require the latter paired 95% interval above zero to
  credit joint tuning. Select J if it clears this hurdle, otherwise the
  stronger separate arm. Require a positive point vs untuned before
  testing the nominee against 3.3 on [10100,10612). Identical settings
  have zero difference by construction. Use the other 98k gates for
  subsequent consideration. This is a small pilot, not a converged tune.

## N1d · is the lower error more than a scale change?

After seeing the raw errors, before playing the trained players, use the
16 check openings only for this explanatory diagnostic. Compare `older`
and `refresh` after fitting each a gain on the neural term, a gain on
material and an STM offset. Fit sigmoid MSE on 15 openings and score the
omitted one, repeating for all 16. Count how often the two child scores
order the **1,035** held-out rivals as the pooled teacher does (omit tied
teacher labels, half credit for equal predictions). Also give the subset
where both teachers independently agree on a strict order. Same child
perspective for both positions, no search, no model selection. Expect
calibration to account for part of the gain; a drop in absolute error
need not improve the ordering of moves. Reuse of training folds makes
cross-fitted differences descriptive.

## I1 / R3 · final selection

* For F3, isolate every factor with a positive 95% lower endpoint in a
  fixed 3.3 build. Verify it against the switchboard and measure the
  same 299-search suite. A factor costing more than its point estimate
  is out. As with CORR, a standalone implementation can avoid the cost
  of unused switches and storage; use the cheaper price only if it
  reproduces the switchboard's behaviour. For other tracks apply the
  98k gates above. There is no requirement to nominate a player if
  none qualifies.
* Use all compatible qualifying F3 factors, one evaluator and one
  correction scheme. Where variants are alternatives, prefer the
  largest 98k point estimate less cost. T1 is a standalone player.
  Require any combination, and also any single nominee, to beat stock
  on **768** fresh reversed host pairs [18500,19268) at 98,304 counts.
  No stopping early. A 95% lower endpoint above zero and an estimate
  exceeding the measured cost are required. Do not add main effects.
  Specifically, if T1 qualifies alongside other features, compare its
  net estimate with the **largest single** other qualifying net estimate;
  only take T1 if strictly larger. The Q2 parent shortcut and correction
  of Q are alternative stand-pat paths. Only main-only correction is
  compatible with Q2. Use the same individual comparison to break that
  conflict. These are selection heuristics, not estimates of joint value.
* For a passing nominee require full disk, perft, memory, JIT and
  special interpreter checks. R3: same protocol as R2 with the archived
  3.3 disk, **256** fresh reversed pairs [28000,28256), one fixed test.
  Count each 8moves_v3 start as eight free moves per side, using its
  fullmove field. Report flags, illegal moves and sensitivity to caps.
  Require a 95% lower endpoint above zero and zero illegal moves for
  promotion. This is self-play at cyclic 40/2 on Max Plus.

## N1e · why did lower error coincide with worse games?

After N1a (−54.74) and N1b (−27.20), check whether fine-tuning
changed tempo even though each net used K90T8. On the same check and
prior boards exclude checks and en passant, flip only side to move and
separate raw scores into the half-sum (tempo) and half-difference
(position). Report deployed cp for buckets 3–7 separately. Expect
higher tempo in the refreshed net: the search sample includes positions
where the mover can recover hanging material. On the 64 exposed warm
trajectories, compare the last completed depths, adjacent iteration
score swings, and move changes at 16,384 counts. Descriptive only:
neither re-fit a head nor alter selection on these data.

## Conditional N3 port

N3d passed against stock and N3b's point estimate was positive. Require
the fresh D-blend lower bound above zero before building for the Plus.
Use the existing per-real-move accumulator stack, with one extra packed
32-bit word per slot for middlegame and endgame totals. Null moves do
not push; undo pops. Apply queued deltas on a full cache miss, handle
promotions, displaced en passant captures and the rook delta, and taper
before the final division by eight. Protect the 0x88 offboard twins:
their first six bytes hold the side-flipped Zobrist keys on the guest.
Keep the C rescan as the reference and require identical 299 traces,
the same screened host binary and actual guest pricing. A win against
3.3 does not identify a win against scaling alone.

## Q3 · what changes a move when Q2 skips NNUE?

Q2 scored +16.30 [0.11,32.55] against 3.3 but changed 260 of the 768
submissions on the Q1 trajectories, despite agreeing with the immediate
stand-pat decision on over 99.9% of proposed warm cutoffs. Separate
three interventions: clip only true highs to beta, promote only false
highs to beta, or suppress just the eval-cache write. Also clip and
promote together with writes retained. Use the 64 exposed warm lines
at 98,304 counts, carrying each player's own search state. Check the
unmodified and all-three paths against the original traces and the
unmodified counts against Q1. Compare each intervention's actual
submissions to stock and to Q2. Expect clipping true highs to change
more submissions than the rare false highs. This explains sensitivity,
not strength; no selection or tuning on these results.

## I1a · which parent score is Q2 using in the combined player?

After I1, while R3 is running, check the interface between `main` and
`q32` on the **exposed** 64 warm trajectories. Q2 now reads the corrected
parent from the evaluation stack. Keep the integrated tree fixed. At
each eligible visit record whether a raw parent, corrected parent, both
or neither would skip. Compute the exact immediate stand pat even on
skips, restoring the displaced cache entry. Count false highs and misses
by at least 100 cp in each group. Expect changed decisions in both
directions and a warm false-high rate still below Q1's 1%. Check real
quiet deltas, incremental pawn keys, and every iteration and submission
against the frozen player. This diagnostic cannot change the candidate
or the clock-match decision.
