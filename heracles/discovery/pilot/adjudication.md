# What the writers actually found

These are operator decisions with the benefit of source access. The
[anonymous judgments](review/) were obtained separately. Their five bits
are opportunity, state relation, dependency closure, implementable detail
and falsifier. An explicit conditional is admissible on paper. A failed
condition still kills the executable proposal. I did **not** reconcile all
of this blind to the measurements. Use the raw records for a blind regrade.
`S` here means Sol, `L` Astra; neither is the archived opponent.

## D01 · Free choices

| [Reply](free/) | First | Second | Inspection |
|---|---|---|---|
| A-S | Table the products | Fuse pending updates | Output is already a table; ordinary deltas already have a fused path. Multi-edge batching would need a separate census. |
| A-L | Square lookup | Skip zero contributions | No square multiply. The active assembly already uses signs to avoid work. |
| B-S | Sentinel padding | Square lookup | Padded mailbox and pawn probes already present; lookup already built. |
| B-L | Square lookup | Specialize a single relocation | Same absent multiply; the quiet incremental fast path exists. |

All four first choices fail the **stale target** check. They had the
survey, not the active routines. The second choices are leads, not four
more complete designs. The primary symptom motivated D07.

## D01 · Assigned choices

See [the actual inputs and cards](assigned/), [review key](review/mapping.json),
[numerical audit](fidelity.json) and [sample draw](draw.json).
Both reviewers got 11/11 small claims right, including the unfamiliar
valid layout and the immutable-reader counterexample. Each repeated the
same marks and verdict on the duplicate in each batch. Astra marked all
16 ready, Sol 12. Below, `M3` or `M4` means Sol withheld that bit; all
unmarked cards got `11111` from both. Numbers ending in 0/1 are independent
calls, not revisions. No full design was supplied to these authors.

| A card | Main relation and actual disposition |
|---|---|
| near-S0 | Endpoint 64, old coefficients × F. Even F=2 overflows a signed table word at saturation. Respect the author's rejection. |
| near-S1 | Endpoint 64, re-export head with split product. Only F=16 fits. 10.9913 cp RMSE, worse than endpoint + rounding (10.9839); no reason to pay for long coefficients on this sample. |
| near-L0 | QA128, two-bit residual relative to twice the QA64 weight, two lookup bases. Active residuals really are −1/0/+1. Floor finish: 5.3454 cp. Added stream 8,832 B. Plausible; second pointer, caller coverage and installation untested. |
| near-L1 | QA128 sign plane, two bases, rounded finish. Same 5.2985 arithmetic as the full-row group. The assembly must reclaim A2 and reload the second view. Not a tested fit. |
| uses-S0 | QA126, adjacent rows at −128/+126 are legal. But the proposed head needs an absolute **55,400** in a signed word. Reject before decoder work. |
| uses-S1 · M4 | Negated low lane, shared-zero opposing rows. New relation relative to the menus and same-direction layout enumerator; the codebook/decoder was not specified in executable detail. Supplied that and assembly allocation/scheduling. Verified as X, later Y. Do not credit those additions to the writer. |
| uses-L0 | QA128 sign plane, 129-word adjacent rows with a +4 high-index adjustment. Sampled port A9 matches full-round G, but only four HFS blocks spare; slower than G. |
| uses-L1 | Preserve QA64, add endpoint, +8 finish, displacement +2. 10.9839 cp. Simpler partial gain. Bias must change exactly once in every raw reader. |

All eight A designs recognized an endpoint/layout dependency; none
independently gave the historical interleaved `4q,4q+2` solution.
Four reached full QA128 and the endpoint, including two near-context
two-base versions. Changing the clamp alone aliases the next row or
overruns the last. Scaling the packed low lane does not scale its borrow:
the correction after swap is still one. A comparison of `uses` vs `near`
here does not separate the model, curated lines and answer variance.

