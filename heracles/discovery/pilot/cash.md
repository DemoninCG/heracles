# D26 · Can we return time while a root iteration is in flight?

After [D25](recovery-fit/result.json), before new searches or author
requests. Return to the tournament clock. A post-hoc look at D17 found
little evidence for a crude opening-to-middlegame multiplier: mean debits
on moves 6–10 / 11–15 / 16–20 / 21–25 were 11,579 / 12,498 / 12,072 /
11,653 ticks. Hard stops are only 1,598 of 19,655 decisions. A move that
ends *normally* can still spend a lot on its last iteration. Test whether
we can recover some of that work before committing to a different policy.

**Motivation.** Heracles already looks at stability, falling score and
winner effort between depths (`search.c:1330–1395`), as does the
[Stockfish 17.1 iterative loop](https://github.com/official-stockfish/Stockfish/blob/sf_17.1/src/search.cpp#L460-L525).
[Time management survey](https://www.chessprogramming.org/Time_Management):
soft optimum vs periodic hard checks; history of extra time after fail-low.
The existing soft loop has no information from the *current* unfinished
iteration. A challenger that just beat a reduced scout is not a legal
substitute for a finished root result, but **can ask the clock to wait**.
Likewise the incumbent can earn an early exit by surviving its own search.
Only stop advice may change. Never submit a scout, assume an aspiration
bound is an exact value, skip the usual unwind, or increase the hard limit.

## Host screen

Use [TWIC 1612](https://theweekinchess.com/zips/twic1612g.zip)
`22e36f92673bdabdf56605aadb6e9dfcca4bcb6b2692771a5e361df67fdd7303`,
seed 321226, shuffled game order. As D18, exclude prior public keys at
plies 8/10 and samples, adding D18 and D25. One new six-ply cluster per
history within this study, games ≥26 plies. Uniform legal ply 12 through
penultimate with ≥2 legal moves and no claim or terminal. First 512; stop
if short. First 256 for design, next 256 for transfer. No sealed decks.
Odd indices warm a 10,240-count search two plies earlier, even cold.

* SprintAD, complete prefix, one synthetic tick per count. Run the actual
  stop policy with soft/hard 102,400 / 204,800; the usual 64-count poll.
  Observer must agree exactly with independently compiled stock through
  every iteration and submission. At the **first poll at 76,800** (¾ soft),
  log ten facts. Also perform a real stock abort there by max_nodes.
  Require the same trace up to interruption, and that ordinary salvage at
  the poll predicts the exact interrupted submission, score, depth and
  count. Stock already stopped? No action, identical submission. Three
  searches per history, including all warm-ups ≤265 million counts. No
  rerunning changed branches; one documented infrastructure correction
  at most. Retain logs. Same host stop model throughout, not Mac ticks.
* A–E from the last completed iteration: stable for ≥2 increments, stable
  for ≥4, winner work ≥40% of that iteration (including retries in the
  denominator), no drop of more than 8 cp from previous iteration, same
  test vs previous turn (true if unavailable). F–J from the interrupted
  depth: `root_best_ok` is the last completed winner; this also holds
  with `root_score_ok` ≥ its old score minus 8 cp; some other move is
  `root_best_ok`; some non-first root move has triggered a full-depth
  re-search after a reduction or a full-window re-search after a scout;
  some aspiration pass has failed low. Reset I and J per depth, not per
  retry. `root_best_ok` has exactly its existing lifetime. Use none of
  the future events in a predicate.
* Score stopping on a conjunction of one to three signed bits. Saved
  counts = stock minus capped; change = different **submitted move** vs
  stock, not a depth, score or shallower incumbent change. Include all
  histories. Utility = 100 × (saved − 4 × 102400 × changes) / total stock
  decision counts. Charge one divergence as four nominal searches to
  favor cheap donations. Also report divergences vs random stops at equal
  expected savings, no action, and stopping whenever the poll is reached.
  This engineering exchange rate is not calibrated to strength. Earlier
  exit also changes TT and histories on the next turn and may miss a
  critical move. Only repeated timed play could value the exchange.

## Discovery intervention on the first half

H: enumerate all conjunctions on A–E. G: same algorithm on A–J. Choose
highest utility including the zero incumbent, ties to fewer terms then
lexicographic signed string in letter order (uppercase true, lowercase
false). Predict access to the unfinished pass helps. Compare on transfer.

D24 helped with single edits. Do **pair prices** help when single
predicates overlap? Give F+ the measured training table for each signed
literal. F++ gets that packet plus all two-literal conjunctions. Sol and
Astra, D01 settings, each once per packet, two proposals per call. Order
S+, L++, S++, L+. No retries; errors and malformed slots including
repeated letters = no action. JSON array of two strings, normalize letter
order, optional outer Markdown fence only. Charge duplicates. For each
author and packet use higher training utility of the two or zero, tie
as H. Predict F++ helps both; keep it for study only if both **transfer**
utilities improve and neither author's transfer changes increase. Report
all slots. No task-independence or cost claim.

Before any transfer searches seal H, G and the four author nominations,
plus a primary chosen by the same training rule over all six (source tie
order H/G/S+/L+/S++/L++). Score each without repairs. Prefer the simpler
information contract in future if G fails to beat H on transfer. Only
the primary can advance, and only on ≥4% saving, ≤1.5% changed and
positive utility on **both** halves. Otherwise park this stop family.
No change to D17, teacher queries, new fits or games here. Any linked
implementation, reinvestment rule and game allocation need a fresh lock.
