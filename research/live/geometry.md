# Which paths survive a cutoff?

27 December 2026 · Derivations for a finite, fixed game. The real engine changes its game as it searches. Its measurements require a separate test.

## One scalar per end of a path

Orient every score toward the root player. At a stopping point with score `h`, let `L` be the largest value of an off-path child of any MAX ancestor, and `U` the smallest value of an off-path child of any MIN ancestor. Use infinities when an alternative is absent. [The previous result](../continuations/selection.md) says the smallest uniform perturbation allowing this path to be optimal, with independent mutable leaf occurrences and favorable ties, is

```text
2ε = max(h,L) − min(h,U).
```

**The numerator is exactly the range of the backed-up values on the path**, including both endpoints. Each MAX ancestor is at least as high as its best off-path child. Every node on the path is at most `max(h,L)`: on the way up a MIN cannot increase the path child's score and a MAX can increase it only by taking some off-path value. Thus the maximum equals `max(h,L)`. Reverse the argument for the minimum. No list of siblings is needed.

For a trace of intervals `[lᵢ,uᵢ]` covering those values, an outer enclosure of the range is

```text
max(0, maxᵢ lᵢ − minᵢ uᵢ)  ≤  2ε  ≤  maxᵢ uᵢ − minᵢ lᵢ.
```

The lower end uses the largest possible overlap of the intervals; it can be zero when the ordering remains undecided. Treating a score outside the search window as exact can yield a spurious ordering. Even this enclosure needs valid bounds on one common game.

## A traversal that retains every path up to a prescribed range

Let `D ≥ 0`. Start with `a = −∞, b = +∞`. Use ordinary fail-soft alpha–beta recursion with **one** change: stop trying children when `a − b > D`. In particular, equality does not cut, even for `D = 0`. Pass both numbers unchanged to the next child, including when `a ≥ b`. At a MAX node, start the local best at `−∞`, raise it after each child, and raise `a` to at least the local best. Return the best value actually obtained, independently of the input `a`. Reverse at MIN. Child order can vary, but the tree and leaf values cannot change in response to the scores. No transposition table, aspiration restarts or depth reductions are assumed here.

**Claim 1.** At entry `(a,b)` the return `r` equals the true value if `a−D ≤ r ≤ b+D`. A lower return is an upper bound; a higher return is a lower bound.

*Proof.* `a−b ≤ D` at entry. A leaf is exact. At MAX a child returning above `b+D` immediately ends the search and by induction supports that lower bound. If the final return is below `a−D`, `a` never increased, all child returns were upper bounds and all children were tried. Otherwise there was no cutoff above `b+D`, and the first child attaining the final best could not have returned below its current `a′−D`: `a′` was at most the larger of input `a` and the eventual best. It is exact. Every other tried child is either exact or bounded above by its return. All children were tried. MIN is symmetric.

**Claim 2.** Filter visited paths by the range of the actual returns along them. Those with range at most `D` are **precisely** the paths with true range at most `D`, with identical values at all their nodes.

*Proof.* A finite `a` is witnessed by a MAX ancestor's prior child that was exact or supplied a lower bound; an upper-bound return below `a−D` could not have increased `a`. The ancestor's true value and reported return are each at least `a`. Likewise some MIN ancestor has both values at most each finite `b`. Thus a node returning above `b+D` lies on paths of range greater than `D` in both games, even at the node itself. The same holds below `a−D`. Every omitted branch descends from such a cutoff. Any remaining qualifying path has exact returns by claim 1. At the root the value is always exact.

**Consequence for other visited paths.** In this traversal the observed range is the lower end of the interval enclosure above, if classifying returns by claim 1 and taking read leaves as exact. For example, a return below `a−D` supplies no lower bound on its own value. But a MAX ancestor already returned at least `a`, so the discarded value cannot uniquely realize the observed maximum. Repeat towards the root if that ancestor's lower bound too is unknown. The same reasoning holds at the minimum. This argument needs real ancestor witnesses. Artificial scout thresholds and root aspiration windows remove them.

**Claim 3.** If every score edit is at most `D/2` in absolute value, backing up the edited, pruned tree gives the exact root value of the edited full tree. For integer scores `D` may be chosen as twice the largest permissible change.

*Proof.* Restore one omitted edge at a time. Before edits, each intermediate tree admits exactly the recorded traversal because the restored edges follow cutoffs. Suppose the edge was omitted at MAX after a return `r > b+D`. With or without the edge, the value there is at least `r`, and an off-path alternative at an earlier MIN is worth at most `b`. After edits, the two lower bounds become `r−D/2` and the upper bound becomes `b+D/2` because extrema preserve uniform error bounds. The lower bounds still exceed the upper bound. Changing only this MAX node's value between two such numbers cannot change the root: on the way to that MIN, each ancestor applies a floor or a ceiling. Either the two values have already become equal or both remain above the opposing ceiling. The MIN therefore erases any remaining difference. The reverse cutoff is symmetric. Restore all omitted edges.

This last claim also permits asymmetric edits in a common interval `[−x,+y]` with `x+y ≤ D` by the same argument. A large unbounded teacher edit can invalidate the cutoff. In that case one can keep a conservative interval for the omitted options and reopen branches when the winner is ambiguous.

## Limits

This is an exact calculation for an explicitly specified finite tree. A live search can stop halfway through a branch, repeat it with another window, obtain a cached value from another depth, or replace the whole branch by a heuristic. A scout threshold can originate in a question imposed by its caller instead of a real sibling. None of the three claims certifies these procedures. Even in the exact game a larger `D` can make pruning unaffordable. The price of collecting the paths and of acting on them must be measured separately.
