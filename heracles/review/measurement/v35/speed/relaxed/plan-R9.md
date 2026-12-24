# R9: third round of networks, around x1. Plan, written before any of its games

**Where things stand, 2026-12-24 03:15.** Network `x1` (chosen by R8) beat the present network by **+12.9 +- 3.2** over 3,000 pairs on fresh openings (z = 4.1, limit +2 and 1.645) and is accepted. It keeps 34 instead of 52 of the 224 first-layer outputs active, so the Mac build got faster: branch `b3`, `baf3253`, 1,402,181 ticks, **877.11 counts/s**. 299 suite searches, 2,000 held-out searches, 51 on the cycle-exact core, host and guest perft, boot and memory checks passed.

**Postponed.** `plan-R8.md` put the final match against the exact line next. The openings [9000, 12000) can be used once, so that match waits until the network is final.

**New: both teachers' scores for all rows.** The older 5,570,969 rows were known only as averages. They could be rebuilt from the stored Patricia and Stockfish files with 0 differences (`net/split_old.py`), so the mix can be set for them too. No position was labelled again. `train41.c` with old weights reproduces `train40.c` exactly.

| Factor | Off (as in x1) | On |
|---|---|---|
| oldm | older rows: Stockfish 50% in buckets 3-7 | 80% |
| mixe | all rows: Stockfish 50% in buckets 0-2 (75% lost 5.1 +- 2.6 in R8) | 30% |
| pow | error to the power 1.7 | 1.4 |
| soft | slope 1.25 | 1.6; = oldm x mixe x pow |
| hist2 | malus 5, contb 7, hbx 1459, hbm 27 | one step further: 4, 8, 1600, 30 |
| pcmx | parent credit = history bonus | 1.5 times that |
| pcmc | parent credit in the main history only | also in both continuation tables |

Eight networks `y0`-`y7` (`net/net10.py`), started from `x1`, otherwise as before. Every factor is off = today's state against on = one change, so the blindness to curvature found in R8 does not apply.

**Design.** Mirror factorial, 4,096 pairs, openings [12000, 16096), seed 3609, clock and player as in R7. These openings were used in 3.6 stage S1 and in earlier tuning, for other questions. The confirmation below uses fresh ones.

**Decisions**
1. No look at interim results.
2. Network changes with z >= 1 are on. A combination not among the eight is trained from `x1`. If no change reaches z = 1, `x1` stays and there is no confirmation for networks.
3. `hist2`: on with z >= 1. `pcmx`, `pcmc`: likewise, but the effect must also exceed their measured price on the Mac (2 Elo per 1%).
4. Everything switched on plays today's state (`x1` on `b3`) once, together, at measured equal Mac time: 3,000 pairs on openings [31384, 34384). Accept with at least +2 and z >= 1.645, otherwise today's state stays.
5. Then the final match against the exact line on [9000, 12000).

**Preparation, finished before the first game at 04:15 (written down at 04:16).** The curve refit could oscillate when two weights of one curve reached the 16-bit limit; it stopped the build of `y2` and was corrected (a weight at its limit stays there; `y0` came out unchanged). It refits 3 to 6 curves per network now. None of those outputs is active in any of the 15,681 distinct calibration positions, so the refit changes no evaluation there (`net/trimcost.py`). Whole games of the run-time player equal plain builds: all off, hist2, networks y3 and y5.

**Result, 2026-12-24 06:04 (4,096 pairs, 0 flags, `r9.result.txt`).**

| Factor | Effect | z | Decision |
|---|---:|---:|---|
| oldm | +6.49 +- 2.48 | +2.62 | on |
| pcmx | +2.59 +- 2.48 | +1.04 | on: 0.28% slower on the Mac = 0.6 Elo |
| pcmc | +1.91 +- 2.48 | +0.77 | off |
| pow | +0.64 +- 2.48 | +0.26 | off |
| soft | -0.37 +- 2.48 | -0.15 | off |
| mixe | -0.98 +- 2.48 | -0.39 | off |
| hist2 | -4.03 +- 2.48 | -1.63 | off |

`oldm` alone was not among the eight networks, so it was trained from `x1` with the same settings: `z0` (`net10.py one z0.net 1 -1 -1 -1`). With `pcmx` (branch `b5`, `T_PCM 3`) this is build `z0p`: 1,402,966 ticks, **875.53 counts/s**, 299 searches and 2,000 held-out searches exact against the switchboard source, memory and boot checks passed.

**Confirmation as planned** (written before its first game): `z0p` at 98,127 counts against `x1` at 98,304 counts (877.11 counts/s), 3,000 pairs on [31384, 34384). Accept with at least +2 and z >= 1.645.

**Confirmation, 2026-12-24 07:27 (`z0p.result.txt`, `z0p.jsonl`): -2.78 +- 3.00 over 3,000 pairs (z = -0.93). Rejected.** Network `x1` stays, and so does the parent credit at 1.0 times the history bonus. The run's estimates (+6.5 and +2.6, together about +9) did not repeat: they were the best of seven, and `oldm` was measured as an average over the other network settings, not on its own. This was the last planned network round on the stored labels.

Kept from the port: the parent credit has its own table (two bytes per depth). Same moves, 111 ticks faster.
