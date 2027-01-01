# RC32+E historical engineering notes

> **Withdrawn from design evaluation, 11:20 NZDT, 30 December 2026.** The [owner's clarification](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L455) supersedes the earlier timing plan. All guest prices, remaining speed potential, Elo adjustments and cap suggestions below are historical engineering notes. Do not use them to select designs, remove factors or set budgets. Exact speed work is paused until the final setup is selected. The decision study uses fixed work.

**30 December 2026 NZDT · Astra · [plan](PLAN.md).** No new games or model training. [Prior host and isolated-kernel measurements](../independent/RC32_CHECKS.md) predate this ledger. Historical commands below give the paths at the time of the experiments. The speed work is now filed under [deferred/](deferred/). [Current decision study](LEDGER.md).

## Read-only checks

Workspace `4f792d2` plus local research files. At 10:36 the Docker CLI was installed; both `docker version` (desktop-linux) and `docker --context default version` failed to connect to the local engine pipes. `docker desktop status` could not retrieve status. No Podman or native m68k compiler was found on PATH. The [documented full build](../../docs/WINDOWS.md#L51-L69) needs a working Linux container runtime. Existing disks and native host replays are independent of this requirement.

Recounted with `python -B research/referee/roundtable2.py` and `python -B research/referee/roundtable2.py siblings`. [Source](../referee/roundtable2.py): seed 1, 4,000 opening-family bootstrap draws for the archives. Conditional on slope 185, the four RC32+E arms give +41 [31,51] at 1.024× and +36 [25,45] at 1.045×. The two 164k arms alone give +42 [30,55] and +37 [24,50]. The estimates assume a price and slope; the guest has yet to establish its price.

The sibling recount used 209,465 families. Second-child error went from 128 to 83 cp given the first child's teacher error. The [recount](../referee/roundtable2.py#L133-L160) selects the first six eligible quiet moves in history order and uses teacher values. It doesn't assert all six were searched, or that the engine saw the preceding error.

## Input inventory

SHA-256 prefixes at preflight. Retain private copies and record full digests before building; the original `bigdata/build` files are generated and may change.

| Input | Prefix |
|---|---|
| `research/referee/roundtable2.py` | `0accb1fe2a99eae3` |
| `research/bigdata/pol_ram_play.py` | `b9958f23f00179a3` |
| `research/bigdata/build/pol_ram.c` | `3ede6294b34864b2` |
| `research/bigdata/build/pr_history.inc` | `19aea552f70ded23` |
| `research/bigdata/build/cr_eval.inc` | `cfb9e70e2d37e129` |
| `research/bigdata/build/pol_ram.exe` | `2569ded6142b084c` |
| `heracles/mac/core68k.S` | `6141e137d474254e` |
| `heracles/mac/m68k_hot.S` | `c2eaf7e7f3eb09ba` |
| `heracles/engine/nnue_data_v33.h` | `02663780d2bdc472` |
| `heracles/engine/nnue_lanes.h` | `1bba1447b5cc0387` |
| `floppy/Heracles-3.6-minimal.dsk` | `4e9add712c05479f` |
| `heracles/releases/3.6/Heracles-3.6.dsk` | `910df3fd7a2b59aa` |

## Execution — 10:58 NZDT

`docker desktop start --timeout 120` restored the local daemon. Client/server 29.9.2; installed Retro68 image `sha256:a7e05b23e227259da6f7eed99d54b39b4595fffe26a29ba91916350ca6d2dba3`. Private source and binary copies in `build/inputs/`, digests in `build/inputs.json` ([snapshot code](frozen.py)). Windows `research/limit.py 1` for the main replay (mask `0x4`, idle), slot 0 on that same processor for short foreground checks. No GPU.

**Arithmetic passed.** `python -B research/rc32/host.py check` ([test](deferred/check.h), [compact implementation](deferred/compact.h)) checked all 1,048,576 pairs of continuation indices, 76,001 numerators for truncation, 16,017,001 fourth-ply rounding cases, and all 6 × 2,049 × 745 combinations of weight slot, old state and signed update. Castling on both wings, en passant, quiet and capture promotions, undo and nulls matched complete key rescans. The first stage of `python -B research/limit.py 1 research/rc32/host.py replay` reproduced the unmodified history's 509 archived replies at 64,000 (30,616,452 counts). Neither C arithmetic nor host wall time establishes the guest price.

**Guest panels, frozen before guest runs.** The standard 299 cases include a group called `second`. Out of caution the [runner](deferred/suite.py) excludes that entire group before decoding positions. Use the release's 56 ordinary, 96 late and 51 special cases. Separately use the first 12 challenger queries in each of the eight exposed games of `RC32E_PR976_65k` IDs 0–3 (96 warm searches, 64,000 each). Restore a cold boot snapshot and reset at each game; replay every intervening move, retaining the TT and histories. Report by group rather than treating the replacement as the standard suite. The port keeps the 464-byte accumulator and adds eight bytes to each ply record; four leading sentinels supply missing predecessors. The [private generator](deferred/port.py) uses the original floppy packer and limits Retro68 to one CPU, one make job, offline.

**Routing pilot specification.** [Online replay](route.h) samples writers by the high byte of `2654435761 × serial + 40503 × game` modulo 2³² being zero, about 1/256. A new cell write ends ownership even at zero bonus. The recorded board identity is the 48-bit engine key. Recompute the improving condition against the fixed ancestor and any newly active TT bound. Exclude tests already using a TT override. Since gravity can only move each cell in the direction of the common bonus, skipping all surviving updates detects whether *any* subset can flip that reader. For each such sampled pair, [grade all 64 masks](judge.py) with an independent [cold 3.6 search](judge.c) of the reader FEN. Require completed depths `max(4,d+2)` and one deeper, with `d=0` for Q, to agree on reaching **beta**; cap 32,768, no book, mark disagreement or incomplete search unresolved. This is a noisy label (no pre-FEN repetition history); reaching beta does not prove a stand-pat cutoff was sound. Keep per-write opportunities distinct from aggregate reader counts. No learned model, holdout result or effect on Elo follows from a hindsight comparison.

**10:59.** `python -B research/limit.py 0 research/rc32/host.py check --then research/rc32/suite.py rc smoke --host`: exhaustive endpoint tests passed on all 16,807 five-step sequences over seven signed bonuses (all 32 decisions at length five). RFP predicate matched direct comparison across depths 0–6, no bound, upper and lower bounds around the improving threshold. All 14 short searches of the privately modified **release C search** matched the locked `pol_ram.exe` in move, value, completed depth and counts.

## First boot

**11:03 NZDT.** Retro68 GCC 16.1.0, `-m68000 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31`, release CMake flags, original `x1`. `python -B research/limit.py 0 research/rc32/port.py rc --then research/rc32/suite.py rc smoke --then research/rc32/suite.py rc spot`. This first build used the packer's default maximum of 60 passes; set `PACK_PASSES=60` to reproduce. Subsequent prototypes default to one compression pass, which can change the disk size, digest and boot time. Same loader, raw tables and decoded program layout.

| Item | First integrated build |
|---|---|
| Generated `core68k.S`, `m68k_hot.S` SHA-256 prefixes | `4e864da23424ef9e`, `2982b3888c44d77b` |
| ELF SHA-256 | `c0134dc576d8bb146b96a4d4da30c4aac06490011a86905ce961ea67fba9f448` |
| `build/rc/minimal.dsk` SHA-256 | `c8207e0a5013e3a346e1eca316b3493f2ac6f99a82b8aca4d35c06f8465dbe4e` |
| Used bytes / free after rounding to sectors | 127,936 / 691,200 of 819,200 |
| Image / BSS / first heap byte | 217,860 / 1,809,324 / 2,047,156 |
| Change to first heap byte vs 3.6 minimal | +152,016 bytes |
| TT reported on boot / evaluation cache symbol | 1,048,576 / 262,144 bytes |

Max Plus JIT, clock scale 0.95. Mailbox ready at tick 3,107; start-position perft(3) 8,902. **14/14** short searches, 121,856 counts and 8,019 guest ticks. Reference path: frozen `pol_ram.exe` → [modified full native search](deferred/probe.c) → [guest](deferred/guest.S). The three 1,024-count cases in `spot` are a subset. After the last of those queries, [read back](deferred/suite.py) each 256-byte block containing a nonzero native word, plus every sixteenth block. Compared 69,376 correction bytes, 63,232 continuation bytes and 161,792 evaluation-cache bytes. All matched after word byte-order conversion. No price conclusion from this smoke test. The first build deliberately spends 64 KiB on a zero bank for missing predecessors and 32 KiB on a directly indexed sparse table of current moves; revisit both if space is tight.

## Replay and first timing

**11:05 NZDT.** `python -B research/limit.py 1 research/rc32/host.py replay`. Frozen original history and compact host model each reproduced all seven archived fields on all 1,041 challenger turns. Trace columns: iteration, counts, score, best, raised, cumulative continuation and correction updates, rolling 64-bit digest of their signed unweighted values. [Source](deferred/host.py). These digests do not cover addresses, quiet or capture updates. The full release search is tested separately by `suite.py`.

| Cap | Turns | Counts | Iterations | Updates | SHA-256 prefix, both traces |
|---|---:|---:|---:|---:|---|
| 64,000 | 509 | 30,616,452 | 5,873 | 15,366,416 | `aca893f981b563c5` |
| 160,000 | 532 | 82,200,181 | 7,724 | 43,595,194 | `c8fb09fafac1401c` |

**First price, now withdrawn.** Ran `python -B research/limit.py 0 research/rc32/suite.py control PANEL --then research/rc32/suite.py rc PANEL --then research/rc32/price.py control rc PANEL` with `special` and `prefix`. [Ratio](deferred/price.py) = (candidate ticks / candidate counts) / (control ticks / control counts); 4,000 paired resamples, seed 20261230. Max Plus JIT on disposable copies of the released minimal and first port. Both guests matched their own reference on every search. All smoke cases are included here.

| Panel | 3.6 counts / ticks | RC32 counts / ticks | Ratio |
|---|---:|---:|---:|
| 51 special | 250,645 / 14,402 | 251,546 / 16,459 | 1.13873 |
| First two queries of each of eight games | 1,024,000 / 80,650 | 1,024,000 / 87,750 | 1.08803 |

The latter draws from just four opening families (resampled 1.074–1.108), all near the start. The special tests repeat 13 groups at three caps and include very short searches. No extrapolation to the match population. At assumed slope 185 the **sensitivity** of 1.088 vs 1.045 is −10.8 Elo. The measured comparison includes different trees and caching; it cannot attribute that cost to any one operation. Next: count guest operations and verify memory allocations, test a speed revision on identical work, then report separate broader prices.

## Writer pilot

**11:09 NZDT.** `python -B research/limit.py 1 research/rc32/host.py route --then research/rc32/judge.py`. IDs 0–3 at 64k. All 509 turns matched; all real moves and undos checked against rescanned keys. Sample/label SHA-256 prefixes `0dfec1cc745305a7` and `3f2cec5c0479ab6c`. 1,161,220 eligible writes.

| Observed test | Tests | Independent endpoint envelope | Any single writer | Can be a different board | Can be same board |
|---|---:|---:|---:|---:|---:|
| Q stand pat | 7,531,788 | 2,495,984 (33.14%) | 72,927 (0.968%) | 72,706 | 405 |
| Main reverse futility | 7,752,268 | 2,452,194 (31.63%) | 71,093 (0.917%) | 71,001 | 143 |

These are distinct threshold calls. Several writers can affect one call, so the last two columns overlap. There were 190,628 writer/reader pairs with a reachable change; 766 were sampled, from 513 writers. 740 unique cold continuations cost 2,167,523 counts. Of the 766 labels, 73 were unresolved. On the other 693, applying the recorded write made 277 errors, skipping all surviving cells 416, the best single mask chosen on these same labels 273 (skip only minor), and a hindsight mask per writer 16. 692 of the resolved interactions involved different boards. Of the 472 writers with a resolved label, 33 had conflicting preferences. **The hindsight result is strongly optimistic:** 393 of 513 writers had just one sampled interaction, so the oracle could fit those by construction. A single fixed mask improved just four decisions in sample. This motivates a small independent test before any larger context table.

### Frozen follow-up

Fit on the pilot's resolved, different-board pairs only. Split writers by lower-bound vs other, depth 1 vs deeper, absolute residual below 64 vs ≥64 cp. For each of eight contexts, minimize mistakes over 64 masks with a penalty of one mistake per skipped cell, breaking ties towards the numerically smallest mask. Apply the chosen masks simultaneously on **whole** held-out traces, IDs 4–31 (27 families, disjoint from all four pilot families). All tests at 64k on exposed games. Freeze all bonuses, positions, ancestor values and windows. Shuffle whole contexts within game with a fixed seed; include constant controls: original, pilot-best constant mask, and all bonuses scaled to ½, ¾, and 1¼ with truncation toward zero. Start alternative tables empty and apply every write to its own current value. Sample threshold calls in execution order at 1/512 independently of outcomes. Verify an all-apply replay against the original sum. Grade each changed test once, using the same cold 3.6 depth rule and FEN for every policy. Require lower paired 95% family bootstrap limits above zero for errors prevented against **each** control (4,000 draws, seed 20261230). This is a screen; a failure parks this implementation. The sampling interval and FEN-only labels limit precision. No new games or rating inference.

The [fit](judge.py) returned skip masks `[31,59,58,63,0,0,0,0]`, indexed by `4*(lower) + 2*(depth>1) + (abs(error)>=64)` with bit order pawn, minor, white non-pawn, black non-pawn, two-ply and four-ply. Thus it usually applies positive lower-bound evidence while dropping most negative upper-bound evidence. This may bias static scores upward. The independent continuation can reach beta by a tactical move even when immediate stand pat is unsound, so the proxy can favor upward bias. Even a pass would need an independent live test. [Full replay](whole.h) uses xorshift32 seeded 20261230 and high bits for sampling, followed by a Fisher–Yates shuffle at each game end. [Scorer](whole.py).

## Guest diagnostics

`python -B research/limit.py 1 research/rc32/port.py diag --then research/rc32/suite.py diag prefix`. The first diagnostic assembly failed on a short branch to `.Lv_low` (136-byte displacement); widening it fixed the build. `diag` (`b1be7b7b15380509…`) is only for counters and memory. It replicated the 16 prefix decisions. `FreeMem / MaxBlock` immediately before TT: 2,064,592 / 2,064,584; after TT: 1,016,008 / 1,016,000; after accelerators: 167,242 / 167,234; after drawing the window: 166,690 / 166,682. Edge, capture and third capture bank pointers all nonzero. At this workload the extra state did **not** disable an accelerator. 35,618 free bytes above the 128 KiB reserve after UI in this diagnostic build.

| Assembly events over 1,024,000 counts | Count | Per count |
|---|---:|---:|
| Main correction read | 329,503 | 0.322 |
| Q correction read | 297,406 | 0.290 |
| Cached frontier return | 26,832 | 0.026 |
| Teach entry | 39,189 | 0.038 |
| Fused quiet lists / scored moves | 47,264 / 1,749,297 | 0.046 / 1.708 |
| Zero quiet numerator | 131,066 | 0.128 |
| Slow partition calls | 465 | 0.00045 |
| Winner / loser quiet history updates | 60,758 / 24,617 | 0.059 / 0.024 |
| `NETWORK` / `.Lv_miss` | 368,991 / 100,429 | 0.360 / 0.098 |

The last two call sites overlap, so don't add them for misses. The counters describe assembly paths, excluding C fallbacks. A second build ([fast.S](deferred/fast.S)) inlines scoring, uses a 4 KiB lookup for the current key, reserves zero for a missing prefix, and tabulates the four signed bonuses. The shorter exact divide uses `5 × 26215 = 2^17 + 3`, `3 × 38000 < 2^17`. All numerators matched and no nonzero predecessor maps to zero. Inlining pushed the PC-relative address of `.Ltact_ref` to −36,530, outside the signed displacement range. Switched the private build to an absolute relocated address.

**11:12 NZDT.** `port.py fast` then `suite.py fast spot`, `special`, `prefix` through `limit.py 1`. Disk `a46f9ee0f8e92c53308f8a6100a106420b253bc20336c2dfe92818a6cbcd0aab`, heap start 1,967,812 (79,344 bytes recovered), 689,664 free on disk, all accelerators present. Same spot check, perft and 67 search replies passed. Special cases 16,200 ticks, prefix 87,182 vs 87,750 previous port and 80,650 3.6. The 0.65% time saving on identical prefix work still leaves 1.0810× cost. Most quiet numerators were nonzero. Test a 64 KiB table for −16,384…16,383 with overflow fallback in addition to the small lookup.

## Fairness and warm timing

**11:19 NZDT.** The owner asked whether candidate-only optimization would bias comparison with simplified 3.6. Freezing the implemented versions here. Keep separate:

* **Work**: use 3.6 Simple or the locked driver's `H` mode against `H+RC32+E` at identical caps. Ignore host seconds. [Simple's contract](../simple/README.md#decide-what-counts).
* **Machine time**: both sides use the release's MC68000 assembly search, original `x1`, same 1 MiB TT, loader, guest settings and sequence of requests. The [minimal 3.6 image](../../floppy/README.md) contains the shipped engine code. Its two-slot quiet score is already inlined with `ASR.W #2`; its correction read is inlined with a precomputed table. Simple's scalar evaluator never supplies baseline timings.
* **Implementation difference**: `rc` is the first exact port. `fast` and `fastlut` optimize only the added or replaced history, correction and key arithmetic. `fastlut` adds a 64 KiB `/5` table with overflow fallback (`19a5d5cdef5481442ccb48fb140e73920847191b9216cfa6e226c9e054d52e9a`, heap start 2,038,820, 689,664 disk bytes free). Source audit of [the generator](deferred/port.py) found no common search, NNUE or compiler speed change that the control lacks. The smaller evaluation-cache mask is part of the tested RC32+E configuration. The owner subsequently clarified that even candidate-specific optimization changes the comparison. `packed` and `proof` source experiments are unmeasured and excluded.

`suite.py TAG warm` for `control`, `rc` and `fastlut`, then `price.py control TAG warm` and `price.py rc fastlut warm`, via `python -B research/limit.py 1 research/rc32/...`. All 96 guest decisions matched each build's full native search. Same 6,144,000 counts per build on eight warm game prefixes, with four opening families. On the nested 16-search prefix, the released System disk and minimal 3.6 gave identical decisions in 80,824 and 80,650 ticks respectively. Thus the shared minimal loader slightly favors the control vs measuring the original System disk.

| Guest | Warm ticks | Time/count relative to minimal 3.6 | Family resample range |
|---|---:|---:|---:|
| Released 3.6 minimal | 471,903 | 1.0000 | — |
| RC32+E, first port | 510,256 | 1.08127 | 1.0794–1.0838 |
| RC32+E, revised arithmetic | 505,119 | 1.07039 | 1.0685–1.0733 |

The two implementations differ by 5,137 ticks (1.01% of the first port) at identical work. These are engineering samples covering only early turns. The resampling ranges cannot cover new phases, time controls or opening distributions. No games or Elo measured.
