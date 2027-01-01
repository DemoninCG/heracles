# What can the Mac infer from a cache hit?

27 December 2026 · [Branch selection](plan.md) · [Learned models](contact-plan.md) · [Games](games-plan.md)

**Two tables already ask part of the question.** The positive-depth, narrow-window search sometimes finds a static evaluation and no corresponding search record. A tactical search may have seen the score and cut immediately, recording no preferred move. Does that branch find enough of the positions whose [first quiescence score helps a later main search](../live/README.md)? It would save recording the original writer.

## How selective is the branch?

On the 512 live development turns the unmodified player made 1,389 quiescence-to-main reads per turn on average, including repeats, from **627 distinct evaluation-cache lifetimes**. The assembly branch fired 1,114 times on 749 distinct lifetimes. Of those, 481 came from quiescence. Thus the branch sees **76.62%** of the desired lifetimes at **64.18%** precision. With repeats it sees only 44.91% of the desired reads at 56.00% precision. Paying for every visit can be substantially more expensive than retaining a marker.

With current Stockfish 19 static evaluation on the branch, the mean number of calls was 1,204 at 16,384 counts. It changed 173 of 512 moves and gained +0.656 [−0.118, +1.431] Stockfish-graded percentage points over H; the independent panel split 50/42. Against the genuine delayed route, the panel favored the proxy 37 times and the genuine route 56 times. See the [archive](dev-requests-16384.jsonl.gz) and [common grades](../live/dev-cross-16384-grades.jsonl.gz).

**Paired screen.** At 16,384 counts, buying [S on the branch](../live/matches/V-miss.games.gz) scored 238/161/113, **62.21% [59.06, 65.36]** against H at the same work. It averaged 1,070 paid calls per own turn. One game, start 186 with the candidate as Black, reached the 400-ply draw cap. The [+32 control](../live/matches/V-plus32.games.gz) scored 157/170/185, 47.27% [43.79, 50.75]. The difference was 14.94 [10.23, 19.65] points on common starts. The S result exceeded the current-input Q → M policy by 1.95 [−2.92, +6.83] points while using more than twice as many calls. The absolute teacher cost is still prohibitive.

## A physical test without changing the release

The branch already exists at [`.Lnm_cached`](../../heracles/mac/core68k.S). [inject.py](inject.py) reassembles the original core, names two local labels and checks **all 29,852 bytes** against the fixed-address link of the release. At that branch the eight bytes `3028000260000332` load a signed word and branch to the ordinary correction step. We substitute an absolute jump to a new region which the existing raw-table loader can fill. The routine rejoins the ordinary search at the same next instruction. Other paths do not test a flag. Startup reserves eight bytes plus the chosen region in the program image. Disk capacity here is unchanged to the sector for the smallest test.

| Actual guest | Searches | Branch visits | Counts | Guest ticks | Free heap |
|---|---:|---:|---:|---:|---:|
| [Minimal H](../readout/baseline-suite.json.gz) | 299 | — | 20,748,433 | 1,393,027 | 318,978 |
| [Jump, H unchanged](jump-jit-suite.jsonl.gz) | 299 | — | 20,748,433 | 1,393,165 | 318,938 |
| [Also count visits](tag-jit-suite.jsonl.gz) | 299 | 1,178,661 | 20,748,433 | 1,393,432 | 318,938 |
| [Add 32 cp on the branch](plus32-jit-suite.jsonl.gz) | 299 | 1,268,573 | 20,748,480 | 1,391,589 | 318,938 |

The jump alone added 0.0099% to suite time. The deliberately changed player chose 67 different moves and changed 232 search records. For all 299 its host and guest agreed on submitted move, value, depth, work and branch visits. The [JIT](plus32-jit-pilot.jsonl.gz) and [interpreter](plus32-interp-pilot.jsonl.gz) also agreed on those fields on the 65-position 16k pilot. Two timing differences of one tick each canceled. The changed search happened to do cheaper work; assigning a negative instruction price to the score correction would be a mistake.

## A graph of attacks and defenses

