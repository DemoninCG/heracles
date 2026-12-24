# R7: thinking time, evaluation scale, networks and the pieces of bundle 2 in one run. Plan, written before any of its games

**Bundle 2 against bundle 1** (rule in `plan-R6.md`): 1,500 pairs, openings [7500, 9000), 98,526 against 98,304 counts (equal Mac time): **-0.5 +- 4.1 Elo, not accepted**. Bundle 1 (`tuned`, `09348d6`) stays. Its port is kept in branch `b2` for the pieces below.

**Why one run.** `plan-TM.md` and `net/plan-net2.md` planned 4,096 pairs each, one after the other. In a mirror factorial every pair answers every question, so both fit in the same 4,096 pairs with the same precision. Two-way interactions cancel in mirror pairs; the networks are matched in scale, and no option that is known to be bad is included (the flaw of R6). This changes the design of both plans; their rules stay unless stated here.

**Player.** `approx/tmfact_r7.py` on the bundle 1 search: 27 factors of `plan-TM.md` plus nine. Checked on whole games on the clock (3 openings each): identical to plain builds with today's values, with bundle 2's pieces off and on (on the clamp-free history of branches `noclamp` and `b2`), and with networks w1 and w6. Exchanging w1 and w6 mirrors the result exactly.

| Factor | Off / low | On / high |
|---|---|---|
| pcm | | credit for the quiet move that led to a fail-low node, from depth 2 |
| evq | | at most two legal quiet evasions in quiescence once not mated |
| sing | singular extension from depth 6, margin 2 x depth | from depth 5, margin 1.5 x depth |
| hist | malus 6, contb 6, hbx 1318, hbm 24 | 5, 7, 1459, 27 |
| prun | nmpx 5, rfp 99 | 7, 105 |
| kchk | killer, countermove and check get one ply less reduction | they do not |
| corrg | 12 | 20 (today 16; replaces 11 / 17 of `plan-TM.md`, which were around bundle 2's value) |
| mix, pow, dis | see `net/plan-net2.md`; `soft` = mix x pow x dis | |

**Networks: trimmed curves.** In all eight, one or two output curves left the 16-bit table range (at most 7 curves were refitted, `net8.py trim`). The two that matter most (bucket 7 and bucket 0) were never active in the calibration positions.

**Design.** 4,096 pairs, openings [20192, 24288), seed 3607, 40 moves in 3.6 million counts, from move 9. Effects by regression on all 37 columns (`soft` is a product of three).

**Decisions**
1. No look at interim results.
2. Thinking time, evaluation scale, piece values, corrg: |z| >= 2 takes the better level, 1 to 2 goes half way, below 1 stays. `tfh` needs z >= 1.645.
3. Networks: changes with z >= 1 are on, the others off. If no change reaches z = 1, the all-off network w0 is the candidate. A combination that is not among the eight is trained.
4. Pieces: on with z >= 1 in this run alone, because R5 and R6 chose them. `kchk` removes code and needs only an estimate >= 0.
5. **Confirmation.** Three groups, N (network), T (thinking time and evaluation constants), S (pieces), as another mirror factorial on the same clock: 4,096 pairs, openings [24288, 28384), seed 3608. T and S stay with an estimate above 0 and z >= 1; N needs at least +2 and z >= 1.645, as planned before. No flags allowed. A group that fails keeps bundle 1's state.
6. The result plays the exact line on [9000, 12000) at measured equal Mac time.
