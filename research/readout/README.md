# Can a better judgment cost exactly the same during search?

27 December 2026 · [Resources and test plan](plan.md) · [Sampling plan](data-plan.md)

The unchanged H112 readout visits the same addresses on a given position regardless of the numbers stored at those addresses. A single disk can hold a different signed word for each of 112 lanes, two perspectives, eight phases and 128 possible activations. The question is whether the [live experiments](../live/README.md) identify what those numbers should be. This study leaves the release code, disk and test suites intact.

## Physical result

The [minimal disk](../../floppy/README.md) had 693,248 bytes free. Its 458,752-byte evaluation table already exists in RAM. The normal startup constructs it from compressed curve coefficients. A replacement can travel in the disk buffer that is about to become the application heap. [The extra 68000 instructions](install.inc) first install the biases, then call the existing guarded network initializer. That lets the original decoder borrow the beginning of the table for temporary storage and set up all the ordinary parameters. We then copy over the table and release the entire disk buffer. Search uses the existing readout and update instructions.

| Booted image | Free disk (whole sectors) | Free heap | 1 MiB TT, edge and third capture bank | Screen and pilot on JIT and interpreter |
|---|---:|---:|---|---|
| [Unmodified minimal](baseline.json.gz) | 693,248 | 318,978 | yes | 65/65 |
| [Full original table installed](original.json.gz) | 234,496 | 318,922 | yes | 65/65 |
| [Deliberately altered table](demo.json.gz) | 234,496 | 318,922 | yes | 65/65 |

**56 additional resident bytes.** Both Max Plus cores agreed on the opening screen, start-position perft(4) = 197,281, every byte of the installed table, both bias vectors, the 65 static scores, moves, scores, depths and counts against an independent host implementation at 4,096 counts. The panel is the start position plus the live pilot. The altered table raised all eight biases by 128 sixteenths of a cp and selected entries of every seventh lane by four. It changed 65 static values, 64 search records and 15 moves. This guards against an ignored installation passing the identity check.

The replacement host also reproduced **11,972** release iteration traces and submissions at identity. On the emulated 68000 the unmodified [baseline](baseline-suite.json.gz) and [identity installation](original-suite.json.gz) each reproduced the 299 release searches, **20,748,433 counts in 1,393,027 ticks**, with every individual tick count equal. This measures the minimal build at 893.67 counts/s; the released System disk has a different benchmark rate. Altered scores can change *which* positions are reached and the time per count; every candidate needs its own timing. The same reported readiness tick (3,047) in this emulator does not price real mechanical drive latency.

**Bounds.** [model.py](model.py) accepts only signed words. Activations below the assembly skip threshold must contribute zero. It recomputes maximal positive and negative sums at each word addition in the actual [lane schedule](../../heracles/engine/nnue_lanes.h) across all heads. The three original subtotal ranges are [−31,282, 28,131], [−31,972, 31,129] and [−31,058, 31,240]. Table layout reverses the first tile of each dense pair of tiles, packs four words per row and duplicates the saturated end of the curve. The archived table hash checks this rearrangement against live release bytes. No new assumption about the distribution of legal activations is needed for those word additions.

**A separate final-score check.** Adding all lane maxima in the pawn-only bucket could give 31,096 cp even before adding material. That would look like mate. But those maxima cannot occur together. [bounds.py](bounds.py) conditions on both kings' locations in one normalized view and derives the other. For every pawn count, each lane may choose its own best squares, even conflicting with other piece types and with the other view. Now the upper bound is 27,015 including material. For extreme material differences in the last bucket, bound the contribution of each piece code by its best distinct squares and limit the total of surviving pawns and promoted pieces to eight per color. Use the running maximum through the resulting activation bound because an interior entry can exceed the final one. Apply this separately to the negated readout with upward rounding. This is a sufficient pre-export check for the static score. The 68000 adds a further history correction in main search; check margin for that correction as well before deploying a new player.

## Learning data

[The frozen histories](data/manifest.json) came from TWIC 1568–1577. All 5,120 prefixes replayed legally, with distinct eight-ply boards and at most six starts per normalized six-ply group. No group crossed splits or overlapped the live position or match studies. The selected root boards were also checked against the prior 600 turns and 1,200 release starts. An earlier release training sample can overlap later chess positions; these exclusions concern the new study.

