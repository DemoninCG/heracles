# D54 · What did the table pass to the next turn?

[D53](inherit/result.json)
`94efc83c1010a0dd50f26ba4fe396695b70437c45806771f80820a7ad7b425d2`
selected T on 64 exposed first disagreements. It got 47.0% of the
move-identity contrast. A single earlier turn recovered only 6/64
pairs. Before running a new observer, split T and test whether we can
keep **all** of the relevant earlier work in a much smaller fixture.
Host diagnostics only. No game results as inputs, no games, scores
from teachers, model calls, altered time management or disk.

## Intervention

* Replay both complete D53 histories, recording R and Y at the boundary
  before the target. Keep the four original combinations of H and S.
  For each, run all four choices of **M** = suggested move (including
  presence for internal iterative reduction) and **B** = bound record
  (including static-estimate use), each selected independently from R
  or Y. Ponder hint uses M. This is 16 targets per leg. Start two real
  tables from the two snapshots. Both follow **every** subsequent store
  request from this search using the original code: either may keep its
  own old move, protect its own bound or evict a different victim. Even
  if the hint came from elsewhere, leave the score, depth, flag and
  proof together. Require the usual full key, admission, legality and
  window checks. A hint must not create a bound or vice versa.
* Old cells (M=B) must match **all** D53 iterations and submissions;
  also compare every warm search, table difference count and age, and
  identical inputs. Independently check move legality, board restoration
  and depth/count limits on new cells. Keep all lines and count the
  distinct M and raw record responses across the two tables. Preserve
  partial evidence and stop on unexplained mismatch. Safety limit as
  D53 per depth search; ≤420 million host counts total including replay.
* Attribute the original T share by averaging over both M,B orders
  **inside** each of D53's six orders of T,H,S. Use R=0, Y=1, other=½.
  Independently check subset weights, equality to D53 for every leg,
  and all one-switch move changes. First and second 16 openings as
  before; bootstrap 10,000 whole openings (`default_rng(321254)`, both
  colors together) for pooled shares and M−B. Fund a question about
  just one reader only if it gets ≥60% of T on each half, the pooled
  difference interval excludes zero in its favor and it changes more
  moves on each half. Otherwise keep both in further experiments.
  Changes of identity say nothing about improvement.

## Discovery intervention: carry observations, not an entire table

* Compare saving every bucket addressed by a probe in the 16 cells to
  running an extra **initially empty** table on the very same writes.
  Compare each original table's raw probe response to the empty-start
  response: absence or full twelve bytes. Include the post-search hint.
  For each starting table union the differing indices across all cells;
  save just those **initial** buckets, both ways in order, plus age and
  D53's complete persistent H arrays (uncompressed). No changed score
  acceptance, replaying a move log in place of search, or warm-up by a
  shortened prefix. Use the full played prefix for the board.
* Rationale: with a fixed stream of stores, one bucket's state depends
  only on its initial bytes and writes to that index. Each omitted
  bucket starting empty answers like its full counterpart on every
  recorded probe, hence by induction gives the same next store and
  search. **Old hits alone** need not suffice: a write can keep an old
  move, and two current entries can exchange physical order, changing a
  later eviction tie. Report buckets missed by recording only hits on
  prior-age entries. The selected set is minimal among whole-original-
  bucket versus empty choices for these raw replies with those writes,
  not for the root move alone. No license to substitute on a new tree.
* Seal both packs per leg and raw observations before replay. Use a
  fresh process, no earlier searches, zero unlisted buckets, compare
  chronological fingerprints of both raw probe streams and store
  requests, final hints, iterations, submissions and counts for every
  cell. Also run the original single-table engine on the two actual
  endpoints from the sparse inputs. Require all checks. Count bytes
  before compression (one 16-bit index per bucket, same header and H
  in both plans) versus dense and all-probed; include packing cost
  separately. Retain for **exact regression only** if ≤⅛ of dense
  and ≤¼ of all-probed bytes on both halves, and the 128 actual
  submissions cost ≤20% of full chronological counts to replay. Report
  production and one-repeat costs, including the warm pass. Unseen
  variants and play still require their own complete histories.
