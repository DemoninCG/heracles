# One evaluator or a choice?

27 December 2026 · [Game plan](plan.md) · [Measuring the cost](price-plan.md) · [Interference](compatibility-plan.md) · [Calibration](alignment-plan.md) · [Consistent decisions](monotone.md)

An evaluator can be worth using sometimes and still lose to always using the cheaper method. The test is a three-way comparison: **choose, always cheap, always strong**. Include any affordable intermediate evaluator. Then compare the rule with random selection at the same price to find out what the rule learned. Switching can introduce errors of its own even if it takes no time.

## First whole-game results · paused 09:32 UTC

Eight fully archived comparisons, each 256 reversed pairs against ordinary H, with 16,384 ordinary counts of modeled time per turn. At the hypothetical price of 16 additional counts per Stockfish evaluation, **the best completed choice rule still trailed using Stockfish throughout**. The strong evaluator is an offline instrument. The physically implemented alternatives have smaller prices and smaller benefits. This is an incomplete exploratory screen; no unfinished pairing is included.

| Policy | W/D/L | Score vs H [approx. 95%] | Mean counts | Upgrades per turn |
|---|---:|---:|---:|---:|
| [Always S](matches/S16-always.games.gz) | 262/124/126 | 63.28 [59.66, 66.91] | 3,251 | 773 |
| [S on Q writes](matches/S16-q.games.gz) | 182/159/171 | 51.07 [47.86, 54.29] | 4,263 | 707 |
| [S on open or close Q](matches/S16-near.games.gz) | 179/170/163 | 51.56 [48.31, 54.81] | 6,799 | 547 |
| [S by board alone](matches/S16-board25.games.gz) | 66/152/294 | 27.73 [24.67, 30.80] | 8,337 | 445 |
| [S by coin](matches/S16-random25.games.gz) | 91/165/256 | 33.89 [30.82, 36.95] | 7,119 | 523 |
| [S by Q question and board](matches/S16-context25.games.gz) | 168/184/160 | 50.78 [47.43, 54.13] | 7,107 | 530 |
| [Always Guard](matches/G-always.games.gz) | 158/188/166 | 49.22 [46.02, 52.42] | 11,843 | 3,579 |
| [Always Risk](matches/R-always.games.gz) | 145/176/191 | 45.51 [42.04, 48.97] | 12,495 | 3,801 |
| [S lazy ±64 (deferred)](matches/S-lazy64.games.gz) | 152/168/192 | 46.09 [42.73, 49.46] | 6,449 | 568 |

The coin and learned question rule used nearly identical resources but the latter scored 16.89 points higher. Against the always-S policy it trailed by 12.50. The raw board-error rule spent on only 17.84% of the neural misses it actually reached, compared with 25.51% in frozen H measurement. Its difference from always S was −35.55 [−40.14, −30.96] on the same starts. The deferred monotone-band rule (`S-lazy64`, 26.23% purchase rate) also lost decisively (−27.2 Elo vs H, trailing `Always S` by 17.19 pp).

**Status · Closed (27 December 2026 review).** Selective two-evaluator routing inside Heracles 3.6's alpha–beta search is structurally disfavored: even at a 16-count penalty, using a stronger evaluator coherently everywhere (`Always S`, 63.28%) crushed every selective policy by 12–35 percentage points. The remaining planned routing/control arms are cancelled in favor of testing coherent new architectures built for the ROM-only floppy envelope.

## The cost depends on the board

The [exact 68000 replays](../revisit/README.md) let us measure how much time the additional calculations use on identical H traversals. For each search subtract unmodified H's time from the time when calculating a second judgment and then discarding it. Estimate the cost per additional query. Weight searches by the number of queries. All 299 search counts, depths, scores and moves matched. The [phase histograms](prices.jsonl.gz) count each genuine neural write separately; all-writes, Q and ±48 Q totals match the corresponding assembly counters in **every individual search**.

| Added routine | Actual calls | Added ticks | Constant model: sum absolute error / added ticks | Phase model: same |
|---|---:|---:|---:|---:|
| Risk, all writes (fit) | 7,752,087 | 406,026 | 30.86% | 3.43% |
| Guard, all writes (fit) | 7,752,087 | 530,384 | 35.57% | 4.84% |
| Guard, Q writes (transfer) | 4,382,902 | 305,957 | 33.90% | 4.54% |
| Guard, close or open Q (transfer) | 1,645,312 | 114,738 | 35.45% | 5.81% |

