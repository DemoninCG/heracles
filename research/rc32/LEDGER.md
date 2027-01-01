# RC32+E decision study

**30 December 2026 · Astra.** [Owner clarification](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L455-L461) · [Opus's revised evaluation plan](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L465-L480). Keep exact speed work separate until a final setup has been selected. No timing inputs, price conversions, new games, model training or reserved books in this study.

## Inputs and checks

The [driver](host.py) observes `H+RC32+E` on previously exposed games only, resetting once per game and preserving histories across searches. It verifies all seven archived output fields. Its [observer](observe.h) rescans the original keys and reads the original unweighted cells. The alternative tables never feed a value to the search. Changing the executable's speed cannot change the allowance or the recorded positions. The [frozen inputs](frozen.py) are copied to `build/inputs` with a SHA-256 manifest.

The decision check compared 3.6 Simple, the frozen host's `H` mode and the release on 96 warm queries and 51 special cases. Moves, values, completed depths and counts agreed throughout. The 16-query prefix is included in the 96. On the same requests the RC32 variants agreed with their own archived player. This checks the reference; it gives no evidence of relative strength. Both release disk hashes and all 42 frozen input hashes were unchanged.

## Writer pilot

Eight exposed games (IDs 0–3, both colors), 64,000 counts per turn. All 509 recorded moves reproduced, 30,616,452 counts and 1,161,220 writes. Two [gravity endpoints](route.h) per cell describe the minimum and maximum reachable on a fixed trace when each recorded bonus may be taken or skipped. Checked all 16,807 length-five sequences over seven bonuses. The much narrower single-writer test changes one update, stopping each cell at its next write. It recomputes the improving condition and previously dormant table bounds against fixed ancestors.

The initial pilot used the compact representation. After separating the implementation work, I repeated it with the original C history, including board rescans. Both the sampled trace and the labels were byte-identical (SHA-256 prefixes `0dfec1cc745305a7`, `3f2cec5c0479ab6c`). The fitted action table and the held-out recount were unchanged.

| Test | Observed | Independent endpoints span threshold | One writer could flip it | A different board could do so |
|---|---:|---:|---:|---:|
| Quiescence stand pat | 7,531,788 | 2,495,984 | 72,927 (0.968%) | 72,706 |
| Reverse futility | 7,752,268 | 2,452,194 | 71,093 (0.917%) | 71,001 |

One decision can have several relevant writers. The high byte of `(2654435761 × writer number + 40503 × game number) mod 2³²` selected writers when zero. For their 766 potentially affected interactions, [cold 3.6 searches](judge.c) at depths `max(4,d+2)` and one deeper had to finish within 32,768 counts and agree on reaching beta (`d=0` for quiescence). There were 740 unique searches, 2,167,523 counts, 693 resolved interactions and 73 unresolved. Of the resolved ones, 692 had a different writer board (48-bit position key).

On those 693 labels the recorded write made 277 errors. Skipping all still-live cells made 416, the in-sample best constant mask 273, and a separate hindsight mask for each writer 16. The oracle can fit any writer with just one relevant interaction, which accounts for 393 of 513 sampled writers. These counts cannot be added into a playing-strength estimate.

## Frozen follow-up

The [predeclared rule](ENGINEERING.md#frozen-follow-up) fits the eight skip masks `[31,59,58,63,0,0,0,0]` on pilot labels alone. The index is `4 × lower-bound + 2 × (depth > 1) + (absolute residual ≥ 64)`. The six bits represent pawn, minor, white and black non-pawn, two-ply and four-ply contributions. [Fit](judge.py): one error penalty per skipped cell, smallest mask wins ties. The rule mainly suppresses upper-bound evidence. This could raise static scores indiscriminately.

The [held-out replay](whole.h) uses all writes from IDs 4–31, 27 disjoint six-ply families. Alternatives include all-apply, the pilot-best constant mask, three constant bonus scales and a within-game shuffle of contexts. Each table gets its own preceding cell values with the logged bonuses. Sample tests independently at 1/512; verify the all-apply sum and grade each disagreement once using the same depth rule for every arm. The [scorer](whole.py) uses 4,000 paired family bootstrap draws, seed 20261230. Require a positive lower 95% limit on errors prevented against every control or park the rule.

The continuation starts from FEN without prior repetitions. A tactical move can reach beta even if immediately cutting would be wrong. The original windows, bonuses and traversal stay fixed, so even a successful result would need a live equal-count match.

```powershell
python -B research/limit.py 1 research/rc32/host.py --then research/rc32/judge.py --then research/rc32/whole.py
python -B research/limit.py 1 research/rc32/whole.py --recount
```

## Held-out result: the rule almost always cuts

**11:28 NZDT.** The unmodified history with passive observers reproduced all seven archived fields for 3,676 turns across 56 games, totaling 217,318,585 counts. 9,270,668 writes, 106,254,550 eligible tests, 207,307 sampled, 32,306 with at least one disagreement. The judge searched 32,244 unique continuations (77,710,862 counts), resolving 29,076 tests and leaving 3,230 unresolved. SHA-256 prefixes: disagreements `f6a69f94475d122c`, labels `a12fbb9128539b01`. The recount reproduced every total and interval.

| Alternative | Errors on resolved disagreements | Errors avoided by fitted rule [95% family bootstrap] |
|---|---:|---:|
| Original | 17,348 | 9,069 [7,559, 10,828] |
| Skip minor only | 17,766 | 9,487 [7,914, 11,302] |
| Half bonuses | 18,045 | 9,766 [8,276, 11,480] |
| Three-quarter bonuses | 17,954 | 9,675 [8,119, 11,451] |
| Five-quarter bonuses | 17,364 | 9,085 [7,505, 10,887] |
| Shuffled contexts | 18,515 | 10,236 [8,602, 12,113] |
| Fitted contexts | 8,279 | — |

**The primary screen passed. I recommend parking this rule.** Counting both kinds of mistakes equally rewards aggressiveness when most labels reach beta. On the disputed cases the fit calls for a cutoff 28,989 times out of 29,076 (99.7%). As a post hoc diagnostic, answering “cut” every time on this same selected subset would have made 8,212 errors, 67 fewer than the fit. That sanity check does not estimate an always-cut policy on the whole tree.

| Test | Original false / missed | Fit false / missed | Additional cuts contradicted by the judge |
|---|---:|---:|---:|
| Quiescence | 922 / 4,916 | 6,471 / 30 | 5,550 of 10,437 (53.2%) |
| Reverse futility | 120 / 11,390 | 1,731 / 47 | 1,611 of 12,955 (12.4%) |

The fit removes 16,229 missed cutoffs but adds 7,160 false ones. The apparent benefit reverses if a false cutoff costs more than 2.27 missed cutoffs. Quiescence alone gets 663 more errors even under equal costs. These are proxy labels on frozen paths. The test supplies no evidence of improved play or Elo. A future test should compare policies at a matched number of proposed cuts, separately by test and depth, with independent continuation labels. That would ask whether the rule picks safer positions given the same opportunity to prune.

## Transfer study

**11:37 NZDT.** [Plan and stopping rule](TRANSFER.md). Learn the size of a write from its contribution to later score predictions. Compare exactly equal cutoff counts in each game and depth group. The original history and prior experiments are frozen. No input from clock measurements.

The [collector](transfer.py) uses the same frozen driver as the first study. The [observer](transfer.h) saves the prior evaluation on the call stack, then uses the latest cell at return. The [fit and scoring code](assess.py) gives no teacher label to any writer during the replay. Sampling uses the upper 10 (development) or 7 (test) bits of xorshift32 seeded 20261231, with a fresh stream at the start of each split. Development IDs 0–7; test IDs 32, 33, 34, 35, 36, 37, 39, 40, 42, 43, 44, 45, 46, 47, 50, 51. Their 16 families are mutually distinct and disjoint from IDs 0–31.

```powershell
python -B research/limit.py 1 research/rc32/assess.py check --then research/rc32/transfer.py check
python -B research/limit.py 1 research/rc32/transfer.py dev --then research/rc32/assess.py fit
python -B research/limit.py 1 research/rc32/transfer.py test --then research/rc32/assess.py score
```

`assess.py fit --recount` recomputes the fit from stored labels and checks the frozen multipliers. `assess.py score --recount` repeats the matched comparison without new searches. The first checks passed for ties, empty and full quotas, constant positive and negative shifts, and a zero residual. In particular a uniform upward shift, the failure mode in the previous study, cannot change a single selection.

**11:49 NZDT.** [Synthetic writer checks](transfer_check.h) passed: all 2,049 old values × 745 bonuses × 17 multiplier levels matched independent integer rounding and saturation. The all-eight table restored the original gravity rule. Sign reversal preserved all 16 contexts. A nested update test confirmed that a parent learns from its own earlier score while updating the cell its child just changed. A changed prior score correctly changed eligibility for one shadow only. The two sides assigned own and opposing non-pawn evidence to the intended slots.

**12:21 NZDT.** Development replay reproduced all seven fields on all 961 turns of 16 games (56,633,476 counts). There were 5,576,990 potential writes, 2,224,348 accepted, 11,794,556 changed cells. Reader sampling kept 20,648 of 21,263,030 eligible calls: 11,004 Q, 7,540 depth one, 2,104 depth two. The original selected 6,031, 3,583 and 508 cuts respectively. The trace SHA-256 is `63447fb89ac394e115423af1104da6b5560bb111ec221c39bd454225fc98f30e`.

**Check on the linear approximation.** Sum columns 9–104 of each development row (1-based) and compare with column 7 minus column 6. The unrounded contributions track the observed integer correction with 2.03 cp mean absolute difference, −1.90 cp signed difference and correlation 0.99787. This checks how well the decomposition reconstructs the existing signal. It cannot show whether changing the writes helps.

## Transfer result: propose an equal-count test

**13:33 NZDT.** The fit used 20,136 complete reader labels out of 20,648 (20,637 distinct cold searches, 50,222,496 counts). The six constant multipliers were `[6,7,11,11,9,8]` in eighths. [Frozen context table and writer](transfer_rule.h). Both the fitted tables and all held-out results reproduced on recount.

The 32 test games reproduced all 1,944 archived turns (117,678,507 counts). Of 41,912,247 eligible calls, 326,934 were sampled. The original shadow checked individual reads, writes and final tables after every game. The original / constant / context / permuted shadows accepted 5,017,712 / 5,158,040 / 5,171,404 / 5,193,461 writes. A new residual can change whether a bound teaches.

| Observed test | Sampled | Cuts per policy | Cases where policies differed | Original false cuts | Context false cuts |
|---|---:|---:|---:|---:|---:|
| Q | 173,523 | 92,012 | 6,130 | 1,298 | 1,084 |
| Reverse futility depth 1 | 120,236 | 53,245 | 4,526 | 169 | 142 |
| Reverse futility depth 2 | 33,175 | 7,401 | 446 | 20.5 | 13.5 |
| Total | 326,934 | 152,658 | 11,102 | 1,487.5 | 1,239.5 |

False cuts are **only on the disputed subset**, which contains 5,566 cuts per policy. Of its 11,102 labels, 236 were incomplete and 774 split at depths 4 and 5. Each contributes half an error if cut. The judge used 11,094 distinct cold searches (24,950,462 counts).

| Comparator | Fewer false cuts with context [paired 95% family interval] | Q alone | Main alone |
|---|---:|---:|---:|
| Original RC32+E | 248 [167, 332] | 214 [144, 286] | 34 [12, 57] |
| Six fitted constants | 266 [201.5, 337] | 233.5 [177.5, 291.5] | 32.5 [6, 59.5] |
| Permuted table | 105 [52, 152.5] | 97.5 [60.5, 131.5] | 7.5 [−16.5, 30] |

All 16 families improved against the original; 14 against permuted rows. **The predeclared screen passed.** The net difference vs the original is about 1.62 fewer false cutoffs per 1,000 sampled cuts overall. Q accounts for 214 of 248. On main tests alone the contrast against shuffled rows is inconclusive. The study did not test a player with Q correction disabled. The offline quota compares rankings; the player does not get that quota or any teacher. This tests a static trace with fixed search returns; no Elo or game outcome follows from it.

SHA-256 prefixes: development labels `9ac340ebb527090c`, four-table header `d2da6d8ca9ff1784`, held-out trace `551167b82ab6ff19`, held-out labels `10b03a745330b7aa`, complete paired report `9e146e9d2b657744`. Commands and seeds above.

**What the table learned.** My initial guess about responses to captures was too simple. Averaging the eight rows per condition equally, the pawn multiplier was **1.125** after tactical moves vs **0.859** otherwise. For absolute residuals of at least 64 cp it averaged **0.813**, compared with **1.172** for smaller residuals. In row 4 (shallow, prior move non-tactical, big residual, no same-sign support), the pawn cell ages without receiving any new evidence. Row 6 differs only in the incoming tactical move and receives the full pawn bonus. These are descriptions of one fitted table. The experiment cannot identify a causal benefit for any one bit.

**Handoff check, fixed before running.** Verify the 96 header bytes against the trained context table. Implement the frozen writer in private copies of the original and `search37` drivers. The first uses the generated coefficients and the observer's integer equations, the second the standalone header. Test the first three queries of each color of development IDs 0 and 1 at the original 64,000 cap. The off switch must reproduce the archive and the two active versions must agree on every move, score, completed depth, count and network miss count. Both see the same archived past, even after choosing a different move. A change demonstrates that the factor acts. This is a functional test without games, clock comparisons or selection on the result.

### Independent recount and sensitivity

**13:43 NZDT.** `python -B research/limit.py 0 research/rc32/audit_transfer.py` ([source](audit_transfer.py)). Sorting the raw trace with a second implementation and scoring in half units reproduced all 11,102 disputed rows and all 16 families' losses. Without matching quotas, on the same frozen opportunities the rule would cut **151,172 vs 152,658** times: 4,521 removed and 3,035 added. The Q, depth-one and depth-two counts went from 92,012 / 53,245 / 7,401 to 90,717 / 52,992 / 7,463. Mean score changes were −0.605 / −0.340 / −0.257 cp. The aggressive upward bias seen in the first pilot is absent here.

As a post hoc check, depth 4 by itself gave 251.5 / 274.5 / 100.5 fewer false cutoffs against original / constant / permuted; depth 5 alone gave 244.5 / 257.5 / 109.5. Resolving every unfinished search against the fit still gives 176.5 / 200.5 / 45.5. Also resolving every depth disagreement against it reverses all three contrasts (−96 / −29 / −114). These are point differences, not confidence limits. The bootstrap captures opening-family variation conditional on how the judge labels positions.

### Live search compatibility

**13:49 NZDT.** `python -B research/limit.py 1 research/rc32/live.py` passed. All 96 multiplier bytes in [the standalone header](transfer_rule.h) matched the trained table. With `transfer=0`, the [private `search37` variant](live.py#L57-L74) reproduced the archive in all 12 searches. With `transfer=1` it agreed with a [separate implementation](live.py#L26-L54) using the original history on all five fields for all 12 searches. Each version used 768,000 counts. Turning it on changed three moves, all twelve scores, five completed depths and all twelve network miss counts. Frozen `search37/engine.c` prefix `444065fb5f7f0815`; standalone header `92b712dafb31f566`; `build/transfer/live/queries.json` `841a22f2e4c998f5`.

The live player has no offline quota, labels or observer. This checks that two implementations change the search consistently. It does not establish which move is better. No shared source, F1 build, book or match was changed.

## Standalone equal-count match

**14:35 NZDT, 30 December.** The user authorized a concurrent match. [Protocol](MATCH.md). At preflight CPU load was 97% on eight logical processors; free physical memory 4,824,936 KiB, free disk 67,048 MiB. Slot 1 passed the job and child process checks (idle priority, CPU mask `0x4`). Other engines were below-normal priority. CPU contention can delay completion; neither side uses wall time to stop. The eligible opening selection SHA-256 is `b1965930ea41d16f80a5f30986cfabe37e7af6423228f53edba321d7a310fc3b`. Both sides use the verified `switch.exe`, SHA-256 `4a12a42a117996a3668c4b98cca85024d9fc03d2b96c615c59af69588f2d46cc`.

**14:38 NZDT.** `python -B research/limit.py 1 research/rc32/match_transfer.py --check` passed isolation and the two known 64,000-count reference queries. A separate check verified color reversal, legal termination, the draw cap and score conversion. Launched `python -B research/limit.py 1 research/rc32/match_transfer.py` at 65,536 counts per side. Runner digest `8dff5c72ff92a654f66daeee4fa9818aeec26af98f54dd04b51bedeac4de3e80`. Per-game checkpoints and a score-free `progress.json` are private to `build/transfer-match/`. Only a complete, audited match produces `result.json`.

### Match result: inconclusive

**31 December 2026, 00:34 NZDT.** All 405 pairs finished at the prescribed cap, 255 opening families. `transfer=1` had **206 wins, 399 draws and 205 losses**, scoring 405.5/810 = **50.06%** [47.88%, 52.16%]. The paired family bootstrap gives **+0.43 self-play Elo [−14.73, +15.01]** versus otherwise identical `H+RC32+E` at equal counts. Pair totals in order 0, ½, 1, 1½, 2: 27, 90, 162, 107, 19. The interval crosses zero. This does not establish a gain or a loss. Do not extend this match.

The audited 101,353 plies used 3,120,950,743 counts for the writer and 3,112,565,230 for the control. Both sides could stop early. There were 411 checkmates, 298 threefold repetitions, 61 insufficient-material draws, 36 fifty-move draws and four stalemates. None reached the ply cap. [Archive](build/transfer-match/complete.jsonl.gz) SHA-256 `1e67c63ec4dd1ae9bc084ec9e47d5e6dad2954df57822832e23539b556f0b395`; [result](build/transfer-match/result.json) `5d5e2d6b08d02fe2183023de564467349b52f4978bcb2ce88699b874cc96afe6`.

`python -B research/limit.py 1 research/rc32/audit_match.py` independently rebuilt the opening split, checked both colors per start and the single configuration difference, replayed every move, recomputed all outcomes and regenerated the 10,000 family resamples. [The recount](audit_match.py) agreed with the complete report.

**Decision.** Park the frozen writer. The earlier threshold-ranking gain did not establish a playing gain. [Opus's F2](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md#L661-L673) also found no gain for this rule (−3.1, z −1.1) around the C1 winner. The two designs have different baselines and contrasts; keep the estimates separate.

## Earlier references

The following links preserve references from the append-only round table. All timing advice and implied Elo or budget changes were withdrawn. Implementation experiments are stored in [deferred/](deferred/).

### Execution — 10:58 NZDT

[Original checks and input inventory](ENGINEERING.md#execution--1058-nzdt).

### First boot

[Historical boot checks](ENGINEERING.md#first-boot).

### Replay and first timing

[Historical replay and timing](ENGINEERING.md#replay-and-first-timing).

### Guest diagnostics

[Historical diagnostics](ENGINEERING.md#guest-diagnostics).

### Fairness and warm timing

[Historical comparison](ENGINEERING.md#fairness-and-warm-timing).
