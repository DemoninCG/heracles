# Thinking time and evaluation scale (TM): plan, written before any of its games

**Question.** Can the constants that stretch or shorten the thinking time inside `search_go`, and the scale of the evaluation, be set better for the tuned search? The first were chosen by hand for an older search; the second was carried over from the released network. Neither costs Mac time. The time constants cannot change a fixed-count reference search; the evaluation scale does.

**What is known.** The present rules are worth about 81 +- 10 Elo against equal time per move (3.5, section 14), one hand-made variant scored -5, and four on/off changes were rejected in 3.6 stage S2. The numbers themselves were never tuned by games.

**Design.** Mirror factorial, 27 factors, 4,096 pairs on openings [20192, 24288), seed 3607. The player is built by `approx/tmfact.py` from the search that R6 chooses, with these constants set at run time. Built from the present tuned source, it plays the plain engine's games exactly at today's values (3 pairs checked), and every factor changes games. Runner, clock (3.6 million counts for 40 moves, play from move 9), limits and adjudication are those of S2.

| Name | Meaning | Now | Low | High |
|---|---|---:|---:|---:|
| tfl | stretch after a fail-low or score drop, /128 | 173 | 148 | 198 |
| tdom | factor when one move dominates, /128 | 82 | 64 | 100 |
| tdoms | share of the iteration that counts as dominating, /128 | 96 | 84 | 108 |
| tdomi | stable iterations needed for that | 2 | 1 | 3 |
| tst | factor when the best move is stable, /128 | 96 | 82 | 110 |
| tsti | stable iterations needed for that | 3 | 2 | 4 |
| tct | stretch when root moves compete, /128 | 154 | 136 | 172 |
| tcts | share below which they compete, /128 | 51 | 38 | 64 |
| tbase | trend factor at no change, /128 | 110 | 100 | 120 |
| ttr1 | weight of the change since the last iteration | 41 | 24 | 58 |
| ttr2 | weight of the change since the last move | 51 | 32 | 70 |
| tlo, thi | limits of the trend factor | 104, 192 | 92, 160 | 116, 224 |
| tcut | share of the soft limit after which no new iteration starts, /128 | 92 | 80 | 104 |
| tfh | stop on a late root fail-high and play that move | off | off | on |
| gL, gM, gH | gain of the network part in phase buckets 0-2, 3-5, 6-7, /128 | 128 | 116 | 140 |
| oL, oM, oH | change of the 12 cp side-to-move bonus in the same groups | 0 | -6 | +6 |
| corrg | strength of the evaluation correction, /256 (added after R6, whose answer for it was not usable; still before any game of this run) | 14 | 11 | 17 |
| mP, mN, mB, mR, mQ | fixed piece values | 94, 338, 353, 518, 981 | 88, 320, 335, 490, 931 | 100, 356, 371, 546, 1031 |

`tdrop`, the drop of 25 cp that stretches the time, was left out: with a root window of 9 such a drop has already failed low, and changing it changed no game.

On the evaluation: a gain of 1/0.9 on buckets 3-7 lost 10.3 +- 2.6 and a phase-dependent bonus lost 3.3 +- 2.6 with the 3.5 search and network (3.6 stage S1). Both have been replaced since, so the scale is asked again, with smaller steps and both directions.

**Decisions**
1. No look at interim results.
2. |z| >= 2: take the better level. 1 to 2: go half way, rounded toward today's value. Below 1: stay.
3. `tfh` adds code and was at z = 1.36 in S2: switch on only if this run alone has z >= 1.645.
4. All chosen values together must then play today's set on the same clock, 2,048 pairs on openings [24288, 26336). Accept if the estimate is positive with z >= 1 and there are no flags; otherwise keep today's values. The low limit is deliberate: the change is free, so a small gain is worth having and a small error costs little.
5. A new network after this run keeps the chosen gain and bonus as its calibration target.

**Openings.** Lines [20000, 27000) were played once before, in the 3.3 factorial F1 and its confirmation. No choice about 3.5 or 3.6 was made on them, and the final match range [9000, 12000) stays untouched.
