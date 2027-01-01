# A tactical question the player can sometimes skip

27 December 2026 · [Counterfactuals](plan.md) · [Fitting rules](fit-plan.md) · [Games](games-plan.md)

An immature evaluator can miss an immediate cutoff that a legal capture would obtain anyway. It can also assert a cutoff wrongly, without giving the tactical search a chance to expose it. The experiment asks explicitly what would happen if the **stand-pat option were removed**, even in positions where that option has already ended the actual search.

### Measurements

Take H's genuine narrow-window quiescence readings with phase above six, threshold within ±2,000 and score within 160 cp of it. Keep one quarter deterministically. On the frozen fit, validation and measurement histories this gave 2,829,342, 341,847 and 359,621 cases. Every original submission was checked against an uninstrumented repeat. One fit reading differed from cold evaluation (an evaluation-cache hit, 282 vs 366); the fit retains the number the search actually saw. No such discrepancy occurred on validation or measurement.

On the **359,621 measurement questions** both players' hidden tactical alternatives were actually searched to four additional plies under the stated rules. H and S disagreed on 108,666 immediate stand-pat bits (30.22%) and 75,348 of the resulting tactical answers (20.95%). The real H answer differed from the isolated H answer on 2,243 occurrences, with 20 live calls unfinished. These questions came from 447 of the 512 histories. Earlier terminations and late material can leave a turn without eligible requests.

Let `C_H` indicate that H already finds a satisfactory capture and `Y_S` be S's full tactical answer. Among 37,543 immediate H cutoffs the static teacher would veto, **11,106** have a favorable tactical continuation under H. Of the 71,123 cutoffs it would newly grant, **35,821** already have such a continuation. With H's descendants held fixed, even installing the full answer from S at this particular stop leaves 10,608 errors (2.95%): `C_H = 1` on a board where S judged no continuation satisfactory. Changing a standing judgment alone cannot remove a winning capture under the old evaluator.

### Fitted classifiers

The [comparison tables](learn_bits.py) learn one signed cutoff threshold per row using exhaustive cumulative counts. `one` has a single constant. `state` uses phase, H and material minus H. `move` adds the previous moved piece and capture bit. The comparison trees supply an adaptive allocation of tests. S predicts the stand-pat bit. I trains that question only when no winning S continuation exists. Y predicts the complete S outcome. F trains the latter only when H would find no satisfactory capture. The [fit record](models/fit.json) has all penalties and validation counts. Independent C and Python implementations agreed on all 56,492,960 predictions across sixteen models and three partitions. Each stored threshold and all small synthetic optima were checked separately.

Percent error on [measurement](measurement.jsonl.gz). The two middle columns ask whether **standing cutoff OR satisfactory continuation** gives the right answer. The last column treats the bit as a substitute for all the tactical work.

| Predictor | Static bit | With H continuations | With S continuations | Alone vs final answer |
|---|---:|---:|---:|---:|
| H | 30.22 | 20.95 | 16.96 | 33.93 |
| S static | 0 | 4.02 | 0 | 7.75 |
| Sone | 27.70 | 21.09 | 18.06 | 29.37 |
| Sstate | 24.22 | 17.83 | 14.63 | 26.77 |
| Istate | 26.22 | 17.38 | 13.48 | 30.66 |
| Fstate | 25.42 | 17.28 | 13.60 | 29.38 |
| Imove | 26.42 | 17.66 | 13.69 | 30.80 |
| Stree | **23.35** | 17.31 | 14.09 | 25.60 |
| Itree | 26.52 | 17.00 | **13.00** | 31.31 |
| Ytree | 25.07 | 19.14 | 16.86 | **24.09** |
| Ftree | 25.26 | **16.84** | 13.11 | 29.47 |

Within the tree family **each column has a different winner**. Optimizing the final tactical answer made Ytree good at replacing the entire calculation. As an additional option alongside H's real alternatives, it reduced error by only 1.81 points [1.13, 2.48] compared with 4.12 [3.43, 4.80] for Ftree. Training a predictor alongside a procedure changes what we should teach.

### Live check and implementation

The observer [replayed](dev-oracle-16384.jsonl.gz) the 512 development turns including a no-change version that ran both shadow searches and returned H. All submissions, depths, scores and counts matched. Actual S values on eligible calls scored +1.835 [0.913, 2.756] SF percentage points vs H; installing the one-bit projection scored +1.487 [0.551, 2.422]. Among **all** the [compiled fits](dev-bits-16384.jsonl.gz), Imove gained +1.226 [0.473, 1.979] and Ftree +0.297 [−0.467, 1.061] by the same grade. As the [negative control](../live/null-plan.md) found, a one-cp random change also gained +0.497. These grades are unreliable for choosing among small improvements.

The [68000 helper](compare.S) replaces the existing six-byte test and changes the local score only on a cutoff disagreement. It never changes the cached value. An initial attempt read the previous move from the search record; the C quiescence fallback does not always populate it, and two visit counts in the opening search disagreed. The final version uses the accumulator's last real move and detects null moves by side. All decisions, scores, depths, counts and visits matched the host on the 65-position pilot on JIT and interpreter. On the 299-search suite:

| Guest | Eligible calls | Changed submissions | Counts/s |
|---|---:|---:|---:|
| [Test only, keep H](tag-jit-suite.jsonl.gz) | 2,430,367 | 0 | 890.74 |
| [Fone](Fone-jit-suite.jsonl.gz) | 2,420,973 | 43 | 900.05 |
| [Fstate](Fstate-jit-suite.jsonl.gz) | 2,514,895 | 55 | 896.44 |
| [Imove](Imove-jit-suite.jsonl.gz) | 2,500,674 | 44 | 891.16 |

