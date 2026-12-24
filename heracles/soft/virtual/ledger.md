# P11 laboratory log

Fixed [the comparison](plan.md) before building the guests. Of 760,599
P8 panel calls, 733,979 reached the physical clear. Its three instructions
cost 44 clocks and the final one-entry undo loop another 52, before
setting up the result and zeroing D2. Delaying the clear is useful only
if it pays for every additional comparison in the first scan. The old
native cost model cannot give those prices directly: e.g. the assembly
ends some scans as soon as it can decide the threshold.

The generator recovered a single CLR.B with an adjacent log push,
eight A0-relative uses (four pawn comparisons, list metadata, candidate,
ray and king), two continuations and a depth comparison. A4 is free
between the first push and the comparison. Exhausted 2,560 octet /
alias read cases, both side answers and 65,536 word patterns. The
native overlay matched the square **and** type after physical removal
on all 733,979 first scans at five search sites. Reproduced 1,409
false misses and 306 changed attackers for doing nothing. Peak 76.5°C.

Interpreter falsifier: white rook a5–a4 in
`r6k/8/8/R7/8/8/8/7K w - - 0 1` uncovers a8. Leaving a5 visible
as a ray blocker should produce an incorrect acceptance at threshold
zero. Three additional intentionally off-contract moves put the other
side's pawn, rook or king at the supplied origin to exercise alias
handling without assuming generator facts.

The faulty linked kernel returned `0x10111` for the x-ray: public
stack call, private register call and poisoned-register call all
accepted it; the original rejected it. Both candidates gave `0x10000`
there and `0x11111` on all three aliases. Independently reconstructed
the 718 / 692 / 722 normalized bytes and relocation lists for fault,
peel and virtual from the parent's 420 bytes. This includes the
separate A7 stride for the byte restore, both first-round backedges,
all later rounds and both price tables. Peak 72.1°C. Protocol
`831023cd…`.

| H64 | Ordinary | Late | Second | Panel | Installed | vs P8 |
|:--|--:|--:|--:|--:|--:|:--|
| P8 three | 42,645 | 63,898 | 44,631 | 151,174 | 154,766 | — |
| peel | 42,592 | 63,804 | 44,567 | 150,963 | 155,024 | fail |
| virtual | 42,513 | 63,682 | 44,508 | 150,703 | 155,056 | pass |

The **471** ticks include 211 obtained by peeling alone. The
increment of 260 ticks improves each subset but misses the 302
required over peel. Freeze only `virtual`, hunk `8d040d35…`; no
independent overlay credit. Reconstructed all linked bytes again
against production. Peak 72.0°C.

## Full and transfer

H64 665,599 / 894,933 / 714,155 = **2,274,687**, +0.26795%
throughput over P8. Installed / diagnostic 155,056 / 155,268 bytes,
heap 166,222, untouched stack ≥34,344, TT published by tick 1,560.
H112 same hunk and 722-byte kernel; panel 49,173 / 72,216 / 52,387
= 173,776 (−462), full 782,484 / 1,032,351 / 840,737 =
**2,655,572**, +0.23080%. 146,702 / 146,843 bytes, heap 227,582,
stack ≥33,720, startup 2,160. Both widths passed the full gates
over P8 and matched the differential oracle. Peak 76.5°C.
Manifest `af845c18…`. Offline replay, both `python3 -SB` extractions
and both independent rebuilds passed; UCI, application, linked SEE
and disks `a9db61bc…` / `fb08e926…` matched. Peak 68.2°C.
