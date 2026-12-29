# Making Heracles 3.5 faster: status on 2026-12-24

> **FIDE figures here are on the scale used until 30 December 2026.** Current ones: 3.3 is about 2363 today and 2493 on the 1990s scale, 3.6 about 2630 and 2707. See [`rating/README.md`](../../../../rating/README.md).

**Locked in as Heracles 3.6 on 2026-12-25:** `749effc` plus the version string (`589158e`). Release files, build instructions and checksums: [`heracles/releases/`](../../../../releases/README.md). `build/fast35/` was deleted that day; all branches named below are in `patches/work_history.bundle`, which replaces the earlier bundles and patches. Match records under `relaxed/` are now compressed.

Work resumed later on 2026-12-23. The lines are the exact speed work, the relaxed rules and search constants (runs R4 to R6, `relaxed/plan-R*.md`), time management (`relaxed/plan-TM.md`) and longer training of the same network (`net/plan-net.md`). Sections below that are dated earlier describe the state at that time. Nothing here is committed to the main repository, and the version string still says 3.5.

**Final match, 2026-12-24: the candidate `749effc` beat 3.3 by +330.9 [+316.5, +346.2] self-play Elo** (1,200 pairs at 40/2 on the emulated Mac Plus, audit clean). Estimate **about 2,597 FIDE-equivalent** (2,590 to 2,603 from this match's error alone; 3.3's own rating adds 2,432 to 2,490 around 2,457). It replaces the chained 2,603 below. Details: `final33/plan.md`. Locked in as 3.6 on 2026-12-25.

| | exact line | tuned line (the current best) |
|---|---|---|
| Moves | identical to the frozen 3.5 source without endgame scaling and with the network `n_c3q` (`oracle37.py`); until 2026-12-23 14:00 with the 3.5 network (`build/v36/x36_egoff`) | its own move set: the switchboard source `s_x1` (`oracle38.py`, reference `results/suites-x1.json`) |
| Speed on the Mac Plus | **903.68 counts/s, +80.88% over 3.5** (499.59), commit `730f188` | **890.17 counts/s, +78.18% over 3.5** (1,381,607 ticks), branch `swift`, commit `749effc`; before that 877.18, branch `b3`, `0c4b040` |
| Strength | the base of the comparison | **+44.5 +- 3.2 self-play Elo over the exact line at equal Mac time**, whole build, 3,000 pairs (`relaxed/plan-status.md`), measured with `0c4b040` at 877.18 counts/s |
| Estimated FIDE-equivalent (inferred, not measured) | about 2,584 | about **2,597** by the final match against 3.3 (the chain of matches had said 2,603, the sum of its parts 2,608) |
| Checks | 299 searches exact on both sides, 51 on the cycle-exact emulator, 2,000 held out, host and guest perft, boot, memory, disk | the same set, and the three slow ones below, all passed |
| Tree | `build/fast35/work` | `build/fast35/tuned` |

**Candidate since 2026-12-24 14:31: `749effc`.** Another agent's six exact speed commits on `0c4b040` (only `mac/core68k.S` and `mac/m68k_hot.S`; the C engine is byte-identical). Rebuilt from its bundle: ELF, application and host tools identical, disk image identical except 10 timestamp bytes. All checks were run on the delivered disk `0bf57f76`:

| check | result on `749effc` |
|---|---|
| 299 searches, fast emulator | exact, 1,381,607 main ticks; 264 searches faster, 0 slower than `0c4b040` |
| all 299 on the cycle-exact emulator | exact, 1,396,040 ticks, the same as the fast emulator |
| 2,000 held-out searches | exact |
| every write to the evaluation cache, 2,299 searches | 23,670,376 transfers identical |
| 9,673 new searches aimed at the changed code (`tools/stress.py`: pawns on rank six and seven, castling, kings beside enemies, checks) | exact, 23,950,675 counts |
| refused memory: first request / capture cache / its third way / all | 299 exact each; 795.1 / 869.4 / 887.9 / 795.1 counts/s |
| host perft, guest perfts, boot | 11/11; 3/3 on both cores; 1,151 / 1,157 ticks |
| memory after opening the window, disk | 183,516 bytes free, largest block 134,776 (limit 122,880; `0c4b040` had 189,198 / 141,924); 8,704 bytes free on disk |

