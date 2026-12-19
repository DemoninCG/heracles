# D46 · Remember the questions a history could answer

After [D45](split/result.json)
`0a48866e21f6bafa9945d825900b7e655e4b7a34361afee61dde851833d9dc09`,
before sampling, measurements or calls. A led by only 0.008 ply on
transfer. Test the funded **direct alpha-beta reader only**. Start at
D40 G. D38 added proof traffic on every edge. D42 recovered safe scores
but lost time in the changed tree. Here nothing new travels up an edge.

## Claim and controls

For each stored score retain up to four **exact old predecessor keys
at their distances**. Demand equality of the relevant old and new lists,
including zeros in the position of omitted distances. A difference may
be ignored only if **neither** history could affect a retained query at
that distance. Same 48-bit identity assumption as Scope. No other
extension, static estimate, q, ordering change or weakened score.

* Only after a stock history refusal on a full TT hit, non-root non-PV
  AB, ordinary legal depth, window, flag and mate conversion. Stored
  depth ≥2. Both endpoints real, no EP, `0 < clock < 100`, ply below
  `MAX_GAME_HIST-MAX_PLY`. Require equal clock and equal known predecessor
  count `min(clock, ply-rep_start)`. On success return the original
  normalized score, propagate the **original** proof. No move as witness.
* **H**: remember all known predecessors. **P**: use the stored *future*
  proof to choose which *past* locations to remember. Only for finite
  nonzero words with clock + span <100, keep (d,key) iff some future
  `1<=i<=span` has `d+i` even and ≥4 and the predecessor hits the mask
  (all 12 fingerprint bits for a singleton). All other words and near
  clock crossings require the entire list. Never truncate an overflow.
* **B**, **J**: H, P respectively but forget all records on each new
  `search_go`. If the known history reaches the root, retain the search
  ply as an anchor and omit the root and earlier positions, which are
  immutable. Require the same anchor. Otherwise use no anchor. Keep
  earlier turns possible in H/P, including through resets and TT age wrap.
* Each policy gets **4,096 × 32 bytes** in the reserved 128 KiB. Index by
  low 12 bits of physical slot number, 5-bit exact remaining tag, clock
  (zero invalid), known, anchor, four distance bytes, four low longs and
  four high words. On **every** actual write of depth ≥2 invalidate the
  indexed cell before possible publication, even on failure. Shallower
  scores never read it. Move-only updates retain ownership. Every
  post-clear eligible TT entry must have passed this writer.

Why this suffices: the left boundary relative to the current node is
the same. Every real reversible continuation sees the same clock.
Current and internal positions agree. For each eligible older distance
the two old keys are equal, or neither can match **any** required
descendant at the relevant distance. Null cuts earlier repetition
dependence and a reset cuts both. Special evidence, including source
draw needs, is transferred only with the entire relevant prefix equal,
so a required distance still backs up to exactly the same ancestor.
No claim of invariance of selective search to different ordering.

## Reference, cost and verification

* Shuffle concatenated TWIC [1615](https://theweekinchess.com/zips/twic1615g.zip)
  `5e66c775967bea9512936a554ca97eaff7da6e4c03cc461b788ef39c6840f83b`
  and [1616](https://theweekinchess.com/zips/twic1616g.zip)
  `c4a69317f9ef56541c428d5bc8259062d5e9d58657e8e715dc643d48812e97d5`
  with `Random(321246)`. First 192 distinct unused 6/8/10-ply symmetry
  triples, D43 exclusions plus D43 starts and D45 targets. One new
  target per game, first eligible in a shuffled list of absolute plies
  40 through min(120, supplied game length), with warm and target
  symmetry keys distinct and unused. No claim or terminal at 10 plies,
  warm or target. At least two legal moves on both searches. Force
  recorded moves, D45 caps 65,536 warm and 102,400 two plies later.
  New game, clean caches. First 96 design, other 96 transfer. No score
  information in sampling; no game, teacher, guest or release-deck use.
* Per block: plain G; G observing all counterfactuals; four independent
  active policies, each with and without the checkers. ≤323 million
  counts total. Preserve every submission, iteration, bill and raw
  events. Verify moves and endpoints independently. Preflight fallback,
  pass, clock, EP, overflow, owner changes, root anchor and true blocker.
  On a failure stop for diagnosis and document before proceeding.
* Host reference: actual writer serial, full original predecessor arrays,
  independently reconstruct eligibility and every projected comparison
  on denied hits. Require agreement including after overwrites, protected
  updates, imports and later turns. Retain the ordinary 4,096-bin audit
  and D41 full-key trees. On differing histories verify **every**
  retained possible repetition against both histories. Track linked
  writes/imports. Require exact iteration and submission agreement with
  the separately compiled compact versions. No port on an unexplained
  grant. These are still host results.
* Stipulated 68000 clocks: 20 per actual TT write, 112 additional per
  depth ≥2, 64 per attempt to encode a qualifying history, 56 per
  predecessor examined (+64 for P/J filtering), 80 per key retained,
  48 per successful encoding. Charge encoding at store and at probe
  after endpoint and tag tests. 28 per denied AB hit, 100 per qualifying
  depth/window attempt including tag misses, 124 per comparison, 60 per
  grant. B/J add 4096×24 per search to clear validity. Record actual
  traffic through every completed depth. Convert at **14,000** clocks
  per count (slightly below D40 ordinary); report also at double cost.
  Include overhead inside nested forecast opportunities. No assumption
  of compiled speed or available installed bytes.

## Test the selector on a changed tree

* Cheap design baseline: pooled union of completed G intervals after
  each available probe through its return, minus tolls on all G work.
  New selector: buy repeated use on design. Primary metric is **pooled
  percent saved after tolls to the deepest iteration both completed**
  (D42), previous common depth as diagnostic. Both selectors use target
  turns only, including early exits, warm up every policy separately.
  Also report warm-up savings, target median, signs, depth change at cap
  and changed submissions. Ties G (pass, zero) then H P B J. The new
  selector nominates. Seal both before collection on transfer. Retain
  the more expensive selector only for ≥1 pp higher actual transfer
  net with no greater loss in total target plies.
* Compare the same information change in anonymous D39-style menus:
  Jev, Gemini Decision 2, Astra medium, two orders `B J G H P`,
  `P G J B H`, same IDs in order as D39. Include the pass and all four
  policies. Forecast, tolls, counts, disagreements at baseline; add
  actual design net, median, double price, depth and changed moves in
  the enriched packet. If fewer than two active policies grant on design,
  skip calls. No retries; invalid or error = G. Log all decisions, compare
  second-block mean regret to best of five and uniform, order flips.
  Retain enriched menus on ≥0.5 pp less mean regret with no model worse.
  No transfer outcomes in packets. One task, no method winner inferred.
* Only the deterministic live nominee can fund further development:
  active, ≥1% pooled target net and nonnegative median and double-cost
  pooled net in **each** block, ≥20 target roots with grants per block,
  at most four total plies lost per block and clean audits. Otherwise
  park this design. Any ordinary/late replication, Mac prototype or
  playing test needs its own lock. No substitution or promotion.
