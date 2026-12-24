# P5 · Sharing code across callers with different branch probabilities

**Keep a price only while it can change the best continuation.** On
the largest [D31](../../discovery/lane_solve.py) case this reduced
the exact search from 1.381 CPU seconds to 24.94 ms. It didn't
justify introducing calls in the player.

[Protocol](plan.md) · [lab log](ledger.md) · [measurements](evidence/hashes.json)
· [dispatch charges](evidence/charge.json)

## A library installation problem

One caller per matched pair, fixed incoming and outgoing registers.
Each installation pays the body size once, including its RTS. Each
caller uses its fastest installed layout. Recovered both views of each
pair from the hash-checked P1 full visit histograms, with sign, zero,
in-range and clipped bins on both lanes. Replayed the original cost
and matched all three search traces to P2a. This is a compiler
benchmark; those full counts cannot be used to select a player.

For each ABI separately, [regenerate](library.py) the entire D31
branch-layout grammar, excluding the unrelated rotation. Keep an
explicit witness for every removal by size and **all-site** dominance.
`base` admits 2,028 layouts. `long` grants an additional register for
an upper compare, admitting all 3,348. The resulting prices include
the pair load, step and return. Caller-side branch cost and distance
are held fixed across installations.

| Callers, ABI | Bodies left | Orders | Prices | Peak keys, naive → suffix | CPU ms, naive → suffix |
|:--|--:|--:|--:|--:|--:|
| [32 base](evidence/W64_s2-unroll-base-result.json) | 14 | 21 | 7 | 362 → 22 | 25.34 → 4.05 |
| [32 long](evidence/W64_s2-unroll-long-result.json) | 24 | 21 | 10 | 496 → 27 | 102.97 → 6.97 |
| [56 base](evidence/W112_s2-loop-base-result.json) | 20 | 23 | 10 | 2,609 → 67 | 321.76 → 15.60 |
| [56 long](evidence/W112_s2-loop-long-result.json) | 32 | 36 | 13 | 3,184 → 67 | 1,381.37 → 24.94 |

## Two exact reductions

* [Suffix sweep](solve.py). Process each body once in increasing
  aggregate clocks. Identically ordered callers can be summed: every
  subset has a common best body for them. Branch on install or skip,
  offering termination **on every install**. All remaining paths
  install at least one future body. For each caller, if the current
  bid is at least as good as the cheapest remaining bid, charge it
  now and mark the site settled. If it's no better than the worst,
  forget it. Only at identical residuals prune by paid clocks and
  bytes. Ordering by rank sum instead increased the largest peak to
  228 and CPU time to 46.21 ms.
* [Canonical step costs](steps.py). For a nonempty selected set, each
  caller pays its cheapest possible price plus one increment for each
  price level it missed. Each increment has a mask of bodies that
  avoid it. Sum equal masks across callers. Installing clears all
  terms containing that body; skipping deletes its bit and pays any
  empty-mask terms. A full mask is free **only after testing
  termination**. These keys describe the remaining cost function up to
  a constant: the basis functions `1[S ⊆ complement(mask)]` over
  nonempty suffixes form a triangular inclusion matrix with diagonal
  one. H112 long: 604 cumulative layer keys versus 612 for the simpler
  sweep, same peak 67, 23.86 ms CPU. No clear practical win here.

Every completed full frontier matched naive minimization; reprice
each selected installation from its original site bids. Checked all
4,072 caller pairs by enumeration and 20 samples of 2–10 callers with
a different group-partition solver. At two sites the partition
solver sometimes won; at four the sweep won all four comparisons. At
ten sites on H112 long: 3.625 s vs 6.05 ms. These are single-run
process times, sensitive to load, not general crossover claims.

Local Pareto nomination matched all 656 even-byte decisions in these
four cases. It lost on **7 of 321** additional small complete tests.
For example, three two-byte bodies with caller costs `(1,9)`, `(9,1)`
and `(2,2)`: local frontiers discard the only two-byte optimum.
Keep the stronger rule from [P2d](../paths/README.md).

## Dispatch kills this use

The best common body ties the original. Granting every site its
individual optimum saves at most 91,322,234 / 688,678,854 clocks:
0.03174% / 0.205689% of P2a H64 / H112 timed clocks in this model.
H112 needs at least 216 installed body bytes to reach 0.2% with
free dispatch. Even the best site saves only 3.71 clocks per visit.
Allow each site to keep its inline body for free and a new BSR + RTS
costs 34 clocks: **zero** candidates. Do not pursue this implementation.
Inline reordering under a different LUT and register contract would
require new prices and independent selection data.

## Reproduce

On the research host, with P1 and D31 records available:

```bash
powerprofilesctl launch -p power-saver -r P5 -- nice -n 15 \
  /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
  heracles/soft/shared/audit.py
```

Replay checks the manifest, regenerates prices and choices and
checks all untimed decision data. Original timings are retained.
