# P4 laboratory log

## Ranges

Ignoring piece legality and selecting the most positive / negative
piece independently on each square (up to 32 distinct squares),
pre-scaling by eight is safe for 47/64 and 75/112 lanes. Only 16/32
and 20/56 complete **existing** pairs are safe. Just 4/16 and 3/28
existing four-lane groups would work unchanged. Reject blanket
doubling before any build. The H112 signed maximum magnitude 7,257
is slightly tighter than W2's sum of magnitudes 7,291. The alternate
48/64 and repeated-square relaxations are diagnostics: the Mac
refresh path holds 32 distinct piece pointers. The 32-slot bound
must also hold after applying any lazy chain before readout.

New hypothesis: delay the second doubling of an unsafe lane until
we know it is indexed. The two neighboring sums have independent
scales. This avoids losing the one-step saving on a group just
because one sum can overflow. No neural retraining.

The P1 fit tables predict 64.54 / 209.39 clocks saved per readout
for late doubling at H64/H112 and 238.26 / 414.93 for mixed scales,
excluding loop effects. At H112 228,371,100 indexed accesses need a
doubling in the late arm; only 31,647,112 remain in mixed. Enumerating
the independent four-lane tiles and composing gives the same minimum
as picking the largest safe scale, including the byte tie-break.
The two available clipping constants suffice after the pointer step
becomes an LEA. Retain the original MOVEM-4 batches and store flags.

The linked verifier decoded the P2a H64 reader and checked all 288
paths. Substituting displacement 2 for 3 in the borrow path failed
at (−990, 20): the requested byte offset is odd instead of 82.

## Boot and arithmetic preflight

Reproduced H64 at 154,313 ticks, including the complete disk. Its
flat body is already exactly the generated one. Late and mixed
production / diagnostic fit and publish at 1,560 / 1,680 ticks
(JIT and interpreter). H112 lean recovers 10,212 production and
diagnostic bytes by itself, exposing 10,240 free disk bytes.
Panel unchanged even by subset: 50,226 / 73,682 / 53,382. Packed
installs at 129,189 / 129,268, successfully reconstructs the
original linked segment offline, but the driver failed to see TT
publication at 3,000 ticks. First build series peak 76.1°C.

Cold arithmetic audit: Mac forward captures are assembly (32-bit
modular arithmetic). The C backfills subtract the destination
*before* adding the source, then restore any victim. Each partial sum
is over ≤32 distinct squares, including en passant and promotion.
For either direction of castling the four squares are distinct and
each rook subtraction precedes the add. Within a view the XOR is a
permutation, even on the inverse walk to the last mirror crossing.
All scaled sums are multiples of four with magnitude ≤32,764, hence
the mathematical packed integer fits signed 32 bits even at
`±32764*(65536+1)`. This justifies the original left-associated
signed C operations on these paths. It does **not** justify arbitrary
reassociation, or C `previous − from + to − victim` on a capture.

## Selection and stale mailbox

`late` 154,038 ticks (275 saved; 309 required), `mixed` 153,418
(895 saved, including 620 vs `late`). Only `mixed` qualifies. Freeze
both designs and the generator. All 288 linked paths per H64 build
checked. Both passed all 800 artificial interpreter readouts plus
3,018 ordinary, 198 crossing and 606 other children, and the installed
tables invert to the original. All 2,168 stored H64 vectors agree
with subtraction in the new representation. Peak 76.0°C.

The initial packed disk actually draws the board. It has *three*
`HRC1MAIL` addresses in the interpreter at tick 2,400: 0x3c812,
0x287eac and 0x29f004. Only the third has a TT; `FIND` stops at
the first. The same failure occurs on the diagnostic and both
emulator cores. Keep that negative result; try a separate `packed1`
bootstrap, charging it for the fix. Initialize the leading byte to zero
and publish the 'H' on the live mailbox after setting its TT field.
Keep the driver and the 2,400-tick limit. Check for stale copies on
both cores on every control.

`packed1` succeeds: at 2,400 ticks only 0x29f004 remains on both cores
and both builds, TT 2,097,152. The old failure observed on production
also reproduced at different stale addresses on its diagnostic. The
corrected loader publishes by 2,280 ticks (both cores), has 224,002
free heap bytes in the diagnostic, costs 129,189 / 129,268 resource
bytes and ties the unexpanded H112 panel exactly. Peak 74.0°C.

Added a delayed-read interpreter challenge after the H64 selection.
Check *every* nonempty interval of three legal lines including en
passant, both castles, promotions, captures and repeated king mirror
changes. Start from a refreshed root, accumulate pending moves, read
only at the end, then check all slots on unwind against an independent
view rebuilt by scanning the board. All 177 intervals / 977 readouts
passed H64 `mixed`, including the dirty flags and step metadata.
The reader, refresh and update machine-code checks match production.

H64 `mixed` full 2,310,350 ticks (+0.65271%); ordinary / late / second
674,696 / 910,758 / 724,896. Unchanged H112 lean expansion panels
`flat` 176,324, `late` 175,435, `mixed` 174,746. Every increment
cleared the panel gate. `mixed` fits at 154,405 / 154,514, giving
2,560 free disk bytes and 219,912 diagnostic heap bytes. Every lean
expansion publishes by 2,160 ticks. Two linked readers with 504 paths
each passed per disk. Same artificial, child and delayed-read tests
as H64; 7,616 direct, zero stored move vectors. Peak 76.4°C.

H64 `late` full 2,321,352 (+0.17567%) missed the cutoff a second
time. H112 packed1 panels tied lean on **all nine** subset prices.
The packed1 mixed diagnostic retained 216,302 heap bytes and the
full caches. Both cores published by 2,280. The chain challenge passed
all 977 checks. Full 783,605 / 1,037,987 / 842,771 = 2,664,363
(+1.56518% vs P2a). Packed1 recovered 24,517 / 24,538 installed bytes
over lean mixed. No compression credit from fitting this expansion:
it fits without the loader. Peak 76.4°C including panels.

H112 uncompressed lean full: flat 2,690,632 (+0.57358%); late
2,676,908 (+1.08920%); mixed 2,664,365 (+1.56510%). All pass
incrementally, including strict subset improvements. Lean mixed
783,605 / 1,037,987 / 842,773. The two-tick aggregate difference
to packed is below the cutoff and two subsets tie. Prefer lean.
Minimum untouched search stack 33,552; peak 76.5°C.

Pinned the 30-file archive (`8f46aca8…`). Decision and linked-proof
replay passed, and all five qualified UCI executables, applications
and tournament disks matched independent builds, including the
corrected compressed loader. Standard-library extractions passed
for H64 mixed and both H112 mixed keys. Rebuild peak 75.2°C.
