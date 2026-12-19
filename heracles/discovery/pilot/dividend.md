# D59 · Does work after the last finish pay on the next turn?

After [D58](spill/result.json)
`28f26ce086e1dec5f21912202573eac1d0e1eac42d70fad402bcc38e221b0beb`.
Before tail or successor analysis. D26 charged early stops for a
different move that turn. D53 found later choices depended on earlier
work. D58 found little extra opportunity in evicted entries. Look now
at what the **surviving** state from an interrupted iteration bought.
This is a hindsight fork, not an early-stop rule.

## Matched forks

* Same exposed D51 Y legs and split as D58, all Y searches through
  absolute ply 120. Hard = D53 count stop with >1 count. From caps and
  calendar alone: 158 / 203 hard, 154 / 201 with a next Y search.
  Log counts after the last finish, W, on every hard stop. Label when
  salvage changed the actual submission. Keep the six without a next
  turn in the census. Primary = hard with successor **and no move
  change from salvage**. Show salvages separately as forced rejoins.
  Report the primary subset with source ply ≥40 too. No win labels.
* Replay all chronological searches on P with full TT and `AUDIT_PROOF`.
  Require every iteration, submission and count to match D58. At each
  paired hard stop also reproduce the complete prefix to just the last
  finished depth, checking submissions against that iteration. Call
  these states full F and early E. Play the same real move and reply
  on both. Run all four combinations EE, FE, EF, FF (T then H as in
  D53). Carry the entire table with its shadow dependencies, and
  quiet/capture history and countermoves. No time callbacks: reset
  scratch and eval cache on restore as in D53. Check board restoration,
  legal iterations and submissions, and all equal-input implications.
  No fork changes the subsequent chronological history.
* For the next turn use common count cap B = recorded count on a hard
  stop, otherwise the **next strictly higher multiple of 64**. Require
  FF to reproduce the recorded prefix and the whole answer on hard
  stops. For forced moves keep the usual one-count rule. Also run EE
  at B+K, where K = 64 floor(W/64). Require identical EE iterations
  before B; don't synthesize a salvaged move from a curve. Save early
  terminations and unused credit. This puts every whole poll of the
  withheld work into the next turn, ignoring all later opportunities,
  changing cost per count, soft stops, debit or game feedback.
* Count cap 662 million host including failures. Chronological bounds
  339,665,314; truncated calls and K each bounded by 65,747,392;
  five successor runs each ≤37,861,312 before K. No retries. One
  process per leg, retain partial records on error. Stop on mismatch.
  No guest, new training, model calls, games, or use of sealed data.

## Measurements and decisions

* Record actual fixed-count move, score and depth changes, and mean
  completed ply over the **top half** of polls through B, per turn
  equally weighted, as in D50. Also shift every EE poll ahead by K
  using the extended search. Cross-check areas by enumeration. Split
  FF−EE area by averaging the two orders of T,H; count move switches
  on all four edges. Report FF−EE, (extended EE)−FF, and FF vs EE
  changes of submitted move, with 95% percentiles on pooled means
  over 10,000 resamples of 32 whole openings, seed 321259. Keep pairs
  and repeat sources together. Don't equate changes with harms.
* Require two-turn tests in future stop screens if on **both halves**
  FF vs EE changes ≥10% of successor moves or has absolute mean area
  difference ≥0.05 ply. Fund a distinct **predictability** trial only
  if on both halves primary W is ≥4% of all chronological work and
  extended EE beats FF by ≥0.25 mean ply by area and by >0 plies at
  cap. This only prices the opportunity to retime work. No change
  to the engine, closed playing decisions or D26 ruling.
* **Discovery intervention.** Prioritize the primary forks worth
  investigating before any successor searches. Parent: largest W.
  Challenger: compare raw TT replies (absent or 12 bytes) before
  searching the actual successor and all legal children, one probe
  per position per table. Sum `(1 + max stored depth)²` over unequal
  replies, using −1 for absence. Rank descending, then larger W.
  Both break remaining ties by opening index, Y White before Black,
  then source ply. Inspect floor(n/4) per half. Predict more FF vs EE
  move changes than W alone; require ≥2 extra on each half to keep
  for another rehearsal. Show uniform, oracle and probe costs. Rules
  fixed here for both halves. No ranking by target outcomes or tuning.
