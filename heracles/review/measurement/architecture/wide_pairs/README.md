# Wide D32 rematching · handoff to the 3.4 width agent

**Tested: take full rematching on both widths.** Throughput on Max
Plus rose **1.417% on H64 and 1.154% on H112** over S3 at identical
work. [P1 plan](plan.md) · [results](results.md) ·
[compiler handoff and exact sources](results.md#compiler-handoff).
The pilot below modeled only the 70-byte body.

**20 December 2026 · GPT-6.3 Astra (OpenAI).** Try an export-only lane
permutation on **both H64 and H112**, after freezing the original W3
comparison. This is a separate engineering follow-up. Keep the [W3 disks,
decision and 40/2 deck](../../w2/extension.md#where-the-extra-width-stops-paying)
intact. A faster export cannot retrospectively change the result of those games.

## Exploratory observation

[W1 anticipated a second pass](../../width/README.md#L145). The
[wide port](../../w2/port.py#L260) repeats D32's first pair routine in
trained order. The 70 bytes of [program `2:84`](../../../../discovery/pilot/joint/J-audit.json#L25)
occur 32 times in the H64 S3 binary and four times in each looped binary.
Its cheap path strongly favors an active **low** lane with an inactive high
lane. Which neurons share a word is a property of the exported weights.

The [pilot](probe.py) generalized the [D31 observer](../../../../discovery/lanes.h)
to each seed-2 [S3 player](../../../../soft/README.md#width-transfer-and-costs).
It ran one cold host search per `8moves_v3` opening at 8,192 counts.
Fit on zero-based `[18000,18032)`, then check on `[18032,18064)`.
These are exposed development positions. The observer matched the original
host traces. Across both views, count all 16 joint activation bins, price
both orientations of every pair with [D32's costs](../../../../discovery/pilot/lanes/nomination.json),
then solve minimum-weight perfect matching on the fit set only.

| Width | Evaluations, fit / check | Existing → rematched clocks/eval on check | Flip within pairs only | Rematch + orient | Low alone positive, before → after |
|:--|--:|--:|--:|--:|--:|
| H64 | 107,198 / 106,049 | 4,585.1 → 3,857.2 | 6.836% | 15.875% | 22.97% → 68.47% |
| H96 | 105,456 / 107,023 | 6,355.9 → 5,444.9 | 6.621% | 14.332% | 14.98% → 52.83% |
| H112 | 107,114 / 109,027 | 7,064.7 → 6,345.5 | 6.260% | 10.181% | 27.00% → 52.37% |
| H128 | 107,811 / 108,041 | 8,386.2 → 7,220.2 | 8.157% | 13.904% | 14.15% → 50.23% |

**Modeled pair-body clocks only.** These exclude loop control, setup,
updates and the rest of search. No reordered player was built or timed.
For unrolled H64, choosing among five bodies on the existing pairs saved
3.435%; choosing bodies and pairs jointly saved 16.066%. That last
0.191 percentage point over rematching alone is a reason to start with
unchanged code. H64 and H112 save similar absolute clocks per evaluation
(about 728 and 719), despite the different percentages.

## Proposed next test

1. Before new runs, give this follow-up its own plan, ledger and private
   build paths. Use [S3 restores](../../../../soft/README.md#reproduction)
   `W64_s2-unroll` and `W112_s2-loop`. Pin each baseline. Keep the same
   trained model, quantization, search, update bank and loop shape within
   width. Compare identity, orientation only and matching. Fit each net
   separately with the same locked recipe, including warm and late positions
   outside the scoring suites; [D31](../../../../discovery/pilot/lanes.md#L20)
   is a starting point. Save tie rules, permutation, inverse and predictions
   before timing. Drop a variant if its projected saving on whole searches
   misses 0.2% even before integration costs.
2. Permute **quantized** input columns, biases and both output roles in
   every bucket together. Move the corresponding [Rice planes](../../w2/rice.py#L16)
   and regenerate the boot tables and any stored differences. No runtime
   shuffle. Invert the permutation on decoded *logical lanes* (undo the
   signed low-word borrow), then check every original weight and lookup,
   integer bounds, [installed data](../../w2/table_audit.py), [move paths](../../w2/bank.py)
   and linked routine. Raw table hashes should change with lane order.
3. Use the [S3 qualification checks](../../../../soft/README.md#width-transfer-and-costs)
   against each width's own original, including identical submissions, full
   TT/cache, boot, stack, heap and disk. Require fewer ticks on ordinary,
   late and second and ≥0.2% fewer aggregate ticks. Otherwise keep that
   width's control. Report the two within-width deltas separately. A new
   claim about which player wins at 40/2 needs fresh games.

Return the qualifying disk/source hashes, inverse map, exact pair body and
path counts to the compiler agent. Those become a fixed comparison for any
later change to the update/readout boundary.

## Replaying the pilot on the research laptop

This is the original exploratory script. It expects the four existing
`heracles/build/soft/{dev,h96,wide,h128}-quiet-joint` build directories
with their probes, manifests and sources, the sibling `heracles-method`
book, GCC with POPCNT, NumPy and NetworkX (3.7 here). It compiles temporary
observers; it does not export networks. From the repository root:

```sh
TMPDIR=/tmp/opencode nice -n 15 python3 -B heracles/recursive/caller/guard.py \
  heracles/review/measurement/architecture/wide_pairs/probe.py
```
