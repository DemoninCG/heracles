# How small a difference can we trust?

18 December 2026 · [Round table](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md)
· [previous validation](../validation/README.md) ·
[run the grader or reproduce the experiments](reproduce.md).

**The smaller edits are rankable in aggregate.** With the large bias
and gain changes removed, one of two preselected rules passed on new
games. `cold.blend` earned **+2.12 [+0.22,+4.03] percentage points**
over a coin choosing between opposite changes at 2,048 counts. The
selected versions earned **399/768** against unchanged X01,
**+1.95 [−1.17,+5.07] pp** over half. Progress is still unresolved.
At 98,304 counts, the picks earned 68½/128 against their opposites.
That interval also spans half. We have no new clock result.

**Use this for triage.** For a cheap first pass, use the 2,048-count
chooser with a 16,384-count X01 judge. For better-supported choices
on a fixed panel, use the full blend. When external pricing is the
constraint and more families are available, [sample the expensive
judges](#m11--spend-less-on-the-same-grade). Keep unresolved choices
open. Only one of eight individual blend gaps cleared 1.96 SE. All
these judgments need independent play before promoting a candidate.

* [What changed and what was tried](#m7--a-harder-menu)
* [New games, controls and tradeoffs](#m8--which-way-to-step)
* [Precision of the instant approximation](#m10--numerical-resolution)
* [A two-search estimate of marginal work](#m9--how-much-are-the-next-64-counts-worth)
* [Cheaper unbiased estimates and measured timings](#m11--spend-less-on-the-same-grade)
* [What happens at smaller steps](#m12--from-16-cp-to-1)

## M7 · A harder menu

[Plan](M7.md) · [origins](panel.py) · [fits](directions.py) ·
[actual integer heads and diagnostics](directions.json.gz).

The big wins in M4 came mostly from 48 cp changes to bias and gain.
Here both are nuisance variables. Measure them on X01's **actual search
writes** and remove them per phase bucket. Create signed perturbations
one third as large by fitting simple board properties from existing
activations. Use opening families, not random evaluations, to check how
much of each fitted change is reproducible. None of the new players
uses any additional feature at play time.

Of 40,639 sampled writes at 640 turns, 13,460 and 13,674 supplied two
independent fits. On the remaining 13,505, compare changes after real
rounding and projection. Two proposed axes passed the .50 repeatability
gate but looked too much like earlier ones: pressure around the enemy
king had cosine .772 with mobility; threats −.708 with pawn advance.
The eight retained axes had maximum absolute mutual cosine .525.
This is diversity of outputs, not independent chess ideas.

| Target of fit, us minus them | Worse of two sign repeatabilities | Warm departures from X, + / − out of 1,280 |
|---|---:|---:|
| Squared pawn advances | .868 | 452 / 422 |
| Pawns attacking the center | .799 | 453 / 434 |
| Minors off the back rank | .849 | 439 / 406 |
| King advancement | .760 | 428 / 437 |
| Officer mobility | .775 | 430 / 424 |
| Bishop pair | .870 | 403 / 435 |
| Pawn count | .915 | 414 / 421 |
| Adjacent pawn shelter | .877 | 426 / 425 |

After refitting on both training parts the positive and negative steps
are 15.998–16.003 cp RMS in fit, 15.03–17.06 on check. The part explained
by the nuisance terms on check is still .95–3.18 cp RMS; eliminating
it on training visits did not eliminate it on different families.
Rounding error on check: .435–.443 cp RMS. The check split participates
in filtering, not in forecasting game results.

The prediction panel is 640 **other** openings. Take both legs, one
turn each, from old R05 games, favoring roughly balanced positions
above phase six. The screen sees 1,273 distinct histories. M8 play is
on another 1,280 openings. There is no overlap by the canonical keys
at six, eight or ten plies between any of these sets or M4/M6. These
are exposed development starts. Results hold the menu, forecasts and
opening source fixed; this is not a random sample of all future edits.

**Instrumentation correction.** The first host prototype installed
the updated biases in RAM but X01's host code still read constants.
The two old pure-bias variants were indistinguishable. Discarded the
run and stopped pricing before any new games. [Corrected host-only
build](searches.py) uses the installed array. It reproduced **504**
old M4 submissions with scores, depths and counts before collecting
the new panel. The independent probes still use compiled-in tables.

### What was tried

[Code and exact signs](freeze.py) · [all forecasts](forecast.json.gz)
· [scoring functions](meters.py). Positive means prefer the edit.
Every comparison starts from the same public move history for the two
programs. Except for conditional averages, use zeros on ties. Plays and
prices use X01 and its host variants. The two other judges have different
searches and scales but contributed to X01's training, so they are not
independent evidence of actual strength.

| Family | Question | Variations |
|---|---|---|
| Choice | How good is the child actually submitted? | X01 512/4k/16k; Stockfish d9 WDL or logistic; Patricia d8; equal external average; ½ native + ¼ each external (`blend`) |
| Robustness | Is most signal in the sign, in typical gaps or in the tails? | Binary sign and ±3 pp saturation vs X; deep minus cheap price (`rise`) |
| Earlier votes | What if the final move is a noisy sample of the policy? | `tape` prices the submission and last two completed iteration votes equally, retaining repeats |
| Agreement | Is it enough to move toward a more expensive search? | Departures from X; hits on 16k; hits minus hits on 512 (`escape`); reported depth |
| Matched changes | Which direction buys the better change at the same change rate? | Divide the grade of each arm by its own departure frequency, then compare; a rate standardization, not identical positions |
| Dense | Does even a move-preserving change predict a better score? | Squared loss or Huber loss (5 pp knee) for the root expectation vs X01 16k, external mean or archived forecasts ten plies later |
| Fixed exam | Can the program tell two tempting siblings apart? | On 660 distinct 512-vs-16k forks, have every program search both children for 512 counts. Compare sign, Huber gap error or clipped directional push against native or external prices |
| Instant | Can we avoid running the candidate? | Seven projections of a readout change onto errors or innovations on logged trajectories |

The first six rows cross three choice regimes: `flash` 512 counts
cold, `cold` 2,048 cold and `warm` 4,096 with two prior own searches.
The last is M4's protocol on a different distribution. All pricing
is by full history with cold state, memoized over 6,492 distinct
children in the union. X01 values use 628 cp per decade of odds and
the external logistic values 400. For example `cold.blend` subtracts
the price of the X child from that of the new one on each root,
averages the differences over the 1,280 roots and prefers the higher
mean. It never adds a move count or depth bonus.

### A seven-by-776 map

[Derivation in code](film.py) · [coefficients and all opening
contributions](film.json.gz). For a **readout-only** change δ, every
previously visited position has a cheap estimate of the change in
White's static score. Let z have just 97 active columns, in the
current bucket: `[1, (q₀/128)², …, (q₉₅/128)²]` times +1/16 for
White to move, −1/16 for Black. Then use

`mean over openings of Σₜ errorₜ × (zₜ · δ) = (mean over openings of Σₜ errorₜ zₜ) · δ`.

The entire left factor is computed once from X–L games. It comes from
**58,937** played positions on the 640 forecast openings, not just the
1,280 sampled turns. Include both legs, first 80 played plies, phase
above six, not in check, absolute submitted score ≤240 cp and a reply
available. Large samples can precisely identify the wrong target.

Work in White expected score pp. Let S be the raw static expectation,
P the mean from the player now and the opponent next, F the mean 10–13
plies later or the final points Y if unavailable. Use the following
errors, clipped to ±12 pp except `result`: `recent` P−S, `later` F−S,
`drift` F−P, `result` Y−P. `quiet` takes P−S only within 8 pp. For
`smooth` and `change` replace z by the difference from two plies earlier,
both moments eligible (53,508 pairs); use the earlier S minus the
current S, or F−P, respectively. All are local directional scores;
there is no quadratic term to tell the optimizer when to stop.

### What looked good before testing

`forecast.json.gz` SHA-256
`b7b5e29427e4fa1b171f1acdd438eb77128c3e08cda6b390884645f40da80b01`
contains **100** predictions and both game schedules. These rows use
old M4 games with grades recomputed on the new panel. Return means
points over 50% on the 28 edited matchups in pp. Correlation is with
each program's margin against its seven opponents. The agreement
column counts the matchups on which both halves of the prediction
panel make the same strict choice. `Resolved` instead counts new
16 cp **grade gaps** exceeding 1.96 SE, before seeing any games.

| Method | Old return | Old r | Agree /28 | Resolved /8 | Modeled s for 16 edits |
|---|---:|---:|---:|---:|---:|
| `warm.16384` (M4 formula) | 4.58 | .372 | 15 | 0 | 157 |
| `warm.agree` (fewer changes) | 7.92 | .550 | 22 | 0 | 129 |
| `cold.16384` | 7.70 | .767 | 21 | 1 | 45 |
| `cold.blend` (primary) | 8.59 | .840 | 23 | 1 | 194 |
| `cold.tape` | 9.04 | .892 | 22 | 1 | 227 |
| `fork.pushN` | 9.71 | .979 | 20 | 2 | 33 |
| `flash.lossfuture` | 9.82 | .963 | 23 | 2 | 9 |
| `film.recent` (primary) | 9.38 | .925 | 28 | 6 | 34 |

The old native result on its original panel was 8.82 pp. Its decline
on a *larger* panel is a warning about changing which turns count.
`flash.lossfuture` needs only the candidate's scores and a free label
from the old game. `fork.pushN` prices a fixed puzzle with each
candidate instead of pricing each candidate's new moves. Specifically
multiply the native deep gap between siblings by the **change** in
the 512-count prediction of that gap, clipping each factor to ±4 pp
before multiplication. A large value means the edit pushes toward
the deeper preference, even if both signed players submit the same
root move. Nothing guarantees this linear push should continue.

Wall estimates include one X reference and reuse child prices over
the batch. They are not speedups at equal accuracy. The cost of
constructing the union of all 100 forecasts included 523.9M chooser
counts plus separate pricing; external searches alone took 284 s
for SF and 195 s for Patricia under the guard. A few stages shared
the one-CPU ceiling with another guarded diagnostic. See the
[accounting](reproduce.md#format-and-measurement), including the
actual times to use a standalone program.

## M8 · Which way to step?

[Locked test](M8.md) · [match driver](matches.py) · [short](short.json.gz)
· [high work](deep.json.gz) · [reduction](reduce.py) ·
[all 100 results, including individual matches](results.json) ·
[audit](audit.json.gz).

Use a full game with persistent state per player, ten free opening
plies, both colors, draw claims and no evaluation adjudication. At
2,048 counts **each** edited program plays X on 48 reversed pairs;
each + also plays its − on 32 other pairs. No reused openings. Write
A, B for the two signed programs' scores above 50% against X, and D
for the + program's score above 50% against the −. For a prediction
q = +1, −1 or 0 (tie) the estimands are:

| What decision is being evaluated? | Return in game pp |
|---|---|
| Prefer the pick to a coin against X | q(A−B)/2 |
| Prefer the pick to its opposite head-to-head | qD |
| **Primary**: ¾ of the first, ¼ of the second | qR, R = .375(A−B) + .25D |
| Play the pick instead of keeping X, against X | (A+B)/2 + q(A−B)/2 |

The weights give every opening pair equal absolute weight. The first
three have a fair sign choice as zero. They can be positive even if
**both changes lose to X**. There is no assumption that playing another
edit is equivalent to playing X. The raw estimates actually disagree
on three directions. Intervals use ±1.96 SE on the mean over eight
directions, with variance estimated within each matchup on *pairs*,
independent strata, forecasts and menu held fixed. This is a normal
approximation over openings. It doesn't account for inventing a new
menu or fitting a new panel. The two primaries each required a positive
lower limit, including with cap draws assigned against the rule.

| Primary | vs coin, playing X | vs opposite at 2k | Weighted test | vs staying with X | vs opposite at 98k |
|---|---:|---:|---:|---:|---:|
| `cold.blend` | +2.25 [+.05,+4.44] | +1.76 [−2.10,+5.61] | **+2.12 [+.22,+4.03]** | +1.95 [−1.17,+5.07] | +3.52 [−3.36,+10.39] |
| `film.recent` | +1.99 [−.21,+4.18] | −2.34 [−6.20,+1.51] | +.90 [−1.00,+2.81] | +1.69 [−1.49,+4.87] | +2.73 [−4.14,+9.61] |

The two caps were in `mobility+` and `pair+` against X. Adverse caps
give **+2.08 [+.17,+3.98]** for the blend, +.85 [−1.05,+2.76] for
the instant rule. Verdicts: **pass** and **unresolved**. Paired
difference +1.22 [−1.02,+3.47]. Leaving out any one direction gives
blend point estimates between +1.79 and +2.79. The coin itself scored
−.29 [−2.49,+1.90] against X. Always choosing the negative edit gives
−1.29 weighted; always positive gives +1.29.

### Where the result comes from

Forecast gap is positive minus negative, in expected pp **per root**;
game returns in the next columns are **per game**. The first game
column is *half* the difference against X. All game columns below are
oriented toward +, **before** multiplying by the pick.

| Direction | Changes from X, +/− | Blend gap ± SE | Film pick | (A−B)/2 | D | R | D at 98k |
|---|---:|---:|:---:|---:|---:|---:|---:|
| Advance | 311/307 | +.0367 ± .1514 | − | −3.91 | +1.56 | −2.54 | 0 |
| Center | 321/356 | +.2949 ± .1542 | + | +3.91 | +6.25 | +4.49 | +3.12 |
| Developed | 330/329 | −.1706 ± .1435 | − | −2.08 | +4.69 | −.39 | +6.25 |
| King | 309/324 | −.1576 ± .1235 | − | −2.08 | −1.56 | −1.95 | 0 |
| Mobility | 325/316 | −.000061 ± .1221 | − | −4.95 | +10.94 | −.98 | −18.75 |
| Pair | 336/361 | +.3794 ± .1348 | − | +3.65 | +4.69 | +3.91 | +3.12 |
| Pawns | 303/331 | +.2091 ± .1213 | − | +1.30 | +10.16 | +3.52 | 0 |
| Shelter | 319/321 | +.1403 ± .1328 | + | +3.91 | +5.47 | +4.30 | +9.38 |

**Do not round the grades before comparing them.** Mobility is the
only preference separating the blend from `cold.16384`. Its gap is
1/2,000 of an SE. It was worth **six points** of difference in the
128-game high-work test. A 4.69 pp advantage on that test can thus
come entirely from effectively breaking one tie. The blend agrees
with the sign of seven of eight observed R's, but not a single R is
individually separated from zero at 1.96 SE. The RMS observed R is
3.12 pp, RMS sampling error 2.75 pp. Subtracting noise variance
leaves 2.13 pp², or 1.46 pp RMS, itself very uncertain. A noisy
denominator like this cannot calibrate strength.

### Price, repeatability and game correlation

`Halves` counts strict agreement on the eight choices between the two
320-family halves. `Clear` counts grade gaps exceeding 1.96 SE with
all 640 families. `r` is Pearson correlation across the **16 arms**
with the observed return vs X, not the correlation on the eight
within-direction differences. `Weighted` and `98k` are the returns to
the actual picks, pp. Seconds are the M7 cost model for all 16 edits
plus any reference; the last column charges one more program assuming
all prices are cached. The first two rows are the planned tests; the
others are exploratory.

| Method | Halves | Clear | r | Weighted | 98k | Batch s | Cached s/edit |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cold.blend` | 6 | 1 | .521 | +2.12 | +3.52 | 194 | 1.36 |
| `film.recent` | 7 | 6 | .386 | +.90 | +2.73 | 34 | .0000047 |
| `flash.lossfuture` | 6 | 2 | −.139 | +.56 | +4.30 | 9 | .53 |
| `cold.agree` | 5 | 0 | −.049 | +2.27 | +3.52 | 23 | 1.36 |
| `cold.4096` | 4 | 0 | .425 | +1.88 | −1.17 | 28 | 1.36 |
| `fork.pushN` | 5 | 2 | −.280 | +.66 | −.39 | 33 | .57 |
| `cold.hit` | 4 | 0 | .335 | +2.03 | +5.08 | 34 | 1.36 |
| `film.result` | 4 | 1 | .473 | +1.59 | +2.73 | 34 | .0000047 |
| `cold.16384` | 6 | 1 | .489 | +1.88 | −1.17 | 45 | 1.36 |
| `cold.pat` | 5 | 1 | .374 | +2.51 | −1.17 | 83 | 1.36 |
| `cold.sf` | 7 | 2 | .554 | +2.12 | +3.52 | 113 | 1.36 |
| `cold.wdl` | 6 | 1 | .559 | +2.12 | +3.52 | 113 | 1.36 |
| `flash.blend` | 5 | 0 | −.231 | −.90 | −4.30 | 123 | .53 |
| `warm.agree` | 4 | 0 | .256 | +.07 | +.39 | 129 | 7.62 |
| `warm.16384` | 4 | 0 | .257 | +.56 | +1.17 | 157 | 7.62 |
| `cold.robust` | 6 | 1 | .517 | +2.51 | −1.17 | 194 | 1.36 |
| `cold.tape` | 5 | 1 | .456 | +1.88 | −1.17 | 227 | 1.36 |
| `warm.blend` | 4 | 0 | .152 | +1.20 | +1.17 | 348 | 7.62 |

**No clear winner among the useful options.** The blend minus the old
warm rule is +1.56 [−.34,+3.46] pp; minus the cold native rule +.24
[−1.12,+1.61]. Replacing the chooser with a 512-count search hurt
even when the judges were unchanged. Warmup and more work together
did poorly; this comparison doesn't isolate the effect of warmth.
The 4k native judge made the same choices as 16k, but only half the
choices replicated across halves. Stockfish alone matched the blend
for 58% of its modeled cost. This is an empirical tradeoff table, not
a statistically established Pareto frontier.

**Precision about what?** A weighted alternative to taking just signs
is to divide the eight predicted gaps by their RMS and use those
numbers in place of q. This measures alignment with game responses,
without rewarding a large change in units. `cold.blend` gives +2.65
[+.76,+4.54] pp; `cold.16384` +2.53 [+.64,+4.41]; `film.recent`
**+.07 [−1.91,+2.04]**. The film projection's repeatability estimate
`1 − Σ SE²/Σ gap²` was .997; the blend's was .577. Following the
largest film gradients would put much weight on mobility and
development and send the bishop-pair step the wrong way on these games.
The faster, more repeatable number is measuring a different property.

**Calibration failed.** Fit a single nonnegative multiplier to each
rule's four signed contrasts from M4 alone. The [transferred scale](scale.json)
predicts 7.49 pp RMS for `cold.blend`. Its error on R is 5.11 pp RMS,
versus **3.12** for always predicting zero. For `film.recent` the
errors are 6.22 vs 3.12; squared-loss improvement −28.97 [−50.50,−7.43]
pp². None of the 100 squared-loss improvements cleared zero. M4 used
different types and sizes of edit and twice the short work. Don't
convert a grade to Elo, or treat a grade above zero as permission to
ship: **13/16** blend grades beat X on the panel.

**How many chances did we give ourselves?** [Secondary analysis](competition.md)
and [results](competition.json). Only 56 distinct sign vectors among
100 rules. Under independent normal errors on the eight R's and a
zero-response null, the largest absolute z among the fixed rules
was 2.735, vs 3.144 for the simulated 95th percentile (p ≈ .148).
The eight-axis omnibus χ² is 10.69 (p ≈ .220). These are broad,
lower-power questions than the two planned one-sided tests. They
do not support choosing a new winner from this menu after play.

### How much screen do we need?

Mean weighted return in game pp on the **same** M8 outcomes after
recomputing choices on 512 subsets of each size. Draw whole families
without replacement. The 640 column uses all families once.

| Families | 40 | 80 | 160 | 320 | 640 |
|---|---:|---:|---:|---:|---:|
| `cold.agree` | .44 | .64 | .91 | 1.38 | 2.27 |
| `cold.4096` | .52 | .69 | 1.04 | 1.58 | 1.88 |
| `cold.16384` | .71 | .98 | 1.44 | 1.84 | 1.88 |
| `cold.sf` | .78 | 1.10 | 1.53 | 2.05 | 2.12 |
| `cold.blend` | .75 | 1.07 | 1.53 | 1.96 | 2.12 |
| `warm.16384` | .27 | .32 | .56 | .87 | .56 |
| `film.recent` | −.02 | .04 | .11 | .22 | .90 |

At 640 families the blend's RMS gap SE is **.136 pp/root**. Around
the observed variance, a .10 pp/root gap would need about **4,550**
families for a nominal 95% half-width of .10. That's a width, not
80% power and not resolution in game pp. This projection assumes
comparable independent openings. The blanks on a small panel can be
real ties or a shortage of information. Selecting a winner among
thousands on the same roots would compound the problem.

### Is the grade just a departure penalty?

Counting fewer departures from X (`cold.agree`) actually earned
+2.27 [+.36,+4.18] weighted. It cannot recommend replacing X itself,
and its arm-level r is −.049. The blend differs only on **advance**
and **king**. The former favors the count, the latter the price.
Blend minus count gives **−.15 [−2.03,+1.74]**. For native, dividing
each arm's grade by its own rate of changing X's choice gives exactly
the same eight picks as before; the analogous external division
also changes none. Standardized native minus count is −.39
[−2.72,+1.94]. This equalizes the frequency in the grade, not the
actual roots on which the programs change their moves.

One further [exposed diagnostic](sensitivity.json): regress the eight
signed gaps on a constant and the signed change in departure rate.
Use only the residual, standardized to unit RMS, as the weights on R.
The rate and the blend gap correlate .655. After removing the rate,
57% of centered blend variation remains. It still aligns with R at
+1.43 [−.51,+3.36] pp; native +1.29 [−.63,+3.22]. This is a linear
adjustment to the **observed** departure rate, itself noisy. Neither
this nor the direct policy comparison establishes incremental value
for the judges beyond disturbance on these eight directions.

### Controls, transfer and checks

| Control at 2k | Changed /1,280 | Blend pp/root | Real score vs X, pp |
|---|---:|---:|---:|
| 1,024 counts | 332 | −.6204 | −34.38 [−40.32,−28.43] |
| 3,072 counts | 216 | +.2572 | +18.23 [+10.41,+26.05] |
| No late-move reductions | 270 | −.0752 | −3.12 [−11.59,+5.34] |
| No null-move pruning | 7 | +.0036 | +6.25 [−2.68,+15.18] |

Each control had 48 pairs. Both work changes cost agreement but one
is an obvious win. The blend gets both signs. Neither switch ablation
is settled by the games. Seven changed submissions are particularly
weak coverage for judging a depth-dependent search rule.

For transfer we paid for **eight reversed pairs per axis** at 48×
the short work, comparing signs directly. As a competing selector,
the full 32 short direct pairs per axis cost an estimated 103 s and
picked + except on king. They returned +.39 [−6.49,+7.27] pp in
the high-work games. The blend's advantage over that choice is +3.12
[−3.62,+9.87]. Averaging over all possible subsets of 1, 2, 4, 8, 16
short direct pairs per axis gives −.28, −.52, −.73, −.87, −.63 pp
respectively. Using *all* short sign and X matches to pick by R gives
the same total high-work return as the blend. These are comparisons
on just 64 independent high-work pairs, not evidence that a cheap
score beats short play. There were no high-work matches against X.

Actual game time: **490 s** for 2,432 short games (606M counts),
**931 s** for 128 high-work games (1,589M counts), excluding builds
and independent checks. No caps at high work. The guard paused and
resumed the high-work job twice. The [audit](verify.py) replayed all
325,514 turns for history, legality, budgets and endings, checked 468
standalone root and 342 native child searches, plus the compressed
projections and native grades. The [match driver](matches.py) also
matched 630 panel submissions on compiled-in probes and both seats,
and 9,340 game turns in standalone replay on each matchup's first
pair. [Audit totals](audit.json.gz).

## M10 · Numerical resolution

[Plan](M10.md) · [check](rounding.py) · [full results](rounding.json).
For `recent`, independently reevaluate 15,038 of those positions from
the first 160 families. Change the 16 heads, rounding the parameter
step at each size; calculate the actual change using every rounded
lookup, the final right shift and material. Compare the eight positive
minus negative projection gaps with two approximations. Linear uses
776 terms as above. Table uses an exposure weight per LUT cell, charging
exactly the changed integer contribution at each lookup but ignoring
the final shift.

| Step | Observed static RMS, cp | RMS gap error / RMS exact, linear | Table | Linear signs right |
|---|---:|---:|---:|---:|
| Full | 15.31 | .070% | .083% | 8/8 |
| ¼ | 3.85 | .54% | .45% | 8/8 |
| 1/16 | 1.05 | 1.56% | 1.40% | 8/8 |
| 1/64 | .46 | 6.39% | 3.73% | 8/8 |

Keep the simple dot product for approximating **this statistic**.
The table approximation even gets the king sign wrong at ¼ size.
Small relative RMS across directions can hide large relative errors
on one nearly zero term. None of these 32 sign checks is a game test.

## M9 · How much are the next 64 counts worth?

[Plan](M9.md) · [all stops](stops.json.gz) · [reduction](stops.py)
· [results](stops.json). This one has a useful exact shortcut.

Pick a budget uniformly at random from 1,024, 1,088, …, 3,008.
What does adding 64 counts buy *on average*? Given one history,
write its grade as f(n). There are only two prices to pay:

```
 mean(f(n+64) − f(n)) = [f(3072) − f(1024)] / 32
```

Every term in the middle occurs once with each sign. This integrates
out the random stop. No local linearity, monotonic improvement with
work, or stable principal variation is required. The two endpoint
searches cost the same number of counts in expectation as one random
adjacent pair. Child prices cost extra: there are more disagreements
far apart. For the development check only, actually collect all 33
stops on each root. The 1,024/2,048/3,072 submissions reproduced all
3,840 M7 records; another 256 checked against the independent probe.
Only seven additional children needed prices.

For each of 640 families first average the two terms from both legs at
the same stop. Compare variance between families of the 32-step average
with that variance **plus** mean within-family variance over the 32
steps. This compares two estimators of exactly the same target. It does
not compare one estimator of the fixed central slope with another. On
2,048→2,112 just 20 roots changed; 444 changed between the endpoints.
The deep-hit test is particularly favorable: the stronger search
actually contains the weaker one as a prefix.

| Improvement per 64 counts | Endpoint average [95% interval] | Random adjacent SE | Variance ratio | Fixed 2,048→2,112 [95% interval] |
|---|---:|---:|---:|---:|
| Hits on X 16k, pp | +.327 [.246,.408] | .293 | 50.4× | +.312 [−.171,.796] |
| Native child, pp/root | +.0229 [.0146,.0311] | .0321 | 58.0× | +.0599 [−.0516,.1714] |
| Root Huber loss reduction, native | +.0149 [.0091,.0207] | .0211 | 50.8× | −.0052 [−.0330,.0226] |
| Root Huber loss reduction, external mean | +.0105 [.0035,.0174] | .0258 | 52.3× | −.0365 [−.0732,.0002] |
| Reported depth | +.0588 [.0575,.0602] | .0067 | 92.7× | +.0523 [.0399,.0648] |

The smoothed test sees a response even in external forecast error.
The fixed central test clears zero only for depth. For native child
value, charging the two actual chooser counts plus both children's
counts on disagreements, without caching across roots, gives 19.75M
counts for the endpoints vs 5.95M expected for random adjacent stops.
Even at that price the variance × work advantage is **17.5×**.

The identical cancellation holds for game points if f(n) means score
when one seat receives n counts on **every** turn and the opponent
always receives 2,048. The budget is drawn once for the game. The
two 96-game M8 work controls scored 15 and 65½. The difference in
scores divided by 32 gives **+1.644 [+1.337,+1.951] game pp** per
64 counts, averaged across that specific distribution. No intermediate
games needed, and no conversion from the child grade. For
independent budget draws *each turn*, the game is not a scalar f(n)
of this kind. One can use geometric endpoints for percentage changes
instead; charge the real discrete caps. With nonuniform starting
probabilities w, the coefficient of f at a stop j becomes
`w[j−1] − w[j]` (zero beyond the support), so a stepwise histogram
needs only its boundaries. Large jumps in the histogram cost variance.

These are estimators of **smoothed derivatives**. Dividing by 32
reduces both the signal and its standard error. The variance reduction
comes from avoiding the arbitrary random stop. A maximum at one
specific clock, different cost per node, or a sign change in the
interior can escape this test.

## M11 · Spend less on the same grade

[Plan](M11.md) · [allocation](allocate.py) · [numbers](allocate.json)
· [timing plan](timing.md) · [batch grader](race.py) · [timed run](timing.json.gz)
· [choice sensitivity](sensitivity.py) · [results](sensitivity.json).
This is a cost experiment after M8, not another test on fresh play.

**Pay the expensive judges only for their corrections.** Let N, S, P
denote a difference of mover prices from X01, Stockfish and Patricia.
We want `.5N + .25S + .25P`. Compute N. Once per opening family draw
which teachers to ask, sharing the draw across both legs and all
programs. With inclusion probabilities s and p, use

```
(.5 + .25(a+b)) N + I_S (S−aN)/(4s) + I_P (P−bN)/(4p)
```

Each indicator divided by its probability has expectation one. Even
poor guesses for a and b change only the variance if fixed before
sampling. Using distinct assignments for every program would lose the
cancellation between nearly identical submissions. The outer mean
over **all** openings, including zeros, estimates the original grade.
Which sign wins is a separate, nonlinear question.

Design on the old M4 heads using the first 320 forecast families. Fit
the two through-zero regression coefficients there. Optimize wall cost
times mean variance of the four old signed gaps, over the grid in the
plan. Test on eight different directions and the remaining 320 families.
These are exposed data split by both axes and openings. Both the lone
comparison and the batch chose **s=.20, p=.15, no overlap**, a=1.3424,
b=.7819. That means 65% of families need neither external teacher.
Enumerating the four assignments verifies the expectation and the
extra variance directly. The simpler `coin` method is half native
plus half of **one** uniformly chosen external judge.

| Second 320 families | Mean single ± s | Batch s | RMS SE, pp/root | Efficiency single / batch |
|---|---:|---:|---:|---:|
| Full | 33.47 | 99.51 | .1682 | 1 / 1 |
| One teacher by coin | 19.48 | 60.90 | .1747 | 1.59 / 1.51 |
| Fitted allocation | 10.53 | 36.19 | .2073 | **2.09 / 1.81** |

Efficiency is `(cost × variance) full / (cost × variance) sampled`.
This answers how cheaply we could get comparable precision by adding
more similar independent families. On a **fixed** 640-family set,
full SE .1360 rises to .1403 with the coin or .1621 with the fitted
allocation. The extra independent noise alone has RMS SE .0346
and .0882 respectively. Use the coin for a gentler trade. Buying
both teachers on the same half instead of complementary halves
reduced the batch efficiency gain from 1.51× to 1.37×.

### Empty-cache timing and decision risk

Re-run all 16 readouts, answering the eight ± comparisons directly
without ever pricing X's submission just to subtract it twice. Pay
for a child once across the batch. Start with no cached prices, fill
native, then the sampled external judges, then the missing judges.
With seed 321952, all 20,480 submissions and all 7,206 labels (including
work) reproduced the archive, as did the final grades and SEs. The
following times are cumulative for that single pass, not independent
benchmarks. Wall seconds include a thermal pause in the final stage.

| Stage | N calls | S calls | P calls | Predicted s | Measured s |
|---|---:|---:|---:|---:|---:|
| Submissions | 0 | 0 | 0 | 21.8 | 23.1 |
| Native only | 2,402 | 0 | 0 | 43.6 | 51.9 |
| Sampled blend | 2,402 | 487 | 354 | 70.1 | **79.6** |
| Full blend | 2,402 | 2,402 | 2,402 | 191.1 | **208.5** |

One-time library builds, legality setup and judge startup add 15.3 s.
This is 2.62× faster to grade the same panel, **1.84×** the estimated
precision per second after charging sampling noise (1.66× with setup).
If all labels are already cached, the extra external searches cost
nothing. Use the full blend then.

The timed assignment recovered all eight signs. It was lucky.
Resampling 32,768 assignments at fixed prices gave **88.0%** sign
agreement but only **32.1%** agreement on *all eight*. Advance matched
66.1% and mobility 50.3%; the other six matched 93.7–100%. The coin
gave 91.5% per direction, 44.3% on the whole set. The mean weighted
returns on the same M8 games were +2.124 and +2.119 respectively.
This last coincidence is not validation: changing advance helps,
changing mobility hurts, and here they nearly cancel.

## M12 · From 16 cp to 1

[Plan](M12.md) · [collection and analysis](radius.py) ·
[additional searches](radius.json.gz) · [per-axis results](radius.json).
This is an exposed check on **resolution** after M8. It changes the
readout inside search, in contrast to M10's static projection test.

Walk between the two M7 heads via X01, rounding the parameter change
from X to the nearest integer at each step. One unit means 1/16 of
the parameter displacement to an endpoint, nominally 1 cp RMS. For
each radius r compare +r with −r on the 640 families, 2,048-count
chooser, native 16k grade. `Different` counts different **submitted
moves** between signs out of 8 × 1,280 comparisons. `RMS` measures
the eight signed grade gaps and their SEs in pp/root. The final column
uses small-radius forecasts to pick a sign in the existing **16 cp**
M8 games; there are no new small-radius games.

| Radius | Different | RMS gap | RMS SE | Halves agree /8 | Clear /8 | Agree with 16 /8 | At 16, game pp |
|---|---:|---:|---:|---:|---:|---:|---:|
| ±1 | 870 | .0370 | .0657 | 3 | 0 | 4 | −.90 |
| ±4 | 1,909 | .0841 | .1017 | 5 | 0 | 6 | +1.29 |
| ±8 | 2,596 | .1113 | .1099 | 5 | 1 | 5 | +1.54 |
| ±16 | 3,482 | .1940 | .1215 | 6 | 1 | 8 | +1.88 |

At ±1 there are plenty of changes (8.5% of submissions), but no
resolved direction. In the same units per unit of radius the error
is **8.65×** as large as at ±16. The largest absolute z on the 24
paired contrasts `gap(r) − (r/16)gap(16)` is 1.51. These data cannot
demonstrate curvature; they also cannot certify the straight line.

### Use the expensive endpoints to estimate a small *average* change

Let g(k) be the native price of the program's submitted move on one
history. Suppose a knob's starting setting k is deliberately drawn
uniformly on the integers −16,…,15. The value of going one step right,
averaged over that choice of k, is exactly `[g(16)−g(−16)]/32`.
For a two-step move from a random even start, divide by 16. This
remains true after rounding, transposition effects and search jumps.
It is **not** an estimator of `g(1)−g(−1)` at the unmodified program.

Probe all 33 settings on the first 80 families. Compare one random
start per family with exact averaging as in M9. Charge both actual
chooser counts and both native child searches on a dispute, no reuse
between comparisons. The first two numeric columns are mean counts
per root. The last columns summarize eight separate variance and
variance × work ratios; values above one favor endpoints.

| Requested step | Random work | Endpoint work | Median variance ratio | Median efficiency | Range of efficiency |
|---|---:|---:|---:|---:|---:|
| 1 | 5,879 | 14,746 | 147× | **61.5×** | 39.6–89.5× |
| 2 | 6,688 | 14,746 | 55.9× | **26.2×** | 15.7–38.3× |

These ratios are estimates on a small, fixed set of directions; each
cleared the planned 2× hurdle for the averaged objective. The radius
experiment added 92,160 chooser searches (188M counts), 80 standalone
checks and only 50 previously unseen native child prices. Almost all
the price cache was reusable. That favors testing a range of **probe
sizes** cheaply before deciding how large an update to take.

### What to do with the measurements

1. For readout changes, measure both signs at a radius large enough
   to expose a choice. Keep paired vectors and report the gap with
   its SE. Start with `race.py native`; for a complete candidate use
   `apply.py cold`. An instant projection or a departure rate is useful
   for diagnostics. Neither has established a local skill gradient.
2. For a larger panel, use `audit` to economize on genuinely new
   external labels. For a close decision on cached positions, use
   `blend`. Fix the dose and sampling rule before playing. A second
   probe size can flag disagreement; searching for the best size on
   the outcome ledger would bias the test.
3. Keep probe size and **update** size separate. For any proposed
   update, require disjoint games at the intended size versus X;
   test clock-sensitive changes at equal guest time. The next useful
   experiment is to see whether larger probes choose good *smaller*
   updates. M8 and M12 do not answer that question.
