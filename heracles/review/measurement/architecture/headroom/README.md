# Readout headroom · exploratory evidence for round-table entry 10

**20 December 2026, Claude Opus 5.5.** A pre-proposal feasibility check, not a
pre-registered training or game experiment. No games, no engine builds, no
player selection. Every job ran on one thread at `nice 19` while the 3.3
anchor-rating run occupied the machine.

Entry 9 proposes to invent better "neurons" for X01's evaluator, starting
with free readout-level primitives (the §9.3 borrow gate, then two-input
`JOIN` tables) and a soft-boundary compiler for the network's 68000 code.
This folder asks three cheap questions first:

1. **What does the readout actually cost, and how much of that cost could
   any primitive or compiler change?** [`pair_prices.py`](pair_prices.py)
   ports the D32 verifier's cycle interpreter
   ([`joint_pair.c`](../../../../discovery/joint_pair.c)) and prices all five
   linked pair programs by lane state. [`readout_cost.py`](readout_cost.py)
   applies those prices to the lane states of 60,000 labelled positions.
2. **Holding X01's 48 input-layer neurons fixed, how much held-out loss can
   different readout families remove?** [`readout_probe.py`](readout_probe.py)
   compares the borrow gates, free per-lane curves, `JOIN` tables,
   activation-pattern tables, extra width and an unaffordable dense MLP
   (a ceiling only), all fitted on the same frozen lanes.
3. **Do entry 9's §9.4 claims about R02 hold?** [`r02check.py`](r02check.py).

## Data and method (question 2)

* **Positions and labels.** The first 240,000 lines of
  `heracles-tune-data/sf/big_avg_part02.epd`: search-sampled quiet positions
  with Patricia d4 and Stockfish d8 labels averaged as for FE's base set.
  Neither FE/X01 nor BIG10 trained on this slice (BIG20 did).
* **Lanes.** Decoded from X01's `nnue_data.h` with `trials/integer.py`.
  Checked against X01's own `features` extractor on the first 3,000
  positions: clipped lanes, bucket and integer score all match exactly.
* **Loss.** The trainer's own objective: sigmoid-space MSE with
  K = ln 10 / 400, White-POV labels and the trainer's material skip.
  Reported ×10⁴. X01's integer output is converted to the training scale by
  dividing by the 1.57 export scale.
* **Splits.** Contiguous 5,000-line blocks (the file is shuffled):
  130,000 train, 30,000 validation, 80,000 holdout. Every fit is L-BFGS
  with early stopping on validation, checked every iteration and started
  from the incumbent, so a family that cannot beat its starting point
  reports the starting point. Paired holdout differences use a block
  bootstrap over the 16 holdout blocks.
