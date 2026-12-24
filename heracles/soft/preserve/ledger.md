# P12 laboratory log

## Conservative caller liveness

Retain A5 and A6 even when saved. Track each of low byte, next byte
and upper word. A MOVEA.W overwrites the whole address register;
a MOVE.W into a data register does not. Check the definition fields
of move, clear, quick, LEA, Scc and MOVEM against machine words, the
branch offsets against addresses, and backward demand against a
forward may-read walk. Private calls via resolved absolute targets.
Calls, RTS, indirect jumps, undecoded or unsupported operations demand
everything. No fall-through into jump table data. Count zero-visit
sites in intersections.

P8 `three`: 17 private sites (including two zero-count Q sites).
Private make / undo / SEE 1,576,426 / 996,510 / 760,599. Public
make family 4,684, undo 4,057, SEE 0. No early castle skips in
these observations. MOVEM clocks 284,599,800 / 100,056,700 /
149,077,404 including public, 416,252,400 variable clocks in scope.
The first run took 78.29 ms CPU; normalized a tuple to a list for
JSON replay before locking `b7dce3af…` at 78.84 ms.

| Input | One per kernel | Per caller | Per site |
|:--|--:|--:|--:|
| P8 full panel | 0 | 23,456,608 | 23,470,400 |
| P9 `77` short | 0 | 2,744,960 | 2,747,152 |

The entire H64 P8 site opportunity is just 189.7 tick equivalents,
below 303 even with free wiring. AB's single make call accounts for
23,455,584 clocks (D5). Root undo drops D3/D4/A2/A4. One Q undo site
also drops D2. Same *shapes* on P9, but AB now only clears **D6**,
not D5. Do not carry masks across recompilation. P9 analysis 69.25 ms.
Decline a player using this pass alone.

## P12b · Which proof is missing?

Before extending the recognizer, record the gap. In P8, AB make's
D6/D7/A2 are blocked by calls and indirect jumps, not recognized
reads. Count the relaxation from treating typed private siblings as
preserving the nine tracked inputs without consuming them. Also bound
the effect of transparent C calls and of ignoring *all* opaque
barriers, including exits (an intentionally impossible assumption).
Keep these bounds separate from the original conservative certificate.
Find a shortest refutation or barrier for D5 on the changed caller.

47 recognized reads and 76 barriers at P8, 57 and 66 at P9. D5
stops at P9's `jmp %a0@` at PC 68,368 after seven instructions
including a taken branch. That is a **failed proof**, not a proven
miscompilation. Treating the siblings as transparent adds nothing
at caller granularity and raises the site estimate to 31,446,160 /
3,542,320 clocks. Even transparent calls everywhere only reach
30,319,632 / 3,205,984 at caller granularity; 39,944,736 / 4,222,912
at site granularity. Dropping barriers at exits and computed jumps too
gives 89,604,608 / 8,365,664 caller and 102,216,560 / 10,923,952 site.
These last two rows are counterfactuals: an unmodelled call might
consume or kill an incoming value. The unproved jump accounts for
enough traffic to merit a bounded target-set experiment.

## P12c · An executed refutation

Protocol `c9bddcf4…`. Reobserved P9 `77` with the pilot limits.
Confirmed all opcodes, frequencies, clocks and submissions, including
16,940 interpreter ticks. Recorded 115,555 / 168,597 / 108,494
continuations from the actual register call through its return and
any resume dispatch until the next opaque instruction. Peak 66.8°C.
Use the eight observed-in-code label constants as a check on the
executed targets. The 13 dispatch instructions all use the token
at FP−484, but the slot supplying its initial value (FP−450) is reused
for unrelated data. Do not silently infer an invariant from its
displacement. Keep these edges out of the static certificates.

After AB make, **54,893** first D5 reads were a comparison against
A4 after dispatch, all on a rejected move. BGE taken 2,480 times,
fall-through 52,413. An actual short trace from PC 67,494 tests D0,
branches to 68,354, clears two locals and D6, loads the token, jumps
from 68,368 to 68,150, compares D5 and continues through 68,152 to
68,156. This refutes carrying P8's dead-D5 contract into P9.

| P9 short, total 392,646 calls | Variable save + restore clocks |
|:--|--:|
| Static site | 2,747,152 |
| Intersection on executed paths by site | 2,747,152 |
| Static after splitting by zero result | 3,257,152 |
| Intersection by site and answer | 3,336,848 |
| Oracle given the entire executed suffix to the next barrier | 8,397,168 |

The static split improves three false SEE continuations (D4, D6, D6).
A fourth site would drop six registers but was never used. Even
free routing and advance knowledge of the answer buy only 26.33
ticks in total against a nominal 34-tick threshold here. The path
oracle reaches 67.87 ticks but needs information from the future.
Keep the existing contracts. Peak 74.0°C.

Reconstructed both disassemblies against the real linked files,
compressed the path evidence and replayed the six-record manifest
`d88e9f8d…` offline. Rechecked every execution count, successor,
immediate result branch and the forward/backward register sets.
Peak 67.9°C.
