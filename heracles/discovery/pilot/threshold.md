# D40 · One call frame, two logical nodes

After [D39](parcel/result.json)
`82ee0729954bf84f73f90f7b8d3b0f2c3f567b6df1fe5b3956bc434afcf94e20`.
Before any new calls, builds or measurements. Use **B = D37 P**, no D39
code. The parent still has 5,120 installed bytes free. It paid for 14.60M
alpha-beta (AB) and 6.10M quiescence (Q) returns on the three host blocks.
At depth zero without check it enters the large AB frame, then Q at the
same ply. Can two different producers use the very same bits to select
a continuation AND tell it which start checks remain?

## Frozen implementations

* **C**, independent caller tests. At each recursive AB call with
  depth zero and no check, enter Q with a special mode. Run the original
  AB entrance first, including node, poll, proof, draw, material, mate
  clip and ply cap. A successful handoff charges and polls **again** at
  Q. Both checks of repetition see identical board and prior history;
  omit only the redundant Q repetition test in this path. Preserve Q's
  stalemate test, clipped original alpha, all TT semantics and proof at
  every exit. Keep recursive and razor Q distinct. Never bypass checked
  AB: it can extend. Direct AB checks at root use the ordinary entrance.
* **G**, same Q body but a 68000 assembly gateway instead of conditional
  callers. Change BOTH function signatures. Test a single long in the
  existing argument block, branch to one of two **jumps**, no extra
  frame or stack write. AB = `BAZPdiN`, Q = `BAZPM` (legend below).
  Big-endian zero depth and zero check are the unique gateway. That
  long becomes Q mode 0. A successful make already produces 1 or 2:
  send this unchanged from recursive Q; 1 for razor, 2 for checked
  continuation. Carry no extra indicator or return address. A C dispatch
  implements the identical interface on host. Full AB starts at depth
  ≥1 at root, after null ≥0, at child ≥0 (including the LMR clamp).
* **W**, same signature as G and same raw Q modes **without** the
  bypass. The ordinary entrance and second repetition test stay. Attribute
  the gateway by G vs W, assembly and interface vs C. G, W and C use
  separate externally visible C bodies on guest. C keeps original widths
  and AB parameter order. The host regression `qsearch` entry still takes
  a check Boolean. B timings and checks come from D37.
* The grammar below adds up to four layouts. Implement only distinct
  valid ones, one build each. No other code change or timing retry.

## Author experiment: counterexamples at the wire

Give Sol and Astra medium one stateless request each on F and F+, D28
schedule, one layout per slot. Both see the same operation, exact field
domains, C widths, target, examples of consumer code, call frequencies
and hard constraints. F+ adds concrete counterexamples to plausible
truncation, stack/marker and condition mistakes. No sample solution,
gate offset, or explanation of which arguments to overlay. The operator
has supplied the zero-test grammar and raw `make` results. Grade the
proposed **wire**, not a post-hoc repair. No routing calls: D39's
measured short rank tied the best model with that information.

* Strict JSON `ab`, `q`, `offset` (bytes from SP), `modes` (three
  integers: horizon, unchecked and checked). `B` pointer 4, `A Z`
  signed scores 2 each, `P D I N` ply, depth, check, allow-null,
  upper case 4 or lower 2, mode `M` 4. No padding. Each field exactly
  once, Q has B A Z P M, and no other parameter. Q mode must already be
  present with no move or translation including at recursive Q producers.
  Offset even and all four read bytes within AB's arguments. Preserve
  each corresponding full field for all values. The linkage inspects
  a long for zero **iff** D=I=0, for every allowed P, N, B, A and Z.
  Verify by named bytes and by independent packing across all depth/ply,
  check, null, extreme scores and dissimilar address witnesses. No points
  for duplicates **as novel**, but charge their exact implementation
  price. Invalid, error or over budget = B, no retry.
* First measure feasibility, distinct wires, and ordinary / late /
  second speed of each slot. Keep F+ only for ≥0.10 pp improvement in
  mean second saving over F, neither author worse and no feasibility
  loss. A compile or implementation problem isn't an author error.
  Does adding the writer arms to the **same** nine-timing selector beat
  the best short pick among B C W G? Keep the hybrid only on ≥0.10 pp
  second advantage without a late regression. Ties B C W G SF LF Splus
  Lplus. Report uniform regret among distinct eligible binaries. No
  prospective claims. Log all costs and any errors.

## Checks and stopping

* Preflight `short_roots.py`. Verify the logical AB and Q chronology
  against all three D39 stream hashes, including live contexts, writes,
  slow polls, audit footer, iterations and submissions. Count fused
  entries, AB-only early exits and stops at either charge. Use dedicated
  cases for hitting count 64 at either entrance, callback abort at 512,
  early draw, mate clip, maximum ply, insufficient material, ordinary
  and checked paths. Confirm at least one fused stop at each charge.
  Check the actual linked gateway, offsets, target addresses, relocations
  and recursive use. Compare booted tables, kernels, canary and interpreter
  update diagnostics as in D39. No changes to network, book, board,
  observation or thresholds. One documented mechanical correction round,
  stop on unexplained mismatch. No speed retry.
* Use D37 production resource floors and startup ceiling. Rank distinct
  eligible disks by sum of the same nine short timings. Seal **before**
  longer timings. Full handoff vs SprintAD and 299 JIT submissions per
  new eligible binary, even if the short rank loses. Dump all costs,
  signs and percentage savings vs B and J. Keep the single-long gateway
  as a primitive only if G beats W by ≥0.25 pp on both ordinary blocks
  with no late regression, and report G−C separately. Require the one
  short nominee to save ≥0.50% ordinary and second and ≥0.25% late vs
  **both** B and J for 299 interpreter submissions. Same gates there for
  exact acceptance. No substitute, games, teacher labels or policy change.
  Require a fresh-root application rebuild for any accepted package.
