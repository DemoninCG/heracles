# D24 · Buy back square information where it costs little reuse

D23 is closed: retain J's **assignment method**, park that partition.
Both shuffles missed the late window test (+3.11/+3.03 pp; limit 2).
Post-hoc, 3,155/3,766 late samples were phase bucket 3. J1/D1 changed
192/87 of those and J2 changed 186. W alone costs almost all of J's
visit error. Do not buy a larger fit or hand-pick squares from validation.

## New design space

Keep the 16 lane IDs from D23 J, its role ties and its rounding. Give
each of N/B/R/Q a set of **exceptions to its input tie**. For the actual
piece, rank `r` is measured from its own back rank, file distance `f`
from the nearer side, each starting at zero. Cell `4*r+f` has two squares.
An exception cell keeps its own class; remaining cells share one class.
Bishops retain the additional square-color distinction in every class.
Both colors use the same exception lists but separate learned rows.
Projection re-averages each class, including the remaining large one.
Pawns and kings keep the full square. No new input lane.

For a quiet N/B/R/Q, equality of endpoint classes implies equality in **both**
input views: reflection permutes color of square consistently for the whole
move and preserves `r,f` relative to piece color. Store the endpoint class
in the unused final word of G3's folded key at `s+8`, retaining the signed
list displacement in the ordinary key. Only a class-preserving edge gets a
copy and a link. A quiet move off an exceptional square can break **two**
uses of the old assumption (copy and publication). Dense execution is
always legal. Pricing is a host screen; no claim this table is free to read.

## Trace and pricing gate, before asking authors

* One replay of the exact D20b ordinary/late/transfer histories, 20,695,976
  host counts. Require exact completed iterations, submissions and D20b
  per-root traffic. Independently check moving pieces and endpoint IDs
  against squares on each real push. Check the class relation in all four
  view transforms for every allowed directed edge. Keep traffic hashes
  and per-root scoring, regenerate large event streams in scratch.
* Replay pushes including rejects, the actual fast copies and full demands
  in order. Clear the new slot on each push; null keeps the slot. Reset at
  root. Skip publication, hits, walks **and** the 150-clock reader toll on
  the C route at phase ≤6. No copy credit for standalone. Use D20's mean
  of three observed block prices for hits, 224 clocks per perspective copy,
  16 per push and 40 per walked edge. Additionally charge **48 clocks**
  per originally eligible quiet for the class test even when it fails.
  Log the parent both with and without this toll. Same D16 denominators.
  This is a common price hypothesis on the *old* tree; only an actual
  implementation can establish speed. Require ≥1% ordinary and transfer,
  no late loss. If even the toll-only control misses, stop before authors.
* Score the 128 single exceptions against the initial D23 J projection
  on its **first 8,192 training boards only**. Primary = RMS in cp of
  pre-shift errors, weighting each memo-eligible bucket 3–7 equally,
  secondary pooled all buckets. Report broken edges as a fraction of the
  original eligible pushes on ordinary. No D23 validation in construction.

## Intervention: show authors measured marginal trades

The D07 inventory stopped redundant work, but D10 and D14 showed that
plausible mechanisms and short results can miss critical costs. Can an
author exploit a *priced edit vocabulary*? Use D01 settings and two fresh
stateless calls per OpenAI author: **F** gets the design, costs, unmodified
projection and parent traffic, **F+** gets that identical text plus the
table of 128 single-edit primary gains and ordinary broken-edge prices.
Each returns two executable exception sets. Four calls, four plans per
arm, alternate order. Charge repeated and invalid proposals. Retain all
requests, including errors. One transport-only retry per error, same
request digest, no feedback. No repair of malformed proposals beyond
removing an outer Markdown code fence and normalizing list order.

**G**, four deterministic plans. Rank positive single RMS improvements
per ordinary broken edge (denominator at least one), ties by N/B/R/Q then
cell. Greedily admit in this order subject to summed single charges at
1%, 3%, 6%, 10% of ordinary eligible pushes. The sum can overcharge an
edge twice. Price every finished set by **actual joint replay**, not this
bound. Add a hybrid **M**: take each F+ set, add using G's order up to
the *next strictly larger* one of these four budgets, or leave it alone
if already at/above the largest. Charge its extra four evaluations.

Count a valid nonempty priced set with no worse pooled error as usable.
Compare best usable primary error per author, falling back to J if none
improves. Predict F+ improves over F. Keep the extra packet for **further
study** only on strict improvement for both authors with no loss of usable
slots in either pair. Compare G, uniform over slots, F, F+ and M including
duplicates; don't mistake repeat display or spending more probes for an
independent method win. This is constrained authorship on **one** exposed
development family, not evidence of invention beyond a supplied grammar.

Only a usable plan reducing primary RMS by ≥5% can justify a new small
matched fit. Choose lowest primary, then largest minimum of ordinary and
transfer savings, then first in G/F/F+/M order. No new labels, games or
release decks. One documented infrastructure correction at most; keep
any failed attempt. New fits, independent windows and any new decision
model test need another lock before outcomes are seen.
