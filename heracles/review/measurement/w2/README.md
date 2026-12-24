# W2 · How much network fits alongside 3.4?

[Plan and decision rules](plan.md) · [round table §12](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#124-proposals)
· [W1 results](../width/README.md) · [I1/R3](../v34/README.md)

**[H112 seed 2](extension.md#h112-vs-h64--cyclic-402) won the width comparison.**
The [locked 3.4 engine](../v34/final/README.md) includes the subsequent
lane rematching and compiler optimizations.
W2 established the [unrolled H64 disk](evidence/W64_s2-unroll.json)
against I1 and left H96 vs H64 inconclusive. W3 then tested H112
against that same H64 on 1,200 fresh reversed pairs.

| Max Plus · 40 moves in two hours, repeating | Score | W/D/L | Self-play Elo [95%] |
|:--|--:|--:|--:|
| [H64 vs I1](#h64-vs-i1--cyclic-402) | 274/512 (53.52%) | 158/232/122 | **+24.5 [+2.7, +46.5]** |
| [H96 vs H64](#h96-vs-h64--cyclic-402) | 266½/512 (52.05%) | 147/239/126 | **+14.3 [−7.4, +36.0]** |
| [W3 H112 vs H64](extension.md#h112-vs-h64--cyclic-402) | 1,280½/2,400 (53.35%) | 733/1,095/572 | **+23.3 [+13.1, +33.6]** |

All five widths fit losslessly. H96 won the W2 [fixed-count comparison](#games-at-matched-precision)
and the [selection](evidence/selection.json) for the second clock test.
H80 cleared its fixed-count price but did not play a clock match.
[W3](extension.md#where-the-extra-width-stops-paying) tested trained
H112 and H128. H112 qualified for the fresh clock comparison with
H64. H128's +4.24 over H112 fell short of its 16.21 Elo speed cost.

W1 found **+44.4 self-play Elo** at 98,304 counts for H64 over a matched
BIG20 H48 with full correction. Here the first opponent is the actual
I1 tournament candidate: the older H48, main-only correction, q32,
CONTH, SE, K90T8 and ALPHARED1. A direct transfer changes both width
and training. The H80/H96 comparisons hold the training recipe fixed.

## H96 vs H64 · cyclic 40/2

[Result](evidence/wide-clock.json) · [turn log](evidence/wide-clock.jsonl.gz) ·
[host replay](evidence/wide-clock-stops.json)

On 256 new reversed openings, the H96 seed 2 disk scored 81/124/51
as White and 66/115/75 as Black. The paired 95% score interval was
48.94–55.16%. Pair totals of 0, ½, 1, 1½ and 2 occurred 11/67/90/66/22
times (two-sided sign-flip p = .2195). All 273 decisive games ended by
checkmate. The draws were 185 repetitions, 34 insufficient material,
19 fifty-move claims and one 400-ply cap. Counting the cap as a loss
gives +13.6 [−8.1, +35.4]; as a win +14.9 [−6.7, +36.7]. Neither
changes the decision. There were no flags or illegal moves.

| Charged on the Mac | H96 | H64 |
|:--|--:|--:|
| Turns | 34,797 | 34,782 |
| Time (ticks) | 382,539,481 | 383,013,959 |
| Search counts | 2,850,325,420 | 3,138,611,629 |
| Counts/s | 447.1 | 491.7 |
| Mean completed depth | 12.26 | 12.45 |
| Hard stops | 3,215 | 3,390 |

H96 spent 99.88% of H64's time and searched 90.81% as many counts.
The observed time per count rose 9.98%, close to the benchmark's
10.92%. All **69,579** Mac submissions matched the host at the exact
recorded stops in move, score, depth and search counts.

**Interpretation.** The observed +14.3 is below the +31.91 projection
but the interval contains both that projection and zero. The clock
result already includes the cost of speed. There is no additional
compression or speed deduction. The two-seed host tests used different
openings, fixed work and different adjudication. The clock test measures
these two disks only. It establishes neither an equal-time improvement
nor a plateau in what wider networks can learn.

The observed paired standard deviation suggested about 1,200 new
pairs for a 95% half-width near 10 Elo around an even score. W3 used
that estimate to size the separate H112 match.

## H64 vs I1 · cyclic 40/2

[Result](evidence/clock.json) · [turn log](evidence/clock.jsonl.gz) ·
[host replay](evidence/clock-stops.json)

The unrolled H64 disk **won 158, drew 232 and lost 122** against the
actual I1 disk from R3. The paired 95% score interval is 50.38–56.65%.
H64 went 85/109/62 as White and 73/123/60 as Black. The 256 reversed
pairs scored 0, ½, 1, 1½ and 2 points 15/51/95/73/22 times. A
supplementary two-sided sign-flip check gives p = .0335.

All 280 decisive games ended by checkmate. There were no flags or
illegal moves. The draws were 163 repetitions, 34 insufficient material,
30 fifty-move claims and five 400-ply caps. The result passes the
registered rule but is close: scoring all five caps as losses would give
+21.1 [−1.1, +43.4], or as wins +27.9 [+6.0, +50.0].

| Charged on the Mac | H64 | I1 |
|:--|--:|--:|
| Turns | 36,196 | 36,160 |
| Time (ticks) | 395,132,124 | 398,007,318 |
| Search counts | 3,263,172,423 | 3,463,902,268 |
| Counts/s | 495.5 | 522.2 |
| Mean completed depth | 12.57 | 12.62 |
| Hard stops | 3,039 | 3,416 |

H64 used 99.28% of I1's charged time and searched 94.21% as many
counts. Host replay matched every one of the 72,356 submissions in
move, score, depth and counts. This is a direct win over I1; it does
not give a new external rating or a measured margin over released 3.3.

## H64 vs I1 · fixed counts

[Result](evidence/transfer-H64-I1.json) · [opening-pair ledger](evidence/transfer-H64-I1.jsonl.gz)

At 98,304 counts per move, H64 gained **+42.28 Elo [+28.83, +55.86]**.
It scored 556 wins, 610 draws and 370 losses (56.05%) on 768 reversed
pairs. Its W/D/L was 294/300/174 as White and 262/310/196 as
Black. Pair totals of 0, ½, 1, 1½ and 2 occurred 42/154/248/224/100
times. Counting the four capped draws as losses or wins gives +41.36
to +43.20 Elo. The lower endpoint of the paired 95% interval (+28.83)
clears the estimated 11.84 Elo speed cost. The difference between this
estimate and the clock result also reflects different openings, time
allocation and adjudication.

## H64 on the 4 MiB Plus

| Player | Resource fork | Free on 800 KiB disk | Free heap¹ | Counts/s | Time/count vs I1 | Estimated Elo cost |
|:--|--:|--:|--:|--:|--:|--:|
| [I1 H48](../v34/evidence/guest.json) | 148,881 | 8,192 | 172,434 | 522.8 | — | — |
| [H64 loop](evidence/W64_s2-loop.json) | 153,418 | 3,584 | 170,670 | 491.0 | +6.4726% | 12.76 |
| [H64 unrolled](evidence/W64_s2-unroll.json) | 155,370 | 1,536 | 168,718 | 493.2 | **+5.9954%** | **11.84** |

¹ Bytes after the first draw on the corresponding `MEMDIAG` disk.
Both H64 disks installed the same 360,592 bytes of evaluation tables
as the Huffman reference. Both passed 11 host and three guest perfts,
299 JIT searches and 51 interpreter searches. Their UCI binaries and
all submission traces match. After first draw the 512 × 342 framebuffer
also matches I1 byte for byte. All three disks retain the original book.

The unrolled version took 2,489,591 ticks for 20,464,839 counts, versus
2,348,734 for 20,464,511 on I1. Per-count changes were +6.84% on ordinary,
+5.86% on late and +5.39% on second. The special cases test correctness
only. The price is `141 × log2(time ratio)`, an estimate for screening.
The selected disk's SHA-256 is
`25100c73a2622ebc5126fb10f2bc62b82bdc86cd647e388d86740ebe04068650`.

**Stack:** the default snapshot on H64 is early. Marking the extra
48 KiB immediately gave the same 1,002-byte untouched prefix on every
suite. [Running 120 ticks with no commands](boot.py) reproduced the
first write at that offset: just 34 bytes changed in total during startup.
Re-marking after that interval and repeating all 299 searches left at
least **33,864 bytes** untouched on each disk, on the late lines. This
is a workload observation. The timing table uses the original snapshot.

## What changed on the Plus

* **Disk.** W1 H64 seed 2 originally occupied 42,997 bytes. The
  [encoder](rice.py) uses one small predictor per piece and lane. Pick
  the median, previous rank, or a blend with the previous file. Store
  the signed index error modulo 256, zigzagged and Rice coded. Each
  48- or 64-square plane carries 13 bits of parameters. No external
  dictionary. The [boot reader](rice.h) uses a 64-byte scratch plane
  to recover the exact SWAR rows before any search. The 47,104 indices
  now take 32,953 bytes instead of 40,026; with biases, head and the
  original 256 levels the network takes **35,657 bytes**. Disk free
  space is read from HFS and includes the cost of the decoder.
* **RAM.** The original bank actually stores 3,904 vectors once each
  plus a 58,736-byte directory. A reverse move can subtract the same
  vector. A full H64 bank would use 558,448 bytes. The [partial bank](port.py)
  stores 2,168 vectors (336,240 bytes including directory): pawn,
  knight and king moves, bishop and rook moves up to two squares,
  queen moves up to one. Longer moves use the original source and
  destination weights. Captures still subtract the captured piece.
  Promotion always goes through the direct path. There is no cache
  eviction or approximation. Keep the 2 MiB TT and 256 KiB eval cache.
* **Code.** Updating just `NNUE_H` would have retained 24 pairs in
  the D32 readout and three 16-neuron blocks in the two-view update.
  The [port](port.py) derives the accumulator displacements and expands
  all twelve update paths. It uses an existing D32 pair body either in
  a four-pair loop or unrolled across a view. W2 and W3 keep the weights
  in trained order. [P1](../architecture/wide_pairs/results.md) subsequently
  improved the order on the S3 H64 and H112 builds. For H80/H96, compile the UI, FEN, book and setup code
  for size. The search and accumulator arithmetic keep their hot paths.

## Exactness and measurement

[Build](wide.py) from `ff127dd8` and the pinned [I1 patch](../v34/evidence/player.patch.gz).
The stock exporter creates a separate Huffman reference. Compare the
decoded indices with direct QA128 quantization, check the head and
integer bounds, and compare every installed word and 199 complete host
searches between the two builds. The [Plus checks](plus.py) read the
tables back from production guest RAM, normalize byte order and compare
with the reference. [Bank audit](bank.py) enumerates all 768 direct
rows and 7,616 geometric moves including 44 promotions. It checks each
signed pointer, vector and required fallback on the actual disk.

The [capacity fixtures](space.py) add zero lanes to H64, including both
views in every output bucket. Each booted, retained both accelerators,
and [reproduced the H64 oracle](evidence/capacity.json) on 17 special
16k searches. The allowance
below is the test stream plus the remaining free blocks on the diagnostic
disk, not the size or strength of a trained wider network.

| Layout | Bank bytes | Free heap after first draw | Available input stream |
|---|---:|---:|---:|
| H80 | 248,816 | 179,630 | 54,193 |
| H96 | 168,560 | 162,440 | 52,905 |

## Wider networks

All [models](evidence/models.json) use the same six BIG20 files and
40-epoch recipe: 19,694,929 training and 1,036,576 validation positions.
Each cell gives seed 1 / seed 2. The validation loss is the trainer's
8-bit LUT MSE before K90T8. That diagnostic uses uniform QA64 inputs.
The actual players use the nonuniform QA128 codebook and K90T8; see the
[deployed validation check](extension.md#deployed-validation). The score
bound is the maximum of the eight K90T8 phase bounds in cp, not the
looser legacy `score_bound` field.

| Width | Validation MSE | Huffman bytes | Lossless Rice bytes | Lane bound | Score bound |
|:--|--:|--:|--:|--:|--:|
| H64 | .003913 / .003880 | 42,803 / 42,997 | 35,408 / 35,657 | 7,183 / 7,113 | 20,275 / 19,498 |
| H80 | .003728 / .003740 | 54,266 / 54,300 | 45,812 / 45,540 | 7,232 / 7,056 | 20,283 / 20,622 |
| H96 | .003587 / .003594 | 64,844 / 65,177 | 55,211 / 55,639 | 7,248 / 7,268 | 21,192 / 22,842 |

H80 reduced mean validation loss by 4.17% relative to H64. H96 lowered
it a further 3.84%, or 7.85% relative to H64. All six models matched
their Huffman controls on every table word and all 199 host searches.
No reduction in the 256-level input codebook was needed.

**Score safety.** The old check would report 33,337 cp for H96 seed 2:
its worst head is the pawn-only one, yet the check adds 11,247 cp for
a side with nine queens. The [phase-aware check](plan.md#implementation-notes-before-wider-games)
adds at most 752 cp for that head. Its bound is 22,842 cp, below the
28,872 mate threshold. Even the highest-material head, where the full
11,247 cp allowance applies, stays within 20,770 cp.

The [H80 seed 1 pilot](evidence/W80_s1-pilot.json) left
11,776 bytes free on disk and 171,806 heap bytes after first draw.
Compiling cold code for size more than paid for the larger network.
All 450,736 guest table bytes and 17 special 16k submissions matched
the pilot's Huffman reference. Seed 2 is the designated Mac player.

**H96 boot time.** The first trained [H96 pilot](evidence/W96_s1-pilot.json)
fit but needed more time to decode than the zero-padded fixture. The
stock driver samples readiness every 120 guest ticks, up to 2,400.
Inlining just the bit reader on H96 moved the first ready sample
from [2,520 to 2,040 ticks](evidence/startup.json) in both JIT and
interpreter, at a cost of 34 application bytes. The revised pilot
kept 1,536 bytes free on disk and 147,508 heap bytes after first draw.
It matched all 540,880 installed table bytes and 17 special searches.

### Guest cost against the selected H64 disk

| Player | Free disk | Free heap | Minimum untouched search stack | Counts/s | Extra time/count | Estimated Elo cost |
|:--|--:|--:|--:|--:|--:|--:|
| [H80 seed 2](evidence/W80_s2-loop.json) | 11,776 | 172,078 | 33,692 | 467.9 | +5.42% | 10.73 |
| [H96 seed 2](evidence/W96_s2-loop.json) | 1,024 | 147,076 | 31,652 | 444.6 | +10.92% | 21.09 |

Both wider disks passed the same host, perft, bank, 299 JIT and 51
interpreter checks as H64, including an identical first screen.
Independent rebuilds reproduced both resource forks (145,008 and
155,781 bytes), host binaries and complete boot disks.

Compared to the H64 **loop**, the network grew 9,883 bytes and the
rest of the fork shrank 18,293 bytes at H80. Its 1,188-vector bank
caches pawns, knights, kings and one-step bishops. H96 keeps only the
572 pawn and knight vectors. Its 51,847-byte input stream leaves two
free 512-byte disk blocks. All 540,880 installed bytes matched the
Huffman control. The seed 2 disk also published its full 2 MiB TT
by tick 2,040 in both emulator modes.

The time comparison above uses the faster **unrolled** H64. H96
took 2,762,112 ticks for 20,469,318 counts, against 2,624,476 ticks
for 20,464,997 at H80. The last 16 lanes therefore cost **+5.22%**
time/count, or about **10.35 Elo**. The 98k advancement rule still
requires at least 12 Elo per step, even where measured costs are lower.

### Games at matched precision

Each comparison balances all four seed pairings over the same openings
at each depth. Intervals are pointwise, paired by opening and conditional
on the trained models. The screen determines which comparisons run on
the independent 98k deck.

| 16,384 counts · 512 pairs | W/D/L | Self-play Elo [95%] | Model price |
|:--|--:|--:|--:|
| [H80 vs H64](evidence/screen-H80-H64.json) | 422/318/284 | +47.11 [+29.80, +64.65] | 12 |
| [H96 vs H80](evidence/screen-H96-H80.json) | 372/322/330 | +14.26 [−3.63, +32.22] | 12 |
| [H96 vs H64](evidence/screen-H96-H64.json) | 436/309/279 | +53.69 [+35.49, +72.19] | 24 |

The H96 screen showed a clear advantage over H64. Against H80 the
interval included both zero and the 12 Elo price; its upper endpoint
qualified it for confirmation. All three tests advanced.

| 98,304 counts · 1,024 pairs | W/D/L | Self-play Elo [95%] | Guest cost | Gain less cost |
|:--|--:|--:|--:|--:|
| [H80 vs H64](evidence/confirm-H80-H64.json) | 665/859/524 | +23.96 [+12.68, +35.29] | 10.73 | +13.23 |
| [H96 vs H80](evidence/confirm-H96-H80.json) | 652/897/499 | +26.00 [+14.90, +37.17] | 10.35 | +15.65 |
| [H96 vs H64](evidence/confirm-H96-H64.json) | 755/848/445 | **+53.00 [+41.92, +64.19]** | 21.09 | **+31.91** |

**H96 earns the final 16 lanes at 98k.** The +14.90 lower endpoint
exceeds both the planned 12 Elo and the estimated 10.35 Elo cost.
The direct test against H64 gives a 57.57% score. Both H96 comparisons
had one cap; treating it as a loss leaves lower endpoints of +14.72
and +41.73. The [choice](evidence/selection.json) uses the direct gains
over H64 less measured time costs (+31.91 for H96, +13.23 for H80).
These are projections; the clock match uses the actual guest programs.

| 98k Elo by seed (challenger:control), 256 pairs per cell | 1:1 | 2:1 | 1:2 | 2:2 |
|:--|--:|--:|--:|--:|
| H80 vs H64 | +38.84 | +38.15 | +12.22 | +6.79 |
| H96 vs H80 | +29.93 | +18.34 | +32.67 | +23.11 |
| H96 vs H64 | +68.04 | +35.41 | +49.18 | +59.62 |

**H80 clears both prices at 98k, narrowly at the lower endpoint.**
The estimate dropped from +47.11 at 16k to +23.96 at 98k. The latter
interval still clears 12 Elo even if the two capped draws are losses
(+23.62 [+12.32, +34.97]). Each seed pairing was positive, but the
designated H80/H64 pair's +6.79 [−16.63, +30.26] alone would not
establish a gain. H96/H64's corresponding estimate was +59.62
[+37.68, +82.03]. The preselected Mac seed was the same throughout.

**Depth.** There is no general pattern of width becoming more valuable
at greater depth here. The H80 step shrank, the H96 step grew, and the
direct H96 vs H64 estimate barely changed (+53.69 to +53.00). The two
depths use different opening samples. The two adjacent tests reuse
starts at each depth and should not be added as independent evidence.

### Does compression change the prediction?

There is **no further precision penalty** to subtract. The host games
used the Rice builds. At each width they recover the same 256-level
QA128 weights as the Huffman control. The designated disks reproduce
the host arrays byte for byte. Decoding runs once at boot; the reduced
move caches affect speed and are included in the measured time ratios.
W1's 5-bit codebook penalty applies to replacing weights with coarser
values, which neither of these disks does.

| Compared with H64 | H80 | H96 |
|:--|--:|--:|
| Seed 2 network, Huffman → Rice (bytes) | 54,300 → 45,540 | 65,177 → 55,639 |
| Two-seed 98k gain less guest price | +13.23 | +31.91 |
| Lower 95% endpoint less guest price | +1.95 | +20.83 |
| Seed 2 vs seed 2 point gain less guest price | −3.94 | +38.53 |

H96 has substantially more margin. H80 also looks viable across seeds,
but the exact two disks in the seed 2 subset do not establish that.
Subtracting a fixed price does not account for uncertainty in the speed
model. Only H96 advanced to an equal-time test against H64.

## Beyond H96

**Through H96, W2 saw no clear evidence of diminishing returns.**
The fixed-count gain for 16 more lanes went from +23.96 to +26.00 Elo.
Subtracting the two effects *by shared opening* gives a change of
+2.05 [−13.91, +18.00] Elo (exploratory 95% delta-method interval;
see [replay](replay.py)). A meaningful slowdown in gains is still
possible. W1's larger +44.4 gain from H48 to H64 came from a different
search. At the same time, W2's relative validation improvements did
ease slightly, from 4.17% to 3.84%. The [next two steps](extension.md#where-the-extra-width-stops-paying)
yielded smaller gains of +12.39 and +4.24 Elo.

**How far can the Mac go?** The H96 disk has only two free blocks. Its
resource fork can grow by about 1,403 bytes including the partial block,
versus roughly 4,700–5,050 bytes for eight more lanes. An H104 model
would already need a different layout.

The [sizing experiment](ceiling.py) is separate from the W2 decision.
It starts with the archived H96 seed 2, duplicates evenly spaced input
lanes and their biases, and sets their outgoing weights to zero. Each
copy costs a full Rice plane per piece and has realistic activations.
There is no cross-lane compression. The output stays exactly H96, so
each build must reproduce the H96 search tree. These are diagnostic
disks, **not trained players**. The measured speed includes all changes
to the program and caches. A newly trained model can change activation
patterns, the search tree, compressed size and boot time.

All layouts keep the book, 2 MiB TT, 256 KiB evaluation cache, quiet
move accelerator, 48 KiB extra stack and the standard boot deadline.
The H104 build caches only pawn differences. H112 and wider compute all
differences directly. To save disk space H104 and H112 compile additional
setup, endgame, move generation and search helper functions for size.
H120 also compacts the main search and quiet-history routines. H128
uses `-Os` throughout the Mac C build. Its direct row index uses only
128 slots per piece because a legal 0x88 square fits in seven bits.
This saves 8 KiB of RAM. Without the edge bank, H120 and H128 reserve
128 KiB after the TT instead of 192 KiB. Initial sizing builds for both
widths fell back to a 1 MiB TT and were excluded.

| Diagnostic layout | Packed network | Network budget | Free disk | Free heap | Boot ticks | Counts/s | Extra time/count vs H96 | Elo cost |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|
| [H104](evidence/ceiling-104-pawn.json) | 60,227 | 62,958 | 2,560 | 162,030 | 2,160 | 431.8 | +2.98% | 5.97 |
| [H112](evidence/ceiling-112-cold.json) | 64,920 | 66,542 | 1,536 | 221,496 | 2,160 | 420.2 | +5.82% | 11.50 |
| [H120](evidence/ceiling-120-blend.json) | 69,529 | 72,072 | 2,048 | 175,176 | 2,280 | 405.5 | +9.64% | 18.72 |
| [H128](evidence/ceiling-128-packed.json) | 74,246 | 75,848 | 1,536 | 135,178 | 2,160 | 390.6 | +13.83% | 26.34 |

The comparison uses all 299 JIT searches for exactness and 20,469,318
counts on ordinary, late and second for speed, exactly as on H96.
All four disks matched the H96 traces. The extra lanes have zero
output weights, so the traces alone would miss errors in those inputs.
Every installed table byte also matched the independent decoder.

**Size sensitivity.** The approximate network budget is the fixture's
network size plus unused resource-fork space, including space in its
last HFS block. Extend the H80 → H96 growth separately by seed, either
in total bytes (587 and 631 bytes per lane), or in bits per input weight
plus the known cost of the head and biases. These are scenarios, not
confidence intervals. The latter is less optimistic because the wider
networks have taken slightly more bits per input weight.

| Width | Total bytes trend, seeds 1 / 2 | Bits per weight trend, seeds 1 / 2 |
|:--|--:|--:|
| H104 | 59,911 / 60,689 | 59,953 / 60,826 |
| H112 | 64,610 / 65,738 | 64,724 / 66,104 |
| H120 | 69,310 / 70,788 | 69,523 / 71,473 |
| H128 | 74,009 / 75,837 | 74,351 / 76,934 |

**Why W2 chose H112 next.** Both extrapolations fit within about 66,542 bytes.
The measured cost of 11.50 Elo against H96 would absorb less than
half of either observed 16-lane gain. An illustrative +25 at fixed
counts would leave about +13.5 after speed; a +10 would lose about
1.5. Use the larger of 12 Elo and the trained build's measured price
to judge a new two-seed 98k comparison. Measure H112 against H96
for the incremental gain and against H64 for the tournament decision.
Require a fresh Mac clock match against H64 before adopting it.
The [trained H112 comparison](extension.md#h112-strength-at-98304-counts)
subsequently gave +12.39 [+1.12, +23.69] against a 9.71 Elo speed cost.

**H120 is the largest that fits all four size projections.** Its most
demanding forecast leaves about 599 bytes. Its startup has just one
120-tick interval to spare. **H128 is a stretch:** its 75,848-byte
budget leaves only 11 bytes on the seed 2 total-size trend. The same
seed's bits-per-weight trend overshoots by about 1,086 bytes. Compared
with H112, the final 16 lanes cost 7.57% more time/count (14.84 Elo).
The [trained H128 disk](extension.md#h128-on-max-plus) subsequently
fit by sharing the update routines. It took 8.30% more time/count
than trained H112; the incremental strength test stopped it there.

**Why stop at H128 for now?** Another eight lanes cost 47,248 RAM
bytes for evaluation tables and the 68 accumulator slots alone. H128
has only 12,298 heap bytes above the 120 KiB qualification floor. The
[trainer](../../../tuner/train_nnue.c) also uses fixed 128-lane
scratch arrays. Going past H128 requires a memory redesign even with
better disk compression.

## Game protocol

[Host games](matches.py) reverse each opening and start two fresh
processes for each leg. Fixed-count intervals use the opening pair.
The [clock test](tournament.py) uses the R3 referee on new starts;
reconstruct the clocks and legal results from the log and replay actual
stops through each player's C reference. The [opening audit](evidence/panels.json)
folds symmetries and ignores rights, clocks and en passant. None of
these starts repeats within or across the listed decks. The host pool
is public and also served earlier tuning experiments.

## Extracting the tested source

With Git and Python 3.12+, from the repository root:

```bash
python3 -B heracles/review/measurement/w2/restore.py W112_s2-loop heracles/build/w2-src
```

[Restore](restore.py) uses the release commit, I1 delta and frozen
network headers, checks the hashes of all 38 files and prints the flags.
Use `W64_s2-unroll` for the H64 clock opponent, `W80_s2-loop` for H80,
`W64_s2-loop` for the smaller H64 variant, `W96_s2-loop` for the
[H96 challenger](#h96-vs-h64--cyclic-402), or `W128_s2-loop` for
[H128](extension.md#h128-on-max-plus). At H128 the extra `-Os` flag
printed by the script applies only to the Mac. The destination must be
empty. The resulting `heracles/engine` and `heracles/mac` are a
standalone source tree. No float models or trainer are needed.

```bash
cd heracles/build/w2-src/heracles/engine
gcc -O3 -std=c99 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=32 engine_unity.c uci.c -o heracles_uci
./heracles_uci perft
```

For the seed 1 host control, replace `nnue_data_v33.h` in a separate
copy of the same-width tree before compiling. Decompress the corresponding
[H64](evidence/W64_s1.nnue.gz), [H80](evidence/W80_s1.nnue.gz),
[H96](evidence/W96_s1.nnue.gz), [H112](evidence/W112_s1.nnue.gz) or
[H128](evidence/W128_s1.nnue.gz) header with `gzip -dc`. All ten restored
executables reproduced their original UCI hashes on this machine
([W2](evidence/models.json), [H112](evidence/models112.json),
[H128](evidence/models128.json)). This matters because parallel training can change
reduction order even for the same seed.

[Replay](replay.py) checks the archived timings, game scores
and width decisions. It also [decodes the frozen headers](table_audit.py)
independently, rechecks the integer bounds and reconstructs the exact
table digest read from each trained Mac player. The final audit verified
**22,368 games** across W2 and W3 (18,944 fixed-count and 3,424 timed).
With python-chess, `--moves` reconstructed legal moves, clocks, results
and totals for all three timed matches, covering **486,193 submissions**.
The separate host stop replays matched all of them. To repeat the audit
from the repository root, with no engine builds or training data:

```bash
python3 -B heracles/review/measurement/w2/replay.py --moves
```

## Reproduction on the research machine

From the repository root with the same W1 and v34 environments, working
in `heracles/build/w2/`. The heavy jobs use the existing shared thermal
guard. The raw game opponent is `heracles/build/v34/integrated/`, whose
disk must match the R3 hash. The research disks retain the 3.3 banner.

```bash
py=/home/corban/chessmaster/.venv/bin/python
w=heracles/review/measurement/w2
export OPENBLAS_NUM_THREADS=1
small() {
    local cmd=$1
    shift
    powerprofilesctl launch -p power-saver -r W2 -- "$py" -B \
        heracles/recursive/caller/guard.py "$w/$cmd" "$@"
}
multi() {
    local job=$1
    shift
    powerprofilesctl launch -p power-saver -r W2 -- "$py" -B \
        heracles/review/measurement/throughput/mguard.py 1200 \
        "heracles/build/w2-$job.tsv" "$@"
}
small panels.py
small plus.py W64_s2:loop W64_s2:unroll
small space.py 96 80
small archive.py save W64_s2-loop W64_s2-unroll
small archive.py rebuild W64_s2-unroll
multi transfer "$py" -B "$w/matches.py" transfer 6
multi clock "$py" -B "$w/tournament.py"
multi train bash "$w/train.sh"
multi widths "$py" -B "$w/matches.py" widths
small space.py W80_s1 W96_s1
small plus.py W80_s2:loop W96_s2:loop
small archive.py save W80_s2-loop W96_s2-loop
small archive.py rebuild W80_s2-loop W96_s2-loop
small boot.py budget integrated W64_s2-unroll W80_s2-loop W96_s1-loop W96_s2-loop
multi wider "$py" -B "$w/tournament.py" wider
small replay.py --moves
```

For the follow-up capacity tests, after the H96 build:

```bash
small ceiling.py 104:pawn 112:cold 120:blend 128:packed
small ceiling.py --measure 104:pawn 112:cold 120:blend 128:packed
```

`widths` resumes completed matches by opening number and verifies the
original engine and referee hashes. `screens` runs just the 16k portion.
The H80 screen and its 98k confirmation were started separately as soon
as both H80 models and the screen decision were available.

The clock commands check qualification first. [Archiving](archive.py)
saves the generated network headers, source hashes and disk identity.
Rebuilding a saved player needs the I1 source delta and toolchains,
but no trainer, original float model or previous build. It verifies
the UCI and resource fork, restores only the five HFS dates and
checks the entire resulting `tournament.dsk`.
