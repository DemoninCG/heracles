# D18 · Is the child grader sensitive even to a large work advantage?

Before drawing histories or looking at answers. D13's summed gain changed
sign at the second Stockfish depth. Spend a small, isolated control budget
before using teachers to prioritize more changes. This is the broad
[proxy gate](../../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md#make-stockfish-compete-with-buying-games),
not an engine comparison or a fresh estimate of the historical game slope.

* [TWIC 1611](https://theweekinchess.com/zips/twic1611g.zip),
  `d2d3a36f10801fd5615a30a3a20c71fd3f67966527ccf88484aefa14e66f27c9`.
  Shuffle games with seed 321232. As for D13 require ≥26 plies, exclude
  symmetry keys for 8 and 10 plies and the sampled position from all
  previous public panels as in D17, plus D17's own starts at 8 and 10.
  Uniform eligible ply 12 through penultimate, no claim/terminal, ≥2 legal
  moves. Require a distinct six-ply cluster within this cohort. First 256.
  Split in contiguous halves of 128, odd indices warm (10,240 counts two
  plies earlier). No model, outcome or game-strength filter.
* Unchanged `Bsafe` with original flags. Replay both 81,920 and 128,000
  count stops for every row with each prior warm search reconstructed.
  Include early finishes. Require identical warm results and completed
  iteration prefixes, legal submissions. Retain all rows. Charge both
  searches and warm work; cap 57 million counts excluding builds.
* Grade the actual submissions (including salvage) by D13's child protocol.
  Fresh histories, same cleared 8 MiB single-thread SF d15 for **both**
  children of every disagreement, legal claims first, WDL required on
  nonmates, reject missing or bound labels. Do not infer tablebase truth.
  Up to 512 primary labels; audit all if ≤100 changed rows, otherwise
  top 50 |d15| then 50 randomly drawn remaining (seed 321232), SF d19
  and Demolito d14, ≤400 more labels. Separate versioned ledger. Test
  exact self zeros, sign reversal, signed mean including unchanged roots,
  six-ply cluster bootstrap, ≥10 pp harms/repairs, drop-largest sensitivity.
* Predict positive d15 mean for high in both halves. Require **both**
  positive and the full 95% lower bound above zero; if the full audit
  is possible, also require positive direction for each secondary judge.
  On failure leave teachers diagnostic only. Even a pass buys just an
  independent close-variant selection test against an equal-cost game
  selector. Don't reuse this control to tune the metric.
