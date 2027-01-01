# What does an extra look at the board buy?

05:25 UTC · before fitting the board models, after the calibration and current-input results on Q → M. S in Q → Q scored 86.72% against H, but that route requires about six times as many paid calls per turn as Q → M. A correction that works in both places has two very different price limits. Changing bias and gain alone looked poor in Q → M.

## Hypothesis

H112 adds a vector for each piece and then looks up unary functions. To recognize a direct attack by a distant slider one must know what lies **between** the pieces. Instead of requiring the weights to reconstruct the first occupied square, supply it. Test a small learned function of the graph of attacks and defenses of occupied squares. All pieces participate, even if pinned. On any occupied square the attacker sets will be incomplete for describing a latent x-ray, and seeing an apparent material gain does not establish a legal exchange. Test the learned value in search with the old exchange calculations intact.

The [earlier correction trees](../evaluation/README.md) were good at predicting some static scores when a piece looked loose, but lost badly when asked to choose between tactical continuations. Test this representation on the actual uses of a static estimate in a player that retains its tactical search. The new part of this test is the **division of work** between an unchanged incremental evaluator and an additional judgment prompted by the existing cache state. Directed attacks, mobility, learned piece-square terms and threat features all have substantial prior art.

## Data and measures

Use the fixed corpus from [the branch experiment](plan.md). Training has 4,618,309 real calls on 4,096 roots. Every visit counts, including repeated cache hits. Each record includes the unmodified board before the main search uses H, the budget already spent, depth, window, source of the cached score, H/S, counterfactual H′/S′, phase, and material. The validation and measurement archives contain 598,812 and 581,669 calls respectively on separate groups. No move or game grades for these roots enter fitting.

Label: `clip(S−H,−192,192)` in engine cp. Fit weighted squared residuals with `w=1/(1+(H/300)²)` rescaled to mean one. Use one shared pass to form normal equations. Use ridge penalties on the active feature groups with strengths 100, 1,000 and 10,000; use 1/32 of that for the first 24 calibration terms. Predict a sum of signed integer sixteenths with the H and material terms scaled by 256; clamp the correction to ±192 cp, rounding to nearest as specified in code. Fix one strength per design on the least weighted squared residual of the **integer** prediction on validation, favoring higher penalty in a tie.

| Fit | Inputs |
|---|---|
| Scale | Intercept, H and material by each of the eight existing phase buckets. |
| Risk | Scale plus the two sides' largest apparent gain. Score an undefended attacked victim at its value, otherwise at the positive part of victim minus cheapest attacker (1/3/3/5/9/20). One joint table, separated at phase six. |
| Guard | Risk plus a lookup per occupied square for piece type and color and the two sets of attackers. Compress each set by cheapest class (minor pieces share a price) and whether at least two distinct types attack it. |
| Activity | Guard plus mobility by piece, pressure on king neighborhoods and the number of safe exits. |
| Squares | Activity plus horizontally folded piece-square offsets by piece, oriented to the mover. |
| Edges | Squares plus occupied contacts by the directed pair of piece codes and the target's rank relative to the mover. |

Compare held-out error, changes in sign of the threshold decision `raw ≥ beta` and `raw ≥ beta + 99 × depth` (restrict the latter to depth ≤6), and the within-root signed error about the per-root mean. These cutoffs are diagnostics for a hypothetical controller; history corrections, “improving” and the TT also affect real choices. Include H, a direct estimate of the *sign-preserving* part of the learned change via paired inputs (half sum), and its complement (half difference). On a sample independently check the derived features against python-chess. Report exposure, number of nonzero terms, sizes at export and the cost of a real 68000 implementation before recommending a deployment. The first-order target will not be changed because of games.

Keep the best-scoring design and its cheaper components identifiable. Test each stage inside search on the exposed development histories. Specify whole-game comparisons before running them, including control for simple units and for selective timing. Clocks, sealed partitions and all existing H scores remain separate from fitting.
