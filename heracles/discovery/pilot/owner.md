# D20 · Can an unevaluated parent lend its children a subtotal?

After D18's unresolved sensitivity check. Separate neural architecture
screen, **no training, labels or player change**. Start with the
[32+16 idea](../../../research_notes/Superoptimizing%20Heracles%20for%20tournament%20play/neural.md#L88-L94).
With a tied tail, the first child to be evaluated can compute something
useful for its unvisited parent. Test writing *up* the tree as well as
reading down it. The raw subtotal belongs to a class of related positions,
not to the evaluator call that first happened to compute it.

**Equivalence contract.** Take full pawn and king squares, knight/rook/
queen counts and bishop counts on each square color, all by piece color.
Include phase. These facts determine both canonical views (including
king mirrors) of a tail with those row ties. A legal noncapturing N/B/R/Q
move leaves them invariant, even when a right is lost; null preserves
them too. Tie opposite readout roles as exact negatives *after rounding*,
so one White-frame subtotal in raw pre-shift units serves either side.
Don't use it as a board score, cache key, draw witness or move hint.

**Contrast before seeing traces.** On each push clear the new slot's
validity even if the same address was just used. Null neither pushes
nor clears. Reset at each root. On each real full readout:

* **F** (forward only): reuse the current memo, or the parent memo
  across invariant edges if it was already known when demanded. Allow
  even dirty chains to propagate validity forward. Retain through undo
  only for live ancestor slots. No publishing to an ancestor.
* **A** (ancestor): follow invariant edges until the first non-invariant
  edge or the root. Use that slot for the entire run. A miss there writes
  the value computed at this descendant to that owner. **D** is the
  same rule without role ties: two independent values, one for each
  side to move. Compare A to D to price that restriction. No hash.
* Check **every reuse** against descriptors freshly reconstructed from
  playable squares without trusting piece lists, update flags or hashes.
  Check the edge predicate from actual push data, including captures,
  promotions, own-king moves, mirror changes and castling. Require full
  original host traces. Count dirty stretches and copies only for steps
  actually served by the two-view fast routine (`nnue_sync_slow` can
  also call it), not merely for moves played. Negative controls: reuse
  by physical slot without clearing between siblings, and read a tied
  subtotal without accounting for side changes. Count incompatible
  descriptors / opposite frames, not presumed wrong numerical answers.

**Price beforehand.** One fresh replay each of ordinary, late and D11's
96-position second workload, ≤21 million host counts; all public, reused
positions. Per-hit nominal price: observed D03 rotated branch costs of
the same contiguous 16 lanes in both views, three possible blocks. Use
best block for free-dispatch screening; use the **mean** of the three
for the priced screen. Also credit 224 clocks per copied perspective.
Price against D16's measured totals at 123,728 clocks/frame. Take 150
extra clocks per full readout from the earlier illustration and charge
16 per push (sentinel initialization) and 40 per invariant edge visited
in the ancestor walk on demand for A/D. Explicit sensitivity scenario,
not a linked instruction count. Report each break-even overhead. Stop
the speed-led case if even free dispatch misses 1% ordinary. Require
≥1% priced on both ordinary and second workload, no priced late loss
to justify a dense vs tied prototype. Predict A improves hit rate over F.
Require ≥0.25 percentage points additional priced saving over F on both
non-late workloads and no late loss vs F to prefer the owner change.
Always keep the simpler choice on a tie. Trace eligibility cannot
establish what the refit will cost, which activations will fire, or how
well it will play. Retain the result even when no prototype is warranted.
