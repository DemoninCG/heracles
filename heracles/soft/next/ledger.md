# N1 research ledger

[Protocol](plan.md). Use `heracles/build/soft/next/` for scratch and
restore from the sealed S3 archive. Records below use the original S3
lane order. Times on the laptop measure optimizer work; engine prices
are Max Plus guest ticks or explicitly labelled models.

## Before synthesis

Rebuilt both original hosts, resource forks and date-restored disks.
The H64 panel repeated S3's 163,384 ticks exactly; H112 took 187,498.
The host counters reproduced all 32 submissions and iteration traces.

* T: 161,724 actual first calls, 80,099 singletons. 136,832 comparisons,
  45,086 improvements, 40,094 swaps. Ideal deletion 51,591,468 clocks
  (0.2552%). Only about a tenth is in the comparison loop itself. The
  bulk is call and setup. Direct inline C fusion **lost** 1,788 ticks:
  46,428 / 69,985 / 48,759. Test the generated code anyway. Include
  reuse of a stored score and the caller's cost in selection.
* N: 148,398 eligible of 470,730 real misses. Ideal deletion 199,446,912
  clocks (0.8597%). First attempt at the link check counted the 14
  capture blocks too: they start identically. Require the exact immediate
  store and its destination offset to pin each of the 14 quiet blocks.

## Development and freeze

* N: scalar, four copies, 186,375. MOVEM-4 twice per trip, 186,070.
  The latter predicted 0.7542% and measured 0.7616% less time. Full
  H112: 2,870,331 → 2,841,650, 1.0093% higher throughput. All three
  suites improved. Interpreter recomputation agreed at 3,018 ordinary
  children, 198 mirror crossings and 606 other children. The first
  harness packed a counter above bit 31 of the 32-bit mailbox. Repack
  into 12/9/11 bits with bounds checks; use the same kernels.
* T: generated first-max reduction in the generator's saved frame,
  162,774 (45,760 / 68,984 / 48,030), 610 fewer ticks. Freeze BLE
  and the D1 → score memory → compare handoff. Both screen winners
  clear the predeclared gates. Transfer per the plan.

## Attribution and correction

* T+Q: C 165,048; generated 162,469. That saves 305 against T,
  **0.1874%**, short of the 326 required. Close Q. Reusing the program
  under the extra live-through constraint was easy; it did not predict a
  large enough benefit in the caller.
* Ablations on S3: the new assembly score producer with the original
  picker takes 162,847. That explains 537 of 610 ticks; the reduction
  adds only 73. The new producer also changes the tables, register frame
  and call interface. The 0.2552% free-scan limit applies only to the
  displaced picker. H112 scalar eight-copy takes 186,206: 169 of the
  305 ticks over four copies came from unrolling, 136 from batching.
* The main-only prototype clocked 2,453,383 on H64 and 2,831,226 when
  combined with N on H112. **Reject both.** Raw Q with minimum zero can
  tail-call the main generator on an array with no associated scores.
  Use mode 2, outside the signed ≤1 tail-call range. The new raw
  interpreter test covers 44 empty, one singleton and 83 multiple lists,
  including calls with minimum −1…6. The independent score harness passed
  1,152 lists, mutating capture history before subsequent picks. Reference
  signatures check relocated addresses including PC-relative calls and
  the +128 offsets into the two attack tables.
* Corrected T: 162,768 panel and 2,453,322 full on H64. On H112, N+T
  took 185,425 and 2,831,175. The incremental gain over N passed both
  gates. The sealed finalists contain only the corrected interface.

## Compiler experiments

* Recovered the S3 byte overwrite (42 feasible at up to three operations
  from 46,036 trials) and D32 classifier. Six dispatches tie under the
  in-range-first criterion. The literal 508 is not uniquely necessary.
* In 40 small tasks, rigid lost 32, `k=1` lost eight before eviction,
  `k=2` lost none. One winner and cost Pareto each lost another eight
  at `k=1`. Exposure grouping and an equally large beam tied. On these
  tasks choose `k=2` and one child. Do not extrapolate to two future joins.
* Main handoff with eight physical registers, depth three: 17,369,352
  growth attempts, 1,149,304 Cartesian pairs or 47,288 index insertions
  plus 434 matches. All three complete feasible sets match. Cold
  backward search found the same minimum in 0.212 CPU seconds; indexed
  enumeration of the whole set took 0.492. The index also won on the
  relocation tasks where three instructions were mandatory.
* Classifier experiment: all three arms found the same prices. Full
  columns first: 3,304 compositions; whole-parent refutations: 2,041,433
  with 81 witnesses; early refutations: 3,304 with 123 witnesses. The
  hybrid built only 655 of 3,888 tables but lost narrowly on total CPU.
  Keep full columns here. Frozen tactical tests recovered the broader
  evasion classifier with 30 tests instead of 648.
* In the two linked images, the narrow language admitted only 115
  windows and found no strictly shorter equivalents. Locking opaque
  effects in place instead gave 34 possible deletions at 4,871 sites.
  All proofs fit within four instructions on either side. Test actual
  reassembly before assigning any value to those sites.
* Automatic pass: reassembling the two unchanged assembly streams
  reproduced each control resource exactly. All 23 H64 and 11 H112
  deletions made it through the linker. Resource −64/−32 bytes, panel
  −53/−46 ticks. Reject on both widths despite three wins each.

## P1 rematch

The corrected patches are identical on the two lane orders at each
width. Control disks, all traces and installed tables matched P1. T on
H64 saved 615 ticks on panel and 10,447 full. H112 N saved 1,429 and
28,689; T added 644 and 10,462. H112 N+T passed against N alone as
well as P1. The separate P1 board walk repeated all 3,822 comparisons.
Advance both `p1-joined` players for integration. Keep the distinction
between measured fixed-work speed and the strength of a different binary
under a tournament clock.

## Automatic mask follow-up

The first mask build put the sed script in CMake's source rather than
binary directory. Use the explicit build path. The link audit then
stopped on an apparent jump into the last `SWAP` at H64 `0x78ae`.
The branch at `0x783a` was `66 72`: ASCII `fr` in the out-of-function
MacsBug string `nnue_refresh_white`. Check for the exact RTS, length and
symbol bytes beyond the sized function before excluding such a source.
Leave the original scans conservative. Recheck both linked programs.

Of 648 immediate long ANDs, radius zero improved 138 and radius eight
improved 195. After choosing disjoint proofs, 116 H64 / 68 H112 edits
saved 128 / 124 ticks using fresh S3 panels. Both missed 0.2%. Keep
the separately pinned [mask evidence](masks.json) for compiler work.
