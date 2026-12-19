# D60 · Can we recognize a useful stopping point in time?

After [D59](dividend/result.json)
`79b9f5d4f6dad6b95eab6b1a2e41752013d41981d5c0f03aac6d65baa23ce134`.
Before fitting predictors or asking authors. D59 qualified a
predictability trial. We can't know at a finish that the next level
will be interrupted, which move might be salvaged, or whether we'll
get another turn. D26's one in-flight poll lost on transfer. Instead
make a prediction at **every normal decision to start another level**.
Exposed retrospective development histories only. This is a prediction
test, not permission to stop. No new searches, teachers or games.

## One decision per search

* D58 all 3,261 Y searches, first 16 openings design, second 16
  transfer. Use D51 soft/hard limits and D58 completed iterations.
  After a non-mate finish d≥5 where the original engine continued,
  a prediction can withhold the next iteration. Replay in order up
  to the **first** prediction per search. No predictions on forced
  moves. No use of the last depth, result, actual duration or next
  turn to compute the features. Chronological labels are already
  exposed; require a second calculation from truncated prefixes only.
* A hit is exactly D59 primary, at its last finished level. Credit
  only W, the counts then spent on the interrupted level. A false
  alarm loses the work from this finish to the last completed level.
  In addition charge D26's **409,600** counts for each different
  submission on this turn (including a salvage). A final interruption
  without a successor earns zero; charge any change. Net = credit
  less both penalties as a percent of **all** counts. Show double
  change price too. This is a loss function, not a value of chess
  moves. On true hits report the actual D59 two-turn test including
  FF vs EE at B and extended EE vs FF. False alarms still need their
  own two-turn tests before policy work.

## Information and contestants

* x, a, b, c: cumulative counts and incremental counts in the latest
  three levels (newest first), each floor(256 counts / (9 hard_ticks)).
  Nine counts/tick is a round prior from D51. u: like x using the
  previous own turn's floor(16 counts / internal ticks), clamped to
  96..224, default 144 on first turn or previous forced/zero ticks.
  s: consecutive transitions with same move ending here, capped at 8.
  g, h: current and previous score increments, each clipped to ±96.
  d: current depth. The limit is known before the search; no proxy
  for elapsed time made from this search's final count or clock.
* H: threshold x only. G: x, u, x+a, x+2a, x+3a, x+4a, x+2b,
  x+a+b, x+2max(a,b), x+max(a,2b). F: each author supplies two
  integer expressions, up to 10 operations each from +, −, min,
  max, abs and multiplication by fixed integer, literals −16..16.
  Reject if conservative absolute bound exceeds 2³¹−1 on the supplied
  feature domain. No code execution. Invalid slots become PASS.
  For G and F independently cross every score with s≥0,1,2,3 and
  |g|≤8,24,96. Trigger on score ≥ threshold. Try every distinct
  design score after filtering, plus PASS. Freeze on design only.
* Rank by total design net counts **minus the largest positive
  per-opening net**, then fewer alarms (all triggers), earlier formula
  in listed order, smaller required s, larger allowed |g|, larger
  threshold. Zero baseline PASS wins ties at zero. Choose primary
  once over G, SF, LF, Splus, Lplus in that order with formula order
  across the concatenated field. No rescue. Save all nominal choices
  and source hashes before transfer scoring, verify each selected
  rule by direct first-trigger replay. Report H, G, all F slots and
  picks, mix, hindsight and transfer regret within those choices.

## Adaptive comparison

* D26 added joint prices but got duplicate proposals. Use D48's
  backward question and common design prices (best unfiltered
  thresholds for G). On **plus only**, show eight conflicting pairs:
  largest useful tails from distinct openings, each paired with
  the false alarm losing a completion or changing the submission
  nearest in lexicographic absolute differences of x,a,s,g,d.
  Break ties in capture order. No transfer cases. Predict this
  steers invention toward discriminating features. Four stateless
  OpenAI requests, Sol and Astra medium, D55 order, groups of two,
  no retries. Keep prompts, byte counts, failures and replies. Use
  the D55 request verification, separate plan. No conclusion about
  the intervention with incomplete transport. Keep examples for
  another rehearsal only if each author's transfer net rises by
  ≥0.10 pp with no increase in immediate move changes.
* Fund a separate repeated two-turn test only if the primary on
  **each half** captures ≥1% of all counts, has ≥60% hit precision,
  changes ≤0.5% of all current submissions, nets ≥0.25%, and its
  true hits give positive mean D59 shifted area **and** positive
  total shifted depth at cap. Prescribe no new clock behavior here.
