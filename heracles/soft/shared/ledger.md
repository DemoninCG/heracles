# P5 experiment log

The eight D31 graphs regenerate 3,348 layouts, 2,028 needing no long
constant. Dominance with witnesses leaves just 14 / 24 at H64 and
20 / 32 at H112 (base / larger ABI). A H112 caller can prefer a
different body even when two callers take an identical number of
paths. Up to 36 distinct preference orders. Peak 74.1°C.

All four runs completed under the caps. The suffix sweep in total
cost order took 4.05 / 6.97 ms CPU at H64, 15.60 / 24.94 at H112.
The naive sweep for H112 long took 1.381 s and reached 3,184 keys
instead of 67. Ordinal-rank ordering was worse on all four. Unlike
P2d there were **no** local nomination misses (656 cap decisions).
The callers here can all use every body. Independent tests covered
every caller pair, plus group partitions of 2, 4, 6, 8 and 10 sites.
Peak 71.2°C.

At H64 the maximum saving in this menu is only 0.03174% of P2a
clocks with free dispatch. H112 reaches 0.205689%, just above the
optimistic cutoff. Explicitly subtract the call/return cost and ask
whether any *inlined* opportunity remains. Full-suite prices are
for solver measurements, not for choosing an engine patch.

## Follow-up before changing the solver

The price vector may distinguish two prefixes that differ by only
a constant on all possible nonempty continuations. Try a canonical
key: expand the min of installed prices as a sum of positive steps,
each charged only if no body in a mask is installed. Merge the same
mask across callers. Check equality with both previous methods and
measure keys, residual width and CPU at the same four scales. If
it doesn't pay, retain only as a specification. As an independent
challenge test small generated menus with ties and zeros, including
a locally dominated global winner, against complete set enumeration.

The canonical step expansion gave the same fronts in 3.70 / 7.06 /
16.82 / 23.86 ms CPU. Distinguishable layer keys fell 143 → 133,
245 → 238, 452 → 442, 612 → 604, with **no** change to peak keys.
Call this a tie; retain as a specification. Seven of the 321 generated
tests lost a frontier to local nomination, none to either exact solver.
In the real data, access savings peak at 1.53 / 3.71 clocks per visit,
even choosing the best body independently. A new call costs at least
34 clocks including return. No sites can justify that. Do not build.
Sealed and replayed all completed scales, including the timed trials'
decisions, keys, source pins and witnesses. Peak 76.1°C.
