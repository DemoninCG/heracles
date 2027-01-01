# How far does a judgment reach, and how good must it be?

28 December 2026 · Independent review · Exploratory · All planned runs complete

**Smallest reproducer.** Take two boards from the same search tree. If one move separates them, Heracles' errors against Stockfish correlate at 0.53. At two moves it is 0.32, at three about 0.08, and beyond that zero ([reach.py](reach.py)). Letting the capture search settle both boards first does not lengthen the reach (0.43, 0.23, 0.06).

Every plan that computes something expensive once and shares it across a tree depends on this number.

## Summary

1. **Errors do not travel.** Sharing one judgment widely fails even when Stockfish supplies it.
2. **A judge has to be about twice as accurate as Heracles' network to be worth having.** With 60 cp of noise added, Stockfish at main nodes is still worth +168 Elo. With 120 cp it is worth −35. Heracles' own error is 118 to 132 cp, and the best network tried here reaches about 99 to 104.
3. **Training on search-tree positions as they come loses games**, −92 Elo for 3.6's own shape against −2 for the same shape taught on game positions.
4. **Correction history is real but smaller than first measured**, +26 [+4, +48] on new starts.
5. **Judging main nodes and passing down half the correction grows with depth**, +264 at 16,384 counts and +344 at 65,536.

## How it was measured

Host games against unmodified 3.6 decision rules, 16,384 counts per move for both sides and 128 opening pairs unless noted, on the already exposed `screen` starts. "Teacher" is Stockfish 19's static score, an offline instrument. Policy H reproduces Simple exactly. Brackets are 95% intervals clustered by opening. Many arms share the same starts, so treat single results as leads.

## Sharing one judgment across the tree

| Player | Teacher calls per turn | Elo |
|---|---:|---:|
| Teacher re-fits the readout to this root, 200 lessons (T200) | 206 | −5 [−42, +31] |
| Same with shuffled lessons, a placebo (Z200) | 209 | −100 [−134, −69] |
| The search's own backed-up scores as lessons (B300) | — | −11 [−43, +21] |
| Teacher at depth ≥4, inherited by all descendants (I4) | 231 | **−51 [−87, −15]** |
| Teacher at depth ≥2, inherited / not (I2, I2g0) | 853 / 915 | +79 [+43, +116] / +72 [+42, +102] |
| A node's own earlier search result, inherited (X3) | — | −215 [−262, −174] |

T200 removed about 30% of the squared error on positions met later in the same search ([locality.py](locality.py)) and gained nothing.

## A strong judge at main nodes

| Correction passed to descendants | 16,384 counts | 65,536 counts, 64 pairs |
|---|---:|---:|
| None | +217 [+180, +260] | +160 [+121, +202] |
| Half | +264 [+228, +305] | **+344 [+284, +427]** |
| All | +211 [+176, +251] | +229 [+177, +292] |

At 65,536 counts, half beat none by 16.4 [11.5, 21.4] percentage points and all by 9.0 [3.4, 14.6] on common starts. At 16,384 the difference from none was 4.3 [−0.7, 9.3]. A gain near one half is what the one-move correlation predicts.

**Every use of the score contributes.** Granting the teacher's score to one kind of decision at a time, nothing inherited: whole-node pruning +70 [+38, +104], futility of single moves +102 [+68, +138], the stored value read by descendants +106 [+74, +140].

**It was no bargain at short budgets.** At the choice study's price of 16 counts per call, main nodes with half inheritance scored −66 [−102, −32] and the teacher everywhere +105 [+70, +143]. That supports the choice study. The deeper result makes the comparison worth repeating at 65,536 counts or more.

## How accurate must the judge be?

Fixed Gaussian noise per position, added to the teacher at main nodes with half inheritance:

| Added noise, sd | Elo |
|---:|---:|
| 0 cp | +264 [+228, +305] |
| 30 cp | +202 [+164, +244] |
| 60 cp | +168 [+132, +208] |
| 120 cp | −35 [−71, −1] |

Independent noise is only a stand-in for a network's error, which is systematic.

## Where the network is taught

