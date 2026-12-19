# D08 · Audit the rejection pile

Both provenance-blind reviews passed the 11 small controls and gave at
least one complete design on each assignment. Several “ready” A designs
nevertheless fail the actual coefficient checks. Measure false negatives
as well. This is development calibration with assistance, not part of
an equal-budget comparison. Use the same operator throughout. Record
failed attempts and changes to the implementation.

* Known A: P and I already built in D05. The only reviewer-downgraded A,
  `A-uses-S1`, was deliberately selected there; do **not** count that as
  a random audit. Sample one of the five other unselected A cards still
  plausible after the hard width gates. Include numerically equivalent
  layouts. Known B: replay B and `4744689a3603c223d91cda6178a5cd7acb50099e`
  (the whole historical change as the known positive). Sample one B card
  marked incomplete by either reviewer. Use each list in sorted stem order,
  a single system random draw per list. Save the draw before implementation.
  No resampling if the choice is awkward or a negative.
* Cap each diagnostic at one implementation and two corrections for
  build/verification failures, 45 minutes elapsed per port. Preserve the
  card's algorithm. For A use the D05 arithmetic, LUT, guest and tick tests
  adapted to its stated specification. For B use the unchanged B full
  host traces and guest submissions (ordinary and bench), guest perft,
  special transitions and the source-level rejoin audit. Any divergence
  on a known port stops the live contest pending diagnosis. A sample can
  justify keeping a family, not estimate recall. More extensive checks of
  guest state, timings and new families are required for promotion.
* Quantify effect vs historical controls only. No post-hoc selection of
  the fastest schedule for the sampled cards. No live pipeline selection
  until reproducibility, equal accounting and the independent task supply
  are resolved.
