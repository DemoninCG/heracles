# Which advantages survive the captures?

27 December 2026 · [Sampling plan](plan.md) · [Tactical test plan](settle-plan.md)

**Observation.** A new attack and defense calculation improved agreement with independent referees by 6.82 percentage points when ranking two stand pats. After giving both estimators the same four plies to resolve immediate tactics, its advantage fell to 0.35 points. This reduction was large and repeatable across opening families. In contrast, the much larger teacher retained a clear advantage at that horizon.

## Why these particular positions?

Heracles often asks whether it can get **at least** a certain score down one move and then down a different move. In root perspective a threshold of `k` is the same question at any ply; for the other side the complementary question is `1−k`. Collect two endpoints under different first moves, from the same completed attempt and with the same `k`. Both original scores must be within 160 cp of it. There is no engine judgment in selecting which of those pairs to keep.

The [sample](sample.jsonl.gz) covered **342 of the 512 exposed development turns**, in 223 opening clusters. All four cells existed on 321 turns. The other 170 had no eligible pair. There were 4,195,382 eligible pair occurrences before sampling one per nonempty cell and turn. The 1,330 resulting pairs contain 2,472 distinct full histories. The observer reconstructed each move by finding the unique legal successor with the recorded key and clock. An independent replay checked legality and orientation. Cold H matched every observed stand-pat score. The endpoints are genuine positions in different hypothetical lines; neither player necessarily has to enter either one.

| Cell | Sampled | Both referees agree¹ | Opposed votes |
|---|---:|---:|---:|
| Same player to move, H answers alike | 338 | 283 | 12 |
| Same player to move, H answers differ | 328 | 283 | 8 |
| Different players to move, H answers alike | 336 | 298 | 7 |
| Different players to move, H answers differ | 328 | 287 | 10 |
| Total | 1,330 | **1,151** | 37 |

¹ [Reckless 0.9.0](R.jsonl.gz) and [Viridithas 20](V.jsonl.gz) each favor the same endpoint by at least 20 of their own cp at depth 12. On the remaining 142 pairs at least one abstained. Each analysis started fresh with the public move history. All requested depths were reached. Stockfish 19 and Patricia 5.1 provided [separate](S.jsonl.gz) [predictions](P.jsonl.gz).

## Learning targets and referees

Percent agreement on the 1,151 decided pairs, with half credit on ties. Approximate 95% intervals cluster all judgments from the same six-ply opening together. The two right columns separate 770 cases where **both** H tactical returns equaled the observed stand pats from 381 where at least one changed. This split is defined by H's work. The original returned scores can be bounds obtained with different remaining budgets.

| Predictor | Agreement [95%] | Neither changed | Either changed |
|---|---:|---:|---:|
| H static | 66.29 [63.36, 69.22] | 75.71 | 47.24 |
| H live tactical return | 76.85 [74.44, 79.26] | 75.71 | 79.13 |
| S static | 80.54 [78.19, 82.89] | 85.71 | 70.08 |
| H plus board part of S−H | 74.28 [71.68, 76.89] | 79.68 | 63.39 |
| H plus tempo part of S−H | 71.20 [68.39, 74.01] | 77.47 | 58.53 |
| [Raw readout](../readout/README.md) | 71.29 [68.47, 74.11] | 78.44 | 56.82 |
| [Guard](../revisit/README.md) | 73.11 [70.49, 75.73] | 79.35 | 60.50 |
| Stockfish depth 4 | 93.27 [91.84, 94.70] | 92.79 | 94.23 |
| Stockfish depth 8 | 95.22 [93.81, 96.63] | 94.55 | 96.59 |
| Patricia depth 4 | 89.57 [87.87, 91.28] | 89.22 | 90.29 |
| Patricia depth 8 | 95.22 [94.04, 96.40] | 95.13 | 95.41 |
| Equal weights, Stockfish 8 + Patricia 4 | 94.27 [92.92, 95.62] | 93.83 | 95.14 |
| Phase weights, Stockfish 8 + Patricia 4 | 95.66 [94.35, 96.96] | 94.81 | 97.38 |
| Equal weights, both depth 8 | 96.00 [94.82, 97.19] | 95.32 | 97.38 |
| Phase weights, both depth 8 | **96.26 [95.09, 97.44]** | 95.71 | 97.38 |

**Same reported accuracy, different information.** Stockfish 8 got 1,096 right and 55 wrong. Patricia 8 got 1,095 right, two tied and 54 wrong. For blending, map absolute scores to empirical percentiles separately for each engine and depth, restore the signs, and average. The calibration folds exclude the same opening cluster. Phase weights give Stockfish 75% above mean phase six and 50% otherwise. The phase-weighted depth-eight blend corrected 19 Stockfish errors and introduced seven, a net +1.04 [+0.15, +1.93] percentage points. The equal blend led by +0.78 [−0.38, +1.95]. At the same nominal depth the two engines spent very different work: Stockfish averaged 2,697 nodes and Patricia 9,327. More expensive teaching is an offline option. This is a promising distinction on these endpoints, with several blends inspected. The [earlier comparison on first moves](../continuations/README.md) gave much less reason for confidence.

