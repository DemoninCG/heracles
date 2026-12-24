# P6 · Which boundary to open?

Economic question before a new proposal tournament: can a mechanical
selector find promising *cuts* across the linked engine, tell us which
extra permissions are valuable, and keep the price of the opportunity
distinct from the cost of actually realizing it?

1. Profile the exact P2a `local` panel disks on a private interpreter
   copy. Count instructions actually executed, not decoded or sampled.
   Attribute decode precharge and instruction-specific adjustments
   to the executing PC. Interrupt service, UI, etc. stay outside engine
   attribution. Validate relocation against the living code and check
   full submissions plus independent host witnesses. Use a stock binary
   for any player comparison. Develop on H64 and freeze before H112.
2. Map the hottest directly attributable costs (frame slots, call
   setup, preservation, lookup/address formation and short loops).
   Separate upper bounds, achievable lower estimates and uncontrolled
   compiler effects. In particular putting a stack word in a register
   does not delete the arithmetic that uses it. Check all three timed
   subsets and report where the rankings disagree.
3. Measure which first-exchange paths a caller could settle before
   moving any pieces, including special and invalidated occupancy.
   Retain the prior SEE/TT results, independently check the counts
   on the target and compare to frame traffic. Prefer a small
   mechanized test over a manually ported winner. Track who supplied
   the algorithms and which region decisions were autonomous.

Private builds only under `heracles/build/soft/regions/`, P2 guards.
Don't charge any savings against programs that cannot be realized under
the same disk, memory, operation semantics and accuracy constraints.

## P6a · After inspecting H64, before building

Open the staged move loop in `ab_entry`. The four linked indirect
dispatch instructions account for 0.704% of all H64 clocks, ≥0.577%
on each panel subset (rounded). There is also a range check, stage
state and nearby high-traffic frame variables. A single slot's pure
copies have at most 0.302% in the d16(FP) → register model. The first
SEE scan remains attractive but changes occupancy: an unguarded test
on the unmodified board gave 1,409 false misses. Defer that arm.

Treat each existing stage as an opaque effect. Compare restricting
the *connection* on inner edges by inferred possible next stages,
changing the *resume token* to the address of a local continuation,
and narrowing the cursor cluster. Test the three individually, the
two control-flow changes together, and both direct-edge variants
with narrow cursors. Keep `ab_entry`'s inputs, outer loop, continuation
after a yield, all chess/ordering operations and macros. Operator
supplied these mechanisms and the source mapping. The compiler must
infer states, transfer sets and joins and generate all variants from
the same tree. No manual optimization of a particular stage. No
model calls in this phase.

Require direct source checks on the pinned tree, all H64 panel
transitions against native reference, and actual Mac submissions.
Compare every observable stage entry and yield including quiet
history, not just yielded moves. Do not reinitialize the per-move
state when rejecting a duplicate. Narrow only values bounded by move
buffer length and the checked quiet partitions. Freeze eligible H64
screens by ticks then bytes then name. Advance winner plus best
qualifying single mechanism, if different, both widths, without
retuning. Use P2a `local` as sole parent for attribution. If H112
capacity fails, record a failed transfer, then consider a separate
integration experiment under identical pruned startup on **both**
sides. P2 player and incremental gates; no direct claim about games.