| Partition | Turns | Six-ply groups | Neural writes | Sampled | Written in Q | Used in a completed nonauxiliary Q call | Minimum such path range ≤24 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fit | 4,096 | 2,424 | 26,301,194 | 3,286,600 | 2,155,910 | 1,631,020 | 165,832 |
| Validation | 512 | 308 | 3,282,641 | 410,847 | 266,914 | 201,970 | 20,844 |
| Measurement | 512 | 313 | 3,341,486 | 418,111 | 275,088 | 206,199 | 21,250 |

Each search at 16,384 counts was repeated without the observer, matching move, score, depth and count. After recording the two views' activations and material at every sampled write, an independent array calculation reproduced H and H with side reversed exactly on **4,115,558 records**. A record can be reached on a null or exclusion path or in an unfinished attempt. Its activation and score remain available, but only completed nonauxiliary calls qualify for the range and window flags. Every actual request is visible to the observer; only sampled writers have their subsequent uses credited.

The [fit plan](fit-plan.md) asks whether learning **differences within a root** and weighting live tactical decisions can outperform ordinary distillation of static values at the same lookup cost. The implementation uses a sparse [native kernel](gram.c) and [diagonally preconditioned solver](learn.py). On a 68-row synthetic problem I verified multiplication, transposition, the coupled loss and the solution against an independently built dense matrix and direct dual solve. The largest absolute coefficient disagreement was below 2.4 × 10⁻¹⁰.

## First fits: a better number can give a worse comparison

All numbers below are **squared errors in engine cp** on [418,111 measurement writes](data/measure-errors.jsonl.gz); smaller is better. The anchor column uses the prespecified validation target evaluated on measurement: multiply the weight of low-range Q writes by 16, remove 90% of the squared error of the mean White-oriented residual per root. The other two columns use only the 21,250 low-range Q writes and the same base weights. The final column removes the entire White-oriented mean error at each root. It measures differences among those writes. The runs include integer rounding and physically necessary clipping. Each term uses the limited ±128 target as defined in the plan.

| Fit | λ | RMS change | Anchor | Low-range Q | Within-turn low-range Q |
|---|---:|---:|---:|---:|---:|
| H | — | 0 | 5,020 | 5,753 | 3,116 |
| C: phase scale and bias | — | 18.53 | 4,518 | 5,385 | **2,853** |
| Raw: uncalibrated U | 500 | 48.90 | **4,248** | **4,377** | 2,949 |
| U: general | 500 | 37.04 | 4,858 | 4,732 | 3,164 |
| W: window weighted | 5,000 | 36.13 | 4,910 | 4,738 | 3,146 |
| R: range weighted | 5,000 | 35.99 | 4,907 | 4,752 | 3,153 |
| P: shuffled R | 5,000 | 33.55 | 4,875 | 4,779 | 3,143 |
| D: R with within-turn contrasts | 500 | 31.68 | 4,841 | 4,840 | 3,148 |
| A: antisymmetric | 5,000 | 39.25 | 4,965 | 4,685 | 3,152 |

For example, U reduces error on low-range Q by 1,021 [725, 1,318], but **increases** within-turn error there by 47 [6, 89]. Subtracting the two identifies where the benefit went: a reduction of about 1,068 in squared error of a common offset. Even A which changes very little of the tempo can learn large errors common to both players' judgments of a particular board. A common shift is useless for ranking a fixed set of continuations, but could matter in pruning or when comparing against a draw. In this experiment weighting low-range writes lost to uniform fitting on the anchor metric by 49 [33, 66] and to its own shuffled control by 32 [20, 43]. The difference from window weighting was inconclusive. D recovered 67 [52, 81] versus R. These are estimates on held-out families with 313 clusters; each observation remains part of its root. They measure teacher agreement, with no direct conversion to strength.

**Fit limitations.** The solver was stopped at 80 iterations or a relative preconditioned residual of 10⁻⁵. Some solves reached the cap first (largest residual 0.001142). The bias/scale model C was shrunk to five eighths for score safety. Rechecking all eight models against a stricter absolute limit of 28,700 cp left room for the history adjustment and changed no chosen model. Projecting out calibration on fit does not preserve it exactly after quantization, clipping and transfer: on measurement U/W/R/P/D/A changed the largest bucket mean tempo by up to 2.19 cp and the slope on H's nonmaterial board component by up to 0.115. Raw changed those quantities by up to 36.36 cp and 0.154. See [game comparison plan](games-plan.md).

