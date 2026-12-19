# R10 · synthesis plan

After the smoke test (four fork sizes and root results only), before
model calls, fitting or tune payoff. [Local contrasts](R10.md).

* Use the signals in `ask.py`. Larger `push` is more support for B;
  larger `pull` is stronger opposition to A. The fact that the **same
  arithmetic** prefers B under both conditions does not tell us if the
  conditions are interchangeable. Use fixed bins, including ties and
  very small entries after decay. At most four 2-bit signals.
* For every wiring use only fit data; compare via four held-pair folds
  (opening number mod 4). Sum signed local payoffs rounded per event to
  nearest 1/4096, ties to even. Charge 1/8 per positive **raw** address,
  including empty ones. No hard sample floor: in an ordered model one
  unvisited large value could otherwise forbid all smaller values.
  The tax thus favors coarser wirings. Report uncharged, unrounded
  scores. Select by greatest pooled held-fold rounded payoff, first tie,
  refit on fit. Fold scores after feature selection are optimistic.
* Raw controls: exchange always (`H+4C`), only when C(B)>0, best
  unrestricted two-input table. Use each listed evidence pair with
  one more input for a general R05 code (four responses to context,
  include never). Extract an exact comparator or a crossing. Separately
  fit a numerical order with the **same inputs** as the best general
  code. No equivalence claim for retraining.
* For an ordered program, learn `R[x,y] > T[context]`. Rank in 0..3
  nondecreasing on both evidence axes; threshold 0..3 arbitrary.
  Enumerate all 24,696 rank maps including unused ranks. Try one- and
  two-input context, inputs distinct from evidence. For each rank map
  the thresholds maximize independent column sums, prefer larger
  thresholds, then lexicographically first rank map. Two-input context
  is the primary **joint** program. Compare growing a frozen best
  single-context rank by adding a second threshold input with refitting
  both sides on those inputs. Give each original evidence axis its own
  direct bypass using that same context (no learned rank). Relearn all
  intermediate tables inside each fold. Only architectures cross folds.
* Ask Sol and Astra independently for one joint wiring each using the
  same grammar, neither sees the data. Fit with the identical optimizer.
  A provider error is recorded; a missing or invalid suggestion is not
  substituted. Compare placements by Jev, Gemini Decision 2, Astra and
  deterministic fold payoff on a deduplicated candidate menu with
  fit-fold and tune diagnostics, two orders moving every candidate and
  changing IDs. No decision-model vote in fitting or acceptance.
* Fixed principal comparisons on public check: joint vs unconditional,
  joint vs best raw pair, matched joint refit vs frozen extension,
  frozen extension vs each direct bypass, matched ordered vs general.
  Report all, including no-change, counts saved, suppressed and recovered
  cutoffs, intervals clustered on openings. Score and interval per
  sampled disagreement, not per root. Local windows, accepted synthetic
  labels and prior use of these histories limit interpretation.
  No choosing a player from tune/check diagnostics or routing votes.
