# Which cheap-first decisions can represent one score?

08:57 UTC · 27 December 2026. The [mixed-comparison experiment](compatibility-plan.md) found that switching evaluators independently can damage decisions both would get right. Is it necessary to keep using the same expensive method on a position to answer different requests consistently?

## One bit removes one kind of interaction

For two *complete alternatives* A and B facing one common threshold k, replace their numerical scores by their bits `a = [A ≥ k]`, `b = [B ≥ k]`. Against a strict reference ordering `y ∈ {−1,1}`, agreement with half credit on ties is exactly

```text
(1 + y(a−b))/2.
```

In particular the interaction `I` in the [four-way calculation](compatibility-plan.md) is **identically zero** for binary outputs. Any dependence between the choices of A's and B's evaluators now has no effect at fixed marginals. This uses the common threshold and the specified tie credit. It loses distinctions when both alternatives are on the same side. It also says nothing about dependence among *descendants* contributing to each answer, nor about subsequent uses of a returned numerical margin.

## One position, many thresholds

Fix everything known before a second evaluator runs, including H's score, any cheap board features and all static tables. The unknown second score is an integer `s`. Consider a procedure that receives a threshold `k` and can return **yes**, **no**, or pay to return `[s ≥ k]`. Assume these three actions and no others. We want an answer consistent with some scalar value for this position for **every possible s**. In particular, answering yes at a higher threshold and no at a lower one is forbidden. Assume a finite output range with a certain yes below and a certain no above that range.

**Characterization.** Every such procedure consists of a prefix of yes answers, an interval of paid questions, and a suffix of no answers. Write the last unconditional yes as `a` and the last possibly positive threshold as `b`. Empty paid intervals have `a=b`. The score represented is exactly

```text
v = min(b, max(a, s)).
```

**Proof.** A paid question below an unconditional yes can be made false by a sufficiently small s. A paid question above an unconditional no can be made true by a sufficiently large s. Unconditional no followed by unconditional yes fails immediately. These are all inversions of the required three regions. Within the paid interval the original comparison is monotone. The displayed formula answers every threshold exactly. At the limits of an already bounded s, discard paid questions whose outcomes are known. The statement does not require a distribution on s.

If skipped calls must give H's bit, `a ≤ H ≤ b`. An asymmetric band `a = H−L, b = H+U` buys the expensive answer iff `−U ≤ H−k < L`. The first-Q ±48 experiment happened to use precisely this test. Its cache semantics still differ. It stores an unbounded second score or H at the first request, so a later reader cannot necessarily reproduce the clipped comparison.

**Minimality.** For a nonempty interval and any `a<k≤b`, the two possible scores `s=k−1,k` require different answers. If both are possible for the information already known, a query at k is necessary. Outside the interval none is necessary. This is the lowest worst-case cost for this particular clipped score with just these two sources of information. If a previously acquired score is still cached no repeat payment is required. If another cheap inference narrows s, start with that stronger information.

## Exact fitting in linear time

Put the observations for one cheap state into bins by `k−H`. For each relative threshold accumulate three costs, `Y` when answering yes, `N` when answering no and `P` when using the second evaluator including its price. Costs are arbitrary real numbers; in the experiment below use integer hundredths of an error. In relative coordinates choose endpoints `l=a−H`, `u=b−H`. With inclusive cumulative sums denoted by `C`, the total is

```text
sum(N) + C(Y−P,l) + C(P−N,u).
```

For each increasing `u`, retain the best feasible `l≤u` so far. The least resulting total is the **global** optimum over all such bands in this cell. H-preserving and symmetric bands are restricted versions. The same proof works with a price depending on phase or the particular example. On a finite training set increasing a positive price cannot increase selected training expenditure: add the two optimality inequalities at the two prices and cancel the errors. Transfer to other data need not be monotone.

## Implications for implementation

The nearest numerical answer to H consistent with a bit is H if it agrees, otherwise `k` for yes and `k−1` for no. A lazy reader can reproduce that operation exactly on scouts, using the interval to decide when to acquire s. On open windows buy if necessary and use the clipped scalar itself. Given the same underlying s each time, this has the same *sequence of responses* as eagerly acquiring s even on skipped calls and applying the same projection, including any effect on delta pruning. Induction on the actual search transcript then gives the same decisions and ordinary counts before pricing. Returning the full clipped value on every scout is a different algorithm and the [delta example](../live/questions.md) shows why the distinction matters.

For an interval within H±127, a signed byte per raw-cache slot can store the acquired correction and reserve −128 for unknown. This costs 128 KiB for the current cache. Invalidate it on each replacement, also on main writes. A second evaluator using only the piece placement and side can be acquired on a later hit. Check finite-key aliases and other inputs (especially the halfmove clock for Stockfish) separately. Construct and test the actual masks before claiming a hardware result.
