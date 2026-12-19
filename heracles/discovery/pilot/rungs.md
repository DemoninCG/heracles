# D34 · Buy another scout before committing to full depth?

After [D33](scouts/result.json), before any forks. The skip policy is
closed. Do **all** stock reduced scouts. On design, 22,548 of 29,091
retries failed low (14 more were interrupted). Can another *real* search
reject expensive false alarms cheaply? Unlike a [depth adjustment](../../../docs/TRIED_IDEAS.md#L173-L177),
never accept a new cutoff at a reduced depth. A second failure can end
the challenge; a second success must still pay for the usual retry.

## Intervention and matched controls

* Same D33 blocks. Their original prices are exposed; neither includes
  the new search. This is a new decision point and counterfactual task,
  not a prospective test of workflow transfer. At **every** D33 eligible
  scout with R≥2 that finishes above alpha, fork immediately before the
  full-depth retry; include the interrupted retries. Work in a temporary
  host copy of SprintAD. Let `f=depth−1`, `s=f−R`. Buy an intermediate
  zero-window search at **s+1** (A) or **f−1** (B). Share identical
  forks when R=2. Same player, history, window and allow-null.
* In the fork, immediately follow the intermediate answer by a full
  scout at f **with all writes carried forward**, even on a fail-low, to
  price any decision to continue. If the intermediate is ≤ alpha−t,
  the modeled policy keeps its score and proof and stops here. Otherwise
  use the warmed full retry. No additional rung recursively inside either
  search. t = 0, 8, 32. No new TT rule or history credit. Discard all
  experimental state before the original continuation. The original
  full retry from the identical post-scout state is the control.
* Keep the original absolute count and 64-count poll alignment. Use the
  original 76,800 deadline on each fork, at most 8,192 additional counts
  combined per path (round cap down to poll). No soft stop inside a child.
  Check the original trace through submission, the entire set of selected
  moves, the control retry's start, score, end, stop, first child depth
  and move against D33. Require an independent full retry on a restored
  snapshot before the original on every 97th event starting with the
  first per decision. Stop on mismatches. ≤50M counts per block including
  warms, observation and every extra search. At most one logged mechanical
  correction. No games, guest trials, labels or new model calls for this
  local solve.

## Decision prices and methodological change

* One rung and threshold plus up to two signed conditions: parent depth
  ≥5 (D), R≥3 (R), s=1 (S), move history ≤0 (H), parent not improving
  (N), first scout advantage >16 (V), first scout cost ≤4 (C), at least
  three prior quiets (Q). Either polarity; canonical order DRSHNVCQ,
  uppercase true. Include always and pass. Tie by fewer conditions,
  pass then A then B, smaller t then ASCII. Keep all events, but exclude
  nested actions in an already selected **full retry**, at either price.
  Cost of first scout is sunk. Unchanged work elsewhere stays in the
  denominator. An action's interval is `(mid, end]` from D33, not
  `(start, end]`; a nested action inside the first scout is still charged.
* Completed stock and fork: delta in counts = stock full work minus
  purchased work, cap positive savings at 512 per event, retain all
  losses. Subtract `128 << (depth−3)` per change of cutoff direction
  either way, or 8 per changed running best score after two fail-lows.
  Fork stop on completed stock: charge that same direction penalty and
  any extra work, give no credit. Incomplete stock: zero credit or penalty;
  report separately. **Risk** = direction changes plus such fork stops
  divided by actions on completed stock. Empty pass nets zero, risk zero.
  Price an unprimed approximation too: when buying full depth assume
  the original continuation is unchanged (still charge the extra rung).
  This optimistic scheduling model ignores deadlines after a completed
  rung; count how often the actual decision changes and reprice it.
* **Constraint first**: D33 maximized a score, then rejected the winner
  on a separate risk test. Compare this parent to the identical ranking
  *after* enforcing risk ≤2% on design. Seal unrestricted and constrained
  choices at both prices before collecting transfer forks. Primary =
  constrained, actual continuation. Compare on transfer, actual price.
  Value for choosing the method = net percent if within risk limit,
  otherwise zero (pass). Keep constraint first / paying for continuations
  in future selection only on ≥0.1 pp improvement over unrestricted
  actual / constrained unprimed respectively. Also show the constants
  and ex-post optimum. No alternative advances.
* Proceed to a separately locked dynamic study only if primary nets
  ≥0.5% of decision counts and saves ≥1% uncapped, with risk ≤2%,
  ≥500 completed-stock actions and positive net warm, cold and at plies
  40–120, on **both** blocks. Report the rest too. Otherwise park. These
  are isolated branches from the real search; the next sibling, TT
  contents, time per count and root submission could all change in play.
