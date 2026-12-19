# R05 game lock · 2026-12-18

The **player** is the unit of evaluation. Neither the isolated payoff nor
the routes determine promotion. Baseline X01. Host, 1,536 counts per move
for each player including qsearch, normal interruption/salvage. This is
the short-count regime that supplied R01 sensitivity, not an emulation
of time or a forecast of tournament Elo. A shallow screen can miss a
deep-only mechanism.

* Exploratory round: **all** distinct R05 learned gates in the frozen
  menu plus independent ports of `EXP_ALPHARED1` (`alpha`) and
  `EXP_LMRDS` (`retry`) against X01, on the same public 512 R02 starts,
  colors reversed (1,024 games each). These games are new, the starts
  are not. Log the complete trajectories. Keep fixed sample sizes,
  no early cuts. Compare rankings descriptively. Count the cost of all
  attempts. Do not merge bins across opponents, samples or controls.
* **Single nomination:** the most points, ties lexicographic by arm
  name, even if below 50%. This is a test of selection by games. No new
  training, parameter changes or substitutions based on impressions.
  If two implementations have identical responses over the entire
  screen, report the duplication.
* Independent development test: nominated arm vs X01, **3,328 fresh
  pairs**, 6,656 games, one fixed look. Target roughly 10 Elo with 80%
  power at two-sided 5% using the *previous* paired variation. Recompute
  uncertainty from the sample. Report W/D/L, pair bins and paired mean
  ± t(0.975, n−1) × SE, transform each endpoint to Elo. A positive lower
  endpoint earns consideration for Max Plus; no change to X01 on host
  games alone. The sample cannot resolve all small improvements. No
  release test. Preserve the separate hardware and time-control gates.
* Ten free plies in sequence from the initial position, no books, fresh
  independent players per leg, 2 MiB TT and 256 KiB evaluation cache.
  python-chess legal moves, check all claimable draws, no score or
  endgame adjudication. Draw after 400 additional plies (also count
  as losses for sensitivity); invalid submission aborts for investigation.
  Require reversed equal-player symmetry and original X01 parity. Use
  fixed pseudorandom opening and color order. Before applying the rule,
  verify legal histories and outcomes and replay a prespecified sample
  through standalone release probes (every 64th pair from 0).
