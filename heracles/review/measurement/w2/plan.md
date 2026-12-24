# W2 · width on the frozen 3.4 player (2026-12-20)

Written before W2 training or games. [Question and prices](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#124-proposals)
· [W1](../width/README.md) · [I1](../v34/evidence/player.json).

* Use the seven-file I1 delta on `ff127dd8`, with K90T8, ALPHARED1,
  CONTH, SE, main-only correction and q32. No search retuning or book
  changes. W1 used full CORR, no q32 and a retrained BIG20 control. Do
  not add its Elo to I1. The Mac port uses W1 H64 seed **2**: it passes
  the conservative score bound without W1's seed 1 exception.
* First fit H64 losslessly. Keep the 2 MiB TT, 256 KiB evaluation cache,
  800 KiB boot disk, 4 MiB Plus, stack reservation and 68000 target.
  Change the exact acceleration tables before spending TT. Compare
  installed arrays and fixed-work searches with the uncompressed I1
  port. Require the 299 guest checks, special interpreter checks, perft
  and heap/stack checks. Price total ticks/count on ordinary, late,
  second vs I1. Stop at >19% overhead. Use `141 log2(ratio)` as a
  screening estimate. Compare the actual H64 player against I1 at
  98,304 counts on 768 reversed pairs [20000,20768). Require a positive
  lower 95% endpoint and a point gain above price for a timed match.
  Only a fresh Max Plus cyclic 40/2 test against I1 (256 reversed pairs
  [28256,28512), R3 rules, no flags/illegal moves, 95% lower endpoint
  above zero) establishes an equal-time win.
* Train H80 and H96 at shipped precision, both seeds, with W1's stock
  trainer, exact BIG20 order, split, hyperparameters and QA128 export.
  Compare **H80 vs H64**, **H96 vs H80**, and report H96 vs H64 directly.
  Balance the four seed pairs by opening as in W1, K90T8 for both.
  All games use I1 search, two fresh processes per game and v34 host
  adjudication. 512 reversed pairs per comparison at 16,384 counts on
  [21000,21512). If the upper 95% endpoint clears the model price
  (12 Elo per extra 16 lanes), confirm on 1,024 reversed pairs each at
  98,304 on [22000,23024). The direct H96 vs H64 comparison is a check,
  not a way around a failed incremental step. Stop at the first 98k
  incremental point estimate below price. Call payment established only
  when its lower endpoint clears price; report overlap as uncertain.
  Use paired pointwise intervals; no interim selection. Lines are
  zero-based in `8moves_v3`, fresh within this campaign.
* Measure lossless bytes including models and decoder; require byte-exact
  reconstruction. If additional savings are needed, try nonuniform
  7-bit then 6-bit precision with QAT. Screen each actual compressed
  player vs its same-width full-precision control on [23200,24224) at
  16k before considering it for a Mac port. Reject a penalty interval
  reaching below −10 Elo. A candidate must still beat H64 after guest
  costs at 98k on fresh starts and pass the same hardware and clock
  checks. Report infeasible builds as such. Validation loss is diagnostic.

## Implementation notes before wider games

* Compare the four-pair loop and the same exact D32 cell unrolled for
  a whole view. Select the lower measured ticks/count among qualified
  builds, requiring an identical host and all submission traces. The
  host transfer can run independently of the guest timing.
* W1's loose score check added nine queens of material to a pawn-only
  head. Bound each head separately before training results are used.
  For buckets 0–6 `NNUE_PHASE_BKT` caps phase at 0, 3, 6, 9, 12, 15,
  19. Use eight pawns × 94 plus 353 per unit of phase; no officer scores
  more than a bishop per phase unit. For bucket 7 use the original
  11,247 cp. W64_s1's K90T8 maximum bound becomes 20,275, below 28,872
  without relying on a sample. Keep W1's per-square lane bound.
* Host starts are from the public tuning pool, also used by F1/F2.
  The timed range follows R3. W1 and W2 do not use the timed deck
  for selection or host games. [Start audit](evidence/panels.json).
  An opening audit cannot exclude transpositions into the BIG20 data.
* The first loop diagnostic read the mailbox after TT publication but
  before the two post-draw counters had been written (both still zero).
  Give the diagnostic guest another 120 emulated ticks before reading.
  Keep the launch and timing procedure of the production disk unchanged.

## Wider Mac builds

* The H80 and H96 capacity fixtures use H64 plus all-zero lanes. These
  check code, RAM and the size budget, not strength. Use `-Os` in the
  UI, setup, FEN and opening book routines of both wider builds, keeping
  the hot paths at `-O3` or in assembly. The initial budgets allow a
  lossless trial for both widths. Test the four-pair loop with seed 2
  for each. As at H64, all 256 codebook levels are available.
* Before the wider games: use the model prices for W2 advancement as
  above. Also report guest prices for each actual player, by the same
  method relative to the selected H64. A 98k incremental estimate must
  also clear the measured incremental cost for Mac selection. Among
  those eligible, pick the largest **direct** 98k gain over H64 less
  measured cost, with positive lower bound vs H64. If it qualifies,
  compare that seed 2 disk with H64 seed 2 at cyclic 40/2 on 256 more
  reversed pairs [28512,28768), otherwise keep the H64 result. This
  clock test concerns the two disks, not the mean across seeds.

## Startup incident (H96 seed 1, before H96 games)

The real H96 output stream needed longer to decode than the padded
capacity fixture. The first `-Os` build fit the disk, but the TT size
was still zero at the stock driver's last sample (2,400 ticks). A
[diagnostic](boot.py) extending only the observation period saw the
full 2 MiB at 2,520 ticks on both JIT and interpreter. The window then
matched I1. Keep the original 20-chunk driver for all qualifications and
games. Try inlining the bit reader on the H96 Mac only. Keep the host
binaries, compressed stream, model, seed and tournament rules fixed.

**Resolved.** The [new sample](evidence/startup.json) was 2,040 ticks
on both cores. Only `rice.h` changed, the application grew 34 bytes,
the disk kept 1,536 bytes free and the H96 host was byte-identical.
