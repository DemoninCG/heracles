# P11 · A virtual write with a conditional commit

P6 found **1,409** false negatives in 733,979 first SEE scans when
leaving the moving piece on its starting square. There were another
306 changed least-valuable attackers. P10 asks how an answer should
reach the caller. Now ask what *state* has to exist before we know
the answer. Can we replace the first mutating move with a one-entry
overlay, read through it, and realize it only if the scan continues?

## Development scope

Use the same P8 `three` parent as P10, separately. The operator
chose static exchange, the first iteration and the representation.
Require the transformer to find the write, log and restore, carry
the changed read contract through the scan, classify each square
read and produce a witness for each adjustment. Reject unrecognized
reads. Keep all side, threshold, type, ray and list-order decisions.

1. **Peel** a copy of the first round using physical state. Specialize
   the return to the first side, the one-entry undo and the known
   depth. Preserve the later rounds and their 17/18-entry limits.
2. **Virtual**: omit the first store and push. Use the free log-base
   register for the withheld square. Never assume it is off the ray.
   A positive pawn alias may fall back before committing anything.
   Candidate, royal and blocking-ray aliases read empty. If the
   exchange continues, publish exactly the original oldest undo
   word and byte clear before the second round.

**Falsifiers before pricing:** independently enumerate the forwarded
read decisions, including alias and zero, both possible sides, signed
word wrap and the stack representation. Check all first scans on the
P6 panel with the original and overlay in the same native trace.
Require the 1,409 counterexamples to the naive version again. Exercise
the linked kernels on the interpreter against the original with dirty
registers, restored boards, the old thresholds and targeted x-rays.
Include failure of a deliberately omitted ray check on a named case.

Price both on H64 at the stock panel budgets and freeze the fastest
qualifying (ticks, installed bytes, name). Test full and transfer to
H112 unchanged only after passing. Apply the P2 gates over P8 on
panel and full, plus the panel comparison against physical peeling
before attributing a gain to the overlay. Preserve matched work,
capacities, caches and interpreter diagnostics. No games or model
credit. Private `build/soft/virtual`, same shared guard, power-saver,
nice 15, 80°C ceiling. This is a measured change of representation
on a known region; whole-engine selection remains a separate question.
