# What if the referee makes the same mistake? · R24–25

2026-12-18 · [Proposal](../ORIGIN.md) · [R20–23](../caller/README.md)
· [R24 design](R24.md) · [R25 design](R25.md)
· [Numerical appendix](tables.md)

**The referee's own reduction reversed the short-horizon verdict.**
On check, all 15 R20–21 programs lost caller agreements against a
normal X01 search one and two plies deeper. When we canceled **just
the judge's reduction at the tested move**, all 15 gained agreements.
At three and four extra plies, 14 already gained against the ordinary
caller, while **all 15 lost** agreement with the deeper isolated move.
This is sensitivity to how we label a decision. It does not tell us
which rule plays better. Keep X01.

Training for the worse of two judges turned out to be nearly the
same problem as fitting the first. Neither the new objective nor
the learned memory showed a clear advantage on the primary deeper
comparisons. [Seven search paths](judges.pgn) show why the labels
can disagree.

## R24 · Change one thing at a time in the judge

In Heracles a late quiet move can get a shorter search. A score at
or above β earns a retry at full depth. If the final score reaches β,
the caller has found a move good enough to stop. Below β the caller
continues looking. A deeper search of the **same move** and a deeper
search of the **whole caller** answer different questions. In R20–21
every one of 15 fitted rules gained agreements with the former judge
and lost them with the latter on check.

There is also a circularity. The deeper caller may apply the very
shortcut we're trying to evaluate. A second search that spends more
counts but still doesn't examine the move carefully could reinforce a
bad reduction. Equally, an isolated deeper search that pays attention
to exactly one move could be biased in its favor.

### Sample and restoration

[Generator](replay.py) · [intervention](bridge.h) · [control](probe.h)
· [compiled source](evidence/referee.c). Reuse the public R20 sample
at 98,304 counts. In the original experiments, every possible
reduction at each sampled site was tried from the identical warm
caller entry. This identifies **every** site at which any program
in R25 could change either cutoff. All other sites have zero change
in agreement with any binary referee, even one we haven't run.
They still contribute their costs and count in the denominator.

| Split | Opportunities | Both vary | Child only | Caller only | Union |
|---|---:|---:|---:|---:|---:|
| Fit | 310,265 | 1,933 | 426 | 42 | 2,401 |
| Tune | 60,639 | 380 | 73 | 13 | 466 |
| Check | 121,600 | 789 | 162 | 22 | 973 |
| Total | 492,504 | 3,102 | 661 | 77 | 3,840 |

Run only legs with such sites. Start each by replaying eight prior
X01 searches with their actual stops. Run the ninth turn twice from
the same state, first without interventions and then with the probe.
On the second pass intercept the selected callers before they charge
their first count. Each trial restores the full board, context, neural
stack and both caches, checks the entire cache images after rollback
and removes the count cap inside the trial. The warm root, both final
caches and the search context must match the control. Recheck the
original reduction, child scores and work, caller best move and score,
later moves and suffix cost against R20. Record the path, including
search null moves, and verify the 48-bit child key independently.

**1,640** warm roots had disputes (1,012 fit, 210 tune, 418 check).
Each of the 3,840 disputed sites got the control plus five visits per
horizon: **80,640** restored trials. The 3,763 child disputes and 3,179
caller disputes reproduced both R20 horizon scores and counts. The
unprobed legs contribute to the denominators and costs as before.

### Six questions at four horizons

Take h = 1, 2, 3, 4 extra plies. Use the same threshold β and normal
X01 search in the descendants. Each row is a separate restored trial
except that C and T come from the same trial. The **target** is the
original move selected by the R20 hash, not a chosen best move.

| Judge | Rest of caller | Target if searched |
|---|---|---|
| C | Original prefix; read only the target result | Nominal child depth + h, no reduction |
| T | Finish C's caller at its original depth | Same search as C |
| P | Increase incoming depth by h | Ordinary X01, including reduction and possible retry |
| F | As P | No reduction at this move |
| J | As P | No reduction; use C's absolute requested child depth |
| U | As P but cancel **all** late move reductions here | Treated like all other moves |

