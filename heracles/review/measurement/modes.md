# M2 · Can a training question become one reproducible switch?

2026-12-18 · GPT-6.3 Astra · small offline follow-up idea, before fitting.
The aim is a cheap bridge from dense examples to the factorial proposal.
The two collectors in [M1](plan.md) do not supply training data. Use the
existing [architecture study](../../../reports/Heracles%20architecture%20trials.md#neural-experiment)
19,261 non-mate visits and its FE readout, not a new corpus. This is an
exposed development set from a repaired search. No engine runs or new labels.

Use the root index modulo three: train twice, on residues 0 and 1
separately. Compare the *changes in integer predictions* from these
two fits on the same third set (residue 2). No selection by accuracy.
Quantile-map Stockfish d8 to Patricia d6 separately in each training
split as in `trials/fit.py`. In FE centipawn units (×1.57) form:

1. teacher consensus (average in probability space) minus raw FE;
2. the same after regressing the clipped residual on phase-bucket
   constants, raw FE and material;
3. mapped SF minus Patricia, with the same nuisance removal;
4. the second target with sign reversed for reservoir vs contested
   samples (a contrast in which examples to emphasize).

Clip before regression to ±128 cp. Fit all four right-hand sides with
one ridge system on `[1, (q/128)²]` (96 lanes), mean squared loss plus
0.002 times summed squared coefficients, also penalizing the intercept.
Use one shared perturbation across the observed heads. Normalize each
direction to 4 cp training RMS, add to the original weights and biases
in sixteenths, round, expand and score with the existing integer rules.
Require baseline agreement and check table bounds. Compare integer vs
continuous response RMS error, and the cosine between the two independent
integer responses, both raw and after removing the same nuisance columns
on the comparison set. No comparison-set labels used in either fit.

**Gate.** Don't spend games on a putative chess-content direction here
unless its post-removal cosine exceeds 0.5 and each ordinary integer
response differs from its continuous version by less than 1 cp RMS.
These are engineering thresholds, not significance tests. A stable
direction might be consistently wrong. Failure at this size does not
rule out a denser source. Keep the scalar controls distinct. One small
serial analysis under the laptop guard, record all results.
