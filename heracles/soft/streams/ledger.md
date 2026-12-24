# P20 laboratory log

## Development input and exclusions

H64 [P19](../stencil/plan.md) `search` passed full in 2,161,605
ticks. Start discovery on that source during the unchanged width
transfer. Require the sealed parent for replay. Two problems in
the first observer: Clang macro expansions have no direct end byte
offset, and some accepted loops are completely idle on a subset.
Decline macro endpoints. Preserve zero counts: the late panel has
**no knight iterations** here. Neither failure got to guest timing.

Scan nine engine C files, parse the one with matching direct
appends. Eight indirect macro endpoints, four other expressions,
five without a two-wire solution and four with open effects or a
different loop. Three accepted sites, all in `movegen_quiet`.
This intentionally restricted grammar rejects the very similar
all-moves walk: it must still look at the blocker for a capture.
All three were also recognized with renamed identifiers. Inserting
one additional pointer advance in each body rejected all three.

On all 4,096 pairs of board squares, the OR table can be replaced
with the two low bytes `to`, `from` in that order. Reversing
the two writes fails on 4,032 pairs. Flipping a live bit at the
last table entry prevents a solution. This is not a general table
identity: e.g. index 8 is a hole. The empty-cell guard with padded
sentinels and real origins is part of the contract. `TO88_CAP` also
fails a two-wire test: it needs a set flag bit. Two ordinary byte
stores are admissible here because the output array is disjoint,
unobserved inside the region and nonvolatile. The stack pointer
must never be the destination register (special byte stride on A7).

## Freeze before timing

The portable observer matched P19 on all 16 submissions. Report
`3ec0fb56…`, peak 70.1°C. All six native preprocessing results
matched the parent. Leapers selected a base plus displacement;
rays selected a test at entry and a back edge from the final test.

| Index | Directions | Reads | Appends | Modeled write-path saving, clocks |
|:--|--:|--:|--:|--:|
| 0 · king | 1,139,920 | 1,139,920 | 803,594 | 11,250,316 |
| 1 · knight | 326,688 | 326,688 | 248,156 | 3,474,184 |
| 2 · slider | 785,120 | 2,306,494 | 1,521,374 | 27,384,732 |

Predict `2`, `0`, `1` for the individual whole-loop interventions.
Rank using only the write cost. It ignores register allocation, outer
loop work and what GCC would have done with the unmodified source.
For the joint vs walk comparison the isolated write prediction is
42,109,232 clocks or 340.34 ticks. A full panel increment requires
about 285 ticks. For the first two sites, doubling a dead target
to address a word needs no copy. The last site must keep the
target for the next iteration. This is why the two-store saving is
14 clocks in one context and 18 in the other.

## Oracle preflight

First no-book H64 `joint` (`c3c48262…`) failed all four starting
positions and both synthetic batches. All five issued fragments
matched the independent encoder. The test wrapper had been copied
from a *handwritten* routine which protects D2 in addition to the
Retro68 C ABI. **Both** the original and new C functions save
`D3–D7/A2–A4/A6`, use D2 as scratch and leave A5 alone. Witness
in the new ray: `3401 d444`, writing the target in D2. Keep this
failed disk. Poison all nine as before; compare D3–D7 and A2–A6 on
return. Retain all eleven comparisons on the P19 assembly routine.
Change the test trampoline only. Rerun using distinct `-cabi` disks.

All six passed the corrected comparison, including 128 lists from
the four positions and their children and 2,560 synthetic lists per
arm. 34 linked instances, including 19 copies of the isolated write
and three copies of the slider in the whole-loop arms. Peak 76.2°C.
Use the relocated target symbols for checking the entire quiet
function: different data offsets on the no-book disk are expected.
The first signature probe looked in the N1 build directory; initialize
the streams lab before constructing the path. The H112 parent adds
two `Os` attributes outside the lifted function. Preserve both, map
the offsets through those insertions, and require identical hunks.
Protocol `869b93562cdbe9ce5e9ba14d379d04940669975ca391eea4f4c741310c249a8d`.

## H64 stock decision

| Arm | Ordinary | Late | Second | Total | Saved | Quiet bytes | Installed |
|:--|--:|--:|--:|--:|--:|--:|--:|
| P19 `search` | 40,434 | 59,774 | 42,464 | 142,672 | — | 1,624 | 156,896 |
| `leaf` | 40,245 | 59,485 | 42,325 | 142,055 | 617 | 1,418 | 156,657 |
| `walk` | 40,261 | 59,521 | 42,314 | 142,096 | 576 | 1,696 | 156,952 |
| `joint` | 40,160 | 59,351 | 42,234 | 141,745 | 927 | 1,580 | 156,858 |
| `one2` | 40,335 | 59,498 | 42,337 | 142,170 | 502 | 1,844 | 157,140 |
| `one0` | 40,310 | 59,617 | 42,403 | 142,330 | 342 | 1,506 | 156,755 |
| `one1` | 40,385 | 59,766 | 42,423 | 142,574 | 98 | 1,540 | 156,800 |