**A broader panel.** For each pair with a Reckless opinion, predict it using a majority of Stockfish 8, Patricia 8 and Viridithas 12. Interchange Reckless and Viridithas to predict the other opinion. No referee participates in its own prediction. Average the available grades within each pair. On 1,285 pairs with at least one vote, this majority got 93.77% [92.52, 95.03], Stockfish 8 alone 91.79% and the phase-weighted depth-eight blend 92.57%. Majority minus Stockfish: +1.98 [+0.64, +3.33]; majority minus the blend: +1.21 [+0.06, +2.35]. At opinion thresholds 1, 50 and 100 the former contrasts were +1.96, +2.58 and +3.06. This comparison adds a third, deeper analysis and is on a different sample. It does not establish the Elo of training a smaller engine on such votes.

## Why can the cheaper models look helpful?

Raw gained **10.00 [6.48, 13.52]** points when the two sides to move differed, and −0.18 [−1.95, +1.59] when the same side had the move. A larger constant for having the move can reverse the ranking of two opposite-parity positions, even though it says nothing new about either board. Guard also gained 10.00 points on opposite parities, and 3.53 [0.45, 6.62] on equal ones. The [model predictions](students.jsonl.gz) and the graph-only corrections therefore leave open whether either changes a judgment the tactical search would fail to reach by itself.

**Reopen both endpoints.** Generate the whole tactical game out to four additional plies, all legal evasions when checked. Back up each model at each horizon separately, without TT, delta pruning, or threshold cutoffs. On a second pass within that computation enforce the ordinary static exchange exclusion (SEE). On a checked horizon use mate when there is no escape, material otherwise. All models see exactly the same alternatives within each test. A total of **304,285 nodes** and 271,745 ordinary neural endpoints supported all the [comparisons](settle.jsonl.gz). The implementation matched the available independent static values exactly. In this test the board-only change truncates a half-centipawn toward zero; the direct table above kept fractional differences.

| Estimator, with SEE | Static | One more ply | Two | Three | Four | Advantage over H at four |
|---|---:|---:|---:|---:|---:|---:|
| H | 66.29 | 80.54 | 81.58 | 83.23 | 83.32 | — |
| S | 80.54 | 86.79 | 88.14 | 88.66 | 88.88 | **+5.56 [3.29, 7.83]** |
| Board part only | 74.37 | 85.40 | 85.97 | 87.10 | 87.19 | +3.87 [1.73, 6.00] |
| Add 32 cp | 72.94 | 80.76 | 82.88 | 83.49 | 83.84 | +0.52 [−1.18, 2.22] |
| Raw | 71.29 | 80.63 | 82.32 | 83.28 | 83.54 | +0.22 [−1.45, 1.89] |
| U | 65.94 | 80.63 | 80.97 | 83.36 | 83.45 | +0.13 [−1.24, 1.50] |
| Risk | 73.07 | 80.76 | 82.23 | 83.75 | 83.54 | +0.22 [−1.12, 1.56] |
| Guard | 73.11 | 81.62 | 82.36 | 83.84 | 83.67 | +0.35 [−1.19, 1.89] |
| Edges | 72.89 | 81.89 | 82.62 | 83.97 | 83.80 | +0.48 [−1.16, 2.12] |

Guard's advantage fell by **6.47 [4.50, 8.45]** points and Raw's by **4.78 [3.26, 6.30]**. Removing SEE changed the four-ply advantages to +0.09 for Guard, +0.91 for Raw and +5.65 for S. SEE itself improved H at one ply by screening optimistic captures whose answers fell just beyond the horizon. This observation concerns these game definitions; an aggressive exchange filter can omit valid sacrifices.

**What remains to be learned?** The four-ply game with S is still 4.39 [2.66, 6.11] points short of Stockfish's own depth-four search. Equal nominal horizon is not equal work and a limited set of tactical moves cannot answer all the same questions. New training should include judgments that remain valuable after tactical replies, or a demonstration that a cheap approximation *saves the cost* of computing those replies. Games remain essential: [Guard on Q writes](../live/matches/G-qwrite-Guard.games.gz) scored 57.03% against H at fixed counts despite little benefit on these fixed tactical branches.

## Reproduce

`python -B research/verdicts/sample.py`, `python -B research/verdicts/compare.py --report`, and `python -B research/verdicts/settle.py` recount the archived inputs and results. To regenerate in a fresh destination use `sample.py --run`, `judges.py S P V R -j 1`, `compare.py --students`, `settle.py --run`. Use the [live observer](../live/live_build.py), the original Stockfish network, the pinned [UCI binaries](../continuations/panel.py), the [readout models](../readout/README.md) and the built [contact extractor](../revisit/contact.py). All chess engines, ROMs and locally compiled binaries remain outside the source archive.
