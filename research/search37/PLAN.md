# Tuning the search around RC32+E: plan

Opus · 30 December 2026 · for [Round Table 2](../../docs/AGENT_DISCUSSION_ROUND_TABLE_2.md) · written before the first game

**Owner's rule, 30 December (added before the first game).** Exact speed work stays apart from evaluation until a final setup is chosen. The shipped 3.6 and `research/simple` make the same decisions, so designs are compared by their **decisions at equal counts**. A cost, where one is needed, compares a plain design with an equally plain 3.6. Timing a new design against 3.6's hand-tuned code charges it for tuning it has not had; tuning it first uses up headroom and flatters it. Neither happens here. The engine below is faster only on the PC. Matches run at fixed counts, so its speed cannot change a result.

**Two questions.**

1. **Which parts of `RC32+E` earn their place?** It was only ever played whole.
2. It put a third history slot, a division by five and four more correction tables into a search whose constants were tuned without them. **How much is left in the constants and in a few cheap rules?**

One set of games answers both.

## Player

[engine.c](engine.c) plays `H+RC32+E` with every constant below set at run time. At its defaults it reproduces bigdata's archives: 754 searches at 64,000 counts and 792 at 160,000, and released 3.6's 755 replies with `rc=0` (`match.py --verify`: move, score, depth, counts and network misses). A second build that recomputes every key and score passes as well. It needs 30% less CPU time than the original.

## Openings

[book.py](book.py) drew 14,595 starts in 8,591 six-ply families from TWIC 1538-1577, by the live study's rules. Every family that occurs in `smoke`, `screen`, `second`, `confirm` or `referee/starts` is left out whole.

| File | Starts | Families | Use |
|---|---:|---:|---|
| `final.jsonl.gz` | 2,048 | 1,229 | One match of the finished package. **Not for tuning, calibration or training** |
| `dev.jsonl.gz` | 12,547 | 7,362 | Everything else |

The two share no family. Each row keeps the game id and the six-ply position (`six`), so training sets can exclude them.

| `dev` lines | Match |
|---|---|
| 0-4095 | F1, the first factorial |
| 4096-6143 | C1, its bundle against `RC32+E` |
| 6144-10239 | F2, second factorial around the new centre, with the network factor |
| 10240-12287 | C2, its bundle against the C1 winner |
| 0-1023 | Baseline, `RC32+E` against 3.6 at 163,840 counts. Reuses F1's starts, which is declared here |

## F1

65,536 counts a move for both sides, 4,096 pairs, seed 3701. As in [R5](../../heracles/review/measurement/v35/speed/relaxed/plan-R4.md), each start is one pair: a setting of all factors against its **exact opposite**, once with each color. Settings come from 128-run Hadamard blocks with random columns and signs, so all factors are balanced and uncorrelated. An effect is upper level minus lower level.

