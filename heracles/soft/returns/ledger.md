# P10 laboratory log

## Before production screens

The H64 `three` PC recording contains just three executed same-function
call targets. AB and Q are recursive. `.l1_scan` has two calls, no
stack use and three constant answers (pawn hit, miss, non-pawn hit).
The earlier name for the target was known. The generator must still
recover both uses, enumerate every terminal and check what becomes
dead. The legality branch needs D2 on rollback; its clone retains
the A1 save and both restores. The check-result clone reloads D2 in
the final MOVEM and deletes all three copies. Fold the addition into
each returned constant. No occupancy, piece-list or history inference.

Collected **masked values**, not just branch counts, at every reached
`ANDI.W`/`CMPI.W`/same-target `BEQ.S` run admitted by the narrow
grammar. In a private interpreter copy all reached opcodes, counts and
clocks in the engine span still matched P8. Peak 76.8°C. Legality sees
616,600 operands, 115 EP matches. Check sees 686,635, just 75 EP and
no castle matches. Castle words are still required and tested. Of the
15 nonempty submasks of `0x8888`, 12 can reject zero for the first
test, six for the second. Including the unchanged program the local
ranking selects `0x0008` and `0x0808`, expected savings 4,414,022 and
25,352,166 clocks. Cross-check both decisions over all 65,536 words.
The combined estimate is about 241 ticks; the panel gate against P8
is 303. Test the guard anyway as a registered independent arm and
as an increment.

First generation produced a graph witness for each arm. Tightened
the instruction whitelist and required a low-word kill only when the
rewrite can affect just the low word. The first two H64 no-book
interpreter disks passed 6,403 paired calls and 5,135 SEE checks each.
Linked maker sizes are 1,644 bytes (clone) and 1,628 (route), up
from 1,464. Branches crossing new code are widened mechanically.

Guard and both passed the same interpreter challenges (1,478 / 1,642
bytes). Peak 76.9°C. Locked `4182c7c5…` before production. Separately
reconstructed all four normalized images, including the data table,
branch widths, stack restoration, backward rollback target and every
relocation, starting only from P8 object words. All matched.

| Arm | H64 ticks | Saved | Input trace, clocks / 123,728 | Parent gate |
|:--|--:|--:|--:|:--|
| clone | 150,903 | 271 | 270.61 | fail |
| route | 150,717 | 457 | 446.92–451.85 | pass |
| guard | 150,930 | 244 | 240.58 | fail |
| both | 150,476 | 698 | 687.50–692.42 | pass |

Input accounting is for the rewritten instructions, **not** elapsed
time. The old profile does not tag which caller took each early pawn
exit. Bound the unknown number of D2 saves in the second copy. The
three widened branches lose 1,726,000 clocks. The measurements include
all guest overhead. `route` beat `clone` by 186 ticks, insufficient
for incremental credit. `both` beat `route` by just 241; require 302.
Freeze **route only**, hunk `ced1b46d…`. Panel audit peak 72.6°C.

## Qualification

H64 full 665,814 / 894,699 / 714,248 = **2,274,761**. Throughput
+0.26469% over P8. Production and diagnostic occupy 154,930 / 155,142
bytes. Free heap 166,348, untouched stack ≥34,344, publication by
1,560 ticks. H112 identical hunk and 1,628-byte maker; panel 173,800
(−438), full 782,726 / 1,032,129 / 840,887 = **2,655,742**
(+0.22438%). 146,576 / 146,717 bytes, heap 227,708, stack ≥33,720,
publication by 2,160. All gates against P8 passed. Peak 76.5°C.
Manifest `def6c5f9…`, initial audit peak 72.0°C.
Offline replay and fresh `python3 -SB` extraction passed for both
widths. Independent builds reproduced UCI, resource forks and complete
disks `601ee8e1…` / `e0f0b546…` after the five HFS dates, peak 76.4°C.
