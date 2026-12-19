# Learning the update rule · R15–16

2026-12-18 · [Original question](../ORIGIN.md) · [reply history](../reply/README.md)
· [previous guest test](../cost/README.md) · [R15 plan](R15.md) · [R16 plan](R16.md).

**Retain X01.** A learned four-state memory made **13.3% fewer errors**
than remembering just the most recent write. It occupied **4 KiB**
instead of **12 KiB**. But when the dense memory actually changed a
reduction, the byte reproduced that decision only **49.1%** of the time.
The complete players disagreed on **23/128** warm submissions. Both fit
comfortably on the Plus and the byte showed no clear timing advantage.
This is an experiment in learning and compiling a stateful operation.
Neither memory has earned a place in the tournament player.

## R15 · A word of history

X01 often gives a late quiet move a shallower search. If it looks
good enough, it gets a full-depth retry. Reducing less can catch a
defense the shallow test would miss, but can also spend the budget
on bad moves. R10's ordinary history **H** is X01's. Its second
history **C** is conditional on the opponent's last move. We use the
R10 rule that substitutes `H + 4C` for H **only** at the late-move
reduction (LMR). The motivation for starting here is that the consumer
needs just one lookup, unlike scanning the remaining quiets.

[Recorder](record.py) · [observer](words.h) · [exact update](inputs.py).
At X01's ninth turn after the opening in each available public R01 leg,
restore the board by playing the prefix, including **all eight previous
X01 searches** at their historical stops. Maintain C alongside X01
without using it. At 98,304 counts record every eligible reduction query:
non-PV, outside check and mate windows, non-null previous move, depths
3–6, legal ordinal at least three and the normal X01 LMR tests. The
fork is independent of the match result. Two fit legs ended too early.
The 128 overlapping check submissions matched R10.

A cell lives at `[previous destination][reply destination]`. A tag
specifies the two colored pieces, **not their origins**. A miss reads
as zero without evicting; a write to another tag starts a new history.
Record the word of writes since that reset: `a`…`i` win, `A`…`I` loss
(tried before a quiet cutoff), magnitude `min(16 × depth²,1200)`, `i`
including all deeper writes. The dense update subtracts
`floor(C × magnitude / 8192)` after adding the signed bonus, saturating
the result at ±8000. A `.` ages C by dividing by four toward zero on
search entry. Seven consecutive ages can discard the word. Require
replay to match live C, including negative rounding.

| Sample | Pairs | Forks | Queries | With a word | Distinct words | Longest |
|---|---:|---:|---:|---:|---:|---:|
| [Fit](evidence/fit.json.gz) | 640 | 1,278 | 19,825,659 | 2,823,586 | 155,854 | 263 |
| [Tune](evidence/tune.json.gz) | 128 | 256 | 3,872,746 | 569,979 | 38,330 | 407 |
| [Check](evidence/check.json.gz) | 256 | 512 | 7,781,198 | 1,155,177 | 73,126 | 222 |

The 31,479,603 queries include misses. Each row saves opening, leg,
ply, endpoint, blank count and tuples of word index, H, R, cap and
multiplicity. R includes the child-check decrement, so the action
is `clip(R − floor((H + 4C)/2048), 0, cap)` with `cap = depth−2`.
H is the actual input, including the picker’s saved score where used.

## Learning the machine and its numbers together

[Exhaustive fitter](automata.py) · [costs and decoders](evidence/optima.json.gz)
· [frozen machines](evidence/machines.json). Collapse write depths
to shallow (1, 2) and deep (3+), retaining sign and the aging event.
This gives **90,504** distinct fit strings. The same string may require
different actions: pool a **loss vector** over possible outputs, not
a majority vote on a single label.

1. Enumerate the monotone transitions in the plan: 40 ordered loss
   pairs × 46 ordered win pairs × 2 ages = **3,680** machines. The
   six last-write controls use the same symbol and output budgets.
   For exact prefix sharing, the vector of states of all 3,686 machines
   is itself a state. Merge equal vectors; extend them by one letter
   on demand. This is an offline calculation.
