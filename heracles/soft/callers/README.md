# P9 · Predict the caller, then build the product

The eight symmetric caller profiles correctly picked the fastest
of 12 measured H64 programs. **Turning on all private calls without
search picked the same program.** The useful optimizer result was
that the backend could build 64 distinct disks from eight compiler
outputs. It reproduced every application and disk produced by real
unity compiles, allowing only five HFS dates.

[Plan](plan.md) · [measurements](ledger.md) · [caller predictions](evidence/prediction.json)
· [panel decisions](evidence/choice.json) · [P9c](objects.md) · [P9d](relink.md)

## Caller experiment

Combine [P7c](../compose/README.md) and [P8](../ports/README.md).
Retain both public stack and private register entries. In a two-digit
key, the first mask selects private calls in AB, the second in Q.
Values are make = 1, undo = 2 and static exchange evaluation (SEE) = 4.
Root uses all three. `00` therefore differs from P7c. Discover calls
again after P6 duplicated a source handler. Charge the public
adapter to its caller, including two indirect undo sites. The
[profile partition](factor.py) leaves exactly 1,423,660,834 clocks
elsewhere at ⅛ panel node limits across all eight diagonal builds.

* Predict all 64 from the diagonal profiles. All four challenges
  (`73`, `15`, `25`, `52`) matched both function signatures and
  **every subset's exact AB, Q and remainder clocks**. Installed
  bytes differed by −21, −15, −4 and −17.
* On the normal stock panel all 66 pairwise rankings of these twelve
  agreed. Grouped and uniform `77` took 145,123 ticks. Adding the
  effects of individual edges picked `66`, 2,095 ticks worse.
  Keep `77` as integration, with no incremental selector credit.
  [P15](../groups/plan.md) expands the stock experiment to all 64.

## Object experiment

The whole engine compiles as one C translation unit. [Partition
and rebase](objects.py) same-section PC-relative calls and `.text`
addends, including references from outside the chosen functions.
Literal joins missed both bytes and symbolic relocations on **56/56**
off-diagonals. Rebasing got all 56, plus the function maps and
non-code data. Independently check the 64 real objects with binutils.

[Emit](relink.py) an ELF32 object, regenerating symbols, strings and
relocations. Run Retro68 link, Rez and HFS installation with the two
`00` companion objects and common resource. All 64 matched compiler
products, including the 12 already timed. The 52 previously unseen
unity compiles consumed 199.926 CPU s. Synthesis of all 64 from eight
donors consumed 0.277 CPU s plus 0.226 s for internal validation;
actual links, Rez and installation took another 5.621 s. These
charges exclude the original eight builds, separate binutils audit
and guest runs. [Object report](unity/report.json) · [disk report](linked/report.json).

Local byte estimates matched just 6/64 and produced 118 false fits
and 590 false rejections in 45,312 candidate × cap decisions. This
motivated [P13's layout experiment](../product/README.md).

## Fixed-work player

| H | Panel | Ordinary / late / second | Full | Over P7c | Over P8 | Over W2 |
|:--|--:|--:|--:|--:|--:|--:|
| [64](evidence/W64_s2-unroll-77-decision.json) | 145,123 | 647,667 / 862,500 / 694,516 | 2,204,683 | 1.550% | 3.452% | 12.923% |
| [112](evidence/W112_s2-loop-77-decision.json) | 166,742 | 756,421 / 990,342 / 812,454 | 2,559,217 | 1.328% | 4.005% | 13.181% |

Throughput over P2a: +5.477% / +5.738%. The full prices exceeded
P7c + P8 − shared input by 10,484 / 10,371 ticks. That combination
changes caller allocation; the exact factorization within P9b does
not predict that interaction. Installed / diagnostic fork bytes
154,906 / 155,118 and 153,868 / 153,977. Both kept 5,599 specialized
checks and repeated 28,260 on the changed entries, plus the joint
P8 interpreter checks. Both passed the unchanged [P2 gates](../paths/plan.md).

## Reproduce

Use [the guarded launcher](../regions/README.md#reproduce), the P3
environment and fresh output paths. The first three are offline
audits; only `rebuild` recompiles the qualified players.

```sh
run heracles/soft/callers/seal_callers.py
run heracles/soft/callers/seal_objects.py
run heracles/soft/callers/seal_relink.py
run heracles/soft/callers/seal_callers.py rebuild
run heracles/soft/callers/restore_callers.py W64_s2-unroll 77 heracles/build/soft/callers/new64
run heracles/soft/callers/restore_callers.py W112_s2-loop 77 heracles/build/soft/callers/new112
```

For a fresh P9 experiment after the upstream builds, use `trial.py`,
then `objects.py` and `relink.py`. Fresh timings, paths and HFS dates
are not part of the offline replay.
