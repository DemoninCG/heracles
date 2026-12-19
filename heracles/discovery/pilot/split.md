# D45 · Which reader accounts for the depth deficit?

[D43](tempo/result.json)
`ec36bfde51cb45c4f2b5df8400580d96c8f15b1cdb30b44e9ca568785f8edf6c`
is closed. On plies 40–120 G did about 10% more work per second than
3.2 but finished 0.74 fewer plies, **on different positions**. D35–42
studied direct cutoffs; a refused score also can't inform the estimate
used for reverse futility, razor and null move. Which use matters on
the *same* history? Is the effect of one reader contingent on the others?

## Diagnostic only

Start from G. Make three independent host-only switches which deliberately
ignore the history veto: A for direct AB cutoffs, Q for direct quiescence
cutoffs, E for AB estimates. Preserve every other test, including flag,
window, ply, depth, score normalization and check; no ordering, write,
static evaluator or move-loop change. E alone can see entries rejected
at A. Use all eight combinations from scratch, never splice trees. Count
denied probes, additional direct returns and estimate substitutions;
separate changed estimates and changes to the immediate reverse-futility
decision. Copy the original proof as for any accepted score. The effects
include all changes in subsequent searches, including contaminated writes.
These controls can reuse **wrong scores**. No player, game, Mac or
correctness inference, and no implementation of a bypass on disk.

## Paired inputs and checks

* D43 G row only. In panel then recorded leg order, one G decision in
  absolute plies 40–120 per game, uniform via `Random(321245).choice`
  over eligible plies in increasing order. Require ≥2 legal moves at
  target, no claim or terminal, prior G turn two plies earlier. Only
  skip games with no eligible decision; preserve IDs. Score neither
  results nor S's opinion of a move. This is an exposed, G-reached
  population, not an estimate of a player's match depth.
* Replay full supplied moves from start. Give each arm exactly one own
  warm-up two plies earlier (cap 65,536) and force both actual plies;
  target cap 102,400. New process state per game, no borrowing another
  arm's tables, no clock model. Include the original archived S at
  identical work for reference, plain G and a separate G `IGNORE_PATH`
  control via [the existing host ablation](../../trials/probe.c).
  Require exact agreement of all completed iterations and submissions
  with those two endpoint controls, including warm-ups. Check legal
  histories and every submitted and completed move independently, and
  forced shortcuts against the legal set. Charge everything, ≤240 million
  counts (128 × 11 × 167,936 maximum). Preserve full lines, prices,
  executable and source hashes. Stop on a failed check. No teacher calls.

## What to study next

* First 32 opening IDs design, last 32 transfer. Average legs within
  opening, omit empty openings and require ≥24 contributing openings
  in each block. Report target depth and changes in submitted move,
  score and completed depth vs G. Primary: mean completed ply changes
  from G, each singleton, full bypass F, S and the marginal effects of
  each switch averaged over the six orders (Shapley). Record interactions
  and bootstrap 95% intervals over openings, 10,000 draws per block
  (`default_rng(321245)` restarted). Include all selected roots even
  on a mate exit. No strength ranking from these numbers.
* Discovery change: the ordinary cheap selector ranks the three isolated
  effects; the alternative ranks **which omission most hurts F**. Both
  cost four host arms. Seal the two picks before collecting transfer.
  Ties A,Q,E. Keep omission ranking only for ≥0.10 ply greater mean
  transfer attribution and no worse isolated transfer gain. Neither
  selector authorizes unchecked scores.
* Commission a search for a new **safe mechanism** for one reader only
  if S and F both exceed G by ≥0.35 ply in both blocks, and that reader
  has the largest attribution on both blocks with ≥0.25 ply each,
  positive lower bootstrap endpoints and positive isolated gains in
  both. Otherwise avoid targeting a reader from this diagnostic. Require
  a separate safety contract, live costs and fresh inputs for any follow-up.
