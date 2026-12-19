# D55 · What can a two-way table never contain?

After [D54](relay/result.json)
`635b90f5581f2caad589d5d4a83c2d94df91e69cfea3613ba8b31d322968e2b8`.
Both readers matter. Optimize their common producer **exactly**. No
policy, acceptance, key, proof or resident layout change. D49 Y's linked
store uses 574 bytes, saves five registers and clamps an int depth. Its
call sites comprise four linked Q and two AB calls. D39 counted 4,197,112
stores in 20,695,976 counts. No new calls or measurements yet.

## Operator derivation before asking

* Domain: clear zeros both ways, a write fills the first vacant way
  after matching, never deletes or changes order; age wrap does not
  clear or invalidate. Occupied ways therefore form a prefix with
  distinct keys. Vacancies contain 12 zero bytes. The whole age/flags
  byte tests occupancy in one go, even at age zero. Never use a reserved
  key. On **write**, drop validity from *both* key comparisons: a
  spurious hit requires a zero key, at the first empty way, and cannot
  hide a live hit. Carrying a zero old move there does nothing and a
  zero old depth cannot be protected. This does not license a false
  **read**. Always reproduce the raw pointer result including absence.
* Production stores come from Q at depth 0 or AB at depths 1..64:
  root ≤63 plus one check extension; each real child loses ≥1 before
  it can add one, null never increases depth. Ply 0..62. A non-exact
  store tests depth+2 without byte overflow. Move zero is possible
  (Q exact after stand pat). Don't discard an inherited move, even
  from an earlier generation. Preserve mate conversion, fallback,
  synthetic pass, reset and dirty context priorities.
* Consider a write as a transfer of three big-endian longs. Start from
  the caller's consecutive move and score words. Keep them together
  even across mate adjustment by using word arithmetic on the low half.
  Only a zero incoming move on a hit needs the old high word. Current
  callers already supply these words in order. A same-key protected
  write must update the move alone. No slot cached across recursion.

## Author rehearsal

D48's backward question on both arms. Add a **forward induction**
question on + only: reason from the states the producer can generate.
Same complete transition inventory and open implementation space.
One tool-free Sol and one Astra medium per arm, D48 order/concurrency,
no retries. Log errors, no comparison if incomplete. No running author
code. Before traffic, extract with line references and mark two facts
independently: (1) an explicit whole-byte vacancy test instead of
masking the flag, justified even through wrap; (2) explicit omission
of validity on **write hits** including why a zero key works on an
empty way, move inheritance and depth protection. An equivalent proof
that eliminates the test qualifies. A mere fast path for nonzero keys
doesn't. Require neither author worse and ≥2 more marks to keep adding
this question. Record other mechanisms separately. Exposed rehearsal.

## Verification and funding

* Enumerate abstract reachable bucket shapes by closure from empty,
  with zero and two other keys. Compare slot + action + inherited move
  under both rules; independently cover every age pair including wrap,
  every old/new depth and incoming flag, and all signed score words at
  ply endpoints. Include an unreachable hole counterexample. Require
  separation of protected move-only writes and full stores.
* Run an independent writer beside unchanged Y, comparing both raw
  ways on **every** request. Use the ordinary, late and second D48
  fixtures (check submissions and D39 store totals) and D54's sparse
  single-table regressions (all 128 endpoint lines and hints) because
  there is no change to the searched tree. Preserve chronological
  digests and counts by case. For use as a regression source quantify
  one limitation: compare how frequently both ways are occupied at
  write on sparse vs dense *on these same decisions*. Repeat the D53
  chronological controls only, both full histories per leg, with the
  same observer. Require identical requests and replies on all target
  probes, not equal unobserved buckets. Count changed physical write
  destinations and replies to the inherited-move question. If on
  either half the share of writes facing two live ways changes by
  >5 pp or the physical destination changes on >5%, require dense
  histories for write mixes. No D54 substitution for a new tree.
* Budget ≤136 million host counts, no guest, game or labels. Preserve
  failures. Fund an assembly writer if all checks pass and there are
  ≥0.15 stores/count on **each** timing block. Fund a separately
  measured occupancy shortcut if ≥20% of stores on each block find
  an empty first way or a matching key. No timing claims; a new lock
  must cover linked tests, production gates and any caller co-edit.
