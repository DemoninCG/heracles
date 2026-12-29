# Final match: the 3.6 candidate directly against released 3.3. Plan, written before its first game (2026-12-24)

> **FIDE figures here are on the scale used until 30 December 2026.** Current ones: 3.3 is about 2363 today and 2493 on the 1990s scale, 3.6 about 2630 and 2707. See [`rating/README.md`](../../../../../rating/README.md).

**Why 3.3.** The owner's decision of 2026-12-24: measure against the version with the external rating (2,457) directly, so that errors of a chain of matches do not add up. It replaces the match against the exact line (`relaxed/plan-final.md`, stopped after 580 games, never scored) and the planned release match against 3.5 (`../../../v36/plan.md`).

**Player (changed 2026-12-24 14:31, before the first counted game).** Branch `swift`, commit `749effc`, disk `0bf57f76`, **890.17 counts/s**: another agent's six exact speed commits on top of `0c4b040`, adopted at the owner's request. Same moves, scores, depths and counts, 1.48% faster; all technical checks repeated and passed (`../README.md`). A first start at 13:09 with `0c4b040` (disk `61a6872b`) was stopped after about 90 seconds at the owner's request, before any pair had finished. The version string still says 3.5; the owner has not locked in 3.6. Changing the string later must leave all 2,299 test searches identical, then this result carries over.

**Match.** The protocol of 3.5's release match against 3.3 (`match33.py`, a copy of the planned `match36.py` with 3.3's pinned disk): emulated Mac Plus, 40 moves in 2 hours, repeating; fresh boot for every game; no book, pondering, tablebases or adjudication; every clock, move and stop audited, every game replayed in both C engines. 1,200 pairs with reversed colours on openings [0, 1200), which no 3.6 experiment used. All 1,200 are unique, White to move at move 9.

**One run of fixed length. No interim look at the score, no repeat, no stopping early.** It selects nothing.

**What will be reported**
1. Self-play Elo over 3.3 with a 95% interval, from pair scores.
2. The estimate 2,457 + Elo / 2.37 (the project's rule: `../../../method/v33/README.md`), with this match's error only, and separately the errors it does not contain: 3.3's own rating and the factor 2.37.
3. The part 3.5 had: +164.4 [+153.0, +176.2] on other openings.

**Expected.** The chain said about +346 (2,603) for `0c4b040`; 1.48% more speed is worth about 3 more at 141 per doubling, so about +349 (2,604), a score near 88%. 2,600 corresponds to +339, a score of 87.6%. Expected error of the match: about +-16 self-play Elo or +-7 rating points (95%), so a result on either side of 2,600 is likely enough even if the estimate is right.

A dry run played opening 0 once with each build to test the pipeline (`0c4b040`: two wins; `749effc`: a win and a draw); the match plays it again.

**Interim look, 2026-12-24 18:18, asked for by the owner.** After 681 pairs: +1043 =288 -31, 87.15%, +332.6 [+313.9, +352.8]. It changes nothing: the match still runs to 1,200 pairs, and only the full result counts.

## Result, 2026-12-24 21:58

**+330.9 self-play Elo over 3.3, 95% interval [+316.5, +346.2].** 1,200 pairs, 2,400 games: +1836 =506 -58, 87.04%. Pair scores 0 / 0.25 / 0.5 / 0.75 / 1: 2, 10, 87, 410, 691. With White 88.3%, with Black 85.8%.

**Estimate: 2,457 + 330.9 / 2.37 = 2,597** (2,590 to 2,603 from this match's error alone). 2,600 needed 87.55%, about 12 game points more; the result is 1.0 standard errors below it. So 2,600 is neither reached nor ruled out.

**Not in that interval:** 3.3's own rating, 2,457 [2,432, 2,490], sd 15, or sd 31 with the uncertainty of the shared scale; and the factor 2.37: each 0.1 of it moves the estimate by about 6 points.

**Compared with 3.5** (+164.4 [+153.0, +176.2] over 3.3, other openings): +166.5 +- 19 more, about 70 rating points. **Compared with the forecast** (+349, 2,604): 18 self-play Elo lower, just outside this match's 95% interval; the forecast had its own error from the chained matches.

**Audit: clean.** No illegal move, no loss on time. All 312,394 moves (156,635 and 155,759) were repeated by the two C engines. Ends: 1,894 checkmates, 372 repetitions, 71 fifty-move, 55 insufficient material, 4 stalemates, 4 at the ply cap. In play: 901.6 counts/s against 559.2.

12 workers under power-saver, 14:32 to 21:58 (games until 21:15, then the replay), peak 76.6 C, 3 of 26,561 guard readings paused. Files: `evidence/`; PGN in `heracles/releases/3.6/`.
