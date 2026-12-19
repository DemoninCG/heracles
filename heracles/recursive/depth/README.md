# What should a reply be worth in search depth? · R17–19

2026-12-18 · [Original question](../ORIGIN.md) · [learning a byte](../state/README.md)
· [intervention and fitting plan](R17.md) · [deployment plan](R18.md)
· [isolated changes](R19.md).

**Keep X01 as the player.** A byte of reply history learned to shift
search from depths 5–6 toward depth 3. Its decisions agreed more often
with two deeper searches, even after the program began writing its own
history. But a simple availability flag captured much of the gain. The
fit budget was exceeded on held-out X01 trees. In the 689 completed
cutoff-changing cases, including later moves **reversed the sign** of
the work change. Guest timing showed no clear saving. Playing strength
remains unmeasured.

## R17 · Ask the child search

A quiet move near the back of the queue gets a shallower first look.
If it clears the search threshold β, Heracles searches it again at
full depth. A shallow rejection may be a mistake. But searching every
such move at full depth leaves less time to find other replies. Can
the engine learn **both what to remember and how much depth to give
the move**, without paying more total child-search work on the fit set?

R15 tried to copy a hand-designed reply history C. Here we allow the
same memory cell to learn a different meaning. We judge an action by
what happens **after** the engine acts on its recommendation, including
any retry. Neither the dense nor compressed C is a training label.

### What gets replayed

[Collector](capture.py) · [branch and restore](branch.h) ·
[R15 observer](../state/words.h). Same public R01 games and opening
groups as R15. Play every prefix through X01's ninth own turn after
the opening. Reproduce the previous eight searches with their historical
stops, then fork at 98,304 counts. Maintain the R10 reply table and
observe the history **word** of signed writes and aging events for
each tag. A word begins after the last ownership change and can survive
an age even when the numerical value is zero. A mismatched tag reads
as neutral. A move with no word gets the X01 reduction in every model.

Select roughly one in eight **nonempty** words by hashing the public
leg and the ordinal of the query before the child search. The sample
includes moves on which none of the existing policies would disagree.
Match the entire R15 query multiset, blank count and X01 root return
on each of **2,046** forks. No use of game outcomes.

| Sample | Forks | Nonempty | Selected | Trials | Disputes | Interrupted | Full checks |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Fit](evidence/fit.json.gz) | 1,278 | 2,823,586 | 352,758 | 1,168,868 | 6,414 | 23 | 5,541 |
| [Tune](evidence/tune.json.gz) | 256 | 569,979 | 71,221 | 234,160 | 1,336 | 3 | 1,157 |
| [Check](evidence/check.json.gz) | 512 | 1,155,177 | 144,306 | 476,604 | 2,618 | 8 | 2,258 |

* Start just after making the legal quiet move. From this identical
  point try **each** reduction 0…d−2, where d = 3…6 is the effective
  parent depth. First search the child to d−1−reduction in the original
  null window. On a reduced success retry at d−1, retaining the first
  call's effects. Uncap these local trials. Charge all work from both
  calls. Compare the final score with β from the parent's perspective.
* Copy board including repetition history, `g_ctx` including histories
  and move buffers, and the entire lazy neural stack. Save each TT
  bucket and evaluation-cache entry on **first write** in a trial,
  even if the TT only updates a move. Undo before the next trial.
  The host word recorder is disabled in trials. On 8,956 sampled
  queries also save and compare all 2.25 MiB of caches after every
  restore. This observer is not part of the Mac player.
* Resume X01. Require the baseline trial's score and work to match
  its actual continuation on all **568,251** completed observations.
  The remaining 34 hit the count stop; retain their uncensored trials.
  Trials for nested observations can overlap; summing child work is
  a local constraint, not a partition of whole-search counts.
* Of 568,285 samples, **10,368** (1.82%) changed cutoff status somewhere
  across the 1,879,632 alternatives. For those only, also run fresh
  unreduced tests at d and d+1. These are *one and two plies deeper*
  than the nominal child. Compare an action's answers with the two
  tests. Fixing a disagreement with both earns +1; breaking agreement
  with both costs 1. Split votes cancel. When every alternative gives
  the same answer the difference is necessarily zero. Absolute false
  and missed cutoffs below are **only among disputes**. The deeper
  tests share the incoming caches and have their own horizon errors.

