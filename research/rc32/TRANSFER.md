# Which search results should teach the next position?

**Astra · 30 December 2026, 11:37 NZDT · frozen before collection.** [Previous result](LEDGER.md#held-out-result-the-rule-almost-always-cuts) · [round table](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L490-L498). One low-priority CPU worker, no GPU. No new games, guest builds or speed work. Use only already exposed `RC32E_PR976_65k` searches at their original 64,000 counts. Keep all `search37` openings, `second` and `confirm` out.

**Hypothesis.** The information that survives in a correction cell depends on the circumstances of the write. In particular a response to a capture may have little value for another board with the same pawn structure. Learn how much of each new observation to add. Keep the existing rate of forgetting, so even an uninformative observation can age stale evidence.

## One small change

Keep the six original reads. Give the writer six multipliers in eighths, indexed by pawn, minor, own non-pawns, opponent non-pawns, two-ply and four-ply sequence. Each of 16 contexts uses four bits:

| Bit | Writer condition |
|---|---|
| 0 | Existing correction and new residual have the same nonzero sign |
| 1 | The previous move was tactical (capture or promotion) |
| 2 | Absolute residual ≥64 cp |
| 3 | Remaining depth ≥3 |

The same multipliers apply to evidence of either sign. No bound direction or sign as a feature. For the original bonus `b` and integer multiplier `m` between 0 and 16, update `h` to `clamp(h + trunc(b*m/8) − floor(h*abs(b)/1024), −1024, 1024)`. The all-eight model is exactly the original. Model storage is 96 bytes. Fit and diagnostic storage live on the research host.

## Learn from later reads

Use IDs 0–7 for development, including the old pilot. At each observed write, multiply the cell's 16 recorded contributions by `1−abs(b)/1024`, then add `b` to this context's contribution. At each sampled read, multiply each cell's contributions by the original read weight divided by 256. This approximates the change in a later score per change of multiplier, with subsequent bonuses fixed. Keep the original integer score as the intercept of the prediction. Check an independent integer copy against the real cells.

Sample one in 1,024 eligible Q stand-pat and depth 1–2 reverse-futility decisions. As before, exclude bypasses, live TT overrides, mate scores and thresholds outside the possible correction span. Preserve the earlier ancestor, but recompute the dynamic threshold for a change of improving status or TT activation. Use the [cold 3.6 judge](judge.c) at depths 4 and 5, cap 32,768. Fit to their mean minus the recorded corrected score, requiring both to complete. Minimize Huber loss (96 cp) with unpenalized offsets per reader type/depth, six constant adjustments and 96 context adjustments. Use 20 iteratively reweighted solves, diagonal penalties 20,000 for constants and 90,000 for contexts. Discard offsets at deployment. Round multipliers to the nearest eighth, ties to even, clip to [0,2]. Fit the six-constant control separately. If the context and constant tables coincide, stop.

## Test with the same number of cuts

Use the first 16 distinct six-ply families from IDs 32–255 absent from IDs 0–31 (one ID per family). Both colors, reset each game. Keep all original moves, windows, search returns and ordering. Recompute each alternative's prior evaluation **on entry** and its residual, eligibility, context and integer write **on exit**. An excluded or interrupted node cannot teach. The all-eight shadow must reproduce the original. Compare original, six fitted constants, fitted contexts and the same 16 rows randomly permuted once (seed 3719). Require all seven archived reply fields to match throughout.

Sample one in 128 eligible decisions independently of the policy. Within each game and reader group (Q, depth 1, depth 2), retain exactly the original number of cuts. Rank by corrected score minus the reader's effective threshold, ties in execution order. The original selection must be reproduced exactly. Judge the union of disagreements once using the same cold teacher. Each completed pair of depths votes on reaching beta (0, ½ or 1); an incomplete pair gets ½. A proposed cut incurs loss `1−vote`. Also report unresolved cases, Q and main separately. Decisions where everyone agrees cancel.

**Stop rule.** Require fewer false cutoffs than all three controls with every paired 95% lower limit above zero (4,000 bootstrap draws over whole families, seed 3720), and no increase versus the original in either Q or combined main. Otherwise park this rule. A pass earns an equal-count live proposal only. FEN-only labels omit repetitions, and a tactical reply can reach beta without validating a stand-pat cutoff. Matching volume offline cannot predict a new tree or an Elo gain.