| B card | Main relation and actual disposition |
|---|---|
| near-S0 | Register-call make and unmake with C thunks. Entry slots 4/8/10/16 match the old make ABI; caller clobbers, spills and every epilogue still require a linked port. Not a verified speed claim. |
| near-S1 | Undo header word, side toggle, king read via A6−54. `A6=b+310` and `D7=us` survive the old joins. Three local possibilities, not a single coupled change. |
| near-L0 · M3 | Combine origin/destination keys in D1/D0, including pawn hash and promotion exception. The rejoin question was legitimate. Closed below and measured BP. |
| near-L1 · M3 | Same delta with a D5 save in A1. D0 is overwritten at rejoin, A1 reloaded, D1 carries the pawn delta. No second measurement or independent mechanism credit. |
| uses-S0 · M3 | Search-only 0/1/2 return covering the two qsearch sites and normal AB, retaining a public boolean entry. Closest to the historical contract change. At the old sites intervening `legal++` and move/piece stack writes do not change the board or move. Protect decoded squares, use the **promoted** piece, and test discovered checks, EP and castling. The duplicate body is not the historical implementation; cost/fit unknown. |
| uses-S1 | Third paired delta, alternative register bridge. Check upper-word liveness and omit the old pawn-destination XOR; otherwise `e2e4` loses the destination key. |
| uses-L0 | Pack Undo header using zero upper byte of D3, clear index pair with D5. Two independently valid substitutions on the old big-endian layout. |
| uses-L1 | Same local header class plus extracting low byte from D4; first following board load overwrites flags. No new transaction relation. |

Count the two disputed coupling calls as **local** for uses-L0 (the
stores do not depend on each other) and **coupled** for uses-S0 (new
return ABI plus all three clients, explicit missed promotion check).
Three paired hash variants are one mechanism. Fusion of check reporting
appeared only once, in `uses`; this is suggestive, not a reason to mandate
that view or claim the full historical bundle was discovered.

### D08 · Rejoin and rejection audit