### Exact synthesis under a budget

[Fitter](budget.py) · [optima](evidence/fronts.json.gz) ·
[selected programs](evidence/policies.json). The R15 grammar has four
states and five input letters: shallow/deep loss, shallow/deep win,
and age. A deep update has magnitude at least 144. There are 3,680
allowed transition sets. Instead of emitting a constant for each state,
use the **state and depth together** to select a signed value V.
Neutral always emits zero. Each of the other 12 addresses has the 33
choices from R15's grid including zero, free of ordering constraints.

```
reduction = clip(R − floor((H + 4V) / 2048), 0, d−2)
```

R includes the original child check adjustment, H the actual saved
or live history input to X01's LMR. For each query compute the
corrections and extra work of **each possible number**. Pool these
pairs by binned word and depth. Reuse R15's exact merging of prefixes
with identical states under every machine. For a given machine,
collect the pairs by final state and depth. The neutral contribution
is always (0,0).

There are 3,680 × 33¹² ≈ **6.14 × 10²¹** parameter combinations,
including equivalent ones. To optimize the caller for a fixed update
rule, start at (0,0). Combine the current possibilities with the
choices for one more address. Discard any result that, for at least
as much work, offers no more corrections than another. Resolve exact
ties by the specified output order. This is valid because each
remaining address can add the same contributions to either prefix.
At the end take the largest correction count with extra work ≤0.
Choose across machines, breaking ties on work, machine ID and then
output order. Zero everywhere is always feasible. This is exact for
the **fixed training observations**. It is not a global optimization
of alpha-beta search.

Controls fit on the same examples and budget: **frozen** keeps R15's
action-trained transitions and retrains only the numbers; **last**
chooses among six last-write machines; **hit** gets a free indicator
that the word exists and chooses one number per depth. Also compare
the original **dense** C and **byte** R15 as-is, without imposing the
new budget on them. Tune and check data did not select any policy.

### What the byte learned

[Fit results](evidence/fit-score.json). The 352,758 fit observations
reduced to 26,176 distinct binned words. The widest final frontier
among the 3,680 machines had 1,145 points. Machine **3390** was alone
at the maximum. It scored +436
net corrections using 1,936,037 counts versus X01's 1,936,505. The
budget had only **468 counts (0.024%)** left. Frozen scored +425
(1,272 left), last +415 (514 left), hit +348 (5,424 left). Dense and
byte scored +144 and +61 at 77,033 and 17,236 extra counts respectively.

| Incoming state | Shallow loss | Deep loss | Shallow win | Deep win | Age | V at d3 | d4 | d5 | d6 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 2 | 3 | 1 | 1024 | −400 | −1024 | −4000 |
| 1 (neutral) | 0 | 0 | 2 | 3 | 1 | 0 | 0 | 0 | 0 |
| 2 | 2 | 1 | 2 | 3 | 1 | 1024 | −2400 | −576 | −1600 |
| 3 | 3 | 2 | 3 | 3 | 1 | 1600 | 576 | −400 | −1024 |

Each of the first five columns is the *next state*. For example, one
deep win takes the reply to state 3; a shallow loss leaves it there;
a deep loss demotes it to 2. The caller treats the four states as codes,
not centipawns. **Every active state asks for at least as much search
at depth 3 and at most as much at 5 and 6.** At depth 4 it is possible
for a recent shallow win to buy *less* depth than a loss. At each
turn the program erases the entire reply memory. Ordinary history,
countermoves and the two caches still carry information between turns.

### Held-out decisions

[Tune](evidence/tune-score.json), [check](evidence/check-score.json).
Smaller / larger reductions relative to X01. The two right-hand pairs
are missed / false cutoffs against the indicated deeper call. Net is
the mean reduction in the two error counts. Of 6,414 / 1,336 / 2,618
disputes on fit / tune / check, the judges split on 1,509 / 332 / 630.

