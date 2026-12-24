# P19 · When does a ray need a register?

The [P13a](../product/README.md) tactical generator advances a target
until it finds a piece or the edge. On a padded 0x88 board, the
instruction address can carry the displacement instead. Use a fixed
displacement from the piece's origin to read each cell. On some paths
the register value now need never exist. **The board invariant paid
more than the search over placement of those values.**

[Plan](plan.md) · [log and negative controls](ledger.md) ·
[frozen choices](evidence/choice.json) · [qualification](evidence/selection.json) ·
[executed prices](profiles/report.json)

## Stock emulator

The rows within a width do the same work, in the same order. Columns
after the short panel are **full** suite ticks. Throughput is
`100 × (parent ticks / trial ticks − 1)`. Qualification requires
at least 0.2% fewer ticks in aggregate and fewer on each of three
subsets, on both panel and full. The full records retain P2a as the
historical denominator; use the `-decision` files for P13a.

| Width / arm | Panel | Ordinary | Late | Second | Total | vs P13a |
|:--|--:|--:|--:|--:|--:|--:|
| H64 P13a | 144,197 | 644,632 | 856,981 | 690,961 | 2,192,574 | — |
| `direct` | 143,204 | 635,516 | 851,891 | 683,665 | 2,171,072 | +0.990% |
| `eager` | 142,738 | — | — | — | — | — |
| **`search`** | **142,672** | 632,145 | 848,835 | 680,625 | **2,161,605** | **+1.433%** |
| H112 P13a | 165,843 | 753,353 | 984,908 | 808,877 | 2,547,138 | — |
| `direct` | 164,807 | 744,413 | 979,802 | 801,640 | 2,525,855 | +0.843% |
| **`search`** | **164,241** | 741,093 | 976,710 | 798,621 | **2,516,424** | **+1.221%** |

H64 froze `search` and the conventional unrolling control `direct`
before transfer. Their difference passed at both widths: **+0.438% /
+0.375%** over `direct`. Against the uniform finite `eager` control,
`search` saved **66** H64 panel ticks, below the required **286**.
No separate qualification or invention credit for the extra search.
Relative to W2 the winning programs are +15.173% / +15.106% at
20,464,839 / 20,465,055 nodes. No games were played here.

| Width / arm | Installed / diagnostic bytes | Free heap | Minimum untouched stack |
|:--|--:|--:|--:|
| H64 `direct` | 156,064 / 156,244 | 165,246 | 34,316 |
| H64 `search` | 156,896 / 157,108 | 164,382 | 34,316 |
| H112 `direct` | 154,994 / 155,135 | 219,290 | 33,720 |
| H112 `search` | 155,826 / 155,967 | 218,458 | 33,720 |

Both images must fit 157,184 bytes. H64 `search` has **76 bytes**
of diagnostic headroom. The generator itself grew 1,504 bytes.
Both widths retain the 2 MiB TT and 256 KiB evaluation cache.

## Generation and checks

* The operator specified the non-pawn cut in `n1_gen`, registers,
  memory contract, board and rewrite grammar. [Lifting](lower19.py)
  extracts the ordered direction tables and checks them against C.
  The backend derives the number of probes by walking the domain
  from every legal origin. Seven real squares are possible. After
  seven empty cells even the longest ray has no further real cell;
  after six this is false. A blocker always stops the walk.
* `direct` makes steps immediate but retains the inner recurrence.
  `eager` uses displaced reads and carries the displacement before
  each ray test. `search` lets each ray retain the recurrence or
  delay a subset of nonfinal displacements. It tests sign before
  `MOVEQ` overwrites the flags. The generator emits a branch to
  shared color handling when the displacement is recovered.
* [H64 first-contact frequencies](traffic19.py) price 1,072 choices.
  An exact budget join takes 19,567 products. After shell costs it
  has 1,604 bytes for the bodies. [The selected program](evidence/plans.json)
  retains one queen recurrence, uses seven eager queen scans and
  delays different subsets of bishop and rook probes.
* An [independent encoder and simulator](check19.py) checks the
  branch targets and 92,128 cases per arm. The no-book guest compares
  ordered lists with the portable source on 2,560 synthetic boards
  plus 128 lists through the scoring and Q paths. It checks registers,
  Board bytes, guards and stale tails. The production links must match
  those kernels, the rebased Q jump and inherited entry, representation
  and caller contracts. [Stock gates](play19.py) check the original
  submissions, both cores, live tables, startup, perft and space.

## P19b · What could the solver itself buy?

[Private counters](profile19.py) on the three H64 production disks
matched the forecasts of 413,329,196 / 356,196,180 / 348,278,886
clocks within the cut exactly. The three cloned final-slider exits
are checked in aggregate where the old observations gave only a sum.
The rest of the observed engine had equal counts and clocks across
the three arms on each subset. Stock tick savings exceeded the
region forecasts by 10.622 / 14.859 / 16.869 ticks. The counters
are for attribution; stock timings decide qualification.

[Independent exact-size enumeration](cost19.py) reproduced 344
frontier points across 511 attained sizes. At 478 of 1,109 integer
caps, greedy clocks saved per byte left a slower program. Requiring
one mask for all rays lost at 1,065 caps. At the chosen budget those
losses were 88,106 and 6,474,936 clocks (0.71 and 52.33 ticks).
Even unlimited space in this grammar buys only another 16.05 ticks.
These cap sweeps price alternatives in the model. A more important
error was omitting the transfer on delayed hits: **8,059,716** clocks,
larger than the 7,917,294 separating the two finite-scan arms.

## Reproduce

From the repository root on the research machine, with the
[P2 prerequisites](../paths/README.md#reproduction):

```bash
p19() {
  powerprofilesctl launch -p power-saver -r P19 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/stencil/$1" "${@:2}"
}
p19 seal19.py
p19 cost19.py
p19 seal19.py rebuild
p19 restore_stencil.py W64_s2-unroll search heracles/build/soft/stencil/new64
p19 restore_stencil.py W112_s2-loop search heracles/build/soft/stencil/new112
```

The first two commands replay the [player](evidence/hashes.json)
and [price](profiles/hashes.json) archives. Extraction needs only
Python, Git and the source archives; substitute `direct` for the
control. Independent rebuilds verify the UCI, application, linked
contracts and all disk bytes after restoring the five HFS dates.
The outputs are in `heracles/build/soft/stencil/restored/`.

| Disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-search.dsk` | `05321efc011ef110ff7daca924706303fad8cfe5786f769bc089e85eca990a58` |
| `W112_s2-loop-search.dsk` | `288b0efd9ec0585e8aa29ef91fbbd8df8d0bb4b14b5a98681f7a202b1b7720f8` |
| `W64_s2-unroll-direct.dsk` | `2275dd85cb81ddc8ed9b2bbcda7e2ecf93412fb4f0acf143f0214b428b12d332` |
| `W112_s2-loop-direct.dsk` | `dc26e10d668ec4f279a98a97358ae88200a0c34b8a1a92471a5d3ee4c982dd05` |

For a fresh campaign use `traffic19.py`, `play19.py`, then
`profile19.py` with a private H64 P13a build and the shared guard.
The measurement scripts cache completed work. `freeze` is a one-time
capture; existing evidence is read-only.
