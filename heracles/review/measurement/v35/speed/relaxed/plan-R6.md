# Second tuning run R6 (written while match B1 was running, its score not looked at)

**Starts only if** B1 accepts the bundle `s_b1` (rule in `plan-B1.md`).

**Design:** mirror factorial, 53 factors, 4,096 pairs on openings [16096, 20192) (never used), 98,304 counts, seed 3606, engine `s_r6c` (`r6src.py`; equals `s_b1` on 300 searches at the centre). R1D and R1S are on in every game. Levels: `R6` in `tnfact.py`.

- 32 constants around the bundle's values. Those that won at the edge of their range in R5 now have it moved outward.
- The four other rules of the bundle again, on against off: CUT, NOTSQ, NOMT, NOK1. Four that were positive but below the limit: LMRC, TTPV, EVQ, PCM.
- 13 new cheap candidates: fhb (a cutoff score counts half beta), lmrl (reductions from the second legal move), lmrq (a reduction may end in quiescence), lmpd (move-count pruning to depth 6), cxd (check extension only to depth 4), nmpmin (null move at depth 2), aspb and aspd (root window after a fail low / fail high), imp4 (improving from four plies back), kred, pvr, chr (no smaller reduction for killers / on the principal variation / for checks), cmat (evaluation correction by material).

**Decision, before any result is seen**

1. Every effect is netted by its Mac time: 1% is 2 Elo. Constants are timed on the 68000 build (`varcheck.py`); candidates not yet ported are priced by host counters (`cost.py`) and timed after the port.
2. Constants: net abs(z) >= 2 moves to the better level, 1 to 2 half way (rounded toward the present value), below 1 stays.
3. Changes that add code need net z >= 1.645. Changes that remove code (kred, pvr, chr = 0) need a positive net effect and z > -0.5.
4. NOTSQ, NOMT, NOK1, CUT: R5 and R6 combined by inverse variance, net of time. A negative combined value takes the rule out.
5. Nothing is accepted from the table alone. The final set must beat the exact line `n_c3q` at measured equal Mac time on openings [9000, 12000), and must not be behind `s_b1` in that sense: if its score against the exact line is lower than B1's by more than one standard error of the difference, `s_b1` is kept.

**Measured Mac price of R5's choices** (each constant put back alone): `scratch/prices_r5.txt`, copied to `prices_r5.txt` when complete.

## Result (4,096 pairs, `r6.result.txt`) and choices for the second bundle, written before it played

**A flaw in the design.** `cmat` lost 35 Elo and was on for one side of every pair. It adds a third term to the evaluation correction, so every effect in this run is an average over a sound and a badly disturbed evaluation. That explains `corrg` at z = -12 (R5: z = -1.8 over a wider range), and it may have moved margins such as `rfp`. Mirror pairs cancel this interaction, so the run cannot separate the two.

**Departure from the plan.** The plan judged constants by R6 alone. Because of the flaw, each choice below uses R5 and R6 together: a parabola through both slopes where the ranges had different centres, otherwise the pooled slope. This was decided after seeing the table.

| Name | Before | Now | R6 alone would give | Reason |
|---|---:|---:|---:|---|
| malus | 6 | 5 | 4 | R5 +11.4 for 2 to 6, R6 -10.0 for 4 to 8: best value 5.1 |
| contb | 6 | 7 | 7 | positive in both runs |
| nmpx | 5 | 7 | 7 | positive in both runs, pooled z 2.2 |
| rfp | 99 | 105 | 111 | nothing in R5, +8.8 in R6 (possibly the flaw): half way |
| hbx, hbm | 1318, 24 | 1459, 27 | 1600, 27 | pooled z 1.3 and 1.5: half way |
| corrg | 16 | 14 | 12 | direction agrees, size not usable; asked again in the next run |
| sef, semin | 4, 6 | 3, 5 | 4, 6 | negative in both runs, pooled z -2.0 and -2.2 |
| age, lmrh, ared, lmpi | 3, 10, 12, 0 | same | 3, 9, 11, 0 | pooled z below 1, or the half step rounds back |
| all others | | same | same | |
| chr, kred | 1, 1 | 0, 0 | 0, 0 | removing code is not worse (+3.0 and +0.3) |
| pvr, lmrl, nmpmin, lmpd, cxd | | same | same | the present values won or tied |
| PCM | off | on | on | +1.6 and +8.3, combined +4.8 +- 1.9 |
| EVQ | off | on | off (z 1.61, limit 1.645) | +2.3 and +4.3, combined +3.2 +- 1.8, z 1.74 |
| LMRC, TTPV, fhb, lmrq, aspb, aspd, imp4, cmat | off | off | off | |
| CUT, NOTSQ, NOMT | on | on | on | combined +3.0, +2.3, +1.0 |
| NOK1 | on | on | on | combined -0.2 +- 1.9, and it removes code |

The bundle also takes the history update without clamps (decay rounded up from bonus / 8000, limits unchanged).

**Test.** Bundle 2 (`s_b2`) plays bundle 1 (`s_b1`) directly at measured equal Mac time, 1,500 pairs on openings [7500, 9000). Accept if the estimate is positive with z >= 1; otherwise `s_b1` stays. The final match against the exact line on [9000, 12000) follows once network and time management are settled.