2. For each machine, add costs by final state. Neutral decodes to zero.
   The negative magnitude is independent of the two ordered positive
   magnitudes. Minimize over 16 and 136 choices respectively, equivalent
   to testing 2,176 readouts per machine. That covers **8,007,680**
   recurrent programs per loss. All costs and partial sums are integers
   below 2⁵³ even in the binary64 matrix products. Ties follow the plan.
3. Fit once to the number of **wrong applied reductions**. In a separate
   fit use absolute numerical error on C; then hold those transitions
   fixed and refit only their action readout. Both recurrent optima
   were unique among the 3,680 transition sets for their own loss.
   The check set did not select which program to deploy.

The action fit, machine 1857, is below. Columns give the previous state,
cells the new state. States are labeled by the numbers they emit.

| Input | −144 | 0 | +64 | +400 |
|---|---:|---:|---:|---:|
| Shallow loss | −144 | −144 | 0 | +400 |
| Deep loss | −144 | −144 | −144 | +64 |
| Shallow win | −144 | +64 | +64 | +400 |
| Deep win | +64 | +400 | +400 | +400 |
| Age | 0 | 0 | 0 | +64 |

The last-write fit uses **the same four numbers**. The difference
is in what the machine remembers. A deep win from neutral followed by
a shallow loss (`cA`) leaves it at +400, while last-write emits −144.
For H = 600, R = cap = 1, the former cancels the reduction and the
latter keeps it. Dense C here is 128, which also keeps it. Persistence
is useful in aggregate, not on every sequence. Conversely, a shallow
win cannot dislodge the negative state. It can persist until a deep
win, age or replacement.

### Accuracy and its denominator

[Fit](evidence/fit-loss.json) · [tune](evidence/tune-loss.json) ·
[check](evidence/check-loss.json). Errors against dense C. The right
four columns are check only: revert to X01 on a changed action, change
where C would not, change differently, and sum of absolute C errors.

| Program | Fit errors | Tune | Check | Miss | Added | Other | Sum abs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Neutral (X01) | 305,491 | 61,259 | 126,278 | 126,278 | 0 | 0 | 328,704,145 |
| Last write | 230,423 | 46,378 | 96,004 | 66,123 | 22,074 | 7,807 | 260,674,147 |
| Value / redecoded | 200,025 | 40,159 | 83,503 | 51,464 | 21,611 | 10,428 | 235,085,103 |
| Action | 198,618 | 39,889 | 83,219 | 55,690 | 18,979 | 8,550 | 237,273,339 |
| Per-query oracle | 1,154 | 207 | 467 | 53 | 0 | 414 | 24,022,254 |

* **85.15%** of check queries had no word. The byte agreed with dense
  on 98.93% overall, versus 98.38% even without reply memory. Of the
  **126,278** decisions differing from X01, it reproduced **62,038**
  exactly. Of its own **89,567** departures, 69.26% matched dense.
* Check action minus last-write error rate: **−0.16431 percentage
  points** [−0.17625,−0.15236]. Against numerical training:
  **−0.00365** [−0.01236,+0.00506]. Refitting the numerical machine's
  readout for action gave the identical decoder (−144, 0, 64, 576).
  Pointwise 95% t intervals on the ratio of total differences to total
  queries, linearized by opening, conditional on the fit. These starts
  have been used before. Neither fit was trained on chess outcomes.
* The oracle knows the target on **each query** and can use the whole
  signed magnitude grid there. Its small residual loss shows that the
  grid alone cannot explain most errors. It does not isolate the effect
  of binning, four states, transition restrictions or sharing a decoder.

### From a word to one byte

