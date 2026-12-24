# Soft boundaries in Heracles search

[Plan and decision rules](plan.md) · [design handoff](../../research_notes/Soft-Boundary-Superoptimization.pdf)
· [round table §§9–10](../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#94-keep-a-pareto-frontier-at-each-scale-owners-suggestion)
· [W2 reference](../review/measurement/w2/README.md) · [W3](../review/measurement/w2/extension.md)

**Heracles 3.5 handoff:** [P20 `joint` + P21 `split`](combined/README.md#reproduce).
The complete H64 and H112 builds ran in **2,139,233** and
**2,494,018** ticks, **+16.378% / +16.140% throughput** over their
original W2 builds. Against the [N1 H112 engine locked for 3.4](../review/measurement/v34/final/README.md#what-is-frozen),
the gain is **+12.206%**. Both widths beat each parent on panel and
full. Use `restore_combined.py` with `W112_s2-loop` for the H112 source tree.
Independent rebuilds matched both disks. These are fixed-work measurements; the
[H112 game result](../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#18--openai-gpt-63-astra--2026-12-20--h112-wins-at-tournament-time-answers-1213-1617)
predates this optimization chain.

| Matched full suites, ticks | H64 | H112 |
|:--|--:|--:|
| Original W2 | 2,489,591 | 2,896,556 |
| [N1 `p1-joined`](next/README.md) · H112 selected for 3.4 | 2,418,912 | 2,798,430 |
| [P2a `local`](paths/README.md) · common control | 2,325,430 | 2,706,065 |
| [P19 `search`](stencil/README.md) | 2,161,605 | 2,516,424 |
| [P20 `joint`](streams/README.md) · quiet moves on P19 | 2,147,745 | 2,502,453 |
| [P21 `split`](filters/README.md) · tactical pawns on P19 | 2,153,100 | 2,507,985 |
| [P22 `flags`](yields/README.md) · picker on P19 | 2,154,736 | 2,509,613 |
| [P20 + P21](combined/evidence/selection.json) · measured together | **2,139,233** | **2,494,018** |

The six submission hashes covering 299 searches agree with W2 for
every row within each width. The join saved 8,512 / 8,435 full ticks
over the faster sibling P20, **+0.398% / +0.338%** throughput. The
H64 diagnostic image left 82 bytes, 32 fewer than the additive
estimate. Keep the width-specific startup and evaluator layouts.

**Optimizer results:** [P20](streams/README.md) found three loops
from their typed output and correctly ranked their individual changes.
Rewriting loops and stores beat changing only stores on H64. The
increment missed the H112 panel gate by 30 ticks. The generated
regions' prices were exact; the entire cost of grouping them relative
to adding savings came from surrounding compiler output.

[P19](stencil/README.md) derives scan bounds
from the board and can postpone computing a square until it is
needed. It beat conventional unrolling by **0.438% / 0.375%** but
missed the incremental gate over uniform finite scans. Its clock
model matched the executed region exactly in all three H64 programs.
[P21](filters/README.md) synthesized a test for removing an exit
from a specialized pawn loop. The player gained **0.395% / 0.336%**
over P19. It missed the incremental H64 gate over improved predicates
alone.

[P22](yields/README.md) recovered a move-picker flag at its two uses
even though the same rule failed on 267 yields. Replacing both flags
improved throughput **0.319% / 0.271%** over P19. Removing the history
initializer too lost 506 H64 panel ticks relative to `flags` and
overflowed the diagnostic disk. P22 was tested separately; the
integration reference contains P20 and P21.

[P13b–c](product/README.md#p13b--predicting-an-installed-fork)
predicted all 896 new installed sizes exactly and reduced 960 final
prices to eight under a fixed objective. [P14](portfolio/README.md)
priced two small menus completely on the stock emulator. Allocating
two additional screens per caller recovered 93.87% / 96.34% of the
available savings across tight byte budgets. [P15](groups/README.md)
automatically grouped six changes and recovered the full ranking
of 64 programs from 15 timings. [P16](overlap/README.md) recovered
another 64-way ranking with 28 timings when those groups overlapped,
beating every other grouping at that cost. The two models still
misclassified five and one close qualification decisions respectively.

[P17](probes/README.md) selected the compiler inputs too. Adaptive
queries saved one compile on the disjoint groups but lost on average
with overlap. Hidden prerequisites caused silent errors in all three
methods. [P18](permissions/README.md) required a positive witness
and recovered the exact enabling rules on 662 restricted challenges.
For two regions, collecting code is an edge-cover problem; estimating
additive costs needs a spanning forest. Reducing compiler queries
did not improve the accuracy of those estimates.

[P10 return routing](returns/README.md) and [P11 virtual occupancy](virtual/README.md)
each qualified over P8, but neither beat its simpler control by
the required margin. P13a integrates both on [P9](callers/README.md).
[P12](preserve/README.md) rejected cheaper save masks and found
54,893 uses of a supposedly disposable register after recompilation.

[P9](callers/README.md) combined P7c and P8, improving throughput
**5.477% / 5.738%** over P2a. Grouping choices within a caller beat
individual edge prices but tied the all-private default. Synthesizing
ordinary linkable objects from eight compiler outputs reproduced
all 64 compiler-built applications and installed disks.

[P8 private calling conventions](ports/README.md) improve throughput
**1.958% / 1.667%** over H64 P2a / H112 matched lean. The estimated
argument cost nominated the best tested individual in two tries.
Three changes saved 792 ticks more than predicted together; the
entire measured interaction came from the callers.

[P7 integration](compose/README.md) combines the P3, P4 and P6 choices.
`trio` improves throughput **3.867% / 4.352%** over P2a and **11.200% /
11.698%** over the original W2 players. Only the AB entry lost its
linked certificate on the second join. All times below are measured
on the named baselines; the percentages do not add.

[P6 resumable move generation](regions/README.md) raises fixed-work
throughput **2.325% / 1.983%** over H64 P2a / H112 matched lean.
Changing the continuation representation saved more in stack-frame
copies than in dispatch. Unpruned H112 did not fit. A private timing
table correction changed no tested panel rankings.

[P4 evaluator tiles](tiles/README.md) improve fixed-work throughput
**0.653% / 1.565%** over P2a at H64 / H112. Four columns share one
base pointer; the generator selects each lane's safe offset scale.
The uncompressed H112 version fits after startup pruning. Compression
frees another 24,517 bytes but adds only two ticks of savings.

Independently, [P3 entry contracts](contracts/README.md#reproduce) improve throughput
**0.843% / 0.714%** over P2a at H64 / H112. Two model proposals
passed without manual translation; neither beat the deterministic
contract controls by the required margin. [P5](shared/README.md)
extends the exact shared-code solver to different caller preferences,
but its new calls cost more than they could save.

The [P2a `local` players](paths/README.md#reproduction) are the common
input to these studies.
The move picker adds **1.703% / 1.449%** throughput over Lasso, bringing
the total over the original W2 measurements to **7.059% / 7.039%**.
The more general `dual` also qualified and was within one tick of
the incremental decision boundary at H112. [Results, shared code
and byte budgets](paths/README.md).

The [L1 + L2 integration candidates](lasso/README.md#source-extraction)
are P2's parents.
AI-assisted changes to attack detection and rollback raised throughput
**2.278% on H64 and 1.936% on H112** above N1, or **0.774% and 0.660%**
above the two deterministic controls together. The combined H112 disk
uses its last allocation block. [Full results and attribution](lasso/README.md#full-suites)
· [proposals and failures](lasso/ledger.md).

[N1](next/README.md#measured-player-results) is the parent of both builds.
On top of S3 and the independently rematched P1 layouts, tactical
scoring and update/readout fusion added **0.432% on H64** (tactical
only) and **1.399% on H112**. See [compiler scaling and automatic
passes](next/README.md#compiler-experiments) for what transferred.

**S3**, the combined history and quiet-move patch, is the common base
and the latest tested soft-boundary change here for H96 and H128.
It increased fixed-work Max Plus throughput **1.048% on H64, 0.957%
on H96, 0.914% on H112 and 0.974% on H128**. Each player was faster
on all three suites with exactly its original submissions.
[Width transfer and costs](#width-transfer-and-costs).
The [alternative quiescence rule](#q--a-change-in-play) reduced wrong
shortcuts, but scored **48½/96** in games. Keep the existing rule.
Neither comparison establishes a tournament-time Elo gain.

[Extract the tested sources](#reproduction) · [H64 patch](evidence/quiet/W64_s2-unroll.patch)
· [H96](evidence/quiet/W96_s2-loop.patch) · [H112](evidence/quiet/W112_s2-loop.patch)
· [H128](evidence/quiet/W128_s2-loop.patch)

## What the optimizer does

Suppose a caller wants the low word of a signed product shifted right 13
places. A literal implementation spends two immediate shifts or loads a
shift count. A parent allowed to replace the end of that computation can
rotate left by 3 and swap halves: the 16 bits it returns are identical.
Now open the other side of the multiply. If its second input fits after
multiplication by 8, and several cells share that input, **move the shift
out of the loop**. The entire extraction is now `SWAP`. Saving those
cycles depends on how the caller uses the value.

### The instruction search

* [joins.py](joins.py) enumerates straight-line programs for one scratch
  data register. Each result bit is either one input bit or zero. This
  models all 32-bit inputs for this language, including partial outputs,
  sign extension and collapsed wires. It excludes live flags, aliases,
  calls, spills and memory. Long ASR/LSR/LSL/ROL/ROR immediate counts
  1–8, SWAP, EXT.L and ADD.L Dn,Dn give 43 two-byte operations. Costs
  are register clocks and bytes. The abstract rotation regression has its
  own unit prices.
* A join freezes the outer instructions, computes the bits the frozen
  suffix reads, and enumerates replacements through the actual prefix
  map. It also tries unchanged concatenation. `k` limits how much can
  be **removed on each side**. Replacements and direct rebuilding use at
  most two new instructions (three for the abstract regression). A
  terminal join can compare prices immediately. Inside a tree, first
  verify and recompute exposures, then apply the chosen retention rule.
  Costs are charged for the resulting program once.
* The one-sided grouping is safe for **one** right join here: identical
  suffix and prefix map permit the same repairs, and costs add. A later
  cancellation may expose a different prefix. [reuse.py](reuse.py)
  computes the exact minimum number of children needed to cover a finite
  list of terminal continuations by branching on an uncovered
  `(context, clocks, bytes)` mark. It is an oracle, not a cheap way to
  prune an unknown future search.

[Regression generator](oracles.py) · [replay records](evidence/oracles.json.gz)

1. With only L1, L4, L6 and R6, L4 L4 wins locally over L1 L1 L6.
   Append R6 and reopen one instruction on each side. The result costs
   **3 vs 2**. At `k=2` both reach 2. The replay checks semantics, the
   ordering that caused eviction and both repairs.
2. Split each history shift (10, 13) before the final 1…8 places. The
   first child owes `16 + remaining` bits. Of 16 splits, rigid joining
   missed the direct frontier on **16**; at `k=1`, keeping one winner,
   cost Pareto or the full delivered bit map missed **5** each. Exposed
   ends and the matched cost beam recovered all, but both kept **all
   1,019** children across those trials. At `k=2` just **16** local
   winners suffice. All five lost shift variants **tied** the surviving
   one on price. In this test the two-instruction window can reopen the
   whole producer.
3. Low-byte clipping fails on `(-1,255)` and `(0,256)`. Even `x>127`
   separates both pairs yet fails on `(-32767,1)`. Moving the cut before
   truncation and carrying `x<0` too passes every signed word. The
   separate [R02](../recursive/evidence/models.json) row test finds
   **15, 15, 7** distinct rows. Only `q5` last fits a three-bit link;
   the common answer at `q5=0` plus two exceptions reproduces all
   512 answers. These tests do not change the playing evaluator.

### Can a *strictly* more expensive child be necessary?

**Yes.** Restrict the MC68000 grammar to the 16 long rotations and
SWAP. Group every sequence of up to three instructions by net rotation.
For each group, append each of the 17 operations in turn. Match the
entire Pareto frontier of the unpruned join in every context. Here it
also equals the direct two-instruction frontier. [Data](evidence/reuse.json.gz)
· [independent modulo-32 check](reuse.py).

| `k=1`, one right join | Children retained | Missing points / 544 |
|:--|--:|--:|
| One cheapest / one per price / delivered map | 32 | 224 |
| Preserve **all** nondominated ties | 46 | 70 |
| Shortest by price, matched to suffix budget per group | 545 | 54 |
| Last instruction and state at cut | 545 | **0** |
| Both ends / matched beam / everything | 5,220 | 0 |
| Minimum collective cover after seeing all continuations | 116 | 0 |

For right rotation 15, `L1 SWAP` and `SWAP L1` are the only local
winners (14 clocks, 4 bytes). `R7 R8` costs **46** clocks, 4 bytes.
Append `L8`. The cheapest reachable from **either** winner costs
30 clocks, 6 bytes. The discarded producer cancels `R8 L8`, leaving
just `R7` at **22 clocks, 2 bytes**. With `k=2`, 32 local winners
cover all 544 marks. Also growing all 4,913 trees `((x,y),z)` from
scratch at `k=1`, keeping one child misses 1,568 frontiers; the
suffix rule misses none. These counts are sensitive to the grammar
and tie handling. Use the wider repair here. Test the suffix key
again where the whole producer no longer fits in a cheap window.

### Two future joins change what must survive

[Experiment](horizon.py) · [results](evidence/quiet/horizon.json)

The one-join suffix rule **loses 322 optima** when reused for two
successive right joins. Keep `k=1`, grow every rotation child through
length four, and append two single operations in order. Every direct
optimum is reachable: take one of its ≤2-instruction implementations
and append the inverses of the two consumers in reverse order. Both
joins can cancel. The trial verifies this path for all 32 × 17 × 17
contexts. A separate modulo-32 calculation scores the retained menus.

| Retention before the first join | Mean children across 32 groups¹ | Misses / 9,248 |
|:--|--:|--:|
| One winner per group | 32 | 3,556 |
| One suffix instruction | 545 | 322 |
| Both ends, one instruction each | 9,266 | 0 |
| Last two instructions | 9,266 | 0 |
| Matched cheapest-first beam | 9,266 | 282 |
| **Use the first consumer**, below | **1,058** | **0** |
| Its matched cheapest-first beam | 1,058 | 772 |
| All | 88,741 | 0 |

¹ Sum over rotations, averaged over the 17 first consumers. The last
consumer is unknown at pruning. The two beams match within each group.
Counts measure storage after pruning, not construction time.

For right rotation 14, append `L1`, then `L8`. The child `R5 R8 R1`
can lose `R1`, then `R8`, leaving just `R5` (18 clocks, 2 bytes).
The one-suffix key has already replaced `R5 R8` with a cheaper way to
rotate by 13. Replaying **all** its survivors, the best finish costs
26 clocks, 6 bytes. The first `SWAP` in `R5 SWAP SWAP` was frozen
when the second was emitted.

**General rule for this instruction language.** On the path to the
root, add `k` to the right exposure whenever the subtree is a left
child and to the left exposure whenever it is a right child. Keep
overlapping windows verbatim. Otherwise group by both exposed sequences
and the **standalone** wire map of the middle. Every repair can touch
at most that many original instructions at each end. Replacing the
unreachable middle by a cheaper member leaves the same map under any
new prefix, so the same repairs still work and the cost difference
persists. This is `policy="depth"` in [joins.py](joins.py). It assumes
one repair per join, additive costs and the same scratch and flag
contract throughout.

**Cheaper specialization.** For two right joins, ask whether dropping
the last instruction *and the first consumer* is legal. If not, every
repair leaves at least one instruction shielding the next one. Keep
two suffix instructions only in the erasing case. This checks equality
through the actual prefix, without assuming it is a permutation.

**Reachability is a separate failure.** For four ASR leaves shifting
4, 4, 1 and 1…7 places, check all five binary tree shapes, observing
the low word. With `k=1` even retaining everything missed direct
resynthesis on 22/35 trees. With `k=2`, a single winner matched it
on all 35. Depth-aware retention reproduced unpruned growth on all
70. For these small shifts, buy the wider window first. The history
emitter now uses the exposure rule internally; replay reproduces the
two arithmetic menus originally selected with local Pareto pruning.

## S1 · from arithmetic to history

[Emitter](history.py) · [differential tests](cells.c) · [contracts](evidence/history.json)

The generated code is specific to the fixed I1 search (`C3=3`), not its
tuning switchboard. `MULS.W` produces a signed long. For base shift `s`
and scale `t`, `floor(h × (m × 2^t) / 2^(s+t))` equals the original
`floor(h × m / 2^s)`, including negative nonmultiples. The legal maxima
are `1200 × 8 = 9600` and `256 × 64 = 16384`; both factors and the
products fit. Only the low result word is live. The generator prices
move/shift preparation once and extraction three times for a complete
quiet reward, twice for correction. Multiply, memory, optional cells
and caller allocation are outside that estimate. They are in the guest
measurement.

The bonus sign is known at a reward or penalty site. For `|h|≤8000`
and `0≤m≤1200`, a reward cannot decrease the cell and a penalty cannot
increase it. So only one saturation test is needed. Correction already
has an invariant `[-1024,1024]`. The C check compares every cell and
both signs of all 16 depth entries, then every correction cell and
bonus −256…256, against the original recurrences.

The larger change is in the consumers. Correction already records
`d = 64 × post_move_piece + square64` by ply. A continuation key is
exactly `d << 5`. The two root sentinels and null entries are zero;
reading today's board would lose promotions or recaptured pieces.
`(previous << 5) XOR current` for two nonzero piece nibbles is in
`[2048,32767]`. Missing predecessors read at `current < 1024`, which
is guaranteed zero: stores remain conditional. Hence the existing
`partition_ch` assembly can run even with a missing predecessor. The
fallback remains available without the quiet decoder. Checks cover
1,563,169 recurrence inputs and all 923,521 pairs of real/null
predecessors, including unwinding to the first ply.

### Linked development screen

[Private builds](disks.py) · [16-search panel](evidence/screen.json)

| H64 variant | Ticks | Resource fork, bytes |
|:--|--:|--:|
| Rebuilt reference | 165,301 | 155,370 |
| Hand high-word replacement at the original sites | 165,121 | 155,274 |
| Generated arithmetic, unscaled | 165,105 | 154,773 |
| Generated arithmetic, scaled | 165,102 | 154,773 |
| Shared keys and missing-key reads | 164,496 | 154,878 |
| **Joint** | **164,284** | **154,414** |
| Joint + packed destination decoder | 164,405 | 154,803 |
| Q behavior change alone, against its own host | 165,384 | 155,438 |

The reference reproduced the archived UCI and application hashes. Every
arm used 1,417,216 counts. The exact arms also matched every iteration
and submission. The extra decoder placed 960 entries in holes among
20,480 live move slots; it lost to the simpler join. The model preferred
scaling but the guest difference between the two arithmetic variants was
only three ticks. Most of the observed saving came from sharing state,
not finding a clever multiply. These are development comparisons against
one hand control, not an equal-effort contest against assembly experts.

### Full linked checks

[Driver](qualify.py) · [H64 evidence](evidence/W64_s2-unroll.json)
· [H112 evidence](evidence/W112_s2-loop.json)

| Exact player | Ordinary ticks | Late | Second | Total | Counts/s | Speed gain |
|:--|--:|--:|--:|--:|--:|--:|
| H64 unrolled | 725,910 | 982,415 | 781,266 | 2,489,591 | 493.2 | — |
| H64 joint | 722,846 | 975,579 | 778,370 | 2,476,795 | 495.8 | **0.517%** |
| H112 loop | 855,379 | 1,121,470 | 919,707 | 2,896,556 | 423.9 | — |
| H112 joint | 852,214 | 1,114,573 | 916,750 | 2,883,537 | 425.8 | **0.451%** |

The paired comparison is **within** a width. H64 searched 20,464,839
counts and H112 20,465,055. Speed gain = reference ticks / new ticks
minus one. Special searches count for correctness only. Exact means
same decisions at fixed work; a faster engine can reach different
decisions at a time limit.

| Joint build | Fork bytes | Disk free | Heap free | Least marked stack untouched |
|:--|--:|--:|--:|--:|
| H64 | 154,414 | 2,560 | 169,674 | 33,864 |
| H112 | 155,426 | 1,536 | 221,528 | 33,216 |

The 800 KiB disks kept both the 2 MiB TT and 256 KiB evaluation cache,
plus the original accelerators for each width. The installed evaluator
tables and first screen matched the reference hashes. Each disk passed
299 JIT and 51 interpreter submissions (move, score, depth, counts),
11 host and 3 guest perfts. Clean and diagnostic host probes matched
the archived iteration traces; the latter also checked each touched
history cell, both predecessor keys and the incremental pawn key.
The JIT pass read back all 20,480 quiet decoder entries. Heap figures
come from the matching diagnostic build after the first draw. Restore
the extra stack marker after `new_game` to exclude first-draw writes
without advancing the guest clock. These are observed margins, not
worst-case bounds. Each report also records the linked addresses and
opcode pairs for ten `MULS.W; SWAP` sites in `learn_quiets` and five
in `ab_entry`.

## S2 · a second join that lost

[Synthesis](push.py) · [observer and price](later.py) · [records](evidence/push.json)

Can a caller defer computing the history key until its child survives
quiescence dispatch and transposition cutoffs? The key must then be
ready even if the child is in check, since its descendants may use it.
The current integer argument alone cannot tell the root and a real
child apart: both receive 1. The other two cases are a null move (zero
already written) and same-ply exclusion (key inherited, high half used
for the excluded move). Neither needs a push.

| Search | Verified / tried | Root tag | Guard | Ticks | Fork bytes |
|:--|--:|--:|:--|--:|--:|
| Joint, eager | — | 1 | caller | **164,284** | **154,414** |
| Compose with existing ply | 3 / 22 | 1 | `ply && (uint8_t)allow_null` | 164,433 | 154,800 |
| Repair the caller | 80 / 792 | 256 | `(uint8_t)allow_null` | 164,374 | 154,736 |
| Both | 314 / 1,782 | 256 | same program | same | same |

The new root tag still permits nulls and leaves the exclusion half
clear. The repair keeps all recursive call sites intact. The selected
observer checked both preceding destinations against the eager writes
on every active main node, including 4,782 null and 10,834 exclusion
entries. It reduced real key computations from **939,331 to 503,513**
even counting re-searches. Yet it cost 90 more ticks and 322 extra
bytes than joint, losing on all three subsets. **Stop at the screen.**
This compared complete finite menus, not equal host time or general
invention efficiency. Counting avoided operations would have selected
the wrong implementation.

## S3 · From the move decoder to the loop back edge

[Address and branch search](partition.py) · [observer and selection](quiets.py)
· [complete screen](evidence/quiet/quiet.json)

**One load, two addresses.** The old decoder returns a byte offset
`128 × from + 2 × to` into the ordinary history. The next lookup
wants the destination and the moving piece, but the `from` bits are
in the way. Transpose ordinary history, including all standalone
reads and writes. Starting from `128 × to + 2 × from`:

```text
ADD.W   D0,D0            ; 256 × to + 4 × from
MOVE.B  (board,from),D0  ; 256 × to + piece (overwrite the low byte)
ADD.W   D0,D0            ; 512 × to + 2 × piece
```

Test 162 orders and shift pairs. Four survive; each admits 120 ways
to assign the remaining bits. The two adds cost eight register clocks.
The chosen layout is a permutation `P` of the 15 old continuation
bits: move the low six to bits 8…13, bits 6…13 to 0…7, leave bit 14.
The new key is `P(previous << 5) XOR P(current)`. This equals
`P((previous << 5) XOR current)`, so even the **collisions** are
unchanged. A 1,024-word table supplies the first operand, paid for in
RAM and startup. Check the permutation, all 61,440 origin/destination/
piece combinations and all 983,040 previous/current pairs, including
zero previous. Read back the 20,480 live decoder entries and all
1,024 prefixes from each guest.

**Control.** The distance from a move to its score used to be +32,768
bytes. Putting the scores first gives −32,768, which fits a signed
displacement, freeing D6 for a counter. The only caller passes a
positive count and offsets both pointers by the same amount. A static
layout assertion and host diagnostic check those conditions. Each
iteration consumes exactly one item: advance the scan pointer on
positive or zero, or retreat the end pointer on negative and reprocess
the incoming move. A self-swap is safe. Only the two outer partitions
receive scores.

The sign and last-item observer matched the original traces on 142,212
lists. Of 2,854,469 moves, 55.9% were negative, 29.3% positive and
14.8% zero. Grow branch chains from the live `ASR.W` flags, varying
load postincrement, condition, block order and whether a conditional
decrement can loop directly on zero. Check all six transitions of each
program. The best of 48 split schedules cost 164,613,480 model clocks
versus 176,479,884 for the best of 16 fused schedules, excluding shared
work. Emit `BMI`, `BEQ`, fall through to positive, then zero and negative,
with a `DBRA` in each handler. The fused alternative was not timed.

| H64 screen | Ordinary | Late | Second | Total ticks | Fork bytes |
|:--|--:|--:|--:|--:|--:|
| S1 joint | 46,199 | 69,604 | 48,481 | 164,284 | 154,414 |
| + loop | 46,078 | 69,416 | 48,378 | 163,872 | 154,414 |
| + keys | 46,064 | 69,378 | 48,350 | 163,792 | 154,474 |
| **+ both** | 45,944 | 69,191 | 48,249 | **163,384** | 154,506 |

Both together saved **0.548%** of S1 ticks. The two individual savings
sum to 904 ticks; the actual saving was 900. Here the gains were nearly
additive. Freeze the combination, then test the same package at the
other widths.

### Width transfer and costs

Each row compares against that width's own frozen W2/W3 player with
its own traces, flags and move accelerator. Totals exclude the 51
special searches. Rates use the campaign convention of 60 ticks/s.
H64 and H112 also had to beat S1 on every timed suite.

| S3 | Ordinary | Late | Second | Total | Reference | Counts/s | Speed gain |
|:--|--:|--:|--:|--:|--:|--:|--:|
| [H64](evidence/quiet/W64_s2-unroll.json) | 719,075 | 970,247 | 774,453 | 2,463,775 | 2,489,591 | 498.4 | **1.048%** |
| [H96](evidence/quiet/W96_s2-loop.json) | 803,900 | 1,062,494 | 869,545 | 2,735,939 | 2,762,112 | 448.9 | **0.957%** |
| [H112](evidence/quiet/W112_s2-loop.json) | 848,351 | 1,109,286 | 912,694 | 2,870,331 | 2,896,556 | 427.8 | **0.914%** |
| [H128](evidence/quiet/W128_s2-loop.json) | 921,696 | 1,195,633 | 989,042 | 3,106,371 | 3,136,623 | 395.3 | **0.974%** |

H64 includes the 16 searches used for selection. Subtracting the
separately measured panel from both totals gives 2,324,290 versus
2,300,391 ticks, a similar **1.039%** gain. This is a sensitivity
check, not a new held-out sample. The other widths did not participate
in choosing instructions or layouts.

| S3 | Resource bytes | Disk free | Heap free | Untouched stack | TT published by tick, both cores |
|:--|--:|--:|--:|--:|--:|
| H64 | 154,506 | 2,560 | 167,566 | 33,864 | 1,560 |
| H96 | 154,924 | 2,048 | 145,886 | 31,652 | 2,040 |
| H112 | 155,526 | 1,536 | 219,348 | 33,216 | 2,160 |
| H128 | 155,868 | 1,024 | 132,744 | 33,728 | 2,280 |

H64, H96 and H112 each freed two disk blocks. H128's `-Os` build grew
by two bytes and used the same number of blocks. It has three linked
multiply/swap sites instead of 15, including a shared `history_cell`.
It has the least headroom: 9,864 bytes above the 120 KiB free-heap
gate and one sampling interval before the 2,400-tick boot deadline.
The prefix table uses 2 KiB of static storage on every width.

Each S3 build passed the same 299 JIT and 51 interpreter checks, clean
and diagnostic host traces, 11 host and three guest perfts, initial
screen and evaluator byte comparisons as S1. All four retained the
2 MiB TT and 256 KiB evaluation cache. The fixed-work gains correspond
to about 1.9–2.1 Elo under the earlier `141 log₂(speed ratio)` planning
rule. This estimate cannot select a width or establish a clock win.

**Stack test correction.** The first H64 S3 qualification stopped at
`NEW_GAME` with the early stack marker. The default snapshot is taken
30 ticks after the driver sees a nonzero TT, while startup can still
use this memory ([W2 observation](../review/measurement/w2/README.md#what-changed-on-the-plus)).
The revised probe only reads the reservation bounds at startup. It
leaves the snapshot intact and writes the marker after `new_game`
completes. The same H64 application and disk passed. Stack figures
cover search, not the initial draw. Boot uses 120-tick samples.

**Partition checks.** The [D15 domain mistake](../discovery/pilot/domain.md)
is relevant here. `movegen_quiet` can emit underpromotions, including
captures. They must pass through the same lookup as every other quiet.
The [independent C scorer](lists.c) works from the original coordinates
and unpermuted continuation indices. It uses division with explicit
negative rounding rather than a signed shift. The first 192 lists
cover 16,384 ordinary raw words and 8,192 promotion words with both
capture values. The capture bit disappears when the word is doubled
for indexing, leaving 20,480 table slots. The remaining lists cover
every length 1…218 with zeros, extrema, ties, single or repeated
predecessors and mixed cases. Compare both bounds, complete move order,
every score (including the untouched middle) and guard words.

[Interpreter results](evidence/quiet/lists.json) · [link checker](lists.py).
All **1,718 lists** passed with the decoder installed and all **1,718**
passed with its pointer cleared. A separate H64 test disk trades the
book for the scorer. Its 170-byte `partition_ch` matched the code
linked into **all four** playing builds after verifying and normalizing
just the address of `quiet_mid`. The fallback comparison exercised
H64's C build. On each playing disk the [W2 pointer check](../review/measurement/w2/bank.py)
also verified 768 direct rows and 7,616 move paths, including the 2,168
stored difference vectors on H64 and 572 on H96.

## S4 · Repeated evaluation-cache probes

[Observer and linked path](cache_budget.py) · [counts and prices](evidence/cache-budget.json)

Quiescence checks the evaluation cache before predicting a lower bound
from the parent. When the cache misses and no prediction is taken,
`eval_position` can check the same slot again. A host observer follows
each such miss into the actual evaluator, checking the board, phase,
slot, tag and contents against the first probe. Hits and predictions
cannot count as repeated work. The linked 68000 path goes from
`eval_position` through the taken branches to `.ev_miss`.

Price those 12 instructions at 128 register and memory clocks per
repeated miss, giving the caller the necessary registers for free.
Max Plus uses [130,240 clocks per tick](../../src/maxplus.h) scaled
by the driver's 0.95, i.e. 123,728. The fraction is a cost model for
eliminating this duplication, not a measured speedup.

| S3 player | First probes | Repeated misses | Ideal saving |
|:--|--:|--:|--:|
| H64 | 2,458,189 | 1,764,592 | 0.0741% |
| H96 | 2,468,568 | 1,761,822 | 0.0666% |
| H112 | 2,434,368 | 1,734,615 | 0.0625% |
| H128 | 2,419,115 | 1,716,046 | 0.0572% |

All 992 timed host traces matched, and all 6,977,075 second probes
found the original miss. About 71% of first probes lead to repeated
work, but even removing it for free misses the **0.2%** gate on every
width. Stop this proposal before changing the calling convention.

## Q · a change in play

[Observer](observe.py) · [fit](policy.py) · [per-opening counts](evidence/visits.gz)
· [fit and check](evidence/policy.json) · [game driver](play.py)

After all the existing shortcut guards, `R` and `C` are respectively
the negated raw and corrected parent evaluations **minus beta**, in cp.
The frozen rule returns beta if `R ≥ 36 OR (R ≥ 16 AND C ≥ 24)`.
The incumbent uses `C ≥ 32`. Neither prediction is cached. The observer
materializes a skipped evaluation, restores its direct-mapped cache
cell, and follows the incumbent's decision. All 768 iteration traces
and submissions matched a clean build. The 640 warm searches contain
6,791,333 eligible visits. First 32 starts fit, last 32 check.

| Rule | Check skips | Below beta | Short by ≥100 | Weighted errors |
|:--|--:|--:|--:|--:|
| Incumbent | 1,135,411 | 3,264 | 6 | 3,318 |
| Raw alone, fit threshold 20 | 1,171,822 | 1,382 | 8 | 1,454 |
| Local Pareto leaves, `R ≥ 20 AND C ≥ 8` | 1,161,568 | 1,177 | 8 | 1,249 |
| All leaves, frozen winner | 1,149,552 | 996 | 7 | 1,059 |

The fit objective was wrong skips plus nine extra per severe miss,
at least as many skips as the incumbent. Local dominance cut the menu
from 16,300 to 992 programs and lost a useful predicate. The winner
reduced weighted error by **68.1%** on check while skipping **1.25%**
more evaluations. Severe misses increased by one. This is a proxy on
fixed public trees. An actual search can revisit different positions,
change its cache, and even benefit from an optimistic bound.

[Eviction replay](evidence/loss.json): alone, the discarded `C ≥ 24`
is worse on fit skips and weighted error than each of `R ≥ 4`, `R ≥ 8`
and `R ≥ 12`. Substitute any of them into the winner and the expression
collapses to `R ≥ 16`: loss **1,648** instead of **936**. On check the
winner reduced loss against the incumbent on 30 of 32 openings, tied
one and lost one.

[Games](evidence/games.json) · [paired ledger](evidence/pairs.jsonl).
At 98,304 counts per move, 48 reversed openings, the H64 challenger
won **21**, drew **55**, lost **20**: **+3.62 self-play Elo
[−40.86, +48.21]**. Pair totals 0, ½, 1, 1½ and 2 occurred
1/13/21/10/3 times. The interval uses the opening pair as the unit,
with the v34 normal interval on score transformed to Elo. The first
pair reproduced on replay. This small screen is inconclusive. The
short Mac price was also close (+83 ticks on a changed tree). Do not
transfer this fit to a different evaluator or select on the proxy
alone.

## Reproduction

For the complete integration reference, follow the
[combined extractor and independent rebuild](combined/README.md#reproduce).
The commands below reproduce the earlier S-series checkpoints.

From the repository root, with Git and Python 3.12+, extract a tested
player into an empty destination. This needs the W2 and v34 archives
under `heracles/review/measurement/` and their base revision in Git.
It checks the frozen sources, applies the five-file delta and verifies
the resulting tree. All exact builds have the incumbent Q rule.
No training is needed.

```bash
python3 -B heracles/soft/materialize.py W64_s2-unroll heracles/build/s3-h64
python3 -B heracles/soft/materialize.py W96_s2-loop heracles/build/s3-h96
python3 -B heracles/soft/materialize.py W112_s2-loop heracles/build/s3-h112
python3 -B heracles/soft/materialize.py W128_s2-loop heracles/build/s3-h128
python3 -B heracles/soft/materialize.py --history W112_s2-loop heracles/build/s1-h112
```

Use the flags printed by the extractor and the [W2 build
instructions](../review/measurement/w2/README.md#extracting-the-tested-source).
`--history` selects S1 alone on H64 or H112. Use S3 by default.

On the research laptop, use the W2 environment and single-slot guard:

```bash
small() {
  powerprofilesctl launch -p power-saver -r soft -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/$1" "${@:2}"
}
small ledger.py
```

[Ledger replay](ledger.py) checks the archive hashes, regenerates the
instruction and coverage trials, checks the C recurrences, refits the
policy from aggregate counts, reconstructs the game score and interval,
and compares all patch restores with clean generation. It does not
rerun games or emulation. The observer counts expand to little-endian
32-bit unsigned `[64,26,26,3]` in opening, raw bin, corrected bin,
`(visits, wrong, severe)` order.

For an independent [binary rebuild](rebuild.py), `small rebuild.py W112_s2-loop`
restores S3 from its archived patch, compiles it, verifies the host
executable and resource fork, and restores the five HFS dates. It
requires an exact disk hash before writing
`heracles/build/soft/restored/W112_s2-loop.dsk`. Substitute any tested
player name or supply several at once. All four fresh rebuilds matched
the measured UCI, resource fork and complete 819,200-byte disk. Their
images are in `heracles/build/soft/restored/` on this machine, named
after the corresponding W2/W3 player.

For fresh measurements use an empty `heracles/build/soft` and the W2
host, book, Syzygy, Retro68, ROM and System 6 dependencies. The scripts
reuse only matching builds. `play.py` resumes from complete pairs.

```bash
small observe.py
small policy.py
small play.py
small history.py
small disks.py
small qualify.py
small later.py
small quiets.py
small lists.py
small horizon.py
small cache_budget.py
```

`quiets.py confirm` resumes qualification from a completed S3 screen.
`ledger.py freeze` creates the S1/S2 records; `ledger.py freeze-quiet`
adds the S3 and two-join records. The separate `cache_budget.py freeze`
records S4; running it without arguments reproduces S4 from the linked
builds. The freeze commands refuse to overwrite existing evidence.

The guest tests use Max Plus ticks, not laptop time. The monitor
samples once per second, pauses at 80°C or sensor loss and requires
four readings at or below 77°C to resume. The largest reading in these
runs was **75.4°C**. The single match worker, serial build/guest jobs
and host checks shared a one-logical-CPU ceiling, each individually
limited to 60%.
