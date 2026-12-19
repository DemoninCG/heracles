# R05–06 state follow-up · 2026-12-18

Post hoc after the R05 screen and first transplants. Use only the
public R02 openings. No extra games or changes to the tests. The
unexplained `other` state alone reproduced the challenger's first
different submission in 230 pairs for each program. Which piece?
Does the balance of earlier and current computation change at the
training budget? This investigates **exposure**, not game outcomes.

* Repeat the first-difference analysis for synth and Astra at 1,536
  and for synth at 16,384 once the R06 ledger is closed. Read all
  pairs. Keep no-switch pairs in denominators when comparing budgets.
  Also report attribution among switches, and split off the first
  two plies: a player's first search has no prior search state.
* Replay previous turns for the side to move. Require identical
  submissions, scores, depths and counts for those searches, for
  both endpoints and for all overlapping short-budget transplants
  from `carry.py`.
* From X01 take just one part from the challenger. Also reverse
  the experiment, replacing just that part of the challenger with
  X01's. Parts, in bit order: rule this turn, TT and age, evaluation
  cache, quiet history, capture history, countermoves, remainder.
  Also transfer all three ordering tables together. The remainder
  includes board, accumulators and remaining SearchCtx. Killers clear
  on search entry. No soft clock. Do not reset the state to zero.
* Count matches to each endpoint and third moves, with paired changes
  by opening for the synth rule and past-only contrasts. No additive
  attribution; a swap can have different effects in different contexts.
  The two budgets can diverge in different positions. This isn't an
  estimate of what would happen at the same position under more work.
