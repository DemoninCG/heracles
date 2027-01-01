# Does choosing the better method separately break a comparison?

08:47 UTC · before inspecting the four mixed preferences. The [first routers](plan.md) can choose on any new writer. A different unit of choice is **one whole tactical question**: once chosen, keep that method for all the tactical continuations of this endpoint. Neither unit is necessarily right. Here we can calculate the effect of choosing separately without a Monte Carlo experiment.

## A cancellation identity

Two alternatives A and B face the same numerical question. Each can be judged by H or a second method S. Give a point for ranking the two in the order preferred by independent referees, half for an exact tie. Write `u00`, `u10`, `u01`, `u11` for the four outcomes when the A and B choices are respectively HH, SH, HS, SS. Define

```text
gain D = u11 − u00
interaction I = u11 − u10 − u01 + u00
```

A coin of probability p used *once for both* has expected score `u00+pD`. Two independent coins with the same probability score `u00+pD−p(1−p)I`. They use exactly the same expected number of expensive judgments, even when the alternatives have different fixed costs. A positive mean `I` makes the independent choices worse by a known amount. A negative one makes them better. The cause could be different offsets, scale, correlated error, ties or actual complementary judgments. This calculation assumes fixed trees and no sharing between the two branches.

For an actual pair of binary decisions `x,y`, let `r=(x+y)/2`, and take `p` to be the mean of `r` in the sample. By substitution the difference from the common coin at that p is exactly

```text
Cov(r,D) + E[(x−y)(u10−u01)/2] − E[|x−y| I/2].
```

These three terms distinguish choosing *which questions* merit an expensive answer, choosing *which side* needs it, and the interaction lost on split pairs. This is a diagnostic decomposition. The signs and sizes for a selected split can differ from those of random splits. A common coin is a counterfactual benchmark; an engine seeing one question at a time cannot in general know its future competitor.

## First transfer test

Use the already exposed [1,151 agreed pairs](../verdicts/README.md) with the two independent Reckless and Viridithas opinions. Compare H with S, the board-only part of S−H, a constant +32 control, the two installed readouts, and the four graph fits. Try static, then one to four tactical plies with the ordinary SEE filter. Keep scores in the original player's perspective on both alternatives, including alternatives where different players move. Compare the *exact expectation* of independent assignment with the common coin at p=1/2, cluster uncertainty by opening. Split the S and Guard results by whether the **initial** movers on the two boards are the same. Inspect strict spoiled comparisons on which both uniform methods are right, and rescued comparisons where both are wrong. Include the hindsight best of four assignments and the best uniform choice for perspective.

Also use the [newly fitted selectors](gates.npz) on the two original positions. Score the start as a Q scout, preserving the shared question, and keep the choice unchanged for that whole endpoint at each horizon. Report the exact decomposition above. The fraction purchased is per endpoint, **not** a claim about work when tactical trees differ. Verify arbitrary four-outcome patterns by enumeration. This study is independent of games in flight.
