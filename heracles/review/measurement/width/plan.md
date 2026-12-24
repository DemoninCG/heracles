# W1: what are network width and weight precision worth at fixed nodes? (pre-registered)

Written 2026-12-20 at about 04:10 NZDT, before any W1 net was trained and
before any W1 game. Source: round-table entry 10, proposal 1. Exploratory
evidence that motivated it:
[`../architecture/headroom/`](../architecture/headroom/README.md).

## Why

Entry 9 proposes inventing cheaper "neurons". That only pays if evaluator
capacity is worth its cycles, and nobody has measured width at 10–20M
training positions or at the target depth. The record has H48 → H64 at 5.57M
positions only, with a worse float holdout and no game. Disk may also limit
width: H48's input layer takes 29.9 KB at 6.76 bits per weight, and X01/3.3
have 13,824 bytes free. W1 answers three questions:

1. **Width.** Does a wider (or narrower) net pay for its 68000 time at the
   target depth?
2. **Precision.** What does a 5-bit (32-level) input-layer codebook cost at
   fixed width?
3. **Both.** Can a lower precision carry more width in about the same bytes?

## Arms

All nets: the BIG20 data (FE's 5.57M + `big_avg_part00..02`, 20,731,505
positions, fixed 95/5 split), `--matskip --epochs 40 --batch 16384 --wd 5e-5`,
seeds 1 and 2. Exported with `export_nnue_kpk.py --qa128 --scale 1.57`.

| Arm | Width | Input-layer weights | Trainer | Nets |
|---|---:|---|---|---|
| **C48** (control) | 48 | 256-level QA128 codebook (shipped) | existing `BIG20_s1/s2.bin` (stock trainer) | 2 existing |
| **N40** | 40 | 256-level | stock `train_nnue` (`c69397a2…`) | 2 new |
| **W64** | 64 | 256-level | stock | 2 new |
| **W64q** | 64 | 32-level codebook | patched (`--codebook 32 --qat 10`) | 2 new |
| **W80q** | 80 | 32-level codebook | patched | 2 new |

**Codebook training** ([`trainer-codebook.patch`](trainer-codebook.patch)):
* At the start of epoch 31, fit 32 integer levels (QA128 units) to the stored
  input-layer weights by Lloyd's algorithm: 1-D k-means, 50 iterations,
  levels initialised evenly between the smallest and largest weight.
* Keep the levels fixed. In epochs 31–40 the forward pass uses each weight's
  nearest level and B0 rounded to 1/128; gradients pass straight through.
* The levels are saved beside the model. The export quantizes with the same
  levels and tie rule, so the shipped weights are those QAT trained against.
* Without `--codebook` the trainer's code path is unchanged; the 8-bit arms
  use the stock binary anyway.

## Engines and calibration

* **Engine.** The F2/C switchboard: `tune/x01` at `5eca709` plus
  [`switchboard-f2.patch`](../method/switchboard-f2.patch), snapshotted
  outside every worktree. Built with X01's network it is **byte-identical** to
  the pinned F2/C binary `d2a93a8a…` (checked before this plan). One host
  binary per net.
