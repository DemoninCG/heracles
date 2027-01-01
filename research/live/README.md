# Can we tell which scores matter during a search?

27 December 2026 · Stage 3, study 2 · Work log in UTC

The [first study](../continuations/README.md) found that a few carefully placed score changes could overturn a decision. It used information from a whole tree that the Plus would rarely have. Here I ask whether ordinary selective play reveals enough, early enough, to exploit that concentration.

**Scope.** The comparison player is Heracles 3.6. H denotes its static evaluation. S is the same offline Stockfish 19 evaluation used in the earlier review (zero optimism, score multiplied by 2/7 and truncated). A call to S is a way to measure an opportunity. Deploying S on the Plus is infeasible. No clocked gain is implied by these host tests.

## Progress

| Time | What happened |
|---|---|
| 03:23 | [Protocol](plan.md) recorded. Drew 1,600 fresh turns from tournament games with no engine screening. Checked legality and separation. |
| 03:27 | [Range equivalence, pruning rule and edit guarantee](geometry.md) tested on 15,000 four-leaf games/windows with 490,000 edits, and 3,000 random trees. |
| 03:30 | Replayed the old 684 proposals under three move orders and eight cutoff widths. All checks passed; arbitrary edits invalidated many truncated scores. |
| 03:36 | The instrumented control reproduced the release's 11,972 search traces and submissions. [Pilot](trace-plan.md): most dominant positions did not come back as the same kind of evaluation. |
| 03:39 | [Development](dev-plan.md): 512 turns, 929 distinct submitted children to grade. Compared replay with a causal continuation of the original search. |
| 03:45 | [Revisit audit](diagnosis-plan.md) completed. A single selected change was much more likely to switch moves than a random change. A much simpler incumbent/rival control chose almost the same first occurrence. |
| 03:47 | [First-request interventions](active-plan.md) and external grading underway. The confirmation partition remains sealed. |
| 03:57 | [Repair](repair-plan.md) and first-request results available. Replaying a whole search lost to spending its work on ordinary search. The strongest role-specific result was for scores first produced in quiescence. |
| 03:59 | Started [two-decision comparison](reply-plan.md), with a fresh response selected by Reckless after the first choice. |
| 04:03 | Started [cache writer/reader comparison](roles-plan.md). |
| 04:05 | Preparing [paired games](match-plan.md) from a different population of starts. |
| 04:14 | Completed all 16 combinations of writers and readers. Began measuring whether the old Mac can store custom judgments at the usual lookup cost. |
| 04:21 | Two-turn comparison complete. Decided to [cross the recorded memory states](state-plan.md) and change the intervening opponent. |
| 04:26 | [Custom readout](../readout/README.md) passed 299 guest searches and all per-search timings at identity. |
| 04:29 | Combined and timing-only policies each finished 512 games. Neither showed a clear gain. |
| 04:37 | Completed the state crossover with the second opponent. Three quarters of the subgroup reached exactly the same positions against either opponent. |
| 04:50 | Q → M scored 60.55% at 16k in host games. Investigated [a five-man failure](case65.md) with an exact tablebase and 256 private-state combinations. |
| 04:54 | [Screen B](cross-plan.md) started to separate the effect of changing search thresholds from the information supplied by the teacher. |
| 05:00 | [A new 68000 branch experiment](../revisit/plan.md) uses a signal already present in the original code. |
| 05:19 | Screen A complete: using S only on Q-written scores in Q scored 86.72%, versus 73.54% for doubling ordinary work. |
| 05:41 | [Threshold experiment](binary-plan.md) launched in games. Screen B separates board judgments from the extra value of having the move. |
| 05:46 | [Local test](questions.md): a one-centipawn difference in a pruning threshold hid a mate in one. The actual decision survived it unchanged. |

## Positions

