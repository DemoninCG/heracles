# Heracles and Chessmaster on human rating scales (31 December 2026)

What two programs for old computers are worth against people, how we know, and how the rating scales involved convert into each other. The working notes are in `README.md`; every figure here comes from the scripts listed at the end.

Errors written ± are one standard deviation. A 95% range is twice as wide.

## 1. Results in short

| Program, 40 moves in 2 hours | CCRL 40/15 | FIDE, 1986 | FIDE, today | USCF, 1986 |
|---|---:|---:|---:|---:|
| Heracles 3.6, Mac Plus | 2697 ± 20 | **2676 ± 47** | **2646 ± 62** | about 2770 |
| Heracles 3.3, Mac Plus | 2312 ± 22 | **2495 ± 43** | **2377 ± 59** | about 2595 |
| Chessmaster 2100, Mac Plus | - | **2010 ± 34** | - | 1961 |
| Chessmaster 2000, Mac Plus | - | **1934 ± 41** | - | 1868 |

- On the same Mac Plus, Heracles 3.6 stands about 740 points above Chessmaster 2000 on the FIDE scale of 1986.
- **CCRL to today's FIDE: FIDE = 0.607 x CCRL + 975**, tested from 2227 to 2951 CCRL. The level is uncertain by about 60 points and a single engine by about 35 more.
- **1986 to today:** for the same quality of play, a 2300 of 1986 is about 2125 today and a 2600 about 2530.

## 2. The three methods

### Method 1: games against rated engines, then engines against people

1. **Heracles against CCRL engines.** The emulated Mac Plus played at 40 moves in 2 hours, the opponents at CCRL's own time control, rescaled before each game to the speed really available. 3.6 scored +74 =72 -54 against ten engines, 3.3 +48 =44 -68 against seven.
2. **CCRL to the Swedish list (SSDF).** 29 programs stand on both. The Swedish ratings were refitted from 164,420 printed game scores, because the published ones were shifted and squeezed between editions.
3. **Swedish list to people.** 705 slow games between listed programs and FIDE-rated players, 1991 to 2009, mean year about 1998.

This gives 2511 ± 30 for 3.3 and 2709 ± 33 for 3.6 on the FIDE scale of 1998.

### Method 2: games against old machines that had played people

The dedicated chess computers of 1985 to 1995 earned US and British ratings against people. Those were turned into FIDE with **measured** conversions, from players who held both ratings in the same period (section 5), and dated to 1986.

- Heracles 3.3 played 361 games against 17 of them: 2495 ± 49 on the 1986 scale.
- All Chessmaster ratings rest on this method. Each of the main versions played about 150 games against machines close to its own strength.

### Method 3: quality of moves

Take positions from real games of FIDE-rated players. Let the program choose a move in each, have Stockfish 19 mark both that move and the player's, and see which rating loses as much per move as the program.

- Players of 1985-87 (9,893 positions), 1993-2003 (10,721) and 2025-26 (16,927), so the program can be placed on the scale of each period.
- 14,510 positions from 17 old machines show how far the method errs on machines: +7 ± 29 on average for the 13 with a known rating, but about 100 for a single one.
- It gives 2462 ± 46 and 2644 ± 54 (3.3 and 3.6) on the 1986 scale, 2438 ± 47 and 2695 ± 58 on that of 1998.

This is also the only method that reaches today's FIDE scale, because no slow games between listed programs and today's rated players were found.

**Why Stockfish 19 is the judge.** Until 30 December the mean of Stockfish 19 and Stockfish 10 was used. A test on five more CCRL engines settled it. Stockfish 19 puts them in their CCRL order and scatters them by 58 raw points around a line; Stockfish 10 scatters them by 119 and has two in the wrong order. With five times the search no engine's mark by Stockfish 19 changes by more than about its error, while Stockfish 10's move towards Stockfish 19's. Stockfish 19 also labelled part of the training data of Heracles' network, but it does not visibly favour it: against the line of the other five engines 3.3 is 6 points low and 3.6 58 high, with an error of about 70. The change of judge moved the results by 5 points or less on the 1986 scale and by 11 (3.3) and 20 (3.6) on today's.

### Putting them together

`combine.py` fits all three at once, together with the change of the FIDE scale from 1986 to 1998 and the error of method 3 on machines. They agree (chi squared 4.6 on 9). It then adds what they cannot see: one program can do better or worse against people than its strength against machines suggests, by 35 points in the human games. Without method 3 the result is 2497 and 2672; with only method 3 and the old machines 2420 and 2626.

