# Heracles 3.4 · tournament research

[Design and decision rules](plan.md) · [3.3 identity and rating](../method/v33/README.md)
· [3.4 research agenda](../../../../docs/FUTURE_IDEAS.md#5-cheaper-correction-history-and-per-color-non-pawn-keys)
· [records](evidence/)

**[Heracles 3.4 is locked](final/README.md).** Use the rematched,
compiler-optimized H112 (`W112_s2-loop-p1-joined`) with its 3.4 banner.
In the [direct test against released 3.3](final/README.md#34-vs-released-33)
it scored **1,054/931/415 (63.31%), +94.8 [+84.1, +105.7] self-play Elo**
over 1,200 reversed opening pairs at cyclic 40/2. All 347,606 submissions
matched host replay. [Restore the engine](final/README.md#restore-the-engine).
The I1 and W3 games below concern earlier builds.

**Width selection:** [W2](../w2/README.md) tested the wider networks on this
frozen player. H64 subsequently beat I1 at cyclic 40/2 on Max Plus
(+24.5 [+2.7, +46.5]). The
[H96 vs H64 clock test](../w2/README.md#h96-vs-h64--cyclic-402)
was inconclusive (+14.3 [−7.4, +36.0]). **[W3 H112](../w2/extension.md#h112-vs-h64--cyclic-402)
won the width decision** after scoring 733/1,095/572 against
H64, +23.3 [+13.1, +33.6] across 1,200 reversed pairs.

**Original 3.4 campaign: I1 qualified.** Against the archived 3.3 disk
it scored **271½/512 (53.03%)**
at cyclic 40 moves in two hours on Max Plus. The paired 95% interval
cleared zero, narrowly. No illegal moves or time losses occurred.

| Independent test vs released 3.3 | Opening pairs | W/D/L | Self-play Elo | Paired 95% interval |
|:--|--:|--:|--:|--:|
| [I1 · host, 98,304 counts per move](evidence/I1.json) | 768 | 497/768/271 | +51.49 | [+39.68, +63.42] |
| [R3 · Max Plus, equal tournament clocks](evidence/R3.json) | 256 | 136/271/105 | **+21.1** | **[+1.7, +40.6]** |

The [candidate](#i1--the-combined-player) keeps 3.3's H48 network,
K90T8, ALPHARED1 and opening book. It adds two-ply continuation history
for ordering quiet moves, singular extensions, main-search-only correction
history and a 32 cp parent-score shortcut in quiescence. [Build it from
the seven-file source patch](#rebuilding-the-candidate).

The [R3 clock match](#r3--cyclic-402-on-max-plus) qualified I1 on the
emulated Macintosh Plus. Its interval leaves the size of that gain
uncertain. 3.3's 2457 FIDE-equivalent rating comes from separate
external opponents.

## What was compared

* `base` is commit `ff127dd89b762efc6fc463b621bb72fa9ae68870` on
  `method/m1`, `-DHERACLES_V33` (K90T8 + ALPHARED1). It reproduces the
  archived application resource fork and host binary byte for byte;
  HFS image metadata can differ. The clock reference is the original
  disk `1177d087…`. The [gate](evidence/gate.json) checks 11 base perfts and
  199 normalized UCI traces for each of base and full against F2 (`d2a93a8a…`).
* Fixed feature masks must include **0x04**. `full` is 0x24, i.e. 3.3
  plus pawn and continuation **correction**. The deferred quiet-move
  **ordering** history, CONTH, is a different feature. F2's +24 Elo
  estimate was an average over other settings on X01. [C1](evidence/C1.json)
  isolates the effect on the actual 3.3 player. Overlap with K90T8 is
  plausible; these different comparisons do not identify an interaction.
* Games use both colors of each public `8moves_v3` FEN. Fixed hosts get
  new processes each game (the eval cache survives `ucinewgame`); the
  switchboard has a verified full reset. Host games use the tuning
  harness's adjudication including Syzygy ≤5. Intervals use the opening
  pair as the unit. Results are pointwise, with separate openings for
  confirmation. Host and timed matches use different openings and rules.
* The [opening audit](evidence/openings.json) uses the X01 exclusion key,
  ignoring clocks, rights and en passant and folding board symmetries.
  The 34,700 public FENs give 34,698 keys. Neither duplicate involves a
  3.4 trial. No book key matches any of the 4,416 published TWIC 1622–30
  exclusions. The development, C1, I1 and reserved Mac ranges are mutually
  disjoint under this test. None of their starts occurs in the 598,016
  rows sampled for N1/N2, even under reflection. FENs cannot rule out
  earlier common positions or later transpositions.
  Fresh means unused for selection **within this campaign**. The public
  host pool also supports independent tuning and width experiments.

## Search at tournament depth

**C1.** The first 1,536 games did not establish a gain for correction
history on the released player. It won 414, drew 739 and lost 383 at
98,304 counts per move: **+7.01 self-play Elo [−5.10, +19.14]**. Even the
cheaper exact port needs about 8.3 Elo to cover its measured 68000 cost.
This misses both preconditions for R2. The 21 games at the ply limit
count as draws. Giving all 21 to one side or the other moves the point
estimate to +2.3 or +11.8.

**[F3](evidence/F3.json).** On stock 3.3, play 768 fresh pairs at
98,304 counts with [six switches](search.py). Each opening pits a set of
switches against its complement, then swaps colors. Orthogonal, balanced
16-pair blocks. The fitted effects are each for *on versus off*, averaged
over the other switches. The pair-robust 95% intervals are pointwise.
Two features qualified for a guest port. The policy rule, predicted to
be the best new idea, lost ground.

| Switch | Change | Self-play Elo | 95% interval |
|:--|:--|--:|--:|
| `CONTH` | Two-ply continuation history for quiet moves | **+23.48** | [+10.99, +35.98] |
| `SE` | Singular extension, multi-cut and negative extension | **+14.39** | [+1.90, +26.87] |
| `seehist` | Adjust quiet exchange threshold by history | +11.20 | [−1.29, +23.68] |
| `soft` | Return a quarter of reverse-futility excess | +8.90 | [−3.59, +21.39] |
| `no_null` | Veto null on a shallow upper bound below beta + 32 | −4.80 | [−17.29, +7.68] |
| `policy` | Reward the last quiet's static gain, capped ±64 | −18.48 | [−30.98, −5.99] |

The switchboard reproduced all 199 normalized searches for both 3.3
and fast CORR; each switch changed traces. A first version of `no_null`
without the 32 cp margin did nothing because the upper bound already
limits `eval`. It was replaced before games. F3 had 48.1% draws and
no caps. It does not measure interactions between two features: in
every mirror pair, a product of two switch signs is the same for both
players. A fresh direct match must decide the combination.

## Max Plus cost

[Guest record](evidence/guest.json) · [measurement](bench.py) ·
[port](correction.patch) · [correction logic](correction.h)

The 800 KiB System 6 disks use the stock Plus target, 4 MiB RAM, 2 MiB TT
and 256 KiB eval cache. Every row passed the 299 submitted move, score,
depth and count checks against its own host. Aggregate ticks/count uses
ordinary, late and second; the 51 special searches are parity checks.
The last column is a **screening estimate** using F1's 141 self-play Elo
per doubling, `141 log₂((ticks/count) / base)`. Negative cost is a saving.

| Build | Counts | Ticks | Time/count vs base | Cost at 98k |
|:--|--:|--:|--:|--:|
| 3.3, also `disabled` | 20,631,307 | 2,169,026 | 0 | 0 |
| `full` · fixed 0x24 | 20,597,493 | 2,396,374 | +10.66% | 20.61 |
| `key16` · just narrow the key | 20,597,493 | 2,398,058 | +10.74% | 20.75 |
| `fast` · exact standalone port | 20,597,493 | 2,256,111 | +4.19% | 8.34 |
| `exactq` · skip lazy Q estimates | 20,597,354 | 2,250,293 | +3.92% | 7.82 |
| `main` · no Q correction | 20,521,839 | 2,225,081 | +3.13% | 6.27 |
| `np` · fast + two non-pawn terms | 20,572,984 | 2,409,632 | +11.41% | 21.97 |
| `q32` · parent shortcut | 20,631,307 | 2,155,707 | −0.61% | −1.25 |
| `q32p` · add PST delta | 20,631,307 | 2,156,798 | −0.56% | −1.15 |
| `big10` · BIG10 seed 2 with K90T8 | 20,632,435 | 2,203,938 | +1.60% | 3.24 |
| `older-mac` · older control | 20,631,392 | 2,189,131 | +0.93% | 1.88 |
| `refresh-mac` · warm refresh | 20,695,423 | 2,177,011 | +0.06% | 0.12 |
| `f3-CONTH` · fixed 0x44 | 20,458,485 | 2,368,081 | +10.10% | 19.57 |
| `solo-CONTH` · standalone | 20,458,485 | 2,241,449 | +4.21% | 8.39 |
| `f3-SE` · fixed 0x84 | 20,514,577 | 2,249,894 | +4.32% | 8.60 |
| `solo-SE` · standalone | 20,514,577 | 2,232,146 | +3.50% | 6.99 |
| `f3-CONTH+SE` · fixed 0xc4 | 20,480,583 | 2,440,090 | +13.32% | 25.45 |
| `solo-CONTH+SE` · standalone | 20,480,583 | 2,313,451 | **+7.44%** | **14.60** |
| `tuned` · T1 search-only tune on `fast` | 20,550,310 | 2,275,656 | +5.33% | 10.56 |
| `integrated` · I1 | 20,464,511 | 2,348,734 | **+9.17%** | **17.84** |

### Continuation ordering and singular extensions

The [standalone ports](standalone.py) avoid carrying the switchboard's
unused histories. [CONTH](continuation.h) reconstructs the previous two
keys from the lazy NNUE move records only when ordering or rewarding
quiets. A null move has no such record. A promotion uses the piece placed
on the destination. It keeps the same 128 KiB of signed history and the
same collisions. The [68000 loop](continuation.S) uses 3.3's quiet-move
decoder and adds both terms before rounding. The sum fits one signed word:
`2 × ±8000 + 2 × ±8000`. If the decoder or a previous move is missing,
it uses the C partition.

SE passes the excluded move to the verification search in the upper
half of the null-permission argument. The original pruning, extension,
negative extension and multi-cut decisions are preserved. Each of the
three standalone builds reproduced all 299 fixed-mask host traces and
matched its own Mac submissions. Together they saved **126,639 ticks**
relative to the fixed mask on identical work. Both features clear the
individual price gate; 14.60 is the separate, measured package cost
translated at the same F1 exchange rate.

**Does the cheaper port still play the same moves as the reference?**
All six [individual](evidence/prices.json) and [combined](evidence/combined.json)
ports passed 199 runtime-vs-fixed searches each. A [side-by-side replay](evidence/crosscheck.json)
also matched the moves and scores for all 840 plies of four complete
games, including a C1 cap and both colors of the standalone combination.
The combined disk has 8,704 bytes free; it passed 11 host perfts, three
guest perfts and 51 interpreter checks with a 2 MiB TT, both accelerators
and 304,408 bytes of free heap in the diagnostic build.

The singular test recurses at the same ply. To check the actual stack,
[mark the extra 48 KiB](stack.py) above the System 6 heap before taking
the guest snapshot. Both builds repeated all 299 submissions and each
suite's tick total. The smallest untouched region was **34,016 bytes**
with both features, **36,676** with stock, both on the late lines.
These are observed margins on this workload, not worst-case bounds.

The [warm audit](evidence/search_audit.json) reconstructed the previous
move keys from the board after each move and checked them against the
compact representation. All 768 iteration traces and submissions matched
the fixed mask. On the 640 warm turns, continuation contributed a nonzero
term before rounding on 85.85M of 119.29M quiets (72%). Of 185,356
singular tests, 34,988 requested single and 52,297 double extensions;
49,524 returned a multi-cut, 19,398 requested a reduction and 51 were
interrupted. The verification searches used 5.94% of counts, counting
nested searches once. Both features together changed 230/640 submissions
from stock and reduced mean completed depth from 12.59 to 11.79.

### What made correction cheaper?

In `full`, the ordinary/late guest PC samples put 1.71/1.49% in pawn
key maintenance, 3.58/3.39% in correction application and 0.28/0.60%
in the inlined bonus, gravity and stores. These ranges exclude caller
overheads; their sum need not reproduce the full slowdown.

Narrowing the key alone bought nothing. `fast` moves the live 14 bits
into spare accumulator bytes, stores random words in the offboard twins
of piece-square records (the on-board padding is live), records compact
continuation destinations and narrows gravity. It avoids the general
switchboard and its unused tables. The rule learns only from non-lazy
main evaluations. The full and fast forms still apply the correction to
Q material estimates.

`fast` and `key16` reproduced every full host iteration and submission
on the 299 searches, including with key rescan assertions; `disabled`
reproduced the 3.3 application. `fast` also passed 11 host and 3 guest
perfts and 51 interpreter submissions. A diagnostic build kept both
accelerators and had **307,912 bytes** of free heap after first draw.
The regular disk has 12,288 bytes free. Dropping Q correction changes
the tree and saves only about one percentage point.

### Which correction variant should be tested deeper?

16,384 counts, 384 reversed pairs per comparison on the same openings.
The full-evaluation-only rule skips lazy Q material estimates; neither
form changes what can be learned in main search.

| Test | Challenger vs control | W/D/L | Elo | 95% interval |
|:--|:--|--:|--:|--:|
| [C3a](evidence/C3a.json) | Full evaluations only vs full CORR | 256/278/234 | +9.96 | [−7.03, +26.99] |
| [C3b](evidence/C3b.json) | Full evaluations only vs 3.3 | 248/280/240 | +3.62 | [−16.14, +23.40] |
| [C3c](evidence/C3c.json) | Main only vs full CORR | 267/238/263 | +1.81 | [−18.97, +22.60] |
| [C3d](evidence/C3d.json) | Main only vs 3.3 | 258/276/234 | +10.86 | [−8.50, +30.29] |

`main` had positive point estimates versus both controls and beat its
estimated 98k cost of 6.27 against stock. `exactq` missed its 7.82
threshold. Neither beat its controls convincingly; the distinction is
which one to test on the independent deep deck.

On 512 new pairs at 98,304 counts, [main only](evidence/D-main.json)
scored **272/543/209, +21.40 [+7.06, +35.81]** against 3.3. One cap;
either extreme gives +21.1 to +21.7. This qualifies for integration.
The deeper test was against stock, so it does not directly establish
that main-only correction beats full correction.

## Warm observations: 64 openings at 98,304 counts

[Aggregate](evidence/warm.json) · [per-opening data](evidence/warm.json.gz)
· [observer](observe.h) · [analysis](analyze.py)

Each side searched six turns, preserving its own history. Full correction
replayed the 3.3 moves. Both instrumented players matched their respective
controls on all 768 iteration traces and submissions apiece. Cold means
first turn; warm means turns 2–6.

The [access audit](evidence/activity.json) also compared the full and
standalone implementations on these warm sequences. Their per-search
fingerprints agreed over **52,631,036** reads and **2,318,991** update
events, including the indices, cell values, raw scores and bonuses.
Skipping only material estimates in Q changed 148/768 submitted moves;
no Q correction changed 282/768. Relative to stock, each of the two
stand-pat shortcuts changed 260/768 moves. Counting incorrect cutoffs
alone understates the extent of these changes.

### C2 · can history of each side's pieces predict the remaining error?

Fit on 32 starts, check on the other 32; average MSE per opening on
eligible writes. Predict `best − raw` using values at entry, including
the effects of collisions. The observations include search bounds and
are selected by the existing rule; they are not independent labels.

| Held-out MSE (cp²) | Fixed | Refit pawn + continuation | Add pieces | Replace continuation |
|:--|--:|--:|--:|--:|
| Cold | 2372.10 | 2271.29 | 2198.37 | 2257.90 |
| Warm | 3162.65 | 3053.82 | **2969.80** | 3083.46 |
| Warm, exact only | 798.66 | 662.23 | 563.60 | 605.37 |
| Warm, excluding identical-board last writers | 3155.70 | 3032.46 | 2955.97 | 3074.02 |

In 1,885,755 warm writes, the mover's/other side's key was last seen on
a *different board* 1,490,917/1,406,207 times; aliases numbered
24,074/37,390. Adding both terms reduced warm error by 84.03
[49.13, 118.93] cp², 2.75% versus refitting. Replacing continuation
increased it by 29.64 [−1.50, 60.78]. Only addition qualified for
[C4](nonpawn.h): 64 KiB of values plus an index table and ply state.
It costs **6.93%** more per count than fast, about 13.6 Elo at 98k.
The C4 disk also passed all 14 perfts and 51 special interpreter
submissions, with both accelerators and **234,802 bytes** free heap.
In [C4 games](evidence/C4.json) against fast at 16k, the extra non-pawn
terms scored 338/338/348, **−3.39 [−20.50, +13.70]**. The better
prediction did not translate to a positive point estimate, let alone
the 13.63 needed to advance.

### Q1 / Q2 · skipping the pending neural evaluation

Among 5,752,259 eligible warm visits after material and cache misses:

| Predictor | 32 cp skips / false highs | 64 cp skips / false highs |
|:--|--:|--:|
| Negated parent | 1,697,112 / 1,319 | 1,192,413 / 116 |
| Parent + tapered move delta | 1,701,506 / 815 | 1,168,179 / 42 |
| Parent + whole-board reference delta | 1,702,366 / 842 | 1,168,411 / 40 |

At 32 cp, the first two rates were 0.0777% and 0.0479% warm, 0.1088%
and 0.0562% cold. Both had ten warm misses by ≥100 cp. Rounding each
PST entry before subtraction differed by at most 2 cp from tapering
whole boards. The 19,200-byte phase table bought only 4,394 net skips
and the slightly slower guest result. Only [parent alone](quiet.h)
advances. Its beta return is not cached. Even correct predictions can
change fail-soft scores and future cache hits.

In [Q2](evidence/Q2.json), the 32 cp parent shortcut scored **210/384/174**
against stock at 98,304 counts on 384 fresh reversed pairs: **+16.30
[+0.11, +32.55]**. No caps. This narrowly clears the pointwise lower
bound, with a measured saving of 0.61% per count. It qualifies for
integration. The time saving cannot explain the equal-count result.
The result is sensitive to the statistical method. As a supplementary
check, independently swap the player labels within each opening pair,
keeping the magnitude of the pair difference fixed. The exact two-sided
tail probability is **0.056** under exchangeability. Use the registered
interval for selection and the independent matches to judge the package.

### Q3 · why do so many submissions change?

The [observer](quiet_audit.py) actually runs NNUE on a proposed skip.
This lets it vary the returned score and cache write independently.
The two endpoints reproduced every iteration and submission for stock
and Q2 over 768 searches each, including Q1's per-search prediction
counts for stock. The following [results](evidence/quiet_audit.json)
are for the 640 warm turns. Each intervention carries its own past.

| On a predicted cutoff | Different move vs 3.3 | Different move vs Q2 | Matched Q2 on its 223 changes |
|:--|--:|--:|--:|
| Clip only confirmed highs to beta | 201 | 201 | 86 |
| Force beta only on false highs | 127 | 216 | 46 |
| Suppress only the cache write | 2 | 223 | 0 |
| Always return beta, keep the true cache write | 222 | 201 | 97 |
| Q2: always return beta, omit the write | 223 | 0 | 223 |

Clipping scores even when the cutoff is correct changes more moves
than the false highs alone. Suppressing a cache write barely matters
alone, but changes **201** submissions once the result is clipped:
the next visit can skip again instead of taking an exact cache hit.
On Q2's own trees 1,244 of 1,973,978 warm skips (0.0630%) disagreed
with the immediate stand-pat test, seven by at least 100 cp. These
are effects on decisions; the experiment cannot attribute wins to any
one of them.

## Training and integer checks

[Audit and pins](evidence/data.json) · [sampling](collect.py) ·
[labels](labels.py) · [trainer patch](train.patch) · [export](train.py) ·
[rival analysis](audit.py)

From 160 starts at 98,304 counts, the sampler reproduced all **1,920**
3.3 searches (including each completed iteration). Only turns 2–6
contributed positions. No placement plus side-to-move repeated across
the five files. Hold out the final 16 starts entirely. The older files
have no game IDs; the separation there is by position, not family.

All three fine-tunes start from the archived FE 5.57M H48 network.
Each uses 458,752 common older rows plus 65,536 replacements; eight
epochs, **1,024** Adam steps. The replacements for `older` and `taper`
come from older quiet positions. For `refresh` they are uniform interior
visits (16,455), positions near the reverse-futility boundary (16,509)
and both children of close choices (32,572). Stockfish 19 d8 and
Patricia 5.1 d4 labelled *both* distributions and the check set. The
quantile map used only training labels. `taper` trains a two-endpoint
piece-square residual jointly with H48, centered within each piece and
phase. Largest exported entry: 9.81 cp.

The FE export matches the release up to the existing lane order. All
models use QA128 ×1.57 and K90T8. For each, check every lookup-table
entry and independently reconstruct every raw integer score on 4,096
held-out warm and 4,096 older boards. The [BIG10 transfer](big.py) also
checks the complete unpermuted network against the same network in 3.3's
existing order. A different network has a measurable cost even with the
same architecture. [Blend controls](blends.py) check the three PeSTO
formulas against an independent whole-board computation.

| Integer model | Warm MSE | Older MSE | Warm slope | Older slope |
|:--|--:|--:|--:|--:|
| 3.3 | 214.47 | 43.07 | .864 | .695 |
| Older continuation | 208.55 | 42.26 | .834 | .663 |
| Refresh | **165.22** | 42.17 | .780 | .664 |
| Tapered residual | 208.21 | 42.22 | .835 | .663 |
| BIG10 seed 2 | 208.93 | 42.59 | .881 | .735 |

MSE is sigmoid-space squared error ×10⁴, converting the whole deployed
score back to training cp (material is already scaled). Slope is raw
score on material through the origin where |material| ≥300 deployed cp:
415 warm and 931 older rows. At equal weight per held-out opening the
refresh reduced error by 43.09 [36.22, 49.96] versus older. The tapered
residual reduced it by 0.28 [−0.80, 1.36].

**N1d, exploratory.** After fitting neural gain, material gain and tempo
separately on the other 15 openings, the older and refreshed errors were
137.34 and 130.76. Much of the raw improvement looks like recalibration.
Among 1,035 rival pairs, 1,024 had distinct teacher labels. Awarding half
for equal scores, older/refresh/3.3 ranked these correctly 60.99% /
62.70% / 62.16%. On the 746 where both teachers agreed on a strict
order, the figures were 64.14% / 65.55% / 65.21%. These are correlated
interior decisions, sometimes selected from search bounds. No model is
picked on these diagnostics.

### Did the new training data win games?

16,384 counts, 512 reversed pairs per comparison. The first four matches
use the same openings. Each confidence interval is for its own comparison.

| Test | Challenger vs control | W/D/L | Elo | 95% interval |
|:--|:--|--:|--:|--:|
| [N1a](evidence/N1a.json) | Warm refresh vs older | 266/332/426 | **−54.74** | [−73.01, −36.75] |
| [N1b](evidence/N1b.json) | Older vs 3.3 | 293/358/373 | −27.20 | [−44.72, −9.81] |
| [N2a](evidence/N2a.json) | Tapered residual vs older | 337/352/335 | +0.68 | [−16.90, +18.26] |
| [N2b](evidence/N2b.json) | Tapered residual vs 3.3 | 302/358/364 | −21.06 | [−38.23, −4.00] |
| [N4](evidence/N4.json) | BIG10 seed 2 vs 3.3 | 355/313/356 | −0.34 | [−17.43, +16.75] |

The refresh failed its first test, so there is no direct refresh vs
3.3 match and no second refresh. The control's own loss matters: even
the older-distribution fine-tune made the shipped evaluator weaker in
this screen. The tapered residual was level with that control and lost
to stock. Neither training recipe qualified for a deep test.

The earlier BIG10 gain was against a matched retraining of FE. Transferring
the archived network to 3.3's calibration and lane order left 13,824 bytes
free on disk and cost 1.60% per count. The short match against the
released player missed the positive-point gate by one game in W−L. It
does not exclude a gain the size of the earlier +6.95 estimate.

**[N1e](evidence/tempo.json), exploratory.** Why might the refresh lose
despite a 21% drop in label error? Switch only the side to move on the
same board and average the two mover-relative raw scores. This isolates
the value the model assigns to moving first, in deployed cp. Exclude
checks and en passant. The table uses phases >6 (the five K90T8 buckets)
on 4,058 held-out search positions and 2,342 older positions. Search
statistics use 768 turns on the exposed warm trajectories at 16k.

| Model | Mean tempo, search / older | Mean depth | Last two completed scores: median / p90 absolute swing | Best move changed between iterations |
|:--|--:|--:|--:|--:|
| 3.3 | 31.36 / 32.05 | 8.84 | 7 / 22 cp | 112/768 |
| Older | 35.69 / 35.81 | 8.67 | 7 / 24 cp | 133/768 |
| Refresh | **62.32 / 46.50** | 8.43 | 11 / 39 cp | 180/768 |

The refresh roughly doubled the value of the move on search positions
and the completed iterations were less stable. It also changed the
position-dependent part of the score (34.55 cp RMS vs stock). These
observations do not isolate tempo as the cause of the loss. A future
refresh should control for tempo and compare the same network with and
without recalibration on fresh games.

### N3 · PeSTO or just a change of scale?

Each row is 512 reversed pairs at 16,384 counts, same openings. `raw` is
the stock integer NNUE score **including** material, before endgame
scaling. `scale` returns `(7 × raw + stock material) / 8`. `blend`
substitutes the entire tapered PeSTO score for that last material term.
`pst` adds only one eighth of PeSTO's positional score to `raw`.
All divisions truncate toward zero. The [checks](evidence/blends.json)
reproduced all three scores independently on 8,192 boards each.

| Test | Challenger vs control | W/D/L | Elo | 95% interval |
|:--|:--|--:|--:|--:|
| [N3a](evidence/N3a.json) | `pst` vs 3.3 | 289/390/345 | −19.02 | [−35.79, −2.34] |
| [N3b](evidence/N3b.json) | `blend` vs `scale` | 336/370/318 | +6.11 | [−11.10, +23.35] |
| [N3c](evidence/N3c.json) | `scale` vs 3.3 | 332/375/317 | +5.09 | [−11.93, +22.13] |
| [N3d](evidence/N3d.json) | `blend` vs 3.3 | 363/357/304 | **+20.04** | [+3.04, +37.14] |

Only the full blend qualified for the independent 98k screen. It beat
stock here, but the comparison with scaling alone was unresolved.
On 512 fresh pairs at 98,304 counts the [same build](evidence/D-blend.json)
scored **253/524/247, +2.04 [−12.45, +16.53]** against 3.3. Assigning
both capped draws to either player moves the estimate to +1.4 or +2.7.
This missed the lower-bound gate for an incremental Mac port. The two
samples do not establish a depth interaction.

## How a change reaches the tournament test

The short tests screen evaluator changes. Their winners face 3.3 at
98,304 counts on a different deck. The [decision rules](plan.md#n4-and-the-98k-gates)
also allow a cheaper correction variant to advance from 16k. Q2 and the
F3 search factors start at 98k because search depth has reversed some
earlier short-test results. At 98k, both a positive lower confidence
limit and a point estimate above the 68000 cost are required.

### T1 · does joint tuning beat the better separate tune?

The control U is 3.3 with **full correction** (`fast`). Each [SPSA
run](calibrate.py) used the same 384 opening pairs at 98k. Perturb gain
and tempo (A), eight search constants including correction gain (B), or
all ten (J). Verify each seat's quantized lookup checksum and settings.
Average the last 12 of 24 updates before rounding. [Replay](replay.py)
reconstructed all perturbations, iterates and [frozen settings](evidence/T1.json)
from the 2,304 training games. The first three evaluation matches below
share 256 new pairs; the last two use separate new decks.

| Challenger vs control, 98,304 counts | Pairs | W/D/L | Elo | 95% interval |
|:--|--:|--:|--:|--:|
| A · calibration vs U | 256 | 153/245/114 | +26.52 | [+4.57, +48.68] |
| B · search vs U | 256 | 152/255/105 | +31.98 | [+13.07, +51.09] |
| J · joint vs U | 256 | 155/250/107 | +32.67 | [+12.45, +53.11] |
| J vs B, directly | 384 | 187/382/199 | −5.43 | [−22.65, +11.76] |
| [Frozen B vs 3.3](evidence/D-tuned.json) | 512 | 293/508/223 | **+23.79** | **[+8.38, +39.29]** |

All three improved on U in these screens. Joint tuning failed to beat
the higher-scoring separate tune directly, so **B** advanced. Its
[fixed export](freeze.py) matched 199 runtime searches. B kept K90T8
and reduced the correction multiplier to 7/16 of its original value.
Reverse-futility slope rose from 75 to 86, razor base from 150 to 158,
null reduction base fell from 3 to 2 and lazy bases changed from 450
to 431 (main) and 479 (Q). The match tests those changes together.
Two caps against 3.3 give a sensitivity range of +23.1 to +24.5.
The tune belongs to this exact evaluator and correction policy.

### I1 · the combined player

[Selection](select_player.py) froze the [player and hashes](evidence/choice.json)
before the first I1 game. T1's search tune passed both individual criteria.
Its estimate less cost was +13.23, below the best compatible individual
estimate (+17.55 for Q2). Under the [selection rule](plan.md#i1--r3--final-selection)
that selects the combination of `CONTH`, `SE`, `main` and `q32`. None of
the new evaluators qualified. This ranking is a heuristic; T1 and the
combination have not played directly.

[I1](evidence/I1.json) measured the whole combination against stock on
768 fresh opening pairs at 98,304 counts. **497 wins, 768 draws and
271 losses** (57.36%): **+51.49 self-play Elo [+39.68, +63.42]**. The
candidate scored 283/370/115 as White and 214/398/156 as Black. The
pair counts for 0, ½, 1, 1½ and 2 points were 18/140/277/264/69. Awarding
both capped draws to either side gives +51.0 to +52.0. The estimate
clears the measured 17.84 Elo cost, qualifying the player for R3.

**Implementation checks.** The [reference](evidence/integrated.json)
uses the original 0xe4 switchboard mechanisms, rescans pawn keys, skips
Q correction and adds the same Q shortcut. It matched 199 UCI searches
and all 299 submission traces of the compact player. On [Max Plus](evidence/guest.json):

* 11 host and three guest perfts passed. The Mac matched its host's
  move, score, depth and count in 299 JIT and 51 interpreter searches.
* The installed resource fork grew from 143,218 to 148,881 bytes.
  The boot disk has **8,192 bytes free**. With both accelerators and
  the 2 MiB TT, the diagnostic build had **172,434 bytes free heap**
  after first draw. The minimum untouched stack reserve was **32,634
  bytes** on the late lines. Marking it preserved all 299 submissions
  and suite tick totals.
* Time per count increased by 7.03% on ordinary, 10.79% on late and
  8.98% on second. Aggregate speed was 523 vs 571 counts/s. These
  benchmark rates do not determine how many counts the time manager
  will spend in games.

**[I1a: interaction with the parent shortcut](evidence/parent_audit.json).**
Main-only correction leaves quiescence evaluations alone, but the
shortcut reads the **corrected** main-search score. On I1's own trees
the [observer](parent_audit.py) checked both versions of the parent at
the same 6,614,357 eligible warm visits. Computing the skipped evaluation
and restoring the cache reproduced all 768 uninstrumented searches,
including the 128 cold turns. The table covers only the 640 warm turns.

| Which parent would skip? | Visits | Stand pat below beta | By ≥100 cp |
|:--|--:|--:|--:|
| Both | 1,951,732 | 1,073 | 27 |
| Corrected only | 267,665 | 7,472 | 8 |
| Raw only | 60,545 | 276 | 1 |

The deployed rule had **8,545 false highs in 2,219,397 skips (0.3850%)**,
below Q1's 1% screen. Of those errors, 87.4% came from skips enabled by
correction. Raw parent would have had 1,349 in 2,012,277 (0.0670%) at
those same visits. The trade is fewer errors for fewer skips, and the
visited positions would also change. A direct raw-vs-corrected game
test is the way to resolve that trade. This diagnostic did not change
the frozen player.

### R3 · cyclic 40/2 on Max Plus

[Result](evidence/R3.json) · [turn log](evidence/R3.jsonl.gz) ·
[host replay](evidence/R3-stops.json) · [registered rule](plan.md#i1--r3--final-selection)

**Passed.** On all 256 reserved openings `[28000,28256)`, the candidate
won 136 games, drew 271 and lost 105. It scored **53.03% [50.24%, 55.81%]**,
or **+21.1 [+1.7, +40.6]** self-play Elo. As White it scored 78/135/43;
as Black 58/136/62. Pair totals of 0, ½, 1, 1½ and 2 points occurred
11/46/113/73/13 times. The supplementary exact two-sided sign-flip
test gives p = 0.0404. There was no sequential stop.

All 241 wins were checkmates. There were 217 draws by repetition, 34
by insufficient material, 16 under the fifty-move rule, two stalemates
and two 400-ply caps (lines 28076 and 28158). **Zero illegal moves
and zero flags.** Scoring both caps as losses and recomputing the paired
interval gives +19.7 [+0.2, +39.3]; both as wins gives +22.4 [+3.0, +42.0].

| From the guest turns | I1 | 3.3 |
|:--|--:|--:|
| Searches | 33,911 | 33,896 |
| Counts | 3,266,278,418 | 3,548,746,827 |
| Ticks charged | 368,900,239 | 369,832,324 |
| Counts per second charged | 531.2 | 575.7 |
| Mean counts per turn | 96,319 | 104,695 |
| Mean completed depth | 12.83 | 14.37 |
| Hard stops | 2,711 | 2,972 |
| Forced replies | 320 | 524 |
| 40-move credits | 680 | 681 |

The candidate used 99.75% of 3.3's charged time and searched **92.04%**
as many counts. It won despite the lower throughput and nominal depth.
The 17.84 Elo speed estimate was useful for deciding to play R3. The
difference between the two match estimates cannot isolate the cost of
speed, since the openings, time allocation and adjudication also differ.

The [clock runner](clock.py) uses the [3.3 referee](../method/v33/rt_match.py)
on 256 reversed pairs. Boot both disks anew for each game, clock scale
0.95, no book, pondering, node limit, tablebase or score adjudication.
The start counts as eight free moves each. Charge dispatch through idle;
flag at exhaustion before adding 432,000 ticks each 40 moves. The referee
takes claimable draws and caps games at 400 additional plies. Each
record contains the opening FEN and one row per turn: disk index,
remaining ticks, own moves completed, move, completed depth, counts,
search ticks, total debit, score and interrupt flag. After the debit,
read the score and search context from guest memory, checking the
actual soft/hard limits and that book and node limit are off.
[Replay](clock_audit.py) reconstructed the clocks, legality, draw claims
and results without the emulator. A separate [host replay](stops.py)
reproduced **all 67,807 moves, scores, completed depths and counts**,
including 5,683 interrupted searches. Each side retained its own search
history. The interrupt flag matters: 929 *completed* searches also ended
on a multiple of 64 counts. The guarded run peaked at 76.1 °C.

### What to test next

1. Retune search directly on the I1 feature set. T1 used full correction
   and a different search; its constants are not validated here.
2. Test the raw parent in the Q shortcut against the deployed corrected
   parent. I1a showed a concrete trade between extra evaluations and
   fewer false highs. The game effect is unknown.
3. For a new network, control the mover bonus before paying for another
   refresh. N1 lowered label error while losing games. Measure both
   the integer evaluator and its search consequences.

Use new openings for selection and timed confirmation. The R3 range
is now exposed.

## Reproduction on the research machine

Run from the repository root with the method and tuning worktrees, saved
models, teachers and Retro68 image available. The opening audit also
reads the public exact32 and approximation TWIC panels. Start with a fresh
`heracles/build/v34/`; host ledgers can resume with identical pins. Use
one P12 job at a time. Keep heavy jobs inside the temperature guard.

```bash
py=/home/corban/chessmaster/.venv/bin/python
v=heracles/review/measurement/v34
out=heracles/build/v34
export OPENBLAS_NUM_THREADS=1
small() {
  local script=$1
  shift
  powerprofilesctl launch -p power-saver -r 'Heracles 3.4' -- \
    "$py" -B heracles/recursive/caller/guard.py "$v/$script" "$@"
}
p12() {
  powerprofilesctl launch -p power-saver -r 'Heracles 3.4' -- \
    "$py" -B heracles/review/measurement/throughput/mguard.py 1200 "$out/$1.tsv" \
    "$py" -B "$v/screen.py" "$@"
}
small lab.py base full gate
small bench.py base full full:profile fast key16 main exactq disabled np q32 q32p
small verify.py fast
small warm.py
small activity.py
small quiet_audit.py
"$py" -B "$v/analyze.py" "$out/warm.json.gz" > "$out/warm.json"
p12 C1
"$py" -B "$v/evidence.py" guest warm activity quiet_audit C1
p12 data
small openings.py
"$py" -B "$v/evidence.py" openings
small blends.py
small verify.py np
small search.py gate
p12 F3
small port.py
small crosscheck.py
small search_audit.py
small verify.py solo-CONTH+SE
small stack.py base solo-CONTH+SE
"$py" -B "$v/evidence.py" prices crosscheck search_audit
p12 C3 C4 N N3 N4 Q2 deep
small bench.py big10 older-mac refresh-mac
small tempo.py
"$py" -B "$v/evidence.py" tempo
small freeze.py smoke
p12 T1 I1
small parent_audit.py
"$py" -B "$v/evidence.py" parent_audit
p12 final
"$py" -B "$v/evidence.py" guest
small replay.py --moves
```

The evidence script recomputes summaries and checks hashes before copying
ledgers. Compressed JSONL retains original row order; decompress before
checking the recorded SHA-256. Build outputs and training sets stay in
the ignored build tree. `python3 heracles/review/measurement/v34/replay.py`
checks archived game ledgers, paired estimates and cap sensitivity with
Python and NumPy alone. Add `--moves` with `python-chess` installed to
audit the clock-match move logs. The completed replay covered **24,576
evaluation games** (24,064 host and 512 Mac) and separately reconstructed
all T1 updates from 2,304 tuning games.

## Rebuilding the candidate

On the research machine use `small package.py rebuild` with the shell
function above and a fresh `heracles/build/v34/rebuild/`. This needs
the pinned release, Retro68 and System 6 image, but no labelling,
training or games. The [patch](evidence/player.patch.gz) applies to a
private export of `ff127dd8`. [package.py](package.py) checks the UCI,
the complete Mac resource fork and its installation, restores the five
HFS dates from [the build record](evidence/player.json) in a separate
`tournament.dsk`, and verifies the entire disk hash. `small package.py
verify` repeats the last step on an existing rebuild.

The independent rebuild reproduced the original UCI and application,
and `cmp` verified all 819,200 bytes of the date-restored disk against
`heracles/build/v34/integrated/mac.dsk`. Both research programs still
identify as 3.3. Use the hashes to distinguish the candidate:

| SHA-256 | File or fork |
|:--|:--|
| `6f4008af9aa93f01735254b25533a17c81c99430ffc17b4c92df67f1738ac963` | Tournament disk |
| `5706c334e5c92478ef16a346f78c30189c2b627156b587b11aea123dc207e5a7` | Mac resource fork |
| `037948d0bc6a93f93862f94f0bca6b8eba2e18f1b0bdd5ca99261208ddae77e2` | Linux UCI |

For a standalone host build, run from the repository root with the
`method/m1` commit available. Use the same flags in `HERACLES_CFLAGS`
when calling `heracles/mac/build_mac.sh` in the exported tree.

```bash
set -e -o pipefail
tree=$(mktemp -d)
git archive ff127dd89b762efc6fc463b621bb72fa9ae68870 heracles/engine heracles/mac | tar -x -C "$tree"
gzip -dc heracles/review/measurement/v34/evidence/player.patch.gz | git -C "$tree" apply -
cd "$tree/heracles/engine"
gcc -O3 -std=c99 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=32 engine_unity.c uci.c -o heracles_uci
./heracles_uci perft
```
