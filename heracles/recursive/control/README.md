# Review response and follow-up experiments · X01

2026-12-18 · [Independent review](../../../docs/RECURSIVE_REVIEW.md) ·
[original idea](../ORIGIN.md) · [first pilot](../README.md).
R01–03 and the reviewer's files are immutable inputs here.

**Decision: keep X01.** The highest-scoring challenger on reused
openings scored **−1.7 relative Elo [−8.4,+4.9]** on 6,656 new host
games at 1,536 counts. It did not qualify for a timed Mac test.
At the 16,384-count training budget the best local fit affected
play much earlier but scored **−2.7 [−19.1,+13.6]** in its separate
1,024-game screen. Neither comparison establishes harm.
The strongest result for the recursive idea is separate: a third
table built on an existing two-bit instruction improved the local
search objective. The new rule has an exact [seven-byte data
representation](#r09--a-number-emerges-from-the-tables). Its value
in games is unknown.

* [Review and changed priorities](#what-changes-after-the-review) ·
  [testing the claims](#r04--tests-of-the-review)
* [Programs](#r05--learn-a-decision-inside-search) ·
  [short screen](#r05--results-on-reused-starts) ·
  [fresh test](#r05--fresh-games) ·
  [training budget](#r06--exposure-at-training-depth)
* [Reuse](#r07--promote-the-learned-intermediate-code) ·
  [joint training](#r08--let-both-uses-shape-the-symbol) ·
  [next experiment](#what-to-try-next) ·
  [reproduction](#reproducing-this-round)

**Running on the laptop:** [use the temperature guard](#laptop-guard)
for intensive work, including analysis and verification.

## What changes after the review?

* **Yes to changing the learning objective.** A backtrace identifies a
  sensitive computation. It doesn't tell us that computation is wrong,
  that a board feature predicts the direction, or that deploying a rule
  everywhere will help. Stop the proposed sweep of 64 cells × 7 outputs
  against the shallow judge. Put search control first. Keep a separate
  route to learning the representation: score *both* rival lines and
  sample interior positions, using cheaper teachers to propose programs
  and complete games to test them. The other X01 effort is testing
  ordinary training and numeric SPSA.
* **Yes to matched controls and different depths.** Keep the complete
  warm replay, both caches, move-stack context, interrupted iterations,
  equal budget, uniform offsets and more/less search. Extra work is
  a valuable positive control, not a null perturbation or a requirement
  that every cheap idea beat a free 8% speedup. More counts can change
  the evidence available to the player.
* **Disagree that the sign hardly matters, that utility is mostly
  deeper-search agreement, or that a uniform offset nearly cancels.**
  The review found real conditional means; they do not explain most
  individual outcomes. The direct tests below distinguish these claims.
  A teacher can know the sign without our being able to *learn* it.
* **Yes to power planning.** An elimination in a development funnel is
  not proof of harm. R02's −14.3 [−32.2,+3.6] makes a large gain unlikely
  at 60+1; its sign is not settled. Try the two inexpensive historical
  search leads first. `static_eval` on the X01 lazy AB path already sets
  the stack value to `SCORE_NONE` and `improving` to false (`search.c`
  564–582). There is no contaminated previous score on that path to
  “fix”; whether unknown should mean false is another question.
* **Qualify the protocol.** Exact at fixed work implies zero difference
  at that work. At a deadline different depths, partial iterations, cache
  state and later budgets can hurt. A net benefit is plausible, not a
  theorem. Benchmark exact kernels for cost and test material packages
  in games. A valid paired sequential test can control repeated looks
  **within** one comparison, not selection across many variants (20
  independent 5% null tests give a 64% chance of ≥1 false positive).
  Reusing public starts for development is useful. Adaptive overfitting
  is possible even if the player never trains online; repeating the
  identical deterministic pair doesn't add evidence. Freeze a single
  choice, test it on fresh families, and keep release decks sealed.
  SPSA is one strategy for tuning via games; discrete selection, search
  over structures and paired racing are different strategies.

**Other recommendations.** R02's prompted wirings did not beat the
seeded triplet on the held-out whole-search diagnostic. Four related
requests, one random draw and extensive sharing of choices do not
estimate a chance distribution. Remove example wirings from the prompt
and test implemented candidates. For later historical retests I'd put
cold-neutral continuation history and correction history trained only
on trustworthy static values ahead of another broad bundle. Test the
time-trend term by itself under an actual clock; at fixed counts the
soft limit is disabled. Singular extensions need frequent depth ≥8,
so measure opportunity before buying games. Leave data scaling with
the tuning effort. Use cheap draw/ProbCut variants as independent
controls if the protocol can resolve their expected size. The older
point estimates don't justify a separate long match for every lead.

### The arithmetic

For the review's empirical 95% half-width `570/√games`, resolving a
10-Elo difference at two-sided 5%, 80% power costs approximately
`(570 × (1.96+.842)/(1.96 × 10))² ≈ 6,640` games. This assumes the old
pair variance, independent openings and a normal approximation near
50%. Re-estimate uncertainty for each actual pairing; 40/2, host and
60+1 can behave differently. The review's ~30,000 decisions at SD 3.4 pp
gives **one standard error** of .02 pp. A 95% half-width of .02 pp
requires about 111,000 independent decisions. Measured tune SD was
3.54 pp for one-site −4 (120k) and 5.17 pp for deployed −4 (257k).
Those are scales, not measured requirements for each cell. Pairing,
clustering, activation rate and shared replays matter. This argues for
cheap local supervision and relatively few full-player comparisons.

## R04 · tests of the review

[Plan](R04.md) · [price completion](grade.py) · [analysis](diagnose.py)
· [results](evidence/proxy-stats.json). Re-executing the review's
`analyze.py` from its archived jitter forks reproduces `analysis.txt`.
The reported means among *priced* switches are descriptive of a selected
subset. We filled all missing d10 prices on tune and first timed choices:
[846 new cleared searches](evidence/extra.json.gz), no bound tags.
Changes in expected score below are **percentage points per decision**,
including unchanged moves. Intervals are two-sided 95% t approximations
on opening-cluster sums of centered contributions. Exploratory, no
multiplicity adjustment. The judge is a proxy throughout.

| All 6,616 tune decisions vs X01 at 1,536 | Changed | To / away from 16k | Stockfish d10 pp [95%] |
|---|---:|---:|---:|
| 1,408 | 215 | 50 / 90 | −.093 [−.179,−.006] |
| 1,472 | 99 | 28 / 37 | −.081 [−.158,−.004] |
| 1,600 | 105 | 44 / 22 | −.013 [−.080,+.053] |
| 1,664 | 214 | 87 / 43 | +.013 [−.089,+.114] |
| −4 everywhere eligible | 594 | 179 / 171 | +.034 [−.088,+.156] |
| R02 raw everywhere eligible | 1,247 | 316 / 447 | −.011 [−.194,+.173] |

Extra counts did tend to move toward deeper X01. The raw program did
not demonstrably beat either positive control. Restricting to 4,127
tagged decisions: one-site −4 changed 228, +.086 [−.028,+.200]; the
1,664-count arm changed 113, −.021 [−.146,+.105]. Only 80 of those
113 switches had originally been graded.

**Do the grades rank known players?** Compare the first White decision
in both legs of the historical timed matches, then Black only after
identical White moves. Prices from the same history, grouped by pair.
X01 vs stock: 75 changes on 2,005, +.094 [−.014,+.203] pp, whereas
the actual match was +46.4 [+33.5,+59.4] Elo. R02 vs X01: 280 changes
on 864, +.184 [−.257,+.626] pp despite −14.3 [−32.2,+3.6] in games.
The point estimates rank the *contrasts* backwards. Different samples,
opening moves only, no detection of later effects, one uncertain game
sign. This fails to validate a promotion metric; it does not estimate
a correlation across engines.

**How much does deeper agreement explain?** Fit the three means on
changed fit edits (+6.44 toward, −5.41 away, −.00 third). Predict the
2,650 changed tune edits with those means. Versus a constant tune mean,
`1 − SSE/SST = .0449`. Repeated outcomes count repeatedly here to
reproduce the review's estimand. Useful stratification, weak individual
prediction. In particular, having a different, plausible deeper move
is an opportunity filter, not evidence about the sign of a board error.

**Does the direction matter?** In the review's subset with either
nonzero utility change under ±48, correlation was +.197 fit / +.207
tune. For different submitted moves under the two signs it was +.026
(3,672) / +.009 (732). Identical switched moves give identical grades
by construction. Even distinct moves share the same subtracted baseline.
Neither calculation identifies the value of *choosing* a sign.

Instead choose by the sign of d8 Stockfish on the producer FEN minus
its actual evaluation, without looking at either root move. At a fixed
magnitude compare going in that direction versus the other, using
the archived R01 replays. One contrast per traceable root including
all zeros and 97 tied leaf grades. On 21,220 fit decisions, the d10
root utility contrast was +.058 [−.016,+.133] pp for ±4, +.184
[+.084,+.283] for ±16 and **+.414 [+.293,+.534]** for ±48. The same
engine helped both choose and score; test with a different teacher.

[Cross-engine follow-up](direction.py) · [leaf scores](evidence/direction.json.gz)
· [contrasts](evidence/direction-stats.json). After the fit result, lock
±48 and choose the direction using Patricia d9 on **12,437 distinct
leaf FENs** from the other two public splits. Read only the last UCI
score message. Retain d10 Stockfish as root grader. Toward minus away
was +.256 pp on tune, +.152 on check; combined across 12,723 decisions
in 384 opening families **+.186 [+.027,+.345] pp**. Toward versus
unmodified was +.163 [+.037,+.288] pp, away −.023 [−.152,+.106].
Toward won +.92 pp of deeper X01 agreement over away. But always taking
the 48 cp step in the direction of zero gave +.096 pp. Patricia's edge
over this scale control was +.067 [−.037,+.171]. The evidence supports
sign information, not necessarily subtle chess knowledge beyond scale.
Neither is a deployable rule: the touched producer was identified **after**
search. The splits had already been studied in R02. These are follow-up
diagnostics, not blind outcomes.

**What can a cheap predictor learn?** Post hoc [sign fits](calibration.py)
and [results](evidence/calibration.json) expose a trap in the labels.
The median X01 score magnitude in the 100–199 cp band was 138 on fit,
137 on check. Measured in the same direction as X01, median *teacher*
scores were 210 (Stockfish d8 fit) and 96 (Patricia d9 check). These
are different boards and engines. A scalar ridge model fitted to the
raw sign on fit agreed with Patricia just 32.2% on check, versus 70.5%
for always taking a step toward zero (ties count half). Neither this,
the 96 FE outputs, squared outputs nor a three-input majority table
established useful local directional utility on check.

[Remove coarse score bias](center.py) · [results](evidence/center.json).
Subtract median teacher residual in signed 16 cp bins (saturate at
256 cp) estimated using the *other* half of each split by opening
parity. A ridge fit of the centered fit sign on scalar terms plus
squared FE outputs now agreed with the centered check sign 54.3% and
gave a +.149 [−.044,+.342] pp contrast. Tune was +.037
[−.219,+.292]. No demonstrated strength gain. Fit the teacher's scale
before calling a disagreement a feature conflict; prefer comparisons
among siblings from the same search and teacher.

### Does the mechanism survive more search?

[Probe](depth.h) · [driver](depth.py) · [matched forks](evidence/depth.json.gz)
· [counts and paired intervals](evidence/depth-stats.json). One seeded
decision in each of 1,280 fit legs. All 35,581 historical responses
reproduced; 1,536 baselines, producer identities, interventions and
controls agree with R01. Restore the identical warm state at each budget;
find a **new producer** for that search. The first three switch columns
are “either sign” on matched turns. Last three are on all 1,280.

| Counts | Median depth | Matched | ±48 target | ±48 other | ±4 target | −8⅓% counts | +8⅓% counts | Flat −4 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,536 | 4 | 801 | 212 | 8 | 67 | 41 | 45 | 112 |
| 24,576 | 9 | 989 | 144 | 7 | 93 | 38 | 49 | 335 |
| 98,304 | 12 | 954 | 118 | 4 | 91 | 23 | 30 | 302 |

At 98,304 the ±48 targeted excess over control remains +11.95 pp
[+9.85,+14.05]. Within the same 653 decisions matched at **all three**
budgets the target rate fell 13.17 pp [9.18,17.16] from short to long;
the ±4 rate changed +1.84 pp [−1.08,+4.75]. A constant offset to
**side-to-move** evaluation is not a common translation at the root:
even- and odd-ply evidence has opposite sign, so the relative difference
can be 8 cp. Lazy bounds, fixed margins, warm entries and search
feedback can also matter. Flat −4 changed 302/1,280 at the high budget,
versus 30 for extra counts. This measures sensitivity, not usefulness
or the isolated contribution of parity. The starting histories were
from 60+1, not a long time control.

## R05 · learn a decision inside search

[Design](R05.md) · [sampling](study.py) · [hook](tail.h) ·
[fitter](learn.py) · [AI proposals](proposals.py) · [compiler](emit.py)
· [game rules](play.md) · [driver](play.py).

When a move raises alpha without cutting off, the engine has a credible
incumbent. What is the marginal value of searching the **remaining**
siblings at full depth? Reduce the local depth by one or leave it
alone. Only at the first qualifying raise of a non-root node, depth
3–11, outside mate scores. In a null window a raise cuts, so this acts
only in wide windows. It can affect later reductions and the depth
published to the TT. It doesn't add a separate penalty to the winner.

Training examples come from warm 16,384-count X01. Record first eligible
raises; among completed calls per decision keep the minimum deterministic
rank of position hash, event number and count. Restore the **whole**
decision, replay up to that event, check the complete feature record,
and let the modified node finish even if it takes more work. Stop just
after its return. Also require exact zero-intervention controls for
hashes ending in hex 0. The label consists of original and reduced
best move, returned score and remaining work in that node. This sampling
misses unfinished calls. A later switch may be better than the full
search; the training labels measure fidelity to local X01 at a cost.
They do not assume that more depth always plays better.

**Program synthesis.** Both hand and learned alternatives are installed
for whole games. For learning only, compare reducing versus keeping a
tail with unreduced work `w`, reduced work `z`, and both scores capped
at beta:

```
advantage = (w-z)/(w+z+32) - .75*[move differs] - min(1, abs(score difference)/48)
```

This is an exploratory tradeoff, bounded and normalized so a very
large call cannot buy the confidence of an entire cell. Each **raw joint
address** must have at least 24 examples to reduce, and pays another 1.5
units if enabled. Unseen cells keep X01. These are proposal heuristics,
not an exchange rate between counts and game points.

A new exact solution for a small recursive block: there are only 16
Boolean functions of a four-valued signal. For `out[inner[a,b],c]`, each
latent symbol encodes one such response to `c`. Reserve code zero for
“never reduce”; enumerate the 455 ways to admit three other answers.
For each dictionary each of the 16 `(a,b)` addresses can now independently
choose the symbol with the greatest total advantage over its four contexts.
Unused symbols are fine. This finds the **global optimum for the fixed
wiring, dictionary constraint and additive sample objective**, unlike
alternating table updates. It is not exact over interacting uses in
search. The implementation folds the ×4 stride into the inner bytes.
Two 16-byte tables suffice. Compare 14 single inputs, 91 pairs and
1,092 triples (unordered inner pair, ordered final signal). Use four
opening folds for the parameter refits. Each winner is itself selected
over the folds; report separately on tune. No reuse of tune for refitting.

**History controls.** Both from `85648ad01634cd767a55ee9474abb7ccfd3a91a2`.
`alpha` (`EXP_ALPHARED1`) reduces after **each** non-cutting alpha
raise at depths 4–11, not just the first. `retry` (`EXP_LMRDS`) changes
the *re-search* after a reduced scout beats alpha: a ply deeper above
`best+40`, shallower below `best+5`, skip a redundant retry. Independent
ports onto X01's `via_gate` interface. Neither edits the numeric tuning
tree. A 39-position host smoke comparison against release probes passed
for X01 and each port. The first temporary harness imported a different
`price.read` through the historical match path; it failed before collecting
positions. Import the learner before historical match dependencies when
using one interpreter; production entry points run as separate commands.

### What did the controller learn?

[Fit continuations](evidence/fit-tail.json.gz) · [tune](evidence/tune-tail.json.gz)
· [all wirings](evidence/enumeration.json.gz) · [programs](evidence/gates.json)
· [profile](evidence/profiles.json) · [build](evidence/build.json).

39,637 root forks matched their R01 deeper results. Across 1,397,688
eligible nodes, 1,373,549 completed. Sampled 32,832 fit and 6,567 tune
continuations with 2,522 additional exact zero controls. 37 reduced
continuations ran beyond the original budget. The C gates agreed with
independent array computation in all 39,399 contexts for every program.

| Rule | Inputs | Fold payoff | Tune payoff | Reductions | Tail work saved | Different returns | ≥24 cp |
|---|---|---:|---:|---:|---:|---:|---:|
| Always | constant | — | −.0759 | 6,567 | 50.24% | 1,962 | 575 |
| d≥4 once | depth | — | +.0384 | 3,955 | 41.82% | 866 | 251 |
| Single | depth | +.0441 | +.0484 | 1,225 | 23.21% | 179 | 55 |
| Pair | depth, raise | +.0575 | +.0539 | 3,003 | 32.08% | 530 | 157 |
| Synth | (raise, room), depth | +.0617 | +.0578 | 2,852 | 30.48% | 490 | 118 |
| Sol (S) | (depth, order), state | +.0483 | +.0496 | 2,934 | 34.96% | 547 | 177 |
| Astra (L) | (source, surprise), depth | +.0525 | +.0477 | 3,142 | 35.02% | 627 | 184 |

All but Fold on tune; payoffs before sparse-cell charges. Saved work
is a fraction of 1,484,598 *remaining counts inside sampled calls*,
not a whole-search speedup. “Different” means move or score. The d≥4
row here is a **one-raise** control, not the historical game program.
Don't equate a move lost versus X01 with a lost game.

All five learned rules decline to cut depth 3. Of 2,612 such tune nodes,
a cut would introduce a new winner 541 times and suppress a later winner
56 times. At depth 4 the asymmetry **reverses**: 27 introduced, 244
suppressed. At depth 5 it's 110 vs 43. This odd/even pattern is worth
isolating from move order, window and pruning. The learned single gate
reduces at depths 6–11. The pair adds depths 4–5 when the score beat
the original lower bound by ≥24 cp. [Synth](evidence/synth.patch)
compresses the two distances to the window edges into one of four
instructions: leave alone; cut only at 4–5; cut only at 6+; cut at 4+.
It scores above the pair on the local tune objective by .00393
[.00077,.00709] per sample. Game results decide if that's useful.

**People and models.** [Proposals](evidence/writers/) ·
[routing](evidence/routes/) · [order check](evidence/rotated/).
Neither OpenAI request included a sample wiring. Sol asked about early
raises and check; Astra about a cached move whose score confirms or
surprises the evaluation. Both are in the exhaustive grammar and went
through the same fitter. No duplicate action columns on fit+tune.
Jev picked single then synth; Gemini Decision 2 and Astra picked synth
twice, as did the highest fold payoff. Reversing five choices **left
synth in the middle at the same ID**. In a recorded post hoc rotation
putting it first, Jev and Gemini chose single; Astra chose synth. These
are dependent observations on one menu. 11 successful calls, 28,443
serialized input bytes, 42.405 summed seconds, $0.0002841 reported
(only where billing data was available). No voting in the game test.

### What does one more table buy in a game tree?

[Replay both positions](examples.pgn) · [example selection](examples.py)
· [paths and principal variations](evidence/examples.json)
· [replay to the root](consequence.py) · [results](evidence/consequence.json).
The pair and synth gates disagree on 375 tune calls. Look where the
pair reduces, synth keeps full depth and the call is at depth 4–5.
Take the largest beta-capped score difference in each of two groups
(13 eligible examples apiece). These are deliberately extreme cases.

* **A defense suppressed by the reduction** (758/1/50). After
  `31.fxe3 Rc3`, `32.Bf3` has raised alpha by 25 cp. There are still
  190 cp to beta. Searching the rest at full depth finds `32.Bb3!`
  in 257 counts; the reduced search sticks with `Bf3` in 27. After
  `Bb3 Rxb3 33.axb3 d3 34.Qc3` White has traded the bishop for
  Black's active rook. Stockfish d19 prefers `Bb3` by 447 cp and
  Patricia d12 by 82. The local preference seems real. But cutting
  just that one call changes the final score from −143 to −334,
  **not** White's submitted `31.fxe3`. Complete pair and synth
  deployments also play it, scoring −256 and −152. Synth itself cuts
  on an earlier visit to that board with only 25 cp to beta.
* **A new alternative introduced** (666/1/53). After `32...Rxc7
  33.Qxc7`, the extra table also keeps the wide window at full depth.
  That takes 1,064 counts to stay with `33...Rf8` rather than 209 to
  pick `33...Rg7`. Here the deeper judges *prefer the cheaper move*
  by 60 and 2 cp respectively in a very bad position. Calling this
  switch a mistake solely because X01 wouldn't make it is questionable.
  All four root searches still submit `32...Rxc7`.

That is why even the more faithful program requires a full game test.

### Are the search programs even reached?

[Whole-search instrumentation](reach.py) · [records](evidence/reach.json.gz)
· [summary](evidence/reach-stats.json). A separate opportunity diagnostic
on one seeded tune fork in each of 256 legs. Keep the **prior** X01
history, activate each rule throughout the new turn. The corresponding
unmodified 1,536 and 16,384 results match R01 exactly. “Used” counts
decisions with at least one actual depth change; “switch” counts final
move changes relative to unmodified X01 at that budget.

| Arm | 1,536 used / switch | 16,384 used / switch | 98,304 used / switch | Counts to d8 vs X01 |
|---|---:|---:|---:|---:|
| alpha | 110 / 1 | 252 / 65 | 252 / 61 | −18.63% |
| retry | 166 / 14 | 252 / 66 | 252 / 59 | +3.98% |
| single | 6 / 0 | 248 / 35 | 251 / 65 | −10.95% |
| pair | 103 / 1 | 252 / 62 | 252 / 59 | −18.15% |
| synth | 101 / 1 | 251 / 55 | 251 / 64 | −17.40% |
| Sol | 110 / 1 | 252 / 58 | 252 / 59 | −17.23% |
| Astra | 103 / 1 | 252 / 61 | 252 / 63 | −16.66% |

At 1,536 the four one-switch learned rules and `alpha` all switched on
the **same** decision, 698/1/27. At 98,304 they affect about a quarter.
The right column is total work through iteration 8 using the largest
budget; charge actual work if the search ends earlier (251/256 reach
d8 for each arm). The trees and depth policy differ, so this is *not*
an exact speedup. This is a serious limitation of the short game test,
particularly for `single`. It can still measure effects of cache and
history left for later turns when the immediate move did not change.
Keep the predeclared screen; require a deeper regime for a conclusion
about long-game value.

### Testing the players

[Rules](play.md) · [starts](evidence/openings.json.gz) ·
[build pins](evidence/build.json) · [game driver](play.py) ·
[paired comparisons](compare.py). The seven incremental patches in
`evidence/` each applied separately to a clean X01 `search.c` reproduce
their compiled source hashes. These are behavior experiments, **not**
exact optimizations. Two isolated shared libraries, independently reset
for each leg. No tablebases, book, pondering or evaluation adjudication.
Play from the full ten-ply prefix until claimable draws, terminal results
or 400 further plies. R05 uses 1,536 counts per move on host.

The first 20 TWIC issues (1635–1654) supplied only 2,576 candidates from
135,279 source games of ≥26 plies after disjointness filtering. No game
started. Expand the source pool through issue 1666; shuffle all 236,397
eligible source games anew with the same seed. One malformed PGN
(`1.e3 O-O`) was reported and excluded by the existing parser. Freeze
3,328 reversed pairs, 9,984 new unique keys at 6, 8 and 10 plies, zero
overlap with 23,013 prior public exclusions. Requiring even the six-ply
key to be new favors unusual lines. This is a development sample.

### R05 · results on reused starts

[Plan](evidence/screen-plan.json) · [self-play controls](evidence/screen-control.json.gz)
· [ledger hashes](evidence/screen-run.json) · [results](evidence/screen-result.json)
· [paired differences](evidence/panel.json) · [nomination](evidence/nomination.json).
1,024 games per row, same opening pairs. Intervals below are pointwise
paired 95% intervals. Even without adjustment all include zero.

| Challenger vs X01 | W / D / L | Score | Relative Elo [95%] |
|---|---:|---:|---:|
| [Alpha](evidence/alpha.patch) | 408 / 219 / 397 | 50.54% | +3.7 [−13.1,+20.6] |
| [Retry](evidence/retry.patch) | 381 / 226 / 417 | 48.24% | −12.2 [−30.3,+5.8] |
| [Single](evidence/single.patch) | 394 / 228 / 402 | 49.61% | −2.7 [−9.0,+3.6] |
| [Pair](evidence/pair.patch) | 407 / 217 / 400 | 50.34% | +2.4 [−14.5,+19.3] |
| [Synth](evidence/synth.patch) | 414 / 212 / 398 | 50.78% | +5.4 [−11.8,+22.7] |
| [Sol](evidence/S.patch) | 405 / 211 / 408 | 49.85% | −1.0 [−18.5,+16.5] |
| [Astra](evidence/L.patch) | 421 / 211 / 392 | 51.42% | +9.8 [−7.0,+26.8] |

All 915,209 turns went through legality, count and outcome checks;
13,283 turns reproduced via standalone probes. Four 400-ply caps total,
one each for retry, pair, synth and Sol. None of the seven players was
a duplicate. The most similar, pair and synth, played 397/1,024
identical games against X01. The difference in score against X01 was
+.439 pp in favor of synth [−.771,+1.650] on common openings. All 12
Bonferroni simultaneous intervals (seven versus X01, five differences
in score on common openings) include zero.

The locked rule sent **Astra's proposed wiring**, fitted by the exact
solver, to the fresh test on 526.5/1,024. No router picked this wiring,
including Astra as a separate selector. It had the *lowest* local tune
payoff among the five learners. The screen cannot distinguish actual
superiority from noise after trying seven programs; it tests the
selection procedure, not which provider is better.

Reading the fitted rule: first classify the move as cached or not,
tactical or quiet. Combine that with whether the score was within
24 cp, 24–79 cp, or ≥80 cp of the transposition-adjusted evaluation
(in check is a separate code). The four possible answers to depth
are “never”, “6+”, “4 or 6+”, and “4+”, all capped at 11. For
example a cached quiet move within 24 cp permits a cut at depth 5;
a 24 cp surprise defers it to depth 6. An uncached quiet move with
that surprise never triggers a cut.

**Why so many different games from so few immediate move changes?**
Despite one switch in the warm opportunity test, synth and X01 made
different submissions within 20 further plies on 284/512 openings.
Only nine opening pairs saw identical play throughout. Astra and X01
diverged within 20 plies on 301/512, with four pairs identical throughout.
For the single depth gate the corresponding counts are just two and 186.
The short game test is especially insensitive to that gate in the opening.

To separate changes *this turn* from previous searches, take the
first different submission of each reversed pair in the public screen
for synth and Astra. Replay the same side's earlier searches in each
leg, checking every result. At the divergence, independently choose
from X01 or the challenger for each of the current rule (mask bit 1),
transposition table including age (2), evaluation cache (4) and all
remaining state including move-order history, board and accumulators
(8). Test all 16 combinations. Require copies 0 and 15 to reproduce
the recorded moves, scores, depths and counts. This is a post hoc
attribution of *disagreement*, not of the game score.
[Replay](carry.py) · [state transplants](carry.c).

[Counts](evidence/carry.json) · [synth](evidence/carry-synth.json.gz)
· [Astra](evidence/carry-L.json.gz). All 20,994 earlier searches
reproduced. Among 16,176 mixed searches, both endpoints of every fork
matched their games. Below, start from X01, replace only the listed
parts, and count **exact matches to the challenger's submitted move**.
The rows overlap. Some mixed states produce a third move.

| Take from the challenger | Synth, of 503 | Astra, of 508 |
|---|---:|---:|
| Rule now, with X01's past | 45 | 47 |
| Transposition table alone | 165 | 184 |
| Evaluation cache alone | 0 | 0 |
| Other warm state alone | 230 | 230 |
| Entire past, rule off now | **453** | **462** |

The distinction matters. A first disagreement can be a delayed
effect of a prior depth decision. In opening 0, on the 23rd played
ply, `c6c5` becomes `c6f3` with just the challenger's transposition
table. In opening 5, ply 19, it takes only the other state to turn
`f3d4` into `c3a5`. In opening 25, ply 2, `f8b4` becomes `e5d4`
from the new rule itself; it's Black's first search. Both learned
programs exhibit each example. The evaluation cache never changed
the move across **any** of the eight contexts tested per fork.
Nothing here establishes that moving a particular piece of state wins
games. It does show why scoring the immediate submission from a common
snapshot misses most of the first differences in these short matches.

**Which other state?** [Follow-up](history.md) · [transplants](state_swap.py)
· [synth](evidence/history-synth.json.gz) · [Astra](evidence/history-L.json.gz).
At the start of `search_go`, X01 clears killer moves and shifts quiet
history right two bits. Even after that decay, quiet history alone
reproduced the new move at 205/503 and 211/508 differences. Countermoves
alone did so at 36 and 41; capture history at just one and zero.
Moving the three tables together reproduced 230 in each set. Everything
outside them, the caches and current rule, transplanted alone, changed
no moves. Reverse the quiet-history swap (X01's quiet history in a
challenger search) and 230 and 222 submissions match X01, with 43
and 32 third moves. The asymmetry illustrates interaction with other
changes. Warm quiet history affects move order, pruning and reductions;
this swap doesn't separate those uses.

**Where did quiet history act?** [Instrumentation](consumers.py) ·
[synth](evidence/reads-synth.json.gz) · [Astra](evidence/reads-L.json.gz).
For each of those same first differences, independently route X01's or
the challenger's initial quiet history to (1) ordering, including
check evasions, (2) pruning and (3) the adjustment to late-move
reductions (LMR). A fourth switch takes the entire rest of the player
including the current rule. Run all 16 combinations. Both histories
decay as usual and receive the same updates along the trajectory
actually searched. For ordinary generated quiets save *both* values
at generation: by the time a move is picked the table can have changed.
Check the live value at each split read and the four overlapping
searches per fork against the earlier swaps.

| Take just this use from the challenger | Reproduce challenger move, synth / Astra | Reverse swap: reproduce X01 | Changes move in at least one context |
|---|---:|---:|---:|
| Order | 199 / 204 | 226 / 218 | 323 / 322 |
| History prune | 0 / 0 | 0 / 0 | 0 / 0 |
| LMR | 1 / 1 | 7 / 7 | 28 / 28 |
| All quiet-history uses | 205 / 211 | 230 / 222 | 322 / 322 |

Among the 205 / 211 cases where taking the entire quiet table alone
reproduced the new move, routing **only order** did so too on 198 /
204. Opening 5 above is one. In opening 107 at ply 41, giving only
LMR the synthesized player's quiet history suffices to change `a7a1`
to `a7a3`, but the score and depth differ from the actual game.
Swaps identify a path for an effect. They don't disable history
pruning, pin down which reordered move was decisive or say that the
new move was good. This is an exploratory follow-up on the same
games, and its rows can interact.

### R05 · fresh games

[Plan](evidence/fresh-plan.json) · [equal-player checks](evidence/fresh-control.json.gz)
· [dispatch](evidence/fresh-run.json) · [ledger](evidence/fresh-L.jsonl.gz)
· [result](evidence/fresh-result.json) · [precision](evidence/precision.json).
One nominated player, one look after the legal audit and standalone
replay. The challenger was White and Black once per opening. Pair bins
count 0, ½, 1, 1½ and 2 points out of two from the challenger's side.

| Astra `L` vs X01 | Result |
|---|---|
| Games | 2,583 wins / 1,457 draws / 2,616 losses |
| Pair bins | 411 / 522 / 1,451 / 577 / 367 |
| Score | 3,311½ / 6,656 = 49.752% [48.796,50.708] |
| Relative Elo | **−1.72 [−8.37,+4.92]** |
| Three 400-ply draws counted as losses | −1.88 [−8.53,+4.77] |
| Turns checked / replayed in standalone probes | 849,075 / 14,199 |

The screen's +9.84 did not repeat. Selection of the largest of seven
noisy scores and the change in opening distribution both matter.
Do not add the screen to the fresh sample or interpret the difference
as an estimate of selection bias. Mean reported depth was 4.400 for
the challenger vs 4.309 for X01, yet there is no demonstrated score
gain. The interval makes a 10-Elo gain implausible **in this regime**.
It does not establish harm or the sign at greater depth.

The empirical 95% half-width factor was 541.7/√games, close to the
review's 570. The approximate 80%-power effect at this sample size was
9.49 Elo. A fixed test aimed at 5 with similar variation would need
about 23,990 games. This is a planning estimate, not an extension.
**Close R05.** The lower endpoint is below zero, so the rule does not
advance to Max Plus. No second nomination. The historical ports were
only screened. The screen and fresh stage cost 1,350,086,706 and
1,253,542,462 search counts respectively across both seats, excluding
controls and audit replays. Neither measured the 68000 cost of the
additional indexing or any clock-dependent behavior.

### R06 · exposure at training depth

[Plan](R06.md) · [driver](transfer.py). The large difference in opportunity
motivated a separate 16,384-count comparison of the **best fit-fold
learner** (synth) against X01. This choice was fixed before seeing any
game results. Same public 512 starts and colors as the short screen.
Compare trajectories until the first differing submission. Prior moves
are then identical between the two legs, while each engine has built
its own warm search state. Contrast paired scores at the two budgets
on each opening; retain identical games. Separate from R05 nomination.

[Run plan](evidence/transfer-plan.json) · [controls](evidence/transfer-control.json.gz)
· [run](evidence/transfer-run.json) · [ledger](evidence/transfer-synth.jsonl.gz)
· [result](evidence/transfer-result.json) · [paired comparisons](evidence/exposure.json).
Counts in the middle columns are pairs out of **512**, indexed from
the end of the common ten-ply prefix. “Earlier” counts pairs where
a change of score or reported depth preceded the first different move.

| Synth vs X01 | Within 1 ply | 10 | 20 | 40 | Ever | Earlier | W / D / L |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1,536 | 1 | 121 | 284 | 426 | 503 | 400 | 414 / 212 / 398 |
| 16,384 | 154 | 503 | 512 | 512 | 512 | 341 | 320 / 376 / 328 |

The chance of different play by ply 20 rose **44.53 percentage
points [40.21,48.85]**. The score contrast went from 50.78% to
49.61%, a change of **−1.17 pp [−4.56,+2.22]**. Increasing the budget
clearly exposed this rule sooner. It didn't show whether the rule
plays better at the higher budget.

R06 pair bins were 46 / 117 / 197 / 103 / 49. Synth scored 508/1,024,
**−2.71 relative Elo [−19.08,+13.63]** (four cap draws as losses:
−4.07 [−20.46,+12.30]). Mean reported depth 9.595 vs 9.194 for X01.
136,423 audited turns, 1,986 reproduced in probes, 2,126,785,652 counts
across both seats. **Close R06** as inconclusive. Like R05, this is a
fixed-work test. At a real deadline both how often the rule fires and
how much it costs on a 68000 matter.

**Did the 90% delayed effect transfer?** [State swaps](evidence/history-deep.json.gz)
· [matched summary](evidence/history.json) · [consumer swaps](evidence/reads-deep.json.gz).
The 916 earlier searches by the side about to disagree and all
endpoints reproduced. Each cell below counts matches to the synthesized
player's first differing move with just the specified part moved into
X01. Warm means the player already searched at least once on that side.

| Budget and sample | Forks | Current rule | Entire past | TT | Quiet history | Capture history | Countermoves |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1,536 all disagreements | 503 | 45 | 453 | 165 | 205 | 1 | 36 |
| 1,536 warm | 500 | 42 | 453 | 165 | 205 | 1 | 36 |
| 16,384 all disagreements | 512 | 328 | 137 | 112 | 59 | 4 | 29 |
| 16,384 warm | 253 | 69 | 137 | 112 | 59 | 4 | 29 |

On **all 512 openings** (no switch counts as no match), the rule-only
match rate rose 55.27 pp [50.41,60.14]; the past-only rate fell 61.72
pp [57.09,66.34]. At 16,384, 154 White and 105 Black first searches
already differed. Those 259 had no history to transfer. Counting the
341 earlier score or depth changes above includes changes by the
*other* player; it does not imply 341 warm forks for the side to move.

Even among warm differences the past-only rate fell from 453/500 to
137/253. At 16,384 **both** separate swaps reproduced the new move
43 times, only the past 94, only the current rule 26, and **neither**
90. In opening 0, ply 5, X01 played `f3e5`. The rule alone gave `f3e5`,
the past alone `c1e3`, and both `d4c5`. At the short budget just 10
of the 500 warm cases needed both. The first differences occur at
different positions and times. This is a comparison of how the matches
diverged, not an effect of extra work on the same board.

The short-budget finding about move order also needs qualification.
At 16,384, routing quiet history only to ordering, only to LMR and to
all uses reproduced the new move **59, 30 and 59** times. Only **41**
of the two sets of 59 coincided. Across all tested contexts, ordering
could affect a move at 208 of the 253 warm forks, LMR at 177. In
opening 2, ply 4, the baseline played `g8e7`, order alone `g8h6`, LMR
alone `g8e7`, both `c6c5` like the challenger. History pruning alone
never changed a recorded output even in a mixed context. This tests
the *difference between two histories* at the pruning read, not the
value of keeping that pruning rule.

### R07 · promote the learned intermediate code

[Protocol](R07.md) · [code](reuse.py) · [fit](evidence/library.json).
Can a newly invented instruction become an input to a larger program?
Freeze the four-valued **window code W** of synth, not just its final
yes/no decision. Choose among 36 extensions by refitting W and its
consumers inside each fit fold. Even with depth/ply parity offered, all
three highest-scoring structures used `swing`: how far the move's score
rose or fell relative to the unadjusted static evaluation (cuts at −48
and +48, separate code for check). The selected program is
`W[raise, room] → instruction[W, swing] → reduce[instruction, depth]`.
Fold payoff .06404 vs synth .06173. The first table is the original
unchanged 16 bytes. Three tables occupy 48 data bytes before indexing,
code and alignment costs. Compare a single flat 256-byte table, replace
W by `raise` alone, drop W altogether, and reuse W to predict a different
event: will reducing suppress a later winner?

[Check continuations](evidence/check-tail.json.gz) · [check results](evidence/reuse.json).
Of 13,200 public check decisions, 13,093 supplied a completed call;
807 additional zero controls matched exactly. The opening families were
used for R01–03 but these labels are new. No retraining. Active cells
are raw addresses of the final learner, after any use of W. Sparse is
the number of **check calls** sent to a cell with fewer than 24 fit
examples, forcing the keep action.

| Program | Active cells | Sparse | Reductions | Counts saved | Changed returns | Suppressed | Payoff |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original synth | 27/64 | 31 | 5,592 | 883,234 | 938 | 587 | .06196 |
| W, swing, depth | 20/64 | 59 | 5,411 | 865,174 | 828 | 516 | **.06484** |
| Raise, swing, depth | 31/64 | 0 | 5,294 | 834,957 | 793 | 502 | .06256 |
| Depth, swing | 10/16 | 0 | 6,386 | 1,005,959 | 1,134 | 594 | .05704 |
| Flat four-input | 77/256 | 347 | 5,047 | 826,504 | 803 | 514 | .06148 |

**The extra stage worked on its local objective.** It changed 821
actions and gained .00289 [.00083,.00494] payoff per observation over
synth (256 opening clusters). It spent 18,060 more counts in total
to preserve 110 more local returns, including 71 fewer suppressed
alternatives. Because W pools several windows, the program could reduce
on 165 of 347 cases too sparse for the flat table. The comparison with
synth changes both depth of composition and access to `swing`; it
doesn't isolate the value of recursion. In secondary paired comparisons
([reader](verify.py), `reuse`), the expanded program scored .00228
[.00047,.00409] above using just `raise` instead of W, .00780
[.00450,.01111] above dropping W, and .00337 [.00167,.00506] above
the flat four-input table. Exploratory intervals, no multiplicity
correction. No games with the new stage.

**It transferred poorly to the other task.** In 839 of the 13,093
unconditionally reduced calls the new search kept the incumbent instead
of finding a later winner. On that binary target the mean squared
probability error (Brier loss, lower is better) was .057205 for depth,
.057138 for depth and W, .056776 for depth and raise, .056798 for depth
and both raw window distances. W lost to the equally sized depth/raise
predictor by .000362 [.000184,.000541]. The compression groups windows
with similar *actions at a chosen cost*, not similar risks. If another
part of search needs a risk estimate, keep the raw signals available or
learn the code for both uses.

### R08 · let both uses shape the symbol

[Plan](R08.md) · [training](shared.py) · [partition solver](split.c).
Follow-up on the **same** data after seeing R07. The old code was
defined entirely by how to act. Instead, define who can share a code
by asking what it would cost to make them share *two* downstream tables:
the reduce decision and a one-byte probability of suppressing a later
winner. Fit both on the 32,832 fit calls. Add a third consumer *after*
freezing the code: refit R07's `code,swing,depth` extension. The direct
action, prediction and later use are separate diagnostics.

There are 4¹⁶ ways to assign four labels to 16 raw windows. We can
solve the joint problem exactly without trying every assignment:

1. For each nonempty subset of windows, pool counts at each of four
   depths. Find the best action with R05's charge and minimum count
   still applied **before** pooling. Fit the nearest byte to
   `256 × (suppressed + 1)/(count + 2)`, capped at 255. Charge the
   total squared probability error including those two pseudocounts.
   The subset's value is the sum of its action payoffs minus λ times
   that error. Also price it with the action forced to keep.
2. For each subset, save its best split into two nonempty groups,
   both unrestricted, and its best split with one forced to keep.
   Try every division of all 16 addresses into two complementary
   subsets, with the forced group on one side. This considers every
   assignment to four nonempty symbols including a never-reduce code.
   The inner loop visits `3¹⁶ − 2 × 2¹⁶ + 1` ordered nonempty pairs:
   each address is on the left, on the right or unused.
3. Check the optimizer on an exhaustive eight-address instance and
   compare λ=0 against R05's independent 455-dictionary solution.
   This is an offline optimizer. Only the chosen tables and indexing
   would run on the Plus. Neither the predictor nor the third use
   has to ship with the direct decision.

The main exploratory weight, λ=8, prices the risk deficit in R07 at
roughly the observed payoff of the extra stage. For risk-only, fit
the partition for prediction, then assign the keep-only symbol to
the group giving up the least action payoff. All evaluation losses
exclude pseudocounts and action charges. Intervals below are paired
by opening, conditional on fit. The choice of tasks and weight was
informed by R07, so these are not untouched test sets.

[Tables, objectives and paired comparisons](evidence/shared.json).
Both solver checks passed. Below each cell is **tune / check** (6,567
and 13,093 examples). Action and later-use payoff: higher is better.
Probability error: lower is better. The byte scale here differs from
the unquantized predictor in R07.

| Training weight | Direct action | Probability error | Refit later use |
|---|---:|---:|---:|
| 0, original W | .05779 / .06196 | .059694 / .057137 | .06479 / .06484 |
| 1 | .05758 / .06161 | .059241 / .056714 | .06479 / .06490 |
| 8 | .05728 / .06086 | .059247 / .056705 | .06522 / .06472 |
| 32 | .05726 / .05983 | .059151 / .056608 | .06455 / .06453 |
| Risk only | .01813 / .01996 | .059046 / .056649 | .05761 / .06046 |
| Raise only | — | .059211 / .056784 | — |
| Both raw distances | — | .059138 / .056796 | — |

**The bottleneck can carry risk information, at a price.** With λ=8
the check error fell .000432 [.000258,.000605] vs W, but the direct
policy lost .00110 [.00025,.00195] payoff. The new code didn't clearly
beat just `raise` on risk (loss difference −.000079 [−.000230,+.000071]).
Its **later use** changed 131 decisions and scored −.00013
[−.00118,+.00092] vs the later use of W. At λ=1 the refitted third use
actually agrees with R07 on 255 of the 256 possible raw contexts and
all but one observed check decision. Conversely, fitting risk alone
left the direct policy reducing just 1,721 times, well below W's
5,592. It didn't optimize the cost of retaining alternatives.

For example, at depth 4 with <64 cp to beta, both a 24–63 cp raise
and one of ≥64 cp still ask for a cut. The joint λ=8 code now gives
them **different symbols** with suppression estimates 44/256 vs
24/256. With W they both had 39/256. Equivalence for one consumer
need not imply equivalence for another. On the other hand, if `raise`
is available to the risk consumer already, the evidence doesn't
justify throwing that signal away to make it use the shared code.

**A same-size shortcut.** After seeing these comparisons, price the
two tasks together at the main weight: action payoff minus eight
times probability loss. All three graphs below require three
16-byte tables. W already needs `raise`, so the risk table can use
that input directly. This may change indexing and register costs.
Paired differences for the joint graph, [recalculation](verify.py)
(`shared`):

| Compare joint training to… | Tune | Check |
|---|---:|---:|
| Both consumers use W | +.00306 [+.00075,+.00538] | +.00236 [+.00076,+.00396] |
| Action uses W, risk uses `raise` | −.00079 [−.00256,+.00097] | −.00046 [−.00181,+.00089] |

Joint fitting helped when forced to share. It did not establish an
advantage over routing the cheap input around the shared table.
Include such paths in the next synthesis grammar.

### R09 · a number emerges from the tables

[Post hoc question](R09.md) · [factor and refit](ordinal.py) ·
[tables, crossings and scores](evidence/ordinal.json). In R07 the
symbols 0, 1, 2 and 3 were arbitrary names. They permitted a reduction
in 1, 0, 8 and 11 of the 16 `(swing,depth)` contexts respectively.
More interestingly, **every context accepted by a smaller set was
accepted by every larger set**. The fitter didn't ask for that.

**Exact rewrite of the R07 decision.** Sort symbols by inclusion.
Give each window its symbol's rank. For each context store the highest
rank that still keeps depth. This gives two independent lookups:

```
reduce = rank[raise,room] > threshold[swing,depth]

rank          room (cp)          threshold          depth
raise (cp)   <8  8+ 24+ 64+      swing (cp)       3  4  5  6+
 <8           1   1   2   1       <−48            3  3  2  1
 8–23         0   3   2   1       −48..47         3  2  2  1
 ≥24          3   3   3   2       ≥48             3  1  1  0
                                  in check        3  1  1  1
```

The last two raise bins agree everywhere and merge. Example: a 24 cp
raise with 64 cp left to beta has rank 2. At depth 4 a neutral swing
has threshold 2 (keep); a +48 swing has threshold 1 (reduce). All
outer eligibility and mate checks still apply. The rank is willingness
to reduce **for this consumer**, not an estimate of chess value or a
monotone function of centipawns.

The tables cost 28 bytes with byte entries, **seven bytes** if each
row is a byte holding four two-bit entries, first column in the high
bits: `59 39 fe f9 e9 d4 d5`. [Independent reader](verify.py) `ordinal`
decodes them and checks all 256 original input combinations, including
unobserved ones. For comparison, the original three tables occupy 48
bytes or 10 packed; the expanded truth table 256 or 32 packed. These
are data costs alone. Indexing, shifts, code size and linked guest
timing could favor a different representation. The rewrite preserves
R07's action, which is itself an approximation relative to X01.

**Why this pairing?** For the window vs `(swing,depth)` split there
are four distinct rows and four distinct columns. Any deterministic
two-part program that computes each pair separately must distinguish
at least that many on each side. The other pairings, `(raise,swing)`
vs `(room,depth)` and `(raise,depth)` vs `(room,swing)`, need 10/12 and
9/10 respectively. Each contains a two-by-two crossing `10 / 01`:
no single ordering can put each of those rows above the other. The
certificate records such a witness for every failed split. Among the
R08 later uses, the window split still nests at λ=1, 8 and 32 (the
last needs five column classes), but the risk-only code breaks it.
Only three of four R07 serial fold refits nest. This structure is
discoverable, not guaranteed.

**Fitting a comparison directly changes decisions.** Refit W as in
R07. Try all 24 rank orders on its symbols and choose each threshold
independently from 0..3; this forces one always-keep rank. Compare
with the serial instruction, and with a free decision for every
`(W,swing,depth)` address. That last control keeps W's pooling but
removes the second stage of compression. It differs from R07's
256-cell control. Also try ranking just the four `raise` bins.
Same sparsity and charges as R07. These data have all been seen.

| Payoff | Fit | Four folds | Tune | Check | Different from serial on check |
|---|---:|---:|---:|---:|---:|
| R07 serial | .064966 | .064044 | .064794 | .064845 | 0 |
| W then 64 independent decisions | .065298 | .063866 | .064682 | .064847 | 97 |
| W then compare | .064957 | .063781 | .064506 | .064768 | 60 |
| Raise then compare | .060715 | .060015 | .060837 | .061404 | 660 |

The direct fit recovered the same rank order but raised the threshold
from 1 to 2 at depth 5 in check. It disagrees in four of 256 raw
contexts. Its **charged** objective rose from 2,102.97 to 2,104.17
despite slightly lower uncharged fit payoff, because it activates
one fewer cell.
There is little separation on check between the first three payoffs.
This makes window pooling a better candidate explanation of R07's
advantage over the raw table than the final bottleneck alone. Preserve
the exact rewrite separately from the refit.

## What to try next

R05–06 cost **14,848 host games, 1,900,707 turns and 4,730,414,820
search counts** excluding controls and replays. Standalone probes
reproduced 29,468 turns. The second legal audit reconstructed all games
and claims. These totals measure effort; the different tests do not
form a single sample. No challenger qualified for a timed Mac test.
The blind decisions and release pairs stay sealed.

1. **Learn move order with the correct history.** Try a small
   continuation signal conditioned on the previous move. Make an
   unseen entry preserve the original quiet score exactly. Initially
   apply the change to order alone; separately test LMR alone and
   both together. Keep the value used for pruning explicit. Compare
   with a single simple history adjustment at the same budget. Train
   on earlier cutoffs *and* missed later replies. Require evidence of
   exposure in warm 16k and ~100k searches before funding games.
2. **Preserve delayed effects.** Replay matched prefixes, then let
   each engine build its own state over several turns. Check the
   joint intervention against single swaps. Use local objectives for
   proposals; decide strength by games. Plan the sample around the
   effect worth detecting and the actual paired variance. Use one
   frozen contender on fresh families after selection.
3. **Keep learning the primitives.** Include ordered comparisons,
   shared tables and raw-input shortcuts. Compare an exact rewrite
   with direct retraining. For evaluation, fit relative evidence from
   competing lines and interior positions after calibrating scales.
   Use the signed backtrace to locate failures; keep the proposed
   d10 shared-cell sweep parked. No ranking of proposal providers
   follows from these few dependent choices.

## Laptop guard

On this Linux laptop prefix **each intensive command** with
`python3 -B thermal.py run`, including long replays. For example:

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B thermal.py run /home/corban/chessmaster/.venv/bin/python -B verify.py
python3 -B thermal.py status
```

[thermal.py](thermal.py) requires the systemd user manager, cgroup v2
CPU controller and hwmon CPU sensor. The jobs and their children share
`heracles-recursive.slice`, one logical CPU maximum (`CPUQuota=100%`,
`CPUWeight=15`). Check CPU and ACPI temperatures every two seconds
from outside each scope. Start frozen. Pause at 82°C or unavailable
CPU sensor and resume only after three consecutive readings ≤78°C.
One hot burst can cross the threshold between samples. The limit does
not control other applications. Logs in `../../build/recursive/thermal/`
contain local timestamps, millidegrees Celsius and state. The cap is
enforced independently of the Python sampler. The slice is private
to this research; its settings are runtime only.

Partway through the three concurrent fixed-work R05 fresh, R06 and R07
jobs, Tctl read 85.75°C. Stopped the three private process groups,
moved all eight live processes to one quota-limited scope, verified
membership and freeze, released the process stops **under freeze**,
then started the external `heracles-r05-monitor.service` with
`thermal.py watch heracles-recursive-live.scope`. A real 83°C reading
triggered a cooling cycle. The job clocks include the interruption
and throttling. Search budgets use deterministic counts; wall-clock
throughput from these runs is not comparable.

The [live-scope log](evidence/thermal-live.tsv) covers 02:02:43 to
03:03:40 local time: 1,822 readings, mean 77.88°C, peak 87.75°C,
163 hot pauses, 922 readings in cooling and 900 in running state.
All 281 readings at or above 82°C recorded a hold. The temperature
reached 87°C even after a cooling reading. The [reader](verify.py)
reconstructs all transitions from the temperatures. This covers the
part of the games after installing the guard, not earlier runs or
separate later scopes. Each intensive follow-up has its own monitor.

The first deep state-swap launch stopped before `exec`: systemd had
accepted a start request but the control group path was still empty.
The [original wrapper](evidence/thermal.py.orig) correctly refused to
run. Now allow up to five seconds for the path with the process still
stopped, verify the quota, scope membership and frozen state, then
release the process stop under freeze. This affects setup only.

## Reproducing this round

**Read only.** Extract the whole bundle. Run `python -B verify.py` in
`heracles/recursive/control` with Python 3.10+ and SciPy. On this
laptop use the guarded command above. Keep the relative paths:
the inventory includes earlier inputs and the review.
It checks the inventory, request hashes, depth and directional contrasts,
agreement, first turns and jitter results, local table responses, optimal
objective for the fitted wirings by an independent dictionary search,
R07 reuse, R08 assignments and losses, R09 comparisons and exact
rewrites, nomination, state swaps, consumer swaps, game summaries,
order, points, paired intervals and cooling transitions.
`verify.py legal` additionally uses python-chess to
rebuild the opening keys and check all legal histories, claims and
outcomes. It counts repetitions incrementally. [Public inputs](public.py)
export just the first two played plies of the old X01 match and the
21,477 earlier public exclusions; the full R02 match is in R01–03.
This reader does not execute game engines or consult the providers.
The legal histories and sampled engine replays are checked at collection.
Hashes help detect damage, not establish timing. `archive.py PATH.zip`
packs the inventory, original R01–03 public files and review inputs
with these scripts and ledgers.

**Full lab.** Use `/home/corban/chessmaster/.venv/bin/python -B`, assertions
on, `OPENBLAS_NUM_THREADS=1`, from this directory. Requires the
[R01 lab](../README.md#reproduction-and-evidence-map), public review
archives in `heracles/review/recursive/`, the pinned X01 snapshot,
original X01 probe and source archives. All generated sources, libraries,
worker partitions and downloads live in `../../build/recursive/control`
(relative to this directory). Keep originals
intact: the runners use exclusive creation. Use new copies for regeneration.
Provider results and logs are inputs to reuse; rerunning calls would be
a new trial. Lab clocks on provider records may differ from session date.

| Stage | Commands / sources |
|---|---|
| R04 controls | `depth.py 3`, `grade.py`, `diagnose.py proxy depth`, then `direction.py collect`, `calibration.py`, `center.py`; `public.py` for the portable extract |
| R05 public starts | `starts05.py fetch 3` ([TWIC](https://theweekinchess.com/), `zips/twic{1635..1666}g.zip`); X01 and approximation exclusions via R02's `panel.py` |
| R05 data / proposals | `study.py 1 fit tune`; archived `proposals.py writers` |
| Learning | `learn.py train`; archived `learn.py route`, post hoc `rotate.py`; `emit.py`, `profile05.py` |
| Diagnostics | `reach.py 1`, `examples.py`, `consequence.py` |
| Fixed-count games | `play.py screen 3 run audit`, `play.py fresh 2 run audit` (worker count configurable), `compare.py panel precision` |
| Carryover | `carry.py collect` on the closed screen; `carry.py` for read-only rescoring |
| Budget exposure | `transfer.py 1`, then `transfer.py contrast` after both reused panels are closed |
| State attribution | `state_swap.py synth L`, then `state_swap.py deep summary` after R06 |
| Quiet-history consumers | `consumers.py collect synth L`, then `consumers.py collect deep` |
| Reuse | `reuse.py train`, `study.py 1 check`, `reuse.py check` |
| Shared code | `shared.py` (host C optimizer, reuses fit, tune and check) |
| Ordered comparison | `ordinal.py` (exact factorization and direct refits) |

The first `shared.py` invocation stopped on import: the state-swap
script's original name shadowed `discovery/history.py`. Renamed it to
`state_swap.py` and made its summary accept both recorded script hashes.
The two R05 screen transplants used [the original](evidence/history.py.orig).
The reader checks that their collection code differs only in its own
filename. No fit ran on the failed invocation.
The short-budget [consumer script](evidence/consumers.py.orig) was
later parameterized for the 16,384-count run. The reader compares the
instrumentation and checks the four common masks against each earlier
quiet-history transplant. To regenerate with the current scripts use
the commands above; the recorded script hashes will of course differ.

The common observation ID is `[opening index, leg, additional ply]`.
Depth records then store an array by budget. Each has `[base,new writes,
lower count,higher count,flat]`, optionally followed by the producer,
four one-site responses (−48,−4,+4,+48), then the control and two
responses. Site fields match R01. `*-tail` rows after the ID contain
`[base,eligible,completed]`; if completed, append `[event,full,reduced,
zero tested]`. `event` is `[serial,rank,count,hash,high,depth,ply,legal,
iteration,check,improving,tactical,TT match,phase,score,incoming alpha,
beta,TT-adjusted eval,static eval,move]`. Each tail is `[best move,
score,remaining counts]`. Internal moves are X01's packed 16-bit codes.
`reach` uses `[UCI,score,depth,counts,calls,actions,count to depth 8]`.
Game ledgers are gzip JSON lines by pair, legs in actual color order;
each turn is `[UCI,mover score,depth,counts]`. Seat 0 is the challenger.
The state and consumer records store `[pair, zero-based additional ply,
array of turns]` at first divergence. The latter arrays are indexed
directly by mask (1 order, 2 pruning, 4 LMR, 8 rest of player), and
the state arrays have an explicit `masks` list.
