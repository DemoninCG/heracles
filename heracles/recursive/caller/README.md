# Which search should pay for a reduction? · R20–23

2026-12-18 · [Original proposal](../ORIGIN.md) · [Prior experiment](../depth/README.md)
· [R20 plan](R20.md) · [R21 plan](R21.md) · [R22 plan](R22.md)
· [R23 follow-up](R23.md)

**Keep X01.** All 15 newly fitted rules agreed more often with deeper
tests of the chosen move on check, but **less** often with deeper tests
of the caller. Learning the caller's answer directly did not resolve
that conflict on check. Also, a seemingly large whole-search cost
reversed when we changed who chose the target depth. Counting work up
to the level X01 happened to finish favors X01. No evidence here
justifies buying the reply table for the tournament player.

## One move, two prices, two decisions

Heracles need not search every late quiet move at full depth. It can
search a move at reduced depth, and retry at full depth if the first
score reaches the threshold β. A miss can be expensive: the caller
keeps looking for another move that will reach β. A spurious cutoff
can save work by ending the loop for the wrong reason.

[R19](../depth/README.md#what-was-missing-from-the-price) isolated
changes known to flip the tested move's cutoff. On 689 completed
examples a saving of 20,364 child counts became a cost of 5,787 by the
time the caller returned. That sample cannot price an intervention
whose effect isn't known in advance. Nor can we tell whether a
learned reply memory earns its space by looking only at times it
contains something. Here we include blank lookups and ordinary cases
where the search decision doesn't change.

### R20 · Restore the caller

[Collector](collect.py) · [probe](trial.h) · [two-pass driver](twice.h)
· [generated source](evidence/caller.c). Use R15's 2,046 public ninth
turns, after eight real X01 searches replayed at their historical stops.
The ninth turn has 98,304 counts. All histories are reused. Keep the
same opening groups for training, tune and check. **Fit only on training.**

1. Run X01 with R15's word recorder. A word is the ordered sequence of
   signed history updates and ages at one tagged address. A missing
   tag or an empty word is a blank. X01 doesn't read the words to play.
   At each invocation of alpha-beta hash the count at entry and the
   public leg to choose a single slot among eligible reductions. The
   slot is fixed before we know whether the move loop will get that
   far. Record all reached slots, including the blank/nonblank mask
   on callers that contribute no intervention.
2. Restore the warm root. On this second pass, just before the caller
   takes its first count, branch if it had a selected site. Try **all**
   legal reductions at that move. Run the original caller from entry
   each time. Keep its prefix, the selected move's make, reduced
   search, retry if needed, updates, subsequent moves and return. The
   trials are uncapped. Prefix counts before the chosen child are
   identical and excluded from both prices. The **child** price ends
   after any retry. The **suffix** price continues to the caller's
   return. Suffix includes child, so never add the two together.
3. Record both scores from the caller's perspective. When the final
   child answers straddle β, run two extra tests at nominal child
   depth +1 and +2, just as in R17. Separately, when the caller answers
   straddle β, run X01 from the entry at incoming caller depth +1 and
   +2. The latter can prune before reaching this move. Both tests
   inherit the same incoming board, histories, window and caches.
   Only changes relative to X01 can earn credit. Unanimous deeper
   judgments give +1 for fixing, −1 for breaking; a split gives zero.
   A unanimous vote can itself be wrong.
4. Undo the changes using R17's first-write journal plus copies of the
   context, board and neural stack. Resume the second unmodified X01
   search under its original stop. Require the first pass's completed
   results including retry, best move, later moves and both prices
   to match their uncapped trials. Retain interrupted observations.
   Compare the two root records, search contexts and entire TT and
   evaluation cache at the end. On a hash subset compare both caches
   in full at every reset and store the move path. Also match R15's
   original record, blank count and nonempty multiset and R17's
   intersecting actions and extra child tests.

The first 63 slots each have nominal inclusion probability 1/64.
The reserved last bucket is split 256 ways for the tail. This is
deterministic hash sampling. For a site at slot 64 or later use weight
256 relative to the other sites. A caller may sit in the subtree of
another sampled caller: these prices can overlap. The budget is a sum
of local counterfactuals, not a partition of root work.

### Coverage

| Split | Callers | Sample | With word | Actions | Child disputes | Caller disputes | Both |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fit | 1,515,782 | 310,265 | 44,123 | 1,091,007 | 2,359 | 1,975 | 1,933 |
| Tune | 302,123 | 60,639 | 8,778 | 210,985 | 453 | 393 | 380 |
| Check | 603,269 | 121,600 | 17,937 | 426,080 | 951 | 811 | 789 |
| **Total** | **2,421,174** | **492,504** | **70,838** | **1,728,072** | **3,763** | **3,179** | **3,102** |

The census matched **31,479,603** opportunities. The largest reached
slot was 59. Thus every observation had the same weight. **421,666
(85.62%)** were blanks. **7,705** full-cache checks and **8,925**
intersections with R17 passed. Of 187 caller interruptions, 11 were
inside the chosen child. All remaining completed comparisons matched.

In 661 disputes the child could change but the caller could not. In
77 the reverse was true. In the other 3,102 disputes **some** change
was possible at each level, not necessarily for the same action pair.

### Why the levels disagree

[Four annotated examples](callers.pgn) · [selection](examples.py).
These are search paths, not game continuations. In check order take
the first complete full-cache example without a search null for each
case, at most one per site, trying reductions in increasing order.
These are counterfactual options, not choices selected by a model.

* **Transmitted · 769/1.** `17.Bh6` passed the first reduced test
  (121 vs β 93), failed on retry (56), and the caller returned 92.
  Unreduced it returned 130 and ended the loop. Both deeper child
  tests rejected the cutoff, but the caller tests split.
* **Indirect · 777/0.** `16...Qd8` scored 21 or 39 against β 45.
  Neither cut. In the first tree `16...Be4` later cut at 63; in the
  second the caller returned 44 after trying 15 further moves.
* **Reversal · 813/0.** `20...Nc4` went from −113 in 14 counts to
  −78 in 28, crossing β −93. The caller went from 58 counts to 28.
  Both deeper child calls voted to cut (−88, −88). Both deeper
  caller calls voted **against** (−104, −94).
* **Masked · 930/0.** A 1-count rejection of `16...Na4` left the
  caller looking for another cutoff; `16...b6` supplied it. The
  unreduced `16...Na4` cut by itself. Same caller decision, 538
  versus 101 counts from the intervention.

## R20–21 · What gets learned

[Training and scoring](fit.py) · [all optima](evidence/models.json)
· [fit](evidence/fit-score.json) · [tune](evidence/tune-score.json)
· [check](evidence/check-score.json).

Change the **price** first, then the **decision receiving credit**:

| Label | Maximize net agreements at | Constrain work through |
|---|---|---|
| CC | child | child and retry |
| CS | child | caller's return |
| PS | caller | caller's return |

All use the same examples, ordered 33-number grid and R17 exact
optimizer. Each table emits V. Compute the reduction as
`clip(R − floor((H + 4V)/2048), 0, d−2)` at effective depth d = 3…6.
R includes the check adjustment; H is X01's actual signed history
value, including the saved generation-time value when applicable.

| Program | Address besides depth | Numbers |
|---|---|---:|
| Curve | None; the same correction applies even to a blank | 4 |
| Seen | Does the address have a word? | 8 |
| History | H negative, zero, 1…143 or ≥144 | 16 |
| State | R17's frozen four-state machine S, including neutral | 16 |
| K | X01's clamped reduction, saturated at three | 16 |
| HS | One learned bit of the H bin, one learned bit of S | 16 |
| HK | One learned bit of the H bin, one learned bit of K | 16 |

K, HS and HK are PS-only controls. X01 and the original R17 joint rule
are also scored unchanged. Here **neutral can request a nonzero
adjustment**. Seen is an information control; a word can exist and
still have neutral state. No fitting of transitions this time.

In a composition, each bit splits its four possible inputs in two.
Fix symbol zero to bit zero to remove complements. We still have all
seven unordered, nontrivial partitions per input. A mask m computes
`(m >> symbol) & 1`; the H bit is the high bit of the address.
Both menus contain 49 wirings × 33¹⁶ readouts. Matching parameter
counts does not imply matching distinct policies or machine costs.

For each of 33 numbers at each joint input address, sum the changes
in **both** credits and **both** costs. For each wiring regroup those
integers by output cell. As in R17, keep the non-dominated combinations
of net credit and work after adding each cell. Choose the highest
credit with zero or negative extra fit work. Ties prefer less work,
earlier masks, then earlier output indices. A zero readout is feasible.
The independent reader verifies the entire joint cost digest and all
111 optima by computing minimum work at every exact gain, without
Pareto pruning. Neither method accounts for the interference between
multiple decisions changed together.

### Fits and transfer

The selected depth curves in order d3…6 were **CC** `[576,−96,−144,−784]`,
**CS** `[576,−16,−144,−4000]`, **PS** `[400,256,16,−576]`.
Both composition menus had a unique winning mask pair. HS chose
`[4,10]`: H in 1…143 crossed with S neutral or strong. HK chose
`[10,6]`: H zero or ≥144 crossed with K one or two. These are not
all thresholds. HS earned +63 fit caller corrections, HK +58. Each
met its suffix constraint. Both lost caller agreements on check.

Each net column below gives **child / caller** corrections vs X01,
averaged over the two horizons. The last columns are absolute extra
counts summed across the check sample. X01 used 339,219 child and
4,206,088 suffix counts. Positive work differences cost more.

| Program | Fit net | Tune net | Check net | Check child Δ | Check suffix Δ |
|---|---:|---:|---:|---:|---:|
| R17 as-is | +33 / −39 | +3 / −17 | +7 / −15 | −613 | +5,648 |
| CC curve | +54 / +4 | +14 / −1 | +15 / −11 | −338 | +3,272 |
| CC seen | +84 / −14 | +11 / −10 | +19 / −14 | +32 | +2,956 |
| CC history | +91 / +5 | +12 / −3 | +31 / −11 | +4,415 | +10,948 |
| CC state | +107 / −20 | +6 / −15 | +20 / −12 | +2,574 | +2,294 |
| CS curve | +46 / −1 | +13 / −3 | +8 / −13 | −4,844 | +1,110 |
| CS seen | +82 / −16 | +10 / −6 | +19 / −10 | +2,075 | +2,006 |
| CS history | +83 / +15 | +12 / −1 | +26 / −10 | +1,363 | +8,129 |
| CS state | +106 / −17 | +7 / −14 | +19 / −13 | +1,806 | +1,526 |
| PS curve | +32 / +37 | +14 / +6 | +10 / −4 | −908 | −1,220 |
| PS seen | +50 / +43 | +17 / +5 | +13 / −5 | −11 | +498 |
| PS history | +52 / +54 | +15 / +10 | +13 / −8 | +2,577 | +2,522 |
| PS state | +58 / +59 | +13 / −1 | +20 / −14 | +767 | +3,470 |
| PS K | +42 / +49 | +11 / +4 | +9 / −9 | +2,563 | +4,871 |
| PS HS | +45 / +63 | +5 / −2 | +3 / −12 | +4,940 | +5,699 |
| PS HK | +59 / +58 | +8 / +8 | +15 / −5 | +5,743 | +2,705 |

The PS curve was the only fitted program with a negative check suffix
delta; −0.029% [−0.128,+0.070] is inconclusive. Its child votes at
+1 and +2 fixed/broke 40/23 and 33/30 errors. Its caller votes fixed/broke
17/26 and 22/21. Among the 63 changed child cutoffs, 43 also changed
the caller. It changed 9,568 reductions and cut retries from 2,641 to
2,445. The CS state changed 14,618 reductions and cut retries to 2,121.
Of its 127 changed child cutoffs, 99 changed the caller; one more caller
changed without a child flip. The full tables include every program.

On check, the first extra caller ply gave negative net changes for all
15 programs. The second gave mixed signs. The programs share inputs,
actions and judges, so 15 negative averages aren't 15 independent
replications. This is also a change of question: the deeper caller
can null-prune, use different TT information or choose another move.
We have no independent label for whether it was right.

### Planned check contrasts

Net columns are differences per **10,000** opportunities, work columns
relative to the second program. Pointwise 95% intervals over 256
opening groups. The [tune contrasts](evidence/tune-score.json) use 128.

| First minus second | Child net | Caller net | Child work % | Suffix work % |
|---|---:|---:|---:|---:|
| CS curve − CC curve | −0.58 [−1.28,0.13] | −0.16 [−0.77,0.44] | −1.33 [−2.06,−0.60] | −0.051 [−0.114,0.012] |
| CS state − CS curve | +0.90 [−0.82,2.63] | 0.00 [−1.43,1.43] | +1.99 [0.52,3.46] | +0.010 [−0.116,0.136] |
| CS state − CS history | −0.58 [−2.14,0.99] | −0.25 [−1.61,1.12] | +0.13 [−1.23,1.50] | −0.157 [−0.303,−0.010] |
| PS curve − CS curve | +0.16 [−1.36,1.69] | +0.74 [−0.54,2.03] | +1.18 [−0.03,2.38] | −0.055 [−0.176,0.065] |
| PS HS − PS HK | −0.99 [−2.13,0.16] | −0.58 [−1.42,0.27] | −0.23 [−1.24,0.78] | +0.071 [−0.015,0.158] |

No primary credit interval excludes zero. CS state's small suffix
saving against ordinary history didn't repeat on tune (+0.057%
[−0.141,0.255]) and omits the cost of the extra memory. The old R17
rule's check figure of +8.11 child corrections per 10,000 **nonempty**
sites is not directly comparable with +0.58 [−0.75,1.90] here. Its
7 net child corrections and 15 net caller regressions occurred among
17,937 nonempty check sites, with zero impact on the 103,663 blanks.