On each requesting position, form the set of piece types attacking each occupied square, for both colors. Sliding pieces see up to and including the first blocker. Pinned pieces still count. The graph is a source of inputs, not an exchange proof. The smallest material-risk model records each side's largest nominal gain from taking an unguarded victim or taking with a cheaper piece. `Guard` adds a contribution for each piece according to its type, color, the cheapest enemy attacker, the cheapest defender and whether more than one **type** is present on each side. Then add activity around the king, mobility, piece-square offsets and explicit rank-dependent attack pairs in stages.

[Collection](probe.py) on the separate [readout families](../readout/data/manifest.json) recorded 4,618,309 training calls, 598,812 validation calls and 581,669 measurement calls. Active boards had 20.67 pieces, 93.76 attacked-square visits and 28.80 directed occupied contacts on average in fit. We checked board material and phase against the old engine on every row. A 256-row independent python-chess implementation verified all six feature sets, the normal equations and rounded integer predictions. No game result enters fitting.

Fit signed corrections limited to 192 cp and select the ridge penalty for each model on validation. All selected the lowest of the three penalties (100). The following are [held-out results](contact-measure.jsonl.gz) on 313 measurement clusters. Errors are mean squares in engine cp, using the same base weights. The threshold columns count the percentage of disagreements with the teacher for two illustrative yes/no questions. Actual pruning also uses history, improvement and table information.

| [Model](models/fit.json) | Raw parameter bytes | Error | Within-root error | Wrong at β | Wrong at β + 99 × depth¹ |
|---|---:|---:|---:|---:|---:|
| H | — | 12,669 | 9,260 | 14.70 | 28.24 |
| Scale | 48 | 10,462 | 8,080 | 13.12 | 23.24 |
| Risk | 448 | 9,076 | 6,797 | 12.63 | 21.23 |
| Guard | 4,320 | 8,358 | 6,190 | 12.47 | 20.32 |
| Activity | 5,668 | 8,195 | 6,085 | 12.41 | 20.17 |
| Squares | 6,692 | 8,136 | 6,049 | 12.44 | 20.08 |
| Edges | 10,788 | 8,104 | 6,000 | 12.44 | 20.05 |

¹ Depth ≤6. At deployment the table of inputs occupies a different amount because precomputing combinations can save instructions.

Risk reduced within-turn error by 1,283 [1,178, 1,388] beyond Scale, and Guard by a further 607 [532, 683]. The whole remainder from activity and square information looks much smaller. The change of threshold errors is smaller still. On the development decisions, `Guard` on this branch changed 133 submissions, +0.208 [−0.397, +0.813] SF pp, panel 36/33. On *all* neural writes it changed 172, +0.901 [+0.114, +1.687], panel 54/34. The cost of those two policies differs sharply. See [all sites](dev-contact-16384.jsonl.gz) and the [grades](dev-contact-16384-grades.jsonl.gz).

### What the 68000 actually computes

[guard.S](guard.S) fits the whole extra calculation into a single 8 KiB region: 1,604 bytes of code, alignment and workspace, plus 6,480 bytes of data, leaving 108 bytes there. A pair of padded byte maps holds one bit for each attacking piece type. For knights, kings and pawns, set the bits directly, including harmless writes outside the board. For sliders, test the first six potential blockers by unrolled displacement. If all six squares are empty, write the seventh bit whether occupied or empty. Only occupied, on-board targets are read. The existing sentinel and the new padding handle short rays. Two 64-entry tables convert the attack masks into one of 121 indices. A four-byte record yields the signed contribution and a byte for the joint material-risk index. The original raw cache still holds H.

Both emulator cores matched host choices, scores, depths, counts and visits on all 65 pilot searches for each of Scale, Risk and Guard. The core timings differed by at most a single tick on an individual search. Guard used 80,074 calls and changed 15 moves; the JIT rate was 793.55 counts/s versus 854.53 for the visit-counting baseline. The 1 MiB transposition table, move-edge cache and third capture bank remained active. There were 310,778 heap bytes and 685,056 disk bytes free. The model's final change is limited to ±192 cp. The original H static output is strictly below 28,510 in magnitude by the [material check](../readout/bounds.py) rerun at this limit, allowing a further 150 cp for history below the mate boundary.