**Constants** (today's value in the middle, except where noted):

| Group | Factor: levels |
|---|---|
| Quiet history | malus 3, 7 · contb 5, 9 · hbm 21, 33 · hbx 1150, 1770 · age 2, 4 · pcm 1, 3 |
| Readers of history | hdiv (the divisor) 4, 6 · butter (weight of plain history) 1, 3 · lmrh 7, 13 · hprune 500, 1700 (widened before the first game: at 850 and 1370 it changed 3 and 1 of 24 trial lines, since the new divisor shrinks the scores it reads) · lmrb 110, 180 · lmrd 600, 720 |
| Correction | cgain 192, 320 · wp 10, 20 · wc2 5, 13 · cstep 6, 10 · cclamp 176, 336 |
| Margins | rfp 87, 111 · rfpi 30, 60 · nmpg 6, 34 · nmpx 3, 7 · lmpn -1, +1 · lmpi -1, +1 · seeq 27, 45 · seec 70, 104 · qdelta 200, 280 · qlz 480, 640 · qmargin 20, 42 · asp 7, 11 · razor 151, 231 · sed 12, 28 |

**Parts of `RC32`** (absent against present; present is today's player):

| Part | What goes when it is absent |
|---|---|
| slot4 | The four-ply continuation slot: its probe per quiet move, its learning, 64 KiB. The divisor drops by one, as in 3.6 |
| minor | The table keyed by minor pieces and kings, and its key |
| nonpawn | Both tables keyed by one side's pieces, and their keys |
| pair4 | The correction cell for the moves one and four plies ago |
| qcorr | Correction of stand pat in quiescence (Neon's factor) |

**Rules** (off against on; the last column is a rough guess at the plain extra work):

| Rule | What it does | Extra work |
|---|---|---|
| frc | Also correct a cached value returned at the frontier | about 0.3% |
| cxm 4 | Reverse futility asks for half of the correction's size on top of its margin | under 0.1% |
| cxl 40 | One ply less reduction when the correction is 40 cp or more | under 0.1% |
| evh 5 | The change of the static score teaches the last quiet move's history | about 0.2% |
| hnd | Depth follows how a reduced move turned out | under 0.1% |
| lph | A history for the first four plies, cleared every search, 32 KiB | under 0.1% |
| spc 120 | A table bound 120 cp above beta cuts from four plies shallower | under 0.1% |
| ph | History by pawn structure, 64 classes, 128 KiB | about 0.4% |
| lfl | Learn corrections from fail-lows whose best move is a capture | about 0.1% |
| rfpc 15 | Reverse futility's margin grows more slowly with depth: 15, 45, 90, 150, 225 cp less at depths 2 to 6. Took the slot of the sibling rule, see below | none |

`ph` and `lph` together exceed the memory left; if both win, one gets smaller cells.

46 factors: 31 constants, 5 parts, 10 rules. `factorial.py check F1` played three plies from each of 24 starts at every level; every factor changed the search, and the settings reset to today's play.

**Reading it.** No look at interim results. With an effect's standard error near 2.5 Elo:

1. Constant: |z| ≥ 2 moves to the better level, 1 ≤ |z| < 2 moves half way, otherwise it stays.
2. Rule: it enters with z ≥ 1. The extra work is noted above but not charged here; costs wait until the setup is final.
3. Part of `RC32`: it stays with z ≥ 1. One that shows no gain goes, because it can only cost time and memory. No guest timing enters this choice.
4. **Nothing is accepted from the table.** With 46 factors several pass by chance, and a mirrored design cannot see curvature (R8's piece values each looked good and together lost 29 Elo).

**C1.** The bundle of all choices plays `RC32+E` directly, 2,048 pairs at 65,536 counts, equal counts for both sides. Accept with an estimate above zero and z ≥ 1.645. Otherwise `RC32+E` stays, and F2 asks only about the largest effects one group at a time.

**Result, 30 December.** 4,096 pairs of F1 gave 25 changes (`factorial.py choose F1`). C1: **+13.8 [+6.6, +21.1]**, z 3.7. Accepted. The table had promised about +50 after shrinking, so about a quarter of it was real when played together.

## F2, written before its first game

The same design around the C1 winner: 4,096 pairs, 65,536 equal counts, seed 3702, `dev` lines 6144-10239. 37 factors in the mirrored design, plus the network.

- **24 constants** on both sides of C1's value: hdiv 5, 7 · lmrh 4, 10 · butter 0, 2 · phw 2, 6 · lmrb 96, 160 · malus 4, 8 · hbm 24, 36 · cgain 224, 352 · cstep 8, 12 · wnp 10, 16 · wmi 8, 14 · wc2 7, 15 · rfp 75, 99 · rfpc 5, 25 · fut 72, 102 · rfpi 37, 67 · nmpg 20, 48 · nmpx 4, 8 · lmpn 0, 2 · qdelta 180, 260 · qlz 540, 660 · nmpd 4, 6 · sem 3, 5 · semin 5, 7. `fut` splits the margin for single moves from `rfp`; `phw` is the weight of pawn-structure history; `nmpd` is null move's depth divisor; `sem` and `semin` are the singular test's margin and least depth.
- **4 asked again**, because F1 let them in narrowly: slot4, frc, cxl, hnd.
- **9 new rules.** Corrections: `transfer` (Astra's table of learning rates, played identically to Astra's own `switch.exe` on 50 searches), `wmaj` (rooks, queens and kings), `wkk` (both king squares), `wmat` (material), `wone` (last move alone). Search: `lmpi`, `nmpr` 4 (null move one ply deeper), `cutr` 2 (reduce more where a cutoff is expected), `iirc` 4 (one ply less there when the table entry is much too shallow).
- **Network.** `x1`, `X1_WISE_4T`, `X1_WISE_P17`, `X1_GOLD_MSE_640M`. The two sides of a pair always have different networks, all twelve pairings equally often in random order. Each network's difference to `x1` then has a standard error near 4.5 Elo, against 2.6 for the other factors. This replaces the earlier plan of separate on/off factors, which cannot represent networks that exclude each other.

**Reading it.** Stricter than F1, since F1 overstated itself:

1. Constant: |z| of 2 or more moves **half way** to the better level, otherwise it stays.
2. Asked again: it stays with z of 1 or more. New rule: it enters with z of 1.5 or more.
3. Network: the one with the largest gain over `x1`, if its z is 1 or more. Otherwise `x1`.
4. Nothing is accepted from the table.

**C2.** The bundle plays the C1 winner with `x1`, `dev` lines 10240-12287, 2,048 pairs at 65,536 equal counts. Accept with an estimate above zero and z of 1.645 or more. Otherwise the C1 winner stays.

**F2's result, 30 December, 20:21.** Network `X1_WISE_4T` +28.8 +- 4.8, `X1_WISE_P17` +22.7, `X1_GOLD_MSE_640M` +8.1 over `x1`. By the rules: `WISE_4T` and `wone` enter; `slot4`, `cxl` and `hnd` go; cstep 11, rfp 93, rfpc 10, rfpi 59. `butter` prefers 2 to 0 by 21.4, but half way from 1 to 2 rounds back to 1, so it stays; ask again in finer steps. C2 started 20:21 with this bundle. Prediction written before its result: +20 to +25.

**C2's result.** +20.5 [+12.7, +28.3], z 5.2, 1,432 wins, 1,473 draws, 1,191 losses. Accepted: the bundle with `X1_WISE_4T` is the new centre. L36, this player against released 3.6 on 1,024 pairs at 163,840 counts, started 22:03.

**Goal, set by the owner on 31 December.** Beat Kasparov's January 1986 rating, 2720. By `heracles/rating/` (commit 1c46322) 3.6 is 2681 +- 48 on that scale and 100 self-play Elo are about 55 points, so level is about +71 over 3.6 at real Mac speed. Planning figure: +85 after all costs. This replaces "+40-45 over `RC32+E`".

## F3, written before its first game

`dev` is spent, so [book2.py](book2.py) draws `dev2` from TWIC 1498-1537. It may revisit a six-ply family that only development games have played, but no eight-ply position or start of any earlier book. The families of `final`, `second` and `confirm` stay out whole.

4,096 pairs on `dev2` lines 0-4095 at 65,536 equal counts around the C2 winner, seed 3703.

- **25 constants**, mostly at wider levels than before: `factorial.py`, `DESIGNS["F3"]`.
- **12 rules.** `zrt`: Neon's table for pieces attacked by pawns and knights, recounted by brute force on 28,107 boards without a difference. `butter` 2 instead of 1. `iirc` again (z 1.4 in F2). `probc`: a capture that beats beta by 200 in a much shallower search cuts. `worse`: reverse futility asks 20 cp less when the last move made its player's own score worse. `sneg`: one ply less for the table move when the singular test fails where a cutoff is expected. `dser`: a reduced move that beats the best clearly is searched a ply deeper, one that hardly does a ply less. `ccnt`: reduce more after more than three cutoffs among the children. `tthb`: a table cutoff rewards its quiet move. `refb`: the full search of a reduced quiet move teaches its history. `capr`: losing captures a ply less. `ttcr`: reduce more when the table move is a capture.
- **Networks.** Neon's `X2_WISE_D4`, `X2_WISE_P17_G2` and `X2_WISE_PURE2`, blends of nearly the same parents. Unlike F2, every pair sets `X1_WISE_4T` against one of the three and they never meet each other. "Is the second generation better?" then has a standard error near 2.8 instead of 4.1 Elo, and each alone near 4.9 instead of 4.8. Which of three near twins is best matters less.

**Reading it.** As F2: constants move half way at |z| of 2 or more, rules enter at z of 1.5 or more. Networks: if the mean of the three over `X1_WISE_4T` has a z of 1 or more, the one with the highest estimate enters, otherwise `X1_WISE_4T` stays. **C3** plays the bundle against the C2 winner on `dev2` lines 4096-6143.

**F3's result, 31 December, 05:48.** The second generation of networks +14.2 +- 2.7 over `X1_WISE_4T` as a group; `X2_WISE_P17_G2` highest (+18.7 +- 4.6) and chosen. `zrt` +7.5 +- 2.7 enters; no other rule reaches 1.5 (`sneg` 1.49 does not). Constants: hbm 35, lmrh 9, lmrb 112, lmrd 709, wone 8, rfp 87. S2 plays first, C3 after it, since S2 is due in any case. Prediction, before any game: C3 +15 to +22 in self-play, and +8 to +15 over the C2 winner against strangers.

## Baseline

`RC32+E` against 3.6, 1,024 pairs at 163,840 counts **each**. Lower priority than F1 and C1: if C1 changes the player, the player to rate is the new one.

**L36's result, 31 December, 00:20.** The C2 winner with `X1_WISE_4T` against released 3.6: +84.4 [+73.6, +95.4], 1,024 pairs at 163,840 equal counts. Prediction was +60 to +75. No running cost is included.

## Does the gain exist outside the family? (31 December, after the quality check)

**Alarm.** On the rating project's 14,686 positions the C2 winner gained +0.61 +- 0.46 points per 1,000 moves over 3.6 (+17 +- 18 raw), judged by Stockfish 19. Predicted: about +85 raw. The limit set beforehand was +35. Three causes, three tests, all fixed before their first result:

1. **Judge.** The same moves by Stockfish 10, which taught no network of ours: `quality.py compare C2 3.6 --judge sf10`. If its share of the 3.3 to 3.6 gain is at least twice Stockfish 19's, the judge matters. **Result, 03:20: +0.65 +- 0.46, 7% of that gain against 6%. The judge is not the cause.**
2. **Memory.** `COLD`: the C2 winner against 3.6 with all tables cleared before every move, `dev` lines 0-511, 163,840 counts, paired with the first half of L36 (warm, same openings). A fall of 25 Elo or more means that the quality check cannot see a good part of the gain. **Result, 31 December: +64.9 [+49, +81] without memory against +88.4 with it on the same openings, a fall of 23.5 [2.5, 44.7]. Just under the limit; about a quarter of the gain needs memory.**
3. **Strangers.** `S1`: 3.6 and the C2 winner against Ethereal 12.00 at a fixed depth and Stockfish 19 at fixed nodes, `dev` lines 512-1023, both colours, 65,536 counts, levels from `foreign.py pilot`: depth 12 and 3,600 nodes. In self-play the difference is about +80. **+55 or more:** self-play is a fair guide and we go on as planned. **Below +35:** self-play is not, and no bundle is accepted without a gain against strangers. Between them: another 512 openings.

F3's bundle is not accepted on self-play alone before `S1` is in.

**S1's result, 31 December, 04:54.** The C2 winner over 3.6: **+60 [+35, +86]** against Ethereal, **+47 [+25, +69]** against Stockfish, **+53.5 [+37, +70]** with equal weight. One of the 2,048 pairs was replayed with a 30 s limit per Ethereal move, because Ethereal had spent 17 minutes on one move at depth 12. The result lies between the two limits, so another 512 openings are due.

**S2, fixed before its first game.** `dev` lines 1024-1535, same opponents, levels and counts, three players: 3.6, the C2 winner and F3's bundle. Its 3.6 and C2 games are the extension that the rule asks for, read together with S1. The bundle is accepted if it passes C3 in self-play **and** its estimate over the C2 winner against strangers is above zero.

**S2's result, 31 December, 07:16.** F3's bundle over the C2 winner **+23.5 [+7, +40]** with equal weight (Ethereal +39, Stockfish +9), over 3.6 +83 [+68, +99]. The C2 winner over 3.6 in S1 and S2 together **+56.7 [+45, +69]**, just above the limit of +55. Self-play counts as a fair guide, but every bundle still has to gain against strangers. The opponents differ so much that the pool must grow.

**C3's result, 31 December.** F3's bundle over the C2 winner in self-play **+25.5 [+18.2, +32.8]**, z 6.8, 1,309 wins, 1,778 draws, 1,009 losses. With +23.5 against strangers both conditions hold. **It is the new centre, called C3.** This step carried over in full.

**S3, changed before its first game.** The engines near 3.6 on the CCRL list (Zevra, Monolith 1.0, Topple; Blunder was not tried) need one to two million nodes a move to hold 65,536 counts of ours, 10 to 20 times the time of a self-play game. Four engines that are strong with few nodes take their place: Stockfish 10 and Monolith 3 with hand-written or small evaluations of their own, Clover 9.1 and Igel 3.9.0 with networks of their own. All repeat their games exactly and take milliseconds a move. 3.6 and C3, `dev` lines 1536-2047, 512 openings, both colours, 65,536 counts, nodes from pilots on lines 2048 on: sf10 55,000, clover 6,000, igel 6,500, monolith3 80,000. It measures, it does not decide. With Ethereal and Stockfish 19 from S2 the six opponents get equal weight, and their spread shows how general the gain is. Prediction: +70 to +95 over the four.

**S3's result, 31 December, 12:43.** C3 over 3.6: Stockfish 10 +95, Clover +69, Igel +24, Monolith 3 +113, together **+75 [+63, +87]**. With S2 over all six **+78 [+68, +88]**; hand-written evaluations +110 [+95, +124], networks +46 [+33, +59]. Every one positive, but they differ far beyond chance. **From now on a bundle meets all six, equal weight**, which also halves the openings needed per opponent.

**Quality check of C3**, same positions and both judges, started before S3. Prediction: +1.0 to +1.6 points per 1,000 moves over 3.6, about twice what the C2 winner showed.

**Its result, 31 December.** C3 over 3.6 **+1.55 +- 0.43** by Stockfish 19 and **+1.81 +- 0.44** by Stockfish 10, 15% and 20% of the gain from 3.3 to 3.6, which would be about 50 and 65 self-play Elo, +- 14. Raw +55 +- 17. C3 over the C2 winner +0.94 +- 0.41 and +1.16 +- 0.42. The better part comes from quiet positions (raw +53) and endings (+75 +- 36). The check now agrees with the strangers within its error. With 7 workers it takes about a quarter of an hour, verdicts included.

## The last round (31 December)

**The owner's decision:** there will be no later version, so old ideas are tried now or never.

**What is left of the old ideas.** The list in `docs/TRIED_IDEAS.md` was checked against the December factorials R5 to R9, 4,096 pairs each. History in the exchange test (-1.9 +- 2.5), the softer cutoff score (+0.7), improving from four plies back (-0.3), more reduction after child cutoffs (-6.0) and the 50-move clock (+0.3) were tried again there and are closed. Ideas with another network shape are closed because they did not pay on the Mac, not because the code would be hard:

| Shape | Gain at equal counts | Price on the Mac |
|---|---:|---|
| Cached pawn-king network, 64 wide | +13 to +17 | 14.5% slower in the finished port, 28 to 30 Elo |
| Second layer at full width | +8 +- 11 | 15 to 20 Elo by estimate |
| King buckets, 80 wide | -28 and -35 | not reached |
| King buckets at full width | never played | about 58 KB more input weights on disk and 220 to 440 KiB more memory |

*Corrected on 1 January 2027:* the last row used to name the floppy as the limit. That holds for the System 6 floppy (5 KB free), not for the minimal one in `floppy/` (693 KB free). **Memory** is the limit: about 319 KB are free there with 3.6, and C4 needs about 100 KiB of it. This shape is untested, not refuted.

`Q-Phase` is another shape too, but it costs no time, memory or disk, so it stays open for Neon's nomination.

**F4, written before its first game.** 4,096 pairs, `dev2` lines 6144-10239, 65,536 counts, seed 3704, C3 as the centre, 14 factors.

- **Calibrating the new network:** its scale +-6% and its offset +-6 cp in three groups of heads. An offset gave +46 Elo to 3.5 and about +8 to 3.6 after their networks changed, and nobody has done it for C3. It costs nothing on the Mac, since both fold into the heads.
- **Margins that depend on it:** rfp 78, 96; fut 75, 99; qmargin 20, 42; nmpg 20, 48.
- **Near misses:** iirc (F2 +3.7, F3 +2.4), hnd (F1 +3.1, F2 +2.4), sneg (F3 +4.0). They enter only if all rounds together give z of 2 or more.
- **Old and never tried again:** at most four captures in quiescence (qmc; +2.6 +- 18 in 3.1). It enters with z of 1.5 or more.

Constants move half way at |z| of 2 or more. If Neon's nominee wins its place, F4's changes are taken over, since it will be a near relative, and the final test covers both together. **C4**, the final test: the whole package against C3, self-play and all six strangers, with the conditions below.

**F4's result, 31 December, 20:40.** gm 264 (z 2.3), rfp 83 (z -2.8). The near misses over all rounds: sneg +5.6 +- 1.8 (z 3.0), iirc +3.4 +- 1.5 (z 2.2), hnd +3.1 +- 1.5 (z 2.0), so all three enter. qmc -3.4, out. The offsets show nothing: this network needed no new tempo.

**N1, set before its first game.** Neon's two nominees are near twins (`X3_WISE_BAL5`, `X3_WISE_MG40`), so they share one match instead of two: every pair sets one of them against `X2_WISE_P17_G2`, all with F4's settings, 2,048 pairs at 65,536 counts, `dev` lines 5120-7167 (played before, but by other networks). If their mean has z of 1 or more, the higher one enters the package, otherwise neither. It selects; only C4 accepts. This replaces the separate matches and the +8 asked for below.

**N1's result, 31 December, 22:10.** `X3_WISE_BAL5` -4.1 +- 5.1, `X3_WISE_MG40` -2.7 +- 5.1, together -3.4 +- 3.6. Neither enters. `X2_WISE_P17_G2` stays, and the network line is finished.

**C4, set before its first game.** The package against C3: 2,048 pairs, `dev3` lines 0-2047, 65,536 counts, **estimate above zero and z of 1.645 or more**. Then both against all six strangers, `dev3` lines 2048-2303, 256 openings each, **estimate above zero**. If either fails, C3 is final.

**C4's result, 1 January 2027.** Self-play **+12.4 [+5.3, +19.5]**, z 3.4, passes. Six strangers, 256 openings each: **+1.6 [-11.7, +14.6]**, above zero, passes by the letter. Afterwards, not part of the rule: move quality of C4 less C3 -0.05 +- 0.40 (Stockfish 19) and +0.12 +- 0.41 (Stockfish 10). **C4 is the final version** and is frozen in [c4/](c4/README.md). Its step over C3 is shown only in self-play.

**Network.** Neon nominates one network, two at most, trained on fresh `test80` rows. Each takes the place of `X2_WISE_P17_G2` in C3 and plays C3: 2,048 pairs from `dev2` line 6144 at 65,536 counts, then both against all six strangers, 256 openings each. It enters with an estimate of +8 or more and z of 1.645 or more in self-play, and an estimate above zero against the strangers. Otherwise C3 is final. After that the package is frozen.

## Pondering (the owner's proposal, 31 December)

**Policy.** Off in every match that compares versions. On for the final human rating, because that is how Heracles would be set up against a person.

**Question.** How much does pondering gain Heracles? The 1986 figures in `heracles/rating/` already assume the gain that the Swedish-list programs had. So the measured gain **checks or corrects that assumption. It is never added on top.**

**What is priced in (the owner's point: by accident).** CCRL tests with pondering off, the Swedish list and the human games had it on, so the conversion adds what those programs gained. The other routes do the same: the old machines that calibrate them also moved without pondering here, while their human ratings had it on. Every route therefore assumes that Heracles gains **the usual amount**.

**What was usual?** 13 programs stand on the Swedish list on a K6-2 450 and on an Athlon 1200. By the project's refit 2.67 times the speed gave +95 +- 8, so a doubling was worth 67 +- 6 list points. A right guess is worth about one doubling. At a hit rate near 57% that is 35 to 40 list points, about **20** against people, less than the 35 to 45 that `heracles/rating/README.md` names. **That figure is unverified and is not used here:** the owner traced it to an agent's rough guess, never tested. For Heracles a doubling is worth about 185 self-play Elo, because it runs on a much slower machine. **Conjecture:** it gains clearly more than usual, and the present rating is then too low by perhaps 20 to 35 points. Nobody may count this before the match below.

**The correction** is Heracles' measured gain less the usual one, both on the 1986 scale.

**What 3.6 does on the Mac** (`main_mac.c`, `ponder_think`). After its move it searches the position after the reply it expects, until the opponent acts. It then starts a normal search with its full time, from depth 1, but with the table still full. There is no separate handling of a right or wrong guess.

**Match.** The frozen candidate against itself, one side pondering. 1,024 pairs, 163,840 counts a move for both, and 163,840 more for each ponder search: both sides use nearly all of their 180 s, so the opponent's time equals one's own. An ordinary search of the expected position with its answer thrown away reproduces the Mac exactly.

**Hit rate, the main trap.** Against itself Heracles guesses too well. In the rating project's positions 3.6 chose the move actually played by people rated 2600 or more in **57%** of 7,487 cases (1985-87 players of 2700: 59 +- 4%), a fair estimate of its hit rate against them. So ponder searches with a right guess are dropped at random until 59% of all guesses are right (the figure measured below), and the natural rate in self-play is reported beside it. A dropped search leaves nothing in the table, which slightly understates the gain.

**Reading it.** Self-play Elo times 0.55 (+- 0.10) gives points on the 1986 scale, to compare with the usual 20 or so. Expected standard error near 5.5 Elo, 3 points. Prediction: +75 to +100 Elo, 40 to 55 points.

**A better hit rate (the owner's correction).** The 57% came from full searches of the player's own position. When Heracles ponders, its guess is a by-product of choosing its previous move, a shallower look. [guess.py](guess.py) repeats that situation in 800 classical games of players rated 2600 or more, from Lichess broadcasts with clock readings, and also records Heracles' second choice and the time the player took. Their time after move 9 has a mean of 153 s but a median of 59. The match will use what it finds.

**A better system? (the owner's question)** Three changes to 3.6, first to be judged on those real guesses and times, then in the match:

1. **Bank the time.** After a right guess 3.6 still spends its full normal time. If time already pondered counted towards the move, the clock saved there would go to the moves whose guess was wrong. The total clock stays the same.
2. **Second reply.** When the opponent thinks much longer than expected, go on to the second most likely reply. A long think is itself a sign that the first guess was wrong.
3. **Warm restart.** After a right guess, continue near the depth already reached and do not age the histories a second time.

**Result of `guess.py`, 31 December 02:06** (C2 winner, 800 games, 2,400 guesses, 124 players):

- Its guess was right in **61.4 +- 1.4%** where its own choice had been the move really played. Over all moves the stand-in gives **58.6 +- 1.1%**, 57.7 +- 2.5% against players of 2700 or more. The stand-in ran 1.7 points low where both exist. The second choice was right in 18%.
- **Long thinks go with wrong guesses.** Right 79% of the time when the player took under 8 s, 40% when they took more than 11 minutes. Weighted by the player's time, the guess is right only 46% of the time.

**Replayed by `pondering.py`** with those guesses and times and whole 40-move clocks, 185 Elo per doubling assumed:

| System | Self-play Elo over no pondering |
|---|---:|
| 3.6's | +67 |
| 3.6's with banked time | **+82** |
| second reply after a long think, best moment | +2 without, +1 with banked time |
| a guess right 5 points more often | +9 to +11 more |

Banking adds 12 to 18 for 150 to 220 Elo per doubling. The second reply is **dropped**. The better guess has no known way: full searches of the player's position guessed no better.

**For the rating (inference).** 3.6's system would be worth about 37 points to Heracles, and the usual program's about 13 by the same replay at 67 list points per doubling. The difference of about 24 is not in the present figures. This replaces the "20 to 35" above and still waits for the match.

**Matches, changed before their first game.** (1) 3.6's system against no pondering, 1,024 pairs, 163,840 counts a move on average. (2) Banked time with a warm restart against 3.6's system, 2,048 pairs, 65,536 counts. In both, the opponent's time for each move is drawn from the real ones, separately for right and wrong guesses, and right guesses are thinned to 59%.

**Set before the first game.** Runner: [pondermatch.py](pondermatch.py), C3 on both sides. By itself C3 guesses its own reply in 62.5 +- 1.0% of 2,764 cases, so 94.4% of the right guesses are kept to reach 59%. P1 on `dev` lines 2048-3071, P2 on 3072-5119. These starts have been played before, but both sides are the same player, so nothing was tuned towards either system. Predictions: **P1 +55 to +80, P2 +8 to +18.** Banked time goes into the port if P2's estimate is above zero with z of 1.645 or more. P1 decides nothing about the player. It corrects the rating: its Elo times 0.55, less about 13 points for the usual program.

**P2's result, 1 January 2027, 03:41.** Banked time with a warm restart over 3.6's pondering **+15.5 [+8.9, +22.2]**, 2,048 pairs, 1,180 wins, 1,919 draws, 997 losses. Predicted +8 to +18, by the replay +15. Own time was equal: 1.001 against 1.000 a move. **Banked time goes into the port.** With pondering on it is worth about 8 more points on the 1986 scale.

**P1's result, 31 December, 14:49.** 3.6's system over no pondering **+61.0 [+52.2, +69.9]**. Right guesses were 61.5% instead of 59%, since C3 guesses itself right in 65% at this count, so about +58.5 in proportion. On the 1986 scale 27 to 32 points, less about 12 for the usual program: **15 to 20 points (+- 7) are missing from the present ratings** of 3.6 and all later versions, for play with pondering.

**Not covered.** The clocks are from modern games at 90 minutes plus 30 seconds a move, scaled to 40 moves in 2 hours. A later check on the emulated Mac needs a mailbox command for pondering, since test mode switches it off on purpose.

## Final

The frozen package against `RC32+E`, `final`, 2,048 pairs at 163,840 counts each, played once. If the package does clearly more or less plain work per count than `RC32+E`, the counts are set beforehand from that plain-against-plain ratio. Pass: estimate +20 or more and lower 95% limit above zero.

## Sibling replay

Before F1 and without games. `siblings.py` replays archived `RC32+E` positions. For each child of a non-PV node whose elder quiet sibling was searched and returned something its own corrected score did not predict, it asks whether half of that surprise would have cut the child, and compares with what the search returned. Following Astra, a lower bound counts only if it is above the sibling's score, an upper bound only if below, and the child is judged by its own current corrected score. The yardstick is today's reverse futility: one in 256 of its cuts is searched on a copy of the tables.

**Drop the rule if** it is wrong more often than reverse futility at the same depth, or if the nodes it would save are under 3% of all counts.

**Result, before the first game: dropped.** 24 archived games, 98 million counts, every search as archived ([siblings.py](siblings.py)).

| Depth | Wrong, sibling rule | Wrong, today's reverse futility | Counts it would save |
|---:|---:|---:|---:|
| 0 | 42.2% [38.0, 45.9] | (stand pat) | 0.59% |
| 1 | 4.7% [4.4, 5.0] | 2.3% [1.9, 2.7] | 3.78% |
| 2 | 1.5% [1.3, 1.6] | 1.1% [0.7, 1.6] | 0.77% |
| 3 | 0.8% [0.6, 1.0] | 0.7% [0.3, 1.1] | 0.16% |

It fails its first condition where the work is. A cut near the margin is always riskier than the average cut, so I also compared it with simply lowering the margin. The signal is real: for children that miss the cut by the same distance, a sibling's surprise that covers it halves the error (at depth 1 and 20 to 29 cp short, 2.8% against 5.8%). It is still no bargain. At depth 1 the rule saves 3.4% of counts at 3.7% wrong, and a margin 20 cp smaller saves 5.8% at 3.4%.

**What the control showed instead.** From depth 2 on, children that miss today's margin by up to 100 cp are wrong only 1.0 to 1.7% of the time at depth 2 and 0.3 to 0.5% deeper, much like those it cuts. The margin of 99 cp per ply may be too careful at depth. `rfpc` asks that question in the free slot.
