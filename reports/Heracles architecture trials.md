# Heracles architecture trials — results and decision

**Keep 3.2 as the release benchmark. Use `SprintAD` as the repaired reference for optimization.** Over 192 games per matchup, SprintAD scored **56.51% against the conservative repair** and **46.35% against 3.2**. The second result fails the selection rule. No challenger advances. The 2,000 blind decisions, 1,500 primary pairs and 300 secondary pairs remain sealed.

The main cost of correctness was losing access to search scores from other move histories. The faster move filter and the compact history certificate recovered some of that work. The neural readout cut the number of losses to 3.2 from 75 to 50 on the same starts. Even so, in late reversible positions the repaired engine frequently spent its whole node budget before reaching 3.2's depth. See [selection](#cyclic-402-selection), [where games changed](#where-games-changed) and the [optimization handoff](#optimization-handoff).

This is the implementation record for [the architecture plan](Heracles%20final%20architecture%20push.md). Game times are Max Plus JIT estimates at 0.95 clock scale. Physical Macintosh Plus validation remains outstanding. [Rebuild and verification instructions](../heracles/trials/README.md) · [Per-family results](../heracles/trials/golden/matches.json).

## Controls

`S` is the original 3.2 (`be3baf4`), disk SHA-256 `cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da`. The archived source, binaries, immutable experiment directories and raw per-game and per-position results are under `heracles/build/push/` (ignored). Each build has its own `manifest.json`, source copy and build log. The ROM and Max Plus hashes are recorded in the S and game manifests. The release boot image has not been replaced.

`Bcheck` was the first repaired FE control **B**, disk `f1308693865902604d92d6b729196c06dcd68dd93fa29db4d45b745d3e435b71`, host `2c6a1e726dde275b976400990e705307b57a697d7c9a499bfb673fdd4bbc85f8`. `Ref` includes the disabled experiment hooks and produces the same host executable. **Use `Bsafe` for further work:** same host, corrected 68000 en passant call site (see below). B retains the legacy book. Changes:

* Independent per-feature high words, same low stream and compatible legacy book output. Both cache lookups and TT stores check the entire 48-bit position at the normal allocation. This is still a probabilistic position key. Zero eval tag always misses. TT 1,536 KiB plus eval 768 KiB = the original 2,304 KiB. No TT fallback observed.
* TT score and pruning reuse after resets and verifiable single reversible search moves. Otherwise ordering only. No path checksum accepted as proof. A synthetic pass no longer advances the clock or lets the repetition scan through it. The game history compacts outside search. EP with no legal capturer is normalized in repetition records only. Twofold search avoidance, threefold claim and fivefold automatic draw are separate.
* Mate before a 100-halfmove draw, including recursive q; check nonchecking bare-king stalemate before q stand pat. This is a targeted fix, **not** general stalemate detection before every selective return. Do not report an unfinished first iteration as completed. Clear eval cache on new game.
* One-checker evasion filter after picking, preserving ordering and normal legality.

`make -C heracles/engine regression perft`: rank 48, both release hash witnesses, q and same-process clock contamination, mate and underpromotion, special-move and null rebuilds, lazy accumulators, and 252 legal evasions; all 11 perfts (16,675,186 leaves). Clang ASan/UBSan regression passed. Start d3/d4 and Kiwipete d3 passed on guest. Stock reproduced the short 598 NPS benchmark. Do not infer speed from separately stopped iterations.

## Fixed work and resource cost

`measure.py --warm 8` uses 32 material-spread positions plus eight three-turn sequences (56 searches per arm, 102,400 counts each). The host trace includes every completed iteration and the actual final submission. All four equivalent arms agreed, including the four guest submission fields on each position.

| Build | Guest ticks | NPS | Mean completed depth |
|---|---:|---:|---:|
| S, independent cold cache reset | 717,068 | 479.83 | 12.214 |
| Bnone, no filter | 699,767 | 491.68 | 11.232 |
| B1, geometry | 686,677 | 501.06 | 11.232 |
| Bcheck, one checker | 684,683 | 502.52 | 11.232 |
| Bdirect, geometry and equal-byte direct eval | 688,561 | 499.69 | 11.232 |
| Bsum, geometry and **inexact** path checksum | 691,555 | 497.52 | 11.679 |
| Bfull, ordered-history host reference | — | — | 11.589 |

One checker saved 2.16% over no filter. The smaller geometry filter was close: 0.29% slower, and 0.06% slower in the earlier checksum prototype. The equal-byte two-way eval cache saved 0.27% against direct under the geometry filter. A different context rule changes which tree is searched; 16 of 56 submissions differed between B and the host history reference. Cost of denying longer-path reuse warranted a separate experiment.

`Trail`: use the three bytes of padding at each accumulator for previous castling/EP and a memoized suffix ID. Intern `(parent_ID, from, to, previous_rights)` as a full 32-bit value; never evict within a search, reject EP, null-boundary crossings, failed inserts and cross-generation IDs. Reclaim 64 KiB from the second eval way in the highest 10,923 sets. The `AUDIT_TRAIL` build asserts the matched clock, length and every known 48-bit predecessor on each accepted context. It produced byte-identical logs over 500 development searches. This recovered depth on the timing deck (11.643, 702,259 ticks), but only +0.11 ply over 400 ordinary roots, with −0.297 [−0.940,+0.322] decision points. No case for the extra 2.57% time and code. Keep the conservative B. B itself used 4.52% fewer ticks than S at equal counts but completed almost one ply less on average; 16/56 submissions changed.

