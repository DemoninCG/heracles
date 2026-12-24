# Final match of the 3.6 candidate against the exact line: plan, written before its first game (2026-12-24)

The owner decided on 2026-12-24 against new labels and asked for the final match. So the build is fixed: branch `b3`, commit `0c4b040`, 877.18 counts/s, all technical release checks passed.

**Match.** `b3f` (host build of exactly that commit) at 95,421 counts against `n_c3q` (exact line, 903.68 counts/s) at 98,304 counts: equal Mac time. 3,000 pairs with reversed colours on openings [9000, 12000), same rules as all matches of this work. These openings were reserved and not used for any choice in it; three short 3.4 experiments once played some between 9,000 and 10,084.

**Rule.** The build is confirmed with a positive result and z >= 1.645. From `plan-R6.md`: if it scores lower than bundle 1 did against the exact line (+28.0 +- 4.2) by more than one standard error of the difference, bundle 1 is kept instead. One run, no interim look, no repeat. Expected from the status match: +44.5 +- 3.2.

**Not this match:** the release match against frozen 3.5 on the emulated Mac at 40 moves in 2 hours, openings [0, 3000). It starts only when the owner locks in 3.6.

**Not finished.** Stopped on 2026-12-24 after 580 games, never scored, at the owner's request. The final match is played directly against 3.3 instead (`../final33/plan.md`).
