# P2 · What a multi-exit optimizer has to remember

The faster move picker improved fixed-work throughput by **1.703% at
H64 and 1.449% at H112** over [Lasso](../lasso/README.md). Most of
this gain was available without assuming a special array layout.
The new compiler result is different: locally dominated code can be
the **only** way to fit several exits into the remaining bytes. The
useful information is which exits can share the **same machine code**.

[Protocol](plan.md) · [lab log](ledger.md) · [selection](evidence/choice.json)
· [evidence manifest](evidence/hashes.json) · [source extraction](#reproduction)

## Player results

Same System 6 / 4 MiB Macintosh Plus target, search, weights, caches,
book, and 7.8336 MHz 68000 as the previous experiment. Every row
matches the parent submissions within its width. Only the 56 ordinary,
96 late and 96 second searches count toward time. Throughput uses
`old ticks / new ticks − 1`; acceptance uses **tick reduction** ≥0.2%
and a strict improvement in every subset, on both panel and full.

| Width / version | Ordinary | Late | Second | Total ticks | Throughput vs Lasso |
|:--|--:|--:|--:|--:|--:|
| [64 Lasso](../lasso/evidence/W64_s2-unroll-joint-compact.json) | 690,078 | 933,146 | 741,818 | 2,365,042 | — |
| [64 dual](evidence/W64_s2-unroll-dual.json) | 681,015 | 918,288 | 731,645 | 2,330,948 | +1.46267% |
| [64 local](evidence/W64_s2-unroll-local.json) | 679,511 | 915,868 | 730,051 | **2,325,430** | **+1.70343%** |
| [112 Lasso](../lasso/evidence/W112_s2-loop-joint-compact.json) | 807,063 | 1,069,926 | 868,289 | 2,745,278 | — |
| [112 dual](evidence/W112_s2-loop-dual.json) | 797,953 | 1,055,370 | 858,205 | 2,711,528 | +1.24469% |
| [112 local](evidence/W112_s2-loop-local.json) | 796,448 | 1,052,975 | 856,642 | **2,706,065** | **+1.44908%** |

The two selected `local` players searched 20,464,839 and 20,465,055
nodes. Endpoint gains over the original W2 measurements are **7.05938%
and 7.03941%** respectively. These include the earlier P1 rematch.
They say nothing directly about Elo or time management. H112 remains
the preferred width on earlier game evidence.

### What changed at the join

The [H64 census](evidence/demand.json) traced 1,406,745 remaining
picker calls and 8,203,073 comparisons. The operator chose this region,
the four contract families and the strict signed first-maximum scan.
The [solver](scatter.py) searches backwards over simultaneous word
assignments to both arrays and the return register. It enumerates
signed address adjustments, groups equivalent prices and joins the
swap and keep exits by traffic. Singleton and no-update paths share
the keep code. GCC allocates caller registers and pays for spills.

For paired buffers the operator already knew the 32,768-byte spacing;
the solver found `LEA 32766(An),An` from the **postincremented** winning
score address to the corresponding move. It can now address both
scores at displacement −32,768. This is a measured deterministic
realization of a suggested contract. There were no model requests.

| [H64 panel](evidence/W64_s2-unroll-panels.json) | Interface | Ticks | Resource bytes | Synthesis CPU ms |
|:--|:--|--:|--:|--:|
| Lasso | public stack call | 157,041 | 154,809 | — |
| `stack` | same call | 156,621 | 154,809 | 4.68 |
| `pair` | private register call, paired | 155,388 | 155,102 | 18.35 |
| `dual` | inline, independent arrays | 154,681 | 155,014 | 6.08 |
| `local` | inline, paired | 154,313 | 155,058 | 19.21 |

The paired increment passed both H64 tests. On [unchanged H112
transfer](evidence/W112_s2-loop-panels.json), the panel fell from
177,645 to 177,290: 355 ticks, **one short** of the required 356.
The full saving was 5,463 ticks (0.20147%). Treat these designs as
tied at H112 under the rule; use the fastest frozen selection `local`
for subsequent work. Both qualify over Lasso independently.

All six implementations passed 5,355 interpreter selections each on
a separate no-book disk. The [oracle](probe_picker.c) checks every
word after picking, including stale tails, strict ties, extreme values
and intervening changes. [Linked checks](check_picker.py) compare all
four sites with the diagnostic build and independently encode every
inline instance under its actual register assignment. All four full
builds passed 299 JIT and 51 interpreter submissions, 11 host and three
guest perfts, installed table and memory checks, 2 MiB TT, 256 KiB eval
cache and startup within 2,400 ticks.

| Selected | Resource / diagnostic bytes | Disk free | Free heap | Minimum free stack | Boot ticks JIT / interpreter |
|:--|--:|--:|--:|--:|--:|
| H64 | 155,058 / 155,270 | 2,048 | 166,220 | 34,184 | 1,560 / 1,560 |
| H112 | 156,917 / 157,058 | 0 | 217,196 | 33,552 | 2,160 / 2,160 |

H112 has **267 production bytes and 126 diagnostic bytes** remaining
before 157,184. A source-level byte estimate is not a fit test.

## Compiler results

### Independent arms

[Forks](forks.py) uses a fixed split, 63:37 traffic, different address
live-outs and an immutable read. With a shared setup held fixed, sum
the two installed sizes but weight clocks per arm. No pruning across
different setups. An independent Cartesian price oracle agreed on 144
continuation pairs and 15,970 admissible children at both [k=1](evidence/forks1.json)
and [k=2](evidence/forks2.json). Union, hot-only, plain Pareto and
path-keyed retention lost zero frontiers against all reachable repairs.
Keeping just minimum clocks lost a feasible point on every pair.

At k=2 even retaining plain frontiers took 0.599 CPU seconds and the
path keys took 4.183. Direct regeneration at each state took 0.327.
It also removes dependence on a particular decomposition. Factoring
64 arms by [incremental Pareto composition](front.py) took 87,690
pairings over 12 continuation patterns, peak intermediate frontier 45.

### Shared terminals

[Change one assumption](cover.py): several dispatch edges can use
the same body. Dispatch price is fixed; count the installed body once
and its clocks for each using edge. No new dispatch, fall-through,
partial overlaps or variable branch distances. Enumerate all 0–3
address instructions plus RTS. Among 630 pairs of 36 tasks there are
7,026 cap decisions. The [first counterexample](evidence/cover.json)
has six bytes left. A body doing both jobs fits; two separate bodies
require eight. Neither job would retain that body independently.

| Local retention before sharing | Missed pair frontiers | Wrong decisions |
|:--|--:|--:|
| One program per local price point | 207 | 284 |
| Every tie at every local frontier point | 201 | 273 |
| One exposed instruction + incoming state | 17 | 25 |
| Two exposed instructions + incoming state | 0 | 0 |
| Coverage masks | 0 | 0 |

With a fixed set of installed terminals, each edge should dispatch to
its cheapest compatible body. A body dominated in both costs by a
superset of its coverage is dispensable. [Recursive dispatch](dispatch.py)
tries each possible fastest body first. [Ordered dispatch](ordered.py)
instead processes bodies once in increasing clock order. Install or
skip; on install, assign **all** still-uncovered compatible edges.
At a fixed prefix and remaining mask the future is identical, so
prune price pairs there. Discard masks no remaining body can cover.
This proof relies on equal per-body latency for all admissible edges.

| Edges | Final prices | Partition CPU s | [Recursive](evidence/dispatch.json) CPU s | [Ordered](evidence/ordered.json) CPU s | Ordered peak masks |
|--:|--:|--:|--:|--:|--:|
| 12 | 15 | 0.111 | 0.055 | 0.019 | 228 |
| 20 | 27 | — | 1.830 | 0.248 | 1,834 |
| 28 | 32 | — | 11.815 | 0.768 | 5,523 |
| 32 | 35 | — | >20 (stopped) | 1.901 | 9,846 |
| 36 | 34 | — | — | 2.345 | 12,602 |

All solvers matched the independent pair oracle and each other on
completed overlapping scales. These are single-machine observations
for one bounded family. The main scaling pressure was intermediate
coverage masks, not the number of final price points.

### Disk and staging

[Compression](packing.py) used the existing v35 raw DEFLATE format on
installed CODE 2, including relocation effects. On [26 applications](evidence/packing.json),
isolated span compression missed whole-resource deltas by up to 26 B
and falsely admitted three of 792 budget decisions. Full payload
compression cost median 3.30 / 2.23 ms CPU. Use local estimates for
ordering, reprice whole finalists. H112 Lasso's 50,356 B payload
became 29,244 B wrapped. This **gross** saving excludes bootstrap,
heap and startup costs. No compressed player is claimed here.

[Staging](staging.py) reconstructs the H112 Lasso dispatch from the
inputs to lazy sync, checking full host traces and linked loops. Of
[7,802,252 reads](evidence/stage.json), 2,241,114 differed from the
root bucket. Generously deleting the selected root loads and checks
buys 0.202% of clocks, 0.279% including selected consumer operands
and about 0.447% including midgame producer work. Drop this particular
operand-patching proposal. Another 0.596% is fixed-trip loop control,
also removable by static expansion given enough space.

## Reproduction

Use fresh directories, Git and Python 3.12+ with the
[parent prerequisites](../lasso/README.md#source-extraction).
`dual` selects the independent-array control. The deltas apply to
`joint-compact`, not to each other.

```bash
python3 -SB heracles/soft/paths/restore_paths.py W64_s2-unroll local heracles/build/p2-h64
python3 -SB heracles/soft/paths/restore_paths.py W112_s2-loop local heracles/build/p2-h112
```

| Selected disk | SHA-256 |
|:--|:--|
| `W64_s2-unroll-local.dsk` | `6c88300dd940ce6bded5a7bbce9b381dabfa35f2483b2fabf0f32ff51efcb4a6` |
| `W112_s2-loop-local.dsk` | `5a69e12cd961c358daee2a6bdc86a57b9c1075d8061cb408dd47c54acb601c77` |

On the research machine:

```bash
p2() {
  powerprofilesctl launch -p power-saver -r P2 -- nice -n 15 \
    /home/corban/chessmaster/.venv/bin/python -B heracles/recursive/caller/guard.py \
    "heracles/soft/paths/$1" "${@:2}"
}
p2 seal.py
p2 seal.py rebuild
```

Replay regenerates decisions, bounded frontiers, patches and source
trees, and checks recorded results. Rebuild compiles four fresh trees,
restores HFS timestamps, checks programs, linked sites and all disk
bytes and writes to `heracles/build/soft/paths/restored/`. To rerun
the measurements use new scratch space, the prior Lasso builds for
`packing.py` and the v35 resource parser:

```bash
p2 workshop.py
p2 demand.py
p2 forks.py
p2 cover.py
p2 dispatch.py
p2 ordered.py
p2 picker.py
p2 run_picker.py screen
p2 check_picker.py 64
p2 run_picker.py select
p2 run_picker.py 64
p2 run_picker.py 112
p2 packing.py
p2 staging.py
```
