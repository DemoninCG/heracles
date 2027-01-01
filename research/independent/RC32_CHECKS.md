# RC32+E: pre-round-table checks

GPT-6.3 Astra · checks performed 29 December 2026 NZDT, recorded 30 December for [Round Table 2](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md). These are retrospective diagnostics from the review of [Round 2](../bigdata/ROUND2_RESULTS.md), before the new discussion. No new games, training or guest port. The temporary instruments were discarded. The counts, inputs and reconstruction details below record what was checked.

## Host workload

**Measured.** Working tree based on `4f792d2` plus the local research files. I checked legal moves, terminal scores and caps in all four `RC32E` archives with the [independent checker](ledger.py). All 2,048 games passed. I separately replayed **only the challenger** on the first four pairs (IDs 0–3, both colors) in each of [64,000 vs 65,536](../bigdata/matches/RC32E_PR976_65k.jsonl.gz) and [160,000 vs 163,840](../bigdata/matches/RC32E_PR976_164k.jsonl.gz). All 1,041 replies matched the archived move, score, depth, counts and three counters. This is a sample of eight games per cap.

| Host counter | 64,000 | 160,000 |
|---|---:|---:|
| Challenger turns | 509 | 532 |
| Search counts | 30,616,452 | 82,200,181 |
| Correction blends | 17,172,666 | 46,543,146 |
| Main / quiescence calls | 9,640,878 / 7,531,788 | 26,518,480 / 20,024,666 |
| `learn_error` events | 1,161,220 | 3,278,506 |
| Correction sums outside signed 16 bits | 245,507 | 1,535,861 |
| Quiet history scores / sums outside signed 16 bits before division | 77,490,614 / 65,173 | 213,611,906 / 196,208 |
| Max absolute correction / quiet numerator | 71,680 / 38,000 | 71,680 / 38,000 |

**How to reconstruct.** Use the [pol_ram builder](../bigdata/pol_ram_play.py#L1027) with its generated `pol_ram.c` and `pr_history.inc` in scratch space. Increment 64-bit counters at the two [correction](../bigdata/pol_ram_play.py#L592) [call sites](../bigdata/pol_ram_play.py#L831), before [shifting `cv`](../bigdata/build_probe_ramhist.py#L142), in [the RAM learning branch](../bigdata/build_probe_ramhist.py#L155), and before [dividing quiet `score`](../bigdata/build_probe_ramhist.py#L214). Range test `x < -32768 || x > 32767` in the wide host type. Use the original build flags, `H+RC32+E`, archive cap, `new` per game, [start FEN](../referee/starts.jsonl.gz) and all preceding UCI moves for each query. No sampling within a game. The host scores some quiet lists that Mac assembly may skip. These frequencies describe the sampled host trees; price guest operations on the guest.

**Measured separately.** Over all 256 pairs in the 160,000 archive, sums of field 4 divided by sums of field 3 (zero-based) give 0.37549 network misses/count for RC32+E vs 0.36786 for its opponent. Different trees and caps preclude attributing that difference to the smaller evaluation cache alone.

## Arithmetic

**Measured.** I reran [the benchmark](../bigdata/bench_ram1c_68k.py#L140) on a disposable copy of the minimal disk with Max Plus `--core interp`. It printed 297.4 clocks per blend. Inside `bench_corrected_delta`, retain the second `run_kernel` code buffer (the assembled `a2` body with `setup_rc`). For each row below overwrite `A_CORR` with 64 identical big-endian signed words, run the same buffer once and interpret the low 16 bits of the return as signed. All six table pointers in this fixture address that one buffer.

| Word | Guest result | [Host `(70 × word) >> 8`](../bigdata/build_probe_ramhist.py#L142) |
|---:|---:|---:|
| 256 | 70 | 70 |
| 500 | −120 | 136 |
| 1,024 | 24 | 280 |
| −1,024 | −24 | −280 |

The original benchmark discards the result. This fixture isolates arithmetic; constant cells cannot validate indexing. The game archives use the wide host calculation.

**Measured feasibility check.** An isolated alternative with six prepared bases and preweighted signed words used `MOVEA.W` for the first term, five `ADDA.W` instructions for the others, `MOVE.L` to a data register and `ASR.L #8`. It agreed on five constant vectors (−1024, −500, 0, 500, 1024) and twelve six-tuples from Python `random.Random(793).randint(-1024,1024)`. About 226 clocks per read over 20,000 iterations after loop subtraction. This used prepared offsets, both continuations present, scratch masks and a free address register. It excludes the extra cost on writes and integration with search.

**Exact identity.** Every weighted cell fits a signed word (`15 × 1024 = 15360`). Each current multiplier is odd. The low word of `(stored × inverse)` recovers the original signed cell, so the [existing gravity update](../bigdata/build_probe_ramhist.py#L83) can operate on the original units before reweighting. For weights `15, 11, 13, 9` the signed inverse constants are `−4369, −29789, 20165, −29127` respectively; all 2,049 possible inputs per weight were checked. The **sum** still needs a long. This identity is specific to these weights; changing weights changes the player.