| Tune | Smaller / larger | Counts | Retries | +1 miss / false | +2 miss / false | Net |
|---|---:|---:|---:|---:|---:|---:|
| X01 | 0 / 0 | 404,065 | 3,721 | 533 / 78 | 406 / 145 | 0 |
| Dense | 4,607 / 3,019 | 423,933 | 3,365 | 454 / 113 | 336 / 189 | 35 |
| Byte | 3,041 / 2,437 | 409,103 | 3,529 | 481 / 90 | 362 / 165 | 32 |
| Hit | 18,456 / 8,002 | 406,818 | 1,738 | 447 / 83 | 324 / 154 | 77 |
| Last | 18,689 / 7,570 | 409,707 | 1,712 | 423 / 90 | 303 / 164 | 91 |
| Frozen | 18,623 / 9,378 | 406,560 | 1,819 | 393 / 82 | 303 / 186 | 99 |
| **Joint** | **18,590 / 8,755** | **412,866** | **1,853** | **405 / 86** | **298 / 173** | **100** |

| Check | Smaller / larger | Counts | Retries | +1 miss / false | +2 miss / false | Net |
|---|---:|---:|---:|---:|---:|---:|
| X01 | 0 / 0 | 801,821 | 7,351 | 966 / 173 | 791 / 328 | 0 |
| Dense | 9,589 / 6,189 | 838,759 | 6,638 | 834 / 224 | 691 / 411 | 49 |
| Byte | 6,195 / 4,906 | 817,270 | 6,966 | 900 / 198 | 737 / 365 | 29 |
| Hit | 36,783 / 16,367 | 802,630 | 3,429 | 863 / 179 | 684 / 330 | 101 |
| Last | 37,080 / 15,439 | 807,349 | 3,377 | 828 / 197 | 664 / 363 | 103 |
| Frozen | 37,158 / 19,124 | 804,486 | 3,614 | 781 / 176 | 658 / 383 | 130 |
| **Joint** | **36,944 / 17,906** | **807,406** | **3,625** | **808 / 189** | **658 / 369** | **117** |

| Joint minus | Tune net per 10k | Tune work % | Check net per 10k | Check work % |
|---|---:|---:|---:|---:|
| **X01** | **+14.04 [8.73,19.35]** | **+2.18 [0.11,4.25]** | **+8.11 [4.83,11.39]** | **+0.70 [−1.05,2.44]** |
| Frozen | +0.14 [−2.61,2.89] | +1.55 [0.23,2.87] | −0.90 [−2.63,0.83] | +0.36 [−0.58,1.31] |
| Last | +1.26 [−0.92,3.44] | +0.77 [−0.09,1.63] | +0.97 [−0.61,2.55] | +0.01 [−0.58,0.59] |
| Hit | +3.23 [0.54,5.92] | +1.49 [0.32,2.66] | +1.11 [−0.79,3.01] | +0.60 [−0.27,1.46] |
| Dense | +9.13 [4.28,13.98] | −2.61 [−4.64,−0.58] | +4.71 [1.26,8.17] | −3.74 [−5.39,−2.09] |
| Byte | +9.55 [4.88,14.22] | +0.92 [−1.16,3.00] | +6.10 [2.72,9.48] | −1.21 [−3.00,0.59] |

Pointwise descriptive 95% t intervals, conditional on fitting. Divide
total differences by total sampled queries for net, or by the comparison
policy's total counts for work. For ratio q use the sample standard
deviation of opening totals `xᵢ − q yᵢ`, divided by the mean denominator
and √(number of openings). Group both legs and all overlapping trials
together. Tune has 128 groups, check 256, all reused public openings.

* **The new target helped.** On check, joint newly passed 432 local
  thresholds and lost 258. At +1 ply it fixed 416 errors and introduced
  274; at +2 it fixed 391 and introduced 299. Fewer misses outweighed
  more false cutoffs at both horizons. Both the correction rate and
  work improved relative to dense C.
* **The fit budget did not transfer exactly.** All four refitted
  policies spent more than X01 on both held-out samples. Halving the
  retry count does not make the more expensive first looks free.
