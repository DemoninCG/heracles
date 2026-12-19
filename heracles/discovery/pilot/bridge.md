# D35 · Which history actually blocked reuse?

After [D34](rungs/result.json), before a new observation. The two recent
interior proposals bought work by risking lost cutoffs. Return to the
depth gap at the [table](../../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md#find-the-search-answers-worth-keeping).
In D12, **3.061 of the 4.223%** ordinary coverage was put in one bin
called `reset_or_pass` and excluded. This bin describes the path all
the way from the root. A reset six moves ago and an *immediate synthetic
pass* have very different consequences at the probe. D12b's within-root
rescue is closed. Here use neither the game prefix as a namespace nor
additional TT storage. All arms are observers only.

## Demand

* Reproduce every D12 denied non-PV direct AB cutoff, including the full
  trace digest, actual score writer, flag, depth and mate normalization.
  Add denied direct q cutoffs. Current-turn and older separately, all
  plies, resets, passes, identical and different histories, including
  positions loaded from FEN. Include zero-length and interrupted calls.
  No use for shallow static substitution in this experiment. Check every
  submission and iteration. Use the 56 ordinary and 96 late D12 searches
  first; seal choices then measure the 96 second ordinary fixtures from
  D11. All exposed. One D20b replay, 20,695,976 counts. On an infrastructure
  failure stop before a new lock. No model calls or games here.
* Classify the source and destination separately as **immediate** virtual
  (`rep_start>ply`) or normal. A real edge after a pass is already normal.
  For the rest use the independent [4096-bin shadow](../../trials/proofcheck.h)
  to partition refusals: pending source draw or clock terminal; possible
  clock crossing; 12-bit predecessor hit; remaining compression losses.
  No shadow result permits any reuse. Price direct cuts by their count
  **and** by the union of `(probe,return]` intervals over the whole
  workload; never add overlapping claims. Keep the old path categories.

## What could a different contract express?

* The current implementation unconditionally replaces a pass writer's
  context with `PASS+clock`, even if the retained result never looked at
  the prefix. Capture the word **before** overwriting it. For virtual
  probes, a real writer at a different clock, and vice versa, retaining
  the original child evidence can matter more than a wider mask.
* Price three nested **sufficient tests** for a one-off direct return
  whenever either endpoint is virtual, under the original clock and
  board-history bounds. Z: retained proof word zero. T: also portable
  clean short words covering at most three reversible plies. B: also
  any clean finite word (below `f000`) with a real writer or, at a
  virtual writer, no hit on the *writer's own key bit*. A virtual writer
  could have searched through a cycle back to itself without the usual
  repetition check; the pass position was never in the history. Four plies
  are required for such a cycle. A real writer relying on a discharged
  return-to-self draw would instead have a long or special word.
* For nonzero words require source **and** destination clock + span <100.
  For a normal target require the ordinary predecessor test (including
  singleton fingerprint), without the sign shortcut. For a virtual
  target there are no predecessors. Independently reject a proposed hit
  if the wide shadow has any required draw, a longer span, possible
  clock issue, predecessor intersection or possible new self-hit at a
  virtual source. Opaque imports, sentinels and old pass evidence are
  not permission. This is a price for redesigning both writer and reader;
  it is **not** an authorization to propagate one of these TT results.
* Separately price actual **real → real** compression loss where the
  original shadow sees no reason to refuse (W, impractical upper screen
  for distinguishing additional low-key bits). Split by source span 1,
  2–3, 4+. Price also the remainder left by B and W together. Archive
  per-root totals and at least a largest example per nonempty group.

## Selection change

D33 rewarded large numbers of nearly free events. Rank the next design
task by **recoverable work**, not refusal frequency. Compare selecting by
successful opportunity count versus union on ordinary, over Z, T, B
and the three disjoint W span bands (ties in that order). No pooling
late. Score the sealed choices by second-workload union. Keep union as
the routing feature on this task on ≥0.25 pp lead without losing late
coverage. Keep the full accounting for diagnostics regardless. A
frequency win or tie cannot make the sum of nested prices legitimate.

Permit a compact design study for B if gross B covers ≥1% ordinary
and second and ≥0.5% late. Price the additional self test separately;
prefer T unless B beats it by ≥0.1 pp on both ordinary workloads. For W
require ≥2% ordinary and second **or** ≥5% late *and* ≥0.75% on both
ordinary workloads, because changes there could tax every merge. Apply
these funding tests to B and W separately, before any model calls,
implementation, changed search or machine work. Otherwise park that
avenue. Report maximum affordable clocks/count at D32 mean prices;
this ignores changed traces and the cost of guards. No strength claim.
