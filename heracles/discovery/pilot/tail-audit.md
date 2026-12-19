# D22 · Test the state that paid for the speedup

After D21 JIT, conditional on the selected interpreter passing. No new
training, search, inference or player. Before accepting the CA mechanism
for model work, try to break it without either the writer's description
or a second copy of its update logic serving as the oracle. D15's wrong
producer domain and D20's forced-move exception motivate the change.

* Audit the projection from the D16 source, not just the new header.
  Reconstruct each input equivalence class by board coordinates and the
  role projection using scalar arithmetic. Verify the selected halving is
  the first safe one. Check the **booted clean** CA weight, bias and LUT
  bytes in full; compare the diagnostic disk too. Require exactly the
  D21 interpreter nominee, TT size and linked make, apply, readout and
  evaluator kernels modulo named relocations. Keep the diagnostic out of
  the measured image. No comparison of instrumented timings.
* Generate moves with the Mac's actual producer. Use python-chess for
  independent legality, square occupancy, side and move flags. Reconstruct
  both **unclipped** views from scratch after each demand; compare all
  live synchronized views including those reached by inverse backfill.
  Test every live memo and every link against values calculated from its
  own board before shift. Determine sharing by comparing the two boards'
  canonical input multisets and phase, not by the flags being tested.
  Include a nontrivial miss published past at least 12 links, sibling
  reuse before an owner evaluation, null and undo, both mirror crossings,
  both castles, EP, promotions with/without victims, rejections, forced
  cache hits on dirty slots then misses, and standalone calls. Exercise
  both make entries and reverse every successful path.
* **Route control.** `eval_position` calls the assembly readout only for
  phase >6. Below that the C endgame path can still call the dense
  reader and take a copy, but cannot publish or use a memo. Include a
  phase 7→6 transition. Verify unscaled dense values using the direct C
  interface for the low-phase control, and leave endgame scaling to the
  original D21 oracle. D20's shadow gave every readout memo eligibility;
  treat it as an overestimate for this implementation.
* Compare a score-only check to the stronger state oracle on two controlled
  errors in diagnostic RAM only: disturb a known value by **one raw unit**
  before an eligible forced miss, and contaminate an unknown word before
  a dirty eval-cache hit. Predict some errors invisible in centipawns in
  both cases. Restore the word and discard any tainted cache record. Do
  not count these as naturally occurring defects or evidence of general
  fault coverage.
* One diagnostic build and ≤10,000 demanded scores, using fixed special
  positions and the first 24 public integer fixtures. No sampling on
  errors. Record any infrastructure fix before repeating. Stop on an
  unexplained mismatch. Only a complete pass permits capacity screening.
  A projected coefficient test on its own says nothing about fitness.
