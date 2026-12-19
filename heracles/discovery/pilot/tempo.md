# D43 · Does the 7% package win points under the tournament clock?

After [G](threshold/result.json)
`7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514`
and the [KD2 stop](wake/result.json)
`7c2d3279d9b7a821375ce989ac45125f92ff3975276aaebd6b4d6b2056d311c5`.
Before sampling or games. G is the first accepted disk with the new
readout, packed allocation and horizon gateway. The score of Q in D29
cannot measure this combination. D17 and D29 stay closed. No changed
policy, selection among repeated draws of openings, or pooling of games.

## Inputs and one look

* One archive [TWIC 1614](https://theweekinchess.com/zips/twic1614g.zip)
  SHA-256 `32a88f4a4157640917e86a48e02cfd876d678ba04807e33d560d052c3d035384`.
  D29 sampler, new shuffle `Random(321243)`. First 64 eligible ten-ply
  prefixes of games with ≥26 plies, no claim or end. Require the three
  symmetry keys at plies 6/8/10 distinct and unused. Exclude all D29
  exclusions **and its 64 starts**. Stop on shortage. This biases the
  distribution toward rarer openings; no sealed-deck access.
* `d40-G` (G) and `d03-ref` (R) each play S (archived 3.2 `be3baf4`)
  on all 64 openings, colors reversed: exactly 256 games. Same order
  and first-color algorithm as D29 (`Random(321217)`). Verify G's
  acceptance, application, tested image, host and audit, D29 R/S pins,
  driver and D17 symmetry. Use the unchanged cyclic clock: 432,000 ticks
  per 40 own moves, carried surplus, prefix free but counted, flag
  before credit. Max Plus JIT .95, D29 flags, full TT, starts in fresh
  emulators, six workers per row. No book, pondering or node limit.
  Referee claims and cap at 400 further plies. Archive every turn,
  re-referee, audit all debits and replay all stops on the host.
  Stop on an unresolved fault. One look after **both** rows. No extension.

## Decisions

* Primary comparison: paired difference G minus R against S, average
  both colors before differencing. Also report each vs 50%, W/D/L by
  color, pair frequencies, terminations and paired t and 10,000-cluster
  bootstrap intervals as D29. Charge caps to G as losses and to R as
  wins for the pessimistic increment. Include game transitions by color.
* Check the common S moves up to first divergence, first player decisions
  on identical histories and prior wallets, number of changed stops,
  positions and depths. Predict ≥5% more counts per debited tick on
  those first decisions. Record crossings 38–41, hard stops, overshoot
  and delivery. Report average depth on absolute plies 40–120 separately
  by player, **descriptive only** as positions differ.
* Discovery method: replicate D29's apparent precision improvement
  from matching openings and opponent. Use the identical variance ratio
  and 10,000 six-ply cluster resamples on these new games, seed 321243.
  Keep as a replicated precision method if ratio ≤0.8 and upper 95%
  percentile <1. If not, report nonreplication and keep the pairing for
  mechanism checks. Never swap to unpaired inference after seeing scores.
* Require G above 50%, positive pessimistic G margin, primary estimate
  above one paired SE, positive pessimistic increment, mechanism pass,
  legal games without flags and all audits before considering a separate
  direct increment test. Otherwise stop this player screen. Investigate
  any negative upper paired t endpoint for the increment. A fixed-work
  speed result remains distinct from strength. No promotion.