## 3. Heracles

| Version | CCRL 40/15 | FIDE, 1986 | FIDE, today | USCF, 1986 | How |
|---|---:|---:|---:|---:|---|
| 3.6 | 2697 ± 20 | 2676 ± 47 | 2646 ± 62 | about 2770 | methods 1 and 3 |
| 3.5 | about 2500 | about 2585 | about 2510 | about 2680 | between 3.3 and 3.6, by self-play |
| 3.4 | about 2420 | about 2545 | about 2455 | about 2645 | the same |
| 3.3 | 2312 ± 22 | 2495 ± 43 | 2377 ± 59 | about 2595 | all three |
| 3.2 | | about 2400 | about 2235 | | method 2, 48 games |
| 3.1 | | about 2440 | about 2290 | | method 2, 48 games |
| 3.0 | | about 2385 | about 2210 | | method 2, 48 games |
| 2.0 | | about 2350 | about 2165 | | method 2, 36 games |
| 1.0 | | about 2250 | about 2010 | | method 2, 24 games |

- 1.0 to 3.2 are uncertain by about 50 on the 1986 scale, and more on today's, where the change since 1998 had to be extended below 3.3. By their errors 3.1 and 3.2 cannot be told apart.
- **3.6 is 181 ± 34 points better than 3.3 against people on the 1986 scale, 269 ± 51 on today's.** In self-play the gap is 331, on CCRL 385.
- **Pondering.** These figures assume it is on, as it was in the games against people. Only 3.6 can ponder, and it is off by default. With it off we estimate 20 to 25 points less on the 1986 scale and about 30 on today's. That is a calculation, not a test; a proper test is being run separately. An earlier figure of 35 to 45 was too high: it counted every correct guess as double the thinking time, but people answer predictable moves quickly.

## 4. Chessmaster

Each version at the level closest to 40 moves in 2 hours. All figures are method 2. The other two methods check the old machines underneath: against 13 of them, the 705 human games come out 17 points lower on average and Stockfish 19's marks 5 higher.

**The USCF or British figure is the better one to quote for the period.** FIDE listed almost nobody below 2200 in 1986, so the FIDE column is an extrapolation for all of these. So are the British grades of versions below FIDE 1900.

**Chessmaster 2000 (1986)**

| Computer | FIDE, 1986 | USCF, 1986 | British grade, 1986 |
|---|---:|---:|---:|
| 386DX, 33 MHz | 2067 ± 31 | 2045 | 178 |
| 386SX, 16 MHz | 2044 ± 31 | 2011 | 175 |
| IBM PC/AT, 8 MHz | 2030 ± 33 | 1991 | 173 |
| Macintosh II | 2027 ± 33 | 1986 | 172 |
| Amstrad PC1512, 8 MHz | 2005 ± 35 | 1954 | 169 |
| IBM PC/XT | 1986 ± 37 | 1931 | 166 |
| Apple IIgs, IIc Plus | 1973 ± 37 | 1915 | 165 |
| Amiga 1000 | 1954 ± 39 | 1891 | 162 |
| Atari 8-bit | 1941 ± 40 | 1876 | 160 |
| **Macintosh Plus** | **1934 ± 41** | **1868** | **159** |
| Atari ST | 1923 ± 43 | 1854 | 158 |
| Apple IIe, Commodore 64, Plus/4 | 1884 ± 48 | 1811 | 153 |
| Amstrad CPC | 1745 ± 66 | 1672 | 135 |
| ZX Spectrum | 1409 ± 116 | 1336 | not reliable |
| MSX | 1325 ± 113 | 1252 | not reliable |

**Chessmaster 2100**

| Computer | FIDE, 1986 | USCF, 1986 | British grade, 1986 | Games |
|---|---:|---:|---:|---:|
| 386DX, 33 MHz | 2080 ± 51 | 2065 | 180 | 19 |
| Macintosh II | 2070 ± 31 | 2050 | 178 | 150 |
| 386SX, 16 MHz | 2027 ± 55 | 1986 | 172 | 20 |
| **Macintosh Plus** | **2010 ± 34** | **1961** | **170** | 150 |
| IBM PC/AT, 8 MHz | 1995 ± 52 | 1940 | 168 | 26 |
| Amiga 1000 | 1993 ± 48 | 1939 | 167 | 29 |
| Apple IIgs | 1968 ± 37 | 1908 | 164 | 150 |
| Amstrad PC1512, 8 MHz | 1936 ± 60 | 1870 | 160 | 19 |
| Apple IIe | 1908 ± 45 | 1837 | 156 | 150 |
| Commodore 64 | 1863 ± 54 | 1790 | 150 | 75 |