## R22 · Charge the whole search

[Deployment](whole.py) · [two representations](match.h) ·
[driver](whole.h) · [generated probe](evidence/whole.c) ·
[root traces](evidence/roots.json.gz) · [comparisons](evidence/roots.json).

Run the eight predetermined programs on **all** eligible sites of each
restored check turn, letting their choices change the next inputs.
Also run X01 and count-jitter controls at 90,112 and 106,496. Reuse
R17's packed byte and check it against explicit owner tags and logical
states. Verify the selected correction against a fully expanded table
and the final clamped action against a separate signed division. The
research probe maintains both representations even for the controls;
its host runtime does not measure the cost of the resulting player.

At 98,304 counts record submission, score, completed depth and iteration
traces. Partial-iteration salvage can change the submission after the
last completed iteration. For a common work comparison take **X01's**
last completed level on that leg. When a policy did not finish it,
restore and restart with that depth cap and up to 393,216 counts.
Earlier iterations must agree. Use paired available cases for work
and every original submission for move changes.

For each program vs X01 compare three quantities on those same roots:

* **Child projection**: sum each isolated change of child cost up to
  X01's target iteration, with full inverse sampling weights.
* **Suffix projection**: the same sum including the caller's later moves.
* **Actual**: subtract X01's cumulative counts from the new cumulative
  counts to that iteration. No sampling weights.

