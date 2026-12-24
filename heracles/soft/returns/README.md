# P10 · Route an answer directly to its consumer

On [P8 `three`](../ports/README.md), the same attack scanner is
called to check legality and to report check. It has three known
terminal values. One caller branches; the other adds a constant
and returns. [Infer](exit_plan.py) both uses and replace the leaf's
return with a continuation specific to the use. Keep the D2 save
for rollback, eliminate it only where a later restore kills D2.
The operator knew this example; the detector only considers
same-function register-only leaves.

[Protocol](plan.md) · [log](ledger.md) · [traffic](traffic.py)
· [graph witnesses](evidence/plans.json) · [decisions](evidence/selection.json)

| H64 stock panel | Ticks | Saved vs P8 | Maker bytes | Parent gate |
|:--|--:|--:|--:|:--|
| P8 | 151,174 | — | 1,464 | — |
| Plain clone | 150,903 | 271 | 1,644 | fail |
| Route | 150,717 | 457 | 1,628 | pass |
| Mask guards | 150,930 | 244 | 1,478 | fail |
| Route and guards | 150,476 | 698 | 1,642 | pass |

The second change enumerates subsets of masked move flags to
reject common cases cheaply. It picked `0x0008` and `0x0808`.
Check both over all 65,536 words. [Reconstruct](machine.py) all
linked instructions, branches, rollback and relocation lists from
the original words, independently of the rewriter. Repeat the
public/private interpreter tests against the parent on the same disk.

Only **route** advanced. Its 186-tick increment over cloning missed
the attribution threshold. Adding guards saved 241, below the 302
needed to advance the combination. The measured win over P8 thus
doesn't establish a win over plain cloning.

| H | Panel | Ordinary / late / second | Full | Throughput over P8 |
|:--|--:|--:|--:|--:|
| [64](evidence/W64_s2-unroll-route.json) | 150,717 | 665,814 / 894,699 / 714,248 | 2,274,761 | +0.26469% |
| [112](evidence/W112_s2-loop-route.json) | 173,800 | 782,726 / 1,032,129 / 840,887 | 2,655,742 | +0.22438% |

Both passed the [P2 gates](../paths/plan.md), including unchanged
transfer, submissions and capacity. [P11](../virtual/README.md)
is a sibling. [P13](../product/README.md) installs the two changes
on a different caller.

## Reproduce

With the [guarded launcher](../regions/README.md#reproduce):

```sh
run heracles/soft/returns/seal_exit.py
run heracles/soft/returns/seal_exit.py rebuild
run heracles/soft/returns/restore_exit.py W64_s2-unroll route heracles/build/soft/returns/new64
run heracles/soft/returns/restore_exit.py W112_s2-loop route heracles/build/soft/returns/new112
```

The first replays the [sealed measurements](evidence/hashes.json)
offline. Extraction requires just Git and standard Python. For new
guests with existing P8 inputs use `traffic.py`, then `play_exit.py`.