## Does the decision change for the better?

On 512 previously exposed [live development histories](../live/dev-plan.md), 16,384 counts and ordinary memory, the two H controls reproduced every move, score, depth and work count. The eight readouts and two controls proposed 1,057 distinct children, 72 needing new reviews. As before, the independent vote requires two of Patricia, Reckless and Viridithas preferring the same choice by 20 cp on their own scales. All other votes are unresolved. Paired uncertainty uses 284 opening groups. These are grades, not game points.

| Treatment vs H | Changed | SF pp | Independent panel wins/losses |
|---|---:|---:|---:|
| C | 158 | +0.747 [−0.080, +1.575] | 54/34 |
| Raw | 161 | +0.911 [+0.061, +1.761] | 56/43 |
| U | 163 | +0.371 [−0.400, +1.142] | 53/41 |
| W | 162 | +0.778 [+0.149, +1.407] | 52/35 |
| R | 155 | +0.484 [−0.244, +1.211] | 48/34 |
| P | 154 | +0.472 [−0.347, +1.291] | 45/40 |
| D | 161 | +0.009 [−0.702, +0.720] | 47/43 |
| A | 168 | +0.638 [−0.232, +1.508] | 56/42 |
| H at double work | 92 | +0.901 [+0.204, +1.599] | 38/10 |

R vs U, W and P gave +0.113 [−0.612, +0.837], −0.295 [−0.857, +0.268] and +0.012 [−0.736, +0.760] by Stockfish. D vs R was −0.474 [−1.028, +0.079]. No compelling support for the weighting rule here. Raw and double work have almost identical changes in the SF mean, but differ substantially in how often they spoil choices. Raw changed **52** moves on which H and the full teacher agreed, and switched to the full teacher's choice only 46 times. The large number of changed decisions and the experience with calibration make a whole-game comparison particularly important.

## Two learned players on the emulated machine

Using the same disk layout as the identity test, [Raw](raw.json.gz) changed 24/65 pilot moves at 4,096 and [U](U.json.gz) changed 21/65. Each changed 64 static scores. Host, JIT and interpreter agreed on every result, each machine booted with 318,922 bytes free in its heap and used all the usual accelerators. The 299-search timing suite keeps the *same public moves* between searches for all players even when they would choose differently. That makes it a reproducible cost test on the original positions. Host and guest matched all 299 submissions for each player.

| Readout | Different moves / 299 | Counts | Guest ticks | Counts/s |
|---|---:|---:|---:|---:|
| [H on minimal disk](baseline-suite.json.gz) | 0 | 20,748,433 | 1,393,027 | 893.67 |
| [Raw](raw-jit-suite.jsonl.gz) | 83 | 20,750,303 | 1,355,963 | 918.18 |
| [U](U-jit-suite.jsonl.gz) | 76 | 20,750,360 | 1,393,778 | 893.27 |

Raw processed about **2.7% more counts per second** even though the code and lookups at a given evaluation are unchanged. The new values lead the search to different positions and different kinds of work. On `ordinary` alone Raw took 417,324 ticks versus 434,866 originally. The hardware test does not say which work was useful.

## Whole games · 06:20 UTC

The [play-mode identity test](../live/matches/readout-smoke.games.gz) reproduced all 391 turn records when colors were reversed. Each treatment then played the same unaltered H opponent on 256 fresh-to-the-model, color-reversed pairs from `screen`, at 16,384 counts per own move. The 168 six-ply clusters, not the individual games, are the uncertainty units. These openings are now exposed across several experiments.

| Readout | Wins/draws/losses | Score [approx. 95%] |
|---|---:|---:|
| [C](../live/matches/L-C.games.gz) | 165/178/169 | 49.61 [46.25, 52.97] |
| [Raw](../live/matches/L-raw.games.gz) | 168/162/182 | 48.63 [45.30, 51.96] |
| [U](../live/matches/L-U.games.gz) | 179/163/170 | 50.88 [47.29, 54.47] |
| [W](../live/matches/L-W.games.gz) | 153/187/172 | 48.14 [45.22, 51.07] |
| [R](../live/matches/L-R.games.gz) | 156/178/178 | 47.85 [44.60, 51.10] |
| [P](../live/matches/L-P.games.gz) | 168/171/173 | 49.51 [46.23, 52.80] |
| [D](../live/matches/L-D.games.gz) | 165/183/164 | 50.10 [46.94, 53.26] |
| [A](../live/matches/L-A.games.gz) | 170/168/174 | 49.61 [45.96, 53.26] |

