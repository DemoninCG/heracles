# P4 · Giving a table address to the producer

The generated evaluator increased fixed-work throughput over [P2a
`local`](../paths/README.md) by **0.653% at H64 and 1.565% at H112**.
At H112 all three increments paid: unrolling, changing the table, and
scaling each lane separately. **Use the uncompressed build.** The loader
recovered another 24,517 bytes but its two-tick advantage on 2.66M
ticks doesn't meet the speed requirement.

[Plan](plan.md) · [lab log](ledger.md) · [freeze](evidence/choice.json)
· [comparisons](evidence/selection.json) · [manifest](evidence/hashes.json)

## A cut through the data format

On the 68000 an indexed load can use a word offset but cannot multiply
it by a stride. The old evaluator prepared offsets at boot by scaling
weights and biases by four. Every adjacent pair of signed sums shares
one longword; its two clipped values address the two columns of a
512-byte lookup table. The reader advances its base once per pair.
Place **four** columns together instead and advance only once per
two pairs. The table size is unchanged. Can we get eight-byte offsets?

* [Bound the sums](ranges.py) from the decoded network. For each sign
  choose the best piece independently on each square, then take up to
  32 positive contributions on distinct squares and include the bias.
  The largest magnitudes are 7,113 / 7,257. Only **47 of 64 / 75 of
  112** lanes are safe to scale by eight. If a whole group must be
  safe, only 4 of 16 / 3 of 28 existing groups work. No assumptions
  about observed activation frequencies enter the safety test.
* [Choose independently](shape.py) within each packed longword. The
  old step constant now holds a second clipping bound (508 or 1,016);
  `LEA 1024(A1),A1` advances the table. Keep unsafe lanes at ×4 and
  double their offset with `ADD.W` **only** on an indexed read, after
  the sign and saturation tests. A negative low word subtracts one
  from the high word during packing. Compensate at the load with **+2**
  after doubling and **+1** otherwise. Preserve the original lane order,
  pair matching, network and training weights.
* Under this grammar each larger safe scale weakly reduces both bytes
  and work. Exhaustively enumerating legal choices in each tile gives
  the same answer. Using only the earlier P1 design histograms, the
  model predicts 64.54 / 209.39 clocks saved per read for four columns
  alone, 238.26 / 414.93 with mixed scales, excluding loop control. At
  H112 this leaves 31.65M of 228.37M dynamic doublings. The operator
  proposed the layout and grammar. The generator determines the scale
  vector, clipping, displacements and both readers. No model calls.

## Player measurements

| Player | Panel | Ordinary | Late | Second | Full | Throughput vs P2a |
|:--|--:|--:|--:|--:|--:|--:|
| H64 P2a = flat | 154,313 | 679,511 | 915,868 | 730,051 | 2,325,430 | — |
| late | 154,038 | 678,366 | 914,244 | 728,742 | 2,321,352 | +0.176% |
| [mixed](evidence/W64_s2-unroll-mixed.json) | 153,418 | 674,696 | 910,758 | 724,896 | **2,310,350** | **+0.653%** |
| H112 P2a | 177,290 | 796,448 | 1,052,975 | 856,642 | 2,706,065 | — |
| lean-flat | 176,324 | 791,965 | 1,046,956 | 851,711 | 2,690,632 | +0.574% |
| lean-late | 175,435 | 787,913 | 1,041,697 | 847,298 | 2,676,908 | +1.089% |
| [lean-mixed](evidence/W112_s2-loop-lean-mixed.json) | 174,746 | 783,605 | 1,037,987 | 842,773 | **2,664,365** | **+1.565%** |
| [packed1-mixed](evidence/W112_s2-loop-packed1-mixed.json) | 174,746 | 783,605 | 1,037,987 | 842,771 | 2,664,363 | +1.565% |

`flat` expands the loops only. `late` doubles all indexed offsets;
`mixed` selects the scales. Require ≥0.2% fewer ticks in aggregate and
strictly fewer on every subset, on panel and full. H64 was already
unrolled. `late` missed both cutoffs. Freeze `mixed` on H64. H112
uses the same algorithm and both readers (the ordinary evaluator
and the fused update/readout). There the layout adds 0.513% over
unrolling, then the scale choice adds 0.471% over layout alone.
All submissions matched. These are separate from the [P3](../contracts/README.md)
gains. Neither they nor the 7.758% / 8.715% cumulative gains over
original W2 are measurements of game strength.

## What fit, and what was verified

H112 [lean startup](lab_tiles.py) uses v35's pruning and segment
cleanup. Without expansion it recovers 10,212 production bytes and
ties all three panel prices. The first compressed disk round-tripped
offline but failed to publish the transposition table to the driver:
two stale copies preceded the live mailbox. [Both cores](evidence/mailboxes.json)
confirmed this. The corrected `packed1` publishes the leading magic
byte only after the live copy has initialized its table. Both loader
versions are charged for their own code. All nine expanded H112
subset panel prices tie across boot formats.

| Selected or control | Production / diagnostic bytes | Startup ticks, both cores | Free diagnostic heap |
|:--|--:|--:|--:|
| H64 mixed | 155,410 / 155,590 | 1,680 | 165,900 |
| H112 lean-mixed | 154,405 / 154,514 | 2,160 | 219,912 |
| H112 packed1-mixed | 129,888 / 129,976 | 2,280 | 216,302 |

All retain 2 MiB TT and 256 KiB evaluation cache. The installed
resource ceiling is 157,184 bytes and startup limit 2,400 ticks.
Compression clears the 8 KiB recovery test but misses the 0.3%
incremental throughput requirement. Reconsider it when a faster
expansion actually needs those bytes.

[Decode and prove](read_proof.py) 288 paths per H64 reader and 504
per H112 reader, including branch targets, packed borrow, clipping
and effective addresses. [Invert](check_tiles.py) the installed tables,
check all 2,168 H64 stored move vectors or 7,616 H112 direct paths,
and compare linked kernels with the no-book interpreter disks. Check
800 artificial cases, 3,822 children and, on each mixed finalist,
[177 delayed intervals](stack_tiles.py) with 977 readouts including
promotion, en passant, castling and repeated mirror changes. See
the [arithmetic audit](ledger.md#boot-and-arithmetic-preflight) for
why the cold update ordering matters. These checks cover different
obligations; the address proof alone would miss stale accumulator data.

## Reproduce

Extract to a new directory using Git and standard Python:

```bash
python3 -SB heracles/soft/tiles/restore_tiles.py W112_s2-loop lean-mixed /tmp/opencode/p4-wide
```

Also accepts `W64_s2-unroll mixed` and the other [qualified](evidence/selection.json)
H112 keys. With the research environment and [P3 dependencies](../contracts/README.md#reproduce),
replay the decisions and proofs, or append `rebuild` for new disk builds:

```bash
powerprofilesctl launch -p power-saver -r P4 -- nice -n 15 \
  /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
  heracles/soft/tiles/seal_tiles.py
```