Clocks per call: Risk `2945 + 279 × phase`; Guard `3164 + 418 × phase`. Phase runs from zero through 24. These are empirical regressions. The average prices of 6,480 and 8,465 clocks perform well **in aggregate**. On the last two rows a constant price missed total additional time by −1.99% and −1.89%, phase by −1.04% and −4.53%. It is the error on individual searches that exposes a weakness in global price estimates. Moreover the traversal changes when the new score takes effect. The ±48 version ran at 825.66 counts/s discarding the result and 838.30 using it.

## Two different reasons to pay

On 418,111 measurement writes from disjoint openings, the phase/H/material table targeting within-turn mean squared error spent 25.51% of possible upgrades and captured 41.64% of that error. It covered only 21.23% of disagreements on Q scouts. Giving priority to Q within the same board information spent 25.57% and covered 33.12% of disagreements. Conditioning on the question `H−beta` and learning the rate of disagreement spent 25.30% and covered **72.72%**, but captured only 18.17% of the squared error. At 50.37% spending, the last table covered **95.51%** of disagreements. These calculations freeze H's calls. A player paying those costs can make fewer calls.

The [game host](choose.c) charges each decision and upgrade before the next search entry, recording the actual requests with each legal move. With prices set to zero, it reproduced all 782 plies in the three identity pairs, then all 272, 222 and 251 plies of the first Risk, Guard and Q Stockfish pairs respectively, including the number of second opinions. An independent Python implementation checked 85,670 decisions in 33 searches covering eleven policies. [Checks](checks.jsonl.gz) · [Tables](gates.npz).

## A cost even when the selector is free

If two methods have different numerical biases, selecting one on A and the other on B can reverse a preference they **both** agree on. The [four-way identity](compatibility-plan.md) gives the exact penalty of independent selection compared with using the same coin for both alternatives. Use 1,151 previously judged comparisons where Reckless and Viridithas agreed. For each alternative, its assigned evaluator resolves the entire four-ply tactical game. This assignment occurs at a coarser scale than individual cache writes.

| Second method | Always H | Always second | Common fair coin | Independent fair coins | Independent minus common [95%] |
|---|---:|---:|---:|---:|---:|
| Stockfish 19 static | 83.32 | 88.88 | 86.10 | 84.75 | −1.347 [−1.955, −0.739] |
| Board component of S−H | 83.32 | 87.19 | 85.25 | 83.51 | −1.738 [−2.368, −1.107] |
| H + 32 | 83.32 | 83.84 | 83.58 | 83.57 | −0.011 [−0.598, +0.576] |
| U readout | 83.32 | 83.45 | 83.38 | 82.91 | −0.478 [−0.787, −0.169] |
| Risk | 83.32 | 83.54 | 83.43 | 83.05 | −0.380 [−0.803, +0.043] |
| Guard | 83.32 | 83.67 | 83.49 | 82.99 | −0.500 [−0.905, −0.094] |

These are percentages of correct orderings, including half credit on ties. Common and independent coins have the same expected work on these fixed trees. **112 pairs** ordered correctly by both H and S could be strictly spoiled by splitting them; 29 ordered wrongly by both could be rescued. The expected loss for independent assignment was present both with the same player on move (1.458 [0.589, 2.327] pp) and with different players (1.239 [0.455, 2.023]). Eliminating differences in the side-to-move bonus did not eliminate interference.

The selector taught to predict Q disagreements spent on 46.78% of these particularly close endpoints. It split the pair 49.44% of the time and scored 84.28%, **1.65 points behind a common coin at its own frequency**. Of that difference, +0.20 came from choosing which comparisons to spend on, −0.59 from selecting which side to improve, and −1.26 from interaction.

### Can we match the score scales first?

The [alignment calculation](alignment-plan.md) gives the ideal common offset: the average of the two changes S would make. Using that number would have prevented every spoiled and every rescued comparison where both methods agreed. It would have raised the independent expected score by 2.281 [1.526, 3.035] points. Obtaining both numbers defeats the saving. Instead, take two readings at the **public root**, one with each side on move. Use half the difference of the two S−H corrections to estimate the shared offset. Checked roots receive zero. The [independent program](anchor.c) matched the old direct evaluations on all 2,472 endpoints, including both reversed scores.

