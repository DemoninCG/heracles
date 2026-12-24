# P1 · A faster lane order on the same network

[Plan](plan.md) · [pilot](README.md) · [S3 baselines](../../../../soft/README.md#width-transfer-and-costs)
· [W3 width study](../../w2/extension.md)

**[Select rematching on both widths.](evidence/decision.json)** On Max
Plus it raised whole-search throughput **1.417% at H64** and **1.154%
at H112** over S3. Every timed suite improved, every evaluated score and
submission matched, and no extra disk or heap space was needed.
[Compiler handoff](#compiler-handoff) · [Reproduction](#reproduction-on-the-research-laptop)

## Measured on Max Plus

Each row times 56 ordinary, 96 late and 96 second searches at fixed work.
The 51 special searches are correctness checks only. The independent S3
rebuilds reproduced the original ticks exactly. Savings use the original
ticks as denominator; throughput gains use the new ticks.

| Width and order | Ordinary | Late | Second | Total ticks | Fewer ticks | Counts/s | Throughput gain |
|:--|--:|--:|--:|--:|--:|--:|--:|
| [H64 original](evidence/W64_s2-unroll-identity.json) | 719,075 | 970,247 | 774,453 | 2,463,775 | — | 498.4 | — |
| [H64 orient](evidence/W64_s2-unroll-orient.json) | 714,163 | 966,822 | 769,465 | 2,450,450 | 0.541% | 501.1 | +0.544% |
| [H64 match](evidence/W64_s2-unroll-match.json) | 706,164 | 961,512 | 761,683 | **2,429,359** | **1.397%** | **505.4** | **+1.417%** |
| [H112 original](evidence/W112_s2-loop-identity.json) | 848,351 | 1,109,286 | 912,694 | 2,870,331 | — | 427.8 | — |
| [H112 orient](evidence/W112_s2-loop-orient.json) | 840,985 | 1,104,667 | 905,110 | 2,850,762 | 0.682% | 430.7 | +0.686% |
| [H112 match](evidence/W112_s2-loop-match.json) | 835,666 | 1,101,695 | 900,220 | **2,837,581** | **1.141%** | **432.7** | **+1.154%** |

Re-pairing in addition to orientation saved 21,091 ticks at H64 and
13,181 at H112. The full savings were 34,416 and 32,750 ticks, close
to the predictions of 34,038 and 32,373. The smallest improvement for
either winner was H112 late (0.684%), well clear of a one-tick effect.

Measured against the [original W2 H64](../../w2/evidence/W64_s2-unroll.json)
and [W3 H112](../../w2/evidence/W112_s2-loop.json) totals, **S3 plus P1**
increased throughput **2.479% / 2.078%** respectively, using identical
20,464,839 / 20,465,055 counts. These ratios include S3 once.
[H112 won the W3 clock match](../../w2/extension.md#h112-vs-h64--cyclic-402)
on the original disk. The [N1 integration build](../../../../soft/next/README.md#measured-player-results)
includes the new lane order. A clocked game can stop at a different
node and submit a different move, so its strength needs a fresh test.

## What the layout changes

The Plus reads a pair of signed activations from a single long word.
The same two numbers can take different times depending on their order:
with an active unsaturated low lane and negative high lane the existing
`2:84` body takes 60 nominal clocks. Swapping them costs 86. Two active
unsaturated lanes cost 118; two negative lanes cost 50. This makes it
profitable both to put frequently active neurons low and to change
which neurons share a word.

[Export](layout.py) just rearranges the already compressed planes,
including their Rice parameters, and the matching biases and weights
in all eight output buckets for both views. There is no shuffle during
play. Each permutation belongs to one trained model. `order[j]` is
the old neuron used at new index `j`, `inverse[i]` its opposite.
Even indices are low. Matching ties use one bonus bit per sorted edge,
below the least significant bit of the integer clock cost.

## Before guest timing

[Fit and predict](fit.py) on the exact S3 restores. All 192 design
roots were distinct, 47 had ≤16 pieces, and none matched a scoring
root or W3 clock start. The original probes and observers agreed on
all traces. NetworkX's blossom and a separate integer program agreed
on the minimum clock totals. Both permutations were sealed before
collecting the scoring activations. The three scoring suites are
exposed engineering benchmarks.

| Fit | Evaluations | Pairs flipped by orientation | Pairs replaced by matching | Modeled body savings, orient / match |
|:--|--:|--:|--:|--:|
| [H64](evidence/W64_s2-unroll-fit.json) | 3,869,566 | 15/32 | 32/32 | 5.185% / 13.118% |
| [H112](evidence/W112_s2-loop-fit.json) | 3,828,291 | 24/56 | 55/56 | 4.922% / 8.080% |

| Scoring suites | Evaluations | Pair clocks/eval: original → orient → match | Low alone positive: original → match | Projected whole-search tick saving, orient / match |
|:--|--:|--:|--:|--:|
| [H64](evidence/W64_s2-unroll-predict.json) | 7,806,828 | 4,525.9 → 4,315.1 → 3,986.4 | 21.62% → 55.45% | 0.540% / 1.382% |
| [H112](evidence/W112_s2-loop-predict.json) | 7,802,252 | 6,954.4 → 6,647.0 → 6,441.0 | 24.80% → 42.87% | 0.675% / 1.128% |

The pilot projected 728 / 719 fewer clocks per evaluation on opening
positions. Here the model saved 539 / 513. The late suite contributed
only 396 / 343 per evaluation. Both variants qualified for timing on
both widths. The prediction divides summed savings by 123,728 clocks
per guest tick and the S3 baseline ticks. No speed is credited for
setup, control flow outside the pair body or accumulator updates.

## Disk isolation

The [private rebuilds](assemble.py) reproduced both S3 disk hashes.
On each new disk, [replace exactly three arrays](audit.py) in place
with their original bytes: `NNUE_L0_COMP`, `NNUE_B0` and `NNUE_W1`.
The entire 819,200-byte result equals the S3 control. The installed
68000 readout contains 32 copies of the 70-byte body on H64 and four
on H112. All five neural assembly routines and the entire linked
`.code00002` section also matched within each width.

| Width | Disk bytes changed, orient / match | Resource bytes, all orders | Free disk bytes, all orders |
|:--|--:|--:|--:|
| H64 | 16,771 / 34,343 | 154,506 | 2,560 |
| H112 | 27,646 / 64,829 | 155,526 | 1,536 |

## Exactness and memory

[Guest qualification](run_pairs.py) read back every installed table
byte and compared it to both the C build and an [independent Rice and
integer reconstruction](../../w2/table_audit.py). To undo the permutation,
read each signed low word, add one to the signed high word if low is
negative, invert the lane map, then repack. Do the same inverse on the
interleaved lookup tables for all 128 levels, both roles and eight phases.
The original table hashes are recovered exactly.

| All orders | Installed bytes | Lane bound | Score bound (cp) | Free heap | Min. untouched stack | TT ready by tick, both cores |
|:--|--:|--:|--:|--:|--:|--:|
| H64 | 360,592 | 7,113 | 19,498 | 167,566 | 33,864 | 1,560 |
| H112 | 631,024 | 7,291 | 28,558 | 219,348 | 33,216 | 2,160 |

All six builds retained the 2 MiB TT and 256 KiB evaluation cache.
Both widths passed the first-screen and quiet-table checks, 11 host
and three Mac perfts, 299 JIT and 51 interpreter submissions per build.
The [move check](../../w2/bank.py) verified all 768 direct pointers.
H64 rebuilt all 2,168 stored differences: 2,168 forward and 1,932
reverse uses, 3,472 direct and 44 promotion paths. H112 used direct
arithmetic for all 7,616 paths.

The [post-export observer](visits.h) also compared the entire ordered
stream of 7,806,828 H64 and 7,802,252 H112 evaluation scores on the
three timed suites with the corresponding original, byte for byte.
Its per-pair counts summed to the pre-timing predictions in every bin.

## Compiler handoff

Use the selected order on **both** sides of any later neural code test.
The only source difference from each frozen S3 tree is
`heracles/engine/nnue_data_v33.h`. The reports include all source,
UCI, installed routine and resource-fork SHA-256s. `linked.pair_body`
is the exact hex string for D32 `2:84`. In the fit records use
`arms.match.order` and `arms.match.inverse`. In the visit records
`suites.<suite>.pairs[j]` gives all 16 bins for packed slot `j`,
combined across both views in the **new** order.

| Player | Report, hashes and code | Lane maps | Path counts |
|:--|:--|:--|:--|
| `W64_s2-unroll` | [H64](evidence/W64_s2-unroll-match.json) | [H64](evidence/W64_s2-unroll-fit.json) | [H64](evidence/W64_s2-unroll-match-visits.json) |
| `W112_s2-loop` | [H112](evidence/W112_s2-loop-match.json) | [H112](evidence/W112_s2-loop-fit.json) | [H112](evidence/W112_s2-loop-match-visits.json) |

| SHA-256 | H64 | H112 |
|:--|:--|:--|
| Disk | `240d61f21ba4fce21566d9cf43694c750a2174a0f78889cdd221110bc21f1791` | `115c56f1d961314dd5028bb62d131b70708974a8a19235a69fb4d8e87fd0c8b0` |
| Header | `9aa03b2761cdc3086586a0ed287bbe032b92b99837495297120d3f18b9a764f0` | `bf5c3767e83f63335d123f40d364df1d650d83c94680236927ff12341e188f44` |

From the repository root, use empty destinations. These restores need
only Git, Python 3.12+, the evidence and the release revision in Git.

```bash
p=heracles/review/measurement/architecture/wide_pairs
python3 -B "$p/layout.py" W64_s2-unroll heracles/build/p1-h64
python3 -B "$p/layout.py" W112_s2-loop heracles/build/p1-h112
```

Use the printed flags with the [build instructions](../../w2/README.md#extracting-the-tested-source).
Fresh restores of both selections reproduced all 38 source files, the
UCI executable, the resource fork and the complete date-restored disk
byte for byte. The verified disk paths on the research laptop are
`heracles/build/wide_pairs/W64_s2-unroll.dsk` and
`heracles/build/wide_pairs/W112_s2-loop.dsk`.

## Reproduction on the research laptop

The [portable audit](audit.py) checks the frozen layouts against the
compressed fit counts, reconstructs each tested source tree and the
packed evaluation tables, and recomputes the decision from the path
counts and guest reports. It needs Python 3.12+, Git and the archived
base revision. Use `python3 -B heracles/review/measurement/architecture/wide_pairs/audit.py`.
Refitting, solving and running the guest require the full setup below.

Use the [W2 prerequisites](../../w2/README.md#reproduction-on-the-research-machine)
plus NetworkX 3.7, SciPy/HiGHS and POPCNT for fitting. Run from the
repository root. Artifacts under `heracles/build/wide_pairs/raw/` retain
the raw build dates. The measured disks use the original S3 dates at
the five [HFS timestamp offsets](../../v34/package.py).

```bash
p=heracles/review/measurement/architecture/wide_pairs
py=/home/corban/chessmaster/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
shared() {
  powerprofilesctl launch -p power-saver -r P1 -- "$py" -B \
    heracles/review/measurement/throughput/mguard.py 1200 \
    "heracles/build/wide-pairs-$1.tsv" "$py" -B "$p/$1.py"
}
serial() {
  powerprofilesctl launch -p power-saver -r P1 -- nice -n 15 "$py" -B \
    heracles/recursive/caller/guard.py "$p/assemble.py" "$@"
}
PYTHONPATH="$HOME/.local/lib/python3.12/site-packages" shared fit
serial
shared run_pairs
serial rebuild
python3 -B "$p/audit.py" --disks
```

The [observer](../../../../discovery/lanes.h) stores an upper triangular
`[width,width,4,4]` tensor of little-endian uint32 counts, diagonal
included, zeros below the diagonal ([H64](evidence/W64_s2-unroll-counts.gz),
[H112](evidence/W112_s2-loop-counts.gz)). Joint bins are low-major in
order `<0, 0, 1..127, >127` on each axis. The scalar path audit counts
neither, low, high, both, zero reads and saturations. Unlike the old
rotation, `2:84` reads low zero even when high is negative.