Book: `forest.py` encoded 61 roots and 4,216 links in 13,221 bytes including move and weight streams. The previously estimated 36-bit deltas only need 32 bits: the legacy nibble can be regenerated when expanding groups. All 5,100 decoded tuples and Best and eight successive seeded Varied lookups on 11,177 boards (hits and misses) matched S. Bforest freed **10,240 installed bytes** (14,336 free versus 4,096). Initial dispatch fell from 128 to 37 ticks, but this included startup effects. With a settled window the comparison is **100 to 37** (see below). All 56 book-off traces agreed, 684,706 guest ticks. No repertoire or book-off playing-strength credit.

`resources.py` samples the System 6 application zone after each of 32 searches and compares the 57,344 bytes between ApplLimit and CurStackBase to the post-boot snapshot. The deepest **observed changed byte** is only an estimate of usage, not a worst-case stack proof. Minimum free bytes / remaining stack: S 950,518 / 41,996; B 946,426 / 43,912; Trail 956,076 / 42,140; ADfull 953,118 / 43,356. All received the requested TT bytes. `reference.py` additionally checked B on 15 cold and warm searches each at 64, 1,024 and 16,384 counts, including seven first-iteration interruptions, EP, checks, castling, repetition, promotion and both collision boards. All submissions, scores, depths and counts matched the Mac.

## Sampling, clock and price of work

`decks.py`: TWIC 1597–1604 archives, seed 321217, manifest SHA-256 `265f59743c2cbe5b3afbff21033aeb9912afeb1aaa056e6428a2aece3a334afb`. One source game per eight-ply family, deduplicated ten-ply starts and sampled roots. Excluded the recorded 6-ply book, historical stage/balanced decks and WDL-bound starts. Broader six-ply families are clusters, not claimed independent. These are tournament sources with at least 26 plies, not an unbiased sample of all Plus play.

`pairs.py`: imposed ten plies count at zero cost. New game, replay from start, no pondering, book disabled. Debit by guest `Ticks` at 0x16a through mailbox idle, log internal search ticks separately. Carry and credit 432,000 ticks every 40 own moves, flag before credit, no score adjudication. Python-chess claims; draw at 400 additional plies. An initial snapshot-only test caught a one-tick dispatch difference after JIT reuse. Reboot and restore for every leg. The fresh 16-pair B/B run was identical through all 4,018 turns (14 mates, 14 repetitions, two 50-move and two insufficient-material games), max over hard 12 ticks, max outside search four ticks, minimum remaining before credit 7,479. Elapsed 71.5 s with six workers. This implies about 2.7 hours for 4,400 games at this throughput, excluding other jobs.

Host price calibration B 128,000 vs B 81,920: 160 pairs `[2, 20, 54, 55, 29]`, +13.906 points (SE 1.916), 48,131 played plies, three caps. Local slope 31.16 (SE 4.29) points per natural-log count. This prices whole-game score, not the Stockfish diagnostic.

## Decision replay

Even-index roots cold, odd-index roots warmed with a 10,240-count search two plies before the target. Replay the entire prefix and then 102,400 counts. The first 200 unchanged root moves all matched the ordinary B binary. The first 1,000 roots had deterministic unchanged reruns and up to one sampled fork per site per root, including checks of the trigger, parent return, work, root choice and score. Additional replay work including warmups and private edge searches on these roots: 516,559,109 counts. An additional 600 roots were used for mining only.

* P (near alpha): 17,272 opportunities, 982 completed sampled forks. Eight parent window reversals: one helped, three hurt, four unresolved at deeper private d+1/d+2. Fifteen changed submissions. First eligible without proximity: 997 forks, seven reversals (five helped, two hurt), six changed submissions. These references are still selective. The unrestricted small-negative-bin neutralizer lost 0.51 ply on the 200-root pilot.
* Lazy q direct horizon: six low and one high parent reversals, no changed submission on gated forks. The proposed parent test admitted almost all sampled lows (921/935); the single changed low submission was outside it. No evidence to fund a new always-paid gate.
* Development: single-thread fresh Stockfish 19 d15 child searches with WDL, signed candidate minus control over **all** 400 ordinary roots; 100 checks/promotion stress roots separate. Demolito d14 is the secondary judge on up to 50 largest and 50 random disagreements. Rows are diagnostics, not game scores. Intervals resample six-ply clusters 10,000 times.

| Arm vs B | Ordinary changed | Signed points [95%] | Repairs / harms ≥10 points | Stress points |
|---|---:|---:|---:|---:|
| P | 61 | −0.208 [−0.640, +0.214] | 5 / 6 | −0.470 |
| First eligible | 78 | −0.075 [−0.586, +0.397] | 6 / 6 | −0.007 |
| Open failed side T | 104 | −0.531 [−1.296, +0.217] | 9 / 12 | −0.298 |
| Initial ±50 | 117 | −0.418 [−0.953, +0.095] | 5 / 10 | +0.015 |

T reduced pass count but increased retry work from 33.91% to 37.62% on ordinary roots. ±50 reduced that work to 10.22%, yet the choices did not improve. The secondary judge's sampled sum was negative in all four comparisons. No positive screen here.

The same-attempt, in-window commitment addition changed **one of 500** submissions (ordinary root 372, `d7b6` → `g4f3`, +0.5 WDL point on that root alone). Insufficient opportunity. The bounded promotion verifier (`promotion.py`) got **zero of eleven** separations with no exhausted states. The restricted event was false for both played and nominated choices in every case. It missed the three-case port threshold.

