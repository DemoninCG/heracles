# P16 · What if two regions share decisions?

**28 of 64 stock timings were enough to recover the full ranking**
and choose the fastest feasible program in all 287,223 constrained
cases with a solution. All 44 other equal-cost groupings lost.
The estimates missed one close qualification decision. The fastest
unrestricted program was the unchanged [P13a H64](../product/README.md).

[Design](plan.md) · [lab log](ledger.md) · [frozen predictions](evidence/predictions.json)
· [measurements](evidence/screens.json) · [analysis](evidence/report.json)

## Learn the inputs of each output

Start with 14 private calls to make, undo and static exchange
evaluation (SEE). A switch reconnects a class of calls to its public
entry. The six switches, in octal, are make with `0`, `in_chk`,
`q_in_chk` (`01`, `02`, `04`); SEE with `0` or a table load (`10`,
`20`); and undo with `&u` (`40`). Unlike [P15](../groups/README.md),
one switch can change several routines. `00` is the all-private
control. The operator supplied this way of grouping source edits.

[Compile the original and six singles](campaign.py). After normalizing
references, Q changes with `55`, AB with `72`, root with `40`. Taking
connected components still gives one six-way group. Instead, take
every subset of either maximal mask. The intersection `50` is shared,
so this takes 16 + 16 − 4 measurements. For a program `x`,

```text
price(x) = measured(x & 55) + measured(x & 72) − measured(x & 50)
```

[Check by mixed differences](factors.py), independently for each
subset. For code, [take each function from its own projection](graft.py)
and repair PC-relative calls and text references. For sizes, apply
[P13 alignment](../product/size.md) **after** combining raw text
lengths, pricing relocation length separately. Lock everything
before compiling the remaining 36. Link and run the original
compiler products. Only the baseline timing was reused.

## What changed a decision?

All normalized functions, decoded objects and installed size
components matched. Directly combining installed sizes instead gave
64 false fits and 160 false rejects on unseen program × cap tests.
The table uses real sizes first. Fix any switches on or off, leave
the others free, then try every integer cap from 155,392 to 156,030
bytes. There were 178,608 infeasible cases. These are correlated
stress tests, not independent trials.

| Model | Timings | Held-out MAE, ticks | Reversed pairs | Slower fits | Total lost ticks |
|:--|--:|--:|--:|--:|--:|
| Individual | 7 | 623.61 | 295 | 39,012 | 14,758,611 |
| All pairs | 22 | 219.24 | 103 | 23,775 | 10,954,820 |
| Best other groupings | 28 | 8.67 / 9.39 | 4 | 2,478 | 50,440 |
| Detected overlap | 28 | **1.56** | **0** | **0** | **0** |

Of 4,032 directed 0.2% comparisons the estimate incorrectly refused
`46` against `76`. [P16b](referee.md) tested selective measurement
with empirical error bars frozen from P15. Measuring the program
involved in the most uncertain pairs first resolved the table with
17 additional runs, versus 33 fastest-first. Both got all decisions
right, **but one observed subset error exceeded its bound**. Require
actual qualification timings.

## How many compiles?

One compiler output can supply code for several regions even when
its timing cannot isolate their prices. [Pair missing configurations](donors.py)
that agree on shared switches. Including the seven discovery builds,
18 compiles sufficed to regenerate all 64 decoded objects and all
64 deterministic ELF emissions. Independent minimum set cover
confirmed the count. The selected compiles cost 65.887 CPU seconds;
the complete validation experiment spent 242.050 CPU seconds on
compilation and 370.108 wall seconds on 63 new timings. Cost of
guest time and measured program time are separate.

With the [guarded launcher](../regions/README.md#reproduce), run
`run heracles/soft/overlap/seal_overlap.py` to replay the
[archive](evidence/hashes.json) offline. A fresh study needs the
private P13a builds, `campaign.py` then `forecast.py`. [P17](../probes/plan.md)
asks if discovery itself can avoid redundant compiles.
