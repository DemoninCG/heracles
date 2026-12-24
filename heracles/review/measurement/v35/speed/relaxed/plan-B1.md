# R5 result and the first bundle (written before the bundle's first game)

**R5:** 4,096 pairs, standard error 2.54 Elo per effect, spread of true effects about 3.4. Full table: `r5.result.txt`. The effects of the two halves of the run correlate at 0.41, about what that spread and noise allow. The largest |z| was 5.0; 63 null effects would give about 2.6.

**Choices by the rules of `plan-R4.md`**

| | choice |
|---|---|
| abs(z) >= 2, moved to the better level | malus 6, nmpg 20, qdelta 240, contb 6, qlz 560, lmpn -1, lmrb 145, asp 9 |
| 1 <= abs(z) < 2, moved half way | rfpi 45, nmpx 5, futm 103, seec 87, hbm 24, corrg 16, lmrh 10, age 3 |
| half way is no whole number and rounds back to today's value | sef 4, semin 6 |
| below 1, unchanged | the rest, also qmargin (z = 0.996) |
| rules on | R1D and R1S: +13.6 +- 3.6 together, less 6.4 for 3.2% more time per count, combined with the earlier match (+10.7 +- 5.6 at equal time) +8.2 +- 3.0. CUT: +5.4 +- 2.5, evaluations per count +0.4%, net z about 1.9 |
| code removed | NOTSQ, NOMT, NOK1 (positive, z > -0.5) |
| rejected | all other rules. LMRC, TTPV and EVQ were positive but below the limit |

Rounding convention, fixed here: a half step that is no whole number goes toward today's value.

**Bundle `s_b1`** (`bundle.py`): these values compiled in. On 40 searches at 98,304 counts it equals the switchboard engine with the same runtime options.

**Match B1:** `s_b1` at 94,500 counts against `n_c3q` at 98,304, 1,500 pairs, openings [6000, 7500), no early stop. The handicap of 3.9% is an estimate: the two R1 rules measured 3.2% on the Mac; evaluations per count are +1.5% for the bundle and +1.3% for the two rules alone.

**Then**
- z >= 1.645 and at least +2: the bundle becomes the new centre. Several constants won at the edge of their range (asp, malus, nmpg, lmrb, qdelta), so a second factorial R6 around the new centre follows, with those ranges moved outward, and rules switched off against on.
- Otherwise: only the constants with abs(z) >= 3 and the rules R1D and R1S are tried again, once.
- The final set is ported to the 68000 code, timed, and must win its own match at measured equal time on openings used by neither tuning run.

## Result

**+27.97 +- 4.16 Elo at equal Mac time** (1,500 pairs, 799 wins, 1,643 draws, 558 losses, z = 6.7). Accepted as the new centre; R6 starts (`plan-R6.md`).

- The handicap was right: the 68000 port needs 1,413,701 ticks for the main searches, 868.67 against 903.68 counts/s, so equal time is 94,496 counts. 94,500 were played.
- The port matches the switchboard source of the player on 299 searches, 51 on the cycle-exact emulator and 2,000 held-out ones.
- `prices_r5.txt`: Mac speed with each constant put back alone. nmpg costs 0.9%, qlz 0.6%, asp gains 1.2%, the others are within 0.35%. All stay ahead after their price.
