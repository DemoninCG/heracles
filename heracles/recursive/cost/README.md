# What it costs to ask for a quiet reply · R13–14

2026-12-18 · [Original research question](../ORIGIN.md) ·
[learning the reply rule](../reply/README.md) ·
[guest protocol](R13.md) · [short-list protocol](R14.md).

**Keep X01.** On Max Plus at 98,304 counts, compiling the learned
decision backwards saved **1.84% of the whole search** relative to
evaluating it directly. That still left a **4.65%** guest time cost
relative to the current player. Maintaining the reply table alone
cost **0.26%**. The expensive part is asking which of many possible
defenses to try next. No games, timed stops, player selection or
opening additions in these two experiments.

## R13 · Measuring the linked player

The previous experiment conditioned X01's ordinary from/to history
H on the opponent's last piece and destination. The player learns a
second history C, tagged by both colored pieces. The **always** policy
lets the best remaining move by `H + 4C` displace the first ordinary
quiet if strictly better. The **joint** policy learns when to veto that
exchange. It compares a learned rank of C on the incumbent and the H
gap with a threshold set by phase and the number of legal moves already
tried. [R12](../reply/README.md#r12--executing-a-learned-rule-backwards)
uses a conservative memory bound and inverts the learned rank to avoid
reading most of C. Here we pay for keeping those bounds, computing the
decision and executing the rest of the actual player.

* [Build](disks.py) · [serial adapter](guarded_podman.py) ·
  [manifests, flags and filesystem fields](evidence/linked.json).
  Baseline is the pinned X01 disk, originally built in the exact
  worktree. For the other seven disks copy its sources privately,
  apply the [frozen diffs](../reply/evidence/build.json) and where
  applicable their [incremental rewrites](../reply/evidence/bounds.json.gz).
  The additional [shadow control](evidence/shadow.patch) maintains C
  on quiet cutoffs including tried losers, and ages it on entry, with
  no consumer. Require all non-search source pins to match X01.
  Retro68 `-m68000 -O3`, identical caches, FE network and book.
* [Bench](bench.py) · [prefixes](evidence/prefixes.json) ·
  [mailbox](../../match/mac_driver.py). Boot System 6 from private
  copies. Restore the ready snapshot, start a new game, and play **all**
  recorded moves up to X01's ninth turn after the opening. Search at
  16,384 counts twice and 98,304 once, forcing the actual recorded two
  plies between searches. No prior search before turn nine, no book,
  clock or depth limit. Turn eleven inherits two policy-specific
  searches on a common board history. This is a different warmup from
  R10. The two budgets also differ by turn and state.
* Use both legs of 16 public opening pairs, 768, 784, …, 1008. All
  **768** Max Plus JIT returns and the **48** interpreter repeats
  (first pair) matched their host's legal move, score, completed depth
  and count. Clock scale .95. Each host passed all 11 perft cases,
  16,675,186 nodes. For the three matched comparisons, require every
  emitted host iteration and final record to agree, including scores,
  best moves and cumulative counts.
* With six C builds, compare all 4,096 values and tags byte for byte
  at **612** guest returns, including the interpreter repeats. On the
  two bounded builds include all 1,024 headers and check against live
  cells. Compare the common part with the corresponding direct build.
  Read guest RAM using symbol offsets relative to the mailbox; the
  guest binary has no measurement hooks. The host writes a canonical
  big-endian image to a separate stream after each search.

### Guest ticks

[Analysis](price_guest.py) · [numbers and input pins](evidence/cost.json).
Use elapsed ticks from the guest's `search_go`, including history
aging. Host thermal holds, disk boot, replay and memory reads are
outside that measurement. Ratios of totals; pointwise 95% t intervals
on the ratio linearized by opening (16 clusters). For total ratio
`q = sum(a)/sum(b)`, use `sd(a_i − q b_i) / (sqrt(16) mean(b_i))`
on paired opening totals. The intervals describe variation across
these starts, not error in the emulator's clock model.

**Matched computations.** Negative means faster. The full joint and
bounded joint agree on every submission for both budgets. The same
holds for always and for X01 versus shadow.

| Contrast | 16,384 change, % | 98,304 change, % |
|---|---:|---:|
| Maintain C vs X01 | +0.352 [+0.328,+0.375] | +0.257 [+0.240,+0.274] |
| Bound always vs direct | −1.899 [−2.075,−1.724] | −1.605 [−1.719,−1.492] |
| Bound joint vs direct | −1.930 [−2.105,−1.756] | −1.843 [−2.052,−1.633] |

**Deployment relative to X01.** Changed policies can visit very
different trees. “Moves” counts submissions differing from X01 out
of **64 / 32**, not timeouts or improvements. Every JIT search used
its full allowance: 1,048,576 / 3,145,728 counts per arm in total.
The interpreter took the same ticks as the JIT on 46 of the 48
repeats and one more tick on each of the other two.

| Policy | 16k ticks | Change, % | Moves | 98k ticks | Change, % | Moves |
|---|---:|---:|---:|---:|---:|---:|
| X01 | 106,397 | — | — | 345,712 | — | — |
| Shadow | 106,771 | +0.35 [+0.33,+0.38] | 0 | 346,601 | +0.26 [+0.24,+0.27] | 0 |
| Always | 112,104 | +5.36 [+3.98,+6.75] | 11 | 366,189 | +5.92 [+4.25,+7.59] | 11 |
| Bounded always | 109,975 | +3.36 [+1.94,+4.79] | 11 | 360,311 | +4.22 [+2.61,+5.83] | 11 |
| Joint | 112,515 | +5.75 [+4.80,+6.70] | 13 | 368,595 | +6.62 [+4.94,+8.30] | 10 |
| Bounded joint | 110,343 | +3.71 [+2.72,+4.70] | 13 | 361,803 | +4.65 [+3.09,+6.22] | 10 |
| C in LMR | 107,036 | +0.60 [+0.17,+1.03] | 7 | 347,764 | +0.59 [−1.04,+2.23] | 9 |
| 2H in LMR | 107,103 | +0.66 [−0.28,+1.61] | 10 | 350,488 | +1.38 [+0.06,+2.70] | 6 |

The LMR consumer changes a late move's reduction by replacing H in its
adjustment with `H + 4C`. It needs one lookup there. The scale control
uses `2H` at that point and has no C. The small number of searches and
different trees make it impossible to tell which has the lower
deployment cost at 98k. None of these timings measures playing strength.

### System 6 resources

Bytes. “App” counts the MacBinary resource fork without timestamps or
padding; the data fork is empty. “Disk free” uses the installed HFS
allocation blocks on the 819,200-byte autolaunch disk. “Added RAM” is
the change in linked `g_ctx`. Free heap is the minimum sampled free
space in the application zone after search. Stack slack is the smallest
unchanged prefix from ApplLimit toward CurStackBase relative to the
start of each replay. A byte comparison can miss restored data; this
is an observation, not a worst-case bound. All arms kept the 2 MiB
transposition table and 256 KiB evaluation cache.

| Build | App | Disk free | Added RAM | Free heap | Stack slack |
|---|---:|---:|---:|---:|---:|
| [X01](evidence/X-disk.json) | 143,154 | 13,824 | 0 | 440,646 | 44,524 |
| [Shadow](evidence/shadow-disk.json) | 143,772 | 13,312 | 12,288 | 427,740 | 44,356 |
| [Always](evidence/always-disk.json) | 144,607 | 12,288 | 12,288 | 426,904 | 43,536 |
| [Bounded always](evidence/bounded-always-disk.json) | 144,930 | 11,776 | 14,336 | 424,534 | 43,624 |
| [Joint](evidence/joint-disk.json) | 144,802 | 12,288 | 12,288 | 426,710 | 44,096 |
| [Bounded joint](evidence/bounded-joint-disk.json) | 145,110 | 11,776 | 14,336 | 424,354 | 44,096 |
| [C in LMR](evidence/reduce-disk.json) | 144,031 | 12,800 | 12,288 | 427,480 | 44,432 |
| [2H in LMR](evidence/scale-disk.json) | 143,217 | 13,824 | 0 | 440,582 | 44,424 |

### What occupies the reply memory?

[Descriptive analysis](occupancy.py) · [after-search snapshots](evidence/occupancy.json).
In the 32 bounded joint snapshots at 98k, 5,921 headers were positive.
Of those, **1,219** no longer had a positive cell. Of 4,702 contexts
with a positive cell, 3,002 had a tight bound and 2,626 had just one
or two positive cells. The two largest per context held 2,965,064 of
3,712,991 positive units. These totals give the same weight to a
context queried thousands of times and one never used. Does a short
list contain what we need *during* search?

## R14 · A destination can matter more than a particular move

[Observer](recency.h) · [census](reach.py) · [query records](evidence/reach.json.gz)
· [full counts](evidence/availability.json). Return to **R10's original
warm histories** and its 16,384-count check sample. Recompute the
bottom-eight sample by hash from completed calls. Match 2,037 fork
returns, all eligible and completed counts, and all 16,102 events and
unedited tail returns. The old event IDs tell the observer when to
copy the row, not which events to retain. It runs alongside X01 and
does not change its decisions.

In each event A is X01's first ordinary quiet and B the strict winner
from the original dense scan. Count whether the **same B** could be
found using:

* **Top:** the largest positive C entries for that previous colored
  piece and destination, breaking ties by ascending reply destination.
  This is a free oracle for maintaining an index.
* **Recent:** the most recent distinct winning (colored piece,
  destination) addresses in that context. Move to front on a quiet
  cutoff, carrying across turns. Losing updates and aging still affect
  the dense values, not recency. A stale slot can waste capacity.

Require positive C(B), using B's actual current value and A's original
C. No reordering of tied rivals. “Exact move” additionally requires
the newest winner at B's address to have been B itself. “No debit”
replaces C(A) with `max(0,C(A))` and requires B to still win strictly.
The right-hand columns count **original** local effects whose B is
available. Earlier/later is among tails where both cut; recovered/lost
is relative to the original fuller referee.

| Addresses | B available | Exact move | No debit | Earlier / later | Recovered / lost |
|---|---:|---:|---:|---:|---:|
| All exchanges | 16,102 | — | — | 601 / 424 | 280 / 144 |
| Positive C(B) | 12,514 | 5,962 | 11,547 | 516 / 334 | 273 / 137 |
| Top 1 | 7,444 | 3,104 | 7,106 | 309 / 216 | 179 / 80 |
| Top 2 | 10,839 | 5,026 | 10,177 | 452 / 294 | 245 / 115 |
| Top 4 | 12,370 | 5,885 | 11,445 | 508 / 332 | 270 / 137 |
| Top 8 | 12,514 | 5,962 | 11,547 | 516 / 334 | 273 / 137 |
| Recent 1 | 3,773 | 607 | 3,611 | 149 / 88 | 110 / 44 |
| Recent 2 | 8,049 | 3,244 | 7,543 | 344 / 190 | 187 / 82 |
| Recent 4 | 11,477 | 5,391 | 10,671 | 481 / 291 | 261 / 123 |
| Recent 8 | 12,465 | 5,941 | 11,508 | 512 / 333 | 273 / 135 |

The newest winner was the existing countermove **14,040/16,102**
times. It is already excluded by the picker. Repeating that move
cannot explain the effect. On **6,552/12,514** positive exchanges
the last winning move at the address differed from today's B. The
four most recent addresses contained 261 of 273 positive recoveries;
requiring the exact move left only **109**. Requiring the exact move
also dropped the corresponding losses from 123 to 34. Sharing can
both help and hurt.

The [three previously chosen examples](../reply/replies.pgn) all
exhibit this distinction. Looking up their last concrete winners
after the census:

| R11 witness | Last winner | Current B | What happened |
|---|---|---|---|
| Recovered | h8–e8 (TT move) | d8–e8 | The other rook cut at +50 against +41. |
| Lost | f1–d1 (countermove and TT move) | a1–d1 | The other rook displaced Be5 and missed the cutoff by one cp. |
| Reversed | e7–d7 | d6–d7 | The queen reached d7 from a different square. The deeper referee rejected the cutoff. |

These are addresses, not evidence that the last concrete winner is
legal now, or that it produced the whole accumulated score. The
short-list counts are conditional on R10 having proposed an exchange.
An actual smaller policy may find a different B, propose new exchanges,
alter later learning or fail to find moves cheaply. Replaying just
the positive cases as though the rest of the search stood still
would miss all four effects.

## Audit and reproduction

From `heracles/recursive/cost` with assertions enabled, Python 3.10+,
python-chess, NumPy and SciPy:

```sh
OPENBLAS_NUM_THREADS=1 python3 -B ../control/thermal.py run /home/corban/chessmaster/.venv/bin/python -B audit.py
python3 -B ../control/thermal.py status
```

The [reader](audit.py) checks the [inventory](SHA256SUMS), reconstructs
sources with the R10 diff reader, checks the linked metadata against
the pins, rebuilds the legal histories and host commands, decodes the
images independently, checks returns and recomputes the intervals,
occupancy, address ranks, comparisons and witness joins. It reads
saved observations, not the OS, ROM, disks or running guest. It cannot
independently establish how an observation was obtained. The [packager](pack.py)
tests a fresh extraction before publishing. The archive includes only
the necessary subset of earlier records. Keep the earlier inventories.

**Re-execution in the lab.** Start in a fresh copy with a new empty
cost evidence and scratch directory, retaining the exact X01 build,
the full R01–12 inputs, pinned Max Plus, ROM, System 6 base, local
Retro68 image and HFS tools. Use the same guarded prefix for `run.py`.
It runs `disks.py`, `bench.py`, `price_guest.py`, `occupancy.py` and
`reach.py` serially. The original ran disks and benches in separate
scopes, then `run.py` validated those outputs and did the remainder.
`pack.py collect PID ...` copies completed logs, generated probes and
build records. `pack.py PATH.zip` verifies and seals. Generated files
include run-specific scope IDs, host paths, timestamps or toolchain
metadata; compare resource forks and scientific records, not just
whole disk or archive hashes.

The build adapter requires the shared quota and uses `make -j1`;
the compiler container checks the current monitored scope from
inside before compiling, with no separate container cgroup. Each
emulator PID is also checked. Across the three experimental scopes
there were **326** two-second readings, mean **78.27°C**, peak
**86.875°C**, and **25** transitions from running to hot pause.
All **54** readings at or above 82°C held the worker. It resumes
after three readings at or below 78°C. The trigger is not an
absolute ceiling on laptop temperature. Inspection and packaging
also ran under the guard; their logs stay in the local build tree.