* **The value of learning new states is unresolved.** Check intervals
  against all three refitted controls include zero on both axes.
  Frozen had 13 more corrections than joint at 2,920 fewer counts;
  even hit had 101 corrections for 809 extra counts. These are local
  comparisons; the frozen policy was not substituted for joint.

## R18 · Use the rule throughout the search

[Generator](compile_depth.py) · [standalone patch on X01](evidence/joint.patch)
· [compiled tables](evidence/joint.h) · [unpacked reference](evidence/logical.c).
Deploy only the predesignated joint optimum. Reuse the R16 byte compiler
with a 4×4 signed readout in place of its four numbers. Each of 4,096
cells represents one previous destination and one reply destination.
There are 72 possible owners: 12 previous colored pieces × six reply
types of the opposite color. Encode an active state by `3 × owner +
offset`, offset 1, 2 or 3 for states 0, 2 or 3. Zero means neutral
regardless of owner. On lookup or update, subtract the requested
owner's base modulo 256: 1…3 are hits; all other differences decode
as neutral. Discarding the owner of a neutral cell is exact because
the next write would start from neutral either way.

The learned age map simplifies to clearing the table, eliminating R16's
217-byte map. The remaining arrays total **80 bytes**: two piece maps
of 16 bytes, 16 next-state bytes and 16 signed words. The compiled C
test compared all 72 × 217 requests at four depths, all updates with
both extremes of each write class, and all age results against the
logical machine. This is exact lowering of a behavior-changing rule.

### Two different questions on the same 512 warm roots

[Deployment](deploy_depth.py) · [records](evidence/deployed.json.gz)
· [local results](evidence/deployed-score.json).

1. **What gets played?** Replay the historical searches under X01.
   From turn nine, use the new numbers on every eligible reduction;
   history writes, ordering and later opportunities now depend on
   previous choices. Require every submitted record and every emitted
   iteration to match a separate packed build. Independently check the
   tagged state against the word on every nonempty query and require
   neutral on every missing one.
2. **Does a single decision still help on this new tree?** Repeat the
   hash sample and all legal alternatives. The descendants now use the
   joint rule in *every* alternative. Only the two extra-depth tests
   switch back to X01 below the site. Compare with using X01's reduction
   at just this site, not with an observation on another tree. A shared
   ordinal need not identify the same move or board after divergence.

Of **7,727,260** queries on the new trajectory, 1,144,966 had words.
The machine reduced less at 289,384 and more at 144,748 sites relative
to X01's formula on those inputs. All **512** packed searches matched
their instrumented counterparts including iterations. Against X01's
actual roots they changed **131 moves**, 474 scores, 290 completed
depths and 487 records. The record includes all four fields.

The new sample had 142,837 sites, 473,358 alternatives, 2,556 disputes
including 606 split votes, seven count interruptions and 2,238 full
cache checks. All 142,830 completed chosen actions reproduced.

| Reduction at this site | Work | Retries | +1 miss / false | +2 miss / false | Net |
|---|---:|---:|---:|---:|---:|
| X01 | 811,920 | 7,149 | 942 / 160 | 761 / 299 | 0 |
| Joint | 800,299 | 3,687 | 811 / 174 | 657 / 340 | 90 |

Joint gave 35,969 smaller and 17,981 larger reductions, gaining 418
and losing 273 cutoffs. The advantage persisted on its own tree:
**+6.30 net corrections per 10,000 [2.92,9.68]**. Child work was
**−1.43% [−3.19,+0.33]**. The uncertainty includes extra work. As in
R17 the gain shrank at the deeper horizon (+117 to +63). These two
local analyses are neither independent replicates nor a decomposition
of the 131 submissions.

### Where the work went

[Descriptive breakdown](explain.py) · [by state and depth](evidence/detail.json).
Each pair is **net corrections / extra child counts**. This is accounting
of the selected program, without refitting any cell.

| Effective depth | Fit | Check | Deployed |
|---|---:|---:|---:|
| 3 | +419 / +268,594 | +137 / +108,587 | +118 / +99,797 |
| 4 | +61 / +11,323 | +11 / +5,405 | +14 / +4,768 |
| 5 | −14 / −93,055 | −18 / −36,880 | −13 / −38,229 |
| 6 | −30 / −187,330 | −13 / −71,527 | −29 / −77,957 |
| **Total** | **+436 / −468** | **+117 / +5,585** | **+90 / −11,621** |

