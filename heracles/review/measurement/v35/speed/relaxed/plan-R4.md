# R4: 26 relaxed rules and 37 search constants in one factorial

Written before the first game.

**Why.** Extra factors cost no extra games: every pair tests all of them at once. The 3.5 constants come from two SPSA runs of 60 iterations; the engine now searches 1.74 times as many positions in the same time. A constant is a table entry or an immediate in the 68000 code, so a new value costs no time.

**Design.** 4,096 pairs, openings 12,000 to 16,096, 98,304 counts per move, seed 3605. Each opening is one pair: a setting of all 63 factors against its exact opposite, once with each colour. Settings come from 128-run Hadamard blocks with random columns and signs, so all factors are balanced and uncorrelated. Engine `s_big` (tree `build/fast35/sb`): with every factor at its centre it equals the exact line on all 299 searches in both C versions, and with R1D and R1S it equals `r1b`. Every factor was seen to change the search. Script `tnfact.py`, design `games/r4.design.json`.

**Rules (off against on).** The fifteen of `plan-R3.md`, and:

| Name | Rule |
|---|---|
| HTT | a quiet hash move that cuts off from the table gains history |
| PCM | when a node fails low, the quiet move that led to it gains history |
| LMRC | quiet evasions are reduced too, one ply less than other moves |
| NOTSQ | no exemption for moves of the piece the null move threatens |
| NOMT | no exemption after a mate threat |
| NOK1 | no second killer |
| NOCM | no countermove |
| BDEEP | history bonus one ply higher when beta is beaten by more than 60 |
| EVG | one ply more reduction when the evaluation is 150 or more below alpha |
| NO7 | no exemption for pawn moves to the seventh rank |
| EVQ | quiescence in check: at most two quiet evasions |

**Constants (lower against upper, today's value in the middle).** Listed in `tnfact.py`. The effect is upper minus lower, so about half of it is available from today's value.

**Decision.** The standard error of one effect should be about 2.5 Elo.
- Constant: |z| ≥ 2 → move to the better level; 1 ≤ |z| < 2 → move half way; otherwise unchanged.
- Rule: net value = effect + 2.0 Elo for each percent of Mac time it saves per count (minus if it costs time). Net z ≥ 1.645 → candidate. A rule that removes code (NOTSQ, NOMT, NOK1, NOCM, NO7) needs only a net value above zero and z > −0.5.
- R1D and R1S were already tested alone (+10.7 ± 5.6 Elo at equal Mac time over 782 pairs). That result is combined with this one by inverse variance.
- With 63 factors, several will pass by chance. So nothing is accepted from this table alone: the bundle of all choices must beat the exact line on openings not used here, at equal Mac time, before anything is ported.
