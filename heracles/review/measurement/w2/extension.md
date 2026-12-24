# W3 · trained H112, then conditionally H128 (2026-12-20)

**[H112 seed 2](evidence/W112_s2-loop.json) won the width decision.**
It beat the unrolled H64 at [cyclic 40/2 on Max Plus](#h112-vs-h64--cyclic-402):
**733 wins, 1,095 draws, 572 losses**, or **+23.3 self-play Elo
[+13.1, +33.6]**. H128 fit the disk but [failed the incremental
strength test](#h128-strength-at-98304-counts). The [locked 3.4 engine](../v34/final/README.md)
adds the subsequent rematching and compiler optimizations.

## Protocol

Protocol fixed before training. [W2 results](README.md) ·
[diagnostic layouts](README.md#beyond-h96). Retain the W2 I1 search,
K90T8, QA128 export, BIG20 files and order, split, trainer, 40 epochs,
hyperparameters and seeds 1 and 2. Use **seed 2** for Mac decisions;
do not pick a seed from compression, validation or game results.

1. Start H112. Compare both seeds with the frozen H96 and separately
   with H64. Go straight to **98,304 counts**: the W2 16k screens were
   poor predictors of the incremental gain. Each comparison gets 1,024
   reversed pairs on `8moves_v3` zero-based [29600,30624), balanced
   over all four seed combinations, with the W2 referee, reset and
   paired analysis. Share the starts for the two comparisons. Report
   both, regardless of outcome. No interim decisions.
2. Use the H112 cold layout (H128 packed for the next step). Preserve
   all levels, book, 2 MiB TT, 256 KiB evaluation cache and stack.
   Only exact packing and size/speed changes are permitted. Verify
   exported and installed tables, reference searches, both emulator
   cores, startup within 2,400 ticks, perft, heap >120 KiB after draw,
   stack and 299 JIT submissions. Price the trained disk's aggregate
   ticks/count on ordinary, late and second against each control using
   `141 log2(ratio)`. The earlier duplicated-lane measurements are
   estimates, not gates for a trained build.
3. Require an incremental 98k point gain **above both 12 Elo and the
   measured incremental price**. A lower 95% endpoint above both
   establishes payment; otherwise a passing estimate is provisional.
   Also require a positive lower endpoint against H64 and direct point
   gain above measured H64 cost. Only if H112 qualifies, train H128
   and test it by the same rules vs H112 and H64 on [31000,32024).
   Stop at an unqualified width. If H128 cannot fit losslessly or
   fails the gates, retain H112 for the clock decision.
4. Among qualified new widths select the highest direct 98k point
   gain over H64 minus measured cost (tie: smaller width). Compare
   that disk with the frozen H64 seed 2 unroll on Max Plus, cyclic
   40/2 under R3 rules. Use **1,200 fresh reversed pairs** on
   [33000,34200), about ±10 Elo at W2's observed paired variance.
   No early stopping. Require a positive paired 95% lower endpoint,
   no flags or illegal moves and exact replays. Otherwise H64 remains
   the benchmark. Intervals are pointwise; the clock deck is held out
   from width selection.

## Before the exports

The [start audit](evidence/panels.json) found no repeated keys within
or across these decks and W1/W2/R3. All six input hashes and the frozen
control and referee binaries match W2. For both new widths, try each
Rice center within ±16 of the median and write the shortest encoding
for that piece and lane, still with an 8-bit center. This saved 447
and 506 bytes on the H112 and H128 sizing fixtures, respectively.
The [independent decoder](table_audit.py) reproduced the same inputs.
Record the median-only stream length too for comparison with W2.

## Deployed validation

The stock trainer's `8-bit LUT` line uses a uniform weight scale of
64, a maximum activation of 63 and the original head. It is useful
for comparing training runs, but it does not evaluate the Mac model.
As a separate diagnostic, [recreate the split](holdout.c) using the
release trainer's parser, target and fixed shuffle. Only the 1,036,576
members of the validation suffix are needed, so shuffle indices, then
stream the original positions in file order. Check the split against
the H96 seed 2 logged float and 8-bit losses.

[Evaluate](holdout.py) each position with the frozen engine's
`nnue_eval_board`, including the QA128 input codebook, integer lookup
tables, K90T8 head and material term. Convert the score to White's
perspective and divide by the 1.57 export scale before applying the
trainer's sigmoid. This measures prediction error before search and
endgame rules. It does not select widths or seeds.

| [QA128 + K90T8 MSE](evidence/holdout.json) | Seed 1 | Seed 2 | Mean | Reduction vs preceding width |
|:--|--:|--:|--:|--:|
| H64 | .003969973 | .003947619 | .003958796 | — |
| H80 | .003805282 | .003824775 | .003815028 | 3.63% |
| H96 | .003664788 | .003690436 | .003677612 | 3.60% |
| H112 | .003566470 | .003581618 | .003574044 | 2.82% |
| H128 | .003506428 | .003506155 | .003506291 | 1.90% |

The reconstructed split reproduced H96 seed 2's .003551 float and
.003594 QA64 losses to the trainer's six printed decimal places.
Both seeds improved on both preceding seeds at every step. H128
reduced mean error by 11.43% relative to H64, but the last 16 lanes
gave about half the relative improvement of the first 16. This is
the training validation set, not an independent test or an estimate
of Elo.

## H112 export

[Both trained seeds](evidence/models112.json) matched all 631,024
installed table bytes of their respective Huffman controls and all
199 host search comparisons. The seed 2 score bound is close to the
28,872 mate threshold but clears it by 314 cp. It includes the maximum
material allowance for each output bucket.

| H112 | Seed 1 | Seed 2 (Mac) |
|:--|--:|--:|
| Trainer float MSE | .003443 | .003470 |
| Trainer 8-bit LUT MSE | .003484 | .003511 |
| Huffman network (bytes) | 75,980 | 76,385 |
| Median Rice network (bytes) | 66,142 | 66,287 |
| Tuned Rice network (bytes) | 65,703 | 65,845 |
| Maximum lane bound | 7,271 | 7,291 |
| Maximum K90T8 score bound (cp) | 23,072 | 28,558 |

The tuned centers saved 439 and 442 bytes. The seed 2 disk used
156,381 of 157,184 available resource-fork bytes, leaving one free
512-byte block. The full 2 MiB TT was [ready by tick 2,160](evidence/startup.json)
on both cores. No precision was dropped.

## H112 on Max Plus

[Seed 2](evidence/W112_s2-loop.json) passed all 11 host and three
guest perfts, 299 JIT searches and 51 interpreter searches. All
631,024 table bytes read from the guest matched the reference, as
did the first screen. There are 768 direct pointers and all 7,616
geometric moves use direct arithmetic. Dropping the H96 difference
bank more than offset the extra table memory: 220,568 heap bytes
remained after the first draw, up from 147,076. At least 33,216
bytes of the marked stack remained untouched during the suites.

| Search suite | H112 counts | H112 ticks | Extra time/count vs H96 | vs H64 unrolled |
|:--|--:|--:|--:|--:|
| Ordinary | 5,734,400 | 855,379 | +5.50% | +17.84% |
| Late | 8,567,801 | 1,121,470 | +4.34% | +14.15% |
| Second | 6,162,854 | 919,707 | +5.00% | +17.72% |
| **Total** | **20,465,055** | **2,896,556** | **+4.89%** | **+16.35%** |

At **423.9 counts/s**, the estimated cost is **9.71 Elo** against
H96 and **30.80** against H64. The planned 12 Elo minimum therefore
sets the incremental threshold. The H96-equivalent sizing disk had
predicted 11.50 Elo against H96. Training changes both the search
tree and which activations saturate.

Both archived headers reproduced their host binaries. The seed 2
resource fork and complete boot disk also rebuilt byte for byte.
Disk SHA-256: `c4376bd24fb7ea53dc98060c6f68445cc7861a59d0a79e5e5ddf0bfd192eb0e4`.

## H112 strength at 98,304 counts

**[H112 qualified for the next step](evidence/decision112.json), narrowly.**
The point estimate against H96 cleared 12 Elo by 0.39 and the measured
speed cost by 2.68. The lower endpoint cleared zero but neither price.
Against H64 even the lower endpoint exceeded the estimated cost.

| H112 vs | W/D/L (1,024 pairs) | Score | Self-play Elo [paired 95%] | Speed cost | Gain less cost |
|:--|--:|--:|--:|--:|--:|
| [H96](evidence/w112-H112-H96.json) | 616/889/543 | 51.78% | +12.39 [+1.12, +23.69] | 9.71 | +2.68 |
| [H64](evidence/w112-H112-H64.json) | 757/903/388 | 59.01% | +63.29 [+52.01, +74.71] | 30.80 | +32.49 |

| H112 seed : opponent seed · 256 pairs each | 1:1 | 2:1 | 1:2 | 2:2 |
|:--|--:|--:|--:|--:|
| [vs H96](evidence/w112-H112-H96.jsonl.gz) | +2.71 | −1.36 | +21.06 | +27.20 |
| [vs H64](evidence/w112-H112-H64.jsonl.gz) | +63.82 | +61.71 | +53.34 | +74.40 |

The incremental estimate depended on the H96 opponent: pooling both
H112 seeds gave +0.68 against H96 seed 1 and +24.13 against seed 2.
Each cell uses its own openings. Both H112 seeds did well against
both H64 seeds. The designated Mac pairing gave +27.20 [+3.58, +51.07]
over H96 and +74.40 [+51.22, +98.26] over H64 at fixed counts.
Scoring both 400-ply draws against H96 as losses still gives +12.05
[+0.78, +23.35]. Scoring the one cap against H64 as a loss gives
+63.12 [+51.83, +74.53]. No illegal moves or flags.

The estimated return from adding 16 lanes fell from +26.00 to +12.39.
The [exploratory change](replay.py) is **−13.61 [−29.47, +2.24]**
Elo using a delta-method interval for the two disjoint opening samples,
conditional on these players. Diminishing returns are plausible, but
the interval still includes no change. Against H64 the projected margin
after speed is nearly the same for H96 (+31.91) and H112 (+32.49).
Neither projection measures a tournament-time gain.

## H128 disk contingency

Before a decision on H112, extrapolating the H96 → H112 median-coded
growth and allowing the H112 center savings per lane suggests about
76.4–76.8 kB for seed 2. The prior packed fixture allows 75,848 bytes.
If the H128 export exceeds 75,840 bytes, [share the identical assembly
updates](port.py) between the single-view and both two-view paths. The
second view writes 256 bytes further on. Check the cost on the actual
disk. The model, book and cache sizes stay fixed.

On the [H96-equivalent fixture](evidence/ceiling-128-shared.json),
sharing saved 1,536 bytes, raising the diagnostic network budget to
77,384 bytes. All 299 searches reproduced the H96 traces and all
721,168 installed table bytes matched. Sharing added 0.17% time/count
over the [unshared layout](evidence/ceiling-128-packed.json) on the
same search tree. This measures the layout alone.

**Score bound before H128 training.** H112 seed 2 passed the W2
check with 314 cp to spare, so also bound the pawn-only head using
the fact that its lanes share a position. For either sign of the
score, drop the negative LUT contributions for an upper bound. For
each remaining lane with input `x` and nonpositive lower bound `L`,
let `m = floor(65536 × LUT[127] / (127 − L))`. Choose `b` as the
largest `65536 × LUT[clip(x)] − m × x` at `L` and all 128 activation
levels. Thus `m × x + b` bounds the scaled readout for every integer
input, including the two constant tails. Sum those lines first, then
maximize the combined input coefficients for one king and up to
eight pawns per side. Allow each view to maximize separately, round
outwards and add the full 752 cp material allowance. This remains
conservative even when piece placements are mutually incompatible.

Use the smaller of this and the W2 bound for phase zero at H128.
The [independent reader](table_audit.py) checks the certificate from
the archived input weights. All other phase bounds, the lane and
LUT checks, and the 28,872 cp limit still apply. As a cross-check
on H112, the phase-zero bounds tightened from 22,189 to 20,735 cp
for seed 1 and from 28,558 to 25,444 cp for seed 2.

## H128 export

[Both trained models](evidence/models128.json) passed the same 199
host searches and matched all 721,168 installed table bytes of their
respective Huffman references. Decoding the archived Rice streams also
reproduced direct quantization of the float inputs. Both would have
passed with the earlier W2 phase bounds alone.

| H128 | Seed 1 | Seed 2 (Mac) |
|:--|--:|--:|
| Trainer float MSE | .003382 | .003390 |
| Trainer 8-bit LUT MSE | .003417 | .003423 |
| Huffman network (bytes) | 87,396 | 87,160 |
| Median Rice network (bytes) | 76,416 | 76,705 |
| Tuned Rice network (bytes) | 75,916 | 76,208 |
| Maximum lane bound | 7,270 | 7,279 |
| Maximum K90T8 score bound (cp) | 23,071 | 23,822 |

The tuned centers saved 500 and 497 bytes. Seed 2 exceeded the old
diagnostic allowance by 360 bytes. Sharing the update routines made
room for the 76,208-byte network, retaining all 256 levels. The
production resource fork takes 155,866 bytes, leaving two free 512-byte
blocks on the 800 KiB disk. The model grew by 10,363 bytes from H112,
but the complete fork shrank by 515 bytes.

## H128 on Max Plus

[Seed 2](evidence/W128_s2-loop.json) published the full 2 MiB TT
[by tick 2,280](evidence/startup.json) on both cores, one sample before
the deadline. After first draw 134,762 heap bytes remained, just
11,882 above the minimum. At least 33,728 bytes of the marked stack
were untouched. All 768 direct pointers checked out; all 7,616 move
paths use direct arithmetic. The 721,168 guest table bytes matched
the Huffman reference and the first screen matched I1. All 11 host
and three guest perfts, 299 JIT and 51 interpreter searches passed.

| Search suite | H128 counts | H128 ticks | Extra time/count vs H112 | vs H64 unrolled |
|:--|--:|--:|--:|--:|
| Ordinary | 5,734,400 | 929,619 | +8.68% | +28.06% |
| Late | 8,567,801 | 1,210,107 | +7.90% | +23.18% |
| Second | 6,161,285 | 996,897 | +8.42% | +27.63% |
| **Total** | **20,463,486** | **3,136,623** | **+8.30%** | **+26.00%** |

At **391.4 counts/s** the incremental speed cost is **16.21 Elo**,
which exceeds the 12 Elo minimum. The estimated cost vs H64 is
**47.01 Elo**. To win selection H128 must qualify against H112 and
beat H112's projected +32.49 margin over H64, requiring a direct
point gain above about 79.50 Elo.

Restoring the source and the two archived headers reproduced both
host executables. The Mac build uses `-Os` in addition to the
frozen flags. The resource fork and complete disk rebuilt byte for
byte. Disk SHA-256:
`b7d6dc0215b4dd590dc613ac9dfc01fd16126b471abe9eb2851f55c561c2697c`.

## H128 strength at 98,304 counts

**[H128 failed the incremental test.](evidence/decision128.json)**
Its +4.24 point estimate fell short of both 12 Elo and the 16.21
Elo speed cost. Even the upper endpoint (+15.11) was below that
estimated cost. Scoring its single capped draw against H112 as a
win gives +4.41 [−6.45, +15.28]. There were no caps against H64
and neither comparison had a flag or illegal move.

| H128 vs | W/D/L (1,024 pairs) | Score | Self-play Elo [paired 95%] | Speed cost | Gain less cost |
|:--|--:|--:|--:|--:|--:|
| [H112](evidence/w128-H128-H112.json) | 572/929/547 | 50.61% | +4.24 [−6.62, +15.11] | 16.21 | −11.97 |
| [H64](evidence/w128-H128-H64.json) | 822/853/373 | 60.96% | +77.43 [+65.90, +89.12] | 47.01 | +30.42 |

| H128 seed : opponent seed · 256 pairs each | 1:1 | 2:1 | 1:2 | 2:2 |
|:--|--:|--:|--:|--:|
| [vs H112](evidence/w128-H128-H112.jsonl.gz) | −10.86 | +9.50 | +8.14 | +10.18 |
| [vs H64](evidence/w128-H128-H64.jsonl.gz) | +72.98 | +92.37 | +78.68 | +65.92 |

All four incremental point estimates fell short of the speed cost.
The designated seed 2 pairing gave +10.18 [−11.03, +31.47] against
H112 and +65.92 [+43.11, +89.32] against H64. No seed was selected
from these results. All 8,192 W3 fixed-count games and both width
decisions passed [independent replay](replay.py).

## Where the extra width stops paying

These are direct comparisons against the unrolled H64 benchmark,
with the [W2 results](README.md#games-at-matched-precision) for context.
Each row uses its own measured speed, including the cost of smaller
move caches and more compact code. Lossless decompression happens
once at startup; there is no further precision penalty to subtract.

| Width | Counts/s | Direct 98k gain vs H64 | Estimated speed cost | Projected margin vs H64 |
|:--|--:|--:|--:|--:|
| H80 | 467.9 | +23.96 | 10.73 | +13.23 |
| H96 | 444.6 | +53.00 | 21.09 | +31.91 |
| H112 | 423.9 | +63.29 | 30.80 | **+32.49** |
| H128 | 391.4 | +77.43 | 47.01 | +30.42 |

H128 was strongest against H64 at equal counts. After estimated
cost, the three largest widths are within 2.1 Elo, much less than
the statistical uncertainty. In the **head-to-head** tests the last
two width steps gained +12.39 and +4.24, down from +23.96 and +26.00.
The change between the last two gains was −8.15 [−23.81, +7.52]
Elo (exploratory, same method as above). The trend suggests diminishing
returns; individual differences are imprecise. The direct and adjacent
estimates use different opponents and need not add up.

**H112 advanced to the clock test against H64.** H128 would need
about 415 counts/s instead of 391.4 to break even against H112 at
the observed +4.24 gain, using the 141 Elo per doubling model. Faster
code alone would still leave it below the planned 12 Elo minimum.
There is no equal-time H128 result.

## H112 vs H64 · cyclic 40/2

[Result and disk hashes](evidence/extension-clock.json) ·
[turn log](evidence/extension-clock.jsonl.gz) ·
[exact host replay](evidence/extension-clock-stops.json) ·
[restore the tested source](README.md#extracting-the-tested-source)

**H112 gained +23.3 self-play Elo [paired 95%: +13.1, +33.6] and
passed the [registered rule](#protocol).** Both seed 2 disks played
all 1,200 fresh openings with colors reversed, at 40 moves in two
hours, repeating. The paired 95% score interval was **51.89–54.82%**.
There were no flags or illegal moves. The host engines reproduced
all **344,258** Mac submissions at the recorded stops, matching move,
score, completed depth and search count. The [independent audit](replay.py)
also reconstructed the clocks and legal outcomes of all 2,400 games
from the turn log and confirmed the result and selection.

| H112 vs H64 | Wins | Draws | Losses | Points | Score |
|:--|--:|--:|--:|--:|--:|
| White | 404 | 551 | 245 | 679½ / 1,200 | 56.63% |
| Black | 329 | 544 | 327 | 601 / 1,200 | 50.08% |
| **Both** | **733** | **1,095** | **572** | **1,280½ / 2,400** | **53.35%** |

H112 won 451 opening pairs, tied 417 and lost 332. Pair totals of
0, ½, 1, 1½ and 2 occurred **66 / 266 / 417 / 343 / 108** times.
The two-sided sign-flip check gives p = 0.00000891. The primary
interval uses the sample standard deviation of the 1,200 pair means,
then converts the endpoints to Elo.

All 1,305 decisive games ended in checkmate. The draws were 791
repetitions, 149 insufficient material, 141 fifty-move claims, three
stalemates and 11 games at the 400-ply cap. Scoring all 11 capped
games as losses for H112 gives **+21.7 [+11.5, +32.0]**; as wins,
**+24.9 [+14.7, +35.2]**. Either way the lower endpoint stays positive.

| Charged on the Mac | H112 | H64 |
|:--|--:|--:|
| Turns | 172,162 | 172,096 |
| Time (ticks) | 1,882,486,624 | 1,883,538,783 |
| Search counts | 13,624,693,693 | 15,630,207,133 |
| Counts/s | 434.3 | 497.9 |
| Mean completed depth | 12.47 | 12.72 |
| Hard stops | 15,459 | 16,470 |

H112 used **99.94% of H64's time** and searched **12.83% fewer
counts**. The observed extra time per count was 14.66%, compared
with 16.35% on the three fixed-work suites. The clock score already
includes that cost. The +32.49 projection is inside the interval but
near its upper end. These games establish the gain over H64 for the
two tested disks; they do not rank H112 against H96 at equal time,
measure a gain over released 3.3 or change the external rating.

**Integration.** [P1 rematching](../architecture/wide_pairs/results.md)
raised S3 throughput by 1.417% on H64 and 1.154% on H112 at fixed work,
with the same evaluation scores and moves. The [N1 `p1-joined` H112
build](../../../soft/next/README.md#measured-player-results) took
2,798,430 ticks for the same 20,465,055 counts as W3: 438.8 counts/s,
**3.506% higher throughput** including S3 and P1. The W3 clock result
belongs to the original `W112_s2-loop`. The [direct 3.4 vs 3.3 comparison](../v34/final/README.md#34-vs-released-33)
used the faster build on 1,200 fresh openings and measured **+94.8
[+84.1, +105.7]** self-play Elo for the complete 3.4 player.

## Reproduction

Use the [W2 environment and guard functions](README.md#reproduction-on-the-research-machine)
after the W2 controls have been built. The training script accepts a
single width; the two runs used `W2_SEEDS=1` and `W2_SEEDS=2` separately
with six OpenMP threads each, sharing the same 12-CPU thermal guard.
The default runs both seeds sequentially. Floating-point reductions
can vary, so the [archive](archive.py) saves both exact packed headers.

```bash
small panels.py
small ceiling.py 128:shared
small ceiling.py --measure 128:shared
h=112
multi train-$h bash "$w/train.sh" "$h"
multi host-$h "$py" -B "$w/extension.py" host "$h"
small extension.py guest "$h"
small extension.py select "$h"
OMP_NUM_THREADS=1 small holdout.py models models112
```

The host and guest commands can run in parallel. `guest` verifies the
production disk and rebuilds it from the archive. `select` requires both
complete ledgers and the exact rebuild. If `decision112.json` says
`qualified: true`, repeat training, host, guest and selection with
`h=128`, then run `OMP_NUM_THREADS=1 small holdout.py models128`.
Run the following once for the last completed decision with a
selected player. Here `h=128` selects the [final decision](evidence/decision128.json),
which names **H112** as the clock player:

```bash
multi extension-clock "$py" -B "$w/extension.py" clock "$h"
small replay.py --moves
```