[Generator and exhaustive C test](encode.py) · [compiled tables](evidence/byte.h).
There are 12 possible previous colored pieces and six reply types of
the opposite color. Number those 72 owners from 0 to 71. The byte is
`3 × owner + offset` with offsets 1, 2, 3 for negative, positive, strong;
zero is universal neutral. Of 256 byte values, 217 are used. Subtract
the requested owner's base modulo 256. Offsets 1…3 hit; zero also
decodes neutrally, as does any larger difference. A neutral hit and a
miss always update identically, so forgetting the owner when neutral is
**exact relative to the new machine**. Compressing C to this machine
is a behavior change. The arrays total 273 bytes including a 217-byte
age lookup. Test all 72 × 217 accesses and writes at both ends of each
write class, plus all ages. The packed policy needs no word log.

### Transfer to a second consumer

[Paired reads](reuse.py) · [ordering loop](order.h) · [records](evidence/reuse.json.gz)
· [results](evidence/reuse.json). On the 128 R10 check histories run
the byte code and dense C beside X01. Reproduce all **1,942,987**
reduction queries from the word trace. At **599,066** first ordinary
quiet offers, do the full rival scan with each memory. Either take the
strict winner unconditionally, or use the frozen R10 joint veto. The
byte was never trained for this. Neither choice changes the X01 tree.

| Rule | Dense swaps | Byte swaps | Same B | Miss | New | Different B |
|---|---:|---:|---:|---:|---:|---:|
| Always | 101,364 | 83,557 | 56,371 | 35,192 | 17,385 | 9,801 |
| Joint | 81,526 | 73,094 | 48,491 | 24,942 | 16,510 | 8,093 |

The byte matched **59.48%** of dense joint swaps. On the 65,300 with
positive dense support for B, it matched 39,276. Of these positive
swaps, 28,096 used a different origin from the latest winning move at
that address, and the byte reproduced 16,205. No same-origin flag
differences contributed to these totals. The raw union records store
A, H, both signals, legal count, phase, then each rival's move, slot,
H, both signals, previous dense winner if positive and joint decision.
They allow checking the contest between both selected rivals, not
rebuilding the entire move array without the engine.

## R16 · Full searches change what gets remembered

[Policy](policy.py) · [standalone X01 patch](evidence/byte.patch) ·
[intervention](feedback.py) · [observer](feedback.h) ·
[first divergences](evidence/feedback.json.gz) · [totals](evidence/feedback.json).
Restore the same 128 ninth-turn states for three 98,304-count searches:
X01, dense C and byte, LMR only. All three accumulate **both** memories
on the trajectory they actually search. Before each reduction compute
all three post-clamp answers. In each pair the first difference must
match from either direction, including query number, node count,
post-move hash, ply, move, H, R, cap, both signals and all reductions.
Match R10 endpoints, depth-eight counts and dense shifts, and R15's
per-fork X01 word predictions. Check each byte endpoint including d8
with a separate byte-only build using X01 during historical warmup.

| Tree | Queries | Dense vs X01 | Byte vs X01 | Byte vs dense |
|---|---:|---:|---:|---:|
| X01 | 1,942,987 | 18,901 / 12,498 | 12,317 / 9,858 | 7,779 / 12,902 |
| Dense | 1,949,779 | 19,496 / 12,552 | 12,968 / 9,923 | 7,776 / 12,858 |
| Byte | 1,953,114 | 19,033 / 12,535 | 12,650 / 10,196 | 7,756 / 12,995 |

Cells show smaller / larger reductions **within** a tree. All pairs
diverged in all 128 searches. The last column below gives median
counts at first divergence when the submission changed / stayed.

| Compared with | Move | Score | Depth | Any return field | First difference |
|---|---:|---:|---:|---:|---:|
| Dense vs X01 | 27 | 113 | 68 | 115 | 5,619 / 7,760 |
| Byte vs X01 | 27 | 111 | 64 | 111 | 6,943 / 6,851 |
| Byte vs dense | 23 | 104 | 60 | 105 | 6,553 / 8,859 |

The two 27s disguise different moves: 91 all agreed, 10 only dense
changed, 10 only byte changed, 14 both changed identically, three
returned three different moves. A first divergence is a common point
of departure. Its isolated effect is not the full effect of a policy.

## Linked guest

