# D23 · Which 16 lanes can afford to forget?

D21 CA and [D22](tail/states.json) passed. A 1% execution gain cannot
justify arbitrarily changing the evaluator. Before another machine build,
ask how well **retrained** versions reproduce the old scorer and its
decisions at stand pat. No new teacher calls, model API requests, games,
or release populations. This is a short recovery screen, not a comparison
of converged architectures.

**Change the design search, not just the weights.** D21 took the last 16
lanes in file order. That order has no inherent chess meaning. Instead
estimate each lane's *signed* contribution change under both ties on the
first 8,192 training boards. Add one lane at a time to minimize mean
squared **combined pre-shift** error (including cancellation), ties to
lower original index. Require the sum of individual spans in every
memo-eligible bucket ≤32,766, keep feasible continuations; if blocked
fall back to the original final 16 and declare the selector unsuccessful.
Compare after fitting to both the original order and one uniform feasible
16-subset (NumPy default RNG seed 321223, first acceptable draw of 4096).
Charge this selection work separately.

**Use the route.** Before looking at student scores, the D21 opposite-role
projection without its extra halving has per-bucket span sums
`37849 26139 24139 23439 25657 31347 26728 27018`. The only overflow
is bucket zero: the memo cannot be used there! Keep the two roles
unconstrained in buckets 0–2 (phase ≤6), tie only 3–7. Input ties remain
global because copies also occur below the cutoff. Reject an unsafe export;
no rescaling of scores or adjustment to alpha/beta. This change is common
to all role-tied fits; the D21 fixture is not a method control.

**Seven fits × two paired orders.** Start with the actual deployed
integer SprintAD. D = dense 48. H = 32, dropping the selected 16 entirely
(zero masked coordinates, no inference price claim). W = row ties alone,
O = opposite roles alone, J = both, all on the proposed subset. F and U
are both ties on file-order and uniform subsets. Use the D21 input class
mean initialization, symmetric half-difference on the tied roles. Same
data, objective, batch, learning rates and step count for all. Update
inputs as well as head. Gradients add on shared parameters; use straight
through quantization, clipped square and piecewise linear derivatives,
integer QA128 codebook in the forward pass, one LUT rounding, floor
shift, STM material once. Use only encodable symbols. No search on
validation, restarts, new labels or hyperparameter sweeps.

* Use actual EPDs in archived `base_E`, `targeted_E`, `main_E` order.
  Draw a uniform permutation of the 5,570,969 indices (seed 321224).
  Take the first 262,144 unique canonical input lists not present in
  current visits, then 32,768 more distinct for old-corpus drift.
  Deduplicate on sorted mirrored us/them row IDs, ignoring rights and
  clocks. Check every selected feature, label, address and FE score
  against the old anchor extraction. No clipped-row training. FE and AD
  have seen the old corpus; these are not independent data.
* Minimize probability MSE against 75% SprintAD unscaled score (base-10
  sigmoid denominator 628) and 25% original point target (denominator 400,
  12% result blend when present), all in side-to-move frame. Adam
  (.9/.999), batch 4096, 20 epochs, paired shuffle seeds 1 and 2, cosine
  decay to 10%; peak steps in integer units 0.075 for W0 and B0,
  4 for W1 and B1, 0.35 for bends. Total 73,400,320 example updates.
  Keep initial and end-of-epoch training losses and all final integer
  parameters. No picking the best checkpoint or seed.
* Score the 19,261 archived nonmate visits with existing SF/Patricia
  targets, both strata and all roots. They influenced the parent, but
  are excluded from these fits. Report root-balanced error in raw cp vs
  SprintAD, slope, ≥50 cp tails, and probability MSE ×10⁴ vs mapped
  labels. Use actual boards again. Check all results with a separately
  implemented integer forward calculation, including the clipped addresses,
  bounds, exported role symmetry and decoded row ties. Keep the H32
  control in the same host layout.
* One host-only SprintAD replay on the 56 ordinary and 96 late traces
  (≤14,533,916 counts total). Require exact traces. Sample every 97th
  non-lazy phase >6 stand pat separately by workload, recording threshold,
  score and pieces. Check each original score before testing students.
  Report crossings of `>= beta` holding the old window fixed, in both
  directions. Same histories and possible training overlap; a sensitivity
  diagnostic, not new-policy decisions or accuracy. Skip no roots by score.

**Decisions before fitting.** Predict row ties cost more than role ties
on current visits. Retain the greedy assignment for another study only
if J beats both F and U by ≥10% in visit **RMSE** and has no higher
ordinary beta-flip rate, for both shuffles. Otherwise revert the method
to file order. Check whether the initial ranking survived. To earn a
larger refit require the retained joint design to beat H on visit RMSE
in each shuffle, be within **10 cp RMSE of D** (difference of RMSEs),
within **1.0** point of D on mapped MSE ×10⁴ and add ≤2 percentage points
of beta flips to D on each workload. No rounded pass. Otherwise park this
partition as a speed-only project, identify which constraint costs most,
and do not infer an Elo penalty from fidelity or a teacher loss. A change
of partition, training or gate needs a new experiment. Preserve failures;
at most one documented recovery for measurement infrastructure.
