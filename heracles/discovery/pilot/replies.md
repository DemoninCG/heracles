# D27 · One real sibling can tell the next quiet what to defend

After [D26](cash/result.json), before new forks or calls. **Park** stopping
at the three-quarter poll. All five changed submissions followed zero
stability increments, four on warm searches; these are post-hoc, not a
new filter. Rather than tune on five turns, move to the interior, where
real alternatives compete for effort many times per turn.

## What the engine already knows

The old threat + seventh-rank bundle won together. It did **not** establish
the value of either part. As the [prior audit](../../../research_notes/Heracles%20final%20architecture%20push/Interior%20search.md#L44-L59)
notes, at depths 3–6, `nd=0`, the null child slot is cleared, q does not
publish and the sole ordinary AB writer cannot fire. Deeper witnesses
arrive too deep for the d≤4 pruning gates even after IIR. Keep that
channel unchanged. A move-only TT overwrite does not identify a witness.
Even a [null search](https://www.chessprogramming.org/Null_Move_Pruning)
that fails low would not establish the full size of a threat.

**New contract.** Put the *actual* move that cut off the last completed
child in a separate transient slot. No publication on stand pat, TT-only
hit, pruning return or interruption. Include the fast TT capture if
actually searched, ordinary q and AB. At an AB parent remember the most
recent failed real sibling with an explicit ordinary capture reply, if
its target after undo still holds our N/B/R/Q. Keep the whole reply:
it identifies both a potential victim and a potential attacker. No null
or score transfer. The reply need not even be legal on the restored
board. This is ordering/pruning advice, never a bound.

At the first ordinary **generated-list** quiet that actually closes the
tail by LMP or futility, non-PV, unchecked, non-mate window, depth 1 or
2 after IIR, ply ≤59, with the above witness, try to buy one extra
quiet. No list regeneration and no extending a killer or countermove.
Only the suffix including the actual rejected move; exclude TT, killers,
countermove, specials and **all** tactical flags including underpromotions.
Five lanes:

* F: the discarded move itself (control).
* E: escape from the captured square (prior proposal).
* D: cover the victim with another piece.
* X: counterattack the capturer at its origin.
* K: threaten the enemy king (coordinate-free control w.r.t. the reply).

D/X/K use the moving piece's attack **shape** from its destination to
the indicated square (`DELTA_ATK`, ignoring blockers). Highest current
ordinary history within a lane, tie to physical suffix order. No new
history meaning. Take the first **nonempty** lane of a list of one or
two distinct lanes, then SEE≥0 and normal legal make; failed tests spend
the opportunity. Keep normal check extension, no reductions at d1/2.
No second try. A single scan can keep both bests. Default is no action.

## Isolated forks

* Development: first 128 rows in each [D26 block](cash/panel.json)
  including the shared warm-ups, cap at the D26 **early** submission
  using the same synthetic clock; compare every iteration and actual
  submission to those independent compiled controls. These are exposed
  histories; the interior candidates and labels are new. First block
  design, second transfer, no cherry-picking divergent roots. No new PGN,
  teachers, game decks or guest work. Two separate runs, one per block.
* Observe every such discard. On the exact live state before rejection
  test each distinct offered move independently. Zero-window full-depth
  child at d−1, correct stack and history. Cap each child at 8,192 counts.
  Restore board, accumulator chain, history/search context, TT, proof and
  eval state; require parity with archived stock. Check sibling, reply,
  suffix choices, attack shapes, legality and resulting check against
  independent reconstruction. Keep actual path (including passes), event
  costs, final parent direction *including deferred captures*, all cases.
* If a move would cut, additionally test at d+1 and d+2 relative to the
  original parent, same window and history. Disable TT reads/writes on
  these two forks; at the first opponent node disable whole-node pruning,
  IIR, move-loop pruning and LMR. Each capped separately at 8,192. No
  intervention in stock. No label credit if the real parent eventually
  cut anyway or was interrupted. Always charge the immediate fork. Missing
  deeper confirmations count against a change, not as a success.
* ≤100 million **total** reported counts per block including warm-ups,
  observation, all trial children and checks; stop on crossing (check
  after each root). At most one logged instrumentation correction, no
  response to a bad performance result. Replay checks on stored events
  cost no searches. Deeper local persistence is a proxy for a missed
  opportunity, not chess truth, additive time saved, or playing strength.

## Discovery change: test the direction a ply later

D26's extra table exposed redundancy but could not detect overfit. Ask
instead whether to **buy an extra verification ply** before choosing the
mechanism. Compare the same 25 ordered lists plus pass. Score for a
block = `(confirmed − contradicted − trial_counts/100) × 100000 / N`,
N = all decision counts, no warm-ups. Trial counts = nominal child only.
Immediate pricing credits all new completed cuts. Enhanced pricing
credits one for persistence at +1 and charges one for reversal or cap.
The transfer target uses **+2 alone**, not the sum of correlated probes.
Order by descending integer net, fewer lanes, then lexicographic string.
Price action count, candidates surviving SEE/legality, checks, nominal
cost, deeper reversals, roots contributing, warm/cold and sampling
concentration. No claim this models the cost of every write or suffix scan.

Seal both exhaustive nominations plus the best of F/K lists and pass by
+1 pricing before transfer. Primary = enhanced exhaustive. Keep buying
the extra ply for routing only if it improves transfer score strictly,
without more transfer reversals. If immediate and enhanced agree on
the entire first choice, there is no incremental choice to explain:
skip model calls. Otherwise, test the same added information on the five
singles plus pass, anonymous ID permutations as D25, Jev/Gemini Decision
2/Astra, 12 calls, no retries, error returns pass. Compare mean regret
against best single or pass and a uniform pick. Retain added information
for model menus only if model mean regret falls and no model worsens.

Advance only the sealed primary to a separate whole-search study if
it uses reply coordinates (E, D or X), beats the restricted nominee by
≥1 net unit/100k, nets ≥2/100k and uses ≤1.5% extra nominal counts
**both** on design (+1) and transfer (+2), with ≥20 distinct positive
roots per block. Otherwise park this one-quiet rescue. No runner-up.
