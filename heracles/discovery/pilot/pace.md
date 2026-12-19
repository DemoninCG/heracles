# D51 · Does Y turn its 11% time saving into points?

After [D49](balance/result.json)
`402586243fc1012515162db8e2c8c334e29f67bb0077c68fd9146ec1b07e9dab`
and [D50](stairs.json)
`9efddf8ece014aaa8de5906f623f78d01fbed89ae866daff60418029b258edc0`.
Before sampling or play. Y is the first exact package past 10% ordinary
and second. D17 (160 games including the control), D29 and D43 (256
each) are closed. Apply the roadmap's 800-game ceiling conservatively
to this entire speed campaign. **128 games total** here, no refill,
no pooling, no sealed games, no promotion. At D43's rate on six workers
per row concurrent, budget about 280 s of games + 86 s of host replay.
At D43's observed paired SD a 32-pair t half-width would be ~10.6 pp.

## Freeze

* [TWIC 1617](https://theweekinchess.com/zips/twic1617g.zip)
  `afe944c0c31e728ce2dc79ff90717f46b9ec3bdf15c7fb1dd017e99c47eb954f`.
  `Random(321251)` shuffle and D29 first **32** eligible starts: ≥26
  plies, ten legal free plies, no end or claim; distinct unused keys
  under symmetry at 6/8/10. Use every D46 exclusion plus all five
  keys from each of its 192 histories. This selects rarer openings.
  Stop on shortage. First colors and dispatch order by D29 algorithm
  with seed 321217 at size 32.
* Y (`d49-Y`) and R (`d03-ref`, SprintAD) each play both colors against
  S (archived 3.2 `be3baf4`) on every start. Verify D49 acceptance and
  exact tested image and application identity, S/R, clock and runner
  pins including D17 symmetry. D43 runner, fresh emulators, full TT,
  six workers per row. Max Plus JIT .95, no book/ponder/count cap,
  cyclic 432,000 ticks each 40 own moves including prefix, carry time,
  debit through observed idle, flag at exhaustion before credit. Referee
  claims, draw after 400 further plies. Archive and re-referee every
  turn and clock, host replay all stops. Stop on unresolved fault.
* One look after **both** rows. D43 scoring including mean paired
  increment Y−R against S (both colors first), t and 10,000 six-ply
  cluster bootstrap intervals, pessimistic caps, W/D/L and transitions.
  Report common S turns, stop and move divergences, debits at 38–41,
  overshoot and delivery, depth on plies 40–120 (different positions).
  Require ≥8% gain in counts per debited tick on matched first decisions
  from equal wallets, Y >50% even charging caps as losses, increment
  above one paired SE and positive under pessimistic caps, no flags or
  illegal moves and all audits for a **promising** screen. Investigate
  negative upper t endpoint or audit failure. No further games.

## Diagnostic method test

Repeat D43's variance ratio including 10,000 paired resamples (seed
321251); report whether ≤0.8 with upper percentile <1 again. Keep
paired inference regardless. D50 exposed how common milestones discard
levels. Does using completed levels help a different review task?
Take the **first stop difference** per leg, before any tree can
diverge on a different earlier stop. From just the two count and depth
fields, rank by absolute count gap vs absolute completed-depth gap
then absolute count gap, descending. Break ties by opening index then
Y's color (White first). Use the top floor(n/4) of legs with a stop
difference. Utility = how many of those differences **immediately**
change the move (both color strata and uniform expectation alongside).
Keep the depth-first rule for another diagnostic rehearsal only if it
finds ≥2 more in total without losing in either color. No use of either
move, score, or later result to rank, and no claim about move quality.