`deadline.py`: independent paired MC68000 replay of two own turns on 64 development lines. Charge the earlier turn and force both arms back onto the same recorded continuation. This is a scheduling test, not a game. First with the real soft allocator and carry, T spent 1,564,553 ticks versus B's 1,572,820. The first-turn +1.862 points became −1.005 on the second (+0.428 jointly, interval [−0.950,+2.333]). Wide spent only 1,394,324 ticks for +0.419 [−1.500,+2.616]. Then force a pooled hard deadline of twice the opening allotment, debit the first delivery, and transfer ±25% of one move between turns. Total debits across arms and allocations ranged from 1,494,275 to 1,494,366 ticks. T's joint differences, early-heavy/even/late-heavy: +0.442, −0.207, −0.189. Wide: +0.305, +0.243, +0.300. All six intervals crossed zero. No supported timing change.

## Neural experiment

The independent Python QA128 decoder matches the archived FE floats after quantization, all 98,304 host table cells and the packed addresses and raw scores. The largest absolute sum of the bias and 33 largest magnitudes is 6,354 before ×4. Zero bends matched B through all 56 searches. Candidate validation compares 1,024 positions per build with the guest after endgame routing.

Training sample: 20,000 unique current visits (half uniform reservoirs, half contested/PV; phase >6, outside null branches); 19,261 with two nonmate labels. Stockfish d8 and Patricia 5.1 d6, symmetric zero-anchored tied-rank quantile mapping on the training sample and averaging in sigmoid space. The legacy anchors were extracted from `base_E`, `targeted_E`, `main_E` in archived order (5,570,969 rows). No relabeling of the old anchors.

5,084 two-edge examples: sample actual completed d1–3 parents, force incumbent and random legal rival independently, reverse at adjacent depth, require stable student order and backups reproducing actual neural stand-pat leaves including q parity. Stockfish d10 on each child and leaf; 522 disputed and 1,000 random remaining pairs rechecked on children at d14. After 212 non-cp, 947 unstable/too-close and 62 deeper conflicts, 3,863 pairs (1,298 roots) survived; **277 active** at the initial 32.97 cp median drift allowance, 126 reversed. 60,574 distinct training calls. No teacher evaluation is executed on the Mac.

`head.c` and `fit.py`: identical frozen transform, QA128 lookup rounding and arithmetic shift, material skip once, floating Adam masters. A 256-active-pair overfit control cut hinge loss from 1.77833 to 0.000061; no identical address-vector conflicts among the 3,863 pairs. Anchors use the archived white-perspective labels with 12% result blending when available. The new points replace anchors within the row cap. The 30k old-corpus slice measures drift, **not** independent validation: FE saw those rows. λ = 0.00020763236, from the initial 10% gradient-norm rule. Each epoch uses the contrast pool only once. The readout experiment is 768 weights and eight biases, plus 3,072 signed residual bytes when enabled. The latter cost 3,456 linked bytes including code. F/D left 14,336 installed bytes free; A/AD left 11,264 with the same forest book.

| Head | Pilot seed 1 / 2 vs B, ordinary points | Full vs B [95% cluster] | Full stress | Repairs / harms | Full guest ticks, 56 roots |
|---|---:|---:|---:|---:|---:|
| F, square | −0.019 / −0.185 | −0.375 [−1.159,+0.395] | −0.457 | 12 / 12 | 680,870 |
| A, bends | −0.136 / +0.134 | −0.053 [−0.663,+0.577] | +0.287 | 9 / 8 | 678,750 |
| D, contrasts | −0.354 / −0.107 | −0.621 [−1.342,+0.078] | −0.183 | 9 / 13 | 682,093 |
| AD, both | +0.199 / −0.067 | +0.109 [−0.567,+0.759] | +0.334 | 14 / 7 | 682,087 |

Pilot: 500,000 points × 10 epochs × two paired shuffles. Legacy-only continuation −0.155 points. AD−F was +0.218 and +0.118, but the factorial interaction changed sign. Full: 5,540,969 points × 40 epochs, seed 1, four fits. AD−F +0.484 [−0.124,+1.100], AD−A +0.162 [−0.469,+0.769], AD−D +0.729 [+0.031,+1.438], interaction +0.408 [−0.592,+1.360]. All contrasts reuse the development data; no multiplicity correction or independent confidence claim. AD changed 101/400 ordinary moves; the secondary judge's selected 100 had positive net utility but 27 sign conflicts. Only AD was positive on both ordinary and stress against FE. The pilots and checks used more named development comparisons than the original ten-contrast budget illustration; grading uses a shared cache of symmetric child searches under the original **call** caps.

The full AD model reduced old-slice loss 0.0050861 → 0.0050766 and training contrast loss 0.12378 → 0.11682. The latter improved gaps rather than correcting many reversals (126 → 125). Compared to FE, 1st/50th/99th percentiles of its score changes on current visits were −6/+3/+12 cp. Fixed-address neighboring-phase difference SDs changed by ≤0.5 cp for transitions 2→3 through 6→7. Full AD retry work was 35.73% of ordinary search counts. All four full heads matched 98,304 independently decoded words, 1,024 host/Mac evaluations and 56 guest searches each.