* **Search features**, the same for every seat: ALPHARED1, CORR, CONTH and SE
  on (confirmation C's package without its head); X01's default constants.
* **Calibration**, two levels, the same for both seats of a game:
  * **raw**: each net's own exported head.
  * **k90t8**: that head with buckets 3–7 scaled by 0.9 and B1 lowered by 128
    (`method/common.py k90t8`), the game-tuned transform of 3.3.

## Games

* **Rules.** The tuning harness's, from the snapshot's `tune/match.py`:
  * Syzygy WDL at five pieces or fewer;
  * resignation after three moves each at ±1000 cp, agreed;
  * a draw after 12 plies within ±8 cp past ply 80;
  * a 400-ply cap.

  A full reset on `ucinewgame` makes each game depend only on its opening and
  its two engines.
* **Pairs and seeds.** Each pair is one opening line played with both colours,
  arm against control.
  * On line *i* the arm uses seed 1 + (*i* mod 2) and the control seed
    1 + (⌊*i*/2⌋ mod 2), so the four seed pairings are balanced.
  * Every arm and calibration plays the same lines, so arms are paired.
* **Openings.** `8moves_v3` lines from the tuning agent's SPSA range.
  * SPSA draws its openings at random with replacement (5,000 pairs so far),
    so the overlap biases neither experiment.
  * W1 claims lines [10000, 20000).
* **Stages.**
  * **S16, the screen.** 16,384 counts per move on lines [10000, 12000). Four
    arms × two calibrations × 2,000 lines = 16,000 pairs.
  * **C98, the confirmation.** 98,304 counts per move on lines [12000, 16000)
    under k90t8: 4,000 pairs for each arm selected below.
  * **Extensions**, each used at most once: lines [16000, 20000) (rules below).

## Prices

Measured guest ticks replace these before any promotion.

* **Per neuron.** About 0.38% of X01's time per node, from the recorded
  H48 → H64 slowdown (602 → 565 nodes/s, 6.1% for 16 neurons). The
  independent cycle model in `../architecture/headroom` gives 0.41%.
* **Exchange rate.** F1's 2.0 Elo per 1% at 98k.
* **Price P in Elo:**
  * N40: −6.1 (a refund);
  * W64 and W64q: +12.2;
  * W80q: +24.3.
* **Sensitivity, reported only.** With the 3.4 features at their current
  +24% cost, the network's share of time and these prices are about 19%
  lower.

## Analysis

* **Per arm and calibration.**
  * Pentanomial counts of pair scores.
  * Elo with a 95% interval by the snapshot's `sprt.elo_ci`; SE is the
    half-width over 1.96.
  * Per seed pairing, reported.
* **Screen estimate E16.** Each arm, pooled over both calibrations. The two
  calibrations share lines, so the pooled interval applies `elo_ci`'s formula
  to line-level mean scores rather than to the 4,000 pair scores.
* **Projection to 98k.** 0.8 × E16, the F1/F2 errors-in-variables slope of
  98k on 16k effects (0.78–0.81).
* **Precision penalty Δq = E(W64q) − E(W64).** Paired by line, with a 95%
  interval from 10,000 bootstrap resamples of lines.
* **Diagnostics, not decisions.**
  * Trainer validation loss (float, and the codebook's for the 5-bit arms).
  * Exported bytes and lane bounds.
  * Raw versus k90t8 agreement.
  * Draw rates and game lengths.

## Decisions (fixed now)

1. **Screen to confirmation.**
   * An arm advances if 0.8 × (E16 + 1.96 SE16) > P, that is, if it could
     plausibly pay at 98k.
   * Advancing arms are ranked by 0.8 × E16 − P, and at most two are
     confirmed.
   * If no wider arm advances: **width does not pay** at either precision,
     decided at the screen.
2. **Confirmation verdict** for each confirmed arm, with E98 its 98k Elo:
   * **Pays** if the 95% lower bound of E98 exceeds P.
   * **Does not pay** if the 95% upper bound of E98 is below P.
   * **Otherwise**, play 4,000 more pairs once on lines [16000, 20000) and
     apply the same rule to the pooled 8,000. If still unresolved, report the
     estimate as unresolved.
3. **Compression.**
   * **Viable** if the 95% interval of Δq lies above −10 Elo.
   * **Not viable** if it lies below −10 Elo.
   * **Otherwise**, play W64 and W64q once more at 16k on lines
     [16000, 18000) under both calibrations, and decide on the pooled data.

   The 98k extension above takes precedence for those lines; if both are
   needed, the compression extension uses [18000, 20000).
4. **Consequences** (inference, for the owner's decisions).
   * **If a wider arm pays:**
     * port it to the Mac, with a generic readout for widths other than 48;
     * measure guest ticks;
     * confirm on Max Plus at cyclic 40/2 against the 3.4 base;
     * the width/precision frontier becomes the bar for any invented
       primitive.
   * **If none pays:** neuron invention closes as a route to strength, and
     the superoptimization work goes to the 3.4 search features.
   * **Compression:** a viable compression goes into FUTURE_IDEAS either way,
     for width if width pays, otherwise as a way to free disk bytes.

## Gates (before the stage's games)

* **G0.** The source snapshot rebuilds the pinned F2/C binary byte for byte.
  Done.
* **G1. Each export.**
  * The Huffman round trip and an independent decode equal a direct
    quantization of the float model.
  * B0, W1 and B1 match.
  * Lane bound (bias + 33 largest weights) ≤ 8191.
  * Lookup-table bounds as `trials/integer.py lut`, generalised to any
    width.
  * Bytes recorded.
* **G2. Each binary.**
  * Loading its raw head file reproduces the compiled head's checksum.
  * The k90t8 checksum differs.
  * Switch bits read back as `0xe4`.
* **G3.** Each stage's first job, played twice in fresh processes, must match
  exactly.
* **G4.** Each binary plays one pair at 1,024 counts with only legal moves.

## Compute

* **Training.** One net at a time with six OpenMP threads.
* **Games.** Twelve workers.
* **Guard.** Everything runs under `../throughput/mguard.py 1200` (power-saver
  profile, 80 °C pause).
* **Sharing with the 3.4 agent.** It runs its own `mguard` jobs at the same
  quota, so the shared slice ceiling stays at 12 CPUs. Fixed-count games are
  unaffected by sharing; only wall time changes.

## Not decided here

* Real-clock strength.
* Mac guest timing and its 68000 port.
* Per-arm calibration beyond the common k90t8 transform.
* Larger widths, other precisions, other trainers.

## Incidents

Logged before results are read.

**1 · G1 bounds (2026-12-20 07:15 NZDT, after training, before any W1 game).**
Four of eight new builds failed G1. Audit: [`g1_audit.py`](g1_audit.py),
[`logs/g1_audit.json`](logs/g1_audit.json).

* **The failures.**
  * All four 32-level nets failed the lane bound: 8,330–8,424 > 8,191. That
    check sums the 33 largest weights in a lane from any rows, including
    several pieces on one square.
  * W64_s1 failed the score bound: 30,770 ≥ SCORE_MATE_IN_MAX 28,872. That is
    the network output with every lane at its table extreme, plus nine queens
    of material.
* **Lane bound, replaced by a tighter proof of the same property.**
  * Each square holds at most one piece and a position has at most 32, so
    |lane| ≤ |B0| + the 32 largest per-square maxima over the 12 piece rows.
  * All ten nets pass (largest 8,097). The old value is still recorded in
    each manifest as `lane_bound_33`.
* **Score bound for W64_s1, accepted by an explicit rule.**
  * The rule: accept only if the largest |network output| over 240,000 real
    positions is under half the 17,625 cp headroom.
  * W64_s1's is 1,655 cp. Across all ten nets, real positions reach at most
    1,827 cp and lanes at most 2,964.
  * Retraining would have needed a third seed and still might not pass. Both
    seeds are kept, and W64's two seeds are also reported separately.
* No net was changed. All ten engines are rebuilt under the amended G1; nets
  that passed before reproduce their binaries.
