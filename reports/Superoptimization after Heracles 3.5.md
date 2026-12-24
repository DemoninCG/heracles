# Where superoptimization still helps Heracles

**23 December 2026 · Macintosh Plus, 4 MiB, 800 KiB boot disk**

**Recommendation: keep the 68000 tools and fund one small, chess-specific experiment. I would leave the general superoptimizer project paused.** The strongest case is the neural evaluator, where one choice of data layout changes the cost of many thousands of instructions. The separate project also gives Heracles a useful way to check assembly changes made by hand.

I tried that transfer on the current engine. The sibling project's pointer optimizer found a redundant table advance in eight copies of the neural readout. After translating the result back to one source macro, I measured **+0.067% whole-engine throughput**, with 32 fewer bytes of expanded code. The gain survived a change to the caller. That's worth keeping if the macro is still in use. It's also a useful indication of what polishing individual instructions buys at this stage.

## Which engine I measured

The active source is a separate Git repository under `heracles/build/fast35/work`, ahead of both the default `heracles/engine/` tree and the [3.6 release plan](../heracles/review/measurement/v36/plan.md). I pinned `b7064c7` and checked transfer to `aba22fc` and the parallel `fast35/astra` evaluator branch `c95a561` as work continued. These are development builds. The figures below are Max Plus guest ticks for 248 timed searches; 51 additional searches check special cases.

| Engine | Main ticks | What changed |
|---|---:|---|
| [Frozen 3.5](../heracles/review/measurement/v35/final/README.md) | 2,456,697 | H112, tempo, search retuning, RAM allocation, earlier superoptimization work |
| `x36` | 2,350,135 | Exact speed patch and `MULS.W` |
| `x36_egoff` | 2,330,755 | Removes endgame scaling; **changes play** |
| `b7064c7` | 1,531,582 | Assembly search core, revised move generation and NNUE; same fixed-work answers as `x36_egoff` |
| `aba22fc` | 1,530,270 | Smaller saves around `evaluate` |
| `c95a561` | 1,517,305 | Separate evaluator branch: new store policy and three bounded subtotals |

The relevant advance is **+52.18% throughput from `x36_egoff` to `b7064c7`** on these searches. The [exact-speed record](../docs/AGENT_DISCUSSION_EXACT_SPEED.md) and `mac/core68k.S` explain why. Zero-window search runs in a dedicated assembly core. The board base, ply record and alpha have assigned registers. Make, rollback, tactical generation and evaluation cooperate across those boundaries. The evaluator can skip writing a quiet leaf's accumulator and replay it later. A generic optimizer would need to know *why a later reader can reconstruct the omitted state*.

## What the earlier Heracles work established

The [H112 progression](../heracles/soft/README.md) from 2,896,556 to 2,494,018 ticks gave **+16.14%** over the original W2 build, or **+12.21%** over the version selected for 3.4. That work is already in 3.5. People chose the problems, supplied invariants and designed the alternatives. The automatic part was particularly effective at choosing among them.

