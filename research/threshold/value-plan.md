# When is it worth drawing the attack graph?

08:12 UTC · after the first graph comparisons, before measuring this selector. The direct graph routines have positive fixed-work results at some sites but cost about as much time as another whole 3.6 count. Most of that work recomputes attacks. Can the cheap numbers already present at the branch predict which calls to skip?

Use the previous fixed **counterfactual** samples in `threshold/`, restricting to actual raw-cache misses for the new-Q-write opportunity. The measured population has phase >6, `|beta|≤2000`, `|H−beta|≤160`. It does not cover all requests. Keep all live hits on the value produced by their writer in the later games. The existing Guard fit has seen other positions from the fitting games, but none from either validation or measurement. Use `fit` to estimate the value of a call, `valid` only to check the ordering, `measure` to describe transfer.

For each occurrence let `h` and `g` be the H and Guard stand-pat bits. Let `a` be the S bit and retain `C_H`, `C_S` and `Y_S` from [the earlier experiment](plan.md). Score an additional calculation by how much error it removes:

```text
D_H = [(h or C_H) ≠ Y_S] − [(g or C_H) ≠ Y_S]
D_S = [(h or C_S) ≠ Y_S] − [(g or C_S) ≠ Y_S]
D_A = [h ≠ a] − [g ≠ a].
```

These signed gains take values −1, 0 or 1. Changes away from the threshold and timing gains from not calculating a capture are invisible. That limitation is testable against whole-game results.

**Decision rule.** Within an observable cell, any chooser that has no further information and spends the same fraction of the cell is worth that fraction times the cell's mean gain. With one equal price per calculation, sort cells by this mean and admit in order. An exchange of equal probability mass from a worse cell into an unfilled better one cannot reduce expected return. Thus the top prefix gives the best rule under these assumptions, permitting randomization in the last cell. If the budget is an upper limit, never admit a cell of negative value. This optimality statement concerns *known means on a fixed population*. A model estimating them may be poor and live searches may reach a different population.

**Implementation.** Compare ordering by absolute distance from beta, by signed gap in 16 cp bins, and by a table of scores, material and phase as well. The latter uses four phase bands as in `learn_bits.py`, H and `material−H` in eight bins of 128 cp, and the signed gap in 16 cp bins. For the larger table pool each cell with 128 observations at its signed-gap mean. Rank by `D_H`, `D_S` or `D_A` separately. Fix thresholds at the upper 1/8, 1/4, 1/2 and 3/4 by fitting mass, taking whole cells at boundaries. Compare value and expense against doing all or no work and a uniform purchase at the same *realized* frequency. Also measure the hindsight limit if able to detect exactly which positions benefit. Apply the same analysis to Risk to test dependence on the particular fit.

No games or candidate decisions select these tables. If promising, specify the precise handling of open windows and excluded samples before using them in games. A simpler gate with the same value is preferable.
