# P11 · Represent an empty square without writing the board

The first static exchange evaluation (SEE) scan normally clears
the moved piece's origin and pushes an undo word. Leaving the piece
visible produced **1,409 false misses** and **306 different attackers**
in 733,979 first scans. Instead, carry the square in A4 and make
the first scan see an empty square there. Publish the original
write and undo information only if another round needs them.

[Protocol](plan.md) · [log](ledger.md) · [generator](forward.py)
· [native check](overlay.py) · [linked validator](words.py)

## What can go wrong

White plays `a5a4` at threshold zero in
`r6k/8/8/R7/8/8/8/7K w - - 0 1`. Vacating a5 uncovers the black
rook. [Deliberately omit ray forwarding](evidence/fault.json)
and the linked routine accepts instead of rejecting in all three
tested conventions. The correct overlay also handles candidate
and king aliases and retries a positive pawn alias physically.

The operator supplied the representation and first-round cut. The
rewriter locates the push, clear, relevant reads, exits and backedges.
Test 2,560 forwarded-read cases, both sides and all 65,536 undo
word patterns. On the same 733,979 scans the native overlay matched
both the chosen attacker square and type. Independently reconstruct
the normalized linked body and references, including the later
unmodified loop. Check against the parent on the interpreter.

## Fixed-work results

| H | P8 panel | Physical peel | Virtual panel | Virtual full | Throughput over P8 |
|:--|--:|--:|--:|--:|--:|
| [64](evidence/W64_s2-unroll-virtual.json) | 151,174 | 150,963 | 150,703 | 2,274,687 | +0.26795% |
| [112](evidence/W112_s2-loop-virtual.json) | 174,238 | — | 173,776 | 2,655,572 | +0.23080% |

The original body was 420 bytes, physical peel 692, virtual 722.
Of the 471 H64 ticks saved, 211 came from peeling alone. The extra
260 fell short of 302. The **program** passed over [P8](../ports/README.md)
and transferred unchanged. The representation alone did not earn
incremental credit. [Selection](evidence/selection.json)
· [combined player](../product/README.md).

## Reproduce

Use [the guarded launcher](../regions/README.md#reproduce). The first
command replays the [archive](evidence/hashes.json) offline.

```sh
run heracles/soft/virtual/seal_virtual.py
run heracles/soft/virtual/seal_virtual.py rebuild
run heracles/soft/virtual/restore_virtual.py W64_s2-unroll virtual heracles/build/soft/virtual/new64
run heracles/soft/virtual/restore_virtual.py W112_s2-loop virtual heracles/build/soft/virtual/new112
```

For fresh screens with the P8 inputs use `overlay.py`, then
`play_virtual.py`. The faulty routine runs only on a diagnostic disk.