The same two shapes, warm-started from 3.6, taught on 3.7 million game positions (the envelope study's networks), on 2.5 million positions from Heracles' own search trees, or on both. All four use Stockfish's static score and the same recalibration of scale and tempo. Each replaces H112 at every evaluation, 256 pairs, equal counts ([where.py](where.py), [why.py](why.py)). Errors are inside 160 unseen trees.

| Network | Error, static | After captures | Quiet positions | Elo |
|---|---:|---:|---:|---:|
| H112 as shipped | 132 | 118 | 106 | — |
| H112, games | 126 | 109 | 98 | −2 [−27, +23] |
| H112, trees | 119 | 118 | 105 | **−92 [−117, −68]** |
| Threats, games | 107 | 105 | 93 | +12 [−12, +35] |
| Threats, trees | 101 | 107 | 94 | −49 [−77, −22] |
| Threats, both | 99 | 104 | 92 | −3 [−25, +20] |

On common starts, trees trailed games by 12.6 [7.9, 17.3] percentage points for H112 and 8.7 [3.4, 14.0] for threats (`match.py --versus`).

- **Why it did not help.** About half the positions in a tree have captures pending. Tree training improved mostly there (135 to 122 cp), where the capture search finds the answer anyway, and barely on quiet positions (106 to 105).
- **Why it hurt so much is unexplained.** Its bonus for having the move varies more between positions (sd 32 cp against 23), as in the earlier N1 failure. That is a suspect, not a finding.
- **No offline number here predicted the loss.** This includes the in-tree error proposed in the interim version of this page as the test for new designs. Use it to reject designs, and games to accept them.

## Correction history, replicated

[replicate.py](replicate.py) runs the audit study's executable unchanged at 98,304 counts on 200 starts it never used: +116 =198 −86, **+26.1 [+4.0, +48.4]**. The original was +59.6 [+25.9, +94.6] on 100. Pooled by precision, about +36 [+17, +55], before its cost on the 68000. That cost is unmeasured. An earlier port of two extra tables took 6.93% more time per count ([C4](../../docs/TRIED_IDEAS.md)), worth about 14 Elo.

## Cheaper evaluations

| Player | Pairs | Elo at equal counts |
|---|---:|---:|
| Stop reading lanes once beta is 2.5 standard errors away, quiescence only (Q25) | 256 | −27 [−49, −5] |
| Same, returning the cautious end of the interval (R25) | 128 | −10 [−39, +20] |
| Same as Q25 with one fixed reading order (F25) | 128 | −38 [−76, −1] |
| Best 96 / 64 lanes for this root stand in for 224 (K96 / K64) | 128 | −23 [−62, +15] / −46 [−83, −11] |
| Leaves use a root-fitted piece-square table, no network (D600) | 128 | −90 [−125, −57] |
| Threat network W5a at main nodes only, half inherited (W1h) | 256 | −4 [−26, +18] |

With the shipped lane pairs reordered per root, 78 to 91 of 224 lanes settle a scout question, against 121 to 137 in the best fixed order ([layout.py](layout.py)). That should save about 14% of total time, near +30 Elo. This is an estimate, never timed. R25 may therefore be a small net gain. Its interval is too wide to say.

## The machine and the tree

- **The network takes about 40% of the time**, 3,312 of 8,285 profiled cycles per count ([budget.py](budget.py), from a late 3.6 candidate, `docs/AGENT_DISCUSSION_EXACT_SPEED.md` entry 77). The envelope model assumed 51%.
- **Families are small.** Nodes failing high search 1.2 moves. Depth-1 nodes failing low search 2.5 ([census.py](census.py)).
- **Wider is not sparser.** Inside one tree H224 needs about twice the lanes of H112 for the same error ([width.py](width.py)).
- **Power.** The envelope arms have 64 pairs and intervals near ±50 Elo. Telling +20 from zero takes 700 to 1,300 ([power.py](power.py)). W5a's +41 on 64 pairs became +6 [−17, +29] on 256.

## Where to begin

1. **Quiet tree positions.** Repeat the training comparison with tree positions where the capture search changes nothing. It is cheap and tests the explanation above. If it works, [`sf-searchtree-bt4`](https://huggingface.co/datasets/xushawn/sf-searchtree-bt4) offers about 120 million such positions per 4 GB file. They come from Stockfish's search, carry a Leela network's value and are licensed ODbL.
2. **A large, slow evaluator.** The target is an error near 60 cp. Neither shape comes close with either kind of training position. At a quarter of the counts Stockfish's score was worth +282, which allows about 59,000 clocks per evaluation, 8.5 times today's network. Nothing over 1.6 times the present time per count has been tried.
3. **What it should compute.** Errors change with nearly every move, and so do attacks and defenses. A candidate is a small state per piece, updated over two or three rounds of table lookups along attack lines, so that "the defender is pinned" can be expressed. Untested. Try it offline first.
4. **Repeat the main-node comparison at depth**, priced, with half inheritance.
5. **Correction history on the 68000.** The nearest thing here to a bankable gain. Time it before anything else is built on it.

## What remains open

- Smaller inheritance at long range was not tried.
- Per-root adaptation in games was tested on the readout only. Offline, piece-square corrections explain about as much ([classes.py](classes.py)).
- The networks saw at most 6.4 million positions here. Far more data could move them.

## Reproduction

`make.py` builds the player and checks policy H against Simple. `match.py --report` recounts every archive in `matches/`. `resume.py` reruns whatever is missing. Offline measurements need `classes.py --collect`, `settled.py`, then `where.py --collect` and `--train`. They also need the readout study's matrices, the envelope study's networks and the Stockfish 19 network. Working files are in the ignored `build/`. Archives named I1, I2 and I4 used `I:1` and so on, now written `I:1:1`.
