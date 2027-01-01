# What part of a stronger evaluator is worth buying?

27 December 2026 · Independent review and follow-up · Exploratory

The [boot test](../boot/README.md) left 264 KiB free. That changes which models we can store. What matters during a search is how many bytes the processor must read, update and interpret after each move. I would now give priority to **getting more useful judgments per second of play**, including the possibility of a more expensive judgment that saves enough search.

## What the reviewer's games establish

I recounted the match records with [review.py](review.py). Each comparison used the same first 100 positions in `heracles/match/openings_6ply.fen`, both colors. The opponent was the 3.6 host player at 160,000 counts per move. The first four rows use Heracles' search with Stockfish 19's **static** evaluator in place of Heracles' neural calculation. The bridge uses zero optimism and divides Stockfish's internal score by 3.5. Heracles retains its endgame handling, evaluation cache, shortcuts and search rules.

| Challenger | Counts per move | W/D/L | Score | Self-play Elo [approx. 95%] |
|---|---:|---:|---:|---:|
| Heracles search, Stockfish evaluator | 10,000 | 57/60/83 | 43.50% | −45 [−85, −7] |
| Same | 20,000 | 95/65/40 | 63.75% | +98 [+61, +138] |
| Same | 40,000 | 149/36/15 | 83.50% | +282 [+238, +334] |
| Same | 160,000 | 168/32/0 | 92.00% | +424 [+374, +491] |
| Stockfish search, Heracles evaluator (scale 2.5) | 160,000 | 90/94/16 | 68.50% | +135 [+99, +174] |
| Stockfish search, Heracles evaluator (scale 1.8) | 160,000 | 96/88/16 | 70.00% | +147 [+116, +181] |
| Stockfish search and evaluator | 160,000 | 171/29/0 | 92.75% | +443 [+388, +519] |

**The budget comparison is more useful to me than the largest number.** The hybrid won at one eighth of the count allowance and lost at one sixteenth. This brackets a change of sign in the observations. It does **not** mean that a distilled version can afford eight times the cost. For each approximation we need its own curve of strength versus work and its own measured cost on the Plus. Stockfish's network file here is 98,511,183 bytes.

