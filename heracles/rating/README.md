# Heracles on a human scale (30 December 2026)

This replaces the older estimate, which added self-play Elo divided by 2.37 to 3.3's 2,457. It covers Heracles on a Mac Plus at 40 moves in 2 hours.

| Version | CCRL 40/15 | FIDE, 1990s | FIDE, today | USCF, 1986-91 | Older figure |
|---|---:|---:|---:|---:|---:|
| 3.3 | **2312 +- 22** | **2493 +- 39** | **2363 +- 57** | about 2590 | 2457 |
| 3.4 (interpolated) | about 2420 | about 2555 | about 2440 | about 2650 | 2497 |
| 3.5 (interpolated) | about 2500 | about 2600 | about 2495 | about 2695 | 2526 |
| 3.6 | **2697 +- 20** | **2707 +- 43** | **2630 +- 60** | about 2800 | 2597 |

Errors are one standard deviation; a 95% range is twice as wide. 3.4 and 3.5 were not measured here: they sit between 3.3 and 3.6 in proportion to their self-play gains (94.8 and 164.4 of 330.9). The FIDE figures describe Heracles **with pondering on** (see Limits). USCF above 2600 extends a curve that ends there.

**Older versions**, from 24 to 48 games each against the vintage machines (route 2 only, +-50 on the 1990s scale, `early_versions.py`):

| Version | FIDE, 1990s | FIDE, today | Older figure |
|---|---:|---:|---:|
| 1.0 | about 2230 | about 2035 | 2165 |
| 2.0 | about 2330 | about 2160 | 2294 |
| 3.0 | about 2360 | about 2195 | 2334 |
| 3.1 | about 2415 | about 2265 | 2402 |
| 3.2 | about 2375 | about 2220 | 2356 |

By this route alone 3.3 is 2468, so the older versions may be about 25 low against the main table. Their step to today's scale extends the measured drift below 3.3.

## Why the old method was replaced

- 2.37 was fitted on a wins-against-losses scale but was used to divide ordinary Elo, where a draw counts as half. In the right units 3.6's gain is about 250 points, not 140.
- It was fitted on 17 different old machines and never tested on two versions of one engine.
- The old machines' human ratings rested on judged conversions (USCF less 80, British less 20). Measured ones raise those machines by 83 points on average.

## The three routes

| Route | 3.3 | 3.6 | Files |
|---|---:|---:|---|
| 1. Timed games against CCRL engines, then the Swedish list, then 705 games against FIDE-rated players | 2511 +- 30 | 2709 +- 33 | `gauntlet/`, `human/` |
| 2. 361 games against 17 old machines on measured USCF and British conversions | 2468 +- 52 | - | `uscf/` |
| 3. Quality of 42,158 moves against players of 1993-2003, less the same measure's error on 13 machines of known rating | 2459 +- 56 | 2735 +- 70 | `moves/`, `uscf/machines_by_moves.py` |

They agree (chi squared 1.9 on 3). `combine.py` weights them, then adds the error they cannot see: one program may do better or worse against people than its results against machines suggest (35 points in the human games). Judged inputs are marked J in the script.

**1. CCRL.** Heracles on the emulated Mac Plus at 40/2 hours, against engines at the list's own time control, their clocks rescaled before every game to the speed actually available. 3.6: 200 games against ten engines, +74 =72 -54. 3.3: 160 games against seven, +48 =44 -68. No opponent's score is far from expected (`gauntlet/summary.py`).

**From CCRL to people.** 29 programs stand on both the CCRL and the Swedish (SSDF) lists. The Swedish ratings were refitted from the 164,420 printed scores, because the published ones were shifted and compressed between editions. Then: FIDE = 2536 + 0.55 x (refit - 2500). A 100-point gap on CCRL is about 51 points against people.

**Today's FIDE.** Present-day players rated 2300 to 2700 make better moves than players with the same rating in 1993-2003. The difference is about 130 points at 3.3's level and 77 at 3.6's, by the mean of two judges (Stockfish 19 and 10). Kaufman's published view is similar: about 100 points in 20 years at 2300, 30 to 50 for grandmasters.

## Checks

- **Self-play carries over.** 3.6 beat 3.3 by 331 in direct games and stands 385 +- 30 higher on CCRL. Against people that is 214 +- 35 points on the 1990s scale, about 65% of the self-play figure. Kaufman's rule of thumb is about 70%.
- **Kaufman's CCRL to FIDE figures** (TalkChess, August 2021): 3/4 of the CCRL difference, 2293 = 2458 in rapid, and "perhaps nearly 100" less for slow games. Put together by us, that gives 2372 for 3.3 and 2661 for 3.6, against our 2363 and 2630 for today. His other remark, that CCRL is about 80 below ratings against people, gives 2392 and 2777. His 2019 figure (add 250) assumes three to eight times the thinking time, so it does not apply here.
- **Games left out of the human line do not matter.** *Selective Search* 91-166 (2000-2013) was read by machine and searched. It holds no new slow games by programs on the Swedish list, only fast ones and two matches whose clock is not given. Adding all 26 of those games, and dropping four one-hour games already in the fit, moves 3.3 by 0.6 points and 3.6 by 1.1 (`human/sensitivity.py`).
- **The old machines' ratings pass a small fresh test.** Twelve games against rated Spanish players in 2002 and 2007, in no fit, brought the machines 7 points; their ratings here predict 7.0. The error is +-108, so this only rules out a gross mistake (`human/spanish_check.py`).

## Limits

- **Pondering.** CCRL tests without it; the Swedish list and the games against people had it on. The FIDE figures therefore assume Heracles gains as much from pondering as those programs did. With it off, expect about 35 to 45 points less. Only 3.6 can ponder, and it is off by default. For the earlier versions the figures are what they would score if they could.
- The step to today's FIDE is the least certain. It rests on move quality alone.
- No Heracles version has played rated people. Route 1's human games end in 2009.
- 3.3 against 3.6 is known better than either level, because most of the error is shared.

## Rating a new version

1. **Direct match** against the last release at 40/2, for the gain. This is the most precise tool for small gains.
2. **Quick check** by move quality (`moves/README.md`): about half an hour, +-20 points. It catches a gain that only shows against its own family.
3. **On release:** 200 timed games against CCRL engines (`gauntlet/gauntlet.py`, about 16 hours with 6 workers), then put the result into `CCRL` in `combine.py`.

As a rule of thumb, 100 self-play points are about 65 on the 1990s scale and 80 today. Measured once, on one large gain.

## Files outside this folder

FIDE lists 1983-99 (OlimpBase), British lists, *Chess Life* scans: `/home/corban/chessmaster/downloads/`. The USCF pairs were read from the scans with Tesseract (`uscf/ocr/`; its scripts still expect the page images in `/tmp/opencode/uscf/pg`). The Chessmaster refit on the same anchors: `/home/corban/chessmaster/docs/Refit_Era_FIDE_29Dec2026.md`.
