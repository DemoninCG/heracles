# new_games.csv: notes

427 games, one row per game, `points` = program's points. Rebuild: `python3 -I tools/build.py`; pooled tables: `python3 -I tools/pool.py`.
Not repeated here (already held by the parent): AEGON 1996 and 1997, Fritz 3 Bad Godesberg 1995, HIARCS 6-Hergott, MChess Pro 6-Efimov.

## Pooled by program class (all rows / without "low" rows)

| Class | n | points | mean opp | mean SSDF row | without low: n, points, opp |
|---|---:|---:|---:|---:|---|
| A. 1997-98 programs, P90/P200 rows | 125 | 97 (77.6%) | 2274 | 2390 | 83, 66.5, 2262 |
| B. 1998-2001 programs, K6-2 450 rows | 70 | 41 (58.6%) | 2429 | 2551 | 61, 36, 2411 |
| C. 2001-06 programs, one CPU, Athlon rows | 139 | 109.5 (78.8%) | 2444 | 2766 | 78, 58, 2452 |
| D. multi-CPU, 2000-06 | 59 | 34.5 (58.5%) | 2682 | 2730 | same (no low rows) |
| E. handheld Pocket Fritz (HIARCS) | 30 | 23 (76.7%) | 2441 | 2738 | 20, 17.5, 2439 |
| Virtual Chess, no SSDF row found | 4 | 2.5 | 2306 | - | - |

SSDF means are for the reference hardware; they are not corrected for `speed_ratio`.