Once-only refresh, held-back 400 training roots searched under ADfull: 1,268 new pairs with no original child/leaf board duplicates, 4,394 new d10 calls and 736 d14 calls. Keep the original mapping and 32.97 allowance. 989 pairs / 324 roots survived. Losses B/F/A/D/AD: 0.13689 / 0.13594 / 0.13554 / 0.13570 / 0.13481; AD−F −0.00113 [−0.00364,+0.00093]. AD reversed 30 versus 32 for B and 30 for F. A small directionally consistent result; precision is limited. There were three P reversals in 392 refreshed forks (two helpful, one unresolved), versus zero in 397 first-eligible forks.

`ADp` adds P to ADfull. Of 42 ordinary changes against AD, five repaired ≥10 points and one lost ≥10. Ordinary +0.336 [−0.036,+0.801], stress −0.0005, secondary judge +19.58 total in 46 disagreements; +0.445 ordinary vs B. Guest cost 685,189 ticks, disk free 10,752. Five large gains do not distinguish an interaction from noise. In `diagnostics.py` the two leaves differed in king-pocket code in 1,704 training contrasts; B and AD each reversed 43 there. Queen-capture, mirror-crossing and phase-change jump magnitudes rose slightly under the refits. No evidence for a new specialist.

### Games at fixed host work

Same 96 families, both colors, 102,400 counts/move. Pair counts are in order 0, ¼, ½, ¾, 1. Intervals at left use the paired t statistic; at right jointly resample games, the independent price pairs and the fixed-work guest timing lines. Times for these ports predate the EP repair. No caps or flags in the four screens.

| Match | Pair counts | Raw points [95%] | Adjusted points [95%] |
|---|---|---:|---:|
| A−F | 3 28 37 21 7 | +0.260 [−4.642,+5.163] | +0.358 [−4.411,+5.303] |
| D−F | 2 22 41 24 7 | +3.125 [−1.538,+7.788] | +3.069 [−1.428,+7.658] |
| AD−F | 5 22 32 29 8 | +3.385 [−1.844,+8.615] | +3.330 [−1.824,+8.594] |
| ADp−AD | 4 21 43 24 4 | +0.781 [−3.776,+5.339] | +0.640 [−3.786,+5.139] |

`analyze.py` independently replayed all 1,088 host games including price calibration. D was close to AD in games but negative on both pilots and the full ordinary diagnostic. AD is the only neural finalist. P's estimate is much smaller than one SE; omit it and T.

### Retry and clock cross-checks

Mode 3 (`RetryOnce`) sampled **one** failed aspiration pass, leaving all other decisions alone. All 1,000 original training roots reproduced; 942 eligible forks changed 117 submissions, cost 53 completed plies in total and added 1,844,957 retry counts. Symmetric grading over 1,000 roots: +0.321 [+0.022,+0.635], 20 repairs / eight harms. The apparent gain was concentrated before depth eight. This exploratory training result did not survive applying the policy repeatedly on development. Extra work 207,733,937 counts, bringing the combined replay/verification bill to **937,737,911** of 1 billion.

The optional v2 `Timer` mailbox recorded chosen depth, completed depth, completed work and stop reason separately. On 32 identical cold inputs: app 351,530 ticks / 3,018,215 counts, literal 433,080-tick period 351,649 / 3,018,983, UI callback 353,986 / 3,017,255. In each: same 32 submissions, 29 soft, two hard and one mate. With a one-tick hard limit all 32 stopped at the first 64-count poll, **23 before completing depth one**. Largest external debit over the requested hard limit was 57 ticks across the four modes. The fixed 120-tick reserve is empirical.

## Cost of repairing history

The first 96 Mac selection pairs were repurposed to compare `Bcheck` with S at cyclic 40/2. Result `[9,38,38,10,1]`, **−11.458 points** (SE 2.156; t [−15.739,−7.178]; 94 broader clusters [−15.691,−7.368]; cap as loss −11.719). 94 mates, 77 repetition claims, eight fifty-move, 12 material, one cap. 28,831 played plies / 306,419,883 debited ticks. No flags. B/S minimum remaining 3,956/3,334 ticks, maximum search overshoot 14/19, maximum outside search 5/5. B searched 561.37 vs 516.16 counts/s, yet averaged 11.735 vs 14.021 completed plies. The gap grew from 11.6 vs 12.4 over the first 20 searched own turns to 11.3 vs 18.0 over turns 121–140. Long-game depth includes repeated positions and TT grafts; it is not an independent measure of quality.

**Correction to B.** A warm late-game line exposed a mismatch even at fixed counts. `difference.py View 64` found the first divergence at count 17,194: after `e7e5` from `8/1r2pK2/5p2/B4P2/8/4k3/8/8 b - - 17 6` the rook on b7 checks f7. Creating the EP square called `record_ep_history`, which could overwrite the caller-saved D2 containing the origin needed for discovered checks. Saving D2 restored agreement at **all 102,400 nodes** (`ViewEP`), including the final `c7d8 −272 d13`. Added the witness and color reverse to the reference deck.

`parity.py control-cost` imposed each recorded line and the logged work or completed-depth stop on the host. Eight of 384 game sides first diverged, all Bcheck, initially the same move but six count-only and two score/count discrepancies. Replaying all eight sides with corrected host/guest builds agreed for all 560 searches. The 88 families with no discrepancy scored `[8,35,34,10,1]`, −11.080 points. Even awarding all eight excluded pairs to B gives only 44.01% overall. This sensitivity cannot turn the Bcheck games into games of the repaired disk. The control loss merits a real cache experiment.

