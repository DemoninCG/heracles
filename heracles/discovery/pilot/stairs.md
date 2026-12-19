# D50 · Did less work buy another completed iteration?

Retrospective method test on **P alone**. [D46](footprint/result.json)
`cc4a70b9932d57e67bdeb42c6c2070f8bc337014206fedaca3878ce6c609dada`
and [D47](stride/result.json)
`c583b27aa909b69d9543d7fa22e905b2aa718875ced4309ed6816175599368b1`
already exposed their endpoint results. Before calculating any surfaces
or predictions. Independent of D49. P is parked. No new search, labels,
author calls, games, timing or implementation decision.

## Mechanism

Taking the deepest common finish combines a cost difference with a
filter determined by **both** searches. If a player gets through an
extra iteration, that entire extra finish disappears from the statistic.
One unusually costly last iteration can also reverse the previous
saving. Test these two effects separately.

* Use the four D46 P panels (both warm-ups and targets separately)
  and three D47 panels. Reconstruct all cumulative iteration counts
  and P prices. Hold the actual state at the start of **each turn**
  fixed, including all previous full searches. A virtual cap changes
  only this turn; never synthesize a submission at a smaller cap.
* Count completed levels at every multiple of 64 up through the original
  count cap. Strict inequality: a count hitting the cap stops at the poll.
  Keep all earlier mate ends as plateaus. The one forced turn counts
  depth one for both throughout. Verify the unpriced endpoint equals
  every published ply change. Also report virtual completion if each P
  milestone costs `counts*14000 + fee` clocks vs `cap*14000`, and twice
  the fee. Treat this last comparison as a sensitivity calculation, not
  a reconstruction of real-time polls. No extrapolation past the cap.
* Reassemble the last common finish saving from the entire prior prefix
  plus the **incremental last iteration**, including depth-one cases.
  Report signed contributions, one-root deletion range, and split roots
  by actual endpoint depth change. Cross-tabulate whether a positive
  priced common saving bought extra raw depth. Count reversals from the
  preceding common milestone, excluding ties.
* Split **mean extra depth** on the top half of the cap grid between
  all common levels and the unpaired levels that only one search ever
  finished. Integrate each step by interval length. Independently sum
  level counts by binary search at every cap. Report quarter points and
  the whole top-half mean, both as plies per turn. A timing-panel root
  is not an independent chess game.

## Discovery intervention

When buying only 75% of a count screen, try ranking diagnostic cases by
the area between the two completion curves instead of the last common
milestone. The parent ranks by **absolute** priced work difference at
the deepest common iteration before 75%, descending. Challenger uses
absolute signed area over caps in (50%,75%], also descending. Both
use a single tariff, truncate to the affordable prefix **before**
computing features, break ties by original index, no other information.
Use the top quarter of each panel. Utility = sum of absolute **raw**
full-cap depth changes found, with uniform expectation and distinct
changed-depth roots alongside. An oracle above this is descriptive
only. Keep for another rehearsal on ≥2 extra plies found on D47 second,
no combined loss on ordinary/late and no loss over D46 targets. Neither
success nor failure qualifies a new engine policy. Do not use this to
rank move quality or claim fresh transfer.