Divide all three by X01's cumulative counts. The projections differ
from the local work ratios in their population, scale and denominator.
As an additional diagnostic `residual` reports actual minus projected
work on the same paired sample, child then suffix. This keeps their
covariance rather than comparing overlap of marginal intervals.
All intervals are descriptive pointwise 95% t intervals for ratios of
sums, grouping both legs of the same opening together. They condition
on the fit and don't correct for inspecting several programs.

### What happened at the root

All **5,632** initial searches and **1,226** restarts ran, with
109,250,557 eligible lookups across them. The X01 control matched R15.
Two boards had just one legal move (823/0/16 and 1021/0/17). X01
returns level 1 and one count before starting iterative deepening.
Retain both submissions in all arms but assign no level for the work
comparison. CS-history at 861/0/17 hit 393,216 at level 12 before
finishing the requested 13. Thus 509 or 510 comparable work pairs
of searches, all 256 opening groups, no earlier mate losses.

Move and score changes are out of 512. The next columns count fewer
or more completed levels than X01 and the total completed levels. The
three percentages use X01's selected level, from **88,558** sampled
sites before the iteration boundaries, restricted to comparable roots.
The two jitter controls rerun the same computation to that level.

| Arm | Move | Score | Fewer / more | Levels | Child proj. % | Suffix proj. % | Actual work % |
|---|---:|---:|---:|---:|---:|---:|---:|
| X01 | 0 | 0 | 0 / 0 | 5,916 | — | — | — |
| X01 −1/12 | 13 | 98 | 103 / 0 | 5,813 | — | — | 0 |
| X01 +1/12 | 14 | 105 | 0 / 111 | 6,027 | — | — | 0 |
| CC curve | 136 | 480 | 144 / 137 | 5,916 | +0.51 | +1.07 | +13.86 [9.82,17.90] |
| CS curve | 126 | 475 | 140 / 151 | 5,917 | +0.01 | +0.88 | +14.81 [10.10,19.52] |
| CS history | 130 | 473 | 138 / 156 | 5,938 | +0.65 | +1.58 | +10.82 [6.93,14.72] |
| CS state | 124 | 468 | 145 / 148 | 5,901 | +0.43 | +0.34 | +16.28 [11.57,20.98] |
| PS curve | 127 | 468 | 136 / 143 | 5,917 | +0.05 | −0.04 | +12.11 [8.08,16.15] |
| PS history | 126 | 469 | 147 / 141 | 5,901 | +0.59 | +0.63 | +16.18 [11.67,20.69] |
| PS HS | 131 | 476 | 148 / 135 | 5,898 | +0.93 | +0.95 | +13.64 [9.45,17.82] |
| PS HK | 131 | 464 | 125 / 151 | 5,947 | +1.18 | +0.64 | +12.82 [8.55,17.09] |

