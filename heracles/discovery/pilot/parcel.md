# D39 · Return the evidence with the score

After [D38b](weft/result.json)
`a4bce376eea23880b3e93c55ea24de9fdc368ebed91e08f72fcbcca52eee86b2`,
before a new implementation, measurement or request. X1's second-block
stack charge was 0.473 pp out of 0.623. Even *without* it, the reference
starts a certificate 7,184,936 times for 6,162,060 counts. Can we change
the interface that imposes this cost? Exact Scope only. **No** X1, larger
mask, admission, search or node change. Start from the packed D37 disk,
including the reserved memory. No new labels or games.

## One producer, one consumer

* A returned selective score has one 16-bit dependency context. A caller
  needs only the **last** search actually used for a move. Prior reduced
  or narrow searches may have altered the TT but their returned proofs
  do not contribute. Accumulate a local parent word; let the edge routine
  take that word (or zero on cutoff), the child's word and board, and
  **return** the union. Reuse the original arithmetic, including reset,
  singleton expansion, pending draws and saturation. Do not negate the
  proof when negating a score. A 32-bit negate of a packed result can
  borrow into the other half. Do not store a new kind of TT entry.
* Draw/mate may still use `tt_proof_draw` and the old scratch slot. Adapt
  stores to publish the local word through the old API. A direct AB→q
  handoff or successful razor forwards the pair. A successful null
  negates/clamps only the score. An RFP return must carry a used shallow
  estimate's word even when no deep TT cutoff occurred. A failed razor
  or null reaching the move loop starts clean. Ignore the proof of an
  **aborted** search only; no writes based on it. Only checked q merges
  child returns. Preserve every counter and polling point.
* Compare **M** (local accumulation, final proof via indexed memory),
  **L** (as M, single shared return latch, no reentrant use), **P**
  (one long, proof high, score low), **H** (score high, proof low).
  No compound-struct returns. P/H require a coordinated caller rewrite;
  M and L are working controls with the same local merge. **B** = D37 P
  unchanged, always available. One mechanical correction round, no speed
  retries. Stop on unexplained divergence. Record all losses.

## Checks

* Run the forced-root preflight. On all three blocks compare the full
  host streams of AB/q returns in order (kind, ply, node, score and every
  live context), actual TT score writes with context, poll points and
  the independent 4,096-bin audit footer against B. Match all iterations
  and submissions. Require the total event counts and at least one
  nonempty proof on each block. Inspect the linked merge: compare its
  input adapter, arithmetic and outputs against the linked Scope routine.
  Require exact zero-extension/truncation where relevant, no new
  callee-saved registers and no shadow state read by the merge.
* Require the D37 installed/heap/stack/TT/startup constraints. Preserve
  D37 boot data, network, book and D32 linked scorer/update checks.
  Run the original nine submissions for screening and full handoff,
  all 299 JIT submissions on every eligible arm, against SprintAD. Only
  a qualifying nominee gets 299 interpreter submissions. No substitutes.
  A build outside the disk floor scores B and is ineligible for timing.
  Retain a speed change only on ≥0.25% ordinary and second **and**
  nonnegative late saving vs both J and B on both cores. Keep the packed
  return primitive for further work only on ≥0.10 pp advantage over the
  best of B/M/L on both ordinary workloads, no late regression vs that
  rival (JIT, B denominator). This is a development gate.

## Choosing one long run

H0 ranks by **linked bytes** of the two recursive entries plus edge
routine. H1 buys the short nine and ranks by summed ticks. Include B
and break ties in B M L P H order. H1 is the engineering nomination.
The free-size proxy may mistake more useful instructions for waste,
or miss frame spills. Does the short probe correct it? Require at least
0.10 pp lower regret on second without lower late saving than H0. No
retuning. This is an operator-supplied grammar.

If H0 and H1 disagree and at least two alternatives to B qualify,
ask Jev, Gemini Decision 2 and Astra to pick one anonymous layout given
the same design information and linked prices, with and without the
short ticks. Two menu permutations (B M L P H indices `2 4 0 3 1` and
`3 0 1 4 2`), dropping ineligible items. One stateless request each,
no retries. Log invalid/error as B. Seal all picks **before** any long
timings. Otherwise skip calls. Compare mean regret vs best eligible JIT
second saving and uniform, show order flips. Retain short probes in model
menus for ≥0.10 pp lower mean regret with no model worse. No prospective
method or playing-strength claim. Charge all builds, audits, timing and
inference separately.
