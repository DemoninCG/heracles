# Learning the difference left by a tactical search

27 December 2026 · [Sampling](data-plan.md) · [Teachers](label-plan.md) · [Integer fitting](integer-plan.md) · [Games](static-games-plan.md)

The [matched-question study](../verdicts/README.md) showed a large improvement in ordering from ordinary tactical work. If a teacher already sees the gain from a capture, copying its score may teach a program something it is about to calculate anyway. Test the value of an initial estimate against the value of the position actually determining the answer after four more tactical plies.

## Data

Thirty TWIC issues (1538–1567) supplied 282,819 game records, of which 8,429 games remained eligible after the exclusions and caps. The [manifest](data/manifest.json) records the source hashes and exclusions. All selected public prefixes replayed legally with the intended board and history. Six-ply groups are disjoint between partitions and earlier live and readout groups. The restriction leaves an unusual population of openings; it is not a representative sample of opening frequencies.

| Split | Games | Public histories | With matched questions | Matched pairs | Distinct histories for labels |
|---|---:|---:|---:|---:|---:|
| Fit | 7,168 | 21,348 | 13,533 | 305,771 | 647,293 |
| Validation | 512 | 1,517 | 941 | 21,340 | 45,960 |
| Measurement | 512 | 1,524 | 946 | 21,401 | 45,014 |

The last column includes the endpoints and selected neural stops of both tactical players. The [sampler](sample.inc) replayed each original H search uninstrumented and reconstructed every chosen edge as a unique legal successor with the recorded key. All endpoint H scores matched their cold readings. Independent python-chess checking covered a further 2,048 sampled endpoints per split and their two selected continuations. In fitting, H and S selected the same complete tactical continuation on 79.74% of endpoints. H used the initial stand pat at 378,949 of 611,542, S at 410,350.

## What can we change without adding instructions?

Install a new [input layer](../lanes/README.md) in the existing slots. Every piece-square weight can change by one original integer unit either way. The independent lookup at the end of the lane still applies exactly the old activation function. Each candidate adjustment can affect the two views of both positions in a comparison. [The solver](integer.c) combines those effects before deciding whether to move a weight. The objective uses the change in the actual summed table words before the last right shift. Guest networks and validation always use integer scores after that shift. The solver verifies its final loss by recomputing all selected scores independently from the changed weights. On 64 toy pairs a second [NumPy implementation](integer.py) verified the gain and family norm of every one of 22,291 accepted updates across three trials.

`direct` fits the raw S score at the original tactical position, `leaf` fits S at H's selected continuation and `credit` gives that same continuation S's backed-up value from the original position. `abs` fits individual scores. `pair` retains a quarter-strength absolute anchor and fits their signed differences as well. A family-balance penalty was tried at three levels. All six validation winners used its weakest setting, accepting about 71,000–72,000 single-integer changes. At the strongest penalty only 545–2,267 changes survived. Each input range and output subtotal was checked against the Mac instructions.

### Does selection generalize?

Of the 21,401 measurement pairs, 21,031 across 351 families had ordinary neural stops on both sides under both policies and a strict S ordering. Reopen all four plies under every new model, including possible switches of the chosen line. Scores are percent agreement with the backed S preference, ties split. The independent comparison uses the earlier 1,151 pairs on which Reckless and Viridithas agreed.

| Selected fit | Frozen H path | Replayed | Replayed gain [95%] | Independent gain after replay [95%] |
|---|---:|---:|---:|---:|
| H | 82.894 | 82.894 | — | — |
| direct abs | 83.054 | 83.106 | +0.212 [−0.078, +0.501] | −1.173 [−2.213, −0.133] |
| direct pair | 83.277 | 83.372 | +0.478 [+0.193, +0.763] | −0.217 [−1.215, +0.781] |
| leaf abs | 83.096 | 83.149 | +0.254 [−0.054, +0.563] | −1.043 [−2.183, +0.098] |
| leaf pair | 83.239 | 83.313 | +0.418 [+0.112, +0.725] | −0.869 [−1.988, +0.251] |
| credit abs | 83.172 | 83.208 | +0.314 [+0.010, +0.617] | −1.260 [−2.430, −0.090] |
| credit pair | 83.130 | 83.191 | +0.297 [+0.005, +0.590] | −0.825 [−1.936, +0.285] |

**All six point estimates change sign.** The populations and judges both changed. This table alone cannot attribute the reversal to a teacher. Direct pair gained 0.266 [0.051, 0.482] points over direct absolute on the S comparison. Leaf pair vs direct pair was −0.059 [−0.317, +0.198] and credit pair vs direct pair −0.181 [−0.420, +0.059]. Changing the inputs switched the backed-up tactical path on about 4% of endpoints. For direct pair, recomputing the line instead of keeping the old witness contributed 0.095 [0.040, 0.150] points. The result is modest even against the teacher that supplied the labels.

**Evidence.** [All validation results](static-valid.npz) · [Selected measurement results](static-measure.npz) · [Independent transfers](static-external.npz) · [Integer changes and fit records](models/). `python -B research/settled/rescore.py` and `python -B research/settled/transfer.py` report the comparisons with the local binary matrices. `games.py` verifies three identity pairs before running named candidates.

## Whole-game screen and closure · 27 December 2026

Four of the six static validation winners finished their full 256-pair (`screen`, 16,384 counts) matches against H112 before the review pause:

| Model | W/D/L | Score vs H [clustered 95%] | Elo |
|---|---:|---:|---:|
| [directabs0](../live/matches/M-directabs0.games.gz) | 172/176/164 | 50.78 [47.17, 54.40] | +5.4 |
| [directpair0](../live/matches/M-directpair0.games.gz) | 165/182/165 | 50.00 [46.75, 53.25] | +0.0 |
| [leafpair0](../live/matches/M-leafpair0.games.gz) | 169/169/174 | 49.51 [46.32, 52.71] | −3.4 |
| [creditpair0](../live/matches/M-creditpair0.games.gz) | 169/164/179 | 49.02 [45.61, 52.43] | −6.8 |

**Status · Closed.** All four played flat against H112 (matching the negative transfer against independent referees). Single-step ±1 coordinate edits on frozen H112 weights cannot overcome the underlying `(768 → 112)×2` representational ceiling. The remaining static fits and the deeper-teacher ±1 sweep (`search-plan.md`) are closed so compute goes to clean-sheet architectures trained from scratch for the ROM-only floppy envelope.
