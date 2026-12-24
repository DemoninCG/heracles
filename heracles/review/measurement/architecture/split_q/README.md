# Split Q · separate fast and slow NNUE accumulators

[3.5 idea](../../../../../docs/FUTURE_IDEAS.md#15-test-variable-width-nnue-in-quiescence)
· [3.4 control](../../v34/final/README.md) · [timing plan](plan.md)

**The 64+48 split recovered 2.94% throughput on Max Plus.** Shortening
only the Q readout recovered 0.93%. Both numbers include the cost of
separating static scores. The [timing experiment](#max-plus-experiment)
holds the neural scores equal; a trained fast head still has to earn
its place in games.

## Which work disappears?

The 3.4 player records the move when it pushes an accumulator slot. It
already skips neural updates on many branches: a TT cutoff, a material
guard, an evaluation-cache hit or the Q2 parent shortcut can avoid them.
Skipping only part of a readout still pays for every lane of every update
that does happen. The experiment makes **every neural request from
quiescence fast-only**, including principal-variation stand pat, recursive
visits and ply-limit evaluations. Main search still uses all 112 lanes.

The [host observer](observe.py) runs a real [second stack](banks.h)
beside the 3.4 control. The control drives the search and supplies the
original move deltas. The second stack has its own two arrays and validity
bits per perspective. It performs arithmetic on the requested packed
pairs only and checks every requested word against the original or a
fresh reconstruction. It rejects any Q access to its slow payload.
If a mirror change makes a forward update impossible it rebuilds just
that bank and perspective, then inverts moves back to the crossing.
Checks include promotions, en passant and the rook move on castling.
Null moves share the current slot. An unmade branch owes nothing.

Both runs reproduced all 299 control traces, including intermediate
iterations. The totals below use the 248 ordinary, late and second
searches: **20,465,055 counts**. Of 7,802,252 neural evaluations in the
control, 4,088,787 (52.41%) came from Q. A *fill* is one step or refresh
of one perspective, including work for ancestors. *Later needed* counts
only a slow fill for an already-fast slot on the same live path, not a
future visit to the position after unmaking it.

| Cache policy | Q fast fills | Later needed | Extra neural evaluations, net | Readout-only: update work | Split: update work | Split: readout lanes |
|:--|--:|--:|--:|--:|--:|--:|
| [Same cell](traffic.json) | 9,323,732 | 397,307 (4.26%) | 963,354 | +5.945% | −15.406% | −11.365% |
| [Q index XOR 32768](offset.json) | 9,216,653 | 400,778 (4.35%) | 818,474 | +4.556% | −16.541% | −12.847% |

Both policies keep 65,536 four-byte entries. The low tag bit is already
forced to one in 3.4. Use that for full scores, even tags for fast, and
bypass tag zero (empty). Q2 must use the same key as the rest of Q. The
XOR lets the two scores for one position coexist without partitioning the
table. It does not eliminate the cost of evaluating the other width:
the original cache had 717,257 main and 180,601 Q hits that now required
work. New hits offset some of these. A further 25,367 original hits
instead met Q2's shortcut on the cache miss.

Update work counts **logical 16-bit vector operands**. Each quiet
step costs four vectors (parent, from, to, destination), a capture five,
castling six; a refresh costs bias, one row per piece and destination.
For each counter compare `64 × fast + 48 × slow` to `112 × control`.
Readout-only would pay `112 × fast` for updates. Readout lane counts
include both views via a common factor of two. This ignores instruction
fetch, data-dependent lookup branches, fused reads, address setup,
metadata and temporary stores. An 80+32 projection on the XOR requests
saves only 9.51% of update operands and 5.07% of readout lanes.

## Implementation

[Install](install.py) into a temporary restore of the locked sources.
The guest uses the same 464-byte real-move slot as 3.4. In each view
`Acc_Fast[32]` and `Acc_Slow[24]` are distinct arrays of packed longs,
adjacent so the full-width ABI still works. The two views plus 16 bytes
of shared metadata occupy `2 × (128 + 96) + 16` bytes. The root starts
fully refreshed. The existing per-view dirty bytes encode clean (0),
both pending (1 step, 2 mirror), or only slow pending (4 step, 8 mirror).
The [mixed path](sync.h) catches up fast first, leaving a pending mirror
intact for slow. Each bank stops at its own closest usable ancestor.

The fast assembly walks four 32-byte chunks per view and skips the
remaining 96 bytes. It also skips the corresponding 24 lookup rows.
The fast-only and readout-only arms both retain [N1](../../../../soft/next/README.md#n--update-save-and-consume-each-accumulator-pair)
on eligible quiets. The latter also updates and stores the 24 unused
pairs per view. Main can still take the original H112 fused path with
a fully clean predecessor.

The evaluation cache stores static scores. The 2 MiB search TT stores
**search results**. A depth-zero Q bound cannot meet the positive-depth
TT cutoff test, but can still change the pruning estimate in `ab_entry`.
Main-only correction still starts from the full static evaluation; its
backed-up target can reflect Q. The width boundary therefore matters
even with perfectly separated static scores.

## Max Plus experiment

Measured on the 7.8336 MHz 68000, 4 MiB System 6 target. The 248 timed
searches incurred 20,464,839 counts in each row. All 299 submissions
matched the corresponding C host. The ordinary cache reproduced the
original [N1 H64 traces](../../../../soft/next/evidence/W64_s2-unroll-p1-joined.json).
The last three rows had identical host traces to each other, including
the interrupted iterations. [Recalculate](results.py).

| Q update / readout · cache | Ordinary ticks | Late | Second | Total | Counts/s | Throughput vs wide |
|:--|--:|--:|--:|--:|--:|--:|
| [112 / 112 · ordinary](guest/wide.json) | 829,744 | 1,112,770 | 895,515 | 2,838,029 | 432.66 | — |
| [112 / 112 · separate](guest/tagged.json) | 851,066 | 1,147,931 | 916,871 | 2,915,868 | 421.11 | −2.669% |
| [112 / 64 · separate](guest/read.json) | 819,877 | 1,109,117 | 882,877 | 2,811,871 | 436.68 | +0.930% |
| [64 / 64 · separate](guest/split.json) | 800,460 | 1,095,163 | 861,361 | **2,756,984** | **445.37** | **+2.940%** |

On the same tree, shortening the readout saved 103,997 ticks. Avoiding
slow updates saved another **54,887 ticks** (+1.991% throughput), with
a gain on every subset. The tagged cache cost 77,839 ticks against
ordinary. Net, the split saved 81,045 ticks, or 2.856% of baseline
time. Using the [F1 screening rule](../../v34/README.md#max-plus-cost),
`141 log₂(throughput ratio)`, the speed is worth **about 5.9 Elo**
versus 1.9 for readout-only. These are break-even estimates, not game
results. Different weights will also change the activation mix and tree.

The [timing fixture](time_q.py) pads the rematched, trained H64 seed 2
to 112 lanes at startup. The 48 added lanes copy real activations but
have zero output weights. Assembly still executes all the requested
updates, sign tests and lookups. This gives the two widths identical
scores and a realistic distribution of branches. It measures how much
time is available to pay for any loss of strength. It does not estimate
the accuracy of a jointly trained model.

The original cache and separate tags can give different searches even
with identical neural scores. For example, Q2 can return beta on what
used to be a hit. [Q3](../../v34/README.md#q3--why-do-so-many-submissions-change)
found that changing the size of a cutoff can change the eventual move.
Use the tagged, full-maintenance control to isolate the two savings on
the same tree and the ordinary wide control to assess the net effect.

### Did Q actually leave the slow data alone?

* [Mark the payloads](check_q.py) below the root and search to depth one
  from four positions with no checking root moves. On **both JIT and
  interpreter**, the three full-maintenance builds overwrote both banks.
  The two physically split builds changed only fast, including the
  second ply in a recapture line. [Guest memory results](guest/check.json).
* The [live-tail check](guest/witness.json) restores all 631,024 installed
  bytes of the actual H112 model. Its split C host and Mac matched the
  full-update, short-readout C reference on all 299 searches. This
  catches stale tails that a zero-weight fixture could hide. This
  correctness-only disk uses `-Os`; its resource fork is 150,459 bytes
  with 6,656 bytes free. Its untrained prefix has no strength result.
* The [host path test](paths.c) tried all skip/fast/full schedules on
  five lines covering both kings crossing the mirror, castling, captures,
  en passant, underpromotion and capture promotion. It also tested null
  moves and revisiting ancestors on unmake. All 328,347 comparisons
  against a full reconstruction passed across 13,689 schedules.
* All five disks booted with a 2 MiB TT, 256 KiB evaluation cache,
  68 × 464-byte accumulator stack and original stack reservation. The
  four timing disks had identical installed tables. Dropping the padded
  columns recovered the qualified H64 table hash. The split added 2,141
  resource bytes over the padded wide baseline; the original 3.4
  resource budget has only 677 spare bytes. A full-speed trained build
  must budget for the new code as well as the network.

## What to train if the speed is worth pursuing

Use a shared fast sum `F` and slow residual `S` over both perspectives.
Before endgame scaling, try `material + ((bias_q[phase] + F) >> 4)` in
Q and `material + ((bias_main[phase] + F + S) >> 4)` in main search.
The full output rounds **once**. This adds eight signed biases and
retains 448 KiB of lookup tables. A second independent eight-phase
64-lane head would need another 256 KiB, more than the locked engine's
217,606 free heap bytes. Train the fast sum to stand on its own. Do not
split P1 pairs across the boundary when rematching.

Compare the jointly trained network forced full against the original
H112 to isolate the training compromise. On the same trained weights
compare fast Q against forced full, measuring the change at fixed counts
before buying back time. Inspect cutoff reversals and stand-pat errors
on quiet and tactical positions separately. A fast Q score can become
the returned leaf value even when the root uses the full static head.
Only a trained, fitted and clock-tested disk can establish a gain.

## Reproduction

From the repository root on the [research machine](../../v34/README.md#reproduction-on-the-research-machine),
using the [Retro68 setup](../../../../soft/next/README.md#reproduction):

```bash
d=heracles/review/measurement/architecture/split_q
python3 -B "$d/observe.py" --summary
python3 -B "$d/results.py"
py=/home/corban/chessmaster/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
run() {
  powerprofilesctl launch -p power-saver -r 'Split Q experiment' -- nice -n 15 \
    "$py" -B heracles/recursive/caller/guard.py "$d/$1" "${@:2}"
}
run observe.py
run observe.py --offset
run time_q.py wide tagged read split witness
run check_q.py
```
