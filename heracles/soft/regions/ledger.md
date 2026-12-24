# P6 laboratory log

## Private PC observer and routing

Added counters only to a private interpreter build. Count at execution,
subtract the budget after instruction corrections and before decoding
the next instruction from the budget before the current precharge.
Mapped the living P2a `local` code by three independent anchors at
slide 0x24b86 on H64. Of 12,844 matched executed addresses, two more
were initially missed: the linear disassembler crossed a jump table
as data instructions. Verified those refill opcodes separately, and
checked **every** reached opcode in the engine span against the ELF.
No timing claims from the instrumented emulator. It saw 43,543 /
65,240 / 45,526 ticks, with identical host submissions. The selected
span accounts for 98.91–99.06% of tick clocks. Peak 76.4°C.

Host control initially missed a Python import before compilation.
After correction, SEE calls 760,599, TT probes 1,065,200 and writes
317,728 agree across the private interpreter and previous C counts.
356,437 first scans found no defender, 110,413 had a sufficient pawn
and 200,424 a sufficient ordinary price (including the pawns).
Avoiding just the frame on all no-defender calls could save 0.366%
before costs. Leaving the origin occupied would yield 1,409 false
misses and 306 changed first attackers. No blind caller shortcut.

`ab_entry` alone cost 31.08%. Direct scalar frame copies over register
copies account for 3.33%, but these are *all* slots, not an achievable
single change. Pure copies at FP−474 (ply) and FP−486 (cursor) are
0.302% and 0.284%. The identified four-instruction jump-table middle
cost 134,334,760 clocks over 3,358,369 executions. The TT base and
mask instructions together cost 0.304% before paying for any new
addressing. These components and the callee frames overlap other
possible edits. Choose control flow first.

## P6a · generator preflight

Renamed the lowering module after a collision with `discovery/resume.py`.
First compilation of the combined transformation failed because the
enum substitution matched a suffix inside a new label. Constrain
the substitution to complete tokens. Pin the original loop bytes and
check native stage entries against the independently observed Mac
jump frequency in every subset. No Mac builds before these fixes.

All six corrected generators passed. Every recorded word matched
across 3,358,369 stage entries and 1,835,940 inner-loop exits, including
the continuation seen by pruning and the history left by rejected
quiet duplicates. The 1,055,999 / 1,490,121 / 812,249 entries agree
exactly with the independently counted table jumps. Peak 75.0°C.

| H64 | Panel | Resource | Linked AB |
|:--|--:|--:|--:|
| P2a | 154,313 | 155,058 | — |
| cursor | 153,255 | 155,129 | 10,292 |
| thread | 150,351 | 155,404 | 10,576 |
| edges | 150,808 | 155,432 | 10,640 |
| both | 151,595 | 155,963 | 11,116 |
| small | 150,692 | 155,499 | 10,678 |
| fused | 151,128 | 155,994 | 11,128 |

All passed. `thread` beats all others on panel by the full gate and
is also the best single. Freeze `thread` only, source hunk
`dd87c816f0c6dae659f7ce3a918d01ec01d52f2f4fed73c835434e2a50d16e36`.
Direct interior edges and indirect resume were **worse together**
than either individually. Peak 76.2°C. H112 may not fit; specified
[a separate experiment](transfer.md) before trying that disk.

H112 original and `thread` native logs matched: entries 1,064,269 /
1,396,749 / 792,883, exits 547,009 / 750,270 / 445,819. Peak 67.6°C.
The unchanged unpruned transfer linked, but [production hcopy failed
for space](refusal.txt) (75.1°C). P6a therefore fails transfer. P6b
compares the same transformation under the matched P4 lean startup.
Extracted the common cross-core and full gate from `screen.py` for
reuse. A name collision with v34 `screen` stopped the new PC-difference
script before profiling; removed that dependency.

The first H112 PC run hit the [4, 200] clocks-per-PC sanity check
on late after matching the ordinary submissions (50,226 ticks).
Preserve raw outliers for diagnosis, move the same acceptance test
to the analyzer, leave the interpreter instrumentation unchanged.
H64 baseline extrema were 4 and 100. The fresh lean control tied
the panel, then the checker compared raw installation dates. Require
the normal exact disk match after substituting just the five HFS
dates, for production **and** diagnostic. Keep the raw disks for
timing. Peak 76.6°C.

