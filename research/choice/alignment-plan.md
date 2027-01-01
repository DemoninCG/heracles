# How to compare two evaluators on different boards

08:51 UTC · after observing 112 comparisons that a split can spoil although both fixed methods correctly order the positions. A *common* half-probability choice scored 86.099%, two independent coins 84.752%. Test whether matching the two methods on an inexpensive reference can repair the interference.

Use the same 1,151 decided questions, H and S at four extra plies. Let A and B have values `hA,hB` and `sA,sB` from a common perspective. Select independently, subtracting the same calibration `z` from either S value if used. In either mixed comparison the new difference is

```text
m ± (t−z), where m = ((hA−hB)+(sA−sB))/2,
                  t = ((sA−hA)+(sB−hB))/2.
```

Thus `z=t` makes *both* mixed orders agree with the average margin. It cannot overturn a strict preference common to both judges. More generally both mixed rankings retain that preference precisely when `|t−z|<|m|`, with a tie at equality. When `z` is fixed the two **unmixed** rankings are unaffected. Given access to neither competing score in advance, `t` is unknown. Treat it as hindsight. These formulas concern backed scores on independent questions; live threshold pruning, known results at zero and cache carryover impose further conditions.

1. **Known before play:** compute H and S from both sides to move at the public start of each turn. Clear en passant on the reversed copy. Take half the difference of the corrections, in the root player's perspective, to remove the extra tempo preference. If checked, use zero. Test zero, the full estimate, and half the estimate. Make the same tests with Risk and Guard. A common anchor can be computed once at the root, provided its cost is counted.
2. **Earlier queries:** average the other measured S−H differences at distinct endpoints from *other proposals* on this turn. Exclude both endpoint keys, center in the same root orientation, return zero if no others. This second diagnostic uses further queries whose availability during a live search is uncertain. Never assign them zero price in games.
3. **Hindsight**: use `t` and compare to the score of always averaging. Enumerate the algebra on small integer values including ties. Report cases spoiled and rescued, and the paired change from independent assignment. Compare absolute and squared error of `z` for predicting `t`. Cluster by opening and keep the exposed status. The comparison of cheap controls does not select a candidate for clock trials.

Compare the most direct prediction (full root anchor) on [the current selectors](compatibility-plan.md). A root-safe constant is *not* automatically safe to put into a cache that survives a change of turn.
