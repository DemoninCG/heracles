# Is even the first neural score worth computing?

09:08 UTC · after [pricing extra evaluations](../choice/plan.md). Those policies all take H for granted. Here H is the more expensive option. The historical [Q2 experiment](../../heracles/review/measurement/v34/README.md#q1--q2--skipping-the-pending-neural-evaluation) already exploited a high parent score after a quiet move. 3.6 uses that shortcut. I want to examine what is left **after** that filter, including actual captures, moves without a previous neural score, and unfinished portions of each turn.

On the readout measurement sample, 124,435 of 418,111 genuine neural writes were narrow Q calls where H immediately cut. At most 29.76% of those network calls could be skipped by a perfect forecaster of immediate successes. Material alone at `beta+128` identified only 9.00% of writes and guessed the wrong bit on 13.0% of those. Some false positives could be repaired by a winning capture. The distribution of scores near beta has already been studied on this population.

## Frozen observation

At each H neural **miss** in narrow Q after the existing shortcuts, log the board's phase, material, side and halfmove clock, active thresholds, immediate stand pat, previous piece, destination, captured piece, promotion, whether the request is an initial Q after a main move, a razor check, a tactical child or an evasion. Also log the preceding available numerical evaluation. This is the parent's corrected static value for main moves, the previous stand pat for Q captures, missing after a check evasion, and potentially a material bound. Record pending accumulator work before the neural evaluation. Log whether a child inherits a capture target square and whether a pawn attacks the most recently moved piece. Resolve nulls using actual move metadata. Observe the completed answer and consumed nodes of this occurrence without extra search. Mark interrupted questions; retain them in evaluation-only analyses.

Use the [readout](../readout/data-plan.md) training, validation and measurement histories, 16,384, ordinary H and no carry. Require exact submission and count against their original uninstrumented controls, and compare per-write fields with the overlapping sampled records. No S query is needed here. Preserve per-turn summaries and file digests.

## Two questions

1. How often is a skip **correct about H's immediate cutoff**, versus correct about the **whole current tactical answer**? The latter can hold even when H itself would have searched a capture and found it satisfactory. The effects of losing this work and the evidence in the TT are separate.
2. How often is the apparently avoided update merely **postponed**? The original cache may have reused this score later. For the promising gates require a guest implementation and a real traversal, charging work on every rejection. A high fraction of saved neural calls alone cannot settle this.

Use `k=beta`, `m=material`. When available the parent estimate transported through the move is `p = −previous_eval − material_gained_by_previous_mover`. The gain uses the actual board material constants, including the change on a promotion. This leaves the last observed nonmaterial balance unchanged in White's perspective. Develop simple threshold tests on `m−k`, `p−k` and their differences. Specify fitting and any games separately. Before evaluating a new model, show how many opportunities exist in each kind of move. No additional oracle information may enter the live rule.