- The IBM PC/XT version of Chessmaster 2100 is left out: all ten of its wins come from one faulty opening, and its 2175 cannot be right.
- **They agree with the estimates of their time.** On the seven versions with a published US estimate or computer-list rating of 1989 to 1992, ours are about 35 USCF points higher on average.
- **No figure on today's FIDE scale is given.** They would lie well below 2000, where neither the change since 1986 nor today's players were measured.
- Full table, intervals and warnings: `docs/Refit_FIDE_1986_30Dec2026.md` in the Chessmaster project.

## 5. The scales

One row is one strength of play. Figures in *italics* are extrapolated.

| FIDE, 1986 | USCF, 1986 | British, 1986: Elo (grade) | FIDE, 1998 | FIDE, today | CCRL 40/15 |
|---:|---:|---:|---:|---:|---:|
| *1900* | *1827* | *1838 (155)* | | | |
| *2000* | *1947* | *1946 (168)* | | | |
| *2100* | *2094* | *2060 (183)* | | | |
| 2200 | 2221 | 2173 (197) | 2153 | *1989* | |
| 2300 | 2364 | 2285 (211) | 2268 | 2124 | *1892* |
| 2400 | 2491 | 2396 (225) | 2383 | 2259 | *2114* |
| 2450 | 2545 | 2451 (231) | 2440 | 2327 | 2225 |
| 2500 | 2598 | 2505 (238) | 2498 | 2394 | 2336 |
| 2550 | 2646 | | 2555 | 2462 | 2447 |
| 2600 | 2694 | | 2613 | 2529 | 2558 |
| 2650 | | | 2670 | 2597 | 2669 |
| 2700 | | | 2727 | 2664 | 2780 |

Between the rows, interpolate. As formulas:

| From | To | Formula | Where it holds |
|---|---|---|---|
| CCRL 40/15 | FIDE today | 0.607 x CCRL + 975 | CCRL 2227 to 2951 |
| CCRL 40/15 | FIDE 1986 | 0.45 x CCRL + 1449 | CCRL about 2230 to 2780 |
| FIDE 1986 | FIDE today | 1.35 x FIDE - 981 | FIDE 2200 to 2700 in 1986 |
| British grade | British Elo | 8 x grade + 600 | the usual formula of the time |

The USCF and British steps are curves, not lines; use the table.

**The table is for a typical player or engine.** Heracles' own figures in section 3 are measured directly and differ from it by up to 20 FIDE points or about 30 CCRL points.

### How each link was made, and how good it is

**CCRL to today's FIDE.** Five engines from five authors were put through method 3 at CCRL speed (3,000 positions each) beside Heracles, to see whether Heracles' line is typical.

| Engine | CCRL | FIDE today, by its moves | Off the line |
|---|---:|---:|---:|
| CeeChess 1.3.2 | 2227 | 2322 | -6 |
| Heracles 3.3 | 2312 | 2377 | -3 |
| Loki 3.5.0 | 2473 | 2495 | +18 |
| Fruit 2.1 | 2694 | 2550 | -61 |
| Heracles 3.6 | 2697 | 2646 | +32 |
| Monolith 1.0 | 2804 | 2713 | +34 |
| Crafty 25.2 | 2951 | 2753 | -14 |

- Total error of the line: ± 63 at 2300, ± 57 at 2500, ± 62 at 2700, ± 79 at 2950. Most of it is the level, which rests on the results against people and is shared by all engines. A single engine adds about 35.
- **Independent look:** the 705 human games of method 1, moved to today's scale by the drift below, give 28 to 31 points more than the line everywhere from 2300 to 2950. The slope is the same. The two are not fully independent in level, since those games also helped to set Heracles' rating.
- **No sign of a curve.** The best-fitting one drops 13 ± 49 points below the line 400 CCRL points from the middle. Seven points could not show a mild bend.
- Kaufman's published rules (TalkChess, 2021), put together by us, give 2372 for 3.3 and 2661 for 3.6, against our 2377 and 2646.

