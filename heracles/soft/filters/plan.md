# P21 · Learn when an exit can disappear

Independent experiment on the sealed [P19 `search`](../stencil/README.md)
input. P20's byte rule succeeds on an untagged stream but declines a
very similar capture. With just 354,463 non-pawn tactical captures,
even an 18-clock saving per output is only 52 panel ticks. Instead
open the **guards** on tactical pawn output: 889,971 pawn iterations,
two diagonal probes apiece, each with distinct empty, sentinel,
friendly and enemy outcomes and an exceptional coordinate. The old
assembly has separate promotion handlers.

The operator supplies the pawn cut, register roles, domains, finite
transfer semantics and candidate instruction families. Use the
**existing guest** as the contract. Preserve list order, both colors,
promotion priority and the old treatment of malformed en-passant
fields even when no legal game would set one. A positive piece at
the exceptional coordinate is not an empty target. The original
promotion path ignores the exceptional field. No Board or scratch
array mutation and no extra saved registers. Retain P19 non-pawn
scans, mode 2, raw lists, Q jump and all inherited checks.

* `bytes`: keep the loop and decisions. Synthesize the two tagged
  bytes without a shift using the finite domain. Enumerate expressions
  using the origin, constants and short register operations. Require a
  solution on all admissible squares, including edges.
* `flat`: also choose short-circuit tests from register flags, bits
  and comparisons, and lower an inverted coordinate equality for the
  empty exit. Both directions see the general domain throughout the
  loop. Include classifier setup, all transfers and the last DBRA.
* `split`: allow the generator to derive a sufficient invariant for
  removing an exit, clone a loop under that test, then synthesize new
  predicates on each restricted domain. Share the rare promotion code,
  reestablishing the entry state before resuming. Require a concrete
  counterexample for an unsound weakening. Compare (in the model) to
  a fixed positive-piece then color-bit test with the same cloning
  permission. No standalone invention claim for the deterministic
  classifier if the simpler rule captures the gain.

Before stock timing, add a second **modeled** control (`hot`):
keep the synthesized cold predicates, but substitute the fixed tests
on ordinary fast iterations. This isolates the largest decision and
fits the text allowance even when `fixed` exceeds it. For split
loops also permit the hot clone to come last, and permit one register
to serve two constants with different sets of significant bits.

Profile H64 only. Match every portable submission, reconcile disjoint
outcomes to P19b PC counts and reprice the old loop. Freeze generated
sources, thresholds, traffic, clocks and decisions before new stock
timings. Require independent encoding and semantic checks on 68000
words and no-book guest challenges against the original. At most 64
additional text bytes; verify actual production and diagnostic sizes.
Stock screen all three. Pick fastest passing, then installed bytes
and key. Qualify that arm and the strongest passing runner-up if the
increment passes. Freeze before unchanged H112. Apply the usual 0.2%
and strict three-subset gates to every claim on both panel and full.
Independently rebuild and replay qualifiers. No tuning on transfer.

Use private `build/soft/filters`, shared guard (60% worker, 100%
shared, pause at 80°C or sensor loss), power-saver and nice 15.
No new games or external proposals. Keep P20 attribution separate.