Depth 3 alone contributed more than the entire net improvement on
check and after deployment. The allocator can afford some expensive
mistakes at deeper nodes to avoid many cheap mistakes at shallow ones.
Our objective assigns both mistakes equal weight. The work change is a
small difference between much larger sums.

### Linked guest

[Build and replay](guest.py) · [disk](evidence/guest-disk.json) ·
[traces and state images](evidence/guest.json.gz) · [prices](evidence/guest.json).
Link the packed patch in a private System 6 autolaunch image with R13's
serial Retro68 adapter, targeting `-m68000`. Boot on Max Plus .95,
4 MiB. R13's 16 opening pairs use the complete board prefix but **no
searches before turn nine**, unlike the preceding warm-root tests.
Search twice at 16,384 counts then once at 98,304, forcing the public
continuation in between. The third search inherits the previous two
searches' effects. Compare ticks in matched positions at the same
allowance; submissions and trees can change. Intervals group all
observations from the same opening together as above.

* All **96 JIT + six interpreter** returns and all 4,096 bytes of
  reply state per return matched the host. All six tick repeats agreed.
  The packed host reproduced the unpacked iteration traces and passed
  11/11 perft cases (16,675,186 nodes).
* **144,091** resource-fork bytes: +937 vs X01, +60 vs dense, −196
  vs R16 byte. Installed **12,800** bytes free of 819,200. The search
  context grew by 4,096 bytes vs X01, saving 8,192 vs dense. The TT
  remains 2 MiB, evaluation cache 256 KiB. Minimum sampled heap free
  435,612 and smallest unchanged stack prefix 44,232 bytes. These are
  observations, not worst-case bounds.

| Counts | Turns | Ticks | vs X01, % | Moves | vs dense, % | Moves | vs R16, % | Moves |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16,384 | 64 | 107,301 | +0.850 [−0.030,1.729] | 10 | +0.248 [−0.620,1.116] | 8 | +0.210 [−0.716,1.136] | 8 |
| 98,304 | 32 | 348,462 | +0.795 [−0.779,2.370] | 7 | +0.201 [−1.097,1.498] | 9 | +0.075 [−0.951,1.101] | 7 |

No clear guest timing advantage. Even exact child work estimates could
not be subtracted from fixed-count guest timings: each root uses up the
budget on something, and counts have different costs.

## R19 · Does one changed cutoff get through?

[Selection and replay](propagate.py) · [instrumentation](single.h) ·
[driver](continue.c) · [paired continuations](evidence/impact.json.gz)
· [results](evidence/impact.json). Return to X01's original 512 roots.
Of the 54,850 changed reductions sampled on that tree, **690** changed
the targeted child's final cutoff. Select all 690, regardless of how
the deeper calls voted. For each match a control where the child still
gives the same yes/no answer after the **same change in reduction**.
Match within the same root and depth, without replacement in query order,
nearest by work before the child and then ordinal. Keep unmatched targets.

Restore the complete warm root twice per site. Run plain X01, or change
just the one reduction after the clamp. Locate by work, verify both
parts of the child hash, ply, move, window, H, R, depth and original
action. Check the score before and after any retry and charged counts
against R17. Let the search continue with the original 98,304-count
stop and normal partial-iteration salvage. Require the unedited record
to reproduce R15. For a completed parent, log its best move, score,
work starting at the intervention and number of later legal moves tried.
A later move can make a lost cutoff irrelevant to that parent. Two
identical answers can also leave behind different histories and caches.

### What propagated

There were **585 matches** in 211 opening groups and 105 unmatched
targets. All 2,550 targeted child searches (including both sides of
every comparison) completed and matched their R17 trials. One original
parent hit the stop (836/1/17/2555). For each group below, parent + / − counts new / lost
cutoffs among completed pairs. “Again” counts isolated changes of move
that gave the same new submission when the entire rule was applied.
The last three rows partition the targets by the two local votes.

