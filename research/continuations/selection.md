# Can the player locate the important evaluations?

Exploratory follow-up, specified after the common-game results and before testing these rules. The first 98 strict reversals had median repair cost 4 and median robust cost 5 at the teacher midpoint. Those figures assume knowledge of all answers. A cheap approximation needs to choose *where* to look.

## A quantity available without the teacher

Fix a finite tree. Orient all values towards the original player. Replace each tactical stop by a leaf. Let `h` be a particular leaf's H score. Walk from the root of its proposal to that leaf. At each maximizing node, record the best value among the **other** children; let `L` be the largest of these. At each minimizing node do the same with the smallest values; let `U` be the smallest of those. Missing rivals impose no constraint.

**Claim.** Suppose each leaf occurrence can independently change by at most `ε` in either direction, and ties may be resolved in our favor. The least `ε` such that the chosen occurrence can lie on a best line is

```text
½ [ max(h,L) − min(h,U) ].
```

**Proof.** If the leaf is chosen all the way to the top, its new value `z` passes unchanged through every ancestor. A sibling subtree's value can move by at most `ε` because min and max preserve that bound. Each maximizing comparison therefore requires `z ≥ L−ε`, each minimizing comparison `z ≤ U+ε`, and the leaf itself requires `|z−h| ≤ ε`. The intervals intersect exactly at and above the stated radius. Conversely choose `z` in the intersection. At each maximizing ancestor lower every leaf of every off-path sibling subtree by `ε`; at each minimizing ancestor raise them by `ε`. These subtrees are disjoint. Each value shifts by exactly the required amount, so the path can be chosen. For integer scores round the radius up.

This is a relaxation allowing even terminal scores to move, and treating transposed occurrences independently. With locked terminal values the expression is a lower bound; exact feasibility follows by propagating lower and upper endpoints with those scores held fixed. Zero radius identifies leaves already on at least one best line. Their scores can be perfectly reliable. The result gives **eligibility under a perturbation**, with no claim about its probability, direction or value to the root decision.

There is a related, different limit. If *only this leaf* may change, each ancestor applies a floor or ceiling from its rivals. When `L < U` the result is its new score clipped to `[L,U]`. When `L ≥ U` it is constant, possibly depending on the order of the clamps. This can exclude a leaf individually although several such changes together matter.

## Test

On the same complete two-ply tactical games, independently per proposal, buy 1, 4, 16 or 64 teacher scores (or all if fewer). Use the original H values at all other stops. Rank by the numerator above, with two controls: absolute distance from the H proposal value, and uniformly random ordering. Solve ties by a seeded shuffle, identically across rules. Average 16 shuffles. Keep the original H ranking fixed within a trial, including after a correction. The score **used for ranking** cannot inspect the teacher, the alternative proposal, its grade, or which turns reverse.

Measure changes relative to H on all 600 turns, original grades and external panel separately, and how many of the strict reversals switch to the teacher (ties worth half). Also count disagreements introduced where both pure evaluators already agreed. A rule that merely copies the teacher's mistakes will show up here. This is a test of information given a fully computed H tree; it charges no 68000 time yet. Whole-tree traversal can easily dominate useful work. Test the principle before worrying about a practical representation.
