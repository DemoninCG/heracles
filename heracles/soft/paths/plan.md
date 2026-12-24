# P2 · Path-sensitive contract search

Response to [§20](../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#20--gemini-neon--2026-12-21--soft-boundaries-beyond-straight-line-joins-compressed-disk-frontiers-and-runtime-specialization-answers-entries-1-910-1419).
Use **Lasso joint-compact** for both denominator and input. Keep earlier
records sealed. Separate three questions:

1. Does retaining several exits actually buy coverage? Enumerate a
   fork with asymmetric pointer contracts at 63:37; charge shared code
   once, every arm's bytes, and only the clocks of the executed arm.
   Compare unioned requirements, hot-only suffix retention, clocks-only
   retention, full path keys and direct regeneration. Use identical
   bounded repair languages; measure misses at every feasible even cap,
   not just the cheapest point. Check k=1 and 2. Scale the exit count
   and count the work of exact factorization before considering loss.
   Drop an explicit map of suffix tuples if a cheaper exact solver wins.
2. Which real cuts warrant changing their contract? Count SEE early
   exits, TT ways, and remaining move-picker exits on **H64 only**,
   checking the entire original panel trace. Inspect actual linked code.
   Price address/argument work separately from branch/frame work. Test
   the solver on machine code; account separately for a human-designed
   grammar versus autonomous selection, discovery and proof.
3. Compare fixed interfaces, deterministic changes and structured model
   proposals only where there is room for invention. Freeze backend,
   packets, controls, costs and rejection rules before external proposals.
   No operator porting in a zero-intervention comparison. Do not call an
   independent rediscovery or the best of more attempts a model gain.

Only promote a verified change after ≥0.2% fewer aggregate guest ticks
**and** strictly fewer ticks on all three timed subsets; compare panel,
then full, freeze on H64 before unchanged H112 transfer. Require matching
work, installed state, application and diagnostic capacity, 2 MiB TT,
256 KiB evaluation cache, startup ≤2,400 ticks and independent rebuilds.
Apply the same test against applicable controls before claiming credit.
The objective is better chess at fixed time; identical-work timing alone
is not a game result.

Use `recursive/caller/guard.py`, power-saver, nice 15, individual 60%,
shared 100%, suspend at 80°C or loss of sensor. Only private builds under
`build/soft/paths/`. Coordinate with the separate v35 experiments:
measure marginal compressed size before proposing any new boot format;
price removable loop and base costs before considering staging. No
assumption that the older `directed` and `open` can be pasted together:
the scanner can consume a pointer the rollback requires.

## P2a · frozen development comparison after routing

Keep the exact signed DBLT scan and strict-first tie rule. Compare:

* `stack`: optimize the existing ABI for arbitrary disjoint arrays,
  preserving even D2 and zero-extending the returned move.
* `dual`: same independent arrays but expose an inline register cut.
* `pair`: specialize the layout to search's own buffers; shared private
  register call, with the public symbol retained.
* `local`: same layout, inline register cut. GCC still pays for
  allocation and spills in the caller.

Use the same bounded terminal-copy solver and signed displacement checks,
including no-update and singleton exits. Count all four H64 ports. Pick
the lowest ticks then resource bytes among correct fits; test against
the baseline and strongest different-interface runner-up. Qualify the
best general-array control too if it clears the baseline bar. If the
strongest alternatives tie within the bar, report them as such. Measure
installed bytes, no-book interpreter semantics and normalized machine
code, not just the optimizer's internal price. This is a deterministic
backend experiment; the designer specified scan, contracts and grammar.

## P2b · marginal disk costs

Use all archived Lasso production screens at each width, including
disqualified code as size samples only. Compare deltas against the N1
input for that width. Parse the installed CODE 2 payload and reprice
with the independent v35 experiment's raw DEFLATE level 9 + 8-byte
wrapper, verifying round trips. No pruning or loader changes. Test raw
size, byte entropy and isolated DEFLATE on the changed make/unmake
span, against changes in the **whole** compressed resource. Count
pairwise rank errors, max absolute error, and false fits for incremental
budgets every 32 bytes through 1024. A hard feasibility oracle must
never make a false fit. Measure full repricing latency too.

## P2c · staging falsifier

Use all timed H112 searches from the prior joint player. Count ordinary
readout vs N1 fusion, direct and lazy-chain two-view updates, actual
bucket changes and AB probes; audit linked instruction patterns. Price
constant-trip loop control separately from root-specific and phase-
specific work. An unroll made possible by RAM or compressed space
is also available to static code given the space. Don't attribute it
to per-root patching. Drop the specified operand specializations if
even their optimistic advantage over static code is below 0.5%.

## P2d · break the independence assumption

The first fork had no retention misses because each arm could be
regenerated independently. Now allow multiple existing dispatch edges
to target one terminal block (including its RTS), with different
incoming states and obligations. Hold dispatch price fixed. Test all
pairs of a frozen family of affine pointer tasks, with 63:37 weights.
Compare keeping only each edge's own optimal programs, all per-edge
Pareto ties and a bitmask of *which other edges the same code serves*.
Check exact subset composition against independent pair enumeration.
Scale only this shared-code language; no partial block overlap or new
conditional dispatch. Report losses by hard cap and raw work.

### P2d follow-up · eliminate subset enumeration

For any fixed set of installed bodies, send each edge to the fastest
body that admits it. Thus some optimum installs a fastest body first
and assigns it every edge it serves. Try every such first block and
recurse on the remaining edges, without enumerating subsets of its
coverage. Check all 630 pairs, compare exact fronts to the partition
solver through 12, and try 16, 20, 24, 28, 32 and all 36 tasks. Stop
the new solver after 250,000 states or 20 CPU seconds per scale.

### P2d follow-up · sorted sweep

Process all remaining bodies once, in speed order, never enumerating
permutations. Track coverage after each prefix, prune leaves that no
remaining block can cover. Keep installed-set witnesses as bitsets.
Same scales and limits (250k distinct masks); measure total states,
peak simultaneous masks and attempted joins. Recheck the whole price
frontier on every scale the previous solver completed.
