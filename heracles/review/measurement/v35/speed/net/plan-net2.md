# Same labels, used differently: plan, written before any of these networks was trained

**Question.** Does the same network, on the same 20.7 million positions, play better if the labels are used differently? The cost on the Mac stays the same and no position is labelled again.

**Why not deeper labels first.** On 2,895 stored positions Stockfish at depth 8 differs from depth 12 by a mean squared error of 0.0014 in win probability; the network's own error is 0.0034. Much of that difference is noise that averages out over 20 million positions. Relabelling 15 million positions at depth 12 would take many hours. This experiment takes about an hour of training and one tuning match.

**Four changes**

| Name | Now | Changed | Reason |
|---|---|---|---|
| mix | the 15.2 million added positions average Patricia depth 4 and Stockfish depth 8 half and half | Stockfish counts 75% in phase buckets 3-7, still 50% in 0-2 | in middlegames the stored depth-14 labels put Stockfish depth 8 much closer than Patricia depth 6; in endgames neither is clearly better |
| pow | squared error | error to the power 2.5 | common in current trainers; pushes harder on large errors |
| dis | every position counts the same | weight 1 / (1 + (gap / 0.15)^2), gap = difference of the two teachers in win probability | where the teachers disagree the position is usually tactical, and the network cannot see why |
| soft | win probability with slope ln 10 / 400 | three quarters of that slope | moves accuracy from near-equal positions towards larger advantages |

Rows without two known scores (5.6 million) keep their label and full weight.

**Design.** Eight networks, half of a 2^4 design with soft = mix x pow x dis, which is closed under changing every sign. So network i and network 7 - i are exact opposites, and four matches measure all four changes with every game. All start from the present network `c3q_s2.net`, same seed and order of positions, 60 epochs with rounded weights, learning rate 0.0015 to 0.000005, average of the last 10 epochs (`net8.py`, `train39.c`). The all-off network is in the set, so continued training alone is not mistaken for a gain.

**Price of active neurons (applied to all eight, decided by a sweep before the experiment).** The Mac skips silent first-layer outputs; one more active output costs about 27 cycles per evaluation, 0.09% of the time or 0.18 Elo. `--sparse L T` adds L to the loss for every active output of the 224. Present network, 20 more epochs, same seed:

| L | loss | active outputs | loss in Elo (4.5 per 1%) | speed in Elo | net |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.003396 | 48.8 | 0 | 0 | 0 |
| 1e-6 | 0.003401 | 42.1 | -0.7 | +1.2 | +0.5 |
| 2e-6 | 0.003408 | 37.0 | -1.6 | +2.1 | +0.5 |
| 4e-6 | 0.003424 | 30.5 | -3.7 | +3.2 | -0.5 |

The networks of this experiment use L = 1.5e-6 and T = 0.1. These gains are estimates; the speed is measured on the Mac before the final match.

**Fair scale.** In each phase bucket, gain and side-to-move bonus are set to those of the present network on the 24,000 calibration boards. The search constants were tuned for that scale.

**Matches.** Opposites play 1,024 pairs each at 98,304 counts on the search chosen by R6, openings [26336, 30432), four blocks of 1,024. The old loss is reported but decides nothing: it is measured against labels that some of these networks do not aim for.

**Decision**
1. Predicted best: every change with z >= 1 stays on, the others stay off. If that combination is not among the eight, it is trained.
2. That network plays the present one, 3,000 pairs at equal counts on openings [30432, 33432). Accept with an estimate of at least +2 and z >= 1.645.
3. If no change reaches z = 1, the all-off network plays that match, because longer training is then the only candidate.
4. An accepted network replaces the present one before the run on thinking time and evaluation scale (`relaxed/plan-TM.md`).

**Openings.** Parts of [26000, 34700) were used in the work on 3.3, 3.4 and 3.5 (for example [29368, 29600) and [30624, 31000) in the 3.5 release), none in any 3.6 experiment. [0, 3000) stays reserved for the release match and [9000, 12000) for the final match of this work; a closed 3.5 pilot (section 12) once played some openings from 9,200 on.