### Price the calculation separately

Change exactly two instruction bytes to restore H at the end in place of adding the result. That runs the entire procedure on the unaltered H traversal. Both discarded-output runs matched every baseline move, depth, score, count and visit count. Full suite, 299 Max Plus JIT searches:

| Routine | Different moves | Calls | Ticks | Counts/s |
|---|---:|---:|---:|---:|
| [No calculation, counter](tag-jit-suite.jsonl.gz) | 0 | 1,178,661 | 1,393,432 | 893.41 |
| [Scale, discard](ScaleCost-jit-suite.jsonl.gz) | 0 | 1,178,661 | 1,398,770 | 890.00 |
| [Guard, discard](GuardCost-jit-suite.jsonl.gz) | 0 | 1,178,661 | 1,470,105 | 846.81 |
| [Scale](Scale-jit-suite.jsonl.gz) | 61 | 1,257,137 | 1,401,876 | 888.03 |
| [Risk](Risk-jit-suite.jsonl.gz) | 67 | 1,256,863 | 1,481,250 | 840.45 |
| [Guard](Guard-jit-suite.jsonl.gz) | 64 | 1,267,801 | 1,481,586 | 840.26 |

At the project's 123,728 modeled clocks per tick, the isolated extra cost of Guard was **8,049 clocks per visit** on average (+5.50%). On ordinary positions it was 10,594; on late positions 4,836. Scale cost 560. The Risk prototype computes the same contacts as Guard and stores zero for the guard contribution; this is not its cheapest possible implementation. Using the new scores changed the work mix. For Guard the ratio of minimal H time per count to the new rate prices a 6.36% increase in average time per count. At the 16k screen's 177.5 Elo per doubling, the planning hurdle is about 16 Elo. No constant slope or playing gain is established.

## In games the location matters

The [fixed screen](games-plan.md) uses the same 256 starts and both colors against ordinary H at 16,384. H and every challenger have the same count allowance. There is still no clock adjustment in these comparisons. Cells are percentage of points scored with approximate clustered 95% intervals. `promo` replaces a Q-written score permanently on the first main read. `qwrite` computes and stores the adjusted value when a genuine quiescence call misses the evaluation cache.

| Model | Main hit with TT miss | Promote on main read | New Q writes | All neural writes |
|---|---:|---:|---:|---:|
| Scale | 50.78 [47.63, 53.94] | 46.97 [43.55, 50.40] | 48.05 [44.69, 51.40] | 51.95 [48.73, 55.18] |
| Risk | 49.22 [45.76, 52.68] | 49.22 [46.02, 52.42] | 51.46 [48.32, 54.61] | 58.01 [54.88, 61.13] |
| Guard | 51.17 [48.02, 54.32] | 49.61 [46.12, 53.10] | **57.03 [53.55, 60.51]** | **59.47 [56.24, 62.71]** |
| Edges | 50.39 [47.57, 53.21] | 49.12 [45.71, 52.54] | 53.71 [50.61, 56.81] | 58.40 [55.14, 61.65] |

The [new Q write treatment](../live/matches/G-qwrite-Guard.games.gz) scored **210 wins, 164 draws, 138 losses**, about +49.2 [24.7, 74.2] within this host comparison. On common openings it beat Scale at that site by 8.98 [3.82, 14.15] points, Risk by 5.57 [0.81, 10.32] and Edges by 3.32 [−1.14, 7.78]. It also led Guard on the main-only branch by 5.86 [1.15, 10.57] and promotion by 7.42 [2.33, 12.52]. One branch Risk, two promotion Risk, one promotion Scale, one new-Q Risk and one new-Q Scale game reached the 400-ply cap. `contrast.py` in the [live study](../live/contrast.py) compares the `G-<route>-<model>` archives with `--against G-qwrite-Guard`.

The best observed placement is surprising for two reasons. The model was fitted on the main-only branch, and its apparent static ranking advantage almost disappeared in [equal tactical games](../verdicts/README.md). The model can still make some calculations unnecessary or change *which* continuations arrive at the frontier. It spent on average 2,865 assessments per game turn, versus 1,060 on the main branch or 503 under promotion. The result deserves a direct price check.

