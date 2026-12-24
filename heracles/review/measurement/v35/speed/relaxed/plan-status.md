# Status match of the whole build: plan, written before its first game (2026-12-24 07:33)

**Question.** The estimate of about 2,608 adds results of separate matches (bundle 1 +28.0 over the exact line; parent credit and history constants; network `x1` +12.9). The complete build has never played the exact line. What does it score?

**This decides nothing.** It selects no version and does not replace the final match on the reserved openings [9000, 12000), which waits until the owner has decided about new labels. It uses idle time.

**Match.** `x1` (same moves as branch `b3`, `0c4b040`, 877.18 counts/s, 95,421 counts) against `n_c3q` (exact line, 903.68 counts/s, 98,304 counts): equal Mac time. 3,000 pairs on openings [31384, 34384). Every opening of the book outside [0, 3000) and [9000, 12000) has been played before; these were used for one match only (`z0p` against `x1`), which changed nothing in the build.

**Expected from the parts:** about +56 (28.0 + 14.7 + 12.9).

**Result, 2026-12-24 08:48 (`status.result.txt`, `status.jsonl`): +44.54 +- 3.23 self-play Elo over the exact line at equal Mac time** (2001 / 2763 / 1236, z = 13.8; thirds +37.8, +41.7, +54.1, each +- 5.6). The parts had promised about +56 +- 6.5; the difference of 12 is 1.6 standard errors. Part of it is expected: each piece was kept because it had scored well, so its estimate is a little too high. This direct number replaces the sum.

**Estimate (inferred):** 2,584 + 44.5 / 2.37 = about **2,603** instead of 2,608. This match alone leaves +-3 (95%). The larger uncertainties are in the base: 3.3's own rating of 2,457, the price of speed, and dividing by 2.37.
