# Does a grade buy game points? · 18 December 2026

Follow-up to [M1–2](../README.md) for the [round table](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md).

**There is a useful coarse ranking on this menu.** On openings separate
from prediction, the programs favored by X01's own child scores earned
**527/896 points** against the alternatives. At 24× the work per turn,
the same four sign choices earned **87½/128 points** against the opposite
signs. Most of the margin came from two large scalar edits. A good way to choose
**a program** need not be a reliable way to choose **a move**. M3 and
M5 ask about moves. M4 and its transfer test M6 ask about programs.

## M3 · Hold the continuation players fixed

[Plan](M3.md) · [game driver](games.py) · [all 895 continuations](continuations.json.gz)
· [paired analysis](local.py) · [results](local.json).

**Unresolved.** For 532 changed comparisons in 352 opening pairs,
one extra predicted point corresponded to **0.531 [−0.058,+1.119]**
extra realized points after subtracting each edit's mean. This does
not pass the planned lower-bound test. The flat shift alone gave 0.657
[−0.011,+1.324]; the other four contrasts together 0.309 [−0.654,+1.272].
The individual judges gave 0.247 [−0.099,+0.593] for SF and 1.571
[+0.332,+2.811] for Patricia. Their scales differ. These secondary
results motivated a separate test of Patricia, not a new primary result.

Each recorded M1 child starts a game from the full move string, with
**both caches cold and no earlier searches** for either seat. X01 plays
both sides at 4,096 counts per turn. The original choices were from
warm searches near 100k counts. This deliberately changes the player
at the handoff. A single continuation is deterministic; uncertainty
here is across opening families, not repeated rolls of dice at a board.
There were 92,428 turns (357,857,005 counts), 1,237 standalone replay
matches and no cap draws. Collection took 213 s; peak sampled 68.1°C.

For each contrast let `x` be the grade difference minus its contrast
mean and `y` the mover's game-point difference minus its contrast mean.
Use `b = Σxy / Σx²`. The opening-level influences are the sums of
`x(y−bx)/Σx²` over all comparisons on each opening. The variance estimate
is `G/(G−1)` times their sum of squares, with `G` openings. All intervals
here are estimate ±1.96 SE. The 532 comparisons use **464 distinct
unordered sibling pairs**. Shared reference moves, multiple challengers
and the two legs are not independent observations.

On the 112 comparisons with strict sign agreement and an absolute
mean gap of at least 5 pp, the pick
earned more points 35 times, fewer 33 times, for a net **+6.25
[−6.14,+18.64] pp**. Elsewhere following the mean sign gave +1.19
[−4.57,+6.95] pp. These are differences of scores, not win rates.
If we only replace the reference on a strong positive recommendation:

| Replacement | Changes / roots | Taken | Net points | pp per root including zeros |
|---|---:|---:|---:|---:|
| Flat for X | 302/1,280 | 44 | +6.5 | +.508 |
| More for fewer counts | 52/1,280 | 7 | 0 | 0 |
| A for X | 61/256 | 3 | −1 | −.391 |
| R for X | 59/256 | 5 | −.5 | −.195 |
| AR for X | 58/256 | 3 | −.5 | −.195 |

## M4 · Choose a program on other openings

[Plan](M4.md) · [make the menu](menu.py) · [exact parameters](menu.json.gz)
· [driver](arena.py) · [locked scoring rule](ranking.py) ·
[forecasts](forecasts.json.gz) · [games](tournament.json.gz) · [results](ranking.json).

The four directions are bias (side-to-move constant), gain (scale on
the non-material part of the neural readout), consensus (cleaned mean
teacher correction) and split (cleaned teacher disagreement). The latter
two use M2's two training splits together, not its comparison rows. The
hidden lanes in X01 and the older training cache are in different orders:
match **each full decoded projection**, then require its bias, output
weights in both views and all unmodified integer scores to match.
Only heads 3–7 are touched. All eight steps produced 47.996–48.003 cp
training RMS change, none clipped to the ±30,000 limit. Same number of
lookups, different contents. Actual tree costs on the 68000 are unknown.
Bias ± adds ±768 to the affected head biases before the four-bit shift.
Gain ± multiplies those 485 coefficients (biases included) by about
1.334 or .666 before integer rounding; material is still added separately.
These are deliberately large moves.

