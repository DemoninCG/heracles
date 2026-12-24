# P22 · Check the flag at the point of use

**Removing the two flags improved fixed-work throughput by 0.319% on
H64 and 0.271% on H112 over [P19 `search`](../stencil/README.md).**
Keep the score initializer. Omitting it too lost 506 of the 533 H64
panel ticks saved and overflowed the diagnostic disk.

The next handler tells the caller whether to use the saved history
score **at the two points that read the flag**. On H64 the rule was
wrong on 267 actual moves but right on all 368,184 history reads.

[Plan](plan.md) · [counterexamples and trace hashes](report.json)
· [static pass](contracts22.py) · [native check](observe22.py)
· [machine plan](machine.md) · [measurements and failures](ledger.md)

## Where the unconditional rule fails

1. The picker tries a quiet move, writes its score and sets
   `have_hist`, then recognizes a duplicate. It retries **without**
   resetting the locals. The next call to the quiet handler runs
   out of moves.
2. The deferred-capture handler returns a move. It can also do so
   without ever visiting the quiet handler. The two paths have the
   same yielding handler, successor and move type but disagree on
   `have_hist`. Even retaining all three features fails.
3. Both actual reads of `have_hist` require a non-tactical move.
   Every deferred capture is tactical. At the reads, the successor
   alone suffices: `stage == &&P6_STG_QUIET`. The caller already
   holds that address. The score `m_hist` is written before every
   demanded read. For `is_bad_cap`, `stage == &&P6_STG_BAD_TACT`
   works on every nonempty yield.

The operator supplied the P6 idiom, the `is_tact` observation and
the type of the deferred list. The pass verifies the active mask
`0x8080`. It leaves the other lists unrestricted: even the quiet
generator can emit tactical underpromotions. It discovers the reset
flags, payload writes, transfers and enclosing conditions by declaration
identity in the 68000 Clang AST. Chess branches may go either way.
This is a projection of one fixed program; it is not a general C proof.

The fixed point reached 11 distinct handler / written-set states and
14 abstract nonempty outcomes. Independent simple-path expansion of
the same transitions agreed. Renaming the three locals and the
continuation preserved the analysis. Removing the tactical-list fact
or adding an unguarded read invalidated the history rule. The report
includes the conflicting abstract paths for both controls.

## Check against the actual search

The instrumented portable P6 dispatch matched all 16 submissions and
the full chronological hashes of the [P6 record](../regions/evidence/W64_s2-unroll-native.json),
including rejected candidates and the values of both flags. The two
history columns count reads in pruning and late-move reduction.

| Subset | Nonempty yields | Deferred | Stale history flag | Pruning | Reduction | Bad-capture test |
|:--|--:|--:|--:|--:|--:|--:|
| Ordinary | 498,395 | 12,022 | 65 | 25,242 | 83,014 | 9,736 |
| Late | 780,956 | 37,695 | 158 | 39,079 | 114,777 | 27,943 |
| Second | 439,316 | 28,599 | 44 | 31,064 | 75,008 | 30,021 |
| **Total** | **1,718,667** | **78,316** | **267** | **95,385** | **272,799** | **67,700** |

Both successor tests agreed on all 435,884 actual reads. The P19b
machine profile counted 1,835,940 clears at FP−450, matching the
number of picker exits on each subset, including empty exits. These
clears cost 44,062,560 clocks (356.124 panel ticks). This is a gross
price. Slot reuse, new comparisons and compiler allocation preclude
claiming that much saving.

The 267 stale flags are counterexamples to an optimizer assumption,
not bugs in the playing engine.

## What survived compilation

The [lowering](lower22.py) removes the flags only in the computed
dispatcher. It reuses the quiet test twice and compares the successor
to the deferred label once. It leaves the ordinary portable program
identical after preprocessing. Separate observations check the exact
order of the original P6 events and each consumer's flag and selected
score. See the [machine log](ledger.md) for the [linked checks](linked22.py),
including fresh register demand, and [interpreter cases](guest22.c).

| H64 variant | `ab_entry` bytes | Production / diagnostic bytes | Stock panel ticks | Saved vs P19 |
|:--|--:|--:|--:|--:|
| P19 `search` | 10,040 | 156,896 / 157,108 | 142,672 | — |
| `flags` | 10,034 | 156,899 / 157,111 | **142,139** | **533** |
| `payload` | 10,382 on test disk | volume full / — | — | — |
| `joint` | 10,280 | 157,124 / volume full | 142,645 | 27 |

