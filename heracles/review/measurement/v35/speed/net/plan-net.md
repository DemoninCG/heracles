# Longer training of the same H112 network: plan, written before any result

**Question.** Is the released network (seed 2, 40 epochs) under-trained, and does a lower validation loss from longer training win games?

**Why.** In the 40-epoch run the loss was still falling when the learning rate ran out: 0.003597 at epoch 20, 0.003493 at 30, 0.003454 at 40 (that log is the arch_pilot trainer; the released file measures 0.003470). Training loss was 0.003387, so the gap to validation was about 2%.

**Fixed.** 768 inputs x 112 x 2 views, 8 phase heads, the 20,731,505 positions of BIG20, the split (19,694,929 / 1,036,576), loss, Adam, weight decay 5e-5, batch 16,384, codebook, gain 0.90 from bucket 3 up, and the released tempo per bucket. So the cost on the Mac is the same up to lane layout and how often a clamp is zero.

**Training.** `train36.c`, warm start from the released seed-2 weights, 80 epochs, cosine 0.0015 to 0.00001, weights averaged over the last 10 epochs; the better of last and averaged weights on validation is saved.

**Checks passed before the run**
- Trainer reads the released seed-1 and seed-2 files and gives their logged losses, 0.003443 and 0.003470.
- Exporter reproduces all five tables of the engine's `nnue_data_v33.h`, given the released neuron order and biases.
- Calibration from raw weights gives the released biases exactly, and that engine searches a test position identically.

**Decision**
1. Compare quantised loss (`qval.py`), not float loss. Released: 0.003485.
2. Less than 0.5% better: stop, no games.
3. Otherwise play it against the exact line at equal counts (98,304), 1,500 pairs on opening lines [3000, 4500), no early stop on a good or bad interim score. The records mention no earlier use of [3000, 9000); [0, 3000) stays reserved for the release match, and [6000, 9000) is kept for the bundle match after R4.
4. Accept if the estimate is at least +2 and z >= 1.645. If z is between 0 and 1.645, add 1,500 pairs on [4500, 6000) once and decide on all 3,000 with the same limits.
5. An accepted network becomes the base for R4 and for the later identical-move reference. A lane layout that costs cycles is charged at 2 Elo per 1%.

**Known weakness.** Validation positions come from the same sources as the training positions and may include near neighbours of them, so the loss can improve without better play. That is why games decide.

## Result of the first run, and amendments made before any game

**Plain network, 80 more epochs:** float loss 0.003470 -> 0.003432; quantised 0.003485 -> 0.003454 (-0.9%), lower in all eight buckets. Training loss 0.003342. Passes step 2.

**Where quantisation costs loss** (0.003432 -> 0.003454): counting a saturated neuron as 127/128 instead of 1, and flooring the output, cost 0.000001 each. The rest is rounding of the first layer. `train38.c --qat` trains with the rounded weights in the forward pass; its rounding equals the nearest codebook level at every value tried, and its loss for the plain network (0.003451) agrees with the engine-side figure (0.003454).

**Amendments**
1. *Curves.* `--basis 3` lets each table entry be w q^2 + u q + h max(0, q - 1/2)^2. The Mac reads a table either way, so the evaluation costs the same; what may change is how often an input can be skipped as zero, disk space (about 7 KB) and start-up time. Same schedule, seed and start as the plain run, so the difference in loss is the effect of the curves. Gradients were checked against finite differences.
2. *Finish.* The network with the lower quantised loss gets 20 more epochs with rounded weights, learning rate 0.0002 to 0.000005. The finished version replaces it only if its quantised loss is lower.
3. *One network plays.* Only the best network by quantised loss plays, against the exact line, 98,304 counts each, **3,000 pairs on opening lines [3000, 6000)** fixed in advance. This replaces steps 3 and 4: with an expected effect near +4 to +8 Elo and a standard error near 2.9 for 3,000 pairs, 1,500 pairs could not decide it.
4. *Accept* if the estimate is at least +2 and z >= 1.645. No early stop, except for a broken engine.
5. A network with curves is also charged for any extra ticks at 2 Elo per 1%.

## Second run and the network that plays

| network | float loss | quantised loss |
|---|---:|---:|
| released (seed 2, 40 epochs) | 0.003470 | 0.003485 |
| + 80 epochs (`warm80_s2.net`) | 0.003432 | 0.003454 |
| + 80 epochs with curves (`warm80_s2_b3.net`) | 0.003384 | not exportable: one weight above 16 bits |
| that, + 20 epochs with rounded weights capped at 2.98 (`c3q_s2.net`) | | **0.003396** |

The rounded finish itself gained almost nothing (0.003400 at its start, 0.003395 at its end by the trainer's measure); its use was to fit the cap.

`c3q_s2.net` is exported as `n_c3q`, calibrated to the released tempo in each bucket. The engine's score equals a separate calculation from the header on 1,307 boards with both sides to move. **Match started 2026-12-23: `n_c3q` against the exact line, 98,304 counts each, 3,000 pairs, openings [3000, 6000)**, results in `build/fast35/approx/games/net_c3q.jsonl`.

## Result

**Accepted.** `n_c3q` against the exact line, 3,000 pairs: 1,569 wins, 3,061 draws, 1,370 losses, **+11.53 +- 3.10 Elo**, 95% [+5.5, +17.6], z = 3.72. By quarter of the opening range: +10.4, +13.9, +4.2, +17.6. Both engine files had the same checksums before and after. Games in `net_c3q.jsonl`.

Loss fell 2.55%, so this case gives 4.5 Elo per 1%, in line with the two earlier ones (4.4 each). The 95% range of that ratio is about 2 to 7.

**Cost on the Mac:** none. 1,362,909 ticks for 20,455,837 counts with the network, against 1,377,614 ticks for 20,455,454 counts without it (the searches differ, so part of the 1.1% may be the trees). Disk 11,776 bytes free against 16,384.

**New reference player:** frozen 3.5 source, no endgame scaling, this network (`oracle37.py`, `results/suites-c3q.json`). It changes 270 of the 299 reference searches. From here on, exact means equal to this player.