[positions.py](positions.py) samples game histories from The Week in Chess [1586](https://theweekinchess.com/zips/twic1586g.zip), [1587](https://theweekinchess.com/zips/twic1587g.zip) and [1588](https://theweekinchess.com/zips/twic1588g.zip). The archives yielded 3,789 eligible distinct eight-ply families. The [pilot](pilot.jsonl.gz) has 64 turns in 39 six-ply clusters, [development](dev.jsonl.gz) 512 in 284, and confirmation 1,024 in 598. The sample contains main-line tournament positions with two or more legal choices from games of at least 26 plies. Opening families are capped and the sampling distribution does not represent all games. I verified every prefix, separated the clusters and checked the sampled boards against the earlier 600 and 1,200 release openings, including the specified symmetries. The players' own future trajectories can differ.

## Fixed game: how much of the prior result survives pruning?

Twice the radius equals the range of the scores on a path, including the endpoint. Ordinary alpha–beta can omit a tied or nearly optimal path. In the modified traversal, retain competing branches until `alpha − beta > D`, even if this temporarily reverses the usual window. On a fixed tree this recovers every path whose range is at most `D`. If all edits stay within a common interval of width `D` containing zero, the edited truncated tree gives the exact new root score. See the [proof and limitations](geometry.md).

I replayed the 10,438,371 static score occurrences of study 1. To isolate pruning, this observer has the whole tree for verification. The traversal itself sees a score only if it visits that stop. Here, order the first two plies by work from the H pilot and leave the remaining moves in generation order. Do **not** count this as the cost of acquiring the order. IDs in generation order break ties identically across conditions. These are percentages of combined occurrences across proposals.

| Pruning | Static scores read | True top four visited | Recovered by gap at entry | Recovered by range on return | Wrong proposal scores after four unrestricted edits |
|---|---:|---:|---:|---:|---:|
| Ordinary, cut on equality | 1.88% | 86.42% | 9.20% | 50.45% | 461/684 |
| D = 0 | 1.92% | 87.50% | 9.31% | 52.93% | 452/684 |
| D = 4 | 2.10% | 90.62% | 9.35% | 63.95% | 370/684 |
| D = 8 | 2.31% | 92.80% | 9.31% | 73.26% | 290/684 |
| D = 16 | 2.87% | 95.51% | 9.31% | 84.42% | 190/684 |
| D = 32 | 4.48% | 97.70% | 9.31% | 93.14% | 88/684 |
| D = 64 | 9.16% | 99.26% | 9.38% | 97.96% | 28/684 |

The first three recall columns concern the same 2,696 target occurrences, up to four per proposal. Most of the benefit of widening the search comes from identifying paths it already saw more accurately. With ordinary pruning only 46.43% of visited ranges were exact. The lower interval endpoint always equaled the observed range, as the ancestor argument predicts. With perfect ordering (an oracle) the entry rule already recovers 78.75%; with generation order only, 2.26%. The gap at first contact depends heavily on order.

**A second problem appears when we change a score.** Buy S on the four stops ranked highest by the partial returned range. Compare backing those edits up using only the visited tree with fully solving the game with those same edits. Even the move comparison was wrong on 87/271 primary pairs under ordinary pruning (ties are a separate outcome). At `D=16` this fell to 27/271. Replacing every missing option by an unknown interval let us certify 123 and 210 strict comparisons respectively, with zero wrong certificates. This indicates when re-examination is needed. It does not price that work. The guarantee for bounded edits passed at every tested width ≥0. Neither correctness claim applies directly to a live search whose evaluations affect the set of legal moves it investigates, the depth and the subsequent clock.

## Real searches: what is still there when we return?

Use actual 3.6 decision rules, 16,384 counts per turn at first. For each last completed in-window attempt, order real neural stand-pat requests in quiescence by the range along their history of calls. Deduplicate by board key including the halfmove clock. Exclude branches below null moves and singular-exclusion probes when selecting. See [exact definitions](trace-plan.md) and [implementation](live.c).

Among 327,730 eligible occurrences on the development set only 1,964 had a point-valued interval enclosure. The numerical returned range equaled the optimistic interval endpoint for 308,545. The other 19,185 are evidence against blindly extending the fixed-game result. These are intervals from the reported search contracts; actual selective bounds need not hold in a full minimax tree.

| What happened to the 31,889 selected keys? | From end of completed attempt to 32k | From count 16,384 to 32k |
|---|---:|---:|
| Stand-pat request again | 3,085 | 1,517 |
| Main evaluation but no stand-pat request | 8,113 | 4,043 |
| TT cutoff without either | 521 | 885 |
| Other exact visit | 4 | 5 |
| Same board, different halfmove clock only | 1,064 | 995 |
| No return | 19,102 | 24,444 |

`32k` means 32,768. Categories apply in order of precedence over a whole interval. The first column is a generous diagnostic: the last completed attempt is known only at the stop. Both use the unchanged search. The final column matches the no-change overlay exactly.

**Sensitivity.** At the exact occurrence selected first by range, a ±48 cp perturbation in at least one direction changed 47/512 submissions. The corresponding number was 21 for the window and zero for a random position. Substituting S instead of perturbing changed 24, 9 and 1 respectively. The simple two-line order picked the very same first occurrence as range in 490 of the 505 turns with any candidates. It too changed 24 moves with S.

Installing 8 selected keys and replaying the whole 16k from the beginning changed 63 moves; applying those keys only after 16k changed 2 relative to the 32k control. These are different comparisons and the replay pays for two passes. A changed move can be worse. At 65,536 counts on the pilot, the unchanged continuation revisited 237 of 3,934 top-64 keys as stand-pat evaluations. More thinking alone did not remove the timing problem in this sample.

## Reopening a fixed tree after the scores move

Retain the covered subtree, propagate intervals for omitted responses and return immediately if the proposal intervals are disjoint. Otherwise get an exact value for the first proposal and search the other with a two-centipawn window around that value. The [implementation](repair.inc) cross-checked every final ordering against full enumeration after the same edits.

| Width | Repair both scores: extra visits / new H readings | Repair just the decision: extra visits / new H readings | Peak simultaneous retained path records¹ |
|---:|---:|---:|---:|
| Ordinary | 16.91% / 9.90% | 6.89% / 4.09% | — |
| 0 | 16.39% / 9.63% | 5.89% / 3.35% | 9 |
| 4 | 13.16% / 7.31% | 4.94% / 2.81% | 25 |
| 8 | 10.75% / 6.03% | 3.54% / 2.02% | 45 |
| 16 | 6.54% / 3.71% | 1.74% / 0.93% | 74 |
| 32 | 2.18% / 1.27% | 0.42% / 0.20% | 149 |
| 64 | 0.41% / 0.26% | 0.07% / 0.04% | 311 |

Percentages are of the first traversal at **that width**. The score column uses all 684 proposals; decision costs use the 271 primary pairs. These estimates exclude pilot ordering, maintaining the summaries, remembering bounds and finding a continuation again. For example, raising the width from ordinary to 16 cut the cost of repair but raised the original 425,419 visits to 640,018. It did not cut their sum.

¹ A separate bottom-up procedure recovered the four smallest qualifying widths on the same traversals. At a node with value `v`, any qualifying interval includes `v`, so there are at most `D+1` possible lower endpoints. For each endpoint keep the four smallest upper endpoints. Extending by any common ancestor can only keep the retained intervals inside the discarded ones, so this preserves the four smallest **widths** (ties may resolve differently). When a better sibling arrives, extend earlier summaries to include the new best. At MAX the earlier provisional value lies between the child's and the final one; reverse at MIN. This permits processing in return order. The peak counts logical live entries, excluding temporary copies, path identities, search state and the separate repair cache. It bounds only the ranking problem.

## Do the changed moves improve?

[The grading design](dev-plan.md) uses Stockfish 19 at 200k per forced child and, separately, a panel of Patricia, Reckless and Viridithas at depth 14. A vote requires two judges to prefer the same move by at least 20 of their own cp. An unresolved comparison contributes zero. Results include **all 512** development turns. Approximate 95% intervals cluster within six-ply openings. Several comparisons use the same turns; these are exploratory screens. An estimated difference of one percentage point on the graded choices is not an estimate of one percentage point in games.

| Intervention versus control | Changed moves | Stockfish percentage points | Net panel choices per 100 |
|---|---:|---:|---:|
| H 32k vs H 16k | 92 | +0.901 [+0.204, +1.599] | +5.47 [+3.00, +7.94] |
| Full S 16k vs H 16k | 239 | +1.881 [+0.851, +2.911] | +10.74 [+6.73, +14.76] |
| Full S 16k vs H 32k | 220 | +0.979 [+0.072, +1.887] | +5.47 [+1.40, +9.54] |
| Eight-key range replay vs H 16k | 63 | +0.224 [−0.358, +0.806] | +1.56 [−0.66, +3.79] |
| Eight-key range replay vs H 32k | 110 | **−0.678 [−1.292, −0.063]** | **−4.49 [−7.36, −1.63]** |
| Eight-key range replay vs two lines | 29 | −0.295 [−0.675, +0.084] | −0.39 [−2.02, +1.24] |
| Eight-key range replay vs random | 68 | +0.221 [−0.278, +0.719] | +1.76 [−0.57, +4.09] |
| 64 keys carried forward vs H 32k | 10 | −0.048 [−0.175, +0.078] | +0.39 [−0.38, +1.16] |

The replay strategy fails its work comparison even with the teacher free. The original eight-key gain against H 16k drops to +0.017 when the five largest absolute effects are removed after inspection. The 64-key replay gained +0.650 [−0.015, +1.315] over H 16k, but only +0.094 [−0.296, +0.483] compared with replay on 64 random keys. They used 18.75 and 32.49 actual teacher readings on average: after the first changes, many later requests no longer occur.

## Spend on contact instead

At each new neural evaluation the player can spend the current block's one allowance on an S score. Keep that score in the ordinary evaluation cache, including for later users with a different role. The [six rules](active-plan.md) must decide before seeing S. The combined rule using previous siblings and the live window changed 145 submissions versus H, and averaged 61.98 purchases at a cap of 64. Against window alone it changed **only 10**, with three panel wins and three losses. Against the timing control it gained −0.155 [−0.860, +0.550] by Stockfish and +1.56 [−2.25, +5.38] net panel choices per 100. There is no clear advantage to maintaining the earlier sibling path here.

| First-write policy, 16k | Mean S purchases | Stockfish vs H (pp) | Net panel vs H, per 100 |
|---|---:|---:|---:|
| Timing control, cap 64 | 63.19 | +0.596 [−0.058, +1.250] | +1.95 [−0.86, +4.77] |
| Combined, cap 64 | 61.98 | +0.441 [−0.382, +1.263] | +2.93 [−0.69, +6.55] |
| Window only, cap 64, changes limited to ±24 cp | 62.08 | +0.815 [+0.093, +1.538] | +3.71 [+0.68, +6.75] |
| First written in main search | 2,597 | +1.242 [+0.342, +2.142] | +6.84 [+3.25, +10.42] |
| First written in quiescence | 3,772 | +2.095 [+1.066, +3.125] | +10.94 [+6.87, +15.01] |
| Every neural evaluation | 6,308 | +1.881 [+0.851, +2.911] | +10.74 [+6.73, +14.76] |

The limited correction result comes from several inspected settings. The direct combined-clipped versus combined-unlimited contrast is unresolved. **Quiescence writes** are a stronger lead. Relative to the full swap, that treatment changed 158 moves, split the panel 39/39 and scored +0.215 [−0.313, +0.743] by Stockfish. This does not establish equivalence. A score first written in quiescence can decide a different kind of question when read again.

## Credit a cache entry to its writer or its reader?

M denotes a positive-depth evaluation and Q a quiescence stand pat. If the next iteration reaches an old tactical leaf as a main node, the same board now asks a different question. The [factorial experiment](roles-plan.md) gives a separate switch to each writer/reader combination. A switch can change the search itself and the usefulness of every later switch. A single-switch comparison measures one policy; averaging its marginal effect in all 24 possible orders asks how much it contributes to the ensemble of policies. The Stockfish column sums to the full swap's **+1.881**; thresholded pair votes need not add.

| Writer → reader | Calls when used alone¹ | Alone vs H, SF pp | Alone vs H, panel wins/losses | Mean marginal SF pp | Mean marginal net votes per 100 |
|---|---:|---:|---:|---:|---:|
| M → M | 2,606 | +0.929 [+0.008, +1.850] | 66/34 | +0.489 [+0.109, +0.869] | +2.85 [+1.09, +4.61] |
| M → Q | 117 | +0.508 [−0.128, +1.144] | 22/17 | +0.153 [−0.034, +0.340] | −0.02 [−0.96, +0.93] |
| Q → M | 601 | +0.761 [−0.063, +1.585] | 65/33 | +0.154 [−0.181, +0.489] | +2.10 [+0.42, +3.78] |
| Q → Q | 3,825 | +1.939 [+0.924, +2.954] | 84/32 | +1.085 [+0.554, +1.615] | +6.12 [+3.69, +8.55] |

¹ Distinct entry lifetimes that actually needed the score. The observer can compute it early and withhold it, or remember its original inputs and defer the calculation. Both gave the same submissions and counts on a 32-turn cross-role check. The deferred host version saves the writer's whole board. Neither cost is charged to H in these opportunity estimates.

**A useful correction can look harmful when added last.** For Q → M the last-switch effect was −0.825 [−1.484, −0.166] SF pp; the panel split 40/41. The difference between its first- and last-switch effects was +1.586 [+0.395, +2.777]. Q → Q also lost +1.747 [+0.631, +2.864] of its apparent advantage when added last. Treating all four single-switch gains as available at once would double-count much of the benefit. Q reads versus M reads produced only +0.010 [−0.772, +0.792]. Changing the writer and changing the reader answer different questions.

**Where does a sparse treatment give points back?** A retrospective split illustrates the problem. On 239 turns where H and full S chose differently, the combined 64-slot policy gained +2.078 [+0.729, +3.427] SF pp over H, with 41 panel wins and 17 losses. On the other 273 turns it changed 41 choices despite agreement of the endpoints, losing −0.992 [−1.943, −0.042], panel 10/19. Limiting the window treatment to ±24 cp changed 34 on the latter set and lost −0.331 [−1.023, +0.362]. Neither agreement nor the subset definition is available cheaply during the search. In particular this is not evidence that a rule predicting agreement would avoid the losses.

## What survives the reply?

Give [Reckless depth 14](reply-plan.md) each first move with its history. Carry that policy's transposition table, raw evaluations and ordering/correction histories into its answer. Count terminal outcomes too. Stockfish grades the board **after the answer**, from the original mover's perspective. Patricia and Viridithas must now both favor the same line by at least 20 cp for a vote. Reckless chose the defense and has no vote. H = ordinary 16k, D = ordinary 32k, R = eight-key replay paying two 16k passes, B = combined 64-slot rule, S = full static teacher. C clears private state before playing H.

| Two own decisions | Comparator | Different lines / 512 | SF pp after answer | Panel wins/losses |
|---|---|---:|---:|---:|
| RH | HR | 182 | −0.029 [−0.938, +0.880] | 31/36 |
| RH | DH | 220 | +0.060 [−0.939, +1.060] | 31/49 |
| RH | HD | 183 | −0.519 [−1.418, +0.379] | 31/41 |
| HR | HD | 86 | −0.490 [−0.965, −0.016] | 8/14 |
| DH | HD | 198 | −0.580 [−1.612, +0.452] | 40/35 |
| BH | HB | 235 | +0.674 [−0.316, +1.663] | 50/46 |
| BB | HH | 250 | +0.283 [−0.708, +1.273] | 51/52 |
| SS | HH | 349 | +2.644 [+1.481, +3.807] | 103/45 |
| HH | HC | 155 | +0.472 [−0.160, +1.104] | 31/20 |
| DH | DC | 178 | −0.510 [−1.321, +0.302] | 32/29 |

**The timing puzzle.** On 420 turns where H and D chose the same first move (including three terminal lines), DH trailed HD by 1.166 [0.429, 1.904] points, with nine panel wins and 22 losses. After dropping the five largest absolute swings it still trailed by 1.060. Here the deeper first search had no room to improve the first move by definition, but could still improve the answer through stored work. Compared with HH, *retaining the deeper first search* at fixed answer budget scored −0.639 [−1.366, +0.088]. Giving the extra time to the answer instead scored +0.527 [+0.034, +1.020]. Clearing private state eliminated every HC/DC difference. On the other 92 turns DH gained 2.098 pp over HD. Conditioning on first-move agreement selects a special population, so neither split gives a practical early stopping rule. The [state test](state-plan.md) investigates the sign and whether a second opponent changes it.

### What if we could choose which memories to keep?

On the agreement set hold the public moves and the next 16,384 counts fixed. [Take each memory](state.py) from either the short or the long first calculation. Compute the average marginal contribution to the Stockfish grade of using the longer preparation in each of the six possible orders. The three numbers add to DH minus HH by construction.

| Defense | TT and age | Evaluation cache | Ordering and correction histories | Total |
|---|---:|---:|---:|---:|
| Reckless | −0.264 [−0.667, +0.139] | −0.012 [−0.044, +0.019] | −0.363 [−0.817, +0.092] | −0.639 [−1.366, +0.088] |
| Viridithas | −0.250 [−0.591, +0.092] | −0.014 [−0.049, +0.020] | −0.204 [−0.713, +0.306] | −0.468 [−1.145, +0.209] |

None isolates a clear culprit. On Reckless replies the evaluation cache alone changed seven moves. The TT alone changed 80 and histories alone changed 94; **all three together changed 103**, showing substantial overlap. [Turn 65](case65.md) illustrates an interaction: both the TT and a change of ordering or correction state were needed to lose a theoretically drawn ending.

With Viridithas defending, DH trailed HD by 0.961 [0.286, 1.636] points. This is a weak replication: **only 103 of 420 defenses changed**. On those 103 alone the gap was −1.054 [−2.405, +0.296] against Reckless and −0.218 [−0.870, +0.434] against Viridithas. The paired change in that gap was +0.836 [−0.320, +1.993]. There is no strong reason here to discard earlier work.

On all 512 turns a rule available at 16k spent the extra allowance immediately if either of the last two completed leaders differed from the submission or the last score change reached 30 cp. It spent early 158 times and caught 41 of the 92 actual move changes. Against always saving the allowance, its advantage was +0.338 [−0.422, +1.099] SF pp, net panel +1.56 [−0.53, +3.65] per 100. Against always spending early: +0.918 [+0.236, +1.600], net panel +0.59 [−1.99, +3.16]. The rules were proposed after observing the timing puzzle.

## Paired games

[Screen A](match-plan.md) uses 256 starts, both colors, from 168 six-ply clusters, against H at 16,384 counts. These matches retain private memory throughout each game. Each observer purchase is free in the accounting. Scores and approximate intervals are percentages of game points; estimates from the preceding sections have different units.

| Candidate | W/D/L | Score | Purchases per own turn |
|---|---:|---:|---:|
| [Combined 64](matches/A-both.games.gz) | 158/199/155 | 50.29 [46.81, 53.78] | 56.11 |
| [Timing 64](matches/A-timing.games.gz) | 173/171/168 | 50.49 [47.24, 53.73] | 58.20 |
| [Window 64, ±24 cp](matches/A-window.games.gz) | 182/186/144 | 53.71 [50.25, 57.18] | 55.88 |
| [M → Q](matches/A-r2.games.gz) | 168/181/163 | 50.49 [47.15, 53.83] | 166.05 |
| [Q → M](matches/A-r4.games.gz) | 212/196/104 | **60.55 [57.20, 63.89]** | 502.22 |
| [Q → Q](matches/A-r8.games.gz) | 404/80/28 | **86.72 [84.40, 89.04]** | 2,915.39 |
| [Q → both](matches/A-r12.games.gz) | 403/84/25 | **86.91 [84.56, 89.27]** | 2,826.27 |
| [H with twice the work](matches/A-double.games.gz) | 289/175/48 | 73.54 [70.94, 76.13] | 0 |

The combined rule spent 1,724,428 teacher calls. Its score advantage over timing alone, paired by common start, was −0.195 [−5.251, +4.860] percentage points. Their opening-pair scores differed on 195 of the 256 starts. There is a great deal of variation even with matched openings.

The limited window rule did better against H in this screen. It led combined by +3.418 [−1.396, +8.232] points and timing alone by +3.223 [−1.397, +7.842]. Both direct contrasts are uncertain. Fifty-six calls per turn still need a cheap useful substitute for the teacher. Multiple candidates are being screened.

**Why the delayed call merits attention.** Q → M beat the reverse route by 10.06 [5.46, 14.66] points and the limited window by 6.84 [1.72, 11.95]. It scored 63.67% with White and 57.42% with Black. Even the upgraded player retains H at every genuine stand pat. A better score used *inside* the main search can still affect direct returns from pruning, ordering and reduction decisions, the inherited quiet frontier shortcut, and the next history updates. We have yet to price a replacement for the offline teacher, or show which function accounts for the gain.

Doubling the ordinary budget beat Q → M by 12.99 [8.49, 17.49] percentage points. One of the double-work games, start 59 with double as White, reached the 400-ply draw limit. If Elo were locally linear in log work, the measured 74.4 Elo of Q → M against H and 177.5 Elo per doubling would indicate a work factor around 1.34. At 15,541 counts and 502 upgrades per turn that permits roughly ten extra counts per upgrade **if it reproduces the full benefit**. The slope, quality of a cheap approximation and time per count can all change. This is a planning estimate for the 16k screen only.

**Most of the larger opportunity is still in Q.** Q → Q beat double work by 13.18 [9.91, 16.46] points. It was 26.17 [22.11, 30.24] points ahead of Q → M. Using the S value from a Q write in both kinds of call added just 0.195 [−3.018, +3.409] to the Q → Q score. Even the mean number of calls fell when an additional reader could benefit. Different games and searches change the set of requests. The apparent gain of Q → M in isolation would be badly misleading if added to the gain from Q → Q. One Q → Q game hit the 400-ply cap.

### Does delayed evaluation require keeping the old board?

[Screen B](cross-plan.md) waits until a quiescence-written cache entry is used by main search. In `current` the first such reader pays once using the board **then present**, including its current halfmove clock. Q readers still see H. `promote` makes that new score permanent for Q readers on the same entry as well. This needs only a marker and the ordinary value field. A zero change reproduced H on all 512 development submissions. Using the current input instead of the original writer's changed only four submissions' moves, 29 records including score/depth/counts.

| Candidate | W/D/L | Score vs H at 16k | S calls per turn |
|---|---:|---:|---:|
| [Current board](matches/B-current.games.gz) | 216/185/111 | 60.25 [56.63, 63.88] | 501.34 |
| [Permanent upgrade](matches/B-promote.games.gz) | 217/188/107 | 60.74 [57.82, 63.67] | 504.87 |
| [Bias only](matches/B-bias.games.gz) | 150/189/173 | 47.75 [44.61, 50.89] | 0 |
| [Bias and gain](matches/B-cal.games.gz) | 156/178/178 | 47.85 [44.56, 51.15] | 0 |
| [Part reversing with side](matches/B-odd.games.gz) | 236/160/116 | 61.72 [58.25, 65.19] | 982.26 |
| [Part unchanged with side](matches/B-even.games.gz) | 176/196/140 | 53.52 [50.51, 56.52] | 1,034.23 |
| [Change limited to ±64](matches/B-cap64.games.gz) | 190/181/141 | 54.79 [51.35, 58.22] | 500.14 |

On common openings `current` trailed the original writer-board comparison by 0.293 [−4.276, +4.862] points. Promotion added 0.488 [−4.068, +5.045]. These intervals do not establish equivalence. The two calibration controls trailed `current` by 12.50 [7.56, 17.44] and 12.40 [7.79, 17.02] respectively. Matching the broad average score change on these requests missed something consequential. One calibration game hit the cap.

If `d = S−H` and `d′` is the correction on reversing the player to move, the odd part is `(d−d′)/2` and the even part `(d+d′)/2`. Scores are from the respective players' perspectives; the counterfactual clears en passant. The odd part adjusts which side has the better **board**. The even part adjusts the value of the **move**, including the chance to take something immediately. Neither is a pure chess concept. The decomposition is algebraic.

The odd treatment beat even by **8.20 [3.45, 12.96]** points. It also led in development, 66 panel choices to 36, and +1.009 [+0.135, +1.883] Stockfish pp. Its 1.46 [−3.57, +6.50] game-point advantage over the much cheaper `current` is uncertain. A warning about the move proxy: the +32 control *led* `current` by 0.021 [−0.838, +0.881] on the SF mean. The panel preferred `current` 61/39. In games it led by 12.5 points.

## How much does the caller need to know?

On a scout with integer `beta = alpha+1`, move H only as far as necessary to reproduce S's answer to `score ≥ beta`. Use that transformation at every genuine Q read of a Q-written value, including cached reads, with the actual window at each read. A single teacher calculation can answer several such questions. [The seven-class argument and counterexamples](questions.md) separate the immediate test from tactical selection. These are full live **development grades**, at 16,384 counts, on the same 512 turns.

| Narrow windows / open windows | Paid S calls | Changed vs H | SF pp vs H | Panel wins/losses |
|---|---:|---:|---:|---:|
| S / S | 3,825 | 199 | +1.939 [+0.924, +2.954] | 84/32 |
| Nearest score with same bit / S | 3,708 | 188 | +1.623 [+0.831, +2.416] | 72/22 |
| Same bit / H | 3,735 | 182 | +1.394 [+0.506, +2.282] | 63/34 |
| Undo H cutoffs only / H | 1,937 | 167 | +1.187 [+0.404, +1.970] | 62/41 |
| Grant new cutoffs only / H | 2,015 | 179 | +0.894 [−0.017, +1.806] | 56/37 |
| H / S | 258 | 167 | +0.603 [−0.197, +1.404] | 61/39 |
| S change limited to ±64 / same | 3,952 | 195 | +1.016 [+0.156, +1.876] | 66/28 |
| S only on bit agreement / H | 4,040 | 156 | +0.394 [−0.405, +1.194] | 46/39 |

The bit version with S on open windows differed from full Q → Q on **154 submissions**, even though isolated tactical questions almost always gave identical answers. The panel comparison split 39/39. Taking the nearest bit-preserving answer in narrow windows and keeping H in open ones beat changing only the margin on agreement by 1.000 [+0.102, +1.897] SF pp and 61/41 panel choices. Undoing old cutoffs and granting new ones were inconclusive head-to-head. Even the bit treatment still pays for thousands of S calculations; this tests what a cheaper program might try to learn.

**Whole games.** All 512 games per treatment, same screen and H at 16,384. The separate `qfull` implementation reproduced the first reversed `r8` pair, including every purchase. A partial override can ask the same board at several different thresholds; the teacher is paid once when an eligible read first needs it. Results include four 400-ply cap draws across the seven new arms.

| Policy | W/D/L | Game score against H | S purchases per turn |
|---|---:|---:|---:|
| [Full Q → Q](matches/A-r8.games.gz) | 404/80/28 | 86.72 [84.40, 89.04] | 2,915 |
| [Bit on scouts, S on open](matches/Q-qbits.games.gz) | 389/85/38 | **84.28 [81.88, 86.68]** | 2,846 |
| [Bit on scouts only](matches/Q-qthin.games.gz) | 342/116/54 | **78.13 [75.02, 81.23]** | 2,984 |
| [Veto old cutoffs](matches/Q-qveto.games.gz) | 236/173/103 | 62.99 [59.78, 66.20] | 1,528 |
| [Grant new cutoffs](matches/Q-qgrant.games.gz) | 278/163/71 | 70.21 [67.21, 73.22] | 1,617 |
| [Open only](matches/Q-qopen.games.gz) | 193/174/145 | 54.69 [51.34, 58.04] | 155 |
| [Change limited to ±64](matches/Q-qsmall.games.gz) | 374/104/34 | 83.20 [80.77, 85.63] | 3,002 |
| [Margin on agreements only](matches/Q-qmargin.games.gz) | 226/172/114 | 60.94 [57.62, 64.25] | 3,036 |

The scout bit plus open-window score trailed full Q → Q by 2.44 [−0.62, 5.50] points; the bit alone trailed by 8.59 [5.00, 12.19]. The latter still led ordinary **double** work by 4.59 [0.63, 8.55] points while averaging only 7.46 completed plies per own turn. Answering the threshold mattered much more than supplying numeric margins only when H already agreed: +17.19 [12.81, 21.57] points. Granting new cutoffs led vetoing old ones by +7.23 [2.72, 11.73]. The limited change earned 3.52 [0.44, 6.59] fewer points than full Q → Q. This isolates a valuable *kind* of information, but still gives no affordable method to obtain it.

## A warning about the 512-turn grade

All sixteen [small threshold fits](../threshold/fit-plan.md) had a positive average Stockfish difference vs H on development. The largest contributions often came from the same few positions. I tested [perturbations carrying no new chess information](null-plan.md) before interpreting them as evidence. These use four seeds and both signs, averaged within turn. Perturbations of the score depend on the position key. Work changes are symmetric about the nominal 16,384. [Records](dev-blind-16384.jsonl.gz) · [Judgments](dev-blind-16384-grades.jsonl.gz)

| Control vs H | Mean number changed / 512 | SF pp | Net panel choices per 100 |
|---|---:|---:|---:|
| ±1 cp | 130.5 | +0.497 [−0.088, +1.081] | +2.37 [+0.11, +4.62] |
| ±8 cp | 152.9 | +0.438 [−0.168, +1.044] | +2.32 [−0.20, +4.84] |
| ±24 cp | 164.9 | +0.408 [−0.193, +1.010] | +1.95 [−0.67, +4.58] |
| ±64 counts | 0 | 0 | 0 |
| ±1,024 counts | 11.0 | +0.149 [−0.043, +0.341] | +1.07 [+0.35, +1.80] |
| ±2,048 counts | 20.5 | +0.140 [−0.092, +0.372] | +0.88 [+0.01, +1.75] |
| ±4,096 counts | 37.0 | +0.145 [−0.215, +0.506] | +0.59 [−0.71, +1.89] |

Opposite changes have zero average on a given board. Both can disrupt the same unstable search. Turn 84 alone contributed +63.35 points to the sum for **each** of the three noise levels. The direction of the small positive estimates against this particular fixed H deserves caution. The full teacher still led the ±1 control by 1.384 [0.558, 2.211] SF points and 7.89 [4.22, 11.55] panel choices per 100. Q → Q led by 1.443 [0.616, 2.270] and 7.37 [3.89, 10.86]. The direct learned Raw readout led by just 0.414 [−0.149, 0.977] and 1.39 [−1.48, 4.27]. These are diagnostics; adding arbitrary noise is not a substitute player for a strength test.

## Why can one centipawn do so much?

On [fixed branches](../verdicts/fixed-noise.jsonl.gz), I checked 197,760 backed scores across 2,472 actual positions, two tactical filters, five horizons and eight disturbances. Every change was ≤1 cp. At four plies with SEE, only 63 of 10,640 paired rankings changed including ties, with **20** strict reversals. Every changed ranking had an original margin ≤2. This is exactly what the fixed-game bound permits.

On the [4,096 live repeats](dev-fragile-16384.jsonl.gz), **25.49% [22.78, 28.20]** of moves changed. The completed depth changed on 48.68%. In 81.15% the submitted score moved by more than one; the median absolute change was nine. Even at the last depth completed by both runs, 75.66% of values moved by more than one, and 22.88% of leaders differed. In 4,064 repeats the sequence of calls diverged, at a median of just **309 of 16,384** counts. In every such comparison at least one earlier window had changed. Average over all eight repeats on a turn before computing uncertainty.

On turn 84 the unmodified player preferred **…dxe4** for four iterations. It changed to …Qb8 at 7,899 counts, then …Qa5 at 11,140. All eight perturbations submitted …dxe4, including one which had …Qe8 after six full iterations. Stockfish graded …Qa5 at 36.05% and …dxe4 at 99.4%. On turn 373 the original …Rxf1+ scored zero against 98% for …Rg3, chosen on six of eight disturbances. The independent engines all agreed on both preferences. The opposite occurred on turn 156: H's Nf3 earned 44.25%, and six of eight disturbances chose axb5, graded at zero.

**Does running the search twice solve the problem?** Pair each disturbance with its opposite, charging two full allowances. Selecting the candidate with the higher own score gained +0.161 [−0.054, +0.377] SF pp over random selection; choosing by completed depth gained +0.109 [−0.022, +0.240]. Against spending both allowances on ordinary search, their means were −0.243 and −0.296. Even a plurality over all eight runs trailed double work by 0.176 [−0.326, +0.679]. In hindsight choosing the better observed SF result in each two-way comparison led ordinary double by 0.480 [0.026, 0.933], with an inconclusive +1.46 [−0.87, +3.80] independent net votes per 100. Most of that selection ability remains unavailable. See [plan](fragility-plan.md) and [analysis](fragile.py).
