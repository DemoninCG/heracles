# D49 · The next exchange threshold is the entire arithmetic state

After [D48](bargain/result.json)
`71550a52bd02f384607aa56aa608e73f17cf29907e6ecdb4ec50f8586f238307`.
Before assembly, builds or timings. Parent [D40 G](threshold/G.json),
same search, poll points, evaluation, full TT, reserved bank, System 6
and host C. Only the guest `see_ge` implementation may change. G has
six linked calls at five source sites, board pointer at 4(sp), move and
margin words at 8 and 10. Evasion needs its own `find_lva` (three more
linked calls); leave that assembly routine in place.

## Code field

* **F**. D48's single frame with no terminal normal removal. Implement
  the register and two-byte undo idea from [SF](bargain/writers/SF.json)
  without a subroutine call. Replace swap and result recurrence together:
  keep `T = swap + (res XOR 1)` as proposed for querying by
  [Splus](bargain/writers/Splus.json) and [Lplus](bargain/writers/Lplus.json).
  Operator extension: the next T is exactly `1 + value - T`. Thus the
  **same** subtraction both decides whether to quit (`<=0`) and sets
  up the next scan. Recover res on exit by comparing scan side with
  board side, complementing on a hit. The initial T uses the difference
  of two incremented values (including empty) plus margin. Use 20001
  to demand existence after removing a king. Save at most eleven longs
  plus 18 words. No calls. First pawn or first minimum nonpawn even on
  ties, original occupancy including the target, ignore pins.
* **X**. F plus D48 early witness on improving verified sliders, including
  post-king existence. A knight/pawn already ends the scan. A verified
  king can also prove existence only in the post-king mode. No outside
  table or preload permitted. Use identical nonking limit handling.
* **D**. F plus Lplus's deferred king test. The original list starts with
  a king but a listed square may now be empty. Only when no other
  nonpawn was found, check adjacency AND actual occupancy at that slot.
* **Y**. Both X and D. No other variants. Operator ports for all four;
  D/Y are the model-augmented field. No new requests, labels or games.

## Checks

1. Exhaust the two arithmetic transitions, including equality, both
   parities and zero, and the king sentinel. Check the linked widths,
   value words, external references, caller cleanup, exact evasion
   routine (normalized relocations), and D40 gateway. Preserve G host
   binary. Prove production and diagnostic exchange kernels identical
   modulo checked relocations. No unobserved stack bytes read.
2. Exercise a separate diagnostic on the interpreter against the G C
   routine and a geometric oracle. Use all destinations, colors and
   attacking types, slider obstructions, seeded multi-piece cases,
   both castles and double pushes, author examples, disappearing kings,
   competing equal-value recaptures, and constructed 18th clear with
   and without a king there. Include a case that would change the answer
   if the cut were one too late, and one if it preceded the king probe.
   Check exact 0/1, preserved D2–D7/A2–A6 and board prefix including
   guards, lists, indexes and side. Disallow any other board write by
   inspection. Require ≥20,000 checks per arm. Keep generator, digests
   and coverage, regenerate offline. Diagnostic inputs may use non-game
   positions to exercise rare paths. No execution of author text.
3. D40 physical checks including live boot tables, both update paths,
   patterned 128 KiB tail and nine short searches. D37 resource minima:
   4,096 installed bytes free, 262,144 observed heap free, 32,768 stack
   slack, full 1,572,864-byte TT, at most 2,400 ticks to publication.
   Stop on an unexplained difference. Allow one documented mechanical
   correction before timing. Never repeat timing to improve a result.

## Decisions

Seal rank by sum of nine ticks, tie G F X D Y. Compare adding the one
author mechanism to the same short selector on G/F/X. Retain adding
such a side proposal to a funded field for another rehearsal if the
winner improves the second saving by ≥0.10 pp of G with no ordinary or
late loss. Also report both paired effects of X and deferral; keep each
as a standalone primitive if its mean marginal gain across the other
factor is ≥0.05 pp on ordinary and second and nonnegative late. Report
simple uniform regret and whether picking the smallest exchange body
would do better. Discovery comparison only; no change to short selector.

Full handoff and all 299 JIT submissions for **each** new eligible arm;
reuse G's fixed-work records. Only the full field's short winner may
advance: ≥0.50% ordinary and second and ≥0.25% late vs G on JIT, then
the same gates and 299 submissions on interpreter. No replacement.
Require fresh-root production application identity via the G chain and
repeat the kernel and short checks for exact development acceptance.
Report cumulative speed vs SprintAD. No playing-strength inference.
