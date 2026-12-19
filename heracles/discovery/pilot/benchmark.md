# D29 · Does the exact package close the gap to 3.2?

Locked before sampling or playing. [D28](edges/nomination.json) saves
4.08% of ordinary SprintAD time. A **different** package against a
different opponent in [D17](clock.md) cannot tell us whether this wins
points against 3.2. D18 failed to qualify the teacher for this choice.
Buy games. This is a development screen, with one look after **both**
rows, no extensions. No mixing with D17 or the older architecture scores.

## Population and players

* Use TWIC 1613 (`15b2991a745976a6a01f474058001fc1a7c10ec43faf5b8cbb5bb88a213f9d50`),
  `trials/decks.games`, shuffle game indices with seed 321229. At least
  26 plies. First 64 eligible ten-ply prefixes, nonterminal, no claim.
  Exclude symmetry keys at **6, 8 and 10** against each other, all seven
  public architecture decks and D13/17/18/25/26 (D27 reuses D26), including
  their sampled roots. No score filter. Abort on shortage. This targets
  rarer openings. No access to or claim of independence from sealed decks.
* Q = `d28-Q` **only** after full D28 interpreter acceptance. R =
  `d03-ref`. Check their tested disk identities, host identity, read-back
  evidence and the existing 16-pair D17 R/R symmetry control. Opponent S
  = archived 3.2 `be3baf4`, disk `cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da`.
  S is a playing benchmark, not a correctness oracle.
* Q–S and R–S each get the **same** 64 starts, both colors, same
  `Random(321217)` first colors then shuffled pair order. 256 games
  total, six workers per row. Same unmodified `trials/pairs.py`, ROM,
  driver and Max Plus JIT .95 flags as D17 (including `--relax-slice`,
  `--no-align-check`, `--idle-skip`, `--hle`). Full TTs, fresh emulators
  per leg, no book, pondering or node limit. Prefix free but counted.
  First soft/hard 11,672/23,344. Debit once, flag at exhaustion before
  crediting 432,000 ticks per 40 own moves cyclically, carry surplus.
  Claims, illegals and 400 additional plies as in D17. Archive every
  turn. Replay all searches on the host at the observed stops. Stop on
  infrastructure errors or unexplained disagreement. Re-referee offline.

## Locked readout

* Primary: **Q minus R points against S within each opening**, averaged
  over colors first. Also report Q and R each against 50%, W/D/L by
  color, five pair frequencies, ends, means, paired t and 10,000 six-ply
  cluster bootstrap 95% intervals. Stress: each row's caps as losses;
  for the contrast use Q caps as losses and R caps as wins. Publish the
  per-opening contrast and the matched by-color transition table.
* Mechanism: compare the first White and first Black decisions of the
  tested players on identical histories and wallets (S moves first when
  they are Black; record any terminal before that reply). Predict
  **≥2%** more aggregate counts per debited
  tick here. Record actual counts, depth, moves, hard stops, worst
  overshoot and wallet through the period boundary. Measure time on
  common-history decisions with identical work up to the first different
  stop, and absolute ply of the first move difference. S's complete turn
  logs must match until a move differs. Later aggregate rates describe
  different positions. Do not translate throughput into points.
* Discovery intervention: **match on opening and opponent** rather than
  subtracting two independent benchmark means. Estimate the ratio of
  sample variance of the paired difference to the sum of the two sample
  variances (equal numbers of games). Bootstrap the ratio over 10,000
  opening resamples, seed 321229. Keep pairing as a precision improvement
  for study if ratio ≤0.8 and upper two-sided 95% percentile <1. Insufficient
  variance or failure means no precision claim. Still match for diagnosis.
* Consider a separate direct increment screen only if Q scores above 50%,
  the contrast exceeds one paired SE, both conservative cap checks stay
  positive, the mechanism passes, no flags/illegalities or unresolved
  checks. Otherwise stop this player screen. A negative upper t endpoint
  for the increment blocks use pending investigation. Engineering evidence
  stands separately. No result here can authorize promotion.