Only `flags` passed the [screen](evidence/choice.json). `payload`
compiled and passed its guest challenge but could not be installed
with the book. `joint` also lost 42 ticks on ordinary. Keep the
permission to delete a provably unnecessary initializer separate
from the decision to exercise it. This is a deterministic result
within the operator's grammar and type assumptions.

## Stock Max Plus qualification

Freeze `flags` on H64 and transfer the [same source change](evidence/W112_s2-loop-flags.patch)
to H112. The [decisions](evidence/selection.json) require at least
0.2% fewer ticks and a strict win on each timed subset, on both
panel and full. Throughput uses `old ticks / new ticks − 1`.

| Width / arm | Panel | Ordinary | Late | Second | Full | Throughput vs P19 |
|:--|--:|--:|--:|--:|--:|--:|
| H64 P19 | 142,672 | 632,145 | 848,835 | 680,625 | 2,161,605 | — |
| [H64 flags](evidence/W64_s2-unroll-flags.json) | 142,139 | 630,513 | 845,626 | 678,597 | **2,154,736** | **+0.31879%** |
| H112 P19 | 164,241 | 741,093 | 976,710 | 798,621 | 2,516,424 | — |
| [H112 flags](evidence/W112_s2-loop-flags.json) | 163,761 | 739,461 | 973,564 | 796,588 | **2,509,613** | **+0.27140%** |

Both builds matched the six within-width W2 submission hashes
(299 searches). The three timed subsets comprised 20,464,839 /
20,465,055 nodes. The 51 interpreter searches, 11 host and three
guest perfts, installed tables, 2 MiB TT and 256 KiB evaluation
cache passed. See the [log](ledger.md#qualification) for capacity.

[P20 + P21](../combined/README.md) was faster by 15,503 / 15,595
full ticks. Both experiments started from P19. The measured flag
edit targets `engine/search.c`; its gain on the combined build is
unknown.

## Replay and laboratory notes

The host-target unity parse failed board offset assertions. Parsing
`search.c` alone missed unity-only declarations. Targeting `m68k`
with two-byte struct packing and a temporary empty glibc stubs header
let Clang parse the whole unity source without linking. The first
projection expected only a mask literal; the actual expression also
compares to zero. The first renaming check treated a sorted written
set as an ordered path. Check the full comparison and sort the renamed
sets, preserving path order. The native check peaked at 63.0°C.

From the repository root, with the [P2 prerequisites](../paths/README.md#reproduction)
and Clang:

```bash
powerprofilesctl launch -p power-saver -r P22 -- nice -n 15 \
  /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
  heracles/soft/yields/check22.py
```

The command regenerates the static and native results and compares
them to `report.json`, SHA-256
`c8158748a299bde95754961e5db204c98873e59da2ea971b45d1995a66682e18`.

For the [machine archive](evidence/hashes.json) use the same environment:

```bash
p22() {
  powerprofilesctl launch -p power-saver -r P22 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/yields/$1" "${@:2}"
}
p22 seal22.py
p22 seal22.py rebuild
p22 restore_yields.py W64_s2-unroll flags heracles/build/soft/yields/new64
p22 restore_yields.py W112_s2-loop flags heracles/build/soft/yields/new112
```

The first command checks the protocol, replays the target projection
and native comparisons, regenerates each diff, and rechecks the
recorded fit failures and timing decisions. The second uses independent
`python3 -SB` source extractions to rebuild qualifiers under
`heracles/build/soft/yields/restored/`. It verifies the UCI, application,
caller and kernel certificates and entire disk after restoring the five
HFS dates. The last two commands extract the separate P22 sources
into fresh directories. [play22.py](play22.py) records the original
measurement procedure.

[Replay and both independent rebuilds passed](ledger.md#archive-and-independent-rebuilds).

| Disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-flags.dsk` | `4ce131531b9259aed30ec3815abb2d8a037f6ee9e028520783a7f73c1f934b6f` |
| `W112_s2-loop-flags.dsk` | `216a0241e6475adeb4f129ceb04ea042127a885f2bea572490340eb23655582e` |