Heracles can lower the incoming depth by one at depth four and up
when there is no transposition move. An original depth three can
therefore stay at three even when we ask for four. That is why J
and F can differ. P, F and J must agree through the target's order,
count offset, key and natural reduction. If P doesn't reach it, F
and J must return the identical trace record. U gets no hint about
which move to favor. It can reach a target P missed, or vice versa.
U still allows early pruning and normal reductions below this caller.

The measured decisions are always **the R20 program choices on the
original search**. We vary the referee, not the candidate. For each
program and each site compare its cutoff to X01's:

```
credit = (new_cut − old_cut) × (2 × judge_cut − 1)
```

Award +1 for a repair, −1 for a regression and zero if the program
didn't change the answer. Follow a path from child credit to caller
credit. First change the outcome being scored, keeping C as judge
(`same`). Then add subsequent moves via T. Next change the rest of
the search via J. Restore the native effective depth via F, then the
native reduction via P. These paired differences sum exactly to the
original credit gap. They depend on the chosen order. In particular
T→J bundles changes in the prefix, later siblings and whether the
target was even tried. U is a separate comparison.

### What changed the verdict?

In the 973 check disputes, one extra ply of P reached the move 718
times, reduced it 635 times and retried it 212 times. In the other
255 cases P already found a cutoff, including 21 by null move. Among
the 635 reductions, **260** additional caller cutoffs appeared after
canceling the reduction, and **13** disappeared. The corresponding
figures at four extra plies were **60 and 24** out of 499 reductions.
At +1, J requested a different depth from F 57 times. This changed
only nine caller cutoffs. Even at identical requested depth, C and
J's target result differed across β 22 times on 718 reached targets:
the prefix matters too.

Here are the two prespecified rules. CS-state learned from move votes
with R17's state and a suffix budget; PS-curve learned from caller votes
with the same budget but only one adjustment per depth. Entries are
**net agreements vs X01** on check, averaged over the two horizons.
Read them across; each is a total. The only change from F to P is
allowing the judge to reduce the target as usual.

| Rule | Extra plies | Child vs C | Caller vs C | T | J | F | P | U |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| CS-state | 1,2 | +19 | +18 | +17 | +18 | +22 | −13 | +28 |
| PS-curve | 1,2 | +10 | +5 | +5 | +8 | +10 | −4 | +9 |
| CS-state | 3,4 | −18 | −9 | −12 | +9 | +10 | +6 | +12 |
| PS-curve | 3,4 | −4 | −3 | −3 | +7 | +9 | +7 | +8 |

For CS-state at +1 alone, P credited 35 repairs and 65 regressions;
F credited 66 and 34. At +2 they were 52/48 and 56/44. Of the average
35-credit swing from P to F, **31 came from the first extra ply**.
On the same two horizons, the change from P to U was concentrated
on nonempty words: −9 to +30 net, compared with −4 to −2 on blanks.
These are strata of the same observations, not independent tests.

Paired change in net caller agreements **per 10,000 original
opportunities** on check, with 95% intervals over 256 opening groups:

| Rule | Referee contrast | +1,+2 | +3,+4 |
|---|---|---:|---:|
| CS-state | F − P | +2.88 [1.43,4.32] | +0.33 [−0.50,1.15] |
| CS-state | U − P | +3.37 [1.87,4.87] | +0.49 [−0.48,1.46] |
| PS-curve | F − P | +1.15 [0.28,2.03] | +0.16 [−0.40,0.73] |
| PS-curve | U − P | +1.07 [0.31,1.83] | +0.08 [−0.55,0.71] |