**FIDE 1986 to 1998.** All evidence in `combine.py`.

| Rating in 1986 | 2200 | 2300 | 2400 | 2500 | 2600 | 2700 |
|---|---:|---:|---:|---:|---:|---:|
| Change by 1998 | -47 ± 33 | -32 ± 26 | -17 ± 23 | -2 ± 24 | +13 ± 29 | +27 ± 36 |

**FIDE 1998 to today.** Players of 1993-2003 against players of 2025-26 whose moves are equally good.

| Rating in 1998 | 2200 | 2300 | 2400 | 2500 | 2600 | 2700 |
|---|---:|---:|---:|---:|---:|---:|
| Change by today | -156 ± 43 | -138 ± 34 | -121 ± 29 | -103 ± 32 | -86 ± 40 | -68 ± 52 |

- So today's players are better than those of 1998 with the same rating, by about 100 points around 2500.
- **The size is sound, the slope is weak.** Other reasonable ways to measure it with Stockfish 19 give 75 to 120 at 2500, but anything from 60 to 180 at 2200. Kaufman's published view has the same shape: about 100 points in 20 years at 2300, 30 to 50 for grandmasters.

**USCF.** 1,345 pairs of ratings held by the same player in the same January, 1986 to 1991. The curve is good to 5 to 15 points from 2100 to 2600; below 2200 the table uses the shape of 1998 (437 pairs). 1986 alone gives the same curve. The often-used "USCF less 80" is right only near 2360.

**British.** 1,065 pairs from 1994-97 and 79 from 1983-84. British grades fell by up to 140 points against FIDE at 2000 between the two. 1986 is taken as a fifth of the way from the first to the second, which is a judgement. The error is 7 to 13 points above 2200 and grows to 30 at 1900. The later curve, for games of the mid-1990s, as British Elo less FIDE:

| FIDE, 1994-97 | 2000 | 2100 | 2200 | 2300 | 2400 | 2500 |
|---|---:|---:|---:|---:|---:|---:|
| British Elo less FIDE | -165 | -118 | -74 | -38 | -4 | +19 |

**Not covered:** today's USCF ratings and today's English (ECF) ratings. Both scales have been changed since, and nothing here measures them.

### A guess at Stockfish

Stockfish 18 stands at 3649 on CCRL (4 CPUs). The line gives **about 3190 ± 155** on today's FIDE scale, if it stays straight for 700 points beyond the last engine tested. That would mean scoring about 90% against a 2800 player. The table's error does not include the chance that the line bends, and CCRL itself flattens at the top, where nearly nine games in ten are drawn. Treat it as a guess.

## 6. Limits

- **No Heracles or Chessmaster version here has played rated people under these conditions.** Everything goes through other machines or through move quality.
- **The level of today's scale is the weakest point.** It rests on move quality alone. Slow games between rated players and engines of known strength would help most.
- More CCRL engines would sharpen the slope of the line but not its level.
- Heracles' figures depend on the emulated Mac Plus being true to the real one; it was checked on MAME and Mini vMac, not on a real Mac.
- Today's players in the comparison are rated 2000 and up. Nothing here applies below that.

## 7. Files

| Step | Script | Result |
|---|---|---|
| Joint estimate for 3.3 and 3.6 | `combine.py` | `combine.json` |
| 1.0 to 3.2 | `early_versions.py` | printed |
| Links between scales, the big table | `scales.py` | `scales.json` |
| CCRL games | `gauntlet/gauntlet.py`, `summary.py` | `gauntlet/runs/` |
| Human games and the Swedish list | `human/fit.py`, `crosswalk.py` | `human/*.json` |
| USCF and British conversions, old machines | `uscf/` | `curve_us.json`, `curve_uk.json`, `anchors.json` |
| Move quality, three periods | `moves/` | `era86.json` |
| Other CCRL engines | `moves/play_ccrl.py`, `ccrl_line.py`, `ccrl_deep/compare.py` | `ccrl_line.json`, `ccrl_deep/deepraw.json` |
| Chessmaster | Chessmaster project: `eval/scripts/anchor_rr_chess/`, `tools/eval/fit.sh` | `eval/runs/anchor_rr_chess/variant_30dec_1986/` |

Values marked J in the scripts are judgements, not measurements.
