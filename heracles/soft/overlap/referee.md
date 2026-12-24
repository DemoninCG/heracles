# P16b · When should the optimizer stop trusting a price?

P15's estimated ordering was exact but five directed 0.2% gate
decisions were wrong. Before any P16 held-out timing, freeze the
following simulation. This reuses the P16 measurements once; it
does not request new searches or permit predicted qualification.

* Take the P15 maximum **absolute** residuals for the three subsets
  and total, ±4 / ±3 / ±5 and ±8 ticks respectively. Every measured
  training program has radius zero. Never fit to P16 residuals.
  These envelopes are empirical, not universal bounds.
* Judge all 4,032 directed pairs. Apply the aggregate and strict
  subset tests at opposite interval endpoints. If even the favorable
  comparison fails, refuse. If the unfavorable comparison succeeds,
  predict pass. Otherwise defer. Reveal one actual P16 result at
  a time until no decisions are deferred, recomputing all decisions
  after each measurement. Measure the unpriced program occurring in
  the most unresolved pairs, tie by key.
* Compare against pricing every initially uncertain endpoint and
  against revealing programs by predicted aggregate speed (ties by
  key) until the same stopping rule fires. Record extra runs,
  out-of-envelope residuals, any erroneous determinate predictions,
  and final false passes and refusals. Any final error rejects this
  method as a substitute for judging **this** decision table. Also
  report the result of the same rule on P15 as calibration only.

## Compiler costs are separate

P15 needed 15 whole-program prices. If we use our own object
assembler, do we also need 15 donor compilations? Once the seven
mandatory observations identify two maximal scopes, group the
remaining local configurations by the settings shared between scopes.
In each group, any missing configuration on the left can be paired
with any missing one on the right. Measure one compilation per pair,
padding the shorter side with the shared setting. This should attain
the lower bound given by the larger missing count per group. Check
on both P15 and P16 against independent minimum set cover, then
reconstruct all original objects and all deterministic ELF emissions
using only these donors. Charge actual compiler costs, separating
the cost of testing the method from hypothetical production costs.
The object exercise is retrospective; the protocol and calibration
for the decision test precede the P16 held-out run.
