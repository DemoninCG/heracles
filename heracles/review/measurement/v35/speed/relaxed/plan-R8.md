# R8: second round of networks, and confirmation of R7's settings. Plan, written before any of its games

## R7's result and the choices that follow from its rules (`r7.result.txt`, 4,096 pairs, no flags)

| Group | z | Choice |
|---|---|---|
| mix | +4.4 (+12.7 Elo) | on: Stockfish 75% in phase buckets 3-7 |
| pow, soft, dis | -12.6 (-36.6), -4.6 (-13.3), -0.6 | off |
| gM, gH, gL | -3.0, -2.8, -1.9 | 116, 116, 122 (today 128) |
| oM; oL, oH | +2.7; 0.3, -0.3 | +6; 0, 0 |
| mP, mN, mB; mR; mQ | +2.1, -2.5, +3.1; +1.8; -0.3 | 100, 320, 371; 532; 981 |
| tdom; tcut, tfl, ttr2 | -2.2; +1.5, +1.5, +1.2 | 64; 98, 185, 60 |
| other time constants, tfh, corrg | below 1 | today's values |
| pcm, hist | +2.5, +1.5 | on |
| evq, sing, prun | -1.0, -0.5, 0.0 | off |
| kchk | -0.3 Elo | off (needed an estimate >= 0) |

**Weakness.** `pow` lost 36.6 Elo and was on for one side of every pair, the same kind of flaw as `cmat` in R6. The gain of the evaluation in particular is an average over networks with and without it. The confirmation below is played without such an option. Part of the loss of `pow` and `soft` was not their own: the fixed price of active outputs weighed 3.4 and 1.4 times more against their smaller loss values.

## Question

More Stockfish helped, and both changes that favour lopsided positions hurt. So: does still more Stockfish help, and does the opposite direction help?

| Factor | Off | On |
|---|---|---|
| mixm | Stockfish 75% in buckets 3-7 | 100% |
| mixe | Stockfish 50% in buckets 0-2 | 75% |
| pow | error squared | error to the power 1.7 |
| soft | slope 1 | slope 1.25, more accuracy near equality; = mixm x mixe x pow |

Eight networks `v0`-`v7` (`net/net9.py`, `train40.c`), start, seed, epochs and learning rate as before. `v0`, all off, is the network R7 chose. The price of an active output is now in proportion to the loss at the start under each setting.

**The same games confirm R7's settings**, in smaller groups than `plan-R7.md` said, because a group costs nothing: `clock` (tdom, tcut, tfl, ttr2), `gain` (gL, gM, gH, oM), `value` (mP, mN, mB, mR), `pcm`, `hist`. Each is R7's choice against today's.

**Design.** Mirror factorial, 4,096 pairs, openings [24288, 28384), seed 3608, clock and player as in R7. Effects by regression on 9 columns.

**Decisions**
1. No look at interim results.
2. `clock`, `gain`, `value`, `pcm`, `hist`: on with an estimate above 0 and z >= 1, otherwise today's state. These openings are fresh, so the choice from R7 does not bias them.
3. Network changes with z >= 1 are on, the others off. A combination that is not among the eight is trained.
4. The chosen network then plays the present network `c3q_s2` directly, both with the settings chosen in 2, 3,000 pairs on openings [28384, 31384). It needs at least +2 and z >= 1.645 (rule of `net/plan-net2.md`).
5. The result is ported and plays the exact line on [9000, 12000) at measured equal Mac time.

## Result (4,096 pairs, no flags, `r8.result.txt`), 2026-12-24 01:40

| Group | Elo | z | Decision |
|---|---:|---:|---|
| value | -28.9 +- 2.6 | -10.9 | off |
| pcm | +8.8 +- 2.6 | +3.3 | on |
| hist | +5.9 +- 2.6 | +2.2 | on |
| gain, clock | -0.5, +0.3 +- 2.6 | -0.2, +0.1 | off |
| mixe | -5.1 +- 2.6 | -1.9 | off |
| pow, soft, mixm | +3.9, +3.2, +2.8 +- 2.6 | +1.5, +1.2, +1.1 | on |

**What R7 could not see.** Its four piece values each looked good, together they lose 29 Elo. A mirror pair compares x with -x, so a loss that grows in both directions cancels: R7 measured slopes and was blind to curvature. The network was trained around the present piece values, which makes them the bottom of a steep valley. The same holds for every constant that a mirror factorial moves both up and down; on/off choices are not affected. Constants found that way need a confirmation against today's value, as here.

`value` was a bad option on one side of every pair again. Two-way interactions with the other factors cancel, but the network effects are averages over both piece values.

**Search:** branch `b3`, bundle `s_b4`. 299 searches exact against the switchboard source, 1,424,862 ticks, 863.20 counts/s.

**Network:** mixm, pow and soft on, mixe off, is not among the eight (soft was their product), so it is trained as `x1` with the same start, seed and length. It plays `c3q_s2` as planned: both on `s_b4`, 98,304 counts each, 3,000 pairs on openings [28384, 31384), at least +2 and z >= 1.645.