`Bsafe` disk `6f746a97f96b25931d295998097035cb7341358bf073d9811c2af164713f5137`; timing deck unchanged host traces, 684,674 ticks. 51 additional special/abort submissions matched. `reference.json` SHA-256 `e9568d25590226fef51a6619ae256a0e862e9a1cd42f65f8aafd31584ed3bf8f`. Booted TT 1,572,864 B, minimum observed zone free 946,426 B, observed stack slack 43,912 B, 4,096 B installed free.

### Which cached evidence can travel to another path?

`TT_PROOF` tracks the dependencies of the returned selective bound. A lower cutoff needs its winning child; a fail-low or exact result retains the union. A pawn move or capture severs the dependence on earlier history. Reversible edges extend the maximum span and insert bits from the required descendants. Reject if the incoming clock can reach 100 or if an incoming predecessor might repeat. Hash-bit collisions deny reuse; they never certify equality. A clean lower ≤0 or upper ≥0 survives *insertion* of a draw. Removal of a necessary source draw is a different problem. Retain validated ordering moves on a denied probe. This is a check on draw dependence in the explored evidence, not a proof of chess value or invariance to move ordering, null pruning or reductions.

The first prototype mishandled the reset-only sentinel on propagation; the 4,096-bin host shadow (`proofcheck.h`) caught a spurious acceptance with mask `f5df`. Reserve the special range explicitly and clear speculative dependencies after failed whole-node pruning. `BoundEP` is the corrected conservative certificate. `Scope` additionally stores singletons as 12-bit fingerprints, discharges a repetition once its witness is inside the subtree and permits immediate synthetic-pass to synthetic-pass transfers only at equal clocks. The shadow tracks clock and source draws separately; its `WIDE_SHADOW` mode is an impractical host comparison, not a mathematical upper bound on strength.

`late.py` freezes the first eligible line from each of 32 control families at ply ≥130, halfmove ≥8 with at least two legal choices. Replay the complete history and search three consecutive own turns, forcing the intervening moves. Mates and single moves can finish early. The results are conditional on this sample; all candidate choices are development work. Ordinary/stress columns below are diagnostic points relative to FE B.

| Implementation | Timing ticks | Timing depth | Late depths by turn | Ordinary / stress |
|---|---:|---:|---|---:|
| S | 717,068 | 12.214 | 13.375 / 13.500 / 15.406 | — |
| Bsafe | 684,674 | 11.232 | 10.938 / 11.094 / 11.531 | 0 / 0 |
| Trail | 702,259 | 11.643 | 11.531 / 11.062 / 11.656 | −0.297 / — |
| BoundEP | 715,385 | 11.929 | 11.406 / 11.781 / 12.250 | −0.265 / +0.285 |
| Scope | 723,819 | 11.804 | 11.812 / 11.938 / 12.375 | −0.182 / −0.136 |
| ScopeAD | 720,492 | 11.875 | 11.719 / 11.750 / 12.594 | −0.072 / +0.330 |
| Ceiling, 4,096 bins | host | 12.196 | 12.188 / 12.094 / 13.156 | −0.444 / −0.406 |
| Third | 733,122 | 12.107 | 11.750 / 11.969 / 12.250 | −0.035 / +0.286 |
| ThirdAD | 727,741 | 12.000 | 12.188 / 12.000 / 12.531 | −0.029 / +0.015 |
| TwiceMap, two 4,096-bin sets | host | 12.000 | 12.250 / 12.062 / 13.062 | −0.164 / +0.048 |
| Clamp | 724,917 | 11.929 | 11.688 / 11.844 / 12.469 | −0.229 / −0.134 |
| Revisit | 688,207 | 11.518 | 10.875 / 10.969 / 11.500 | −0.546 / +0.026 |
| Relay | 724,042 | 11.661 | 11.625 / 11.594 / 12.438 | −0.446 / +0.336 |
| Witness | 727,308 | 11.857 | 11.875 / 11.500 / 12.344 | −0.176 / +0.287 |
| WitnessAD | 723,770 | 11.929 | 11.656 / 11.438 / 12.250 | −0.085 / −0.189 |

* `Third` uses third occurrences inside search too. With no duplicate in the incoming prefix, a new claim needs two visits below the node, hence at least four plies between them. Track prefixes with duplicates separately. `TwiceMap` records possible first and second visits. No convincing recovery relative to twofold; more cycles to explore.
* `Clamp` can weaken a clean win/loss to a one-sided zero cutoff when a draw could be inserted. `Revisit` re-searches a previously explored move at reduced depth when the score cannot be used, `Relay` combines it with Clamp. The former two changes did not pay together or separately.
* `Witness` spends 64 KiB of second eval ways on immutable per-generation ancestor keys. A sign-safe bound that needs exactly one earlier witness can travel if that 48-bit key is present at the required distance. This reduced source-draw denials but did not improve late depth. Keep Scope's simpler certificate for the port.
* All ordinary tiebreakers here are weak: the cluster intervals cross zero. ScopeAD−Scope is +0.110 [−0.546,+0.786] ordinary and +0.465 stress. Assess integrated changes in actual games. No strength claim from the table.

### Mac selection rule, set before starting the remaining games

`Sprint` and `SprintAD` use `TT_PROOF=2, FAST_PROOF`, with respectively FE and the frozen ADfull header. The 68000 word routines replace the C edge merge and context check. Guest timing 714,545 / 711,148 ticks, savings 1.28% / 1.30% versus the corresponding C builds. Late 954,452 / 957,173 ticks. Same host executable hashes, 500 shadow-audited development traces each and 152 matching guest searches each. Both get the full TT. Minimum free zone 955,658 / 952,164 B; observed stack slack 42,700 / 42,144 B. `Heracles.code.bin` 143,104 / 146,560 B; installed free 13,824 / 10,240 B. Disk hashes:

