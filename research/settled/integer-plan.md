# Exact integer changes to an observed line

07:32 UTC · 27 December 2026. The [matched tactical game](../verdicts/README.md) revealed that improvements in static scores can disappear after the first serious exchange. The [full model loader](../lanes/README.md) makes arbitrary integer increments possible without paying an additional instruction at search time. This experiment combines the two. It starts with the **original** input sums, biases, lane schedule and response curves. Change only integer piece-square contributions to the hidden sums. No gradient through a rounded activation or new feature is needed.

## A coordinate can occur four times

The basic observation is a **pair** of positions, compared in root perspective. Select a board for each member, either its initial tactical endpoint or a stand pat determining its backed-up value. Its activation is the clipped sum of the original bias and one weight per occupied square in a normalized view. Both players' views use the same weight matrix. A single candidate adjustment can occur once in each of the two views **on both boards**. Keep one posting per affected pair with a four-bit mask. Within each affected view apply the integer change to the *unclipped* sum, clip, and look up the actual signed output word. Recombine all affected terms before computing the change of loss. The same correction acting on both boards may cancel.

Let `e_i = H_i + u_i − T_i`, from the player to move on the selected board, where `u_i` is the exact change in summed readout sixteenths divided by 16. The unchanged H offset uses the released scored value. Score the final player after its integer right shift. For an absolute anchor `a` and a pair coefficient `p`, use

```text
L = w [ a (e_1² + e_2²) + p (e_1 − sigma e_2)² ]
```

where `sigma` is +1 if the same player moves at both stops and −1 otherwise. The within-pair term compares values from the original mover's point of view even when the witnesses have different path parity. `w = 1 / (1 + (k/300)²)`, with the shared original root threshold `k`. Keep normal pairs with neural witnesses for both sides. Use the same pairs across designs whenever all required labels are present. Exclude neither losses nor surprisingly large mistakes by H.

For each proposed change of ±1, accumulate the **exact** improvement in this surrogate (quadratic in the observed changes, with the true LUT jumps) per six-ply family `g`. Commit a change only if

```text
sum_g gain_g > z sqrt(sum_g gain_g²).
```

Among eligible changes take the larger gain, preferring the negative one on ties. Each commit reduces the training objective. With `z > 0` one lucky family cannot carry an update: by Cauchy–Schwarz, a strict improvement at this threshold requires more than `z²` families with positive contributions. This is a regularizer. It is not a significance test after adaptive selection. Use `z = 0, 2, 4` as separate designs, one sweep of all 112 lanes in a fixed random order from seed `2026122711` with randomized feature order within each lane, identical across models. Starting again from H for every fit and touching each weight at most once keeps all activations within 32 of their originals. Check all actual bounds after training. Preserve the original response of absent, invalid pawn squares. Verify monotonicity and arithmetic on small examples by independent rescoring.

## First design: tactical supervision with known answers

Before waiting for the two deeper teacher streams, test a direct engineering question. Can we predict any of the **remaining** H–S differences in the fixed four-ply tactical game? Keep pairs where both H witnesses and both S witnesses are normal neural stops. Compare three labels:

- `direct`: input the original endpoint and target its S static score;
- `leaf`: input H's selected leaf and target S **at that leaf**;
- `credit`: input H's selected leaf and target S's **backed-up** score starting from the original endpoint, signed into the leaf's perspective.

`credit` risks awarding a good score to a bad reply. `leaf` can never teach that some other reply should have been preferred if the selected leaf itself was judged well. Reevaluate the actual minimax branches after fitting to expose these failures.

For each series estimate the phase-specific mean of `clip(T−H,−128,128)` on training observations only, subtract that constant and limit the remaining correction to ±128. This suppresses the most obvious global tempo change. Hold the numerical units otherwise fixed. Compare absolute training `a=1,p=0` and contrast training `a=.25,p=1`. The 18 fits all start from H. Keep one `z` per label and loss by **validation** ordering against the teacher's backed value after actually replaying four tactical plies with the new weights; among equal numbers of correct orderings (half credit on student ties, ignore identical teacher values), prefer the larger z. Include identity as a separate reference, not a candidate in this selection. No choice uses `measure`.

Report paired uncertainty by family on `measure`, active lanes, changed numerical scores and changed best tactical paths, including a comparison against the assumption that the original H witness would stay in force. Test the winners against independent judgments on the earlier matched histories, with the selection disclosure. No gain inferred from fitting alone. Specify games before running them. Define deeper-teacher and alternative representation tests separately.