* [P4](../heracles/soft/tiles/README.md) used bounds from the actual weights to decide which lanes could carry a pre-scaled table offset. [P6](../heracles/soft/regions/README.md) changed how move generation resumes. [P8](../heracles/soft/ports/README.md) changed how callers deliver arguments. The H112 gains were **1.565%, 1.983% and 1.667%** against their respective controls. They overlap.
* [N1's automatic mask search](../heracles/soft/next/README.md#replacing-expensive-operations) installed 68 disjoint H112 edits for **0.0661% fewer panel ticks**. The [Lasso experiments](../heracles/soft/lasso/README.md) gained 0.660% on H112 beyond both deterministic controls together; [P3](../heracles/soft/contracts/README.md) didn't establish a comparable advantage for model proposals.

The 3.5 match against 3.3 included evaluation and search changes. Its Elo gain cannot be credited to speed alone. Likewise the pilot below establishes no Elo gain.

## What the separate project added

I re-tabulated the [official open results](../../superoptimization/scoreboard/official/open/) at sibling revision `f6cc92a`. The strongest pipeline, **Treaty**, improved 53 of 56 programs. Its geometric mean speedup was 1.12946×; the size-penalized score was 1.12059×. That score divides speedup by the growth factor when the image grows. For Heracles, compressed floppy usage, expanded RAM and guest ticks need separate accounting.

| Official open subset | Programs | Geometric mean speedup | Median speedup |
|---|---:|---:|---:|
| Excluding four fixtures | 52 | 1.1015× | 1.0333× |
| Expert assembly | 17 | 1.0858× | 1.0368× |
| Expert assembly excluding compression | 8 | 1.0492× | 1.0093× |

Nine expert programs involve compression. The last row illustrates sensitivity to workload mix; eight non-chess programs make a poor forecast. The operators were developed against the open set, some programs share a family, and the blind and sealed tiers were never scored. Acceptance was by testing. The [current state](../../superoptimization/STATE.md) also records a C calling-convention defect: the referee demands preservation of D2 where Retro68 uses it as scratch.

**There are two actual Heracles benchmarks.** Both are archived C compiled at `-O2` (source revision `5f575b1`), unlike today's assembly. The results give a more useful comparison than the overall score:

| Guest cycles, lower is better | Original | Reconstructed Heracles optimizer | Atlas | Treaty |
|---|---:|---:|---:|---:|
| [Move generation](../../superoptimization/benchmarks/open/heracles/movegen/benchmark.json) | 199,192 | 199,192 | 195,332 | 195,204 (+2.04% speed) |
| [SEE and attacks](../../superoptimization/benchmarks/open/heracles/see_attacks/benchmark.json) | 94,128 | 94,044 | 93,744 | 93,676 (+0.48% speed) |

Atlas had already captured most of both gains. The [reconstruction](../../superoptimization/methods/heracles/README.md) contains the reusable instruction search; it lacks the chess-specific generators that drove the earlier 16%. The last Accord register pass alone tied the original on both chess tasks.

Three findings from the additional research affect how I would work:

1. **Let neighboring regions agree on how to pass values.** In the [matched register comparison](../../superoptimization/log/2026-12-22-controls.md), allowing register names to change across joins won 11 times, lost zero and tied 45. The aggregate score moved only from 1.000639 to 1.002642. Balanced recursion, a linear fold and exact flat dynamic programming produced identical cycles and bytes on every program. Start with the simplest flat solver.
2. **Keep alternatives that leave different work for the next region.** A locally slower pointer update can avoid a later repair. A shared helper already paid for can make another specialization affordable. [Market](../../superoptimization/log/2026-12-22-market.md), [Rig](../../superoptimization/log/2026-12-22-rig.md) and the [closing experiments](../../superoptimization/log/2026-12-22-era1-close.md) show cases where ranking by current bytes and cycles loses. Reprice the surrounding code after combining changes. The large Treaty score also reflects many new operators; it doesn't isolate the benefit of softer boundaries.
3. **Reuse the checker selectively.** [Forge68](../../superoptimization/forge68/README.md) models register widths, flags, address updates and private big-endian RAM. [Spindle](../../superoptimization/methods/era1/spindle.py) adds an inductive check for simple counted loops. Branching search, recursive calls, devices, interrupts and cache semantics still need separate reasoning. The planned whole-program AI proof system was never implemented.

## A transfer test on the live assembly

I rebuilt `b7064c7`, reproduced the existing ELF byte for byte, then profiled **all 20,455,454 timed counts** with the instrumented Max Plus interpreter. The profile averaged 9,260 guest cycles/count. Forge68 decoded executed addresses covering 99.05% of the cycles. Using the sibling project's [instruction categories](../../superoptimization/methods/era1/regions.py):

| Share of all cycles | What it measures |
|---:|---|
| 54.88% | Instructions accessing memory, excluding transfers of control and fixed instructions |
| 25.77% | Control transfers |
| 16.76% | Eligible register operations, including some address calculations |
| 8.52% | Subset of the previous row in runs of at least two eligible instructions |
| 0.27% | `MULS` and `MULU` combined, across categories |

It took **7,500** executed `CODE 2` addresses to cover 90% of total cycles. The sibling [diagnostic](../../superoptimization/log/2026-12-22-direction.md) found a median of 46 and maximum of 709 on its shorter open profiles. `n1_sync_regs` alone occupies 24,736 bytes, versus 6,728 bytes for the largest open image. The repeated source macros are a much smaller search problem than their expansions.

I ran the [Accord and Debate](../../superoptimization/methods/era1/accord.py) register and pointer searches on observed straight-line spans, keeping all registers and flags live on exit. I split at known entries, transfers, gaps, changed execution counts and unsupported boundaries. This deliberately limits liveness analysis; observed spans can also miss unexecuted entries. **These are opportunity estimates for two passes, not a whole-platform Treaty run or an upper bound.**

* Register renaming found one saving worth 0.0012 cycles/count. Pointer search found 20 across 1,105 tracks worth **7.33 cycles/count (0.079%)** before linking. Forcing the original representation at each join found zero in both searches.
* Eight expansions of the same macro explained **5.99 cycles/count**. `NN_LANE` advanced A1 by 1,024 bytes at the end of the dense lanes. `NN_COLD` advanced it another 2,048 before testing a sparse group. The intervening work never uses A1. One `LEA 3072(A1),A1` preserves the flags and leaves the original 2,048-byte rollback correct. The solver identified the edits; I hand-translated them to the [experimental macro patch](../research_notes/nnue-cursor-b7064c7.patch).

| Max Plus JIT, `b7064c7` | Control | Patched | Ticks saved |
|---|---:|---:|---:|
| Ordinary | 473,189 | 472,862 | 327 |
| Late | 561,199 | 560,854 | 345 |
| Second | 497,194 | 496,838 | 356 |
| **Total** | **1,531,582** | **1,530,554** | **1,028** |

The model predicted 990 ticks. Throughput went from **801.35 to 801.88 counts/s**. Of the 248 timed searches, 231 sped up, 17 tied and none slowed. The interpreter also improved (archived uninstrumented control 1,531,552 → 1,530,610).

The same patch saved **999 ticks** on each of two further builds: `aba22fc` (1,530,270 → 1,529,271) and `c95a561` (1,517,305 → 1,516,306). Both matched all 299 JIT results and retained their original disk free space. The latter changes the readout itself, so this is useful evidence that the saving composes. The searches are the same across builds. I haven't tested later combinations with the parallel search-core changes.

For `b7064c7` I checked that all eight linked replacements matched the generated bytes. Spindle's straight-line checker established identical registers, flags, memory and ordered accesses on normal execution of each span. Both emulator cores matched all 299 reference moves, scores, depths and counts and passed three guest perfts. All 299 post-search 512 KiB evaluation-cache snapshots matched on JIT. Expanded `CODE 2` shrank 32 bytes; HFS free space stayed 14,336 bytes. These checks don't prove the entire engine, cache write order or physical Mac timing. The patch remains outside the engine.

## Where to spend the next experiment

**First choice: optimize the H112 readout as a generator.** `n1_sync_regs` took **35.30%** of all cycles. A 2.8% reduction inside it would buy about 1% throughput overall. Use the strongest contemporary hand-written macro as the control. Search lane pairing, sparse groups, sign-test order and partial-sum placement together. Reuse the [weight bounds](../heracles/soft/tiles/README.md) and check packed borrow, clipping, address alignment and every bucket and perspective. Use real search traces to price alternatives, never to justify arithmetic safety.

One reason to combine these choices: the `b7064c7` profile has 19.91 `ADDA.W` table additions to A3 per count. Saving four clocks on every one would buy at most **80 cycles/count (0.86% of time)** before register pressure or folding partial sums. [The current team](../docs/AGENT_DISCUSSION_EXACT_SPEED.md) found that a pure word-sum implementation needed 13 groups per view. Their `c95a561` already routes 15 pairs directly to the long sum and uses three bounded subtotals for the rest. The new question is whether **re-pairing and reordering the lanes together with choosing those groups** can beat this hand solution after charging for extra active lanes, tests, loads and folds. Reprofile first: the original 80 cycles are no longer available in full.

**Second choice: choose when to store or reconstruct an accumulator.** Price store, skip, two-edge replay and shared fallback variants over *whole descendant traces*, including second and later children. Charge a specialized body once and validate the actual compressed build. This can remove memory traffic altogether. Keep dirty flags, pawn keys, mirrored views, undo and the evaluation-cache write behavior explicit. The current team is already exploring these cases; the extra contribution would be systematic selection and checking.

**Decision rule I would use:** allow one bounded experiment. Require a modelled path to at least 1% whole-engine throughput (about 92 cycles/count) before building substantial tooling. Keep simple, checked savings opportunistically. Continue investing in a generator only if it beats the best hand version by at least 0.25% overall on fresh positions, improves all three timing subsets, survives interpreter and cache checks, and preserves disk, boot, heap and stack margins. Otherwise put the effort back into chess strength. At the project's provisional [two self-play Elo per 1% speed](../heracles/review/measurement/v36/plan.md) exchange rate, even 1% is modest. Only timed games can establish playing strength.

### Reproduction

From the Heracles root, with the local speed lab, Retro68 image, System 6 base and sibling checkouts available. Use a temporary clone because the development tree is active. The [analysis script](../research_notes/superopt_transfer.py) reads only the official open score records and the supplied local profile and executables. The last command checks final cache contents.

```bash
lab=heracles/review/measurement/v35/speed
fast=heracles/build/fast35
py=../chessmaster/.venv/bin/python
d=$(mktemp -d /tmp/opencode/heracles-transfer.XXXXXXXX)
git clone --no-hardlinks "$fast/work" "$d/src"
git -C "$d/src" checkout --detach b7064c7eb37c1e2d05aae6ce63b5398a3e4375ab
FAST_TREE="$d/src" "$py" -B "$lab/build.py" "$d/control" --bench all -j 3
"$py" -B "$lab/prof.py" run "$d/control/mac.dsk" "$d/control/mac.elf" "$d/profile.json" --step 1 -j 3
git -C "$d/src" apply "$PWD/research_notes/nnue-cursor-b7064c7.patch"
FAST_TREE="$d/src" "$py" -B "$lab/build.py" "$d/fold" --bench all -j 3
../superoptimization/.venv/bin/python -B research_notes/superopt_transfer.py "$d/profile.json" "$d/control/mac.elf" "$d/fold/mac.elf"
"$py" -B "$lab/lab.py" bench "$d/fold/mac.dsk" --suite all --core interp -j 3
"$py" -B "$fast/out/astra-checks/cache.py" "$d/control" "$d/fold"
```
