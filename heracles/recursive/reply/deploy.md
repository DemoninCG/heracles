# R10 · warm exposure and carryover

Before check labels. Apply each rule throughout a search on a fixed
prefix; after two such searches run a 2×2 experiment with the rule now
and the states it left behind. This controls the board by **forcing the
played history** even when a hypothetical player wanted another move.
It measures state on a common line, not the likelihood of playing that
line. Use check pairs 768,772,…,1020, both legs when X01 has turns
9 through 11 in R01. Start just before X01 turn 9 with unchanged X01
and shadow memory. Include opponent moves, no opponent search. Use
16,384 or 98,304 counts on each of the three turns. No replacement.

* Full trajectories: X01, simple order (always exchange), LMR alone,
  simple order + LMR, learned joint rank order, learned joint rank
  order + LMR. In combinations use the same C for both purposes on
  the actual trajectory. No table trained for LMR. For LMR use the
  eligibility conditions on the node, not the existence of a duel;
  X01's normal move-level conditions still apply. Read live C and
  the original H. Count actual differences after clipping.
* First-turn controls: LMR with twice H instead of H+4C at the same
  sites, best pair, general, frozen extension, matched refit, and each
  valid writer's rank program for ordering. Keep duplicate trajectories
  identifiable. Verify the decisions of every ordering program in C
  against the array implementation on sampled events. Generate private
  patches against X01 with no runtime menu. Compare sampled three-turn
  trajectories with separately compiled fixed-rule engines.
* For each full trajectory except X01, also take its past with X01
  logic on turn 11 and the converse. Keep the shadow C learned on the
  donor trajectory. Count matching moves from each swap among full
  differences, third moves, and disagreements hidden by cancellation.
  Compare the joint order + LMR results with each individual change.
* Record C lookups and actual exchanges, LMR changes, and counts to d8
  (total spent if not reached). Confirm pruning/LMR's H for ordinary
  quiets against a separately indexed generation-time snapshot. Require
  matching X01 first-turn returns at 16k. Fixed counts do not price
  table accesses, code, RAM and clock time; do not promote on these data.