The two compositions both changed 131 X01 moves but disagreed on
104. The three curve pairs differed on 109 (CS/CC), 139 (PS/CC) and
138 (PS/CS) moves. CS state differed on 118 from CS curve, and 122
from CS history. The last comparison needed +4.46% [+0.50,+8.41]
counts to X01's target. All other between-rule work intervals included
zero. **Why do all eight apparently cost over 10% extra when they
complete about as many levels as X01?**

### Failures during deployment

An initial launch resolved the lab's older `fit.py` before the local
one and stopped at import. After fixing import order a second launch
stopped at the first forced move: the parser assumed one iteration
record per returned depth. Checked the prior R15 and R18 traces and
independently counted legal moves on both affected boards. Required
the exact forced record and zero lookups, and used actual iteration
callbacks for work. Neither failed run published a tape. Restarted
the same 512-leg design without changing any search rule or fit.

## R23 · Who got to pick the stopping point?

[Follow-up plan](R23.md) · [replay](reverse.py) · [plain X01 probe](evidence/reverse.c)
· [additional traces](evidence/reverse.json.gz) · [estimates](evidence/reverse.json).
This diagnostic was designed **after seeing R22**. Suppose two
searches are equally efficient on average, but on this position X01
finished level 12 just under the cap and the other finished only 11.
At level 12 the other search must cost more. On a position where the
roles reverse, R22 compares at level **11**, and misses the corresponding
overrun of X01. The large penalty can arise from the stopping rule.

