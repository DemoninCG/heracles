# D17 · Can the exact package convert time into more search in play?

Locked before constructing the panel or running games. **Development
calibration**, not the tournament, release or selection against 3.2.
After D13's very weak intervention, buy actual games for a change that
affects every search. Head-to-head isolates the increment. The sample is
too small to resolve the historically plausible ~0.5 game pp. No tuning
or extending on these outcomes.

* Use TWIC 1610 as in D13, game order shuffled with seed 321231. Exclude
  games used in D13 and symmetry keys at plies 8/10 and sampled position
  from D13, train/dev/stress and all previous **public** campaign game
  panels. Require ≥26 plies, no claim or terminal at ply 10. Retain the
  first 80 eligible ten-ply starts with distinct six-ply clusters, distinct
  eight- and ten-ply keys across the panel. No game results or scores in
  sampling. These are not verified disjoint from sealed populations.
* 16 `d03-ref`/itself pairs: new emulators, symmetric turn logs (including
  stops and clocks), full host replay at the observed stops. Require exact
  A/A, full TT, legal logs and no flag before spending the remainder.
* Only after D16 passes: 64 new color-reversed pairs `d16-all` versus
  `d03-ref`. Exactly one look. Use `trials/pairs.py` with its fixed
  limits, guest time scale .95, no book/ponder or node limit; 432,000
  ticks, 40 own moves repeated, surplus carried, flag before credit.
  Prefix ten plies free but counted. Referee claims, no eval adjudication,
  cap 400 additional plies. Seed 321217 per block for first color and
  pair order. Six workers. Preserve all results; infrastructure errors
  stop the run for investigation. Recheck every clock and host replay.
* Prediction: positive whole-match counts/debited tick differential.
  Compare first searched **White** turn in each leg (same position and
  wallet, independent of play): stops, completed depth, submission changes,
  debits and counts. Include all turns in aggregate rates; later positions
  are endogenous. Report first divergent submission per pair, turns at
  moves 38–41 and worst overshoot. Distinguish observed work, notional
  counts/sec and game points. Score the package by color W/D/L, all five
  opening counts, mean margin vs 50%, paired t and six-ply cluster bootstrap
  95% intervals, caps as losses. Rule out neither benefit nor harm from
  an unresolved interval. A negative upper endpoint or correctness failure
  blocks further use until investigated. A positive result here cannot
  promote a player. No substitution for an independent test against S.
