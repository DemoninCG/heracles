# P13 · Composing callers, exits and virtual state

**Player:** combining the three previously qualified choices improves
fixed-work throughput by **13.546% at H64 and 13.718% at H112**
relative to the original W2 players. **Optimizer:** modeling two
packing steps predicted all 896 unseen installed sizes. Accounting for
the worst possible alignment reduced the final 960 price evaluations
to eight without losing any optimum of the fixed model.

[Protocol](plan.md) · [laboratory log](ledger.md) · [player evidence](evidence/hashes.json)
· [capacity evidence](installs/hashes.json)

## P13a · Qualified player

Install [P10 `route`](../returns/README.md) and [P11 `virtual`](../virtual/README.md)
on [P9 `77`](../callers/README.md). `77rv` is the preselected union;
no product search chose it. The parser and independent patches in
both orders produced identical sources. Match all caller signatures
and targets, evaluator code and live logical state. Independently
reconstruct both changed bodies. Repeat P8's 6,403 paired transitions
and 5,135 SEE comparisons and the four P11 alias/x-ray challenges.

| H | Panel | Ordinary | Late | Second | Full ticks | Over P9 | Over P2a |
|:--|--:|--:|--:|--:|--:|--:|--:|
| [64](evidence/W64_s2-unroll-decision.json) | 144,197 | 644,632 | 856,981 | 690,961 | **2,192,574** | +0.552% | +6.059% |
| [112](evidence/W112_s2-loop-decision.json) | 165,843 | 753,353 | 984,908 | 808,877 | **2,547,138** | +0.474% | +6.239% |

The two child deltas measured on P8 predicted the full prices within
7 / 9 ticks. The [H64](evidence/W64_s2-unroll.json) and unchanged
[H112](evidence/W112_s2-loop.json) programs passed the 0.2% rule over
P9 and each separate child on both panel and full, improving every
timed subset. They matched submissions at 20,464,839 / 20,465,055
timed nodes, 299 JIT and 51 interpreter checks per width. Both keep
the 2 MiB TT, 256 KiB evaluation cache and existing accelerators.
These are throughput measurements, not new game results.

| H | Production / diagnostic bytes | Disk free | Heap free | Untouched stack | TT by tick |
|:--|--:|--:|--:|--:|--:|
| 64 | 155,392 / 155,604 | 1,536 | 165,886 | 34,316 | 1,680 |
| 112 | 154,322 / 154,463 | 2,560 | 219,962 | 33,720 | 2,160 |

## P13b · Predicting an installed fork

Cross 8 AB masks × 8 Q masks × 5 maker programs × 3 SEE programs
at H64. The last two characters specify original/clone/guard/route/both
(`0cgrb`) and original/physical peel/virtual (`0pv`). Include slower
and previously rejected choices as optimizer test cases. Use the 64
P9d disks and seven P8-family disks to [fit the layout](capacity.py).
Freeze all predictions before the 896 new installations. [Re-emit
the objects](grid.py), assemble 15 kernel pairs, link and install
on System 6. Check every application against its actual disk. All
960 are distinct. The `77rv` disk also matched the normal compiler
build after restoring just five dates.

| Size method | Exact / 896 | False fits | False rejections |
|:--|--:|--:|--:|
| Local caller sizes + installed child deltas | 44 | 12,707 | 979 |
| Installed caller size + installed child deltas | 334 | 18,336 | 0 |
| Aligned object sizes + separate relocation deltas | **896** | **0** | **0** |

Sum the raw edits *within* each object before rounding it up to
four bytes. CODE 2 and DATA 0 together advance in 32-byte steps.
RELA 2 is a separate charge. Simply adding installed savings can
count a single padding gap more than once. All three forecast
resource lengths matched separately. Forecast CPU 10.88 ms after
calibration, assembly 0.539 s and 896 real link/Rez/install runs
77.259 s CPU. This is one toolchain and family of images; require
real links before admitting players.

## P13c · What a higher level may throw away

Stress every integer production cap 154,906…156,099. The common
objective is scaled P9b short clocks plus P8 panel deltas. These are
**model optima** with measured installed sizes. P8 `route` and `both`
used the same installed bytes, so local Pareto dropped `route`.
But with `00` callers it fits at 155,468 where `both` still needs
32 more bytes. [P14](../portfolio/README.md) checks this loss on
the stock emulator.

For two alternatives inside one object, the largest possible size
difference after both alignments is
`32 × ceil((textA − textB) / 32) + relocA − relocB`.
Remove an alternative only if a replacement is no slower and wins
even at that worst alignment. Apply this rule first to single edits
and again to completed objects. [Assumptions and proof](dominance.md)
· [solver](dominance.py) · [decisions](installs/report.json).

| Method | Final products scored | Lost global caps | Lost fixed-caller caps¹ |
|:--|--:|--:|--:|
| Local installed Pareto | 6 | 32 | 2,528 |
| Separate text residues | 450 | 0 | 0 |
| Worst alignment per leaf | 12 | 0 | 0 |
| Repeat after closing objects | **8** | **0** | **0** |

¹ Missed feasible or strictly slower across 64 caller settings,
recomputing retention for the remaining free axes. The nested rule
also reproduced all 3,531 frontier breakpoints across 1,944 settings
with any subset of axes fixed. Eight counts only the last join;
the solver also considers 135 unordered pairs and closes 13 objects.
Retrospectively, 15 P9d axis prices instead of all 64 suffice to
calibrate the same size formula. The [log](ledger.md) distinguishes
the additional timing and compiler inputs.

## Reproduce

Use [the guarded launcher](../regions/README.md#reproduce) and the P3
environment from repository root. The first two commands audit the
archives without guest runs. `rebuild` uses Git and `python3 -SB`
for extraction, recompiles, checks linked contracts and reproduces
the complete UCI, application and 819,200-byte disk hashes.

```sh
run heracles/soft/product/seal_product.py
run heracles/soft/product/seal_grid.py
run heracles/soft/product/seal_product.py rebuild
run heracles/soft/product/restore_product.py W64_s2-unroll heracles/build/soft/product/new64
run heracles/soft/product/restore_product.py W112_s2-loop heracles/build/soft/product/new112
```

Fresh extraction needs only Python, Git and the source archives.
For a new campaign after the upstream private builds, run `capacity.py`
before either `bundle.py` or `grid.py`. The independent disk rebuilds
on the research machine are under `heracles/build/soft/product/restored/`.

| Disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-rv.dsk` | `a70d369be3ef0db64b50e6f090df0ca9e406076afe0e11dda3c6c4e1f26dcbbb` |
| `W112_s2-loop-rv.dsk` | `4a5f91881dac3ede71b6748f41dc79bdc7d827eb64a0bf54d3e838299461e746` |
