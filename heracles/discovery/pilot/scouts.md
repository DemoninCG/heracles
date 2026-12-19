# D33 · What did the reduced scout actually buy?

After [D32](joint/result.json), before collecting any of these events.
D29 is closed. The 3.2 depth gap remains. The old [interior audit](../../../research_notes/Heracles%20final%20architecture%20push/Interior%20search.md#L42)
found 19,991 reduced quiet scouts that beat alpha, but only 5,798 that
still did after a full-depth retry. D27 charged an extra ply to price a
*new* search. This time price a possible **omission** using the deeper
answer that search already paid for. A false alarm might be especially
expensive. Conversely a score which fails low can change the best move
and the bound, or prime a useful entry. No TT admission changes.

## Player hypothesis, not an exact rewrite

* SprintAD, generated quiet stage after the positive/special partition
  has been constructed. Consider an actual legal, nonchecking normal
  (`MF_QUIET`) move outside the special prefix, non-PV, ply >0, not in
  check, no mate warning, both window endpoints and previous best outside
  mate range. Depth 3–7 after IIR, positive LMR reduction, third legal
  move or later, full parent static available. No tactical flag, including
  underpromotions, no special quiet, hash/killer/counter or deferred bad
  capture. Exclude child repetitions, 100-ply draws and insufficient
  material. Do not use the return from an unsearched child.
* Action, if ever built: after make and reduction choice, undo and decline
  the scout. Keep the legal ordinal and spend one quiet slot for LMP,
  but do **not** teach a history penalty for an unsearched move. Skips
  do not furnish a score, a TT proof or a new sibling observation. Keep
  all other moves, re-search, proof, terminal and clock rules. A changed
  tree needs its own dynamic test including the costs of every guard.
* A–J are current-node facts: depth ≤4, scout depth =1, reduction ≥3,
  legal ordinal ≥6, ≥3 prior quiet slots, partition history ≤0, history
  <0, not improving, static ≤ alpha−64, nonpawn. K–N are sibling evidence:
  current best ≤ alpha−32; last eligible sibling's **first** scout
  ≤ alpha−32; that first scout cost ≤2 counts; any prior eligible sibling
  needed a full-depth retry. L/M/N false at first opportunity; reset
  for each invocation, not keyed to the board. Only completed searches
  supply evidence. Evaluate the facts *before* the proposed action.

## Two prices on exactly the same opportunities

* Last 128 histories of each [D26 block](cash/panel.json), design then
  transfer, distinct six-ply clusters. D27 used the first halves. These
  are exposed positions; observations and policy task are new. Full
  prefixes, 10,240 warm-ups on odd rows, D26 early stops at 76,800 counts
  or earlier soft stop. Require every iteration and submission from the
  independently compiled D26 controls. No interventions. ≤21M counts for
  the two blocks including warms, no new games, labels or guest runs.
  Log each eligible move, original state, reduced result and final
  response. Check PVS retry conditions, LMR calculation, preceding
  sibling fields, nesting and input flags. Check a systematic sample
  against legal history reconstruction. One logged infrastructure fix
  at most. Do not change a gate or policy in response to outcomes.
* Price an action once at entry. Exclude **all** descendants through
  the end of the full retry from other actions, even at the early price.
  The cheap price uses the reduced search's counts and result alone.
  The verified price includes the full retry and takes the final result.
  For a completed fail-low, credit min(64, counts) and subtract 8 if
  it improved the running best. For a cutoff give no credit and charge
  `128 << (depth−3)` counts; incomplete response at the respective price
  gets no credit or charge. Report uncapped work as well. These are
  explicit engineering exchange rates, **not** probabilities, additive
  time saved, or chess truth. No credit for pruning an interruption.
* H enumerates all conjunctions of 0–3 signed A–J tests. G adds one
  signed K/L/M/N to 0–2 such tests. G includes H. Both allow pass.
  Uppercase = true, lowercase = false, ordered by letter independent of
  sign. Rank by larger total net, then fewer tests, then ASCII order
  (empty string = pass, `*` = always). Seal H and G at both prices,
  before any transfer observations. Primary: G at verified price. Report
  transfer at **verified** price. Keep following retries when selecting
  only if G verified beats G cheap by ≥0.25 pp net on transfer without
  more cutoff losses per action (pass rate zero). Keep sibling evidence
  only if G verified beats H verified by ≥0.25 pp with the same risk test.
* Router comparison: take the best **active** rule by cheap price in
  each of H, K, L, M, N plus pass. Same rules and facts in both menus,
  with or without the verified columns. Only buy calls if those menus'
  deterministic top choices differ. D27 order permutations and models,
  Jev / Gemini Decision 2 / Astra, one each, no retries, errors = pass.
  Predict that showing the actual retry prices lowers mean transfer regret
  over these six options. Keep for menus only on strict mean reduction
  and no model worse. Report uniform too. Orders are not replications.
* A separate repeated-use study requires the primary on **both** blocks
  at verified prices to cover ≥3% in uncapped completed fail-low counts,
  net ≥1.5% of all decision counts, lose ≤1 cutoff per 500 actions, and
  net positive in warm, cold and ply 40–120 strata and on ≥64 roots.
  Report outside 40–120 too. Otherwise park this skip family. No
  substitution. Passing can authorize a new development lock only.