**No persuasive improvement.** R minus U was −3.027 [−7.908, +1.853] points, R minus W −0.293 [−4.720, +4.134], R minus P −1.660 [−6.565, +3.244]. D led R by 2.246 [−2.411, +6.903] and A by 1.758 [−3.107, +6.623]. U led Raw by 2.246 [−2.685, +7.177]. Five games (one each with Raw, U, W, R and A) reached the 400-ply draw limit.

The Raw fit and ordinary double work had almost the same *single-turn* estimated Stockfish improvement on development (+0.911 and +0.901). In games their respective scores against H were **48.63% and 73.54%**. This comparison is too far apart for the earlier proxy to select a player reliably here. The panel preferred double work more clearly than the fit. The failure concerns free curves on these particular frozen inputs, teacher and training histories. The machine can load the tables; the additional numbers did not supply sufficiently new information. A plausible next model must distinguish positions the available activations judge similarly for different reasons.

## Reproduction

Use the repository root, Python 3.13, NumPy, python-chess, GCC and GNU `as` targeting `m68k-elf` (`M68K_AS`), and the [floppy test prerequisites](../../floppy/README.md). The assembler used here is GNU 2.40 from [SGDK revision 00ad51fa](https://github.com/Stephane-D/SGDK/blob/00ad51faaf283f06477d1b324a6899a8f5882e55/bin/as.exe), SHA-256 `49fb7f41a35986daea8ea732740e881459cc29ed0f052a5cb6998f1bd6e8f113`. Assembling the ordinary loader and stub reproduced the earlier object code and the baseline disk byte for byte. Binaries and ROMs are excluded.

```sh
python -B research/readout/model.py
python -B research/readout/compile.py
python -B research/readout/image.py baseline
python -B research/readout/image.py original --model research/readout/build/original.lut
python -B research/readout/image.py demo --model research/readout/build/demo.lut
python -B research/readout/guest.py baseline
python -B research/readout/guest.py original --model research/readout/build/original.lut --host-control
python -B research/readout/guest.py demo --model research/readout/build/demo.lut
python -B research/readout/guest.py baseline --suite jit
python -B research/readout/guest.py original --suite jit
```

Disposable models, images, maps and training records go in `build/`. `guest.py --save build/NAME.json.gz` with a fresh destination retains the detailed report. The original minimal disk SHA-256 is `4e9add712c05479f3f1c2716711d26be09b196ede53dbab03f286671a15edc1a`, identity installation `1ab6c29ff1a325eabd6fe30bb354f1b9c9293989a81866f90d20e0d3111ddeba`, deliberate change `b6ed04f78f9743c122534c5e1d5dacd7ddba0ff8a7f28a1128f93b7dd43555ca`.

To regenerate the sampled matrices from the included histories, use the same SF19 source and network as [the live study](../live/live_build.py). The uncompressed matrices are little-endian, about 1.12 GB in total. Checksums and per-search counts are under `data/`. `families.py` is only needed to repeat the original selection in a fresh output directory.

```sh
python -B research/readout/collect.py --build --recreate fit valid measure
python -B research/readout/test_learn.py
python -B research/readout/train.py
python -B research/readout/assess.py --grades
python -B research/readout/test_exports.py raw U
```

`train.py --restore` recovers the exact [frozen integer models](players/) without the training matrices. To rerun the changed timings in clean output directories, use `test_exports.py raw U --pilot --suite`. This fills only the bias and full table in the identity-tested image. `games.py` accepts the model identifiers listed above (`raw` in lower case). Raw disk SHA-256: `71c2e1ae9cca7994e9c49b7c80376ebc5f1a56e7b05c095ca010e61a4390848e`. U: `36593366cfdb599b2808cbc99a9d15f8b04b777add44a9a8339794d6ea9aed11`.
