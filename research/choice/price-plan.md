# Can a price per evaluation predict time saved by an actual selector?

08:45 UTC · The `Band48Guard` pilot agreed on JIT and interpreter. The [first cost model](plan.md) uses the average discarded-output cost per evaluation. A policy could concentrate purchases where this estimate is far from correct.

1. Reconstruct every H neural miss on the historical 299-search workload. Check the complete move, value, depth and ordinary count on the existing guest submissions. Confirm call totals for all writes, Q writes and the `−48 ≤ H−beta < 48` plus open-window rule independently of the assembly check.
2. On `AllGuardCost` and `AllRiskCost` subtract unmodified H ticks for the same fixed work, and fit a constant model and a linear phase model. Regress incremental clocks per visit against average phase weighted by the number of visits. Include all samples with visits, capping phase at 24. No extra per-turn term. These prices include the cost of entering the routine.
3. Check **transfer** to `FirstGuardCost` and `Band48GuardCost`. Their assemblies enter and skip calculations differently. Estimate both aggregate error and absolute error by search. Also compare the prediction using only the original scalar price. Never use real output timing to label the cost of an individual calculation: it changes the traversal.
4. Compare the predicted loss of work at each price with the actual rate when the evaluator is enabled. It is possible to make the program do different, cheaper work even with an expensive new calculation. Keep the original prices frozen for the first games.
