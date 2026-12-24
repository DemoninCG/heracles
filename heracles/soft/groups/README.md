# P15 · Learn which edits to measure together

Seven compiler objects revealed two interacting groups. The resulting
15-run model ranked all 64 programs correctly. Adding individual edit
prices got 976 pairs wrong. A 22-run quadratic model made the same
best-fit choices as the discovered groups, despite much larger timing
errors. **Neither model is accurate enough to certify a close win.**

[Protocol](plan.md) · [lab log](ledger.md) · [design](evidence/protocol.json)
· [forecasts](evidence/forecast.json) · [held-out scores](evidence/report.json)

## Discovery

The input is the H64 [P9d](../callers/README.md) menu: enable or
disable register calls for each of three operations in two callers.
The operator knew the split and twelve stock timings. The grouping
routine only receives the original compiler outputs with all six
switches off and with each switch on alone.

[Fingerprint](discover.py) all 59 functions, including gaps and
references. Literal comparisons connect all six switches: moving Q
changes the relative references inside AB. Express the same targets
as (function, offset) instead. Now the first three changes affect
only Q and the others only AB. The resulting ownership prediction
held on all 64 objects. The compiler grammar is specific to these
Retro68 objects. A signature is a hypothesis about coupling, not a
proof that changing two inputs cannot change a third function.

Measure the baseline and every nonempty combination within each
group. The sum of the Q-only and AB-only prices less the shared
baseline predicted 49 other totals with **2.31 ticks mean absolute
error**, 2.16 on the 38 newly measured challenges among them.
The other 11 were previously public but excluded from fitting.

## Did a wrong price change a decision?

Use the actual sizes. Fix each switch off, on or free and stress
every integer cap from 154,906 to 155,613 bytes. Of 516,132
correlated cases, 343,605 have a solution. [Compare](compare.py)
the chosen fit with the measured fastest in each.

| Method | Stock measurements | Pair reversals | Slower choices | Worst loss |
|:--|--:|--:|--:|--:|
| Separate switches | 7 | 976 | 137,738 | 2,232 ticks |
| Best other balanced grouping | 15 | 320 | 20,868 | 615 ticks |
| Discovered grouping | 15 | 0 | 0 | 0 |
| All pair terms | 22 | 1 | 0 | 0 |
| P9 short-clock forecast | 1 + 8 profiles | 18 | 0 | 0 |

All nine alternative balanced splits lost. The seven compiler
inputs cost 24.646 CPU seconds in P9c; finding the groups cost
124 ms. Testing the policies required 52 new guest runs in addition
to twelve sealed observations. See [charges and counterexamples](ledger.md).
With no constraints the no-search rule `77` still tied the winner.
No new player or model-attribution claim.

The best-fit experiment does not test whether a gain exceeds the
qualification margin. The discovered model misclassified **five**
directed comparisons, including three false passes. Require actual
guest timings. [P16](../overlap/plan.md) asks which parts of the
method survive when edits cross functions.

With [the guarded launcher](../regions/README.md#reproduce),
`run heracles/soft/groups/seal_groups.py` replays the archive offline.
For new measurements `discover.py` needs the private P9c compiler
outputs and P9d installations.