Use one sampled turn from an [R05 game](../../../recursive/control/README.md#L429)
on each of 448 development openings. The source games were at **1,536**
counts and the six-ply exclusions favor unusual lines. Each program
searches at 4,096 counts for up to two prior own turns, then the
sampled turn, while the actual moves are imposed. For a candidate C,
baseline X and mover-value function V, the score in pp per root is

`100 × Σ [V(history, C's move) − V(history, X's move)] / 448`.

Cache each distinct child once per judge. Equal moves add zero. Native
uses X01 itself with **four times** the selection budget from a cleared
child, retaining the move history. For child-side score c, mover value
is `1/(1+10^(c/628))`, using the FE score scale. External uses M1's
SF d15 WDL and Patricia d12 logistic mover expectations, averaged.
Both use actual results on terminal children. The agreement control
prefers fewer changes from X; static prefers lower probability MSE
on M2's comparison split. Neither control was a primary test.

The forecasts were saved as SHA-256
`06d9a1246e3c5058864b343f252c6e7b1d7e507988c4a2a4afd8a40ac3333999`.
There was a choice on 203 of 448 roots, requiring 629 distinct child
grades per judge. The panel took **33.00 s** (46,739,196 counts including
warmup). X01 grading added **6.98 s** (9,879,009 counts); the two external
engines added **158.87 + 55.08 s** (64.76M SF and 41.01M Patricia nodes).
There was also a common 26.17 s to compile and load the nine programs.
These are throttled wall times on one laptop. The different engines'
node counts are not interchangeable work units.

| Edit | Changes from X / 448 | External pp/root | Native pp/root | Static MSE × 1,000 |
|---|---:|---:|---:|---:|
| X | 0 | 0 | 0 | 27.840 |
| Bias + | 113 | −.707 | −.392 | 23.681 |
| Bias − | 98 | −.237 | −.109 | 34.728 |
| Gain + | 86 | −.280 | −.076 | 27.809 |
| Gain − | 93 | +.255 | −.009 | 29.807 |
| Consensus + | 110 | −.175 | −.273 | 27.216 |
| Consensus − | 108 | −.342 | −.068 | 30.702 |
| Split + | 95 | −.044 | −.105 | 29.000 |
| Split − | 107 | −.424 | −.211 | 28.987 |

These are predictions, not measurements of points won. Both judges'
rankings put gain − first among the edits and bias + last; static MSE
prefers bias + even to X. Native and external agree on 19/28 comparisons;
native and the fewer-changes heuristic agree on 23/28. Native always
prefers X when it's offered, external in seven of eight cases.

Only **after** recording the estimates, play all 36 head-to-head
matchups, 16 distinct reversed pairs each. The 28 matchups without
X01 constitute the primary test. Conditional on the menu and rankings,
each forecasting rule picks a seat in each matchup. Compute its pp
over 50% on each opening pair, or zero for a tied forecast. Average
the 28 matchup means. The estimated variance is the sum of 28
within-matchup sample variances divided by `16 × 28²`. The reported
lower bounds use 1.96 SE (two one-sided primary tests at .025 apiece).
These intervals cannot describe uncertainty across *new menus*.

**Both primary rankings pass.** Here the payoff is the *picked
player's score over 50%*, in pp, not its score minus the other player's.
All methods picked a side in all 28 edited matchups.

| Pick by | W / D / L | Return [±1.96 SE], pp | Matchups ahead / level / behind | Within four ± matchups, pp |
|---|---|---:|---:|---:|
| X01 child (native) | 430 / 194 / 272 | **+8.82 [+6.07,+11.56]** | 22 / 1 / 5 | +16.41 |
| SF + Patricia (external) | 420 / 194 / 282 | **+7.70 [+4.95,+10.45]** | 19 / 1 / 8 | +15.63 |
| Fewer changes from X | 402 / 194 / 300 | +5.69 [+2.95,+8.44] | 21 / 1 / 6 | +.78 |
| Lower static MSE | 272 / 194 / 430 | −8.82 [−11.56,−6.07] | 4 / 1 / 23 | −16.41 |

The single cap draw was X vs bias −, outside all primary comparisons.
Removing **both signs of any one family** leaves the native estimate
between +7.29 and +12.40 pp and external between +5.00 and +12.60;
all those pointwise lower endpoints exceed zero. These correlated
subsets are sensitivity checks. The native advantage over external was
+1.12 [−2.03,+4.26] pp in a paired comparison, and over fewer changes
+3.13 [+.94,+5.31] pp. The latter comes from just **five** disagreements:
the native pick earned 48.44%, 67.19%, 54.69%, 42.19% with consensus −
against bias −, gain +, split + and split −, and **81.25%** with gain −
against gain +. That last matchup alone accounts for 10 of the 14 extra
points above 50% on the five; the other four provide weak separation.
Neither the diagnostic baselines nor the differences are new primary tests.

| Edit | Score vs seven other edits, 224 games | vs X, 32 games |
|---|---:|---:|
| Bias + | 32.81% | 29.69% |
| Bias − | 58.48% | 67.19% |
| Gain + | 41.07% | 43.75% |
| Gain − | 66.96% | 62.50% |
| Consensus + | 47.32% | 39.06% |
| Consensus − | 52.68% | 45.31% |
| Split + | 53.79% | 46.88% |
| Split − | 46.88% | 42.19% |

On the eight separate X matchups, always preferring X earned +2.93
[−1.82,+7.68] pp. The external ranking switched just gain − and
earned +6.05 [+1.30,+10.81]. It would be easy to read too much into
the 32 games against X per edit. There is **no** established gain over
X01 here. Static MSE puts the weakest round-robin player first. Its
exactly opposite payoff to native is a coincidence: they differed
on 21 of 28 choices, not 28.

Two diagnostics in [the reducer](score.py) help interpret the test.
Rerank using the first and second 224 roots separately and report how
many of the 28 orderings agree strictly and the two returns on the same
games. Separately enumerate **all 8!** possible rankings and count how
many would earn at least as many points on this exact tournament. The
latter is an extra descriptive comparison to a uniform random ranking,
not the planned gate or a sampling interval. An order can be profitable
on new openings for this fixed menu and still be quite easy to guess.

| Rule | Strict same sign on halves | Half-panel returns, pp | Orders at least as good / 40,320 |
|---|---:|---:|---:|
| Native | 19/28 | +7.14, +5.25 | 531 |
| External | 21/28 | +9.49, +7.59 | 1,436 |
| Fewer changes | 22/28 | +4.91, +4.58 | 4,327 |
| Static | separate sample | — | 39,853 |

The short tournament and its checks took 419 s (peak sampled temperature
over prediction and play 71.4°C), 147,334 competition turns, 575,998,402
counts. All nine equal-player color swaps matched, and 8,926 competition
turns matched standalone probes including scores, depths and counts.
The timing difference from the 40 s native panel is **not** an estimate
of relative efficiency at equal resolution.

**Post hoc scope check.** Taking out bias still leaves gain and vice
versa. [Remove both](scope.json), leaving only the two directions fit
from data, and the evidence is much weaker. The three rows partition
the 28 comparisons by how many of the two contenders were fitted.

| Contenders | Matchups | Native return [±1.96 SE], pp | External return, pp |
|---|---:|---:|---:|
| Two scalar edits | 6 | +12.76 [+7.05,+18.47] | +15.89 |
| One scalar, one fitted | 16 | +10.06 [+6.45,+13.66] | +7.91 |
| Two fitted | 6 | **+1.56 [−4.71,+7.83]** | −1.04 |

For each direction, split the two native grades into their midpoint
and half their absolute gap. The midpoint measures what both signs
have in common. The better sign scores `midpoint + half-gap` relative
to X. The SE column is the sample SD of the per-root *full* difference
divided by √448. It describes dispersion across the prediction panel,
not game uncertainty. Neither the sign nor a test was selected by this
SE, and none of the four signs flips by deleting just one root.

| Native pick | Midpoint | Half-gap | Full gap | Full-gap SE, pp/root |
|---|---:|---:|---:|---:|
| Bias − | −.251 | .142 | .283 | .105 |
| Consensus − | −.171 | .102 | .205 | .164 |
| Gain − | −.043 | .033 | .067 | .108 |
| Split + | −.158 | .053 | .106 | .130 |

The biggest short head-to-head win (gain −) came with the smallest
predicted gap. **Use the sign as a proposal; the scale isn't calibrated.**

What if X is the opponent rather than the other sign? Group the 256
control games by the same four preferences, ignoring the native grade
relative to X. This is a second **post hoc** breakdown. Each sign of
each family played X on its own 16 pairs. Compute the mean margin of
the preferred four against X, then the other four against X. The center
is the margin from choosing a sign at random; the half-gap is the
preferred group's gain over that policy, on the same game ledger.

| Decision | Margin vs X or contrast, pp [±1.96 SE] |
|---|---:|
| Preferred signs, 71/128 points | +5.47 [−1.68,+12.61] |
| Other signs, 49.5/128 points | −11.33 [−17.60,−5.06] |
| Center | −2.93 [−7.68,+1.82] |
| Half-gap | +8.40 [+3.65,+13.15] |

This comparison holds the opponent fixed. Separating the two groups
is easier than showing the preferred group beats X. It uses the
existing 256 X games, not another 256.

### Score one more program

[screen.py](screen.py) takes a [standalone trial probe](../../../trials/probe.c)
with the X01 release protocol, compiled with `-DRELEASE_PROBE` against
the candidate's unity source. It starts a fresh process per root, warms
the same turns, then reuses the X01 prices by **full history including
the chosen move**. A previously unseen move triggers a new X01 search
at 16,384 counts; this also applies to the reference move if the old
panel was unanimous. The output stores all 448 submissions in forecast
order, the additional prices and the executable hash. With `py` and
`guard` set as below:

```sh
"$py" -B "$guard" screen.py /path/to/probe /tmp/opencode/candidate.json.gz
```

`X` in place of the executable runs the zero check with the original
control. This scores a forced development panel. Repeatedly tuning
against the same 448 examples can overfit them; keep the actual test
games separate. No conversion of the resulting pp/root into Elo is
established.

The [standalone audit](audit.py) checked legality, counts and outcomes
for all 895 M3 and 1,152 M4 games and 3,072 distinct opening keys for
M4. It independently matched all 448 X01 submissions and all 629
native prices with fresh `probe-X` processes. `screen.py` against a
standalone rebuild of gain − matched all 448 submissions and recovered
the same 93 changes and −.00938554 pp/root.

## M5 · First disagreement in real play

[Plan](M5.md) · [extraction and grading](divergence.py) ·
[first forks](first.json.gz) · [results](first.json).

For each opening in eight audited matches, find the first different
move between the two color-reversed games. Both engines faced the same
public prefix, each with its own memory. Label the children in player
order. The actual advantage for that color is `score0 − (1−score1)`,
where score0 and score1 are **both** recorded from engine zero's
perspective. Thus `d = 2 × pair mean − 1`. The rest of each leg was
played by the two actual programs in opposite seats. Demean by matchup
and cluster by the original six-ply family, including across matchups.
This asks if an unusually favorable first decision predicts an unusually
favorable pair, not if changing just that decision would cause the gain.

All **832** pairs diverged, at a median third ply after the opening in
each group. Prices were shared for identical histories (1,278 distinct
children). The stored game hashes, color order, six-ply keys and all
832 pair results matched the [audit](../../../trials/golden/matches.json).
The primary slope was for Patricia, chosen after M3's secondary result.

| Games | Pairs / six-ply clusters | Patricia slope [±1.96 SE] | Native slope, diagnostic |
|---|---:|---:|---:|
| Pooled, separate intercepts | 832 / 332 | **1.150 [+.052,+2.249]** | −1.200 [−2.788,+.389] |
| 128k vs 81,920 counts | 160 / 156 | 1.396 [−.738,+3.531] | −4.406 [−7.367,−1.444] |
| 102,400 host | 384 / 96 | .747 [−.872,+2.366] | −1.598 [−3.774,+.579] |
| Cyclic 40/2 | 288 / 94 | 1.523 [−.571,+3.618] | 1.050 [−1.479,+3.579] |

**Narrow pass on the historical scoring rule.** A post-plan check
assigned wins or losses to the six cap draws in all 64 ways. The
pooled Patricia slope ranged from .984 to 1.316, its lower endpoint
from **−.142 to +.212**. The sign is more robust than the pass.
No individual budget group resolves a positive slope. The native
grader here searched **less** than the usual choosing engines; in M4
it searched **more**. The sign change in the work handicap is a
reason to test the depth ratio and the fork selection, not evidence
that changing the ratio alone explains the difference. These old
matches and their aggregate outcomes were exposed. Grading took
15.78 s native (including build), 138.68 s Patricia, peak 70.5°C.

## M6 · Transfer to 98,304 counts

[Plan](M6.md) · [driver](transfer.py) · [games](deep.json.gz) ·
[results](deep.json) · [M4–6 reductions](score.py).

Keep exactly M4's rankings, **including the low-budget searches**.
Play only opposite signs of each edit, on the next 64 R05 openings
outside both M4 sets. The primary signs from the native metric are
bias −, consensus −, gain − and split +. The short tournament was
already known when choosing this follow-up: all four picks also led in
their short matches. These are four transfer tests of known contrasts
pooled into **one** decision. They do not distinguish the cheap metric
from using those four short gamesets to predict the longer ones.

**Transfer passes for these four contrasts.** The native picks scored
**69 wins, 37 draws, 22 losses: 87½/128 = 68.36% [62.92%,73.80%]**.
No caps. One prespecified lower bound on the average, with the same
within-matchup variance calculation as M4, now using four strata.
Intervals by family are descriptive; each row has just 16 opening
pairs at each budget. Only the opposite-sign matchups from M4 are
comparable to M6.

| Native pick vs opposite | M4 points / 32 | M6 points / 32 | M6 pp over 50% [±1.96 SE] |
|---|---:|---:|---:|
| Bias − | 23½ | 23½ | +23.44 [+13.98,+32.89] |
| Consensus − | 16½ | 19½ | +10.94 [+.01,+21.87] |
| Gain − | 26 | 26½ | +32.81 [+23.10,+42.53] |
| Split + | 19 | 18 | +6.25 [−6.79,+19.29] |
| **Total, /128** | **85** | **87½** | **+18.36 [+12.92,+23.80]** |

Leaving out bias, consensus, gain or split respectively gives **+16.67,
+20.83, +13.54, +22.40 pp**; all four lower endpoints exceed zero.
The two fitted choices alone earned **37½/64** (+8.59 [+.09,+17.10]
pp). This secondary interval barely clears zero under the normal
approximation and covers just two edits. Bias and gain account for
18 of 23½ points over half. Holding the menu fixed matters.

Applying the other M4 rankings to the same games gives:

| Rule | Difference from native's choices | Points / 128 | pp over 50% [±1.96 SE] |
|---|---|---:|---:|
| External | Consensus only | 80½ | +12.89 [+7.45,+18.33] |
| Fewer changes | Gain only | 66½ | +1.95 [−3.49,+7.39] |
| Static | All four | 40½ | −18.36 [−23.80,−12.92] |

These are diagnostics, not independent replications. In particular
the entire advantage over the fewer-changes rule here is one decision.
Neither sign was tested against X at high work. The 98,304-count limit
is a fixed host proxy for work, not a cyclic clock, and the different
trees may have different costs per count.

The eight host binary hashes matched M4. Collection including builds
and standalone replays took 1,014 s, peak sampled 69.2°C; the separate
rule replay is outside that time. All **18,256** competition turns
passed count, legality and result checks; **902** submissions matched
standalone processes. There were 1,665,473,900 counts, median submitted
depth 13, 91 mates, 26 repetitions, six fifty-move draws and five
insufficient-material draws. The three panels together used 1,088
openings with 3,264 distinct canonical six-, eight- and ten-ply keys.

## Reproduction

From this directory the reductions need only Python (tested on 3.12.10),
the included ledgers and M1's `../children.json.gz`:

```sh
python3 -B local.py
python3 -B score.py M4 M5 M6
```

The collection and rule audit use the Linux research environment and
the [R20 guard](../../../recursive/caller/guard.py), a serial worker
limited to 60% of a logical CPU inside the shared slice. On the research
laptop, from this directory, using unused output names:

```sh
py=/home/corban/chessmaster/.venv/bin/python
guard=../../../recursive/caller/guard.py
"$py" -B "$guard" audit.py
"$py" -B "$guard" games.py /tmp/opencode/continuations-repeat.json.gz
"$py" -B "$guard" menu.py /tmp/opencode/menu-repeat.json.gz
"$py" -B "$guard" arena.py both /tmp/opencode/forecasts-repeat.json.gz /tmp/opencode/tournament-repeat.json.gz
"$py" -B "$guard" divergence.py /tmp/opencode/first-repeat.json.gz
"$py" -B "$guard" transfer.py /tmp/opencode/deep-repeat.json.gz
```

`arena.py` reads the archived `menu.json.gz`. It can also run `predict`
and `play` separately with the same pair of output paths. `transfer.py`
additionally reads the archived M4 forecasts and results. Compare
uncompressed records excluding timings and hashes of files containing
timings. [games.py](games.py) uses the [R05 isolated seat](../../../recursive/control/host.c)
and [pinned X01](../../../recursive/lab.py); collection also needs the
old `probe-X`, GCC 14.2.1, `chess` 1.11.2, NumPy 2.5.4, the local
architecture training and match archives, and the [M1 engines](../../../trials/judge.py).
Full game records are `[White points, end reason, turns]`; each turn is
`[UCI, mover score, depth, counts]`. The recorded M4 pair has the first
named player as White in leg 0, Black in leg 1. The same holds for M6.
For the forecast rows `[opening ID, leg, prefix, submissions]`, the prefix
is UCI moves from the standard start, and `submissions` is keyed by
program name. `prices` uses M1's format: `[child cp, mover expectation,
depth, counts, method]`. M5 rows instead give `[match, opening ID,
six-ply key, d, prefix, engine zero move, engine one move]`.