Restore X01 where any rule finished a deeper iteration. Run once to
the deepest level needed, up to 393,216 counts. All **323** new searches
matched the overlapping iterations including jitter. One count stop
(856/1/16, X01 finished 12 of 13) removed one PS HK comparison.

Hold the numerator fixed as the experimental rule, the denominator
as X01. The first three columns use the same roots for both directions
(509 for CS history and PS HK, 510 otherwise). **Pooled** sums both
target prices before taking the ratio, giving the same root two entries
even on ties. **Common** uses the shallower completed level on each
of all 510 nonforced roots. It needs no restarts. All values in %.

| Arm | X01 picks | Rule picks | Pooled | Common |
|---|---:|---:|---:|---:|
| CC curve | +13.86 | −12.00 | +0.16 [−3.10,3.42] | −0.24 [−3.00,2.51] |
| CS curve | +14.81 | −13.12 | −0.14 [−3.82,3.53] | +0.10 [−2.87,3.06] |
| CS history | +10.82 | −14.42 | −2.82 [−6.15,0.51] | −1.94 [−4.76,0.88] |
| CS state | +16.28 | −13.25 | +0.51 [−3.11,4.13] | −0.21 [−3.14,2.72] |
| PS curve | +12.11 | −13.49 | −1.56 [−4.86,1.74] | −1.53 [−4.34,1.28] |
| PS history | +16.18 | −12.86 | +0.76 [−2.84,4.35] | +0.01 [−2.83,2.86] |
| PS HS | +13.64 | −11.79 | +0.23 [−3.04,3.50] | −1.60 [−4.28,1.09] |
| PS HK | +12.85 | −13.27 | −1.19 [−4.47,2.10] | −1.08 [−3.76,1.60] |