All three preserve the original 1 MiB TT and accelerators with 289,274 bytes free in the heap. The comparison cost itself is positive; changing the outcome of a pruning test can still improve throughput.

### Whole games

All ten [planned treatments](games-plan.md) at the same 16,384 counts as H. Each score is over 256 starts, both colors, clustered by 168 six-ply groups. Three games reached the cap, one each for Sstate, Istate and Ftree.

| Candidate | W/D/L | Score [approximate 95%] |
|---|---:|---:|
| [Sone](../live/matches/T-Sone.games.gz) | 162/185/165 | 49.71 [46.57, 52.84] |
| [Fone](../live/matches/T-Fone.games.gz) | 155/197/160 | 49.51 [45.82, 53.21] |
| [Sstate](../live/matches/T-Sstate.games.gz) | 159/189/164 | 49.51 [46.15, 52.87] |
| [Istate](../live/matches/T-Istate.games.gz) | 140/188/184 | 45.70 [42.07, 49.34] |
| [Ystate](../live/matches/T-Ystate.games.gz) | 127/179/206 | 42.29 [38.88, 45.69] |
| [Fstate](../live/matches/T-Fstate.games.gz) | 147/191/174 | 47.36 [44.11, 50.62] |
| [Imove](../live/matches/T-Imove.games.gz) | 167/182/163 | 50.39 [47.24, 53.55] |
| [Stree](../live/matches/T-Stree.games.gz) | 129/209/174 | 45.61 [42.38, 48.83] |
| [Itree](../live/matches/T-Itree.games.gz) | 136/185/191 | 44.63 [41.28, 47.98] |
| [Ftree](../live/matches/T-Ftree.games.gz) | 147/187/178 | 46.97 [43.83, 50.12] |

The best model at predicting the isolated tactical outcome alongside H's captures (Ftree) trailed the simpler Fone by 2.54 points on average, with a 95% interval for Ftree's own game score that still includes 50%. The difference of Ystate versus Sstate on common openings was −7.23 [−11.77, −2.68] points. Imove led Istate by 4.69 [−0.20, +9.57]. **No rule cleared even the fixed-count test convincingly.** This is especially important when deciding whether to pay for additional information on the basis of predicted local error alone.

### Would it help to have a choice?

The first [value table](value-plan.md) fitted 2,429,198 actual Q misses in the restricted population. On 309,165 measurement misses, applying Guard to every question reduced errors by 2.342 points when the rest of the tactical work stayed H. Buying it on just **11.91%** of requests according to phase, H, material and signed gap to beta captured 6,977 of the 7,240 net corrections. Buying according to absolute distance alone at a similar rate retained 0.926 points. [Stored counts](value.npz).

An important catch: the selector already knows enough to answer some of the questions itself. Let it choose the best constant answer in each bin, learning from the same samples. Then price the **additional** information supplied by Guard's reply, allowing the program to follow it, invert it, or omit the purchase. The [exact formula](information-plan.md) compares the signed mass of errors the two possible replies would repair. Its four available actions were checked by enumeration in every fitted bin. [Results](information.npz) on the same exposed measurement misses:

| Rule | Buy % | Errors removed per 100 vs H | Additional vs cheap answer [95%] |
|---|---:|---:|---:|
| Answer from table | 0 | 3.070 | — |
| Always follow Risk | 100 | 1.901 | −1.169 [−1.565, −0.773] |
| Risk, first 1/8 | 10.73 | 3.269 | +0.199 [+0.117, +0.281] |
| Risk, all useful bins | 57.42 | 3.339 | +0.268 [+0.134, +0.403] |
| Always follow Guard | 100 | 2.342 | −0.728 [−1.146, −0.311] |
| Guard, first 1/8 | 11.78 | 3.392 | +0.322 [+0.205, +0.439] |
| Guard, first 1/4 | 23.47 | 3.448 | +0.378 [+0.239, +0.517] |
| Guard, first 1/2 | 48.39 | 3.523 | +0.453 [+0.300, +0.605] |
| Guard, all useful bins | 67.88 | 3.522 | +0.452 [+0.296, +0.607] |

On validation the first eighth for Guard cost 13.21% and added 0.414 [0.290, 0.539] points versus the cheap answer. On measurement this same selection added 0.244 [0.150, 0.337] points compared to random thinning of the unrestricted useful calls to equal expense; Risk added 0.149 [0.082, 0.216]. There is new information worth selecting for this particular loss. Its advantage over the fitted fallback is substantially smaller than the original gain relative to H. The [priced game study](../choice/plan.md) takes up the broader question with both a strong offline evaluator and actual Mac candidates.

### Reproduction

Use the [live](../live/README.md) and [readout](../readout/README.md) prerequisites plus scikit-learn. `python -B research/threshold/learn_bits.py` and `python -B research/threshold/survey.py` recount results. With new destinations, use `collect_q.py --build --recreate fit valid measure`, `learn_bits.py --fit --measure`, `verify.py` and `survey.py --build --teachers --models --grade`. The Mac pilot command is `python -B research/threshold/mac.py tag Fone Fstate Imove --build --measure pilot --cores jit interp`; substitute `--measure suite --cores jit` for the full suite.
