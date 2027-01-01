# What is the useful information in two integers?

07:50 UTC, before ablation games. In the same 256-pair screen at 16k, applying the `Risk` correction at all raw neural writes gave 58.01% [54.88, 61.13]; at new Q writes only, 51.46% [48.32, 54.61]. All-writes Guard was 59.47% [56.24, 62.71]. A good way to economize might be to need less information. Separate a new score scale from which piece is at risk and which side could take it.

For side to move, define `x` as the largest nominal gain available by capturing an attacked opposing piece. Let `y` be the largest such gain for the opponent if given the move. Ignore legality and pins; an undefended victim counts in full and a defended one counts only for the positive part of value minus cheapest attacker. `R(x,y)` is the already learned 10 × 10 table, with separate versions above and below phase six. `C` denotes the 24 affine coefficients in **this same model**. The earlier Scale comparison used its own fit. Keep rounding and the ±192 cap after combining the terms.

- `base`: `C + R(0,0)`, requiring no graph. This is the exact no-exposure value.
- `take`: `C + R(x,0)`; `save`: `C + R(0,y)`.
- `sum`: `C + R(x,0) + R(0,y) − R(0,0)`. No learned interaction in the combining table.
- `pure`: `R(x,y) − R(0,0)`, retaining the original H slope and the same value on positions where neither side can apparently win material.
- `half` and `strong`: `C + R(0,0) + k [R(x,y)−R(0,0)]`, k = 1/2 or 3/2. Round the resulting word to nearest with half toward even. These change the dose without a new set of features.

Do this by transforming only the frozen parameter file. No new labels. Verify that the unaltered `every:Risk` control matches all earlier development submissions. Use the entire `screen` opening set, both colors, H at 16,384 against each challenger at 16,384; log all outcomes and cluster the uncertainty. Compare the *direct* differences of scores on common starts. A model compiled with a simplified table still pays for both attack maps in the generic implementation. Test the potential at fixed counts before optimizing. The high-work comparison is specified separately; no choice here consumes the reserved openings.