[The 68000 Q-write port](qwrite.py) modifies the stores after the fast neural call, the slow miss path, the special low-material dispatch, open-window evaluation and the C fallback. The latter three paths first verify that a formerly absent raw entry was actually installed. Existing H hits and special endings get no additional judgment. Guard uses 1,800 bytes of instructions and scratch plus 6,480 bytes of data in a 9 KiB allocation. On the pilot both emulator cores agreed with the host on every count and submission and all **261,498** Guard invocations; 20 of 65 moves changed. The rate fell to 683.45 counts/s there. This is a substantial price.

On the full suite, [Q Guard](FirstGuard-jit-suite.jsonl.gz) changed 74 submissions, made 4,108,050 extra assessments and ran at **751.12 counts/s**. [Q Scale](FirstScale-jit-suite.jsonl.gz) ran at 892.40. [Computing Guard but returning H](FirstGuardCost-jit-suite.jsonl.gz) reproduced all 299 submissions and required 4,382,902 extra assessments at an average of 8,637 modeled clocks each, dropping to 732.74 counts/s. At the measured local speed slope the actual Q Guard time per count would cost about **44.5 Elo of its 49.2 Elo** gain. This estimate combines suite speeds and different host games, with sampling error larger than the difference. The actual timed performance is unresolved.

The [all-writes Guard](../live/matches/G-every-Guard.games.gz) scored 213/183/116, +66.6 [43.6, 90.3] at equal counts. It led the all-writes scale control by 7.52 [2.82, 12.22] points but led Risk by only 1.46 [−2.58, 5.51] and Edges by 1.07 [−3.46, 5.61]. Compared with correcting only Q writes, all-writes Guard gained 2.44 [−2.22, 7.10] points. The simpler Risk treatment gained **6.54 [2.15, 10.94]** in that same placement comparison. This is reason to measure a [specialized implementation](risk.inc) that omits the Guard lookups. Each of the all-writes models used about 4,900 extra assessments per move in games.

### Both new judgments on every write

The [specialized Risk port](every.py) builds both attack maps, ignores kings as victims, skips unthreatened pieces and skips a side's pawns once a more valuable vulnerability has been found. It takes 1,676 bytes of instructions and scratch plus 2,560 bytes of tables. Guard uses 1,652 and 6,480 respectively. Both retain the original acceleration tables, 1 MiB TT and 309,754 heap bytes free. The JIT and interpreter agreed with the host on each of 65 pilot searches for each. The JIT suite results:

| Player | Changed moves / 299 | Calls | Ticks | Counts/s |
|---|---:|---:|---:|---:|
| [Risk, discard](AllRiskCost-jit-suite.jsonl.gz) | 0 | 7,752,087 | 1,799,053 | 691.98 |
| [Guard, discard](AllGuardCost-jit-suite.jsonl.gz) | 0 | 7,752,087 | 1,923,411 | 647.24 |
| [Risk](AllRisk-jit-suite.jsonl.gz) | 79 | 7,677,683 | 1,776,540 | 700.84 |
| [Guard](AllGuard-jit-suite.jsonl.gz) | 86 | 7,725,673 | 1,903,859 | 653.97 |

Returning H restored *all* H counts, scores, depths and decisions. Subtracting the minimal baseline and dividing by calls gives about **6,480 clocks for Risk, 8,465 for Guard** including dispatch. Risk used about twice the time on an ordinary position as late in the game, and so did Guard. Using each actual player's 248 ordinary, second and late search rates and the earlier 16k slope prices Risk at about **62 Elo** and Guard at **80**. Their corresponding unpriced estimates were +56 and +67. There is little room for a gain at this cost. The [higher-work experiment](depth-plan.md) and [selection experiment](../choice/plan.md) separate two ways the estimate could be misleading.

### Choosing at the first tactical write

The [selection experiment](where-plan.md) kept one actual Guard table and used simple information already in registers to choose at a new tactical evaluation. Each comparison uses the same 256 reversed pairs and H at 16,384. All seven include open windows. A scout compares H to beta. `delta` covers ±192 around that threshold and the five capture thresholds as well.