Its folder also holds `optional_vbl.py`, a shorter handler for the vertical blank interrupt. It is not applied and was not tested here.

**Slow release checks on `0c4b040`, 2026-12-24 07:34, all passed.** They have to be repeated if the program changes again.

| check | result |
|---|---|
| all 299 searches on the cycle-exact emulator | exact, 1,416,700 ticks (fast emulator: 1,416,701) |
| every write to the evaluation cache, 2,299 searches (`tools/tunedwrites.py`) | 23,670,376 transfers equal to the independent C source by node, address, value and order |
| refused memory for the accelerators: first request / capture cache / its third way / all | 299 exact each; 784.7 / 856.9 / 875.0 / 784.7 counts/s |

A count is the engine's own node count. The main suite is 248 searches; the exact line needs 1,358,174 ticks for 20,455,837 counts, frozen 3.5 needed 2,456,697.

## Goal for the next session: 2,600

Set by the owner on 2026-12-23. **3.6 will be the last version**, so everything meant to count has to be in before it is locked. The owner may then rate 3.6 independently against a custom set of calibrated high-end anchors.

**Where it stands (inferred, not measured).** FIDE-equivalent at 40/2, with kappa 2.37: 3.5 is about 2,526 (3.3's 2,457 + 164.4 ÷ 2.37), today's exact build about 2,576, with rule R1 about 2,581. This prices speed at Heracles' own 141 self-play Elo per doubling, measured at 98k counts. Other plausible rates give 2,557 to 2,589 with R1.

**The target in self-play Elo at equal Mac time:** about **+175 over 3.5**, which is about +56 over today's exact build. If R1's +10.7 holds, about 46 remain. From speed alone that would take 25% more, and the exact line has only small steps left. So most of it has to come from the network and the search.

| candidate | evidence so far | catch |
|---|---|---|
| settle R1: r1d170, then r1b | +10.7 ± 5.6 for r1b | already counted in the 2,581 |
| same network, more training positions | 10M → 20M gave +12.2 [−10.4, +34.9]; a 40M+ set was deferred to 3.6 | no speed cost, but long data generation; interval includes zero |
| retune the search | 3.5's two tunes gave +21.7 and +19.7 alone, +13.6 together, at 98k | about 162k counts per move now, not 93k; a second tune may give less |
| pawn–king network | +16.6 at equal counts | its first Mac port cost about 2,540 cycles per count, 30% of today's 8,547; break-even is about 730, so 3.5 times cheaper |
| further relaxed speed rules | each about 1–3% of the time, estimated | each needs a match |

Already rejected for 3.6: tempo by phase, positional gain and four time-management switches (`../../v36/plan.md`).

**Suggested order**

1. Measure what speed is worth at today's depth: the same engine at 93,000 against 162,000 counts. That replaces the largest assumption above.
2. Match r1d170 against the exact line, then finish r1b.
3. Start generating training positions early, in the background, if the owner agrees to the computer time.
4. Retune the search once network and rules are fixed.
5. Restore the identical-move rule on the new move set, run all gates, then the release match against 3.5 when the owner says so. It needs about +175.

Keep the final test unseen: neither its opening lines nor the owner's anchors may help choose between variants. Rating 3.3 or 3.5 on the same anchors would also show whether dividing by 2.37 holds for close versions.

**Update, 2026-12-23 14:10.** Since the estimate of 2,576 above, speed rose from 868.57 to 900.54 counts/s (about 7.4 self-play Elo at 141 per doubling) and the new network added 11.5 +- 3.1. By the same arithmetic the exact build is now at about **2584**, and 2,600 needs about 38 more self-play Elo. Inferred, not measured; the network's own error alone is about +-3 rating points (95%).

**Update, 2026-12-23 evening.** The tuned search (constants from tuning run R5, the two R1 rules, one killer move, no null-move threat square, no mate threat, one ply less in expected cut nodes) beat the exact line by 28.0 +- 4.2 at equal Mac time. That puts the estimate at about 2,596, so about 10 more self-play Elo are needed for 2,600. A second tuning run around the new centre (R6) is being played; time management follows.

**Bundle 2, 2026-12-23 19:00.** The choices from tuning runs R5 and R6 together (`relaxed/plan-R6.md`) are in branch `b2` of `patches/tuned.bundle` (`57b9af6`). The build is exact against the source of the player `s_b2` (299 suite searches, 2,000 held-out searches, 51 on the cycle-exact core; `results/suites-b2.json`). Host perft 11/11, guest perfts 3/3 on both cores, boot 1,150 / 1,157 ticks, 189,896 / 143,036 bytes free. **1,410,190 ticks, 870.63 counts/s.** **Not accepted:** -0.5 +- 4.1 against bundle 1 over 1,500 pairs at equal Mac time (rule: positive with z >= 1), so bundle 1 stays the best version. Its pieces are asked one by one in run R7, together with thinking time, evaluation scale and the eight new networks (`relaxed/plan-R7.md`).

**Run R7 and second round of networks, 2026-12-23 22:35.** R7 (4,096 pairs, `relaxed/r7.result.txt`): labels with 75% Stockfish in middlegames +12.7 +- 2.9; training for lopsided positions (error power 2.5, softer slope) -36.6 and -13.3; small gains from evaluation scale, piece values, clock constants and two pieces of bundle 2. Those settings are ported in branch `b3` (`adf2581`, 1,418,393 ticks, 867.21 counts/s, exact against `results/suites-b3.json`). Run R8 (`relaxed/plan-R8.md`) confirms them on fresh openings together with eight more networks `v0`-`v7`.

**R8 and network x1, 2026-12-24 03:15.** R8 (4,096 pairs, `relaxed/r8.result.txt`) kept two pieces, credit for the parent's quiet move (+8.8 +- 2.6) and the history constants (+5.9 +- 2.6). It rejected the piece values (-28.9), clock and evaluation gain (no effect). The network it chose, `x1` (only Stockfish in middlegames, error power 1.7, slope 1.25, fewer active outputs), beat the present one by +12.9 +- 3.2 over 3,000 pairs. Current best: branch `b3`, `baf3253`, **1,402,181 ticks, 877.11 counts/s (+75.57% over 3.5)**, exact against `results/suites-x1.json` on 299 searches; held-out, cycle-exact, perft, boot and memory checks passed. Not yet run: full interpreter main suite, full cache-write comparison, forced allocation failures, the match against the exact line. Next: `relaxed/plan-R9.md`.

**R9 and network z0, 2026-12-24 07:27.** R9 (4,096 pairs, `relaxed/r9.result.txt`) suggested more Stockfish weight on the older positions (+6.5 +- 2.5) and a larger parent credit (+2.6 +- 2.5). Together they lost their confirmation, **-2.8 +- 3.0** over 3,000 pairs, and were rejected. `x1` stays. From that port only the separate table for the parent credit was kept (same moves, 111 ticks). No further relaxed test is planned.

**Closed for 3.6, 2026-12-24 13:00.** The owner decided against new labels (Lichess evaluations or deeper relabelling). The build was `b3`, `0c4b040`; since 14:31 it is `749effc` (above). The final match is played directly against 3.3 (`final33/plan.md`), not against the exact line (`relaxed/plan-final.md`).

## Exact line

### Where the speed came from

| part | factor |
|---|---:|
| speed patch that existed before this work (`x36`) | 1.045 |
| endgame scaling removed (accepted play change of the 3.6 effort) | 1.008 |
| search core in 68000 assembly, `mac/core68k.S` (Claude) | 1.475 |
| network, capture generators, start-up (Astra) | 1.119 |
| **together** | **1.739** |

The steps since the last long report:

| step | main ticks | counts/s |
|---|---:|---:|
| third cached capture row per set (Astra) | 1,424,638 | 861.50 |
| start-up in assembly: 2,050 → 1,557 boot ticks, two disk blocks freed (Astra) | 1,424,689 | 861.47 |
| promotions made and taken back in the core | 1,420,705 | 863.89 |
| hash moves and later principal-variation moves on the straight path | 1,414,987 | 867.38 |
| smaller edge directory (Astra) | 1,414,983 | 867.38 |
| pending quiet move folded into a cached capture (Astra) | 1,413,038 | 868.57 |
| shared evaluation entry and replay paths (Astra, `76db128`) | 1,411,891 | 869.28 |
| each available view fused after a king crossing (Astra, `d1f5b7c`) | 1,406,771 | 872.44 |
| king-and-pawn table stored as shared rows; 30 KB more free RAM, 5.5 KB more free disk (Astra, `db42a52`) | 1,406,338 | 872.71 |
| lane layout derived and proved by `mac/nnue_lanes.py` (Astra, `2cf761b`) | 1,405,037 | 873.52 |
| two table tiles per pointer in the readout (Astra, `7e0dc47`) | 1,394,462 | 880.14 |
| sparse groups of twelve lanes (Astra, `74babfb`) | 1,390,879 | 882.41 |
| quiet king moves without the exchange test (Astra, `f9b106c`) | 1,388,616 | 883.85 |
| sentinel in the evasion sort (Astra, `4b2d904`) | 1,387,569 | 884.52 |
| quiet moves probe the hash table before the board is updated (Astra, `6bf77b9`) | 1,385,128 | 886.07 |
| quiet move scoring, second pawn target, value limit in capture search (Astra, `6ae1131`) | 1,381,146 | 888.63 |
| king moves, attack bits and row pointers in `tryq` (Astra, `c6a32a2`) | 1,379,588 | 889.63 |
| lone low lanes fall into the add; one pointer restore dropped (Astra, `2f1a285`) | 1,377,613 | 890.91 |
| **new network `n_c3q`**, +11.5 +- 3.1 Elo at equal counts (`09d3fb3`; new reference, other trees) | 1,362,909 | 900.54 |
| readout limit kept in a register, table pointers ordered by side and phase (Astra, `df434af`) | 1,361,540 | 901.44 |
| view flags copied together, one table pointer kept in a register (Astra, `7592a54`) | 1,360,622 | 902.05 |
| cached edges tested in order of frequency, shorter miss branches (Astra, `3356329`) | 1,359,943 | 902.50 |
| sparse groups skip their silent half (Astra, `730f188`) | 1,358,174 | 903.68 |

Every commit in the private history names its tick count.

### Checks on the final build (`build/fast35/out/G1`, commit `1710292`)

| check | result |
|---|---|
| 299 reference searches, fast emulator core | all exact |
| 51 special searches, exact interpreter | all exact |
| host perft and the C reference | 11/11, 299 exact |
| held-out suite | 2,000 results exact, 905,007 ticks; 4,703,952 evaluation-cache entries compared, 0 differ |
| perft on the Mac, both cores | 3/3 each |
| boot | 1,151 and 1,157 ticks (limit 2,400) |
| memory | hash table 1 MiB; 172,262 bytes free after the window, largest block 169,272 (limit 122,880) |
| 800K disk | fits, 12,288 bytes free |

Not repeated on this exact commit: the full 248 searches on the interpreter. Astra ran them on an earlier commit (`b5a9958`).

### What is left

The remaining ideas are small, 0.1–0.4% each:

- probe the hash table and evaluation cache for a child before placing the piece (about 0.3%, a large rewrite);
- cheaper check evasions, and sixth- and seventh-rank pawns in the one-pass quiet generator (up to 40 cycles per count each, out of 8,547);
- repetition scan from the ply records, quiet pickers, hash-table store (15–20 cycles each);
- Astra's unfinished prototype that shares the chain walker with `eval_position`: `build/fast35/out/astra-handoff-20261222/README.md`.

## Relaxed line: rule R1 (earlier stage, now part of the tuned line)

**The rule.** A quiet move is not made when its child would return at once, judged by this node's evaluation: `evaluation + margin(depth of the reduced child) <= alpha`. The margin is `R1_M0` for a child in quiescence and `99 * depth + R1_M` for a deeper child. It holds in zero-window nodes, not in check, after the first legal move, and replaces the old futility margins.

**Depth and cost.** About 1,970 searches at 98,304 counts; standard error of the first column 0.009.

| variant | counts to equal depth | Mac time per count | time to equal depth | equal-time budget |
|---|---:|---:|---:|---:|
| exact line | 1 | 1 | 1 | 98,304 |
| `R1_M0=31` ("r1b", the version in the match) | 0.881 | 1.032 | **0.909** | 95,234 |
| `R1_M0=62` | 0.895 | 1.025 | 0.917 | 95,868 |
| `R1_M0=100` | 0.918 | 1.013 | 0.929 | 97,090 |
| `R1_M0=170` ("r1d170") | 0.927 | 1.004 | **0.931** | 97,872 |

An earlier figure of 13% less time came from only 248 searches and was too high.

**Match.** r1b (95,228 counts) against the exact line (98,304), reversed pairs, lines from 12,000 on: +353 =906 −305 in 782 pairs, **+10.7 ± 5.6 Elo** (95% interval −0.3 to +21.7). It was stopped for the shutdown, at a time that did not depend on the score. Planned length was 2,000 pairs.

**What this suggests.** `R1_M0=170` keeps the old rule just before quiescence and still gives 7 of the 9 percent. In the search data, the deeper skips were wrong in at most 0.24% of cases and those just before quiescence in 1.8%. So r1d170 may well be the stronger variant. That is an inference; it has not played a game.

**Both variants run on the Mac.** 299 of 299 searches match their own host reference (`results/relaxed_*_reference.json.gz`). Before one of them could replace the exact line it still needs a match result, the interpreter, perft, boot and memory checks, and a new held-out reference.

### Next steps

```sh
cd /home/corban/heracles/heracles/build/fast35/approx
PY=/home/corban/chessmaster/.venv/bin/python
G=/home/corban/heracles/heracles/review/measurement/throughput/mguard.py

# continue the stopped match (finished pairs are kept)
$PY -B $G 500 games/r1b.guard2.tsv $PY -B match.py run games/r1b_vs_base.jsonl r1b 95228 base 98304 12000 14000 -j 5

# the other candidate, on lines of its own
$PY -B $G 500 games/r1d170.guard.tsv $PY -B match.py run games/r1d170_vs_base.jsonl r1d170 97872 base 98304 14000 16000 -j 5

$PY -B match.py show games/*.jsonl
```

With five workers and the thermal guard pausing at 80 °C, a match plays about 1,550 pairs an hour (measured over 30 minutes).

## Files

| path | content |
|---|---|
| `patches/work_history.bundle` | full private git history of all lines (`git clone patches/work_history.bundle`; 3.6 is `heads/tuned/swift`) |
| `results/` | per-search results of the final builds, relaxed references, depth table |
| `relaxed/` | scripts of the relaxed line and all games of the match |
| `build.py`, `lab.py`, `hostcheck.py`, `gates.py`, `prof.py` | build, benchmark, host check, memory and boot checks, cycle profile |
| `tools/` | debugging helpers (first differing node, hangs, cost by source line) and host counters |

The patches and bundles were applied to a fresh copy and reproduce both trees. The scripts in `relaxed/`, and `dbg.py`, `trace.py` and `mk*.py` in `tools/`, are copies for safekeeping: run the originals in `build/fast35/approx`, `build/fast35`, `build/fast35/trace` and `build/fast35/stats`.

The working trees are in `/home/corban/heracles/heracles/build/fast35/` (ignored by git): `work` is the exact line, `relax` the relaxed one, `astra` Astra's clone, `scratch` a copy of the temporary files.

Build and check the exact line:

```sh
S=/home/corban/heracles/heracles/review/measurement/v35/speed
$PY -B $S/build.py NAME --host --mem --bench all -j 6   # 299 searches against the reference
$PY -B $S/hostcheck.py && $PY -B $S/gates.py NAME
cd /home/corban/heracles/heracles/build/fast35/out/astra-heldout && $PY -B heldout.py ../NAME -j 6
```

For the relaxed line set `FAST_TREE=/home/corban/heracles/heracles/build/fast35/relax` and `SUITES=…/approx/bin/r1b/suites.json`, and add `"--flags=-DR1=2"` (plus `-DR1_M0=170` for r1d170).

The discussion with Astra is in `docs/AGENT_DISCUSSION_EXACT_SPEED.md`.