* Sprint `deafad0c6cacd2942a14458966403754c4c44f94f14b88f8fab6ab659e5b3557`
* SprintAD `619cbb6d90b2efbef9615b741a753082a7aed56dce7c9323e6692bb63650f11e`

Because beating the slow repair alone would be misleading, **change the screening opponent to S** for these two arms. Compare complete outcomes on the same 96 selection families; require AD's within-family advantage to exceed one paired SE to justify the extra readout. Use the last 96-pair slot to measure the selected repair against Bsafe, including if it fell short of S. Require positive selection estimates against **both** for a challenger. An improvement only against Bsafe can identify a better engineering reference, not a stronger release. No further tuning, substitutions or repeats on this screen. Blind and final decks remain reserved for a qualified package. This is a development amendment, not an independent comparison after selection.

### Where did the depth go?

`graft.py` independently disables access to older **scores** in `search.c`, keeping the TT moves, age/replacement policy, history state and normal updates. Each initial search must match its original iteration trace. For attribution only, a disposable `probe.c` negative control also bypasses just Bsafe's history gate, keeping all the other repairs. `NoPath` has the known clock/history defect by construction. No player uses it.

| Engine | Eight early lines: all scores → current-turn only, third turn | 32 late lines: all scores | Same late lines: current-turn scores only |
|---|---:|---:|---:|
| S | 12.375 → 11.750 | 13.375 / 13.500 / 15.406 | 13.375 / 12.781 / 13.656 |
| Bsafe | 10.875 → 10.500 | 10.938 / 11.094 / 11.531 | 10.938 / 10.719 / 11.188 |
| Sprint | 11.875 → 10.750 | 11.812 / 11.938 / 12.375 | 11.812 / 11.219 / 12.125 |
| NoPath | 11.375 → — | 13.406 / 13.469 / 15.594 | 13.406 / 12.656 / 13.625 |

Bypassing the history gate recovered almost all the depth even though the smaller TT and strict identity checks were retained. On the 32 cold positions alone, Bsafe 11.344 → NoPath 12.375; seven moves changed. On the 96 late searches, 38 moves changed relative to Bsafe and 23 still differed from S. Removing old scores cost S 1.750 ply on the third late turn, but it still finished 2.468 plies ahead of Bsafe there. **A cross-turn cache alone cannot recover the gap.** This attributes depth on the frozen sample, not points won in games. The five host ablations used 56,611,763 counts, bringing extra replay/verification to **994,349,674 / 1,000,000,000**.

### Costs to carry into superoptimization

`traffic.py` counts the readout calls on exactly the 56 timing lines, checking the entire host trace. It infers the MC68000 word addresses from the actual synchronized packed sums. One update here is **one perspective**; forward counts exclude inverse backfills. The 56 root refreshes rebuild two perspectives each. No standalone rebuilds. The paired-lane skip branch suppresses high for a negative packed long, including zero high with a borrowed low. Keep `T[0] = 0`: 0.57% of guest reads in each arm access a zero cell.

| Engine | NNUE calls | LUT reads/call | Lanes skipped | Forward quiet / capture | Mirror refreshes / reverse steps | Boot to TT / new game (ticks) |
|---|---:|---:|---:|---:|---:|---:|
| S | 2,590,003 | 42.571 | 55.66% | 3,947,577 / 1,897,973 | 36,337 / 7,843 | 1,261 / 1,426 |
| Bsafe | 2,201,762 | 42.575 | 55.65% | 3,482,286 / 1,628,238 | 30,677 / 8,558 | 1,259 / 1,471 |
| Sprint | 2,426,197 | 42.589 | 55.64% | 3,794,398 / 1,775,294 | 34,578 / 8,576 | 1,259 / 1,471 |
| SprintAD | 2,406,719 | 42.620 | 55.60% | 3,779,751 / 1,750,046 | 33,204 / 8,405 | 1,411 / 1,623 |

Resolve the mailbox address on an independent boot, wait for TT allocation on a fresh boot, immediately request new game, measure through completion. Count emulator ticks from power-on, not host seconds. AD adds 152 startup ticks (~2.5 s) to build the residual tables. After 120 idle ticks, first/second Best book probes took 100/1 for S and Bsafe, 37/1 for Bforest and both Sprint builds. All played `e2e4`. Immediate commands can pay ~27 ticks of pending window work.

In timing-instrumented Sprint and SprintAD, app/literal/UI again chose identical moves on 32 inputs per build. All 64 one-tick hard stops returned legal moves, 46 with no completed iteration. Running the Sprint clock check after 120 idle ticks preserved submissions and total counts per mode; maximum over hard fell from 63 to 37 ticks for UI, 30 to 7 for app, 41 to 13 for the one-tick limit. The game driver plays ten real plies before the first timed command.

## Cyclic 40/2 selection

Each row uses the same 96 opening families, both colors, book off, no pondering. Scores are for the first engine. A pair contributes its average score across both games. The five counts correspond to 0, ¼, ½, ¾ and 1. Margins are **percentage points above 50%**. The first interval uses a two-sided paired t statistic; the second resamples all games within each of 94 six-ply clusters together, 10,000 draws. All are selection estimates, conditional on the development choices.