| Sites | N | Parents complete | Parent + / − | Move | Score | Depth | Any field | Again |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Targets | 690 | 689 | 360 / 186 | 61 | 352 | 200 | 367 | 27 |
| Matched targets | 585 | 584 | 335 / 131 | 51 | 300 | 169 | 314 | 22 |
| Controls | 585 | 585 | 1 / 0 | 12 | 48 | 27 | 49 | 4 |
| Both say corrected | 325 | 324 | 229 / 45 | 29 | 152 | 88 | 160 | 13 |
| Both say regressed | 208 | 208 | 71 / 92 | 14 | 113 | 63 | 115 | 7 |
| Judges split | 157 | 157 | 60 / 49 | 18 | 87 | 49 | 92 | 7 |

* On **546/689** completed targets the parent's cutoff changed (net
  +174). On the other 143 a later move also reached beta. Even one
  control changed the parent cutoff despite the original move giving
  the same yes/no answer. These are changes, not adjudicated repairs
  of the parent.
* Against the +1 judge, 335/416 fixes and 211/274 regressions changed
  the parent's cutoff. Against +2 it was 322/391 and 224/299. At the
  root, each horizon classified 38 of the 61 changed submissions as
  following a local fix and 23 as following a local regression. The
  cases need not be identical between horizons.
* Matched move-change rates **8.72% vs 2.05%**, difference **+6.67
  percentage points [3.99,9.34]** by opening. Selection on the observed
  difference in child cutoff is intentional; this is not randomized.
* Targets occurred on **364 roots**. At least one isolated target
  changed 46 distinct roots; deployment changed 96 of those 364.
  On **22** the deployed replacement equaled one from a single edit.
  Repeated moves are not proof of a common cause. The 131 total R18
  changes include 35 on roots with no sampled target.

### What was missing from the price

Among completed pairs only, sum the signed difference (edited minus
original) in counts up to the parent's return. The second column of
work is everything after the targeted child, including newly reached
siblings. Parent work starts at the intervention in both searches.

| Child result | Pairs | Child Δ | Later Δ | Parent Δ |
|---|---:|---:|---:|---:|
| New cutoff | 431 | +24,103 | −22,140 | +1,963 |
| Lost cutoff | 258 | −44,467 | +48,291 | +3,824 |
| **All completed targets** | **689** | **−20,364** | **+26,151** | **+5,787** |
| Matched controls | 585 | −44 | −116 | −160 |

New cutoffs paid back 92% of the extra child counts in avoided work.
For lost cutoffs, later moves used **109%** of the apparent saving.
This sign reversal is conditional on a change of cutoff. It cannot be
extrapolated to all queries, all siblings of an edited search, or ticks.
R17 did exactly optimize the stated child budget. That budget misses
an important consequence of the very decisions it rewards.

### Three examples

[Seven annotated positions](replies.pgn). Within each category prefer
a changed submission, then the first unused example with a complete
parent and no null move in its path. The examples illustrate mechanisms;
the tables count everything including interruptions and nulls.

* **773/0/17/307.** After `14...h5 15.Nc3`, the reduced `15...Nh6`
  returned 6 against beta 112. Full depth returned 123, as did both
  deeper calls. The isolated edit and deployment both changed Black's
  root move from `14...Nh6` to `14...h5`.
* **843/0/16/357.** Against beta −1, `16.Kc2` originally returned 23
  then 3 in 142 counts. Increasing the reduction gave −21 in six.
  Both deeper calls still cut. After 12 further moves `16.Bg5` cut
  instead. The parent now needed **157** counts. The isolated edit
  changed White's submission to `14.Rd2`; deployment kept `14.Bxd7+`.
* **805/0/16/745.** Control `16.Na4` returned −161 both ways and its
  parent returned −110 via `16.dxc5` both ways. The parent took nine
  extra counts. The final submission changed from `14.Rc1` to `14.d4`.
  Timing, state writes and downstream branches are not separated here.

### Decision

