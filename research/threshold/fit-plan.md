# Compile a comparison, leave the score in its original units

06:16 UTC · before fitting any model. The [collection plan](plan.md) specifies the eligible narrow windows, the four shadow labels, and which ones remain hidden from a deployed player. Use only the already frozen histories and the original H trajectories. Keep the live confirmation samples sealed.

## What question was worth asking?

Use `A_H = [H ≥ beta]`, `A_S = [S ≥ beta]`, and let `C_H` and `C_S` be the results of giving the side to move all its tactical replies but no stand-pat option at this node. Then `Y_H = A_H or C_H` and `Y_S = A_S or C_S`. For a proposed replacement bit `f`, the disagreement with the teacher's answered question while keeping the old tactical continuation is exactly

```text
[ (f or C_H) != Y_S ] = C_H [not Y_S] + (1−C_H) [f != Y_S].
```

The first term cannot be repaired here by changing the standing judgment alone. When instead the descendants are already taught, the loss is `(1−C_S) [f != A_S]`. The two problems have different answers. This derivation uses the finite, delta-free tactical game. A real intervention can change available captures, depths, time, hash bounds and which later decisions are asked. Measure all those discrepancies that the experiment can see.

Four fit targets:

| ID | Bit | Rows penalized |
|---|---|---|
| S | `A_S` | all |
| I | `A_S` | `C_S = 0` |
| Y | `Y_S` | all |
| F | `Y_S` | `C_H = 0` |

Fit each stage independently. Use the true caller perspective. On a predicted conflict with H return the nearest integer on the predicted side of the narrow window (`beta` or `beta−1`). Otherwise leave the exact H score alone. Never overwrite the original cached evaluation. Compute no new result for an open window, low material phase or outside the declared band. The two shadow answers are supervision only.

## Two implementations and a control

**Table.** For a group of requests sharing a row, choose an integer `t` so that `f = [H−beta ≥ t]`. At `t=0` this is H. Every candidate `t` in `−160…161` has an exact empirical error count from cumulative histograms of the observed gap. Penalize `λ|t|` wrong-answer equivalents to prefer H in sparse rows. Choose the smallest absolute threshold on ties, then the smaller signed one. This costs a single threshold per row on the Mac, irrespective of the number of trial gaps. Include:

1. One global row (`one`).
2. Phase, H and material minus H (`state`). Four phases: 7–9, 10–12, 13–18 and 19+. H and the residual use 16 bins of 64 cp saturating at the two ends.
3. Add the last move's piece type (zero after a pass) and capture flag (`move`); fold the low-occupancy phase rows as above. Use the actual piece now on the destination, including a promoted one.

Choose `λ ∈ {0, 0.04, 0.25, 1, 4}` separately for each target and capacity by fewest errors on its own validation loss, larger penalty on a tie. Record the behavior of a refusal to change anything as an independent reference. In the zero-penalty case rows absent in fit still resolve to H.

**Tree.** As a comparison with adaptive allocation of memory, train a binary CART on H, beta, material, their three differences, phase, capture flag, moved type, source and destination ranks oriented to the mover, folded destination file and distance, and whether the last destination is under pawn attack. Consider 64, 256 or 1,024 leaves, minimum leaf size 128, Gini impurity, fixed seed `2026122707`. Select by the same validation loss, smaller tree first on ties. Enforce signed integer comparisons and check predictions of the exported model independently. Estimate and, where there is opportunity, measure the actual deployment cost.

## Decision criteria

Report direct stand-pat error, tactical-answer error holding H descendants and holding S descendants, and wrong answers when predicting the whole tactical result without a search. Show grants and vetoes, separating cases in which `C_H` would already cut. Report paired changes by six-ply opening cluster. These are **classification** measurements. A disagreement near the threshold receives the same mark as a hidden mate. A reduction in this loss does not establish better play.

Use the 512 exposed live histories at 16,384 to compare these models and the full-information versions under the same gate. Check one copy of H before and after instrumentation. Include the cost of *finding* the request in any hardware comparison. Nominate a fixed screen before evaluating in games. None of these experiments changes Heracles 3.6.