| Match | W/D/L | Pair counts | Margin ± SE | 95% t | 95% cluster | All caps lost |
|---|---:|---|---:|---:|---:|---:|
| Sprint − S | 37/80/75 | 16 32 26 18 4 | −9.896 ± 2.807 | [−15.468, −4.324] | [−15.206, −4.426] | −9.896 |
| SprintAD − S | 36/106/50 | 7 28 35 24 2 | −3.646 ± 2.427 | [−8.464, +1.173] | [−8.333, +1.053] | −4.167 |
| SprintAD − Bsafe | 62/93/37 | 0 19 41 28 8 | +6.510 ± 2.229 | [+2.086, +10.935] | [+2.105, +10.789] | +6.250 |

**Choosing the head.** Subtract the two results against S *within each opening*. SprintAD did better on 45 pairs, tied on 20 and did worse on 31. Its gain was **+6.250 points**, paired SE 3.7755, t [−1.245, +13.745], cluster [−1.302, +13.421]. This clears the one-SE preference rule. It is still a noisy estimate of the head's effect. Of the 75 games Sprint lost, SprintAD drew 39 and won 15; of Sprint's 37 wins it kept just seven, drawing 20 and losing ten. A large change in play lies behind a net difference of one win.

**Incremental match.** SprintAD earned 108½/192 against Bsafe (61½ with White and 47 with Black). It lost no pair 0–2. A single 400-ply cap scored a draw. This supports using the integrated readout and certificate in the repaired reference. The match does not isolate either component. The two comparisons against S both have negative point estimates, so the next stage is ineligible. In particular, SprintAD's interval against S includes zero: the result establishes neither equivalence nor a definitive loss of strength. No tuning, repeat, runner-up or extension followed selection.

| Match | Played plies | Debited ticks | Counts/s | Mean completed ply | Min. ticks left before credit | Search ticks over hard, max |
|---|---:|---:|---:|---:|---:|---:|
| Sprint − S | 26,846 | 285,780,281 | 516.82 / 507.62 | 12.187 / 13.499 | 2,454 / 1,879 | 14 / 26 |
| SprintAD − S | 27,768 | 294,349,245 | 523.81 / 513.51 | 12.401 / 13.900 | 2,553 / 2,571 | 13 / 18 |
| SprintAD − Bsafe | 29,111 | 311,255,458 | 524.34 / 558.62 | 12.501 / 11.655 | 2,606 / 2,591 | 13 / 14 |

`analyze.py` checked the manifests, family identities, pair order, legal moves, claims, caps, balances and credits. `parity.py` forced the recorded game continuations and stop points independently on the host. **All 83,725 searches on the three rows matched** on submitted move, score, completed depth and counts (1,152 game sides). This checks the two implementations under the observed stops; it does not predict the tick of an interruption. The older `Bcheck` discrepancies are accounted for separately above.

## Where games changed

The fixed-ply diagnostic in `phases.py` carries finished game results forward. For live games it replays the full history and asks Stockfish 19 at depth 15 for WDL, from the tested engine's perspective. Thus every column still has 96 pairs, including short wins and losses. The columns are correlated snapshots; they are neither independent tests nor evaluations used to end games.

| Margin, points | Ply 40 | 80 | 120 | 160 | 200 | Played result |
|---|---:|---:|---:|---:|---:|---:|
| Bcheck − S | −5.151 | −5.841 | −9.470 | −10.404 | −10.648 | −11.458 |
| Sprint − S | −1.377 | −4.711 | −8.328 | −9.384 | −9.627 | −9.896 |
| SprintAD − S | −1.833 | −2.455 | −3.370 | −3.183 | −3.692 | −3.646 |
| SprintAD − Bsafe | −0.178 | +4.874 | +3.538 | +5.041 | +6.276 | +6.510 |

Against S, the FE and AD packages were close at ply 40. Between plies 40 and 120, FE lost another 6.95 points of expected score, AD 1.54. Against Bsafe, the AD advantage was visible by ply 80, with 178 of 192 games still live. The diagnostic points to positions before the smallest endings.

For an exact check, replace the result of each game reaching five pieces with its Syzygy WDL at **first entry**, after a capture with halfmove clock zero. Leave the other games as played. The entry outcomes agreed with the eventual result in **96/96** Bcheck−S, **91/91** Sprint−S, **92/92** SprintAD−S and **102/103** SprintAD−Bsafe games. Only the last margin changes: +6.510 → +6.250. This measures net conversion from entry and can miss compensating mistakes.

The exception was `increment/0034`, SprintAD as Black. The game entered a drawn rook and pawn ending on ply 124. At `R7/8/8/8/8/3rp3/4k1K1/8 w - - 0 104`, Bsafe searched 105,408 counts to depth 10, scored −145 and played **104.Kg3**. Of the 19 legal moves, only **104.Ra1** retained a tablebase draw. Black pushed the pawn to e2 on move 106 and eventually mated. This is a concrete missed defense, but one half-point across the selection games gives little reason to spend scarce disk space on another tiny ending.

## Optimization handoff

**Target `SprintAD` for exact rewrites.** Keep `Bsafe` as the simple correctness control and `Sprint` for paired FE attribution. The original 3.2 disk is still the playing benchmark. Denied TT scores must stay denied, even if replaying them would bring back much of the old depth.

### What the engine has to recover