The frozen order `2,0,1` was right. The best individual passed,
but its 220 extra function bytes consumed 244 installed bytes.
Knight alone failed the aggregate bar. Even with no late knight
iterations that arm saved eight late ticks. `joint` beat every
individual site and both permissions alone, by **310** over `leaf`
(285 needed) and 351 over `walk`. Freeze `joint` and `leaf` for
full tests. No promotion yet. The joint savings are 15 ticks
**less** than adding single-site savings, and 266 less than adding
the two permission savings. Don't claim a positive interaction from
a winning group. [P20b](attribution.md) tests the source of these
differences. The 617 ticks for `leaf` are for changing original GCC
output, whereas `walk` to `joint` isolates a known write sequence
inside generated loops.

Independent ray counts `94221f1c…`: 176,652 slider invocations,
559,422 directions with a nonempty run. Matched the three original
submissions hashes and portable totals. Peak 69.2°C. Count the two
not-taken branches on each such direction.

## P20b attribution

All six original H64 binaries observed, 875 thermal readings, peak
76.8°C. No unrecognized executed PC. One private reading for `one0`
on second was 42,404 vs stock 42,403. Keep stock ticks throughout.
The old reference normalized to `8bef2b1f…`, including the table
and castling targets, on every no-book H64 disk. The H64 archive
preflight rechecked the six source changes, active state, opcode
fields and decision. Peak 75.8°C.

| Program | Injected clocks | Rest of quiet function | Total quiet |
|:--|--:|--:|--:|
| P19 | 0 | 464,489,752 | 464,489,752 |
| `leaf` | 41,169,984 | 347,449,844 | 388,619,828 |
| `walk` | 207,518,876 | 186,008,002 | 393,526,878 |
| `joint` | 165,409,644 | 185,296,942 | 350,706,586 |
| `one2` | 107,805,856 | 294,992,742 | 402,798,598 |
| `one0` | 44,467,188 | 377,835,216 | 422,302,404 |
| `one1` | 13,136,600 | 439,061,544 | 452,198,144 |

On every subset the template hits and clocks agreed exactly with
the independent estimates. Treating the two non-taken branches as
taken overprices by 2,237,688 clocks. Omitting the copy of a live
index underprices `walk` by 6,085,496. The 42,109,232 predicted
write clocks account for 98.34% of the 42,820,292 that separate
`walk` from `joint`. Another 711,060 come from compiled surroundings.
The 351 stock ticks exceed that function difference by 4.916 ticks.

Each individual template retained its exact price in the group.
All **2,386,944** clocks lost relative to adding site savings came
from surrounding GCC output. Even `one1` on late saved 969,366
clocks there while its injected loop never ran. The two permissions
overlap by 33,049,632 clocks. The comparison to the old compiler
does not isolate any one instruction. Outside this function both hits
and clocks tied by subset (17,008,034,094 clocks total); the missing
branch charge would add 174,670 clocks to every arm.

## Stock qualification and transfer

H64 `joint` / `leaf`: **2,147,745 / 2,152,971** full. Saved
13,860 / 8,634 against P19, 5,226 between them. Both incremental
gates passed. On H112 retained the two `Os` attributes; same hunks.
`joint` panel [46,414, 67,402, 49,525], `leaf` [46,497, 67,525,
49,617]. Both passed over P19 by 900 / 602 ticks, but the **298**
between them missed by 30. Full **2,502,453 / 2,507,729**; the
5,276-tick difference cleared the full bar. Keep both as P19 wins,
and the more limited H64 claim about opening the loops. Do not infer
that `joint` always merits its 201 / 171 extra installed bytes over
`leaf`. The larger H64 diagnostic still has 146 bytes to spare.

H64 screens 296.36 s, qualifications 515.78 s. H112 screens 159.26 s
including new guest tests, qualifications 513.52 s. Guard logged
1,494 readings, peak 76.8°C. These exclude H64 preflight, discovery,
P20b and archival work. [Full results](README.md).

## Archive and clean rebuild

P20 sealed 40 records, manifest
`3eb83af1a0c35753157ea6a6bb3066c817996ec4def682e3f6e9c198159e4b68`.
The replay recomputed all eight panel decisions, four full decisions
and both incremental comparisons. Four independent `python3 -SB`
extractions and builds matched UCI, application, linked contracts
and the entire 819,200-byte image after restoring the five HFS dates.
Rebuild peak 75.8°C. P20b sealed eight records, manifest
`6f662f0feff2292cbd75c8abebf578b44a31faa74b9a213a024039e93f46a466`;
replay matched all seven programs and the per-subset checks.