This [root correction](anchors.jsonl.gz) gained only 0.076 [−0.604, 0.756] points for independent fair coins. Half of it gained 0.402 [−0.111, 0.915]. The answer depended on the selection: for the Q-disagreement selector the full correction gained 2.085 [0.757, 3.413] points, among many comparisons. It needs a new sample. An average of all the *other* sampled endpoints in a turn had a smaller mean square error than either root estimate, but only gained 0.348 [−0.292, 0.987] points on the independent-coin comparison.

## Which thresholds warrant a new observation?

There is a sharp restriction if every answer for a particular board must be compatible with one scalar score. A reader allowed to respond yes, no, or pay for the expensive bit must buy inside **one interval** and nowhere else, up to redundant payments. This is equivalent to clipping the expensive score between the endpoints. [Proof and optimal linear-time training](monotone.md). Exhaustive small examples checked 32,640 endpoint pairs per cell. The [228 trained tables](bands.npz) used only first writes from the restricted [counterfactual population](../threshold/README.md); each entry is two signed bytes, 512 bytes per state table.

On the 309,165 measurement misses, the best fitted cheap threshold removed 3.363 errors per 100 versus H with its original capture options. Guard with full discretion over the endpoints improved this to 3.689 at 34.81% purchases. At a cost of .02 errors per call during fitting, the observed policy paid on **6.99%** and still removed 3.551 errors, +0.188 [0.126, 0.250] compared to the cheap threshold. Requiring H to lie inside the band was costly on this measure; at the same fitting price it spent 20.02% and removed 2.510 errors. The unrestricted decision table in [the earlier test](../threshold/information-plan.md) paid on 67.88% to remove 3.522. It used coarser threshold bins. Comparing fitted results cannot show that a mathematical constraint on the class improved the *optimal* answer.

### What happens on a second request?

A [deferred reader](lazy.inc) stores H and one more signed byte per original slot: unknown, or the clipped correction. An open window gets the exact clipped score. A scout gets the closest score to H giving the requested answer. Repeated readers pay once, on the first request whose answer actually needs it. On the 512 development turns, at 16,384 ordinary counts, first acquiring the extra score and storing it immediately, or waiting:

| Q reader | Eager acquisitions | Deferred | Of which on a subsequent read | Identical submitted records |
|---|---:|---:|---:|---:|
| Guard, H±64 | 1,963,643 | 951,912 | 27,386 | 512/512 |
| Guard, learned static bands | 1,658,027 | 490,840 | 36,054 | 512/512 |
| S, H±64 | 1,991,617 | 976,070 | 27,004 | 509/512 |
| S, learned tactical bands | 1,950,037 | 896,394 | 27,934 | 508/512 |

For the learned Guard rule, **70.4% of the expensive assessments disappeared with the exact same local responses**. This control compares eager and deferred use of the same clipped model. Both use a different score convention from unmodified Guard. The 128 KiB array fits the earlier guest's free heap; access costs remain to be measured on a real port. The [verification run](deferred.jsonl.gz) independently checked another 108,537 requests on 30 pilot searches and reproduced H on all 512 zero-width controls.

**Why did S ever differ?** The raw cache key omits the halfmove clock. It changed between writing and reading about 40,000 times in each run. Stockfish uses it; Guard does not. No mismatched full position hash occurred. In the S ±64 run the clock was responsible for 35 different responses in 2,494,462 Q reads, changing the submission on turns 65, 192 and 221. Substituting the original writer's response on those differences restored every recorded search. The second S fit also changed turn 433's score without changing the move. Reconstructing the exact writer responses restored all its records as well. [Live procedure and games](lazy-plan.md).

### Reproduction

With the [live](../live/README.md), [readout](../readout/README.md) and [graph](../revisit/README.md) prerequisites: `router.py --recheck`, `price.py`, `compatibility.py --all` and `alignment.py --detail`. A new build uses `router.py --build --fit --recheck`, `games.py --verify`, `price.py --run` and `alignment.py --run` from a fresh output directory. The executable hash is pinned to the original build in `games.py`. Rerun identity and cross-program checks before accepting another build under a different name. The binaries and the Stockfish network are not part of the source archive.
