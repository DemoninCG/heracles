# D31 · Can the branch program choose its operands?

After the D28 acceptance, while D29 and D30 run. Return to the
[matching exercise](../../../reports/Superoptimizing%20Heracles%20for%20tournament%20play.md#L150).
D06 showed that moving an unconditional branch can erase an apparent
representation win. D28's four authors converged on the same relation.
Test a deterministic generator before spending more author calls here.

**Question.** Does searching for *a second use for the flags* help after
giving the rival the same instruction scheduling and matching machinery?
A negative word looks large unsigned. A comparison to the upper clamp
can do two jobs: branch on unsigned above to separate the whole interior,
then use the very same flags for signed greater on the exceptional path
to distinguish too large from below zero. At the top, a **long** comparison
to `0x01fcffff` can do the same for the packed high lane: 508:ffff is
inside, 511:xxxx (borrowed 128) is outside. High zero with negative low
is negative as a long; omitting `T[0]` is exact. The cost may shift the
optimum toward pairing neurons that are positive *together*. No training,
change to AD arithmetic, memory budget, search, clock or promotion here.

## What is fitted

* Use the first 128 D26 design histories, full prefix, cold on even
  indices, warm 10,240 counts two plies before the target on odd, then
  65,536 counts. New activations on old histories. Compare against a
  separate stock host. Count warm-ups too. For each evaluation actually
  reached, count both synchronized views on the same ordered pair in
  four bins `<0, 0, 1..127, >127`. Keep a separate direct path census.
  Neither clipped features nor board frequencies substitute for visits.
* Seal nominations before collecting joint counts on the 56 ordinary,
  96 late and 96 second **exposed** checks. These are different searches,
  not independent tests of discovery. Require every host trace, D20b
  eval incidence by root, ordinary reference reads/zeros/saturations,
  exact joint marginals and reversal symmetry. Include the D20 standalone
  evaluation. Budget 39M host counts including the control and all checks.
* Price the D28-Q rotated loop exactly as D03. Controls: seeded random
  order (321231), optimal orientation on the existing pairs, most active
  half low with least active first high, greedy cheapest remaining edge,
  and minimum-weight perfect matching on the same macro. Use total visits
  and sum both perspectives. Also score best shared new schedule with
  matching, and personalized schedules on original pairs.
* G: test packed sign, then TST for low sign and CMP for upper limits.
  Duplicate high tails, absorb the negative-low borrow by displacement
  **+3**; on saturation use fixed offsets 508 or 510. G+ is G plus the
  option of a dual-use comparison in each of three places (packed high,
  low when high absent, low when high present). Keep both normal and
  exceptional paths. A direct endpoint load is safe for either borrow.
  Enumerate fall-throughs of each graph; each conditional has one physical
  successor, no duplicated blocks beyond these templates. A direct join
  can fall through or jump. Require short legal branches and ≤120 bytes
  per pair including advance. Merge identical 16-bin cost vectors, prune
  dominated vectors. Charge nominal 68000 clocks, including taken/not
  taken, fixed loads, joins, and setup. No extra fetch tax.
* Choose either orientation and a program separately for each edge, then
  solve the 48-vertex matching, not 24 independent minima. One 24-pair
  body runs twice (swap A0/A2, DBRA), saving 100 fixed clocks per evaluation
  vs two six-pass loops; charge 12 for loading D1 once if needed. Also solve
  without D1. Use deterministic ties. Require a second independent minimum
  cost solve on the personalized winners. Their layout would have to
  permute features, biases, readout weights and AD bends for both roles
  at every phase, hence also the boot-derived differences.

**Gate.** Keep the extra flag operation for study if G+ improves over G
by ≥0.10 percentage points of Q time on ordinary and second with no
late loss; otherwise keep G. Proceed to a separately locked engineering
test of the chosen program only if its estimated saving vs Q is ≥0.5%
on ordinary and second and ≥0.1% late. Report how much matching alone,
unrolling, specialization and flags contributed, with matched controls.
Do not change a pairing, model or gate after seeing validation. These
are predictions, not guest savings.