[Build and replay](linked.py) · [resource record](evidence/byte-disk.json)
· [traces and images](evidence/byte.json.gz) · [guest analysis](evidence/linked.json).
Use a private patched X01 disk and the unchanged R13 guarded serial
Retro68 adapter. Max Plus .95, System 6, 4 MiB, autolaunch. Preserve
the 2 MiB transposition table and 256 KiB evaluation cache. Reuse
R13's 16 public pairs: full board history but **no searches** before
turn nine. Force the recorded moves between turns. The third search
inherits the first two. These timings do not use the warmups above.

* All **96 JIT + six interpreter** submissions matched the host down
  to move, score, depth and count. All 4,096 bytes matched on every
  return. All six repeat tick counts agreed. The host also matched
  every emitted iteration of a separate unpacked tag/state build and
  passed 11/11 perft positions, 16,675,186 nodes.
* Resource fork **144,287 bytes**, +1,133 vs X01, +256 vs dense.
  Installed **12,800 free** of 819,200 (same as dense, 1,024 less than
  X01). Linked `g_ctx` +4,096 vs X01, −8,192 vs dense. Minimum sampled
  free heap 435,420; smallest unchanged stack prefix 44,332 bytes,
  not a worst-case guarantee.

| Counts | Searches | Byte ticks | vs X01, % | Moves | vs dense, % | Moves |
|---|---:|---:|---:|---:|---:|---:|
| 16,384 | 64 | 107,076 | +0.638 [+0.302,+0.975] | 6 | +0.037 [−0.420,+0.495] | 5 |
| 98,304 | 32 | 348,201 | +0.720 [−0.813,+2.253] | 9 | +0.126 [−1.284,+1.535] | 10 |

Matched openings and count allowances, potentially different trees.
Pointwise 95% paired t intervals on ratios of tick totals as in R13.
RAM savings did not produce a measurable time saving. There is no
reason from these results alone to replace dense C with this copy,
or to spend a match on imitating C better. Test whether the memory
predicts **which moves benefit from depth**, including a no-memory
control. Ultimately the player has to win games.

## Reproduction and boundaries

The [portable reader](audit.py) runs on Python with python-chess,
NumPy and SciPy, assertions enabled. From `heracles/recursive/state`
in the repository or a clean audit extraction, on this laptop:

```sh
OPENBLAS_NUM_THREADS=1 python3 -B ../control/thermal.py run /home/corban/chessmaster/.venv/bin/python -B audit.py
```

The reader reconstructs the reductions as intervals, enumerates the
grammar independently, composes suffix maps backwards and solves the
ordered decoder with suffix minima. It checks both loss tables for
every machine, legal prefixes, check statistics, owner encodings,
first differences, the X01 diff, guest resources, sample images and
tick ratios. The archive contains observations and generated sources;
it does not contain the ROM, OS disk, toolchain, full X01 or emulator.
The reader does not claim to reproduce a guest execution from hashes.

Engine reproduction requires a fresh research copy with all prior
inventories, pinned X01 and its original public histories. Start
with an empty `state/evidence/` there and use the same guard command
with `run.py` for R15. R16 uses `closed.py` **on the original frozen
R15 inputs** and requires the R13 build and guest environment. Trace
files include the run scope, so a new R15 run changes the input hashes
in later records even if the fitted programs agree. Compare decoded
content, never relax pins on the archived run. `pack.py collect` takes
finished scope IDs; `pack.py DEST.zip` tests a clean extraction before
writing the inventory or archive. Evidence creation is exclusive.

The thermal logs cover scopes **709200, 716929, 717919, 723959**.
One aggregate logical CPU, two-second sampling, pause at 82°C or loss
of sensor, resume after three readings at or below 78°C. 268 readings,
mean 78.12°C, peak 87.125°C, 16 hot pauses; all 37 readings ≥82°C
held. The trigger is not a hard temperature ceiling. The peak was
during startup cooling on an unsuccessful preflight: importing `learn`
resolved to the older control experiment. Renamed the new module to
`automata.py` before fitting. That preflight produced no model or
observations. Packaging and independent checks run under separate
guarded scopes. No new starts, match, timed stops or blind access.