The H64 `thread` profile finished after the Python range-check
move, so the initial on-disk script fingerprint check stopped the
diff. The stored records have **identical** original script hashes,
source inputs **and observer executables**. Replayed the saved records.
`thread` saved 32,654,324 instructions and 484,765,008 clocks inside
AB; all other measured functions together changed by zero on both
counts. Disjoint accounting:

| AB instruction group | Clocks saved, H64 panel |
|:--|--:|
| Old four-instruction table path | 134,334,760 |
| New register-indirect jumps | −16,418,656 |
| Scalar register ↔ frame copies | 248,946,352 |
| Other negative frame offsets | 39,071,592 |
| Other branches | 52,578,994 |
| Calls | −2,524,532 |
| Other memory | −7,751,028 |
| Remainder | 36,527,526 |

The strongest signal is the disappearance of **15,639,140 scalar
frame transfers**. The whole function was allocated again. This
is an accounting identity, not a claim that any one stack slot or
local rewrite would have achieved the same result. Peak 76.9°C.

H64 full `thread` 666,207 / 891,620 / 714,773 = 2,272,600,
+2.32465% at 20,464,839 nodes. Resource 155,404 / 155,616; heap
165,874; stack 34,184. The stock interpreter and instrumented
interpreter even matched absolute panel ticks 42,339 / 63,486 /
44,532. All submissions agreed with the JIT. Peak 76.9°C.

H112 outliers are real **stock** emulator charges. At PC 0x43d2
1,105 BHI.s instructions cost 1,888 clocks; at 0xdf94 95,305 BGT.s
cost 376,528. Both are members of a five-opcode family with a
zero taken cost in `cycle_table.h`. Recovered the actual taken
count as `executions − charged/8`. Require exact divisibility and
the 0…8 bound on these five opcodes only. Preserve measured prices.
The two H64 profiles omit exactly the same 134,167 taken-branch
charges, entirely in the neural reader. Check the effect on *other*
rewrites in a private sensitivity experiment. H112 peak 76.4°C.

The two H112 disassembly gaps are instead at `board_set_fen`
0x85a6 (`7001`, moveq #1,d0) and 0x85a8 (`6066`, branch to 0x8610).
Both matched exact bytes and each charge; all linked PCs passed.
The inferred table dispatcher again agreed with the native stage
stream in all three subsets. Cost 130,156,040 clocks (0.593%).
AB scalar transfers 2.853%, TT bases 0.268%. Peak 65.8°C.

## P6b · matched control

Restoring only the five dates reproduced *both* P4 lean disks.
Lean full 796,448 / 1,052,975 / 856,640 (2,706,063, two ticks
better than unpruned), 146,705 / 146,846 bytes. Lean-thread
783,011 / 1,029,064 / 841,368 (2,653,443), 147,019 / 147,160
bytes. Panels 177,290 and 173,478 with identical ticks across
the two stock cores for each. Both performed 20,465,055 timed
nodes. Throughput **+1.98308%** against matched lean and +1.98316%
against P2a. Lean-thread heap 227,266, stack 33,552. Both gates
passed; preflight reproduced the native/linked counts and H64
choice. Peaks 76.4°C / 76.9°C.

Sealed 35 records (`7c6b28ef…`). Offline replay and standard-library
source restores passed. Rebuilt all three players from fresh sources;
the UCI executables, linked certificates, applications and normalized
disks match. Peaks 73.0°C on freeze and 76.2°C on rebuild.

## Timing-table sensitivity

Every even conditional branch opcode charged according to the expected
two prices, including the five exceptional bytes. Repricing just those
taken edges adds 1,341,670 engine clocks at H64 (identical before and
after `thread`), 1,725,340 at H112. On a fresh private JIT build,
all 14 panel disks in the [sensitivity plan](sensitivity.md) matched
every reference submission. Absolute costs rose 0–33 ticks, changing
**zero of 43 unordered pair rankings and zero of 86 directional gates**
across the two widths. In particular P2a H112 still misses its extra
layout gate by one tick. [Raw results](sensitivity.json), digest
`405abfc941ebec3a520ac229aac19679b983b29383adbf80c99da2aa5d408f39`,
kept separately from the frozen experiment. Peak 76.4°C.
