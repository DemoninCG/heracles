# N1 · Two consumers on the Macintosh Plus

[Plan](plan.md) · [ledger](ledger.md) · [sealed evidence](evidence/hashes.json)
· [S3](../README.md) · [P1](../../review/measurement/architecture/wide_pairs/results.md)
· [round table §§15–16](../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#151-decide-which-boundary-deserves-a-search)

**`p1-joined` is the N1 control at H64 and H112.** The subsequent
[L1 + L2 integration candidates](../lasso/README.md#full-suites) add
2.278% and 1.936% throughput on top of these builds. With the accepted
lane order on both sides, the tactical change raises H64 whole-search
throughput **0.432%**. The update/readout change plus the same tactical
change raises H112 throughput **1.399%**. Both save time on every
timed suite at identical work. [Extract either player](#reproduction).

**The strongest compiler result is narrower.** An index over the
registers, flags and saved value requested by a consumer made a complete
eight-register search **184×** cheaper in CPU time than forward growth.
Whole-loop wins still needed a person to choose the representation,
eligible paths and loop structure. Automated reassembly lets us measure
how much the compiler finds by itself. [Compiler experiments](#compiler-experiments)
· [automatic passes](#automatic-passes).

## Measured player results

Max Plus, 7.8336 MHz MC68000, 4 MiB, System 6. The [S3 protocol](../README.md#width-transfer-and-costs)
times 56 ordinary, 96 late and 96 second searches. The 51 special
searches check correctness only. Every H64 row has 20,464,839 counts;
every H112 row has 20,465,055. Compare within a width. Throughput is
`baseline ticks / new ticks − 1`; the acceptance test uses the fraction
of **baseline** ticks saved. The two percentages differ.

| Width, layout, change | Ordinary | Late | Second | Total ticks | Throughput vs same layout |
|:--|--:|--:|--:|--:|--:|
| [H64 S3](../evidence/quiet/W64_s2-unroll.json) | 719,075 | 970,247 | 774,453 | 2,463,775 | — |
| [H64 S3 + T](evidence/W64_s2-unroll-joined.json) | 715,377 | 967,260 | 770,685 | 2,453,322 | +0.42608% |
| [H64 P1](../../review/measurement/architecture/wide_pairs/evidence/W64_s2-unroll-match.json) | 706,164 | 961,512 | 761,683 | 2,429,359 | — |
| [H64 P1 + T](evidence/W64_s2-unroll-p1-joined.json) | 702,472 | 958,522 | 757,918 | **2,418,912** | **+0.43189%** |
| [H112 S3](../evidence/quiet/W112_s2-loop.json) | 848,351 | 1,109,286 | 912,694 | 2,870,331 | — |
| [H112 S3 + N](evidence/W112_s2-loop-batch.json) | 835,795 | 1,105,358 | 900,497 | 2,841,650 | +1.00931% |
| [H112 S3 + N + T](evidence/W112_s2-loop-joined.json) | 832,101 | 1,102,389 | 896,685 | 2,831,175 | +1.38303% |
| [H112 P1](../../review/measurement/architecture/wide_pairs/evidence/W112_s2-loop-match.json) | 835,666 | 1,101,695 | 900,220 | 2,837,581 | — |
| [H112 P1 + N](evidence/W112_s2-loop-p1-batch.json) | 823,108 | 1,097,767 | 888,017 | 2,808,892 | +1.02136% |
| [H112 P1 + N + T](evidence/W112_s2-loop-p1-joined.json) | 819,419 | 1,094,795 | 884,216 | **2,798,430** | **+1.39903%** |

T alone transfers to H112 on top of N: **10,475** fewer ticks on S3
and **10,462** on P1 (+0.3700% and +0.3739% throughput respectively).
The patches are byte-identical across layouts. N saved 28,681 and
28,689 ticks despite the large change in P1's activation frequencies:
the new schedule preserves the D32 branches, so their costs cancel.
H64 uses a different signed difference-vector bank; N targets the
H112 direct-row implementation. No inference about H96 or H128 follows
from a change in width alone.

For the complete **S3 + P1 + N1** chain, relative to the original
[H64](../../review/measurement/w2/evidence/W64_s2-unroll.json) and
[H112](../../review/measurement/w2/evidence/W112_s2-loop.json) controls,
the measured endpoint ratios are **+2.922%** and **+3.506%**.
This includes the independent exporter work. These are fixed-work
results. The [earlier quiescence policy trial](../README.md#q--a-change-in-play)
was inconclusive; these players use the incumbent policy. New paired
cyclic 40/2 games would be needed to measure tournament strength.

## Where the gains came from

[Linked census and counter traces](evidence/census.json) · [screens and ablations](evidence/panels.json)
· [T](evidence/main.json) · [N](evidence/neural.json) · [Q transfer](evidence/transfer.json)

Before synthesis, reproduce each control and instrument a separate host
copy. The observers repeated every iteration and submission on the
4/6/6 development panel at both widths. The census prices only work
that could disappear, at 123,728 clocks per guest tick. Advance above
0.2% even with free handoff. Screen the complete linked implementation
against the same layout and require at least 0.2% fewer aggregate
ticks **and** strictly fewer ticks on all three subsets. Apply that
test again on full suites and against the preceding change on transfer.

### T · tactical scoring, first choice and the remaining list

[Producer and loop](generate.py) · [edge prices](evidence/reduce.json)
· [direct C fusion](tactics.py) · [ablation](ablate.py)
· [corrected H64 delta](evidence/W64_s2-unroll-joined.patch)

Of 255,186 main generator calls, 161,724 reached the first pick,
including 80,099 singleton lists. Removing that scan, its call and
setup would save at most 51,591,468 clocks (**0.2552%**); the swap and
the remaining scores are still owed. The direct C fusion lost 1,788
ticks. The important optimization was to reuse the generator's frame
and replace the score producer. One 32-bit lookup gives both a score
term and part of a history address. A second table supplies the
destination offset. The tables cost 768 bytes of RAM.

The loop stores each score once and compares it against the best so
far. `BLE` preserves the first equal score; the alternative `DBGT`
edge loses on frequent improvements, including the first item. Only at
the end is the first strict maximum swapped with slot zero in **both**
arrays. The rest of search uses the original picker. A child can change
history, so recalculating a score on demand would change the program.

| H64 S3 panel | Ticks | Interpretation |
|:--|--:|:--|
| Reference | 163,384 | separate passes |
| Direct C | 165,172 | slower |
| Assembly score producer, old picker | 162,847 | 537 saved before joining the reduction |
| Same producer with first maximum | 162,774 | 73 more, experimental calling convention |
| Also join non-check Q | 162,469 | 305 more, only 0.1874%; reject Q |
| Corrected T | **162,768** | 616 saved; use this interface |

The first interface used mode zero to request scoring. A raw Q caller
passing zero could tail-call it on an array with no paired scores. The
[prototypes](evidence/prototypes.json) passed engine checks but are
rejected. The corrected join uses **2**; raw Q can take that tail jump
only at signed minimum ≤1. The extra six ticks saved cannot be assigned
to the reduction. The producer, tables, frames, entry guards and final
swap are hand-designed. The compiler chose the store/compare handoff
and reduction edge within that design.

### N · update, save and consume each accumulator pair

[Scheduling](neural.py) · [all block prices](evidence/blocks.json)
· [linked decoder](reader.py) · [H112 delta](evidence/W112_s2-loop-joined.patch)

Only 148,398 of 470,730 misses qualify: phase above six, both views one
update behind a clean predecessor, no castling rook, capture or promotion.
Removing 112 long reloads at 12 clocks each would save at most 199,446,912
clocks (**0.8597%**). Keeping the stores is essential for descendants.

`MOVE.L Dn,(A4)+` saves the original packed value **and** sets the sign
needed by `BPL`. The existing reader can then destroy Dn. Grouping four
pairs frees D4/D5 for 508/512, D6 for the trip count and D7 for the
side. A0–A6 hold the predecessor, LUT, old row, sum, destination,
directory and new row. Both views advance monotonically, white first;
for black, the LUT pointer changes order. Each view takes seven trips
of two four-pair batches. No inner spill. All other paths use the
existing implementation.

| H112 S3 panel | Ticks | Saved vs preceding row |
|:--|--:|--:|
| Reference | 187,498 | — |
| Scalar, four copies | 186,375 | 1,123 |
| Scalar, eight copies | 186,206 | 169 |
| MOVEM-4, eight copies | **186,070** | 136 |

The model predicted 0.7542% fewer ticks; the panel measured 0.7616%.
The scheduler compared nine legal batch/unroll combinations under a
680-byte body limit, including the lost eight-register batching, both
views, dispatch, side adjustment, entries, back edges and exits. The
winning body is 600 bytes. The hand-designed fusion, schedule search
and handoff all contribute: only **136** ticks isolate MOVEM batching
over equal unrolling. The single-store result follows from the contract
and a one-instruction lower bound.

### Correctness and capacity

Each of the six measured changes passed clean and checked host trace
comparisons, 299 JIT and 51 interpreter submissions, 11 host perft
cases (16,675,186 nodes), three guest perfts, installed table and bank
checks, startup and the search stack watermark. The evaluation cache
is 262,144 bytes; the TT is 2,097,152. Both cores published by the
tick shown (120-tick samples, limit 2,400). Resources and margins
below agree across the two orders.

| Change | Resource bytes | Disk free | Free heap | Minimum untouched search stack | Boot by |
|:--|--:|--:|--:|--:|--:|
| H64 T | 154,647 | 2,048 | 166,630 | 34,184 | 1,560 |
| H112 N | 156,367 | 512 | 218,508 | 33,216 | 2,160 |
| H112 N+T | 156,507 | 512 | 217,606 | 33,552 | 2,160 |

The [independent interpreter harness](checks.py) uses separate no-book
test disks. Its code signatures validate relocation fields before
normalizing absolute addresses, and retain PC-relative displacements.
All production kernels match their diagnostic counterparts. In each
joined player, read back both new tables and the relocated pointer to
capture history. S3's static assertion pins the −32,768-byte score
displacement.

* [Scores](picks.c): [1,152 lists](evidence/picks.json), all lengths
  1–256, ties, TT duplicates, en passant, promotions, sentinels and up
  to two further selections after changing history. [Raw and joined
  returns](entries.c): [128 positions](evidence/entries.json), including
  empty and singleton exits, minimum victim −1 through 6.
* [Views](views.c): from the board, independently rebuild both arrays
  and the score, check cache hits and misses, metadata, recursion and
  unmake. [S3](evidence/views.json) and [P1](evidence/p1-views.json)
  each passed 3,018 ordinary children, 198 mirror crossings and 606
  others. [D32 replay](evidence/reader.json) covers nine paths in 262,128
  boundary sweeps. Independently rename every operand in the original
  70-byte body and compare the complete 608-byte counted loop and return
  against both linked code and installed disks.

## Compiler experiments

### How large a search is practical?

[Machine effects](flow.py) · [streams](streams.py) · [calibration](anchors.py)
· [timing workers](scale.py) · [full work, memory and time log](evidence/scale.json)

The small language tracks two independent word origins per physical
register, a single advancing store, a possible reload from the saved
cell, partial writes, swaps and live NZVC expressions. New memory
regions carry allocation, bounds, stride and mutability. A back edge
requires every pointer to agree on the next lane; an exit must exhaust
the expected count. These are proofs within a restricted instruction
model. The surrounding calling conventions, general arithmetic, board
semantics and arbitrary aliasing are outside that proof.

First [recover known answers](evidence/calibration.json): 46,036 trials
gave 42 feasible address conversions and the 22-clock `ADD.W; MOVE.B;
ADD.W` minimum. The D32 flag search recovered `CMP.W #508; BLS; BLE`
with six tied dispatches, checked across all 65,536 words. These are
calibration tests. The shift alphabet and comparison constants were
supplied, the winning sequences were not.

For a given suffix, substitute its effects backwards to obtain required
register words, flags and memory state. Build a producer index keyed by
the requested slots only when that projection is requested. The scan
arm uses the same suffixes and producers without an index. Compare
complete depth-three solution sets by fingerprint. Use a separate
backward branch-and-bound solver when only one cheapest answer is needed.
Each isolated worker had 120 CPU seconds and 256 MiB. No timeout.

| Main task, eight registers | Work | CPU s | Wall s | First verified, wall s | Peak KiB |
|:--|:--|--:|--:|--:|--:|
| Forward growth | 17,369,352 attempts | 90.640 | 249.463 | 1.488 | 18,204 |
| Cartesian scan | 1,149,304 pairs | 5.950 | 12.041 | 0.270 | 23,692 |
| Indexed | 47,288 insertions, 434 matches | 0.492 | 0.989 | 0.268 | 28,048 |
| Backward minimum | 5,808 attempts | 0.212 | 0.452 | 0.350 | 19,584 |

All found the 12-clock four-byte `MOVE.W D1,(A3)+; CMP.W D6,D1`.
The first three produced exactly the same 434 programs. Indexing
costs memory; its benefit here is completion time, not latency to the
first match. For a forced rename with six registers the minimum needed
three instructions: indexed 0.142 s, scan 0.941 s, backward 1.460 s,
growth 15.954 s. Prefer indexed matching for these longer repairs and
backwards search for the short terminal joins.

On the held-out Q wiring task, requiring D4 to survive reduced the
feasible set to 390. The frozen main minimum checked in 0.165 ms wall
time versus 0.144 CPU seconds for a cold backward minimum. Both
installed loops conservatively protect D4. Reusing two instructions
does not recover the overhead of handling skipped and singleton moves
in the caller: Q failed the incremental guest gate above.

### Reach and eviction are different errors

[Exhaustive comparison](windows.py) · [losses and surviving rivals](evidence/windows.json)

Across 40 small two-register continuations, reopen up to `k` operations
on either side and synthesize a repair of at most `min(2k,3)` instructions,
also keeping the unchanged join. The direct comparator builds the
parent from scratch at depth three.

| Reach | Unpruned misses vs direct | Additional misses: one / Pareto / exposure / equal-size beam |
|:--|--:|--:|
| Rigid | 32 | 0 / 0 / 0 / 0 |
| 1 | 8 | 8 / 8 / 0 / 0 |
| 2 | 0 | 0 / 0 / 0 / 0 |

* **Reach:** store, reload, test. Removing the reload leaves the test
  outside a one-instruction window. The store alone already supplies
  the flags; `k=2` reaches it.
* **Eviction:** `SWAP D1; MOVE.W D0,(A0)+` and the reverse order have
  identical child prices and data. A following reload needs D0's flags.
  The first order costs 12 clocks after joining, the survivor needs a
  new test and costs 16. A one-winner cache discarded the useful order.

At `k=1`, grouping by exposed sequence and the untouched prefix's
standalone effect kept 60 of 147.5 children on average; a beam of 60
on average did equally well. Prefer the simple `k=2` repair here. This
is one remaining join, not a general eviction theorem for [multiple
future consumers](../README.md#two-future-joins-change-what-must-survive).

### Can failures discover useful tests?

[Decision-chain synthesis](splits.py) · [programs, costs and witnesses](evidence/splits.json)

This is separate from solving wiring. Compare 648 TST, BTST and literal
CMP/condition combinations. One taken branch must finish one whole
action; fallthrough can reuse flags. Minimize summed dispatch clocks
under uniform input words, then bytes. Check every returned chain with
scalar flag execution independently of the packed truth columns.
These tasks measure compiler work, not actual search frequencies.

| Contract | Words checked | Growth CPU ms | Whole-parent refutation ms | Early refutation ms |
|:--|--:|--:|--:|--:|
| Tactical types | 16,384 | 215 | 4,450 | 242 |
| D32 clipping | 65,536 | 348 | 2,361 | 349 |
| TT mate adjustment | 65,536 | 433 | 1,638 | 430 |
| Q minimum victim | 65,536 | 404 | 7,269 | 392 |
| Phase bucket | 256 | 153 | 6,880 | 162 |
| Held-out evasion classes | 57,344 | 293 | 6,821 | 317 |

All prices tied. Starting with one word per action and refuting the
cheapest wrong parent took 81 counterexamples and **2,041,433**
compositions. Refuting a proposed split before composing it needed 123
counterexamples but only **3,304** compositions, the same as full-column
growth. Early refutation computed only 655 of 3,888 tables, yet total CPU
was 1.892 vs 1.846 seconds. Prefer full enumeration for these cheap
finite columns. Freezing just the tactical producers reduced the broader
consumer to 30 tests and six compositions, recovering the same minimum
in 250 ms. The gain over cold search was smaller than the original
construction cost. No case here invents a new instruction or loop.

## Automatic passes

[Narrow rewrite sweep](sweep.py) · [coverage](evidence/sweep.json)
· [wider context](context.py) · [certificates](evidence/context.json)
· [assembler adapter](pass68.py) · [timings](evidence/auto.json)

Scanning sized, linked engine symbols gave a more modest answer than
the hand-selected loops. With all register words, flags and the optional
store live, the narrow grammar could lift 1,664 of 19,682 instructions
on H64 and 897 of 13,879 on H112. Only 92 and 23 two/three-instruction
windows qualified. No strictly shorter equivalent was found.

With byte origins and locked opaque effects, we could inspect 15,970
and 11,211 instructions. A proposed deletion must preserve **every**
data-register input to a locked effect, including effective addresses,
and all registers and flags at exit. Stop at branch targets, jumps,
calls, unsupported effects and symbol boundaries. At radii 1/2/4/8/16/32,
H64 found 14/17/23/23/23/23 deletions among 3,046 candidates; H112
found 2/4/11/11/11/11 among 1,825. For example, `LEA` preserves the
flags of the preceding word load in `is_square_attacked`, making a
second test redundant. Twelve H64 hits were in table initialization.

Reassembling the untouched GCC output and preprocessed assembly
reproduced each control resource. The adapter matched symbols and
offsets to assembler listings, checked for interior labels, reverified
overlaps, edited only pinned streams and checked the linked instruction
spans again. All 34 deletions survived. H64 saved 64 resource bytes
and **53 ticks** (163,384 → 163,331); H112 saved 32 bytes and **46
ticks** (187,498 → 187,452). Both improved every subset but missed
the gate by a wide margin.

### Replacing expensive operations

The [mask search](masks.py) targets every immediate long AND on a data
register. It enumerates cheaper programs up to six bytes, grouping
identical byte and NZVC effects. It also tries moving a zero producer
earlier in the block. For example, `SWAP; CLR.W; SWAP` replaces a
`#65535` mask in 12 instead of 16 clocks. A zero before a partial load
can do better, but only if it preserves every input, including the load's
index. If a later branch still reads the sign, a byte load's sign is
wrong for the zero-extended result. The solver can add `TST.L`.

| Width | Sites | Improved at radius 0 / 1 / 2 / 4 / 8 | Disjoint edits | Resource saved | Panel ticks | Fewer ticks |
|:--|--:|:--|--:|--:|--:|--:|
| H64 | 431 | 87 / 91 / 95 / 103 / 121 | 116 in 23 symbols | 128 bytes | 163,256 | 0.0783% |
| H112 | 217 | 51 / 55 / 59 / 67 / 74 | 68 in 21 symbols | 64 bytes | 187,374 | 0.0661% |

[Proofs, recipes and linked panels](masks.json). Search and assembly
mapping took 2.29/1.41 CPU seconds (H64/H112), excluding disassembly,
build and guest. Re-solve after the preceding accepted proof, then
check the emitted streams and the linked instructions. All subsets
improved. Again, reject both. These panels were measured independently
of deletion and of T/N. Adding the percentages would double-count
some opportunities.

**Conclusion.** The compiler can find and install verified improvements
across the codebase. More context helps some real sites, but finding
184 cheaper replacements still bought less than 0.08% on either player.
The most promising next step is to search how values are **produced**
across a hot call, including table layout and the cost paid by callers
that don't use the extra result. The T ablation gives a quantitative
reason to prefer that over another doubling of the local window.

## Reproduction

From the repository root, use Git, Python 3.12+, the W2/v34/P1 evidence
and the base revision in Git. Each destination must be empty.

```bash
python3 -B heracles/soft/next/restore_next.py W64_s2-unroll p1-joined heracles/build/n1-h64
python3 -B heracles/soft/next/restore_next.py W112_s2-loop p1-joined heracles/build/n1-h112
```

[Restore](restore_next.py) pins the S3 manifest and P1 decision, checks
the selected header, applies the archived delta, verifies all 38 files
and prints the flags for the [Mac build](../../review/measurement/w2/README.md#extracting-the-tested-source).
`joined` uses original S3 order; `batch` and `p1-batch` are H112 N
alone. Build each H112 variant from its parent, not by stacking the
combined patch over the N patch.

On the research laptop, the [verified rebuilds](seal.py) are under
`heracles/build/soft/next/restored/`, including
`W64_s2-unroll-p1-joined.dsk` and `W112_s2-loop-p1-joined.dsk`.
All six fresh builds reproduced the UCI executable, resource fork and
full 819,200-byte disk after restoring the five recorded HFS dates.

```bash
n1() {
  powerprofilesctl launch -p power-saver -r N1 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/next/$1" "${@:2}"
}
n1 seal.py
n1 masks.py
n1 seal.py rebuild
```

Replay verifies hashes, recomputes prices and the small exhaustive
experiments, reconstructs depth-three feasible sets via the index,
rechecks witnesses, linked certificates and player decisions, then
compares generated trees against patch restores. Rebuild uses the
archived patches in new directories. Neither command reruns a match.
The research environment uses the [W2 prerequisites](../../review/measurement/w2/README.md#reproduction-on-the-research-machine)
and pinned Retro68, Max Plus, ROM and System 6 hashes.

For fresh measurements start with an empty `heracles/build/soft/next/`
and run these guarded steps in order. The runners validate cached
builds. `seal.py freeze` was used once to create `evidence/` and refuses
to replace it. `grown` and `combined` are rejected historical controls.

```bash
n1 census.py
n1 anchors.py
n1 windows.py
n1 scale.py
n1 splits.py
n1 neural.py
n1 gates.py neural
n1 checks.py views
n1 reader.py
n1 tactics.py
n1 generate.py
n1 gates.py main
n1 checks.py picks
n1 gates.py transfer
n1 ablate.py
n1 gates.py combined
n1 gates.py 64
n1 checks.py entries
n1 gates.py 112
n1 gates.py p1-64
n1 gates.py p1-112
n1 checks.py p1-views
n1 sweep.py
n1 context.py
n1 pass68.py
n1 masks.py run
```

`masks.py freeze` independently recorded the later mask trials. Its
replay checks the pinned record, every proposed replacement, constraints
on the original input stream, unchanged panel traces and the stop rule.

Jobs share a one-logical-CPU ceiling. Each scope runs at low priority,
capped at 60% of a CPU, with one-second temperature monitoring and
suspension at 80°C or sensor loss. Resume requires four readings at
or below 77°C. The peak during the two P1 qualification runs was 76.5°C.
