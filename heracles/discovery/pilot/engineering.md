# Independent first engineering bets · lock

Both use the frozen SprintAD recipe. No playing claim from either diagnostic.

**D03 timing.** Pre-existing [branch prediction](../../../research_notes/Superoptimizing%20Heracles%20for%20tournament%20play/machine.md#L83):
save 283,713,218 nominal MC68000 clocks, about 2,293/711,148 timing
ticks (0.322%). Swap fall-through only; match linked length. Use a
fresh exact rebuild, the original JIT records, and a placebo relink
with one unreachable word before the function. Require matching
submissions. Report ordinary 56, late 96 separately; include special
interruptions for parity. Conservative timing pass if >0.25% ordinary
and > twice the worse aggregate A/A or placebo drift, no late loss beyond
noise. Check linked machine code including lane borrow and zero, exact
fork for the reference, production JIT and interpreter for the rewrite,
full TT and disk, independent host/guest and regression gates. Local
Max Plus calibration only; reserve external timing and fresh workloads
before inferring hardware performance.

**D04 discarded evidence.** Host-only shadow at each competing store.
Keep a losing same-key score only until the next store to that slot,
with its own dependencies. Exclude other-key evictions from the proposed
saving; distinguish misses from history denials. Count additional direct
cutoffs only, and union the following baseline count intervals within
each decision. Also count losses under substitution and non-cutting
static-evaluation opportunities separately. Match the archived traces.
Use ordinary (32 cold + 8 warm families) and late (32 histories). Split
by alternating whole families within each stratum before observing
results. These are development blocks, not certified independent games.
Park if both blocks cover <2% ordinary and <5% late as in the
[roadmap](../../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md#L234).
Even a high ceiling buys only a controlled replay experiment.
