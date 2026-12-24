# P21 · When can a loop drop an exit?

On the same [P19 `search`](../stencil/README.md) source, faster stores
saved just **7** H64 panel ticks. Changing predicates as well saved
**178**. Letting the optimizer specialize a pawn scan for the absence
of an en-passant target saved **391**. Only the last cleared the
286-tick requirement against P19. This is an independent branch of
the experiment, not an addition to [P20](../streams/README.md).

[Plan](plan.md) · [laboratory log and panel breakdown](ledger.md)
· [choice](evidence/choice.json) · [qualification](evidence/selection.json)

## Fixed work on stock Max Plus

`split` passed the panel and full gates over P19 on both widths.
The H112 transfer used the same source hunk. Throughput is parent
ticks divided by trial ticks, minus one. All three timed subsets
had to improve and the sum had to fall by at least 0.2%, on both
the short panel and the full suite.

| Width / arm | Panel | Ordinary | Late | Second | Full | Throughput vs P19 |
|:--|--:|--:|--:|--:|--:|--:|
| H64 P19 | 142,672 | 632,145 | 848,835 | 680,625 | 2,161,605 | — |
| H64 `split` | 142,281 | 628,291 | 847,552 | 677,257 | **2,153,100** | **+0.39501%** |
| H112 P19 | 164,241 | 741,093 | 976,710 | 798,621 | 2,516,424 | — |
| H112 `split` | 163,839 | 737,290 | 975,426 | 795,269 | **2,507,985** | **+0.33649%** |

| Width | Production / diagnostic bytes | Free heap | Least untouched stack | Startup, both cores |
|:--|--:|--:|--:|--:|
| H64 | 156,928 / 157,140 | 164,350 | 34,316 | 1,680 |
| H112 | 155,858 / 155,999 | 218,426 | 33,720 | 2,160 |

The timed counts were 20,464,839 and 20,465,055. The full records
use P2a as historical denominator. Use the [H64](evidence/W64_s2-unroll-split-decision.json)
and [H112](evidence/W112_s2-loop-split-decision.json) decisions for
the P19 comparison. H64 `split` alone has only 44 diagnostic bytes
left. The later [P20 + P21 test](../combined/README.md) linked the
two unchanged edits together and qualified over both parents.

## Which intervention mattered?

The operator supplied the region in `n1_gen`, register roles, finite
board domain and instruction families. The [generator](lower21.py)
derived the two tagged output bytes, predicates, an invariant for
cloning the loop, the layout and uses for shared constants. The
[H64 traffic](traffic21.py) includes 889,971 iterations and only
169 empty contacts at the exceptional coordinate. Rarity alone does
not authorize dropping a branch.

* For each color the solver checked candidate tests against 48
  possible ordinary targets. Of 388 candidates that kept `0x80`
  on the fast path, 344 admitted a counterexample. The chosen test
  enters the general loop for a signed-positive exceptional byte.
  Both `0x80` and zero can take the fast path. A black pawn that
  could land on square zero is handled by the promotion code first.
  Forcing the fast path loses White 51→66 and Black 67→50.
* White can reject all but enemy pieces with one bit test on memory.
  A threshold of **91** distinguishes promotion origins on this board
  and selects bit **3** modulo eight. A single constant therefore
  serves two purposes. Inverting that test for Black would accept
  both empty and off-board squares.
* The [independent encoder](words21.py) reproduced all 412 old bytes.
  The [instruction checker](verify21.c) matched every reached old
  instruction, frequency and clock charge on each subset. It checked
  15,419,040 one-step cases for each of four programs, including
  promotion backedges and inconsistent en-passant fields. Each
  [guest challenge](guest21.c) also compared 3,072 multi-pawn cases
  with an embedded copy of the original machine routine, plus the
  earlier generator, register and board checks.

| H64 intervention | Text Δ | Predicted saving | Stock saving | Installed Δ |
|:--|--:|--:|--:|--:|
| `bytes` · tagged stores | −16 | 7.900 | 7 | −32 |
| `flat` · also predicates | −66 | 177.883 | 178 | −64 |
| `split` · also loop specialization | +38 | 387.428 | 391 | +32 |
| `hot` · fixed fast tests | +60 | 348.648 | model only | — |
| `fixed` · all fixed tests | +94 | 348.614 | exceeds +64 | — |

The simple fixed fast tests already predict a pass. The 39 extra
modeled ticks do not support a separate claim about predicate search.
On stock disks `split` beat `flat` by **213 ticks**, less than the
**285** needed for an incremental claim. No second arm qualified
over P19, so only `split` went forward. Generation and the choice
rule were frozen before stock timing. The maximum H64 forecast
residual was 3.572 ticks.

## Reproduce

Use the [P2 environment](../paths/README.md#reproduction) from the
repository root:

```bash
p21() {
  powerprofilesctl launch -p power-saver -r P21 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/filters/$1" "${@:2}"
}
p21 seal21.py
p21 seal21.py rebuild
p21 restore_filters.py W64_s2-unroll split heracles/build/soft/filters/new64
p21 restore_filters.py W112_s2-loop split heracles/build/soft/filters/new112
```

The first command regenerates the [plan](evidence/plan.json), checks
the old PCs and finite input cases, reconstructs the source edits
and replays the gates. The second independently extracts and builds
the qualifiers, checks the linked images, host executable and application
and restores only five HFS dates before checking every disk byte.
Replay and both independent rebuilds passed.
The output directory is `heracles/build/soft/filters/restored/`.
`restore_filters.py PLAYER split NEW_DIRECTORY` needs only Python,
Git and the source archives. A fresh campaign uses `traffic21.py`
then `play21.py` in the guarded environment.

| Disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-split.dsk` | `f25090119ba7d245c74c3961fa060b4ed0ab4078bc180f58016e5285841cbd25` |
| `W112_s2-loop-split.dsk` | `3fd161e572d21911956789b382c00c28c978fa543c3fe6f0e9dcd149cdc2da9c` |
