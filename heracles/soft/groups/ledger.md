# P15 laboratory log

[Rules](plan.md) before any new guest screen. The six knobs are
individual public/private edges, already selected for P9. No caller
name, source offset, P9 linkage split or previous timing is an
input to the grouping function. Generate two partitions on the
**same seven original objects**. The 6 non-base compiles cost
20.782 CPU s during P9c.

Reproducing the design from these inputs gives protocol `b4c28d3e…`.
59 sized functions. With literal references, `01`, `02`, `04`
change both Q and AB; `10`, `20`, `40` change AB. A single connected
component needs all 64 screens. With symbolic targets, each effect
set contains just one function. Two components, 15 training screens:
`00`, `01`…`07` and `10`…`70` in steps of eight. `00` was already
measured. 49 tests including 38 with no previous stock timing.

## Locked and measured

Protocol as above, design CPU **124.36 ms** including parsing and
checking the seven objects (24.646 s archived compile CPU including
the matching `00` control). All 59 functions × 64 builds agreed
with their predicted ownership, including the unchanged functions.
14 new training screens took 84.01 s wall. Lock `e5f5592c…` before
the 38 new challenges. All 52 new stock screens took 291.62 s,
peak 74.6°C. The competing P9 pilot had eight diagonal observations
at ⅛ node limits, 149.73 s recorded wall including validation of
the observer data, plus one stock anchor. The complete P9 observer
stage with builds, diagnostics and four extra challenges took
678.53 s. These are different costs and host conditions.

* All 2,016 pairwise rankings agreed for the detected groups.
  Over the 49 held-out totals: actual − predicted −8…+3 ticks,
  seven exact, mean absolute 2.306. Over the 38 new tests: −6…+3,
  five exact, mean absolute 2.158. Held-out subset absolute means
  1.510 / 0.980 / 1.531 ticks.
* Of 516,132 partial-assignment × byte-cap tasks, 172,527 had no
  fit. The detected split produced zero regret and zero ties on
  the other **343,605**. The best other 3+3 split `23+54` selected
  a slower fit 20,868 times (7,723,228 ticks, worst 615). Individual
  prices missed 137,738, total 121,062,882, worst 2,232. This
  comparison uses real installed bytes, not estimated eligibility.
* Quadratic (22 panels) and P9 short-clock prices **also** chose
  every optimum. They reversed one and 18 ranks and missed totals
  by 144.83 and 50.30 ticks on average. The single quadratic
  reversal, `47` vs `64`, never changes a winner here. The trivial
  unrestricted nomination remains `77`.
* **Reject using estimated ticks for admission.** Of 4,032 directed
  comparisons there were false passes `24` vs `21`, `34` vs `31`,
  `54` vs `51` and false refusals `25` vs `00`, `26` vs `44`.
  The first was forecast to save 295 ticks, actually saved 291,
  needed 295. Quadratic also got five gates wrong, on other pairs.

All 64 installed compiler/application references checked, including
the 12 prior panels. Six records, manifest `f8011f23…`. Offline
replay regenerated the grouping from the archived seven originals,
challenged it using the already validated P9d re-emission, and
reproduced the measurements' decisions. Peak 71.8°C. Next: share
an edit between callers in [P16](../overlap/plan.md).
