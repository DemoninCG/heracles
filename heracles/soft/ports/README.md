# P8 · Which call boundaries should the optimizer open?

Ranking calls by the estimated cost of passing arguments found the
best measured single change in two nominations. Ranking by time in
the callee took three, or missed altogether when the ranking included
shared bodies. **Undo** won the single-change comparison. Changing
make, undo and static exchange evaluation (SEE) together raised
fixed-work throughput by **1.958% at H64 and 1.667% at H112**.

[Protocol](plan.md) · [live log](ledger.md) · [choice](evidence/choice.json)
· [transfers](evidence/selection.json) · [PC differences](profiles/delta.json)

## Optimizer experiment

[Mine](mine.py) the P6 recording of [P2a](../paths/README.md). Start
from executed direct calls into typed assembly routines. Recover
actual argument widths and cleanup and follow stubs to the first
reads of each argument. Resolve the sites back to C. An eligibility
rule limits the search to five interfaces. The operator supplied
the grammar and knew the profile. This measures selection and
implementation within that grammar, not independent invention.

| Selector | First three nominations | Regret at 1 / 2 / 3 builds, ticks |
|:--|:--|--:|
| Estimated removable clocks | make, undo, SEE | 604 / 0 / 0 |
| Gross entry symbol | N1, SEE, undo | 1,042 / 1,042 / 0 |
| Gross including shared bodies | make, N1, SEE | 604 / 604 / 604 |

Regret compares the best nominated H64 panel result to the best
**tested** individual. None nominated the fifth, Q generation, within
three. A make stub hides the actual argument reads in a sibling
routine. Conversely, a hot callee may be expensive for reasons its
caller cannot change. Seven H64 builds including the controls and
combinations took 39–67 s each with shared throttling and cached
interpreter witnesses.

[Generate](lower_ports.py) a second, private entry into each body.
Retain stack arguments for ordinary C callers. Enumerate register
assignments, account for low-word inputs, and follow the inputs to
their final consumers. For make, one consumer is hundreds of bytes
downstream. Keeping its original stack slot saved 369 ticks. Using
one spare bit beside the packed move and the entry discriminator
saved 746. The new predicate is **nonzero**, not the input's low bit.

## The extra savings are in the callers

Make, undo and SEE saved 746, 1,350 and 251 panel ticks individually.
Together they saved **3,139**, or 792 beyond addition. SEE missed the
individual gate but saved another 567 on top of make and undo.
The [private observer](attribution.py) measures a surplus of 97,669,750
engine clocks: 56,300,680 in AB, 41,369,070 in Q, **zero** in the
callees and everywhere else measured. Charging the five anomalous
branch opcodes does not change the differences.

The [specific spill hypothesis](attribution.md) failed. Direct
register ↔ frame copies actually **cost** 11,747,512 clocks relative
to addition. Other frame accesses and the instructions preparing
calls changed too. See the [disjoint totals](ledger.md#p8b--disjoint-pc-measurements-after-selection).
This motivates [optimizing a caller's outgoing edges together](../callers/plan.md).

## Player experiment

| Player | Panel | Ordinary / late / second | Full | Gain | Production / diagnostic bytes |
|:--|--:|--:|--:|--:|--:|
| H64 P2a | 154,313 | 679,511 / 915,868 / 730,051 | 2,325,430 | — | 155,058 / 155,270 |
| [H64 undo](evidence/W64_s2-unroll-unmake_move.json) | 152,963 | 674,031 / 908,091 / 723,856 | 2,305,978 | 0.844% | 154,899 / 155,111 |
| [H64 three](evidence/W64_s2-unroll-three.json) | 151,174 | 667,228 / 897,574 / 715,980 | 2,280,782 | 1.958% | 154,766 / 154,978 |
| H112 P6b lean | 177,290 | 796,448 / 1,052,975 / 856,640 | 2,706,063 | — | 146,705 / 146,846 |
| [H112 undo](evidence/W112_s2-loop-unmake_move.json) | 175,964 | 790,959 / 1,045,302 / 850,468 | 2,686,729 | 0.720% | 146,544 / 146,685 |
| [H112 three](evidence/W112_s2-loop-three.json) | 174,238 | 784,141 / 1,034,961 / 842,599 | 2,661,701 | 1.667% | 146,412 / 146,553 |

The combination beats undo by 1.105% / 0.940%. Both passed the
0.2% tick-reduction rule with every subset faster on panel and full.
Submissions match at 20,464,839 / 20,465,055 timed nodes. Both caches
are intact. No games here. [Interpreter checks](oracle_ports.py)
include dirty registers, 6,403 paired transitions, the Lasso propagated
check regression and 5,135 SEE comparisons with board restoration.
The first H112 attempt failed on hard-coded H64 line numbers. Apply
the exact H64 patches with Git and independently regenerate against
the H112 call expressions during audit.

## Reproduce

Use [the guarded launcher](../regions/README.md#reproduce) and the P3
Python environment from repository root. [Player manifest](evidence/hashes.json)
· [observer manifest](profiles/hashes.json).

```sh
run heracles/soft/ports/seal_ports.py
run heracles/soft/ports/attribution.py
run heracles/soft/ports/seal_ports.py rebuild
run heracles/soft/ports/restore_ports.py W64_s2-unroll three heracles/build/soft/ports/new64
run heracles/soft/ports/restore_ports.py W112_s2-loop three heracles/build/soft/ports/new112
```

Use fresh extraction directories. `restore_ports.py` requires only
Git and Python's standard library. `unmake_move` selects the single
change. The two replay commands use sealed evidence, without running
a new search or relying on the original build directories.