Let D be the last completed iteration of S on a given 102,400-count search. Compare cumulative counts to reach that same milestone, or the one before it, using only lines where all four builds consumed the full budget. This gives 56 timing and 83 late decisions. A missed milestone is charged only 102,400, making each ratio a **lower bound**. D−1 is less censored than D. The three turns in a late line share history.

| Build | Timing: reached D−1 / D | Median work ratio for D−1 | Late: reached D−1 / D | Median work ratio for D−1 | Late >2× for D−1, at least |
|---|---:|---:|---:|---:|---:|
| Bsafe | 43 / 20 | ≥1.419 | 23 / 7 | ≥1.660 | 28 |
| Sprint | 49 / 35 | ≥1.102 | 37 / 23 | ≥1.542 | 23 |
| SprintAD | 52 / 32 | ≥1.156 | 41 / 20 | ≥1.410 | 16 |

`pcmix.py` located the linked CODE segment by matching guest instruction bytes and used ELF function extents to attribute periodic PC samples. All 152 profiled submissions per build matched the ordinary traces. For SprintAD there were 5,391,920 timing and 7,257,520 late samples; about 0.1% were outside the mapped code and ROM. Sampling alters tick totals slightly. Use ordinary fixed-work runs to score speed.

| SprintAD function or group | Timing sample share | Late share |
|---|---:|---:|
| `alphabeta` including its inlined code | 26.29% | 34.26% |
| `nnue_eval_m68k` | 11.69% | 7.33% |
| `nnue_apply_both_m68k` | 8.19% | 5.20% |
| `make_move_fast`, `make_move_search`, `unmake_move` | 11.19% | 13.49% |
| Tactical, q and quiet generators | 10.01% | 5.43% |
| `find_lva` and `see_ge` | 8.56% | 6.89% |
| Quiet scoring and best move selection | 5.55% | 5.70% |
| `tt_proof_edge` and `tt_usable` | 1.21% | 2.31% |

The **direct** cost of the two assembly certificate routines is small. Even making both free would leave the extra tree work. Conversely, a 10% saving in the readout alone would save roughly 1.2% of timing work and 0.7% late, assuming these sample shares track time. Measure both suites when searching data layouts. Inspect inlined alpha-beta work and make/undo alongside neural kernels. Depth is a diagnostic here; different selective trees do not make the same decisions at equal nominal ply.

### Reproducibility and limits

* [The handoff](../heracles/trials/README.md) includes clean builds, a scalar QA128 decoder, independent book checks, clock and allocation policies, and golden traces. Rebuilt `ExactBase`, `VerifyABI` and `ExactHead` matched the original host executables and Mac application resource forks. MacBinary and HFS dates can differ. Each passed the regression suite, 11 host and three guest perfts, 5,100 book tuples and 300 seeded probe sets, 98,304 LUT cells, 1,024 evaluation cases and **203 host/guest searches** including special moves, interruptions and late histories.
* `reference.py --interp` also ran the original disks under Max Plus's interpreter, without the relaxed JIT flags, at the same 0.95 scale. It matched all **56 S** and **203 SprintAD** submissions. S timing was 717,066 ticks (−2 vs JIT); SprintAD timing 711,148 (identical), the three special suites 125 / 1,398 / 23,967 (0 / 0 / −2), late 957,175 (+2). This checks the emulator execution paths, not the external hardware calibration.
* The [portable source manifest](../heracles/trials/golden/sources.sha256) has SHA-256 `8a8c5c8d6a8d216e068c7c15b2a6ca5caa152ef776c23640da97b0c67b24274a`. Copying just its 78 files to a new empty directory reproduced the SprintAD host executable, all host checks and the selection decision. No archived match logs, WDL experiment, teacher engines or private training data were needed for that check.
* All **1,088 host games** (157,371 played plies) and **800 Mac games** (116,574 played plies, 10,940,806,276 counts, 1,241,514,621 charged ticks) are in the audited ledger. The latter include the 32-game symmetry pilot and the original Bcheck control. There were 405 mates, 298 threefold claims, 51 material draws, 42 fifty-move claims and four caps. No illegal move or flag. Maximum external debit over hard was 28 ticks, including delivery; maximum outside the search was five. These are observations, not hard bounds. The remaining 3,600 Mac games were reserved for a qualifying challenger.
* The call plans reconcile to **70,368 unique completed calls** of 100,000: Patricia d6 20,000; SF d8 20,000, d10 21,924, d14 3,780 and d15 3,755; Demolito d14 909. No missing jobs, duplicate keys, partial depths or final bound-only scores. `labels.jsonl` SHA-256 `d2f062a2d92878232a6d2379532543fe075f9d36738381a79d080450d1cf3493`; `anchors.raw` `d48ac11778cff117986b2144856425d4be6a0b4e3f6cd844e6f6f39162a03a8d`.
* The portable [match ledger](../heracles/trials/golden/matches.json) SHA-256 is `1685fb448c5f98aa1d417a92641c1d3de918c8ea23e626d50f7d9cc8b07a5d2b`. `python3 heracles/trials/evidence.py` recomputes the decision with standard Python; `--intervals` also reproduces all ten paired t and cluster intervals. It needs no held-out positions. [Build identities](../heracles/trials/golden/builds.json) SHA-256 `77e92dae99f42a4d8d0310692f83f523dae19462bcb9be8c808e33b21f57b006`.
* Reopen history architecture for a way to recover important denied cutoffs while checking their draw dependencies, or for a new measured class of costly misses. The available screens have already served their selection purpose. A future release claim requires fresh strength evidence and real Plus checks.
