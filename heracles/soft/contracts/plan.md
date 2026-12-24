# P3 · Can the proposer supply its own contract?

Start with [P2a `local`](../paths/README.md). The two tasks are the
repetition test R (including checked Q) and mate-distance window W
(AB and horizon Q). They are **different, adjacent** decisions at
node entry. Neither has been an optimization target in this series;
the previous gateway study changed *when* an entry is run. Fix all
entry modes, node charges, poll opportunities and their order. The
experimenter supplied these regions, the language, backends and all
controls. This measures proposals inside specified regions.

## Costs before designing the proposals

An isolated H64 host observer replayed all panel submissions. R:
1,013,117 calls, 375,273 nonempty scans, 3,933,272 visited slots,
7,144 repetitions. 7,176 high halves and 7,144 low halves compared
equal. Absence of a low-only hit is **not** an invariant. H64 code
advances two pointers and compares the limit on every iteration.
Just one 8-clock pointer adjustment across the scans costs 0.165% of
the panel. Address formation and control also matter. A FEN can have
halfmove clock > recorded ply; actual play can overrun stored history.

W: 998,722 windows, 99 lower and 155 upper clamps. No observed cutoff.
All three cases remain mandatory. The AB disassembly materializes two
stack words and reloads them on a common route. Saving 40 clocks per
window on average would meet the gate. Workload counts are selection
evidence, never preconditions. First observer build used a reserved C
keyword for a counter; fixed before measuring.

## Comparison

Use a typed, total 16-bit decision language. For R, allow even an
over-approximate set of history indices **only** if any hit falls
back to the original full check. For W, a terminal can express
different bounds or an early return. Check all semantic claims with
bit vectors, including all possible input words, not just a finite
test trace. Prove scan inclusion by asking for one mismatched index.
Code generation chooses concrete scan materializations; the C
compiler still owns outer register allocation. Check the same code
generator in all arms. No proposal text is executed.

1. **A · fixed interface.** Full 48-bit comparisons at each candidate,
   standard reversible interval; exactly clamp each endpoint then
   check the window. Two equivalent schedules.
2. **B · deterministic contract changes.** Two predetermined
   over-approximating filters / guarded short circuits. Same lowerer
   and diagnostic budgets. A B design rediscovered by C is a tie.
3. **C · counterexample guided.** Two stateless proposals per task,
   second seeing the first, any generated counterexample or rejection
   and measured residual. Supply the same language and data, keeping
   B's exact construction out of the request. Reject malformed or
   unproved expressions and charge failed attempts. No operator port,
   prompt revision or choice after lock. Fixed-size proposals limit
   proof and compilation costs; timeout counts as failure.

Each arm gets two attempts, each capped at 180 s for proposal and 180 s
for checking, diagnostic and panel together; 5 s per proof query.
Run discovery sequentially per task. Cache identical proposals within
one task and account for their original cost. Keep generation,
verification and guest times separate. Freeze source hashes, controls,
prompt generator, budgets and decision logic before C. Preflight
controls to debug the shared harness, counting those installations.
Full gates are additional, only for qualified panel finalists and
applicable comparisons. This is a small pilot at equal ceilings,
not equal consumed compute, and includes a substantial common backend.

Select by H64 panel ticks then production bytes. Promote only with
≥0.2% fewer aggregate ticks **and** strict improvement on each timed
subset on both panel and full at H64 and unchanged H112. Apply also
against both A and B before crediting invention to C. Reject a failed
transfer. Compose two H64 winners only after their individual
comparisons and reprice the whole program. Never infer Elo.
Use the [P2 guards and full gates](../paths/plan.md); keep private
builds under `heracles/build/soft/contracts/`.

### Tie and failure handling (before C)

Rank qualifying proposals by panel ticks, resource bytes, then fixed
attempt name. Freeze the best A and B that clear P2, and C only if
it clears P2 and outranks both. A proposal identical to an earlier
tree uses that earlier result and the same charged cost. A faster
implementation of a rediscovered filter is evidence about realization,
not invention of the filter. For attribution C must beat both best
controls, including on transfer. Advance the ranked list unchanged;
a missing diagnostic fit, incorrect trace or missing certification
disqualifies that build. Do not choose a new tree based on H112. If
both tasks succeed, only try the two individual leaders together,
requiring the gates over each individual too. Failures of automated
proposal/verification cost one attempt; no manual repairs or retries.

The comparison starts with two controls per class per region, each
charged for its original preflight (including interrupted link checks)
and proof. Timing is elapsed wall time including thermal throttling.
Longer full tests are outside the pilot budget. A warm cache never
creates another proposal slot. Use stateless text completions, without
tools, edits or a conversation, for the four C calls.