These are host games with nominal search-entry budgets. Equal counts leave the cost per entry unconstrained. The hybrid players have different calibrations, and changing the evaluator changes which branches get searched. The comparison cannot partition Elo additively between evaluation and search or bound the gains of a new architecture. For perspective, +50 FIDE-equivalent would correspond to about +119 self-play Elo or 66.4% against 3.6 **if** the [project's conversion](../../heracles/review/measurement/v35/speed/final33/plan.md#L24-L28) transfers. I would treat that figure as a forecast to challenge.

The intervals transform the mean opening-pair score plus or minus 1.96 standard errors. They omit model selection, opening choice and implementation differences. In particular, the runner reused UCI processes. The [ordinary host](../../heracles/engine/uci.c#L295-L306) can retain cached evaluations across `ucinewgame`; [Simple](../simple/search.c#L18-L23) clears them. Use fresh processes or matched resets in confirmation.

## Reconsidering the initial hypothesis

The reviewer also tested a version of the [free advice question](../formulation/README.md#what-would-change-my-mind). The sample comprised 600 turns from 433 openings in the release games, with multiple legal moves and a Stockfish screening estimate between 3% and 97%. After Heracles proposed a move, the helper could supply the name of a strong reply, another random legal reply, or a score for the proposed move's child. It could repeat up to three times. A separate Stockfish search at 600,000 nodes graded each proposed move.

| Comparison | Mean change in Stockfish expected score, percentage points [approx. 95%] |
|---|---:|
| Strong reply name versus random other reply | +0.012 [−0.325, +0.349] |
| Child value versus random other reply | +0.686 [+0.186, +1.186] |
| Stockfish evaluator throughout versus ordinary Heracles at 160k | +1.034 [+0.478, +1.589] |
| Ordinary Heracles at 1.28M versus 160k | +0.708 [+0.242, +1.175] |

I paired by turn and grouped uncertainty by starting opening. A reply name affected move ordering; a supplied score could end a branch immediately. The helper used a 200,000-node search and received extra searches, and the grader shares its engine. These differences limit how literally we can interpret the comparison. Still, I would now put more effort into **judging the consequences of a reply** than into supplying its name alone.

For the evaluator swap, 33 turns improved by at least ten percentage points and seven worsened by that much. Those 40 turns accounted for 598.75 of 620.10 summed points of net improvement. The threshold is retrospective. This says nothing yet about recognizing the cases in advance, and summing such differences across a game would double-count opportunities.

## New test: does the tree make better choices?

I used the reviewer's saved scores and features, fitted new trees and reconstructed legal alternatives with [choices.py](choices.py). Of 1,921,321 positions, 1,543,130 were training rows and 378,191 were test rows, split by opening (`line % 5 == 0` for test). This follows the reviewer's split, so these rows have already informed exploration.

For each eligible played move I found distinct sampled alternatives from the **same parent**, checking the complete resulting FEN by legal replay. This produced **113,106 comparisons across 44,927 played moves**. A parent can contribute several comparisons. Alternatives are sampled moves, often much worse than the played move. The dataset omits children in check; the reconstruction also omits castling, promotions and en passant. These are easier choices than competing tournament candidates.

**First judge: Stockfish's static evaluator.** Transform both players' scores with the reviewer's `100 / (1 + 10^(−cp/400))` after scaling and clipping. In each pair prefer the lower opponent score. Loss is the difference in transformed teacher scores when choosing the worse move, half on ties. This scale measures imitation; it has no established conversion to game points. The trees correct phase-calibrated H112 unless marked standalone. H112 is Heracles' 112-neuron network, evaluated from both sides of the board.

| Model | RMS error across test positions | Wrong choice¹ | Mean loss | Loss when capture search raised neither score | Loss when it raised at least one |
|---|---:|---:|---:|---:|---:|
| Heracles static | 12.769 | 26.55% | 1.667 | 0.725 | 2.206 |
| Heracles after capture search | — | 26.21% | 1.890 | 0.725 | 2.556 |
| Heracles with phase calibration | 11.981 | 26.55% | 1.667 | 0.725 | 2.206 |
| 64 leaves: score, phase, material | 11.492 | 26.90% | 1.673 | 0.752 | 2.201 |
| 64 leaves: also largest loose target | 10.571 | 22.78% | 1.042 | 0.759 | 1.204 |
| 64 leaves: all features | 10.196 | 21.89% | 0.912 | 0.672 | 1.050 |
| 4,096 leaves: standalone, all board features | 13.807 | 31.10% | 1.887 | 1.709 | 1.988 |

¹ Half an error for tied predictions, omitting pairs the teacher tied. A loose target here is a piece under attack that is undefended or worth more than its cheapest attacker. The feature approximates material at risk; pins and the rest of the exchange can invalidate it. Building the attack information costs time.

I ran [Simple's quiescence search](../simple/search.c#L101-L157) from each distinct child row with empty tables and a full window. It raised neither child's score in 41,184 comparisons and at least one score in 71,922. The rows above compare the static trees **alongside** this search. No tree has yet been integrated into it. Cold replay also exposed two stale evaluation-cache hits among the children. Replaying all eight original labeling streams identified 39 discrepancies across all rows; I corrected those inputs in memory and verified all compared children's scores against cold evaluation.

Two results stand out. Better calibration cut score error without appreciably improving choices. The full correction tree's improvement in mean loss was 0.053 where neither score rose and 1.156 where at least one rose. Much of the tree's apparent advantage lies in precisely the cases where searching captures can change the answer. The static teacher even penalizes Heracles for looking ahead on average. That calls for a second judge.

## What happens when the teacher gets to think?

Consider [opening 480](disagreements.csv#L338), White to play:

```text
r5k1/p4pp1/2bp3p/3q1n2/8/3Q1N2/PPPB1PPP/4R1K1 w - - 12 24
```

Between `24.Qb3` and `24.Qxf5`, the correction tree and Stockfish's static evaluation prefer taking the knight. Heracles' unsearched score for Black after the capture is −413 cp. After **`24...Qxf5`** the capture search gives Black +490 cp. Stockfish with 50,000 nodes per child estimates Black's expected score as 24.45% after `24.Qb3` and 100% after `24.Qxf5`. A model can get **better at matching its teacher** by learning to reward a queen sacrifice that the teacher immediately rejects when allowed to calculate.

I compared the **64-leaf correction on top of H112** with **H112 followed by capture search**. On strict disagreements, I sampled one pair per eligible held-out opening separately in each group (seed 20261227). I gave each child a fresh Stockfish 19 search, one thread, 16 MiB hash and a 50,000-node limit. The grade is expected score from its reported win/draw/loss probabilities. A tie can mean both positions have saturated the score scale.

| Capture search | Disagreements | Static judge: tree / tie / captures | Searched judge: tree / tie / captures | Mean searched advantage of the tree, percentage points |
|---|---:|---:|---:|---:|
| Raised neither | 3,301 | 117 / 1 / 122 | 53 / 125 / 62 | −0.79 ± 2.78 |
| Raised at least one | 19,136 | 151 / 2 / 87 | **14 / 88 / 138** | **−22.06 ± 3.60** |

The counts concern 240 sampled choices per row. Uncertainty is ±1.96 standard errors across openings. Static and searched grades have different scales; compare their preferences. This test selects disagreements, so the effect size cannot be applied to all turns. It also favors the selection process that produced the played moves. In the second row capture search chose the played move 214 times; the tree chose a capture against a noncapture 154 times.

**Control for the played move.** I repeated the test on 111,627 comparisons between two sampled alternatives, excluding the actual move from both sides. I kept the fitted models, eligibility rules and sampling procedure the same. The reversal persisted:

| Capture search | Disagreements | Sampled | Static judge: tree / tie / captures | Searched judge: tree / tie / captures | Mean searched advantage of the tree, percentage points |
|---|---:|---:|---:|---:|---:|
| Raised neither | 1,997 | 232 | 122 / 2 / 108 | 37 / 157 / 38 | +0.58 ± 2.25 |
| Raised at least one | 31,237 | 240 | 166 / 0 / 74 | **14 / 119 / 107** | **−14.19 ± 3.21** |

Both samples draw on the same openings. The control addresses the advantage of including a move selected by an engine. It still includes many implausible alternatives. A deployed evaluator would operate inside the search, often comparing much stronger candidates. These tests give a reason to question the *teacher target* for such decisions; they cannot tell us how a tree would play inside the engine.

## Implications for the next investigation

The +424 result and the queen example fit together. The successful hybrid **kept Heracles' capture search**. Stockfish's static score can be valuable *inside* a procedure that resolves exchanges, even when copying that score to decide whether to make a capture is a poor idea. The [3.6 training recipe](../../heracles/review/measurement/v35/speed/net/plan-net2.md) already uses labels from teacher searches. The [x1 selection](../../heracles/review/measurement/v35/speed/relaxed/plan-R8.md#L24-L31) increased Stockfish's weight in the middlegame on the split labels. Copying the raw network, distilling searched scores and learning when to spend more time are three separate experiments.

**The previous two-width experiment.** [Split-Q](../../heracles/review/measurement/architecture/split_q/README.md) used a jointly trained fast subset and the full network. It assigned *every* quiescence request to the fast subset. At 98,304 counts, [64/112](../../heracles/review/measurement/v35/s15_splitq/splitq_64_112_wf25_s1_summary.json) and [80/144](../../heracles/review/measurement/v35/s15_splitq/splitq_80_144_wf25_s1_summary.json) lost about 26 Elo each against always using the full head of the same model. A separate equal-output 64/112 timing fixture saved only 2.86% of total time. Quiescence often has to judge the position that decides the whole line. Its location in the program was a poor reason to economize.

I would try to answer two questions before committing the extra disk space:

1. **Where is expensive evaluation worth paying for?** Start with 3.6's present quality everywhere. In a host experiment, allow a stronger evaluator on a fraction of requests. Compare selective use with random use at the same *total cost*, each evaluator used alone, and spending the extra time on ordinary search. Record both the cases fixed and those spoiled. Vary the fraction to find how concentrated the gain is. Control the score scale, cache identity, delayed accumulator updates and how switching affects later pruning. A rule that can see the expensive result before deciding to buy it is useful only for estimating opportunity.
2. **Can more storage buy better judgments with little extra work per move?** One possibility is to train several sets of weights sharing the same active width. Choose a set by a stable property, such as king placement. The cost to measure is how often moves change that property and force reconstruction. The [earlier king-bucket trials](../../docs/TRIED_IDEAS.md#L1005-L1018) also reduced active width from 112 to 80. Another possibility is to learn a small correction for a distinction that remains important *after* the cheap tactical work. Compare both with a single network of equal active width, trained on the same data.

Collect those examples where the player actually uses a score: a potential cutoff, an unresolved choice between two credible moves, or a position where captures have run out. Try teaching the difference between the alternatives after search. Keep a separate check on absolute score calibration, because the search uses margins. Include ordinary positions to price the cost of looking for exceptions. A tree could be useful for deciding **which calculation to perform** even if it is weak at giving the final score.

### One concrete way to spend the space, untested

A copy of the current [compressed input array](../../heracles/engine/nnue_data_v33.h#L7) costs 61,652 bytes. Its [expanded weights](../../heracles/engine/nnue.c#L43-L46) cost `12 × 64 × 112 × 2 = 168 KiB`. Three extra sets at those sizes would occupy 184,956 disk bytes and 504 KiB of RAM, before overhead. That would consume almost all the memory from halving the transposition table. It also overlooks the [precomputed move differences](../../heracles/engine/nnue.c#L900-L956) that make the existing player fast.

There is a simple constraint on sharing those differences. If two contexts use the same cached update for a piece moving from square `s` to `t`, then

```text
W₁(t) − W₁(s) = W₂(t) − W₂(s)   ⇒   W₁(t) − W₂(t) = W₁(s) − W₂(s).
```

Along any connected set of such moves the difference between the two weight arrays is constant. We cannot give the piece a new square preference within that set while using exactly the same updates everywhere.

**Try specializing just the pawn rows by king location.** Keep the other ten piece codes and the output shared. Four king regions per perspective would require three extra copies of just two piece codes: **84 KiB expanded**. Only one row per pawn is active in each perspective. A knight move could use the same cached difference in every region. A pawn move or a pawn being captured would need the appropriate row, and a king crossing a region boundary would require updating that perspective's pawn contributions. Measure those costs, including capture-cache invalidation and any lost fast paths. A starting comparison would train this against a single set of rows at identical active width, data and search settings. If the extra capacity buys too little even at equal counts, reconsider which interactions deserve storage.

None of these results establishes a faster evaluator or a playing-strength gain on the Plus. The test of a proposed player remains a fresh, equal-clock match.

## Reproduction

The [first sample](disagreements.csv) and [control](unplayed.csv) are self-contained. Each row has the opening line number, whether quiescence raised either score, the parent FEN and two legal moves. For each child it gives Heracles' static score `h`, its quiescence score `q`, the corrected prediction `tree` on the transformed scale, and Stockfish's raw static score `sf` in internal units. All scores are from the opponent's point of view. Move 1 is the played move in the first sample only. To repeat the second grading from the repository root, use Python with `chess` and your Stockfish 19 UCI executable:

```sh
python -B research/evaluation/grade.py PATH_TO_STOCKFISH_19
python -B research/evaluation/grade.py PATH_TO_STOCKFISH_19 --sample research/evaluation/unplayed.csv
```

The test used `chess` 1.11.2 and Stockfish 19 for Windows (SHA-256 `45bc8e4969147db9c2eb533810637994619bff0eacc81ccfd9854394901bcbd0`). [grade.py](grade.py) checks the disagreement and plays the moves before grading each child. FENs omit earlier repetition history. No Stockfish binary or network is included here.

**Local source data.** The reviewer's `heracles/build/ceiling/` is an ignored build directory. Recounting the original games requires `work/out/{main1,q1,errors}.jsonl`. Recreating the tree fits and samples requires `tree/names.txt`, `tree/part0` through `part7` (`.npz` and `.fen`), GCC, NumPy and LightGBM. These large inputs are absent from a clean checkout. The data generator is `tree/gen.py` and the attack features are defined in `tree/feat.c`. [captures.c](captures.c) uses the existing Simple search directly; [choices.py](choices.py) compiles it into a temporary directory.

```sh
python -B research/evaluation/review.py
python -B research/evaluation/choices.py --sample replay.csv
python -B research/evaluation/choices.py --unplayed --sample control.csv
python -B research/evaluation/grade.py PATH_TO_STOCKFISH_19 --sample replay.csv
```

Tested with Python 3.13.3, NumPy 2.3.2 and LightGBM 4.7.0 (the local installation is under `heracles/build/ceiling/dl/lgbm`). The fit uses one regression tree per model and the reviewer's phase calibration grid. The selection is deterministic given the data and fitted trees. All openings here have been used for exploration.