**The estimate reversed for all eight.** Every one-sided target
choice favored the selecting player with its interval excluding zero.
Every pooled and common-level interval included zero. Neither symmetric
comparison is fully independent of the outcomes. At the common level,
the child and suffix projections ranged from +0.06 to +1.19% and +0.06
to +1.80%, respectively. Only one of the 16 paired residual intervals
excluded zero: CS history actual minus suffix −3.74% [−6.79,−0.69].
These diagnostics do not establish which projection is more useful.

Finally, fix levels **8, 10, 12** across positions. Count at most
98,304 towards a target per search. This answers a restricted-work
question: a cap hit contributes the cap, not a guess at remaining
work. No early exclusions among the 510. Each entry gives % difference
and, after the slash, how often the experimental search hit the cap
before that level. X01 capped 0, 16 and 247 times respectively.

| Arm | Level 8 | Level 10 | Level 12 |
|---|---:|---:|---:|
| CC curve | +0.24 / 0 | +2.06 / 16 | +0.35 / 243 |
| CS curve | +0.68 / 0 | +0.60 / 10 | +0.32 / 253 |
| CS history | −1.87 / 0 | −0.32 / 13 | −0.32 / 237 |
| CS state | +0.40 / 0 | +0.90 / 22 | +0.41 / 246 |
| PS curve | +0.08 / 0 | −1.59 / 19 | −0.43 / 247 |
| PS history | −0.02 / 0 | +0.01 / 19 | +0.81 / 257 |
| PS HS | +2.12 / 0 | +1.03 / 13 | −0.06 / 246 |
| PS HK | −1.56 / 0 | −1.50 / 11 | +0.12 / 236 |

All 24 intervals include zero. Censoring is substantial at 12; at
eight, all searches actually finished the level. Treat R22 as evidence
of selection sensitivity, **not** a general 10–16% cost or a failure
of that magnitude in the learning budget.

### Decision

Keep the caller replays, blank controls and matched bypass. A change
in the target can change the program profoundly without fixing the
held-out disagreement. Before increasing model capacity, investigate
the disagreement between the two horizons and between move and caller
labels, especially on nonempty addresses. Use independently fixed
work targets or symmetric comparisons. None of these host counts
charge a 68000 lookup or say which changed submissions win games.
No nomination; X01 stays the player.

## Reading the evidence

* [Fit](evidence/fit.json.gz), [tune](evidence/tune.json.gz) and
  [check](evidence/check.json.gz) rows are `[public pair, leg, ply,
  census, samples]`. The census is Base64 over unsigned base-128
  integers (least significant group first, high bit continues).
  Each pair gives a caller entry count delta starting from −1 and
  `1` followed by the hit bits of all reached slots in order. This
  permits independent reconstruction of the sample including callers
  with no selected move.
