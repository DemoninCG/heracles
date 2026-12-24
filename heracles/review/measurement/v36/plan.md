# Heracles 3.6 plan (pre-registered 2026-12-22, before any 3.6 games)

**Scope (the user's decision).** 3.6 is the cheap stage only: exact speed work plus
cheap calibration, evaluation and time-management switches. No new labels, no
retraining, no long SPSA. 3.6 is meant to be the final version for the
foreseeable future.

**Dropped before any games: `q_lazy`.** Under `C3=3` the quiescence stand-pat
uses `quiet_stand()` (`quiet.h`, hardcoded 450). `tp_q_lazy` only reaches
`eval_position_lazy()`, which is called only when `C3 != 3`. The §16 SPSA build
was also `C3=3`, so its `q_lazy` 486 never affected play: it is drift, not a
tuned value.

## Sources and builds

All trees: the frozen 3.5 archive (`Heracles-3.5-source.tar.gz`,
`e657e3b3…`) plus named edits in [build36.py](build36.py). The pipeline reproduces
frozen 3.5 byte for byte (application, host `uci` and `probe`).

## Stage 0: exact base `x36` (done before this plan was written; numbers below)

Edits `speed` (Astra's [frozen-35 speed patch](astra-speed.patch), from
`/tmp/opencode/after35.wN6bG7bJ`, results in [astra-speed-results.json](astra-speed-results.json))
and `mulsi3` (`corr_learn`'s 16×16 product as one `MULS.W`; the `jsr __mulsi3` at
3.5's 0x9f3e is gone).

* Host: all 299 probe traces (every iteration's depth, score, count, move)
  equal frozen 3.5's.
* Max Plus: 51/51 interp and 248/248 JIT submissions equal the probe; boot
  1,992/1,997 ticks; MEMDIAG free 201,200, max block 180,894; 23,040 bytes free
  on the disk.
* Full JIT suite: **2,350,135 ticks vs 2,456,697 (+4.53% throughput)**.

## Stage 1 (S1): strength switches, fixed 98,304 counts

Mirror factorial ([fact36.py](fact36.py), the method's design, rules and
analysis), one prebuilt host binary per setting, fresh process per game.
4,000 pairs on `8moves_v3` lines [12000, 16000), design seed 3601, P12 under
mguard. "Off" is `x36` for every factor.

| Factor | On |
|---|---|
| EGOFF | no HCE endgame scaling after the network (KPK and the pawnless recognizers stay) |
| TPH | tempo 28 cp in bucket 0, 16 in bucket 1, 12 elsewhere (3.5: 12 everywhere) |
| GUP | positional gain 1/0.9 on buckets 3–7 (undoes K90's 0.9 on the positional part); tempo unchanged |

Heads come from [heads36.py](heads36.py) (§11's rewrite of the locked 3.4 head;
the `base` head reproduces 3.5's installed head exactly).

**Decisions.**
* TPH, GUP: adopt if the main effect has z ≥ 1.645 (one-sided 5%).
* EGOFF: adopt if (effect + credit) / se ≥ 1.645, where credit = 2.0 Elo × the
  percentage counts/s gain of the EGOFF build over `x36` on the full 248-search
  Max Plus suite (method exchange rate).
* If both TPH and GUP pass, the head is `tph_gup`.

### S1 result (2026-12-22, [S1/result.json](S1/result.json))

4,000 pairs in 5,876 s, peak 76.5 °C, intercept −0.2 ± 2.6.

| Factor | Elo, on − off | z | Decision |
|---|---:|---:|---|
| EGOFF | **+6.17 ± 2.59** (+1.66 speed credit: 526.58 vs 522.24 counts/s) | 2.39 (3.02 with credit) | **adopt** |
| TPH | −3.30 ± 2.59 | −1.28 | reject |
| GUP | −10.34 ± 2.59 | −4.00 | reject |

The 3.6 head is 3.5's head. **Limit:** these games were adjudicated by Syzygy at
five pieces, so they cannot show a cost of EGOFF in converting or holding ≤5-piece
endings. The release match has no adjudication; after it, both engines'
theory-changing moves at ≤5 pieces are counted as a diagnostic (no decision).

## Stage 2 (S2): time-management switches, cyclic clock on the host

A C runner plays both sides in one process with separate TT, search,
correction and continuation state. The clock is a host analog of the 3.5
release match: 3,600,000 counts per 40 moves (≈ 7,200 s at 500 counts/s), play
from move 9 with eight moves already counted, the release harness's
`limits(rem, done)` with a 1,000-count reserve, counts as ticks. Same mirror
factorial, 3,000 pairs on lines [16000, 19000), seed 3602, on top of the S1
winners.

| Factor | On |
|---|---|
| DECIDE | after an iteration with a non-mate \|score\| ≥ 500: halve the soft limit and skip the fail-low / score-drop and score-trend extensions |
| ASPFIX | best-move dominance compares the best move's nodes with the nodes of the same (last) aspiration attempt, not the whole iteration |
| FHSTOP | on a root fail-high past the predictive-stop point, keep the fail-high move and stop instead of re-searching |
| PHASE | soft limit × 1.25 when the game phase is ≥ 17 (the opening/middlegame, where 3.5 lost 53% of its expected score) |

**Decision.** Adopt each factor with z ≥ 1.645.

**Runner correction (before any S2 game).** The first runner ended games with the
engine's search rule `is_repetition_or_fifty()`, which is true at the first
repeat, and shared the evaluation cache and TT age between the players. It now
requires a threefold repetition and keeps both per side. Audit: 96 games /
10,540 turns replayed in python-chess with no illegal move, false or missed
ending, or clock error; hard stops 10.5% (3.5 on the Mac: 11.4%). With every
switch off it plays the unmodified time manager's games exactly (12 pairs).

**Worker count.** S2 started on 12 workers and was restarted early on 6 at the
user's request (another project needed the CPU), then
moved to 10 when that project finished. Games depend only on counts, and
pairs in flight are replayed identically, so results are unaffected.

### S2 result (2026-12-22, [S2/result.json](S2/result.json))

3,000 pairs, no flags, peak 74.5 °C in the last segment, intercept −3.1 ± 2.7.

| Factor | Elo, on − off | z | Decision |
|---|---:|---:|---|
| DECIDE | −2.78 ± 2.74 | −1.02 | reject |
| ASPFIX | −1.50 ± 2.74 | −0.55 | reject |
| FHSTOP | +3.71 ± 2.74 | +1.36 | reject (below 1.645) |
| PHASE | −1.39 ± 2.74 | −0.51 | reject |

3.6 keeps 3.5's time management. **3.6 = `speed` + `mulsi3` + `egoff` + `v36`.**

**Paused here at the user's request.** Not done: the versioned build, its checks,
the freeze and the release match. The same engine with the 3.5 version string
(`x36_egoff`) has already passed the Mac checks.

## Release

3.6 = `x36` + adopted switches + version 3.6, built for the Mac.

**Gates:** host perft 11/11; host/guest parity on all 51 interp and 248 JIT
searches against the 3.6 probe; boot ≤ 2,400 ticks on both cores; MEMDIAG free
and max block > 122,880; guest perfts.

**Release match (the record of 3.6, not a selector):** 3.6 vs frozen 3.5 on
Max Plus, cyclic 40/2, the 3.5 release protocol (fresh boot per leg, JIT,
clock scale 0.95, no book, pondering, tablebases or adjudication). 1,200
reversed pairs on the first 1,200 lines in [0, 3000) that pass the 3.5 match's
start checks (unique key, white to move at move 9, disjoint from the W2 decks,
the 3.4 blocks, the discovery lanes and the timing suites). No 3.6 screen uses
these lines. If the 95% interval lies entirely below zero, 3.6 is not released
and the user decides.
