# P18 · Infer an edit's enabling condition before choosing a region

[P17](../probes/plan.md) found that the optimizer could claim to
understand an edit it had never enabled. Test a repair and separate
two different minimum-cost questions about the same compiled code.
Offline, H64 only. No builds, guests, external requests or player
selection. Charge each requested compiler query, including aliases.

## Input and scope

Reindex each of the two sealed six-edit menus by a hidden rule.
A root edit always takes effect when requested. Each dependent edit
also needs **all** of one or two particular roots enabled. No chains,
exclusions or negation. Use the unchanged menu, all 30 directed
single dependencies, all 60 single dependents with two prerequisites,
all 60 pairs of dependents sharing one prerequisite, and all 180
disjoint pairs of single dependencies. Test both menus, 662 cases.
These are correlated challenges using real compiler responses and
stock prices under artificial constraints, not 662 independent
examples of how a compiler handles source changes.

As in P17, assume changing an effective bit changes the normalized
images of exactly its owning functions, independent of other bits.
The learner gets one opaque tuple from each requested compile. It
knows the grammar, not the number, direction or location of edges.
Never infer semantic independence or execute generated objects.

## Three charges

1. Ask for the empty set and each single edit. Every silent bit
   needs a witness. Query only contexts of roots, comparing versions
   with and without one dependent. Try subsets of size one or two in
   size then key order, stopping at the first positive answer. Compare
   to adaptive tests of **any** root context, maximizing probability
   of a split under a uniform prior on remaining prerequisites divided
   by the number of new compiles. Break ties by fewer new compiles,
   dependent bit then context. If only one hypothesis remains without
   a positive witness, request a cheapest positive pair. Derive the
   owner set from that pair. Test the inferred condition and every
   owner over the entire product. Keep the unconditional and the
   original single-dependency cases separate from wider stress tests.
2. Build a bipartite graph. The vertices on each side are the reachable
   local states of one maximal scope; an edge is one effective whole
   program. Both test menus have two maximal scopes. **To collect
   code** we must cover every vertex. After the probes, match as many
   pairs of uncovered endpoints as possible and cover the rest
   individually. Verify optimality against a general set-cover solver.
   Require every requested function image to match, and check the
   actual graft against all decoded objects on each original and a
   representative of each nonempty dependency family.
3. **To price programs** with additive local costs, one needs a
   spanning forest. Use probe edges first, in key order, then other
   legal keys in order, skipping cycles. A full forest already covers
   every vertex. Check design size, rank contributed by the probes and
   the resulting minimum number of additional compiler queries by
   independent binary row reduction. Derive prices by alternating
   along paths, check every training result, and test on the original
   stock prices for every distinct legal key. Report aggregate timing
   errors, pair reversals and all directed 0.2% gate errors. Compare
   with covering code first then extending the design and with simply
   timing every legal key. Do not time a predicted object.

Success needs no wrong programs and strictly fewer mean charged
queries than sequential witnesses for the objective in question.
Report worst case as well as means. Mathematically exact query counts
for an additive model do not make that model an exact emulator.
All compute under the shared guard, nice 15 and power-saver.