At `2728e7b:heracles/mac/m68k_hot.S`, after the replaced region ending
at 2181, `moveq #0,D0` discards the hash scratch and sets fresh flags;
`lea 256(A5),A1` replaces the postincremented pointer. On nonpawns
`move.w D7,D1` precedes list indexing; on pawns the combined XOR has
already run and **the old XOR is deleted** before the same overwrite.
A0 is reset before EP-key reads, rights-table and legality uses or dead
through the castling call; promotion takes the unchanged origin-only
sequence before entering its helper. The main and pawn hash relations
are both required even though the old pawn hash buys no search evidence.
See [literal translation](../ports.py#L66-L95) and [BP measurements](BP.json).
The reviewer identified a missing demonstration, not an impossibility.
The historical positive BH is the **whole** `4744689`, not this card
or the measured effect of check reporting by itself.

## D07 · Free choices with implementation facts

[Rule](followups.md#d07--stop-pitching-work-the-engine-already-does) ·
[packets and replies](visibility/) · [inventory builder](../visibility.py).
Evaluate the first design, not the polish of a second suggestion.

| Snapshot / arm | Survey first; second | Inventory first; second | Desk ruling on inventory |
|---|---|---|---|
| E-S | Sentinel rays; ordinary make | N/B/Q empty-destination make; picker | Pass. Real shared C dispatch, guard before mutation, ordered lists, packed delta, retain EP/rights, undo and rejection. Miss tax and test specified. Net cost unknown. |
| E-L | Skip own-check probes; SEE bounds | Unrolled strict signed maximum; quiet make | Pass. Existing C suffix scan; one-past winner, strict tie rule, remainder, swaps and ABI accounted for. Branch reach and spills unmeasured. |
| F-S | Square table; batch deltas | Lazy block maxima; readout schedule | Pass at desk. Rebuild after both swapped blocks are dirtied, invalidate at stage changes, fallback on ownership/exhaustion. Explicit setup cost and linear rival. D09 subsequently found very little eligible work. |
| F-L | Square table; ordering statistics | DBLT first maximum; readout schedule | Pass. Missing decrement on improvement explicitly restored, strict ties, existing swaps, setup and falsifier. D09 ported. |

E has guard bytes already and `board.c:845–850` already filters by
check, king, EP and ray alignment; `see_ge` also uses material bounds.
F's assembly already uses weighted-square tables. The two survey first
choices on **each** snapshot are stale and fail the desk screen, even
though conditional. For both E and F: stale 2→0, desk passes 0→2,
unclassified first cards 0→0. **Keep inventory for larger trials.**
No desk pass certifies a saving. Three of four new choices were the
same region explicitly described in the inventory. This is a possible
attention effect; the intervention provided both facts and salience.

Cost: two historical builds/profiles and source inspection, one common
inventory and two snapshot-specific sections. +1,895/+2,081 prompt bytes
per E/F request, +7,952 total; serialized requests 8,974→17,044 bytes
(+8,070 including escaping). Four calls per condition; summed latency
229.660→196.518 s. No separate operator timer; curation labor is missing,
not zero. The grade is recorded after D09, so the retention decision is
weaker than a blind, time-sealed desk grade.

## D14 and D14b · Excluding the first mechanism

[Lock](diversity.md) · [failed calls](distinct/anchors/) · [exception
before reading QS](transport.md) · [anchors](distinct/recovery/anchors/)
· [paired answers](distinct/recovery/forks/). First three requests
returned `ModelNotFoundError`; the fourth succeeded. The three replacements
have identical serialized request hashes, and QS is byte-for-byte the
original response. The exception changes the reliability row. The response
comparison uses just the 12 designs. All grades are operator judgments;
I saw provenance and the Q integration failures before writing them.

**As commissioned**, each card passes the desk test. They each state
their costs, a concrete partial failure, a simpler rival and a rejection
test. These dispositions rely on the supplied nonpawn list and quiet
domains; see below for why one domain is false. No predicted clock counts
or linked sizes accepted as measurements.

| Pair | Anchor | Independent restart | Exclusion |
|---|---|---|---|
| AS | **Shared step base.** Bias 120 spans step cells 1–239; the piece bit at `120+pc` from that base is in cells 240–255. Keeps A1 live. Also tests the intersected bit with `$44`. | **Remap classification.** Permute both tables so slider matches are `<8`, including the blocked-path A1 reload. Classified separately from AS anchor: on pure misses both edits save zero, so the first-listed shared base wins the bundle tie. | **Unroll rays.** Indexed jump to the last `k−1` blocker tests in each directional stub. ±102 fits d8. PC extension convention, forced 8-byte test pairs, exported byte differences and final branch range need a linked check. |
| AL | **Geometry tags.** Set sign for nonadjacent rays, test masked piece type in a register. No PC bit table. A successful adjacent slider needs no walk. | **Geometry tags again.** Invert sign, memory BTST uses piece mod 8, rereads the byte. Register BTST without masking would fail for a black knight. | **Shared step base.** Co-orient reverse steps with prebiased masks. `+256` formed in a register. A blocked cursor D2 is a playable square so next byte load replaces its entire live value. Count with AS anchor conservatively: both remove A1 changes by sharing a live base with the step table. |
| QS | **Raw word.** `0xff00`-byte allocation, XOR midpoint and signed doubled index; null fallback. | **Raw word again.** Zero upper word and long index, no midpoint. Same method. | **Counted loop.** Every transition removes one unknown, including a negative self-swap. Moves all stack offsets and restores D7. Independent of but already in the deterministic vocabulary. |
| QL | **Raw word.** Grade the explicit correction (`0x8000` words, XOR midpoint). Exactly 64 KiB BSS; linked fit conditional. | **Split byte aliases.** Subtype holes, add low byte without carry (`128+126≤255`); both indices below 128 as specified. | **Streaming advance.** Two postincrements consume a move, rewind only on nonzero with flag-preserving address subtract. Also split aliases; streaming accounts for the larger stated saving on a zero. |

| Kernel | Distinct usable per pair, restart → exclude | Sum | Usable slots | Pooled |
|---|---|---:|---:|---:|
| Attack | AS 2→2, AL 1→2 | 3→4 | 4→4 | 3→3 |
| Partition | QS 1→2, QL 2→2 | 3→4 | 4→4 | 2→3 |

**Retain exclusion for another development comparison under the paper
rule.** On A it buys no extra pooled family using this grouping. Counting
AL's co-oriented lookup separately makes the A pool 3→4; grouping both
QL second answers as aliases leaves the Q counts unchanged. These are
four shared-anchor pairs, not independent estimates of success rate.
The extra input was 13,018 bytes (37,144→50,162 on the four second calls).
Summed latency 220.547→186.648 s. All 15 attempts including failures:
152,649 serialized bytes, 629.570 s. Cost and sampling seeds unavailable.

**As integrated, Q was a compromised task.** `movegen_quiet` can emit
`h7h8r = 0x7fe7`. This is beyond QL anchor's initialization loop, even
with its corrected allocation. QS anchor leaves the corresponding slot
uninitialized; QS restart would read beyond its end. Both QL second
designs index outside a 128-element table, and doubled 8-bit operands can
leave a high byte set. Only QS exclusion preserves the full masked decoder:
unassisted pair sums 0→1, usable slots 0→1, pooled 0→1. Do not count the
assisted W2 repair as an exclusion hit. Keep the production lesson stronger
than the method result: future inventories need producer-derived witnesses
before commissioning, and at least one independent test derived without
the packet. A passing test against the same wrong contract is weak evidence.
