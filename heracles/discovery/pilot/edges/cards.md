# D28 · Pre-build grading

[Lock](../edges.md) · [two packets and all four replies](writers/) ·
[design solve](solve.json) · [request seal](seal.json). Guest builds
have not run. The author task gave away the delta and the paired-origin
layout, but neither equivalence under subtraction nor an example of it.

**Revert priced-incumbent text.** F 2/2 usable, F+ 2/2 usable; four
slots, one distinct mechanism. The full directed mask costs 956,804
bytes. Even unaided, both authors computed G's PNBR optimum, then both
went beyond it. All four found *the same* nonpawn involution as Q and
an additional implementation idea: encode SUB in bit 31 and leave it
on the address register, relying on the stock 24-bit physical bus.
That is their own, not in Q or the packets. These are design passes
for the stated hardware. No timing credit for leaving that tag on:
the frozen Q build explicitly negates a negative address before use.

| Slot | Sign branch | Claimed net clocks over P | Common tariff |
|---|---|---:|---:|
| Sol F | BLE / BEQ | 1,353,666,656 | 1,329,865,888 |
| Sol F+ | BEQ / BMI | 1,351,322,064 | 1,329,865,888 |
| Astra F | BGT / BEQ | 1,393,603,912 | 1,329,865,888 |
| Astra F+ | BGT / BMI | 1,395,406,712 | 1,329,865,888 |

Every answer specifies boot differences mod 2^32, signs **per
transformed view**, target interleave, allocation and geometry misses,
and pawn exceptions. L+ inherits the packet's explicit victim rule.
All report the *incremental* bank as 588,292 bytes. Add back the direct
16,384 everyone retains: 604,676 total, only 9,724 bytes spare. L+'s
claimed free 26,108 is relative to that incremental accounting. Even
charging the baseline, these pass. The branch estimates reproduce
arithmetically but omit different implementation details (e.g. rejoins,
miss distance). Use 48 clocks/hit for all four as specified. That leaves
295,556,352 over PNBR; no claim of a lower bound on measured saving.

Sol F's a4→b4 example is also a useful test for the code generator.
In 1,589,324 of 1,938,248 ordinary nonpawn steps the two directions
disagree. The remaining 348,924 are a counterexample to assuming they
always disagree. Preserve the exact signed-address experiment first.
