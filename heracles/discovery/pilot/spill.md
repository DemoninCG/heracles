# D58 · Do full tables forget useful answers in the middlegame?

After [D57](postage/result.json)
`d7828e1b4d5501b9f433770ec7a31012dd8becb492fa1f1a427dc62e28a6c91f`.
Before observer code or eviction measurements. D04 studied discarded
**same-key** bounds, counting a few recent evictions separately. D55
found both ways live on 6.7% of ordinary writes but 51% on D51
disagreements. Once both ways are occupied, a different position can
displace a useful hint or a bound. Is that worth 128 KiB?

## Replay and independent checks

* All 64 D51 Y legs, all Y decisions through absolute ply 120 or game
  end. Rebuild from the initial position, every actual move and every
  Y stop as in D57, using the accepted P host code. Compare all
  submissions (move, score, depth, count) with the ledger; check the
  legality of all iterations and board restoration. Compare complete
  iterations, hits, reads and writes with D55 wherever histories overlap.
  Include forced moves. D51 data are exposed. No new games, calls,
  labels, disk, policy, or filtering by result or disagreement.
* First 16 openings design, then 16 transfer, each with both colors.
  Seal the selections before transfer. Primary plies **40–120**, report
  earlier 11–39 separately, keep both complete even with no hits.
  Preflight 3,261 searches, 339,480,738 counts, at most 339,665,314
  with guards. Cap 340 million host counts, including failures. Preserve
  partial records; stop on unexplained fault. No search retries.
* Host only. On each different-key eviction remember the **last**
  displaced raw entry for that full 48-bit identity until displaced
  again; consult only on a primary miss. Keep its original independent
  `AUDIT_PROOF` dependencies. Count direct cutoffs only under all of P's
  normal TT rules, including the clock, history, ply-adjusted mate,
  depth, window and PV tests. Check the 4,096-bin shadow on every
  ghost acceptance. A protected move-only write is not a displacement.
  A main hit masks any previous ghost. The search never observes a ghost.
* **Bound** interval: after the probe through this call's actual return,
  recording zero length and interrupted events. **Hint** interval: only
  if no ghost cutoff, non-root non-PV AB, a pseudo-legal ghost move is
  the *actual* beta cutter after at least one earlier legal child. Count
  from start of the move loop up to trying that cutter, excluding null,
  razor and the cutter. Do not credit merely possessing a hint, or
  assume anything about the depth reduction for absence of a TT move.
  Union intervals per decision, separately and together. Report old
  scores, AB vs Q, raw and merged, censoring and distribution by opening.
  This is fixed-tree opportunity, not a prediction about a reordered tree.

## Design intervention

* Four physical shadows, each **8,192 × 16 bytes** (the same 12 bytes,
  full bucket word, two spare bytes). B indexes by bucket low 13, X
  by low 13 of bucket XOR resident key. Each takes every eviction (0)
  or only depth ≥2 (2). If a shallower eviction matches a 2-cache
  record invalidate it too. Compare complete keys and current bytes
  to the full shadow on hits. No age wrap within a leg. No write on a
  read. Three possible readers: T all Q and non-root non-PV AB misses,
  A just those AB, D just those AB at requested depth ≥3. Count fees on
  the original tree even under intervals. For each writer and reader:
  16 clocks per primary search miss for dispatch, 88 per eligible lookup,
  96 more per auxiliary hit, 80 per eviction plus 104 if copying, and
  X pays 24 extra per eviction or lookup. Use 14,000 clocks/count,
  report double fees too. These stipulated prices include losing probes;
  they are a screening device, not measured instruction costs.
* D35's unpriced union ranking failed. Compare **number of opportunities**
  (direct including zero or delayed hint) against **union net of fees**.
  Rank on pooled middlegame work, tie order PASS, B0, X0, B2, X2, each
  T/A/D. PASS = zero fees and opportunities. Score both on transfer
  by net percentage of total work, report regret and uniform expectation.
  Keep the priced selector for another rehearsal if it wins by ≥0.10 pp
  on transfer without losing on transfer's earlier turns.
* Fund only the **priced design nominee** for a separate active replay,
  if not PASS and on each block it covers ≥1% of middlegame work,
  estimates ≥0.25% net there and stays nonnegative at double fees,
  and combined early+middle net is positive. Otherwise park this use
  of the reservation. No alternate winner, no credit for changes in
  static estimates, no extrapolation to strength, no unsafe bypass.