* **Families** (all on frozen lanes):
  * `M1`: refit X01's square readout (8 × 97 numbers).
  * `M2`: M1 plus a free per-lane curve (16 bins, shared across buckets,
    inactive lane pinned at 0). This is free on the Mac: the RAM lookup can
    hold any function of the clipped lane.
  * `M3`: §9.3's borrow gates, all on, or chosen by their linearised effect,
    with the readout refitted.
  * `M4`: M2 plus `k` 8×8 tables over lane codes (0 = inactive, 1–7 =
    septiles of the lane's positive values), pairs chosen by a Gauss–Newton
    score on M2's residual; a random-pairs control.
  * `M6`: M2 plus twelve 256-entry tables indexed by the sign pattern of 8
    adjacent lanes.
  * `M5`: M2 plus a dense ReLU layer (8 or 32 units) on all 96 activations.
    **Unaffordable** on the 68000; a ceiling for any readout interaction.
  * `M7`: M2 plus 4 or 8 **new** input-layer neurons (768 weights each,
    both views, SCReLU, per-bucket output weights): ordinary width, on the
    same frozen base.
  * `Y`: remove 8 random neurons and refit the readout. Frozen neighbours
    cannot compensate, so this overstates a neuron's value in a retrained
    net; it only shows scale.
* **Not modelled.** Integer rounding of new tables, quantisation-aware
  retraining, joint retraining of the input layer, search, games. Holdout
  loss has ranked label sources backwards before
  ([TRIED_IDEAS](../../../../../docs/TRIED_IDEAS.md#evaluation-and-labels)); this
  probe sizes headroom, it does not nominate a player.

## Results

### 1 · What the readout costs ([`pair_prices.json`](pair_prices.json), [`readout_cost.txt`](readout_cost.txt))

Exact cycles of the five linked pair programs, by lane state (low lane
rows, high lane columns; reads in brackets). Within each state the price is
constant over the whole verified domain, which the script asserts.

| Program (pairs) | both < 0 | one live | both live |
|---|---:|---:|---:|
| `2:84` (9 pairs) | 50 | 60–86 | 118–128 |
| `6:72` (7) | 50 | 60–96 | 104–124 |
| `6:216` (5) | 54 | 60–94 | 102–122 |
| `6:163` (2) | 52 | 68–96 | 94–124 |
| `6:84` (1) | 50 | 60–94 | 106–122 |

On 60,000 positions, 42.1% of lanes are live and 0.6% saturate. The 48
programs cost **3,163 cycles per evaluation** on average (p10 2,952, p90
3,440). With every lane dead they would still cost **2,448**: about 77% of
the readout is per-pair overhead that no primitive or schedule inside the
current structure removes. Deactivating a random 10 / 25 / 50% of live lanes
saves only 2.2 / 5.6 / 11.2% of readout time, so training for sparsity is a
weak lever.

Price of width, for comparison: one extra pair program costs 65.9 cycles
per evaluation, and the update routine adds about 33–47 cycles per long per
step. One neuron in both views therefore costs about 106 cycles per
evaluation step. With the network at about 20% of time
([trials](../../../../../reports/Heracles%20architecture%20trials.md#optimization-handoff)),
H48 → H56 costs about **3.3%** of time, about **6.6 Elo** at F1's 2.0 Elo
per 1%. A two-lane `JOIN` costing about 50 cycles is about half a neuron.

### 2 · Readout families on frozen lanes ([`probe_result.json`](probe_result.json))

Holdout loss ×10⁴; differences against M1 with block-bootstrap SE.

| Family | Holdout | Δ vs M1 | Best validation at iteration | Train loss at end |
|---|---:|---:|---:|---:|
| M0 · X01 as shipped | 39.2977 | +0.2674 ± 0.0373 | — | — |
| M1 · refit square readout | 39.0302 | — | 15 | 38.52 |
| M2 · + free per-lane curves | 39.0225 | −0.0077 ± 0.0020 | 1 | 37.62 |
| M3 · borrow gates, all on | 39.0003 | −0.0299 ± 0.0121 | 9 | 38.54 |
| M3 · borrow gates, 16/24 chosen | 38.9853 | **−0.0449 ± 0.0134** | 9 | 38.53 |
| M4 · + 8 `JOIN` 8×8 | 39.0142 | −0.0160 ± 0.0033 | 2 | 38.12 |
| M4 · + 24 `JOIN` 8×8 | 39.0027 | −0.0276 ± 0.0041 | 2 | 37.44 |
| M4 · + 24 random `JOIN` | 39.0101 | −0.0201 ± 0.0052 | 2 | 38.06 |
| M6 · + 12 sign-pattern tables | 38.9949 | −0.0353 ± 0.0071 | 1 | 37.52 |
| M5 · + dense MLP, 8 units | 39.0251 | −0.0052 ± 0.0110 | 5 | 36.86 |
| M5 · + dense MLP, 32 units | 39.0383 | +0.0081 ± 0.0236 | 13 | 33.79 |
| M7 · + 4 new input neurons | 39.0218 | −0.0084 ± 0.0062 | 2 | 36.75 |
| M7 · + 8 new input neurons | 39.0249 | −0.0054 ± 0.0049 | 2 | 35.29 |
| Y · 8 random neurons removed | 52.0045 | +12.97 ± 0.24 | 55 | 51.75 |

**How to read it.**
* **The gates are clean and tiny.** They add no parameters, so 130k
  positions are plenty. The chosen mask gains 0.045 ×10⁻⁴, about a sixth of
  what a plain readout refit gains on this slice and about the size of the
  validation difference between two identical FE retrains (the trainer
  reported 0.005090 vs 0.005094, a difference of 0.04 ×10⁻⁴).
* **Every family with hundreds of new parameters is data-limited here,
  not signal-limited.** Their training loss falls far below M1's while
  validation peaks within 1–13 iterations. The MLP and width rows are
  therefore *uninformative* about what 10M positions could teach; they are
  not ceilings. Section 3 re-measures the table families with cross-fitting
  and ridge instead of early stopping.
* M0 → M1 is mostly a calibration shift between FE's training mix and this
  slice; section 3 examines it.

### 3 · Cross-fitted, better-powered follow-up ([`crossfit.py`](crossfit.py), [`crossfit_result.json`](crossfit_result.json))

Same data, lanes, splits and loss. No early stopping: single tables take one
ridge-shrunk Gauss–Newton step fitted on train and are scored with the exact
loss on holdout; sets of tables are fitted jointly by sparse ridge on the
linearised problem, with the ridge chosen on validation.

**Calibration: labels and games disagree in sign.** Per-bucket gain and
offset on X01's own output, fitted to labels (offsets in engine cp; buckets
3–7 are phase above six, where K90T8 acts):

| Fit | Gain, buckets 0–7 | Offset, engine cp, buckets 0–7 | Holdout Δ vs X01 |
|---|---|---|---:|
| global | 0.990 | +3.8 | −0.071 |
| per bucket | .925 1.013 1.022 1.012 .961 1.000 .984 .978 | +2.9 +1.9 −2.0 +0.7 +7.1 +6.0 +5.1 +6.0 | −0.175 |
| **K90T8, the games' choice (+22.6 ± 2.9 Elo at 98k in F1)** | .9 in buckets 3–7 | −8 in buckets 3–7 | **+1.267** |

The same holdout scored against the five arms of the games' 2,048-count
screen ([HANDOFF-calibration](../../descent/HANDOFF-calibration.md),
[`calib_arms.py`](calib_arms.py)):

| Arm, buckets 3–7 | Games vs X01, pp | Label-loss Δ ×10⁻⁴ |
|---|---:|---:|
| K90T8 | +7.19 (best of five) | +1.267 |
| T8 | +5.94 | +0.462 |
| K80 | +5.69 | **+2.093** |
| T16 | +5.69 | +1.383 |
| K90 | +0.06 | +0.509 |
| T+6, the labels' own direction | not played | −0.047 |

Every arm that won games worsens label loss, and the arm label loss likes
least (K80) is among the games' best. Labels want the side-to-move constant
*raised* by 5–7 cp above phase six; games lowered it by 8 cp and gained 22.6
Elo. On label loss the game-optimal head is worse by 1.27 ×10⁻⁴, 28 times
the borrow gates' entire gain. Entry 6 inferred that calibration acts
through how the search reads the numbers (pruning margins, stand-pat,
windows); this is consistent with that and shows the consequence for
selection: **a held-out-loss filter would have rejected the largest
evaluator gain the round table has found.** Any comparison of nets by loss
mixes knowledge with units, and labels pull the units the wrong way.

**Readout tables, properly regularised.** Base: X01 with the per-bucket
label calibration above (holdout 39.1223). Gains ×10⁻⁴ with block-bootstrap
SE; "cost" is the 68000 price per evaluation from section 1.

| Tables (joint ridge) | Parameters | Holdout gain | RMS change, cp | Cost on the Mac |
|---|---:|---:|---:|---|
| Per-lane curves, all 96 lanes | 1,632 | **0.230 ± 0.020** | 4.0 | 0 (the RAM lookup holds any curve) |
| Top 8 `JOIN` 8×8 | 512 | 0.192 ± 0.024 | 4.9 | ~400 cycles ≈ 4 neurons |
| Top 24 `JOIN` | 1,536 | 0.257 ± 0.023 | 5.9 | ~1,200 cycles ≈ 4.6% ≈ 9 Elo |
| Top 48 `JOIN` | 3,072 | 0.283 ± 0.029 | 6.8 | ~2,400 cycles |
| Top 96 `JOIN` | 6,144 | 0.271 ± 0.021 | 5.0 | ~4,800 cycles |
| 24 random `JOIN` | 1,536 | 0.111 ± 0.031 | 4.4 | ~1,200 cycles |
| 12 sign-pattern tables | 3,072 | 0.155 ± 0.023 | 4.0 | ~600–1,000 cycles |
| Curves + top 24 `JOIN` | 3,168 | **0.288 ± 0.024** | 5.0 | ~1,200 cycles |

* **Most of what pair tables find is unary.** All ten best pairs contain
  us-view lane 37 or 38. Those two lanes, and the same neurons in the other
  view (lanes 85–87), have the largest single-lane curve gains
  (0.092, 0.071, 0.048, 0.042, 0.040). None of the ten is a borrow-gate
  partner. Given free curves, the top 24 tables add only **≈0.06**, about
  the size of the borrow gates' 0.045, for about 9 Elo of time.
* **Pair signal is thin and saturates.** Median pair: in-sample gain
  0.029 against 0.021 expected from noise alone; 36% of pairs gain on
  holdout. In-sample excess and holdout gain correlate at 0.79, so the
  scores are real but small. 48 and 96 tables add nothing over 24.
* **The free part is the largest part.** Calibration (16 numbers) and
  per-lane curves (1.6k bytes of residuals) are worth 0.175 + 0.230 on this
  scale and cost no cycles. The earlier bends trial
  ([F/A/D/AD](../../../../../reports/Heracles%20architecture%20trials.md#neural-experiment))
  is the cautionary precedent: a smaller loss gain of this kind did not
  resolve in games (A − F +0.26 pp [−4.6, +5.2]), and section 3's
  calibration table shows why loss alone cannot decide.

**Is there anything beyond pairs?** ([`mlp_ceiling.py`](mlp_ceiling.py),
[`mlp_ceiling_result.json`](mlp_ceiling_result.json)) A dense 32-unit ReLU
layer on all 96 activations, fitted on top of curves + top 24 tables with
weight decay chosen on validation (200 L-BFGS iterations per setting):

| Decay | Validation | Holdout gain over curves + 24 tables |
|---:|---:|---:|
| 1e-4 | 40.3934 | −0.983 ± 0.097 (overfit) |
| **1e-3 (chosen)** | **39.1087** | **+0.055 ± 0.026** |
| 1e-2 | 39.2290 | +0.036 ± 0.004 |
| 1e-1 | 39.2897 | +0.001 ± 0.001 |

An unaffordable dense layer (about 14,000 cycles per evaluation as lookups)
finds about as much as the borrow gates. On X01's lanes, at this data scale,
there is little higher-order structure for chained `JOIN`s to recover. With
10M positions a dense layer could find more; that is a question for the
real trainer, not this probe.

### 4 · R02 check ([`r02check.txt`](r02check.txt))

Entry 9 §9.4 is right: with `q5` last the factored lookup needs 7
intermediate codes, with `q24` or `q80` last 15; the four-case "common answer
plus two exceptions" rewrite matches all 512 inputs. (This is the column
multiplicity of an Ashenhurst–Curtis decomposition chart.)

## What this implies for entry 9 (inference)

* The §9.3 borrow gate is real but no larger than retrain noise. It is a
  test case for mask search, not a player.
* On X01's lanes the readout's *free* freedoms (per-bucket calibration and
  per-lane curves) hold most of the available loss headroom. Two-input
  tables add about 0.06 beyond them at roughly half a neuron's cost each.
  Readout cost is dominated by visiting lanes (77% overhead), so any
  primitive that revisits lanes costs about as much as width.
* Held-out label loss disagrees with games in sign on calibration, the
  quantity that changes whenever the network changes. Nominate nets by
  games after per-net game calibration, not by loss.
* This probe cannot price width: new neurons are not learnable from 130k
  positions. That needs the real trainer at BIG20 scale and fixed-node games.

## Replay

From this folder (`mlp_ceiling.py` reads `crossfit.py` beside it), with the
archived X01 build in the sibling `heracles-exact` worktree, the tuning data
in `/home/corban/heracles-tune-data/` and the research Python. Times are
wall clock on one thread at `nice 19` beside a full 12-thread rating run.

```sh
py=/home/corban/chessmaster/.venv/bin/python
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
nice -n 19 python3 -I pair_prices.py pair_prices.json
nice -n 19 $py -B readout_cost.py pair_prices.json > readout_cost.txt
nice -n 19 python3 -I r02check.py > r02check.txt
nice -n 19 $py -B calib_arms.py > calib_arms.txt                       # < 1 min
nice -n 19 $py -B readout_probe.py probe_result.json > probe_full.log  # ~15 min
nice -n 19 $py -B crossfit.py crossfit_result.json > crossfit_full.log # ~7 min
nice -n 19 $py -B mlp_ceiling.py mlp_ceiling_result.json               # ~6 min
```

`PROBE_N` and `PROBE_BLOCK` override the sample size for smoke tests.
