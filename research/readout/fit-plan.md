# Distilling differences inside the search

04:43 UTC · 27 December 2026 · after inspecting the **fit** distributions, before fitting any player. The live development results are exposed. The `valid` and `measure` histories have been collected, with both original scores reconstructed independently; their role counts are known. No model comparisons have been made.

## What cannot matter in a fixed game?

Suppose two sets of terminal judgments, oriented to the same player, differ by errors in `[l,u]` throughout a finite game. Every minimax subgame value differs by an amount in the same interval: take maxima and minima inductively. If the student chooses move `b` over teacher winner `a`, its regret in teacher units satisfies

```text
T(a) − T(b) = T(a) − S(a) + S(a) − S(b) + S(b) − T(b) ≤ u − l.
```

A shared additive error costs nothing in this bound. More precisely, if both moves' subgames have leaf errors in their respective intervals, the same proof gives `u_b − l_a`. On *any* particular turn, subtracting the weighted mean error minimizes the weighted squared residual after an arbitrary common shift. The resulting sum is exactly the weighted sum of all squared error differences over unordered pairs, divided by the sum of weights. It takes linear work even for thousands of stops. For a fixed score range, large common offsets can therefore inflate static loss without affecting a single decision. Variable biases favoring one side to move do **not** cancel when the endpoints span both parities.

This suggests comparing students by how well they reproduce **differences between stops of one search**. This is a surrogate. Squared error is insensitive to some rare extremes, and the teacher and the student can stop on different boards. An estimate at a main node also controls reductions and pruning. A common shift can even change the treatment of a draw at zero. We have no such invariance theorem for live Heracles.

## Observations and controls

[Corpus](data-plan.md): 4,096 fit, 512 valid and 512 measurement histories from TWIC 1568–1577. Input is the existing 224 clipped lane activations (112 per view) and eight ordinary buckets. Predict a correction to the old H score. Preserve the material skip. One in eight writes selected by a deterministic hash of the root key and ordinal; no importance resampling. Orient labels from the side to move; flip the sign for Black **when comparing within a root**. Use the same S teacher as in the live intervention. Counterfactual H′, S′ give the value for the opposite turn, clearing en passant. This separates the part of the score that changes sign (`A=(H−H′)/2`) from the incentive to have the move (`T=(H+H′)/2`). Both orientations are required to have unchecked kings. Only the true side is actually searched.

On 3,286,600 sampled fit writes the mean S−H was **+55.8 cp**. The difference in T accounted for +47.2 of those points. For the 165,832 writes used in quiescence on a path of observed range ≤24, the corresponding numbers were +31.0 and +30.1. Those large calibration differences warrant a control. See the [earlier calibration reversal](../../heracles/review/measurement/architecture/headroom/README.md#3--cross-fitted-better-powered-follow-up-crossfitpy-crossfit_resultjson).

## First family, fixed before fitting

Let `d=clip(S−H,−128,128)` in engine cp. Base weight `1/(1+(H/300)²)` limits saturation. Rescale weights to mean one on the fit split. Every correction is additive in the two views with an intercept per phase bucket. The following are separate fits:

| ID | Design |
|---|---|
| C | Per-bucket bias and gain on H's nonmaterial component. Cap changes at ±48 cp and ±1/8 respectively. |
| U | Uniform sampling, base weight alone. |
| W | Multiply weight by 16 where the minimum completed Q window distance is ≤24. |
| R | Multiply weight by 16 where the minimum completed returned Q path range is ≤24. |
| P | Placebo for R. Shuffle the indicator among sampled writes of the same first writer role inside each root, seeded `2026122705`. |
| D | R weights. Remove 90% of the weighted squared error of each root's mean signed residual from the loss, retaining a small absolute anchor. |
| A | R weights, use `clip((S−S′−H+H′)/2,−128,128)`. Opposite corrections to the two views force antisymmetry and leave the old tempo in place up to rounding. |

Use linear interpolation with zero pinned at activation zero, knots at 4, 8, 16, 24, 32, 48, 64, 80, 96, 112, 127. Shared coefficients plus per-bucket deviations. Ridge strength `λ` on shared knots, `4λ` on deviations and `λ/16` on bucket biases; try `500, 5000, 50000` in increasing order. Use a diagonally preconditioned conjugate-gradient solve. Keep the optimizer, samples and regularization options the same across U/W/R/P/D/A. Test the linear operator and root centering on a small independently formed matrix.

**Calibration and export.** Keep the direct C control and a direct U version. For the principal six comparisons subtract each phase's weighted mean change of T and regress the change of A off the original nonmaterial A on the fit rows, using the same base weights. This calibration control uses no grade labels. Convert to integer sixteenths as in the release, allocating any unused signed-word headroom equally to lanes of that subtotal, clipping at the word limit. Check the final sum including the material skip with [bounds.py](bounds.py). If needed shrink the correction in steps of 1/8 until certified. Quantization and clipping can change the realized scale; report it.

**Selection.** Choose the ridge strength separately for each family minimizing the within-root weighted variance of `new − H − d` in White's perspective on **validation**, evaluated on integer scores, with R weights and 10% anchor as in D. Use smaller corrections (higher λ) on exact ties. Keep the uncalibrated U version at U's choice. Keep all seven comparisons even if the best fit underperforms H. On **measurement** report that loss, uniform loss, the conditional loss on the actual low-range Q writes, counterfactual calibration, and paired uncertainty grouped by six-ply family. Also check an untruncated teacher difference. These measurements only describe imitation.

**Decision test.** Run all exports, H and H at double work on the already exposed 512 development histories at 16,384 counts, grading new proposals with [the same independent procedure](../live/dev-plan.md). Compare R vs U, W and P, D and A vs R, each vs H, U vs its direct version, and C vs H. Affects choice of further investigations, with no confirmation inference. Plan the separate games before running them. Leave the sealed live decision and game samples untouched.
