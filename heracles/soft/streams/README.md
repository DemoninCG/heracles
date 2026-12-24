# P20 · Grow a rewrite from its output

The optimizer found three loops in the quiet move generator, derived
a two-store replacement for their common output, and ranked the best
individual intervention first. Replacing the loops as well as their
output improved fixed-work throughput over [P19](../stencil/README.md)
by **0.645% on H64 and 0.558% on H112**. The cheaper store-only
intervention also qualified. The extra permission to change the
loops cleared both incremental gates at H64 but missed the H112
panel gate.

[Plan](plan.md) · [laboratory log](ledger.md) · [decision](evidence/choice.json)
· [transfer](evidence/selection.json) · [clock attribution](profiles/report.json)

## Fixed-work measurements

Stock Max Plus; same node limits, submissions, caches, book and search
within each width. The timed full subsets are 56 ordinary, 96 late and
96 second searches. There are also 51 special searches on both cores.
The panel is a subset of the full suite. The decision rule requires
≥0.2% fewer aggregate ticks **and** strictly fewer on each timed subset,
on both panel and full. Throughput is `parent ticks / trial ticks − 1`.

| Width / program | Panel | Ordinary | Late | Second | Full | Throughput vs P19 |
|:--|--:|--:|--:|--:|--:|--:|
| H64 P19 | 142,672 | 632,145 | 848,835 | 680,625 | 2,161,605 | — |
| `leaf` | 142,055 | 629,854 | 844,881 | 678,236 | 2,152,971 | +0.40103% |
| **`joint`** | **141,745** | 628,022 | 843,169 | 676,554 | **2,147,745** | **+0.64533%** |
| H112 P19 | 164,241 | 741,093 | 976,710 | 798,621 | 2,516,424 | — |
| `leaf` | 163,639 | 738,764 | 972,789 | 796,176 | 2,507,729 | +0.34673% |
| **`joint`** | **163,341** | 736,907 | 971,096 | 794,450 | **2,502,453** | **+0.55829%** |

H64 `joint` over `leaf`: 310 panel ticks (285 required) and 5,226
full (+0.24332%). Freeze both changes. At H112, the identical edits
saved 298 panel ticks (**328 required**) and 5,276 full (+0.21083%).
All subsets improved, but the latter full result cannot waive the
panel requirement. Against the original W2 players, `joint` reaches
**+15.91651% / +15.74867%** at 20,464,839 / 20,465,055 timed nodes.
These are throughput results. No new strength measurement.

| Program | Production / diagnostic bytes | Free heap | Least untouched stack | Startup, both cores |
|:--|--:|--:|--:|--:|
| H64 `leaf` | 156,657 / 156,869 | 164,620 | 34,316 | 1,680 |
| H64 `joint` | 156,858 / 157,038 | 164,452 | 34,316 | 1,680 |
| H112 `leaf` | 155,617 / 155,726 | 218,700 | 33,720 | 2,160 |
| H112 `joint` | 155,788 / 155,929 | 218,496 | 33,720 | 2,160 |

## What the optimizer decided

* [Discovery](scout20.py) starts from typed C pointer appends. The
  operator supplied the grammar, padded-board invariant, ordinary
  disjoint memory and big-endian store order. No function names,
  coordinates, direction lists or line numbers are inputs to the
  recognizer. Renaming preserves all three hits. An extra effect
  rejects each. A similar all-moves loop cannot be closed at the
  last empty square because the first blocker has a second consumer.
* The empty-cell guard implies a real target. On all 4,096 real
  pairs, the word `TO88_Q[to] | from` has the two bytes `to`, `from`.
  Reversing them fails 4,032 times. This wire rule fails for tagged
  captures. [P21](../filters/plan.md) reopens their guard contract.
* [Lowering](grow20.py) compares `leaf` (store alone), `walk`
  (loops with the old table value) and `joint`. The leapers use a
  displaced base and the ray has a rotated test. Predicted order
  slider, king, knight gave **502 / 342 / 98** individual panel ticks
  saved; `walk` saved 576. The strongest single-site change cost
  244 installed bytes. The joint change **freed 38**.
* [Linked checks](check20.py) independently encode the fragments,
  compare the old and new functions with relocated targets and
  challenge complete lists and stale tails with poisoned registers.
  The first test mistakenly required C to preserve D2; the corrected
  oracle retains that stronger obligation on handwritten routines.
  [Stock gates](play20.py) decide qualification; see the `-decision`
  records for comparisons to P19 and the full records for P2a.

## P20b · A group can win despite negative interaction

The [private instruction observer](profile20.py) counted the original
H64 disks. Portable counts, including the [number of productive
rays](rays20.py), predicted every generated region's hits and clocks
on every subset. The write change from `walk` to `joint` saved exactly
42,109,232 clocks inside those regions, plus 711,060 in surrounding
compiler output. The same substitution in the original C (`leaf`)
instead saved 75,869,924 clocks across the function.

The combined result fell **15 ticks short** of adding the three
single-site savings. In engine clocks the entire shortfall was in the
rest of `movegen_quiet`. No individual emitted region changed its
price. Even the unexecuted knight loop on late affected surrounding
code, saving 969,366 clocks. Outside the function hits and clocks
tied. Use local estimates for ranking but reprice the compiled caller.

## Reproduce

With the [P2 prerequisites](../paths/README.md#reproduction), GCC and
Clang, from the repository root:

```bash
p20() {
  powerprofilesctl launch -p power-saver -r P20 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/streams/$1" "${@:2}"
}
p20 seal20.py
p20 cost20.py
p20 seal20.py rebuild
p20 restore_streams.py W64_s2-unroll joint heracles/build/soft/streams/new64
p20 restore_streams.py W112_s2-loop joint heracles/build/soft/streams/new112
```

The first two commands replay the [player](evidence/hashes.json)
and [price](profiles/hashes.json) archives. Both passed. For the
smaller control use `leaf`. Extraction works with `python3 -SB` and
Git. All four independent rebuilds matched UCI, application, machine
certificates and the full HFS image after restoring only five dates.
Outputs are in `heracles/build/soft/streams/restored/`.
A fresh campaign uses `scout20.py`, `play20.py`,
`rays20.py` and `profile20.py`. Keep the evidence read-only.

| Disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-joint.dsk` | `4e5df0f84eb4f6ef0cd5dc12dd2e840bb03b8da165e164886bcbed973a0034e0` |
| `W112_s2-loop-joint.dsk` | `b27720d25d337fca95c00ad00f508e52b7d40f273b9e0dbbe4c48b9e2e04b72c` |
| `W64_s2-unroll-leaf.dsk` | `b6877f10edfa14393c18d726b0bf320d9b52f21743cde74ae97805d40a77ccfc` |
| `W112_s2-loop-leaf.dsk` | `338379fe28e8410bbdd9645b1a0cb5456d0fcde5dbd1e08159292c24dd82b286` |