* A sample is `[entry, slot, query, nonempty ordinal or 0, word index
  or −1, H, R, cap, at, hash low, hash high, ply, move, beta, legal,
  path, incoming depth, completion, options, child tests, caller tests]`.
  Word indices point into the corresponding R15 file. `at` is counts
  before the child; `legal` includes this move. Completion is 0 for an
  interrupted child, 1 for an interrupted caller after a completed
  child, 2 if both completed. Paths on the full-cache subset include
  the selected move and may include search nulls.
* Options are in reduction order 0…cap. Each gives `[first, final,
  child counts, caller best move, caller score, suffix counts, later
  legal moves]`. A positive reduction retries if `first ≥ beta`. Test
  vectors are empty on agreement or `[score +1, counts +1, score +2,
  counts +2]` on dispute. The deeper child counts start at the child,
  the deeper caller counts at entry.
* `models.json` stores each wiring optimum as `[net, extra work, masks,
  output indices, frontier width]`. The cost digest is over signed
  little-endian 64-bit integers in order: seen, H bin, S, K, depth,
  metric (child credit, caller credit, child work, suffix work), number.
  The per-split score files include both horizons as `[fixed, broken]`
  and breakdowns `[bin, weight, child net, caller net, extra child
  work, extra suffix work]`.
* Root records give `[pair, leg, ply, searches by arm]`. Each arm has
  the original search and, when needed, the capped-depth restart.
  Each search gives `[UCI, score, level, counts, queries, smaller,
  larger, iterations]` with iterations `[depth, score, counts, move]`.
  The R23 extension has `[pair, leg, ply, target, UCI, score, level,
  counts, iterations]`. Move integers use X01's packed representation.

### Reproduction

For a clean read use Python with NumPy, SciPy and python-chess. From
`heracles/recursive/caller` in the repository or a clean archive
extraction, keeping assertions on:

```sh
/home/corban/chessmaster/.venv/bin/python -B guard.py check.py
```

The [reader](check.py) needs no engine. It uses the sealed R17 audit's
independent DP, chess hashing and statistics. It checks the census,
intersections with earlier experiments, clocks in counts, empirical
votes and recorded costs, legal paths, optima, training and held-out
tables, compiled truth tables, root traces, work projections and
intervals. Like any reader of a search transcript it cannot regenerate
an engine score from the board and count alone.
The first clean read stopped on the packed tables: its C array parser
required an explicit size and missed `rc_first[]`. Corrected the reader
to accept implicit and explicit extents and require a unique initializer.

To replay the searches, use a fresh research checkout with the pinned
X01 engine, public R01 histories and original lab inputs through R19.
Use empty `caller/evidence/` and private `build/recursive/caller/` scratch
space. With the same guard command substitute `collect.py fit tune check`,
`fit.py`, `examples.py`, `whole.py`, `reverse.py`, `package.py collect PID ...` with the
completed research scope numbers, then `package.py DEST.zip`. The
[packager](package.py) audits a clean extraction before publication.
Scope IDs change on reproduction. Compare the decoded records. Files
in the evidence inventory are written exclusively.

### Temperature

The [launcher](guard.py) uses the [shared monitor](../control/thermal.py)
and [per-worker limiter](../cool.py), here sampling every second,
pausing at 80°C or sensor loss and resuming only after four consecutive
readings ≤77°C. During collection the laptop was also doing other
chess work. Reduced this worker's `cpu.max` from 12,000 to 7,000
microseconds per 20,000 (60% to **35% of one logical CPU**), verified
the kernel value, and [automated](limit.py) the additional limit after
preflight for later intensive scripts. The shared cap remains one CPU.

Eight experiment logs, including failed launches and the forced-move
diagnostic: 798627, 822379, 823467, 823738, 824005, 826660, 827137,
840175. Mean 71.92°C, peak 87.875°C, 16 running-to-cooling transitions
in 2,694 readings. All 154 samples ≥80°C were held. This threshold
triggers a pause, not a ceiling on temperature. Packaging and clean
verification have separate guarded scopes. No games, new opening keys,
clock stops, guest runs or access to blind data in R20–23.