The short-horizon effect also appears without telling the judge which
move we sampled. U is a costly control: across the four depths P used
3,825,129 counts, F 3,617,331 and U 4,425,935. F could save work when
a cutoff ended the loop. **Disputes only**: these sums cannot estimate
the cost of a new player. At +3,+4 the paired referee contrasts all
include zero. And the seven stages show a different effect: at these
horizons the surrounding search (T→J) took CS-state from −12 to +9.
Simply adding depth to a move judge does not make it a caller judge.

### Three examples

[PGN](judges.pgn) · [selection](illustrate.py). Revisit the four
R20 examples, plus the first additional check path without a search
null in each of three +1 disagreement categories. These are interior
search paths. A threshold crossing is not proof of a good chess move.

* **813/0, `20...Nc4`**, R20's cost reversal. β was −93. P reduced
  the move, got −113 at +1, and ultimately returned −104 via `...Rd8`
  in 80 counts. F and U returned −78 via `...Nc4` in 50 counts.
  All four P votes were below β; all four F and U votes reached it.
* **768/0, `18.Rc1`**. β was −25. P cut exactly at −25 in 710 counts;
  F missed at −26 in 385. At +2 they exchanged sides of the threshold.
  A reduced probe and its retry can leave different state from going
  directly to full depth.
* **776/0, `16.e4`**. β was 147. Both P and F returned 144 via
  castling. U too rejected `e4`, but reached 155 via `Rf1`. Giving
  the whole move loop the same treatment can change the verdict for
  reasons outside the tested move.

## R25 · Learn against two distinct judges

[Exact optimizer](minimax.py) · [tables and all wiring optima](evidence/rules.json)
· [score calculation](score.py).

Keep the original R20 price through caller return. Maximize the
**lower** of two net agreement totals, P and U, on fit. Each judge's
total averages its +1 and +2 judgments. Use +3 and +4 for a separate
test of depth transfer. A tie in the minimum prefers higher sum,
then fewer counts, earlier masks, then earlier output indices. This
is a guarantee on two **fit totals**, not per-position agreement,
stability out of sample or strength. Include P-only and U-only fits
at the same zero-extra-work constraint.

Use the same 33 signed numbers, four depths and five of the R21
structures. A curve emits one number V per depth. History and state
each use four curves. HS and HK first learn a bit of the ordinary
history bin H. Concatenate it with a learned bit of R17 state S, or
a learned bit of X01's clamped reduction K saturated at three. All
four-state inputs have seven possible nonconstant partitions up to
complement, so each composition searches **49 × 33¹⁶** settings. K
is an available input that needs no learned memory maintained across
search nodes. A blank word decodes to the neutral state. All rules
use `clip(R − floor((history + 4V) / 2048), 0, depth−2)`.

### Two ways to prove the lower bound optimal

1. At each joint address and depth tabulate the two changes in
   agreement and the change in suffix counts for each possible V.
   Prices include even the 488,664 sites across splits where no cutoff
   varied. Sum cells by wiring. Retain separate P and U credits, never
   replace them by the average. For each exact credit pair keep the
   cheapest choice, breaking ties by the base-33 output code. Sweep
   by decreasing P then U, using a minimum-cost tree indexed by U to
   eliminate any choice beaten on both credits at no higher cost.
   Such dominance survives adding the same continuation, and a strict
   credit gain improves either the minimum or the sum. Combine this
   frontier with the next cell until the table is complete.
2. The [independent reader](audit.py) reconstructs both integer gain
   tables and prices. For each wiring, start with an upper bound for
   each judge: sum the best gain in each cell ignoring the other judge
   and the price. Express each choice as a pair of **nonnegative losses**
   from these individual maxima. To tie or beat the published floor,
   neither loss total can exceed its upper bound minus that floor.
   Compute minimum work at every exact loss pair inside this rectangle
   by adding cells backwards. Recover the best feasible floor, sum,
   work and lexicographic witness, considering both orderings of a tied
   pair of credits. The witness also proves the claimed lower bound
   attainable. No frontier sweep or dominance pruning in this proof.

