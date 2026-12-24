# P7 · How much verification survives a join?

The integrated `trio` improves fixed-work throughput **3.867% on H64
and 4.352% on H112** relative to P2a. Compared to the original W2
players the gains are **11.200% and 11.698%**. These are timings at
identical work, not estimates of tournament strength.

## Results

| Player | Panel | Full ticks | Gain vs P2a | Installed / diagnostic | Free heap / least untouched stack |
|:--|--:|--:|--:|--:|--:|
| H64 P2a | 154,313 | 2,325,430 | — | 155,058 / 155,270 | — |
| [H64 pair](evidence/W64_s2-unroll-pair.json) | 151,453 | 2,290,921 | 1.506% | 155,178 / 155,358 | 166,132 / 34,156 |
| [H64 trio](evidence/W64_s2-unroll-trio.json) | 147,545 | 2,238,847 | 3.867% | 155,272 / 155,484 | 166,006 / 34,156 |
| H112 P2a | 177,290 | 2,706,065 | — | 156,917 / 157,058 | — |
| [H112 pair](evidence/W112_s2-loop-pair.json) | 172,877 | 2,645,152 | 2.303% | 154,171 / 154,280 | 220,146 / 33,552 |
| [H112 trio](evidence/W112_s2-loop-trio.json) | 169,111 | 2,593,208 | 4.352% | 154,233 / 154,342 | 220,084 / 33,552 |

* `pair` combines [P3 entry decisions](../contracts/README.md) and
  [P4 evaluator tiles](../tiles/README.md). `trio` adds the
  [P6 continuation](../regions/README.md). All four clear the
  aggregate gate **over each child** with every subset better, panel
  and full. Full work is 20,464,839 / 20,465,055 nodes. Both retain the
  2 MiB TT and 256 KiB eval cache, starting in 1,680 / 2,160 ticks.
* The unpruned P6 transfer failed capacity, closing P7b. [P7c](lean.md)
  uses the matched H112 lean control. Count startup pruning once. At
  H112 the two full prices 2,645,152 + 2,653,443 less measured lean
  2,706,063 predict 2,592,532. [Actual](evidence/W112_s2-loop-trio-decision.json)
  is 676 ticks slower but 252 installed bytes smaller. At H64 the
  corresponding errors are +756 and −252. With disjoint edits alone
  the tick errors were just +5 / −23.

## What can be cached

[Assemble](assemble.py) in both orders, rederive from pinned patches,
match the whole source manifest and compare linked code with references
resolved to the same objects and offsets. Require the same input and
output contracts. Recheck every live bank, table inversion, readout
proof, boot and submission regardless of cache hits.

For `pair` all 8 / 9 linked signatures matched. For `trio` only AB
changed. We [replayed](overlap.py) the native stage stream with the
entry transformations active, and repeated all 28,260 entry tests
per width in the 68000 interpreter. The 4,622 view tests and 977
delayed-read checks were reusable at both joins. Across four builds
that's **78,916 of 135,436** specialized checks reused. This is a
count of cases, not wall time saved. Reusing a proof when a caller
changes the domain would be unsound even for byte-identical callees.

## Reproduce

[Plan](plan.md) · [matched integration](lean.md) · [ledger](ledger.md)
· [manifest](evidence/hashes.json) · [selection](evidence/selection.json).
Use the [guarded launcher](../regions/README.md#reproduce) from repo root:

```sh
run heracles/soft/compose/seal_compose.py
run heracles/soft/compose/seal_compose.py rebuild
run heracles/soft/compose/restore_compose.py W112_s2-loop trio heracles/build/soft/compose/new112
```

The offline audit repeats generation, pricing, certificate and decision
checks. `rebuild` independently constructs all four players, verifying
the exact applications and disks modulo the five HFS timestamps.
Extraction to a fresh directory also works with `python3 -SB` and Git.
