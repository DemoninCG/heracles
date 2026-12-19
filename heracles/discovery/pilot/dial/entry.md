# D62 · Entry invariant on P

Manual inspection of `d56-P/heracles/engine/search.c`, SHA-256
`fd5c3934d8e256326acd2ff91406ab8855d81f2669d8c3907d7b550d438b3602`
([P build](../imprint/P.json)). This argument is for the production
flags, single threaded search and non-reentrant Mac callbacks. There
is no write of this private static field from outside the search.

* Lines 1244–52 clear stopped before the first clock read. Book,
  terminal and forced exits can bypass counting but do not enter search.
  Lines 1323–25 leave the aspiration loop on a stop and 1358–75 leave
  iterative deepening. No retry with stopped set.
* Lines 189–214 are the only setters. Both charges in Q (406–09 and
  423–28) and the charge in AB (638–43) return immediately on a stop.
  No call between the two fused charges can set stopped. The tail
  handoff (669) returns directly. The host-only wrapper (601) is not
  in the Mac application.
* In Q the fast recursion (495) undoes and checks at 497. Ordinary
  recursion (552) rejoins at 558 after the proof step and undo. In AB
  the razor and null calls (756, 774) test at 757 and 777. None can
  launch another search after a stopped child.
* First child (1028) and scout (1060) reach the common check at 1088.
  Both re-search edges before that check (1077, 1080) explicitly require
  `!g_ctx.stopped`. Lines 1062–76 are disabled. Proof updates and undo
  are still required while unwinding. Neither can call search. Earlier
  siblings return through the same checks.

Induct from the first counted call. A set flag can propagate back out
but cannot reach the start of another charge in this search. Hence the
entry test is necessary only on a slow call. This argument would fail
for an asynchronous stop writer or an unconditional scout retry.