## Checks made
- Totals of 26 event/year groups are asserted against published scores in `build.py`.
- Argentina 2003-07 and Santiago 2006: every result compared with the TWIC crosstable.
- Every rating labelled `FIDE` was looked up again in the archived FIDE lists. 22 rows carry another label because the player is missing from the file (TWIC table, organiser or Carson value). Exceptions found by hand: Sherbakov Jan 2000 (2552 is Carson's value, the PGN has 2541) and, in Aquitax 1998, "Kovacs, L" is taken as Lajos D. from the 365chess player link.
- SSDF ratings are asserted against `ssdf_long.txt` (Dec 2023 list).

## Confidence
- **high** (117): clock class, hardware, result and FIDE rating all documented.
- **med** (184): one element is inferred, usually the exact clock.
- **low** (126): hardware unknown and/or clock only known as "classical". Rows: Aquitax 1998, Akesson 1997, Dutch Ch 2000, Christiansen 2002, Bareev 2003, Argentina 2005 and 2006, Santiago 2006, Pocket Fritz 2007.

Hardware is assumed, not documented, wherever the `hardware` field says "assumed" or "not recorded" (175 rows contain an assumption of some kind).

## speed_ratio
Event speed / SSDF reference speed. Unit = Pentium III MHz equivalents, clock times a per-clock factor:
P5/P-MMX .72, K6 .72, K6-2 .80, 6x86 .80, K6-III .95, PII .97, Celeron 266 without L2 .75, PIII 1.0, Athlon 1.08, Athlon XP 1.13, P4/Xeon .68, Pentium M 1.25, K8 1.3, Core 2 1.7. CPUs: x1.7 per doubling.
References: P90 = 65, P200 MMX = 144, K6-2 450 = 360, Athlon 1200 = 1296 (SSDF hardware page: https://ssdf.bosjo.net/hardware.htm).
**These per-clock factors are my estimates, not measurements.** Expect +-20% for one CPU and about +-35% for 4-8 CPUs.

| Event | Justification |
|---|---|
| Debrecen 1997 | P166 against the P90 or P200 row. The Cyrix speed grade is not given; 133 MHz assumed. |
| Aquitax 1998 | Nothing recorded; P200 assumed, ratio 1 (2.22 on P90 rows). |
| MKB 1998 | Organiser's hardware list. Fritz 5 and Genius 5 had three entries each and Genius 4 two, merged at 365chess: geometric mean used. |
| Samanel 1997, 1998 | P225; PII 350/400/450, as published. |
| Rebel 10, 10.5, Century | No SSDF row for Rebel 10; mapped to Rebel Century 3 on K6-2 450. This probably overrates Rebel 10 a little. |
| Akesson 1997 | Sources disagree, P90 or P200; .67 is the middle. |
| Israeli League 2000 | PIII 500 and K7 500 published. Deep Junior only "multi": 2 x PIII 500 assumed. |
| Dutch Ch 2000 | Unknown; 2 x K6-2 450 equivalent assumed. |
| Dortmund 2000 | 8-CPU Primergy, 2.8 Mn/s. 700 MHz is inferred from the K800 used at Frankfurt weeks earlier. |
| Van der Wiel 2001 | Unknown; ~1.1 GHz Athlon assumed. |
| Bahrain 2002 | 8 x PIII 900. One CPU for part of game 4. |
| Kasparov 2003 (both), Bilbao, Bonn | Published CPU counts and clocks. Bilbao 2005 Junior: "very fast dual core AMD", 2.2 GHz assumed. |
| Argentina 2001-03 | PIII 866; Athlon 1 GHz; "Athlon XP 1,6" read as an XP 1600+ (1400 MHz). |
| Argentina 2004-06, Santiago 2006 | 2004 "standard hardware"; 2005-06 nothing. Typical PC of the year assumed. |
| Christiansen 2002, Bareev 2003 | No spec found; ~2 GHz PC assumed. |
| Mueller Playchess | Dual PIII 1 GHz, later dual Xeon 3.06. Plain "Shredder 5/6" (as opposed to "Deep") assumed to use one CPU. The 2004 article says plain "Shredder 8"; if that was one CPU its ratio is 1.61, not 2.73. |
| Pocket Fritz | ARM ~528 MHz against the PXA310 624 MHz rows. |

## Doubts that matter for calibration
1. **Partly circular with SSDF.** In 2000 SSDF lowered its whole list by 100 points using 115 games against humans collected by Tony Hedlund and Chris Carson (https://talkchess.com/forum/viewtopic.php?t=35125). That set very likely includes the GM Challenge, Lithuania and Israeli League games in class B. I could not find the list itself.
2. **Argentina dominates class C**: 104 of 139 games (87 points, opponents 2394). Same organiser, many of the same players each year. Exact clock documented only for 2001 (40/75+15, +30s) and 2002 (90+30); for later years 90+30 is carried over from the 2002 rules.
3. Class A opponents average under 2300, and many programs scored 75-100%, so the ceiling effect is strong.
4. Champion matches: Kramnik and Kasparov had advance access to the programs in some matches. X3D was played without a physical board.
5. Mueller games were played on a server. Two articles shift the 2001 dates by one row; pairings and results agree. One prints the clock as "120 min + 10 min".
6. Chessmaster 9000-Christiansen used a different personality in each game; only game 4 was the default.
7. FIDE ratings are taken at face value. No correction for rating inflation 1997-2009.
8. Colour is not recorded in the CSV.

## Excluded
- **Too fast**: Gulko and Smirin 2002 (60+10s), Zifroni-Junior 5 (60 min), Kansas City Nov 2000 (60 min), Gurevich-Junior 7 (60 min), Junior 1999 exhibition games (30 min), J. Polgar-Fritz 1999, Van Wely-Fritz 6 2000 (25+10), Yusupov-Rebel 9, Acs-Shredder 2003, Helsinki 1996, Rebel 1996 internet games, Swiss team-Shredder 2002 (2-hour slot for the whole game), Anand-Rebel fast games.
- **Clock not verifiable**: SSDF-Kamraterna 1995, Sarospatak 1995, Vantaa 1996, NRW 1998, Tordera 1999, Portocom 1999, Lisbon 2000, Jakarta 2000 and 2005, Athens 2001, Najdorf Memorial 2001, Kiev 2003, Cullera 2003, Godena-Deep Junior 2004.
- **Near misses, dropped**: Huebner-Deep Fritz 2001 (six draws, FIDE 2612) and Ehlvest-Zappa 2005 (3/4, FIDE 2614). Both probably classical, but I found no clock in a source I could open.
- **Custom or parallel hardware**: Hydra, Zugzwang, P.ConNerS. **Not solo humans**: Debrecen/Portocom 2000 (players used computers), Lautier 1999 (simul).
- **Single games dropped**: Van der Sterren (forfeit) and Bosboom (protest resignation, move 4) at the Dutch Ch 2000; Akesson-Rebel 8 game 1 (operator error); Recoulat-Shredder 8 2004 (one move); 11 Debrecen 1998 games against unrated players.

## Added 30 December 2026
- *Selective Search* 91-166 gives no clock for Huebner-Deep Fritz or Ehlvest-Zappa. With them and Gulko and Smirin added, the line moves by about one point (`sensitivity.py`), so they stay out.
- The four Israeli Olympic Team games of 1999 (`games_selective_search.csv`) were at G/60 and break the rule above. Dropping them moves the line by 0.2 points; they were left in.
- The magazine's own "v humans" column totals games already held here plus fast ones.