The one-judge controls use the R17 single-credit solvers. Require the
P-only fits to reproduce R21, including all per-wiring front sizes and
output ties. Different objectives can yield identical programs.

### Why the second judge rarely constrained the fit

Write P* for the largest P gain possible for one wiring under budget.
The best guarantee is at most P*. If the P-only solution earns at
least P* under U as well, it already attains that upper bound.
That happened for **100 of 101** wirings. For the exception, HS masks
`[14,10]`, the P-only optimum gained 55 under P and 53 under U. Another
table at the same P gain earned 72 under U. Thus **every** wiring had
a robust optimum at P*. Only 20 of the 101 complete solutions were
identical: tie breaking often exchanged saved work for U gain.

The table shows P/U gains on the 310,265 fit examples, with the
selected robust program's extra suffix counts in the last column.
The [full optima](tables.md#fit-optima) include the other prices.

| Structure | P-only | U-only | Robust | Robust work Δ |
|---|---:|---:|---:|---:|
| Curve | 37 / 54 | 7 / 67 | 37 / 54 | −3,947 |
| History | 54 / 92 | −25 / 116 | 54 / 92 | −995 |
| State | 59 / 89 | −6 / 140 | 59 / 90 | −612 |
| HS | 63 / 78 | 2 / 144 | 63 / 80 | −324 |
| HK | 58 / 87 | −2 / 131 | 58 / 91 | −288 |

The robust curve and history were identical to P-only. HS kept masks
`[4,10]` and changed just one of sixteen numbers, −96 to +32 at
address zero and depth four. HK retained `[10,6]`. U-only chose
`[8,8]` and `[12,10]` respectively. U alone can reward a very different
program, even one with a negative P total.

After seeing the first fits we checked how many caller flips could
possibly earn positive credit. Among 1,975 caller disputes on fit,
the two short P votes both favored changing X01 **576** times. Both U
votes favored changing it **1,051** times. In 277 cases U unanimously
favored changing a decision P unanimously favored retaining; only 18
ran the other way. On check the corresponding numbers were 214 vs 411
opportunities and 106 vs 6 conflicts. At +3,+4 on check they were
327 vs 427 and 47 vs 4. The judges offer very different amounts of
possible gain on the same examples. The raw minimum implicitly gives
the more restrictive judge greater influence.

### Transfer to the deeper caller

The primary comparisons use only +3,+4 on check, per 10,000
opportunities. Prices are relative to the second rule over the
original R20 sample and exclude any cost of maintaining memory.

| Contrast | P credit | U credit | Child work % | Suffix work % |
|---|---:|---:|---:|---:|
| Robust curve − P curve | 0 (identical) | 0 | 0 | 0 |
| Robust HS − P HS | +0.25 [−0.03,0.53] | +0.25 [−0.03,0.53] | +0.23 [0.08,0.38] | +0.01 [−0.00,0.02] |
| Robust HS − robust HK | −0.25 [−1.31,0.82] | −0.41 [−1.42,0.60] | +0.14 [−0.94,1.22] | +0.07 [−0.02,0.15] |

The three extra net agreements for robust HS over P HS under each
deeper judge don't establish a gain. Against X01, robust HS got +8/+9
P/U on check and +2/0 on tune, robust HK +11/+14 and +5/+8. The
memoryless curve got +7/+8 and +9/+9. The robust rules' two deeper
check intervals vs X01 all include zero. See the [appendix](tables.md)
for fit, tune and check, including U-only and short-horizon contrasts.

### Decision

Preserve the targeted judge intervention as a diagnostic. The R20
caller loss is real under its stated measure, but at short horizons
the judge's own late move reduction largely determines the sign.
Increasing the horizon can also reverse the isolated move result.
Neither more agreement with U nor agreement with the ordinary caller
can replace playing strength. Park growth of this reply table and
the unscaled two-judge minimum. Before another fit, measure whether
the competing judgments predict the **direction** of a change at
the root under matched budgets. Use a separate outcome and include
the costs of ordinary sites. No nomination or change to X01.

## Reading and reproducing the data

* [Fit](evidence/fit.json.gz), [tune](evidence/tune.json.gz) and
  [check](evidence/check.json.gz) rows: `[pair, leg, ply, original
  submission, sites]`. Legs with no dispute have two empty lists.
  A site gives `[entry count, null allowed, path, control, horizons]`.
  Join by the first three fields of the row and entry count with
  the [R20 records](../caller/README.md#reading-the-evidence).
* Each horizon holds T, P, F, J and U visits, in that order. A visit
  is `[score, counts, best, effective depth, legal moves tried,
  reduced moves, retries, early exit, target ordinal, count offset,
  natural reduction, actual reduction, first, final, target counts]`.
  Early exit 1 is reverse futility and 2 is null move. Unreached
  targets have zeroes from the ordinal on. Negative reductions in
  T and J mean added depth. C is T's final target score and counts.
* `rules.json` stores `[P, U, extra suffix counts, masks, grid indices]`
  per wiring. Its cell digest covers signed little-endian 64-bit
  integers in H, S, K, depth, metric (P, U, extra work), grid order.
  PS, US and RS mean P-only, U-only and robust respectively.
* [Fit](evidence/fit-score.json), [tune](evidence/tune-score.json)
  and [check scores](evidence/check-score.json) store per-horizon
  arrays in +1…+4 order. The seven credit rows are child, same,
  T, J, F, P and U. `strata` gives blanks then words. Work is child
  then suffix. Disagreement A/B gives A-only cutoffs then B-only.
  `matched_target` gives C-only then J-target-only when J reached
  that move. `headroom` is a descriptive diagnostic added after seeing
  the first fits. Restrict to sites where at least one action could
  flip the caller cutoff. For each horizon pair, tabulate the credit
  for flipping it: P rows and U columns each in order −1, 0, +1.
  This ignores work and allows an independent choice at every site;
  marginal +1 totals bound the gains of any actual program.
  Paired intervals group the two legs of each opening,
  including all zero-contributing groups. They are pointwise 95%
  t intervals for ratios of sums as in R17, conditional on the fit.
  The first uses +1,+2, the second +3,+4. No adjustment for the many
  related comparisons. All positions are reused.

With assertions enabled and Python, NumPy, SciPy and python-chess,
the clean reader needs no chess engine. From `heracles/recursive/referee`
on the monitored Linux laptop:

```sh
/home/corban/chessmaster/.venv/bin/python -B ../caller/guard.py audit.py
```

To regenerate searches use a fresh working copy with the pinned X01
lab and evidence through R23. Start with empty `referee/evidence/` and
private `build/recursive/referee/` scratch space. Use the same launcher,
substituting `replay.py fit tune check`, `minimax.py`, `score.py fit tune check`,
`illustrate.py`, `tables.py`, `archive.py collect PID ...` with experiment scope numbers, then
`archive.py DEST.zip`. Compare decoded records; scope IDs vary.
The [packager](archive.py) runs the independent reader on a clean
extraction before publishing. It does not rerun engine searches.

### Thermal record

One host worker, 35% of a logical CPU after the standard preflight,
under the shared one-CPU limit. The [monitor](../caller/guard.py)
samples every second, holds the worker from 80°C or on sensor loss,
and resumes after four consecutive readings ≤77°C. Replay 849190,
optimization 860016, scoring 874052, illustrations 875135 and appendix
875488 recorded **1,905** readings, mean **70.70°C**, peak **80.5°C**.
Five running-to-cooling transitions; all seven readings ≥80°C held.
The optimizer exceeded the foreground command's 900-second wait
and finished in the same monitored scope. No duplicate launch.
Packaging and verification use separate guarded scopes. No clock
stops, games, guest runs, new opening keys, providers or blind access.
