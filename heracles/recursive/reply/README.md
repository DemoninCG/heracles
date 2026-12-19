# Learning a quiet reply · R10–12

2026-12-18 · [Original question](../ORIGIN.md) ·
[prior findings](../control/README.md#what-to-try-next) ·
[sampling plan](R10.md) · [fitting](fit.md) · [deployment](deploy.md) ·
[horizon test](R11.md) · [compilation](R12.md).

The question is whether the move the opponent just played tells
Heracles which quiet defense to try before it runs out of search.
This is an experiment on X01, the original 3.2 search with exact
optimizations. Use the player's real prefix, including the effects
of unfinished searches, not a board restarted from FEN.

**Keep X01.** Conditioning on the last move helped find cutoffs. The
learned veto had no clear advantage over exchanging unconditionally.
The effect of one exchange sometimes reached the root but often
disappeared when the rule was active everywhere. On the other hand,
the learned rule itself could prove when a lookup was unnecessary.
The [bounded version](#r12--executing-a-learned-rule-backwards)
removed 69% of reply reads at 98,304 counts. This is an exact rewrite
of the *new* policy. These are host experiments, with no Elo estimate.

## R10 · What the player learns during a game

X01's history H remembers how often moving from one square to another
has ended the search of a node. A *cutoff* means that the player has
found a reply good enough to reject the opponent's line. There is no
need to prove which of several good replies is best. This makes the
**first** good reply valuable. It also means a move near the back of
the queue can be omitted or searched less deeply.

X01 already tries a cached move, good captures, killers, a countermove
to the exact previous move, and special quiets before ordinary quiets.
R10 asks a narrower question at the first ordinary quiet that survives
duplicate removal. A is X01's next choice. Does some B deserve A's slot?

* `C[previous destination][reply destination]` stores a signed
  16-bit value and a byte tagging **both colored pieces**. Share across
  origins intentionally, for instance two ways a knight reached c6.
  Use the piece on the previous destination after the move (including
  promotion), and the piece making the proposed reply. No root or
  null predecessor. 4,096 cells, 12,288 bytes of additional state;
  no change to X01's 2 MiB TT or 256 KiB evaluation cache.
* On **any** quiet cutoff in that context, update the winner and
  penalize previously tried quiets in X01 order, using its depth
  bonus and gravity, saturating at ±8,000. Replace a mismatched tag
  on write and start at zero. Divide C by four toward zero at the
  next search entry. X01 keeps its own arithmetic shift for H.
* Use `H + 4*C` to find the first strict winner over A in the
  remaining array. No support is exactly neutral, including on a
  tag miss. Use widened arithmetic (range ±40,000). R10 is restricted
  to non-check, non-PV, non-mate windows, effective depth 1–6.
  A learned program can veto the exchange. No second chances.
* Swap **slot priorities** while keeping the original H for each
  move. The middle partition has zero H even when its score storage
  is stale. A's H follows it to its delayed visit. Read C live.
  The pruning test always receives X01's H. This preserves its input
  calibration, not the trajectory: a later move can still be pruned.
  Separate reduction-only and combined players substitute H+4C for
  H at the original `>>11` LMR adjustment, including non-generated
  moves to which that adjustment applies. They may see a different C
  on a later visit. [Implementation](base.py) · [picker](duel.h).

**What “ordinary quiet” means here.** It is the picker stage after
special quiets, not a test that `MV_IS_TACTICAL` is false. The first
portable reader incorrectly assumed these were identical and stopped
on fit. X01's `movegen_quiet` includes rook, bishop and knight
underpromotions, even on captures. Exactly 12 fit, two tune and six
check samples involved one, all noncaptures. None changed cutoff
status, and their aggregate contributions to counts saved by always
were +5, 0 and +1. One was a matched check control. The audit now
decodes these moves explicitly. Keep the stage rule, the samples
and fitted models. The normal downstream tactical tests still apply.

The old continuation trial halved H on cold entries. The new comparison
does not reproduce that trial: besides preserving H, we change the
context, replacement, aging and decision location.

## What to teach offline

[Sampler](sample.h) · [branches](probe.c) · [collector](collect.py) ·
[fit](evidence/fit.json.gz) · [tune](evidence/tune.json.gz) ·
[check](evidence/check.json.gz). Public opening pairs 0–639 / 640–767 /
768–1023 from R01. No match results. Freeze architecture choices
before check. These are previously used public positions, not the
sealed tests. Take X01's own turns 3, 9, 16 and 24 when present.
Maintain C in shadow during the original warmups. Reproduce R01's
16,384-count move, score, depth and count before sampling.

Take up to eight completed disagreements per fork by hash, excluding
interrupted calls. Reproduce the event from the saved **root** state
before changing it. Compare the work and cutoff status of this one
exchange against normal. Remove the count limit at the intervention
to avoid censoring a slower tail. If cutoff status changes, replay
the remaining loop in original order with local forward pruning and
LMR off. Keep already searched moves, window, descendants' logic and
cache effects. If cutoff status agrees, either possible referee gives
zero difference in classification loss.

```
payoff = (normal_counts - exchanged_counts) / (normal_counts + exchanged_counts + 8)
       + [exchange agrees with referee] - [normal agrees with referee]
```

This is a proposal score. A changed cutoff can propagate the wrong
answer; shortening one tail can make the rest of the search longer.
Counts exclude the instruction cost of obtaining C. Sampling up to
eight per turn weights opportunities differently from counting all
sites in a game.

All 8,148 root forks matched. Of 723,910 eligible calls, 722,899
completed. There were **64,675 matched exchanges** (40,483 fit,
8,090 tune, 16,102 check), 3,989 extra zero-edit replays and 1,742
fuller referees. All sampled gate decisions agreed between generated
C and independent array evaluation.
Five fit, one tune and two check interventions reached or exceeded
the original root budget by the end of the exchanged tail.

## Learning a primitive, reusing it, or starting over

[Optimizer](solve.py) · [wiring search](synthesize.py) ·
[552 candidates](evidence/enumerated.json.gz) · [frozen programs](evidence/programs.json)
· [compiler](compile_reply.py) · [sources and pins](evidence/build.json).
The labels are local exchanges. H and C are **not** fitted offline.

1. Test 91 raw pairs, 60 three-input general codes, 60 ordered
   triples, 330 ordered four-input programs and 11 extensions of
   the winning ordered triple. Use opening-grouped four-fold scores
   on fit. Refit each intermediate table inside every fold. Tax each
   active raw address 1/8 including unused cells. Use integer training
   rewards (nearest 1/4096); report unrounded, untaxed payoffs.
2. For the general code, two observations pick a symbol. The symbol
   tells us which Boolean function to apply to a third observation.
   Permit four such functions including “never”. Search all 455
   dictionaries. The fitted `push,pull,gain` code has a genuine
   crossing: evidence rows 10 and 2 respectively prefer context
   columns 2 and 1, rejecting the opposite column. **No exact single
   comparison** of those two sides exists on the full truth table.
3. Separately **train** `rank[x,y] > threshold[u,v]`. The two 4×4
   tables use two-bit entries. The rank is nondecreasing on both
   evidence axes. Each of `rank>0`, `rank>1`, `rank>2` is a region
   closed toward greater evidence. There are 70 possible regions,
   described by four nonincreasing row boundaries, and 24,696 nested
   triples, including repeated and empty regions. Score the 70 regions
   once per context. In each triple, each context independently picks
   its best region or no exchange. This optimizes both tables exactly
   in this grammar. It does not impose an order on the contexts.
4. The best ordered triple uses support for B (`push`) and opposition
   to A (`pull`) to make one reusable number, compared against a
   threshold indexed by C(B)−C(A) (`gain`). Freeze that rank. **Grow**
   its consumer by letting the number of legal moves already tried
   also set the threshold. Compare relearning both tables, and
   bypassing the rank with either raw evidence code. These three
   signals are dependent; the tax can charge unattainable addresses.
5. The best jointly selected four-input wiring uses `pull` and
   proximity in H as evidence, previous attempts and game phase as
   context. The best raw pair is simpler still: veto when C(A)>0
   unless exactly two legal moves have been searched. These are
   conditional on B already winning by H+4C. No model was picked on
   the following check scores.

### Local results

[Fold](evidence/fold-scores.json) · [fit](evidence/fit-scores.json) ·
[tune](evidence/tune-scores.json) · [check](evidence/check-scores.json).
On **16,102 check disagreements**. “Recovered” and “lost” are cutoffs
the local referee finds. The last column is net counts saved out of
248,081 in the sampled tails only. Earlier/later compares numbers of
legal moves searched when both orders cut. The payoff also counts
removing or introducing a cutoff that the referee did not find.

| Program | Swaps | Earlier / later | Recovered / lost | Payoff | Saved |
|---|---:|---:|---:|---:|---:|
| Always | 16,102 | 601 / 424 | 280 / 144 | .010689 | 378 |
| Only positive C(B) | 12,514 | 516 / 334 | 273 / 137 | .010570 | 345 |
| Raw pair | 15,061 | 561 / 365 | 268 / 123 | .011267 | 107 |
| General | 12,987 | 513 / 316 | 262 / 116 | .011386 | 403 |
| Ordered / seed | 13,154 | 519 / 322 | 262 / 116 | .011434 | 444 |
| Joint | 14,357 | 532 / 345 | 253 / 110 | .011147 | −1 |
| Grow | 12,622 | 503 / 303 | 261 / 113 | .011556 | 421 |
| Matched refit | 12,606 | 500 / 295 | 261 / 111 | .011596 | 132 |
| Bypass via push | 13,783 | 538 / 353 | 275 / 135 | .010872 | 332 |
| Bypass via pull | 14,708 | 556 / 362 | 263 / 115 | .011613 | 201 |
| Sol / Astra | 14,669 | 553 / 390 | 260 / 127 | .010463 | 769 |

All six planned payoff contrasts include zero in opening-cluster
pointwise 95% intervals, conditional on training. Joint minus always
is +.000457 [−.000702,+.001617]; joint minus raw pair −.000120
[−.000918,+.000677]. Refitting both tables rather than reusing the
rank changes 340 actions, +.000039 [−.000277,+.000356]. Growth vs
direct push is +.000684 [−.000320,+.001688], vs direct pull −.000056
[−.000697,+.000584]. Direct ordered training vs the general code
changes 169 decisions, +.000048 [−.000045,+.000140].

The larger finding is about C rather than the learned veto.
Compared to no exchange, [unconditional payoff](evidence/profile.json)
was .01069 [.00738,.01400]. Of that, .00845 came from resolving
disputed cutoffs and .00224 from normalized work. Absolute savings
were just .023 counts per sample [−.237,+.284]. The normalization
credits a small common saving even if a few expensive tails absorb it.
Positive C(B) accounts for **273/280** recovered cutoffs. Discarding
the other 3,588 exchanges also removes seven losses. In this sample
the net difference in recovered minus lost cutoffs is identical.
That suggests indexing successful replies directly. It does not prove
that omitting all other exchanges is safe for a whole search.

### Independent proposals

[Prompts](ask.py) · [writers](evidence/writers/) ·
[transport retry](evidence/writers-transport/) · [menu](evidence/menu.json)
· [choices](evidence/routes/). Sol and Astra independently gave
the **same** wiring: compare the C advantage and H proximity against
a depth × already-tried threshold. They had the fixed grammar but no
examples. The two fitted sources and actions are identical; count once.
Sol's first request returned `ModelNotFoundError`; an identical request
hash succeeded on one retry. Both used the OpenAI provider.

On two presentations of the eight distinct alternatives (rotation
changes every ID), the deterministic fold score and Astra as a separate
selector chose the raw pair. Gemini Decision 2 chose unconditional
exchange twice. Jev moved from joint to the writers' wiring. The menu
showed fold and tune diagnostics, no authors. These choices are
dependent observations, not a provider ranking or a vote for promotion.

## R10 · Putting the rule in the search

[Run](deploy.py) · [driver](turns.c) · [raw turns](evidence/turns.json.gz)
· [fixed-rule checks](evidence/turns-audit.json) ·
[summary](evidence/exposure.json). Start each trajectory with X01's
actual warm state immediately before its ninth turn. Feed four recorded
plies to every arm, searching for only that same side. Thus each has its
own search state and the same board history, even if it **wanted** to
play a different move. At turn 11 cross the current rule with the whole
past. The X01 donor has a shadow C, so taking X01's past with the new
rule is a warm start too.

Count only LMR changes that survive the original clamp. E.g., a small
negative input can add a ply of reduction via arithmetic shift, but
if R is already at the depth limit it changes nothing. The scale
control uses `2*H` for that adjustment and no C. Track H independently
by from/to/ply at generation and require equality when picked, even
after an exchange or an update to the live table. Sampled fixed-policy
replays use separate builds with one warmup enable flag; no routed
decision menu or generation audit in those searches.

**First turn, identical past.** Both legs of 64 check pairs. Entries
are counts of order exchanges / actual reduction changes
over all 128 searches, followed by number of **submissions** that
changed. “Work” is total counts through d8 at the larger budget, all
128 reached, with opening-cluster 95% interval relative to X01.

| Arm | 16,384: order / LMR | Moves | 98,304: order / LMR | Moves | Work vs X01, % |
|---|---:|---:|---:|---:|---:|
| Always | 9,521 / 0 | 18 | 97,176 / 0 | 31 | +0.90 [−6.93,+8.73] |
| C in LMR | 0 / 1,232 | 3 | 0 / 32,048 | 27 | −0.58 [−3.69,+2.53] |
| Both | 9,569 / 1,184 | 20 | 98,064 / 28,634 | 31 | +0.77 [−5.90,+7.44] |
| Joint | 8,302 / 0 | 15 | 77,274 / 0 | 29 | −1.35 [−7.70,+5.00] |
| Joint + LMR | 8,458 / 1,172 | 21 | 79,047 / 29,261 | 30 | −1.14 [−7.52,+5.25] |
| 2H in LMR | 0 / 2,736 | 2 | 0 / 69,049 | 28 | −0.47 [−4.15,+3.22] |
| Raw pair | 8,784 / 0 | 17 | 85,082 / 0 | 25 | −0.91 [−7.04,+5.22] |
| General | 7,632 / 0 | 12 | 71,357 / 0 | 35 | −4.17 [−10.12,+1.78] |
| Grow | 7,383 / 0 | 12 | 71,335 / 0 | 35 | −4.03 [−10.44,+2.37] |
| Refit | 7,421 / 0 | 12 | 72,384 / 0 | 34 | −2.07 [−8.74,+4.60] |
| Sol / Astra | 8,825 / 0 | 18 | 90,277 / 0 | 27 | −1.63 [−8.54,+5.27] |

At 98,304, C in LMR alone makes 19,496 reductions smaller and 12,552
larger. Doubling H also moves about a fifth of submissions, but almost
always reduces **less** (66,581 vs 2,468). Movement alone is weak
evidence that the new information helped. The simple order + LMR
intervention changed 31 moves: 15 matched order alone, 11 LMR alone,
eight matched both and **13 matched neither**. Another 16 stayed at
X01 despite at least one component disagreeing.

**Third turn, different past.** Among changes of submission, how many
were reproduced by switching just the past or just the rule? These
columns overlap. “Neither” includes third moves. “Hidden” counts
unchanged submissions for which at least one individual swap differs.

| Arm | 16,384: changed / past / now / neither / hidden | 98,304: changed / past / now / neither / hidden |
|---|---:|---:|
| Always | 34 / 25 / 9 / 7 / 12 | 31 / 14 / 9 / 16 / 19 |
| C in LMR | 29 / 24 / 5 / 2 / 2 | 32 / 20 / 7 / 9 / 14 |
| Both | 38 / 27 / 9 / 9 / 7 | 29 / 17 / 7 / 11 / 15 |
| Joint | 32 / 23 / 8 / 8 / 10 | 34 / 24 / 5 / 9 / 16 |
| Joint + LMR | 42 / 26 / 10 / 13 / 4 | 28 / 11 / 10 / 13 / 16 |

The LMR-only arm at 16,384 is particularly revealing: three different
moves on the first turn, 29 on the third. Past alone reproduces 24
of the 29. The third positions differ from the first, so comparing
those rates alone would not isolate history. The swaps do so on the
same third positions. They are not evidence of a gain in games.

The 6,400 unmixed policy turns (including both writer labels) checked
256,581,037 picked H values. In **607,074** cases a fresh lookup would
have given a different value. Add 2,560 mixed searches. X01 matched
the earlier 16k results on all 128 first turns; separately compiled
drivers reproduced 400 turns including counts to d8. See
[turn-by-turn statistics](exposure.py) for the exact denominators.

## R11 · How much can we trust the label?

[Design](R11.md) · [replays](follow.py) · [tune](evidence/follow-tune.json.gz)
· [check](evidence/follow-check.json.gz) · [stability](evidence/survival.json)
· [repricing](evidence/repriced.json). The training referee almost
always credits whichever order finds a cutoff. On check it finds
one in 424 of 426 disputes. Rerun in both orders at the original
depth and with one and two more plies, still on the **remaining
siblings only**. The earlier part of the node could be wrong.
Reprice without refitting. When the original arms agree on cutoff
status, their *difference* in classification reward remains zero
even if the new referee disagrees with both.

| Split | Disputes | Both orders cut at d / d+1 / d+2 | Cut on all six | Orders ever disagree |
|---|---:|---:|---:|---:|
| Tune | 244 | 244 / 202 / 184 | 171 | 4 |
| Check | 426 | 423 / 355 / 349 | 309 | 8 |

**Depth matters much more than referee order.** On check, with X01
order as referee, the excess of correct over incorrect cutoff changes
from always exchanging is +136, +108, +90. Reversing the referee
order gives +140, +106, +96. On tune the corresponding figures are
+106, +62, +38 and +106, +64, +38. With two extra plies and original
order the check payoff is still .00783 [.00470,.01097] for always
and .00804 [.00497,.01111] for joint. This sensitivity analysis
prices the old decisions; it doesn't teach the program new labels.

**How does a cutoff disappear?** In 354/426 check disputes the move
given priority in the cutting branch itself cut, and the other order
never searched that move in the tail. In 342/426 the effective depth
was just one or two. The [matched analysis](effect.py) restores normal
selectivity and the original count limit. Intervene at one site and
continue to the submission. [Counts and differences](evidence/effects.json):

| Split and event | n | Changed move | Score | Depth | Any root field |
|---|---:|---:|---:|---:|---:|
| Tune, all disputes | 244 | 17 | 79 | 36 | 80 |
| Tune, matched disputes | 204 | 11 | 66 | 28 | 67 |
| Tune, controls | 204 | 2 | 6 | 2 | 6 |
| Check, all disputes | 426 | 34 | 142 | 95 | 148 |
| Check, matched disputes | 352 | 28 | 116 | 75 | 121 |
| Check, controls | 352 | 2 | 12 | 6 | 12 |

Match without replacement by depth within a fork, then nearest count
at intervention. There were 40 unmatched tune and 74 unmatched check
disputes. One unmatched check search was interrupted in the exchanged
tail; include its actual submission. The excess move-change rate for
matched disputes is +4.41 pp [+.73,+8.09] on tune and +7.39 pp
[+4.62,+10.15] on check, paired and clustered by opening. The cutoff
dispute itself is selected by the effect of treatment. This tells us
where to look for influence, not what would happen if we could cause
more such disputes.

Among those 34 isolated check switches, 18 matched all-site exchange
and 15 matched all-site joint. These are events, sometimes on the same
turn. Of the **374 distinct affected forks**, 31 had a submission
change from at least one isolated dispute, 71 differed from X01 with
all-site simple order and 58 with joint. On tune the counts were
17, 38 and 42 of 210. These are enriched samples, not deployment rates.

[Three lines in a PGN viewer](replies.pgn) · [actual returns](evidence/witnesses.json).
These are deliberately chosen witnesses with legal moves and a root
change. They show internal variations, not played games.

* **Recovered.** After `21...Nf2+ 22.Kg2 Nxg4 23.Kf3`, Black needs
  41 cp to cut. X01 tries 19 legal moves in the tail and omits
  `23...Rde8`. B has H=−17 but C=160. First, it returns 50 and cuts.
  That alone changes the original submission from `21...Nf2+` to
  `21...Nd2`. Both whole-search policies revert to `21...Nf2+`.
* **Suppressed.** After `14...Re8 15.Nb5 Rd8`, White's `16.Be5`
  cuts in 12 counts. Giving `16.Rad1` (C=301) priority costs 140
  counts, misses `Be5` and falls one cp short of 75. X01, the
  isolated exchange and all-site simple order submit three different
  rook moves. Joint matches X01.
* **Reversed.** After `21...Re8 22.a3 Qd6 23.a4`, `23...Qd7`
  returns +2 against a zero threshold. Both fuller orders cut at
  depth one and two. Neither cuts at depth three. A stable change
  of root move across the three policies can rest on a fragile label.

## R12 · Executing a learned rule backwards

[Design](R12.md) · [compiler and shadow audit](lower.py) ·
[plain diff](evidence/bounded-always.patch) ·
[learned diff](evidence/bounded-joint.patch) ·
[counts](evidence/bounds.json) · [endpoints](evidence/bounds.json.gz).
The original approximation and this rewrite are separately applicable.
For each of the two order-only programs:

1. Bound any unseen competitor by `H + 4U`, where U is a nonnegative
   upper bound on C for a previous piece and destination. Initially
   zero; update the maximum on writes. Eviction and a shrinking
   value leave the bound conservative. Division by four toward zero
   is monotone. A tag miss gives zero and is covered. If C(A) ≥ U,
   we can stop, because no remaining H beats H(A).
2. In the learned program **invert the rank table**. For each `pull`
   and threshold, compute the largest allowable H deficit, −1 for
   impossible. The threshold can be computed before B is known.
   If even an H tie would fail, skip the entire scan. Otherwise
   keep the computed limit for the final test.
3. If scanning, skip a lookup whenever H + 4U cannot strictly win.
   From the zero partition onward every H is ≤0, so stop at 4U ≤
   the best score so far. **Do not** use the learned veto to skip an
   individual candidate: a winner that will be vetoed must still
   prevent its runner-up from being selected.

The header costs 64 × 16 × 2 = 2,048 extra RAM bytes, raising the
reply memory to 14,336 bytes. Its bounds must also be updated and
aged. Joint's two 16-byte tables become a 16-byte threshold table and
32-byte signed gap table. None of these numbers is a linked code size
or disk measurement. Compare the resulting policy to R10, not X01.

At every one of **1,360,190** first-quiet decisions check the bounds,
compare to the original full scan **before** editing the array and
require identical next move and H. Match full reads, duels, exchanges,
updates and root move/score/depth/count on all 512 policy-budget-prefix
combinations. Also check every integer H gap 0–16,000 against every
possible `pull` and threshold. Only three gap limits were needed by
this learned rule: impossible, ≤127 and unrestricted.

| Rule / counts | Offers | C(A) ≥ U | Veto alone adds | Full → bounded C reads | Fewer |
|---|---:|---:|---:|---:|---:|
| Always / 16k | 83,007 | 30,672 | — | 2,804,627 → 922,293 | 67.12% |
| Always / 98k | 598,183 | 152,137 | — | 20,064,871 → 7,378,534 | 63.23% |
| Joint / 16k | 83,087 | 30,789 | 6,309 | 2,804,009 → 837,912 | 70.12% |
| Joint / 98k | 595,913 | 153,347 | 73,008 | 19,981,041 → 6,229,449 | 68.82% |

At 98k, joint's decision alone rules out 87,985 scans, including
14,977 also rejected by the memory bound. It still pays **80.6 C
reads per exchange**, plus 595,913 header reads for offers, 554,137
header comparisons on update, 92,648 increases and 128 × 1,024
additional entries to age. These are source operations. Saving
dependent loads might not pay for the new tests or code layout.
Measure the linked guest at fixed counts before investing in matches.

## Audit and reproduction

From `heracles/recursive/reply`, assertions enabled. Use Python 3.10+
with NumPy, SciPy and python-chess. **Every intensive command on this
laptop** runs through [the guard](../control/thermal.py), for example:

```sh
OPENBLAS_NUM_THREADS=1 python3 -B ../control/thermal.py run /home/corban/chessmaster/.venv/bin/python -B verify.py
python3 -B ../control/thermal.py status
```

The [portable audit](verify.py) reads the [inventory](SHA256SUMS) and
stored data independently of the engine, fitter and external providers.
It rebuilds the evidence codes, objective, fold and check contrasts,
training optima for finalists by an independent enumeration of
monotone rows, model requests, thermal transitions, legal submissions
on the forced prefixes, carryover counts, horizon comparisons,
the paths to all R11 decisions (including internal null moves),
annotated lines and query bounds. It applies each policy diff in
memory to [the pinned X01 file](evidence/X01-search.c), then applies
the two incremental diffs to their respective policies and checks
generated hashes. It cannot establish when a hash
was made or reproduce engine execution by itself. [Bundle](bundle.py)
includes the R01 root inputs and checks in a fresh temporary extraction
before writing the inventory.

**Full lab:** retain the pinned X01 and historical inputs described in
[R01](../README.md) and [R04–09](../control/README.md). Generated
sources and executables go in `../../build/recursive/reply`. Use a
new copy for regeneration: evidence outputs use exclusive creation.
The provider records are inputs; replaying a network request would
be a new experiment. Preserve both earlier inventories. Use the same
guarded prefix above on these scripts, in order:

* `collect.py fit tune`; start with `collect.py smoke` to check
  compilation. `ask.py writers` was run independently before fitting.
  One identical Sol transport retry is stored separately.
* `synthesize.py train fold fit tune`, `compile_reply.py`; `route.py`
  produced the recorded selectors' choices. `deploy.py smoke` tests
  the complete routed driver. `check.py` requires the original frozen
  build digest, then collects and scores check, checks C decisions,
  runs the trajectories and fixed-driver audit and writes the summary.
* `extend.py` runs `details.py profile`, `follow.py`, `details.py`,
  `effect.py` and `lower.py` serially. `bundle.py sources` copies the
  pinned search and generated R10/R11 drivers. `bundle.py logs PID ...`
  copies completed thermal scopes; `bundle.py PATH.zip` verifies and seals.

The 13 recorded scopes from the smoke test through analysis include
912 readings, mean 77.74°C and peak 87°C. The one-CPU guard froze
the worker 60 times after startup. All 123 readings at or above 82°C
were held. Resume needs three successive readings at or below 78°C.
The 2-second sampling and unrelated processes allow overshoot; 82°C
is a pause trigger, not a temperature ceiling. Packaging runs have
their own external logs.

**Troubleshooting record:** the first training launch stopped on import:
the new summary script originally named `measure.py` shadowed
`trials/measure.py`. Renamed it `exposure.py`, and disambiguated
`synthesize.py` and `compile_reply.py` from two older modules before
training. No model or labels were changed by this failure.
The first R12 invocation stopped before compiling the bounded player:
the host had no `patch` executable. Use `git apply` on a temporary
copy and compare the entire result instead. The pre-existing unlearned
diff matched byte for byte. Resumed at `lower.py` only. Ran `effect.py`
as additional analysis of the saved R11 outputs; the combined driver
now includes it for reproduction.

**Data keys.** Local rows start `[pair,leg,additional ply,root,eligible,
completed,samples]`. Root is `[UCI,score,depth,counts]`. A sample has
`[event,zero checked,normal,exchanged,optional referee]`; each return
is `[best packed move,score,work,legal tries,A position,B position]`,
where positions are 1-based within the tail and zero means unsearched.
The event fields are listed in [sample.h](sample.h), in serialized
order. `prior` is the previous colored piece in the high nibble.
R11 records add the original and two all-site submissions and, for
each selected sample, six local replays (depth-major, original order
first), one edited root submission, its local return or null at
interruption, FEN and root-to-event move stack. As in X01, the FEN
export writes fixed `0 1` counters. Reconstruct from the actual prefix.
In `turns`, the two budget vectors contain arms in `keys` order, each
with up to five turns: 9/10/11, past-only 11, current-only 11.
Turn columns after root are d8 count, C reads, duels, swaps, LMR
tests, smaller/larger R, H checks, stale H and C updates.