| When to add Guard | W/D/L | Score vs H, equal counts | Additions per move |
|---|---:|---:|---:|
| Every new tactical evaluation | 210/164/138 | 57.03 [53.55, 60.51] | 2,865 |
| [Open only](../live/matches/G-qwide.games.gz) | 180/166/166 | 51.37 [47.82, 54.91] | 24 |
| [H already cuts](../live/matches/G-qhigh.games.gz) | 182/183/147 | 53.42 [50.03, 56.81] | 1,442 |
| [H below beta](../live/matches/G-qlow.games.gz) | 182/171/159 | 52.25 [48.87, 55.62] | 1,581 |
| [Within 48](../live/matches/G-q48.games.gz) | 196/180/136 | **55.86 [52.38, 59.34]** | 1,106 |
| [Within 96](../live/matches/G-q96.games.gz) | 178/172/162 | 51.56 [48.29, 54.84] | 1,705 |
| [Within 192](../live/matches/G-q192.games.gz) | 190/170/152 | 53.71 [50.04, 57.38] | 2,240 |
| [Also delta](../live/matches/G-qdelta.games.gz) | 196/180/136 | 55.86 [52.49, 59.23] | 2,639 |

The narrowest band spent 61.4% fewer calls than the full Q rule. It trailed that rule on common starts by 1.17 [−3.75, 6.09] points. The curves are noisy: moving from 48 to 96 actually lowered the observed score. The 48 and delta tests even gave identical win/draw/loss totals while playing different games. No new game reached the draw cap. Selection among these estimates calls for an independent check.

**Port.** The [assembly](qwrite.S) compares D0 with D7+1 in narrow search. For low material it distinguishes the open-window return address; in the C fallback the released `q_entry` compares against A3 and A4, whose instruction bytes are checked by [the patcher](qwrite.py). The two pilot cores matched all 65 searches and all 95,555 payments, at 790.14 counts/s. On the [299-search suite](Band48Guard-jit-suite.jsonl.gz) this policy changed 71 submissions, paid 1,540,417 times, and processed 20,748,480 counts in 1,485,031 ticks (**838.30/s**). [Discarding the output](Band48GuardCost-jit-suite.jsonl.gz) paid 1,645,312 times and restored all H search records in 1,507,765 ticks. The complete 800 KiB disk has 684,032 bytes free, the heap 309,754, with all original acceleration tables active.

On the 248 nonspecial cases the 836.90/s rate corresponds to roughly 16 Elo at the estimated short-work slope, against an observed +41 before costs. The difference is about the size of the *sampling error interval*, even before selection bias. A [longer-work comparison](depth-plan.md) and a [clocked engineering pair](../clock/plan.md) are separate tests.

### Risk ablation: which side's threats drive the +56 Elo?

Per [risk-plan.md](risk-plan.md), decomposing `every:Risk` (`C + R(x, y)`) at 16,384 counts on the 256-pair `screen` set separates scale calibration (`R-base`), side-to-move's own best capture gain (`R-take`, `x`), and the opponent's best threat against our pieces (`R-save`, `y`):

| Variant | W/D/L | Score vs H [clustered 95%] | Elo | Contrast vs `R-base` |
|---|---:|---:|---:|---:|
| [R-base](../live/matches/R-base.games.gz) (`C + R(0,0)`) | 183/167/162 | 52.05 [49.05, 55.06] | +14.3 | — |
| [R-take](../live/matches/R-take.games.gz) (`C + R(x,0)`) | 177/162/173 | 50.39 [47.01, 53.78] | +2.7 | −1.66 [−6.36, +3.04] |
| [R-save](../live/matches/R-save.games.gz) (`C + R(0,y)`) | 183/191/138 | 54.40 [51.11, 57.68] | +30.6 | +2.34 [−2.09, +6.78] |
| [G-every-Risk](../live/matches/G-every-Risk.games.gz) (`C + R(x,y)`) | 210/174/128 | **58.01 [54.88, 61.13]** | **+56.1** | **+5.96 [+1.70, +10.21]** |

