# R3: fifteen relaxed search rules in one factorial (written before its first game)

2026-12-23. One host binary (`build/fast35/sb`, branch `sb`), every rule a runtime switch. With all switches off it reproduces the exact line on all 299 searches in both C versions. With R1D (+R1S) it reproduces the builds of the earlier single matches.

**Design.** Mirror factorial of the project's method: 4,000 pairs, 98,304 counts for both sides, lines [12000, 16000) (already used for screening), seed 3604, 6 workers.

| Switch | Rule when on |
|---|---|
| R1D | quiet moves are not made when the child would fail high by reverse futility on this node's evaluation (child depth ≥ 1); replaces the old futility rule above depth 1 |
| R1S | the same margin just before quiescence is 31 instead of 170 |
| CUT | one ply more reduction for late quiets at expected cut nodes |
| CLMR | late losing captures are reduced (table − 1) |
| TTC | one ply more reduction for quiets when the hash move is a capture |
| CCNT | one ply more reduction when more than three children of this node's children failed high |
| SOFT | reverse futility and standing pat return the mean of evaluation and beta |
| OPW | reverse-futility margin 25 smaller when the evaluation rose against the parent's |
| H1 | no history learning at depth 1 |
| CAPF | captures are skipped at depth ≤ 4 when evaluation + victim + 150 + 100·depth ≤ alpha |
| QTT | quiescence does not replace a table entry of depth ≥ 3 from the current search |
| TTPV | former principal-variation nodes: one ply less reduction, no reverse futility |
| SEEH | the exchange threshold for quiet moves shifts with history (÷128) |
| NULLE | after a null move the evaluation is 48 − the parent's, not computed |
| QLAZY | quiescence after a capture: no evaluation when 35 − parent's evaluation − victim + 200 ≤ alpha; the estimate stands in |

**Decision.** Counts are the budget, so a rule's effect is corrected by 2.0 Elo per 1% of Mac time per count, measured or estimated from the cycle profile. A rule goes into the candidate if corrected effect / standard error ≥ 1.645. The candidate then has to beat the exact line at equal Mac time on lines not used here. Only after that is it ported and made the new reference.

**Restart.** The first start had thirteen rules and was stopped after 23 pairs, before anyone looked at a result, because the machine was busy with other work. NULLE and QLAZY were added then, with a new seed. Those pairs are not used.

**Replaced.** Stopped after 149 pairs, before anyone looked at a result, by the larger design in `plan-R4.md`, which contains the same fifteen rules. Its pairs are not used.
