# Borrow gate · exploratory evidence for round-table entry 9

This records a **pre-proposal feasibility check**, 19 December 2026, not a
pre-registered training or game experiment. The question was whether an
existing X01 lookup can express a different neuron interaction without
another instruction, and whether a restricted architecture search fits on
the laptop. No labels, training, player selection, guest timing or new games.

## What was checked

[D31](../../../discovery/pilot/lanes.md) corrects the packed high word's
borrow when the low lane is negative. On that particular indexed load,
`1 ≤ h ≤ 127`, the index is `4h−1`, and the permitted high-column byte
offsets are `2,6,…,510`. Of 256 signed displacements only `+3` and `−1`
stay in that column throughout. The latter reads the previous entry.
High zero is skipped on this path; a high value of 128 or more still
saturates at 127 after subtracting one. The intended new function uses
**raw** signed lanes, then clips. Clipped addresses alone lose information.

[Probe](borrow.py) · [X01 export](../../../discovery/release32/transplant.py)
· [M7 panel](../resolution/panel.py) · [integer decoder](../../../trials/integer.py).
The probe interpreted copies of the linked pair blocks, changing only the
displacement in memory. It found 24 blocks, five distinct. For each, eight
low values × 133 high values gave **5,320** paired checks of paths and
nonzero lookup addresses across the five programs. All passed. This is
sampled coverage; a real port still needs the [full D32 checks](../../../discovery/pilot/joint.md).

## Recorded observations

The original addresses and raw scores agreed with the X01 host extractor
on all 1,280 exposed M7 forecast positions. Each pair's switch is shared
across both views and all phases. The second row simulates swapping the
two roles in every pair with their weights; it does not time a new layout.

| Frozen weights | Changed high codes / 61,440, all on | Changed integer cp scores / 1,280 | All-on RMS cp after shift | Maximum RMS cp over all masks before shift | Summary + scan (s) |
|---|---:|---:|---:|---:|---:|
| X01 order | 2,076 | 503 | 1.1208 | 1.0803 | 0.1726 |
| Reversed within pairs | 38,156 | 1,029 | 2.1365 | 2.2272 | 0.1729 |

The timed part starts with cached per-position deltas in sixteenths of
a centipawn. With zero residual the objective is **squared movement from
X01**. The exact ranges were 0–382,428 and 0–1,625,397 squared table units.
Three groups of eight bits let each within-group and between-group term
be tabulated once; the scan sums them for all 2²⁴ masks. Both extrema
were checked by direct accumulation. The maximum excludes final `>> 4`
rounding, so it need not exceed the rounded all-on RMS. Single timings
include the quadratic summary (0.0144 / 0.0129 s), excluding extraction,
interpretation and process startup. They do not price fitting a new net.

## Replay

From the repository root, with the archived X01 build in the sibling
`heracles-exact` worktree and the research Python:

```sh
/home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py heracles/review/measurement/architecture/borrow.py
```

Original single-slot guard log `heracles-recursive-job-1663102.scope.tsv`,
22:28:20–29 NZDT, peak 66.2 °C. The [script](borrow.py) is archived with its
invocation line updated. Input SHA-256s recorded at handoff (`X` =
`/home/corban/heracles-exact/heracles/build/exact/X01`):

```text
9b59fec2941113b9f0c4f7a8dcbaa4ddf8f23c54441c5996e24e858ecf15f51f  X/heracles/build/cmake/Heracles.code.bin.gdb
dfad66ca63d5aa88224ff1dc1b645621e47f9803f0c2b10b53daba72613d6234  X/heracles/engine/nnue_data.h
7339fbf7ecf57fd4b400c65969807313585ec12c3c68c84e4d87eb2ebe6f36b4  X/features
7a366d5530921ea854088fc6bfe3ee5f65d0c7602e9cec24ea496bb80516bf58  heracles/trials/integer.py
a12b9d7604663dde2174e5fcf9527c01345f535b349ef11fe52e7a74c7ca3ea7  heracles/review/measurement/resolution/panel.json.gz
```
