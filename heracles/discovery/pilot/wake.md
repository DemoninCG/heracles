# D42 · What survives after the first rescued score?

After [D41](orbit/result.json)
`a6679925349457b9aaede5b022783ca6d1113a9ec07c1715665aa5444f27567d`.
Before any new searches. The 0.765 / 2.821 / 0.535% forecast is a
fixed-tree overlap calculation. A cached score can disagree with a
fresh selective search, even with no missing draw. Skipping the latter
also changes the contents of the table and the move histories. Test
the **one** funded policy KD2:1 from [the lock](orbit.md). No substitute.

## Two independent implementations

* Parent D40 G, host. Only on an otherwise refused direct non-PV AB
  cutoff satisfying ordinary ply/depth/flag/window conditions. Full
  table, real endpoints, valid history, no EP, finite multi word span
  one or two, strict clock. K tests every odd blocker at distance ≥3
  against the appropriate 16-bit one-step set. An even blocker vetoes
  unless it is d=2, span 2, root without rights, search ply and clock
  ≥3, and the necessary intermediate bit is absent. Check every blocker.
  No q or estimate exception. On success copy the **unmodified** stored
  proof to the stack and return the normalized score. No new store
  format. Use the same 48-bit TT identity assumption as the incumbent.
* Two builds. Fast candidate uses compact bit tables and ordinary
  score checks. Audit build uses a separate implementation to drive
  the decisions (independently generated transition sets, explicit
  enumeration of allowed future *distances*, recomputed flags and
  scores). Compare both decisions on every denied AB hit, all iteration
  and submission fields with the separately compiled candidate.
  Check every new import against the **actual** writer's full-key
  descendants, clock span and source draws before returning. Repeat
  through parents: unchanged Scope shadow on every ordinary probe,
  full paths through cutoff, reset, pass, load, save, protected writes
  and overwrites as in D41. Track proof ancestry for new grants, later
  stores and subsequent imports, including imports of old turns.
  Archive every actual extra cutoff with enough information to
  reconstruct the eligibility, blockers and descendant test offline.
  Exercise boundary failures including EP, pass, clock, small table,
  fingerprint and positive hits. Stop on a conflict or unexplained
  disagreement. One logged mechanical correction allowed. No timing retry.

## Work and readout

* Preflight `short_roots.py`. Three passes of the 248 D41 searches:
  observable G, repeated candidate with audit, repeated candidate alone.
  Original count limits, own warm state, identical supplied moves,
  no replacement of expensive or divergent histories. ≤65 million
  counts including controls. No guest, teacher, games or model calls.
  Require G's archived iterations, submissions and D41 per-root offer
  identities and prices; add the actual G **return** at every offer.
  Obtain the baseline first, seal the review choices, then run both
  changed builds. Keep late and second separate.
* At each root with completed iterations compare cumulative counts to
  the deepest depth **both** actually finished; report the previous
  common depth too. This symmetric endpoint avoids treating an
  interruption as a completed depth. Also report changes to completed
  depth at cap, moves, scores and answer by common milestone. Record
  forced returns separately. Verify legal submissions independently.
  Price the **actual** extra work through the milestone with D41's
  tariffs (even after veto) and G mean clocks/count. Compute paired
  per-root percentage saved, median, signs, double cost, and the
  pooled saving from the sums. Keep full-precision figures.
* A Mac prototype needs positive median net on **all three**, pooled
  net ≥0.25% on each ordinary and ≥1% late with pooled double-cost
  saving nonnegative, and no loss of more than one total completed
  ply per 20 roots on any block. Require all checks. Otherwise park
  KD2:1. These are funding tests only. A new disk needs independent
  host/guest and resources checks; actual strength needs fresh games.

## Discovery intervention: spend review on local contradictions

Suppose we can review only a quarter of the turns for behavior changes.
Baseline: rank by D41 **union counts** saved. New rule: among completed
offers count how many **disagree on which side of the null window**
the actual fresh return falls, regardless of score differences on the
same side. Rank by that count, ties by baseline. Both break remaining
ties by lower index. No knowledge from changed searches, even for warm
turns. Buy exactly 14 / 24 / 24 roots. Utility: submitted-move changes
found, not score changes or assumed mistakes. Report uniform expected
yield too. Retain the extra observation if it catches at least two more
on second without a loss on ordinary and late combined. No claim of
fresh-family transfer. Do not use the review rule to change the player.
