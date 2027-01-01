# Development tests · 03:36 UTC

The 64-turn pilot at 16,384 counts is exposed. All 11,972 control traces matched. In the unchanged control 213/3,838 top-64 range keys returned as stand-pat requests in the second half. Only 215 of 40,225 eligible calls had a point-valued path range from the interval calculation. Eight immediate replays changed five moves; eight forward slots changed one. This warrants studying earlier intervention, and finding out which step loses the opportunity.

## Trace benchmark

Freeze all six trace rules and both schedules in [trace-plan.md](trace-plan.md) at 16,384 → 32,768, on all 512 `dev` turns. Primary trace comparisons: `range8r` versus `H` (sensitivity) and `twice` (replay price); versus `duo8r` and `random8r` for location. `range64f` versus `twice`, `duo64f` and `random64f` for the forward transfer. Report the others as exploratory. Include the cost of *actual* teacher calls and hits. No score-based screening of positions or treatment branches. Repeat on the 64 pilot turns at 65,536 → 131,072 to detect gross budget effects.

## Grading, shared across host development

Reconstruct each original history. Evaluate every distinct candidate that any frozen comparison submits after forcing it; reuse judgments of the **same history and move**. Keep per-engine results. Use Stockfish 19 at 200,000 nodes **per child** with WDL, one thread and 16 MiB, as a cardinal diagnostic. Separately use Patricia 5.1, Reckless 0.9.0 and Viridithas 20 at nominal depth 14 per child, likewise one thread and 16 MiB. Reinitialize each game. Evaluate an automatic terminal directly. Use a fresh process on any failed call and record exceptions. If depth or time constraints intervene document any change before interpreting the outcome.

For each policy minus its comparison, compute paired Stockfish expected score differences in percentage points, and net choices preferred by a majority of the three other judges per 100 original turns, requiring ≥20 cp within each voter's scale. Report undecided cases. Include all 512 turns and use a clustered standard error over six-ply opening families. Stockfish is related to the privileged evaluation source. A sign reversal between graders, high leverage of a few swings or broad uncertainty is a warning. The vote metric deliberately ignores magnitude and cannot be converted into Elo. All development contrasts are exploratory.

Further branches for active requests, continuation checks and hardware cost will be defined separately. This series is **not** a test of a new deployable engine. The 1,024-turn `test` partition is not available for development.