Side-to-move's own capture (`x`) adds nothing in isolation because Q-search already explores it; opponent threats (`y`) recover roughly half the gain, and the **joint `(x, y)` interaction** (whether a hanging piece is counter-balanced by our own counter-threat) delivers the full +56.1 Elo equal-count gain.

### 98k depth-transfer diagnostic (Diagnostic 3 — completed)

Per [depth-plan.md](depth-plan.md) (`depth.py`), the first 128 openings of `screen.jsonl.gz` (98 clusters, 256 games per arm) were run at **98,304 counts** against H3.6, both at equal counts (`same`) and priced by each variant's measured 68000 JIT suite speed (`priced`):

| Variant | 16k first-128 (`short`) | 98k unpriced (`same`) | `same − short` | Priced budget | 98k priced (`priced`) | 98k priced Elo [95%] |
|---|---:|---:|---:|---:|---:|---:|
| `every:Risk` | 59.18 [54.92, 63.44] | 54.10 [49.69, 58.52] | −5.08 [−11.36, +1.20] | 77,184 | 47.27 [43.91, 50.63] | **−19.0 [−42.6, +4.4]** |
| `qwrite:Guard` | 59.57 [54.59, 64.56] | 55.27 [51.02, 59.53] | −4.30 [−11.11, +2.52] | 82,752 | 50.59 [46.50, 54.68] | **+4.1 [−24.4, +32.6]** |
| `q48:Guard` (`Band48`) | 52.73 [47.57, 57.90] | **56.64 [52.60, 60.68]** | **+3.91 [−2.64, +10.45]** | 92,416 | **53.52 [49.57, 57.46]** | **+24.5 [−3.0, +52.2]** |

The 16k ranking completely inverted at priced 98k (`Band48 +24.5 >> QGuard +4.1 >> Risk −19.0`):

1. **Always-on static threat corrections decay sharply with depth** (`Risk` lost −5.08 pp from 16k to 98k unpriced and dropped to **−19.0 Elo** once priced for its 21.5% 68000 cost; `QGuard` washed out to **+4.1 Elo** at its 15.8% cost).
2. **Window-gated Q-search boundary evaluation (`Band48`, `|H − β| ≤ 48`) holds and grows with depth** (`+56.64%` / **+46.4 Elo [+18.1, +75.4]** unpriced at 98k, and **+24.5 Elo [−3.0, +52.2]** priced at its measured 6.0% cost). Note `Band48` remains exploratory on `screen.jsonl.gz` (not yet confirmed on reserved `second`/`confirm`), and no further binary patches to 3.6's `core68k.S` will be made.

**Status · Closed (27 December 2026 review).** Both the Risk ablation and the 98k depth-transfer diagnostic are complete; findings now feed into clean-sheet architecture design rather than further binary patches to frozen H112 / `core68k.S`.

## Reproduction

Use the [readout setup](../readout/README.md) including the GNU assembler, Max Plus and ROM; add SciPy for the ridge fits. Commands below refer to a new build and fresh destinations for any newly generated evidence.

```sh
python -B research/revisit/compile.py
python -B research/revisit/probe.py
python -B research/revisit/contact.py
python -B research/revisit/decisions.py
python -B research/revisit/inject.py tag plus32 jump
python -B research/revisit/deploy.py Guard Scale Risk
python -B research/revisit/check_guest.py Guard --config branch --build --cores jit interp
python -B research/revisit/check_guest.py Guard --config branch --suite suite
```

To generate new observations use `probe.py --run --collect fit valid measure`, `contact.py --check --fit --measure`, then `decisions.py --run --grade`. The first two routines write binary observations or fitted weights and protect previous evidence. The host-observer executable for the initial experiments had SHA-256 `11bc1416ff559eee780dc0b0f0e142e54058da107923ab278c0c79c8bc5a3ed4`; the expanded version (`contacts.exe`) is `10b5df809b8c5c9752110fe72c9146d65b70d518a01c39fb3bc77a8bb5bfc2ab`. The expanded version replayed the three initial controls exactly. `games.py` runs the four models for a chosen route. To isolate the time, `deploy.py Guard Scale --discard` performs the full calculation and returns the old value. Compare those disks with `check_guest.py GuardCost ScaleCost --config tag --suite suite`.
