# D63 · Two instructions per search charge

Conditional on [D62](dial.md) funding, from [P](imprint/P.json).
Before new engine code or timings. Only change counting and the test
immediately after an entry poll. Same clock limits, iteration logic,
callback order, proof resets, table, search, post-child checks, GUI
and signals. No game, external service or new label. Test the two
operator codes already specified, regardless of the author outcome.

## Arms and predictions

* P unchanged. G gates the stopped read on a poll only, using the
  existing full count. B splits off D62's zero-based byte, steps by
  four with ADDQ.B, takes BEQ on wrap and keeps P's stopped read.
  Z uses both B and G. D uses G and a countdown with SUBQ.B, BEQ
  and reload of 64 at poll. Both byte designs add 64 to the 32-bit
  base before the original slow function. Decode at every non-poll
  count read, including root move shares and final reporting. The
  count change may commute with the observer-free proof reset.
* Use GCC asm goto for the byte transition only. Require the actual
  memory ALU and branch together at the three charge sites. Keep the
  normal host binary identical; the host audit substitutes the exact
  unsigned C transition and compiles the changed control logic.
* Prediction: Z saves ≥0.45% ordinary and second vs P. G's cheaper
  change will be positive. Z vs D is a test of optimizing the rare
  path when the common path already ties. Compare skipping the reload
  (choose Z) against D and the short selector on just these two. Pay
  for this distinction in another search only if Z wins by ≥0.02 pp
  of P on **both** ordinary and second with no late regression. Report
  both paired effects of the stop gate and of splitting. Keep each as
  a reusable primitive if the mean marginal saving across the other
  factor is ≥0.08 pp ordinary and second and nonnegative late.

## Checks and decisions

1. Require each arm's host audit to reproduce the D40 logical streams,
   live proof, score, key, poll and iteration checks on all three blocks,
   including both possible fused stops. Assert clear on every entry.
   Repeat the 14 D40 edge cases and test arbitrary phase, wrap, competing
   pending stop reasons, callback order and root effort at non-poll
   counts against the parent. Check full source and recipe identities.
2. Inspect each linked counter, branch and relocation, D40 gateway,
   D49 exchange and D56 writer bodies. Require the D56 live TT snapshots
   and D37/49 physical tests (both neural paths, 128 KiB canary,
   1,572,864 TT, ≥4,096 installed free, ≥262,144 observed heap free,
   ≥32,768 stack slack, ≤2,400 ticks to TT). Exercise the real guest
   phase between polls using fixed-depth returns and unaligned limits.
   Stop on an unexplained difference. Allow one documented mechanical
   correction before timing. Preserve failures. No speed reruns.
3. Seal by sum of D56's nine short ticks, ties P G B D Z. Full handoff
   and 299 JIT submissions per eligible new disk; report second regret
   and uniform mean. Require the short winner alone to save ≥0.35%
   on ordinary and second, ≥0.25% on late over P, then the same on
   299 interpreter submissions. No substitute. Require fresh-root
   application identity from repaired sources and repeat the diagnostics
   before accepting a new exact development disk. Report vs SprintAD.