Keep the exact fitter and the ability to replay all actions, including
the retry. Before buying a stronger memory, compare its depth schedule
with a memoryless schedule on **all** eligible moves. We cannot do
that with just the nonempty sample. Include the rest of the caller's
search when pricing actions, and check how often local gains reach
the root. Neither deeper local agreement nor a changed root move
establishes an improvement in games. No nomination for tournament use.

## Reading the evidence

* The three R17 tapes and R18 `deployed.json.gz` use rows
  `[public pair, leg, post-opening ply, nonempty count, interrupted ordinals, samples]`.
  A sample starts `[ordinal, word index, H, R, cap, counts before, hash low,
  hash high, ply, encoded move, beta]`. Then come flat triples
  `[first score, final score, counts]` for reductions 0 through `cap`,
  followed by two referee triples exactly when the final answers differ.
  A positive reduction retries iff `first ≥ beta`, even when the two
  scores happen to match. R17 indexes the corresponding R15 word list.
  R18 has its own list and parallel `outputs` recording root return,
  total queries, blanks, smaller and larger reductions and iterations.
  Root returns are `[UCI, score, completed depth, counts]`.
* `fronts.json.gz` records each optimum as `[net, extra work, output
  indices, final frontier size]`. Its cell digest covers signed
  little-endian 64-bit integers in machine, active state, depth, metric
  (corrections then extra work), output-index order. The named policies
  give the actual decoded integers.
* The R19 rows give pair, leg, ply, X01 return, R18 return and pairs
  `[target, control or null]`. Each site gives ordinal, old and new
  reductions, beta, net correction, UCI path (`0000` is a search null),
  original and edited results. Each result gives a child triple, parent
  `[move, score, counts from intervention, later moves]`, root return.
  An interrupted child or parent is null. The R17 tape still contains
  the uncensored child trial. The example PGN's Round field adds the
  ordinal to pair, leg and ply. A FEN alone cannot recreate the search.

### Reproduction

From `heracles/recursive/depth` in the repository or a clean archive
extraction, use Python with python-chess, NumPy and SciPy. On this
laptop, keep assertions enabled and run under the shared guard:

```sh
python3 -B ../control/thermal.py run /home/corban/chessmaster/.venv/bin/python -B ../cool.py verify_depth.py
```

The [portable reader](verify_depth.py) checks the file inventory,
legal public histories, deterministic sample selection, remaining
work at interruptions, counterfactual scores and costs as recorded,
cluster intervals, byte tables, patch application, iteration moves,
disk manifest, guest returns, cell images and timing comparisons. It
uses R15's independent grammar reader, composes each word's suffix
maps backwards, and computes the minimum work for **every exact gain**
without Pareto pruning. It reconstructs the first optimal decoder for
all 3,686 machines plus hit. It independently matches controls and
rebuilds the 48-bit post-move keys directly from the replayed chess
positions, including search nulls. The archive can check the records;
rerunning the searches and measuring the guest require the engine.

For engine reproduction use a fresh lab with pinned X01, the full
R01–16 inputs and inventories, and R13's System 6, ROM, emulator and
Retro68 environment. Start with empty `depth/evidence/` and private
scratch space. Using the guard command above, substitute these scripts
in order: `capture.py fit tune check`, `run.py`, `propagate.py`,
`explain.py`, `pack_depth.py collect PID ...` with finished experiment
scope IDs, then `pack_depth.py DEST.zip`. The last step audits a clean
extraction before publishing. Scope metadata changes on reproduction;
compare decoded contents. Evidence writers use exclusive creation.

### Laptop limits

The four experiment scopes **737776, 749069, 768244, 779900** share the
[one-logical-CPU quota and monitor](../control/thermal.py). Freeze at
82°C or lost sensor; resume only after three consecutive readings
≤78°C. In 856 two-second readings the mean was 78.32°C and the peak
88°C. There were 68 hot pauses; all 149 samples ≥82°C were held.
The threshold triggers a pause and cannot guarantee a ceiling. After
the R17–18 peak, additionally limited the R19 scope to **12 ms per
20 ms** and verified its `cpu.max`. The [extra limiter](../cool.py)
does this inside the original guard for subsequent jobs. Packaging
and independent verification have separate guarded scopes. All runs
were serial. No new opening keys, games, clock stops or blind access.
