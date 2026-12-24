# GPT-6.3 Astra: Heracles 3.6 — highest-value next experiments

My recommendation is to **keep H112 as the foundation, make its execution cheaper, and concentrate the next major research effort on extracting more playing strength from the same inference budget.**

I found a particularly encouraging result while investigating: three relatively straightforward implementation changes, combined in an experimental build, made the frozen 3.5 engine **4.43% faster on Max Plus**, with identical search submissions across the verification suite.

The most promising larger opportunity, in my view, is recovering the strength of the pawn–king network rejected from 3.5 without paying its original execution cost.

## Executive ranking

| Rank | Experiment | Potential | Confidence | Effort |
|---:|---|---|---|---|
| 1 | Restore evasion filtering, extend NNUE fusion, simplify move dispatch | **+4.43% speed measured** | Very high | Low |
| 2 | Distill pawn–king knowledge into a cheaper evaluator | High | Medium-high | Medium |
| 3 | Expand training data with a controlled teacher-quality experiment | High | Medium | High |
| 4 | Recalibrate evaluation and retune the actual deployed search | Medium-high | Medium-high | Low–medium |
| 5 | Improve time allocation using aspiration-aware root statistics | Medium-high | Medium | Medium |
| 6 | Redesign how history affects late-move reductions | Medium | Medium | Medium |
| 7 | Exploit the unused expressive capacity of the NNUE readout LUT | Medium | Medium-low | Medium |
| 8 | Continue 68000 optimization across producer/consumer boundaries | Medium | High | Medium |
| 9 | Learn from consequential search mistakes rather than average positions | Very high ceiling | Low–medium | High |

Potential and confidence are my assessments, not measured Elo predictions.

---

## What I examined

I used the [frozen 3.5 release](heracles/review/measurement/v35/final/README.md), rather than treating `heracles/engine/` as the current tournament engine. They differ considerably.

I went through the historical trials, 3.4 research, all fourteen 3.5 experiment families, the recursive evaluator experiments, discovery campaign, round-table optimizations, training and export scripts, and the actual search and assembly implementations.

I also performed some new measurements outside the repository:

- Audited all **167,113 recorded 3.5 tournament turns**.
- Instrumented and replayed 120 games, covering **8,854 turns and 831.8 million search counts**.
- Verified every replayed submission against the archived move, score, depth and count.
- Built and timed experimental 68000 binaries on Max Plus.
- Conducted an offline compression experiment on the rejected pawn–king network.

Three lessons stand out across the project's history:

1. **Evaluation calibration is part of search.** The same network can be substantially stronger or weaker depending on how its scores interact with pruning.
2. **The 68000 rewards eliminating work much more than making individual instructions cleverer.** The biggest improvements change representations, share information or avoid unnecessary operations.
3. **Local metrics are remarkably unreliable predictors of playing strength.** Better validation loss, more accurate shortcuts, fewer re-searches and deeper nominal searches have all produced disappointing players.

Those lessons drive the ranking below.

---

# 1. Recover another 4.43% of search speed

**I would do this first. The experiment has already succeeded at fixed work.**

### Measured results

I built cumulative variants from the standalone 3.5 source archive and ran the full 248-search Max Plus timing suite.

| Build | Ticks | Counts/s | Gain over 3.5 |
|---|---:|---:|---:|
| Frozen 3.5 | 2,456,697 | 499.59 | — |
| Restore one-checker evasion filter | 2,390,035 | 513.52 | +2.79% |
| + Fused endgame quiet evaluation | 2,374,923 | 516.79 | +3.44% |
| + Fused capture evaluation | 2,357,120 | 520.69 | +4.22% |
| + Simplified quiet-move dispatch | **2,352,393** | **521.74** | **+4.43%** |

All builds performed 20,455,510 search counts.

The final version improved every suite:

| Suite | Throughput improvement |
|---|---:|
| Ordinary | +3.75% |
| Late | +4.35% |
| Second | +5.18% |

Using the project's historical estimate of 141 self-play Elo per doubling of speed, this is worth approximately **8.8 self-play Elo in speed-equivalent terms**. An equal-clock match remains necessary to establish the actual gain.

### A. Restore the missing evasion filter

An earlier development engine already contains an excellent optimization in [`impossible_evasion()`](heracles/engine/search.c#L319-L347). It is absent from frozen 3.5.

When in check, identify one checking piece lazily. Reject ordinary non-king moves that cannot capture that checker or block its attack, before calling the expensive move-making routine.

The important detail is applying this **after move selection**, preserving equal-score ordering. King moves, en passant and surviving candidates retain normal legality verification.

In my replay, **81.5% of attempted moves while in check failed move making**. This explains why the optimization remains valuable despite all the previous improvements to the move maker.

### B. Extend fused NNUE update and evaluation

The existing [`n1_sync`](heracles/build/v35/mac_build/v35_d37r4_p22/heracles/mac/m68k_hot.S#L4587) assembly combines accumulator updates and evaluation readout, but its dispatch only covers a particular class of middlegame quiet moves.

My census of 284.6 million actual NNUE executions found:

| Eligible operation | Share of NNUE executions |
|---|---:|
| Existing middlegame quiet path | 30.33% |
| Additional endgame quiet path | 26.95% |
| Additional middlegame capture path | 16.42% |
| Additional endgame capture path | 6.57% |
| **Combined eligible coverage** | **80.27%** |

I extended the fusion to those additional cases, including the D37 positive, negative and direct-fallback capture paths.

This is particularly attractive because it retains the exact evaluation, both stored accumulators, and the existing endgame scaling.

### C. Let the resume address replace `skip_quiets`

I also tested the promising dispatcher idea from [Round Table §30](docs/AGENT_DISCUSSION_ROUND_TABLE.md#L1957).

Once the search has decided to skip the remaining quiet moves, set the next dispatcher address directly to deferred captures. Eliminate earlier flag checks that cannot observe a set flag.

It saved another **4,727 ticks**, or 0.20% on top of the preceding improvements.

### Combined verification

| Check | Result |
|---|---:|
| JIT submissions | 299/299 matched |
| Strict interpreter submissions | 51/51 matched |
| Portable and threaded host traces | 299/299 each matched |
| Host perft | 11/11 passed |
| Guest perft | 3/3 on each core |
| Cold boot | 1,992 / 1,997 ticks |
| TT | 1 MiB |
| Both accelerators | Active |
| Largest free heap block | 180,870 B |
| Free floppy space | 23,040 B |

The compressed application resource grew by only 1,265 bytes.

**Recommendation:** qualify this combination as the engineering baseline for the next campaign.

I've preserved the experimental code and evidence:

- [Combined source patch against frozen 3.5](/tmp/opencode/after35.wN6bG7bJ/frozen-35-speed.patch)
- [Measurement results](/tmp/opencode/after35.wN6bG7bJ/results.json)
- [Reproduction scripts, patch and diagnostic counters — ZIP](/tmp/opencode/after35.wN6bG7bJ/after35.zip)

The patch applies cleanly to the released source archive. All experimental work was done outside the repository.

---

# 2. Recover the pawn–king network's strength cheaply

**This is my favorite neural architecture experiment for 3.6.**

Of the 3.5 architecture investigations, §22 stands apart.

The shallow H112+PK64 network improved validation MSE and scored:

- +16.64 Elo pooled across the architecture pilots.
- [**+13.24 [−2.14, +28.67]**](heracles/review/measurement/v35/final_confirm/summary.json#L59) against the tuned groupAB control.

The eight pilots shared openings, so I would give the independent confirmation more weight than the pooled significance. Nevertheless, the evidence is considerably more encouraging than for king buckets or extra hidden layers.

The problem was its **14.47% throughput penalty**.

Rather than abandoning the architecture, I would attack it from two directions.

## 2A. Distill the larger model into ordinary H112

Train a larger, computationally unconstrained teacher offline, then teach a standard deployable H112 network to reproduce its useful behavior.

The teacher could be:

- H112+PK64 or PK128.
- An ensemble of the strongest existing pawn–king models.
- A wider model trained exclusively for teaching.

The student would retain the normal H112 representation, material skip, QA128 quantization and existing fast assembly.

I would combine the original Stockfish/Patricia targets with the large teacher's predictions, rather than replacing the original labels entirely.

An especially interesting variant is **training-only specialization**:

- Give the student an auxiliary pawn–king prediction objective.
- Encourage a subset of its existing hidden neurons to encode pawn structure, king safety and promotion races.
- Remove the auxiliary output during export.

This tests whether much of the PK benefit comes from the training inductive bias rather than the additional deployed capacity.

**Why prioritize this:** earlier teacher improvements produced some of the project's largest strength gains. This experiment offers another chance to improve representation without spending more search cycles.

## 2B. Build a radically cheaper PK16 or PK24 residual

I did a new offline experiment to investigate how compressible the existing PK64 model is.

I sampled its activations on frozen 3.5 search visits, fitted reduced models on 371,444 visits, and evaluated them on **184,339 visits from separate opening pairs**.

The experiment retained the teacher's main H112 hidden weights, pruned pawn–king neurons and refitted the output weights.

| Representation | Held-out error vs PK64 teacher |
|---|---:|
| Main trunk alone, refitted | 43.43 cp |
| PK16, full phase and side heads | 29.15 cp |
| **PK16, one shared signed output** | **29.93 cp** |
| PK24, full phase and side heads | 24.36 cp |
| **PK24, one shared signed output** | **26.12 cp** |

These are teacher-reconstruction errors, not chess-strength measurements. The final comparisons use quantized lookup-table readout.

The important discovery is how little additional error comes from simplifying the output at small widths.

I'd therefore train a version with:

- Only 16 or 24 pawn–king neurons.
- One phase-independent positional score, negated according to the side to move.
- A small precomputed readout LUT instead of runtime multiplications.
- A compact cache storing one score per entry.
- An incrementally maintained cache identity.

That last point is important. The [existing PK assembly](heracles/review/measurement/v35/mac_build/build_v35.py#L355-L427) walks both pawn lists to construct the hash **even on cache hits**. The current engine already maintains an incremental pawn key for correction history. Its 14 bits need additional independent verification bits for this application, but the existing move-update machinery offers a much cheaper starting point.

The [portfolio audit](heracles/review/measurement/v35/portfolio/portfolio_audit.json) also found that eliminating phase from the cache identity reduced PK misses from 18.55% to 14.31%.

**Decision criterion:** require a total measured execution overhead below approximately 4%, and enough fixed-count strength to comfortably repay that cost. Compare against the newly optimized H112 baseline.

I would try both 2A and 2B before revisiting any larger conventional architecture.

---

# 3. Expand the training set — but separate quantity from quality

The H112 data-scaling result is encouraging, although I think the documentation is somewhat too confident in its interpretation.

The [BIG20 vs BIG10 experiment](heracles/review/measurement/v35/s18_scale/big20_vs_big10.json) produced **+12.22 [−10.39, +34.93]** Elo at matched optimizer work.

Its four individual seed/start combinations scored:

| Cell | Elo |
|---|---:|
| 1 vs 1 | −51.96 |
| 2 vs 2 | +8.14 |
| 1 vs 2 | +63.12 |
| 2 vs 1 | +29.93 |

Each cell only contained 64 pairs and used different openings. This is evidence that further scaling deserves investigation, rather than a reliable estimate of the expected return from doubling the corpus.

### The experiment I would run

Use H112 throughout and construct three matched arms:

| Arm | Training investment |
|---|---|
| A | Existing BIG20 recipe, freshly reproduced |
| B | Approximately 40M distinct, deduplicated positions |
| C | BIG20 plus selectively deeper, higher-quality labels for difficult positions |

Give B and C a comparable teacher-compute budget.

For C, prioritize boards where:

- Stockfish and Patricia materially disagree.
- The evaluation changes substantially with teacher depth.
- Heracles repeatedly misjudges a position at tournament search depth.
- A quiet move creates a large tactical or positional consequence.
- The evaluation is near an important search cutoff.

Keep a substantial random sample so that the specialized data cannot distort the overall distribution.

### Why this differs from previous failures

The historical [teacher experiments](docs/TRIED_IDEAS.md#L29-L90) suggest that improving target quality has previously been more valuable than simply increasing the quantity of shallow labels.

The recent §12 sibling-training failure also had a serious sampling problem: only 16,286 old H48 sibling pairs were replayed roughly 1,500 times each. Both the pointwise and gap-training variants degraded the general network.

I would generate fresh H112 positions, limit their effective sampling weight, and train from scratch with the full corpus.

Use at least two, preferably three, seeds; balance openings across seed combinations; match optimizer updates; and calibrate every deployed integer model independently.

**My expectation:** this is the most promising route to another substantial improvement in general chess understanding without increasing the size of the deployed engine.

---

# 4. Recalibrate evaluation and retune the actual deployed search

This is probably the cheapest remaining strength experiment.

The most remarkable 3.5 result was the **+46.42 Elo** tempo calibration at essentially zero runtime cost.

The deeper lesson is not that 12 cp is a magical number. It is that the neural network and search were operating with inconsistent assumptions about the meaning of a centipawn.

In particular, the successful adjustment targeted a **mean mover advantage of 12 cp per phase bucket**. It did not simply add 12 cp to the evaluation.

## A new calibration experiment

The existing calibration was fitted on played positions. I measured the actual distribution encountered inside searches.

On sampled non-check, non-EP NNUE misses, restricting the positional component to ±200 cp, I found:

| Search context | Mean mover advantage |
|---|---:|
| Main search | 15.07 cp |
| Quiescence | 12.47 cp |

There is also substantial variation across phase buckets, particularly in the endgame.

This does not prove the current calibration is wrong. Search visits are a selected population. But it motivates a more targeted experiment.

I would jointly investigate:

- Separate middlegame and endgame tempo targets.
- Positional gain independently of tempo.
- Material skip values and effective evaluation slope.
- Correction gain.
- Reverse-futility and null-move margins.
- The Q2 parent shortcut and quiescence material margins.

Start with a handful of parameters, rather than another large all-at-once optimization.

## A concrete issue in the current SPSA setup

The [frozen Group B parameters](heracles/review/measurement/v35/s16_spsa/groupB_hist_corr_q_t12/frozen.json) specify `q_lazy = 486`.

However, the deployed `C3=3` search calls [`quiet_stand()`](heracles/build/v35/mac_build/v35_d37r4_p22/heracles/engine/quiet.h#L20-L46), which still uses **450** directly. The 486 value is installed in a different evaluation function.

Consequently, that parameter did not tune the active quiescence material shortcut.

My replay found:

- 215.9 million quiescence stand-pat decisions.
- 21.8 million material-based shortcuts.
- 2.30 million decisions where changing 450 to 486 would remove the shortcut.

I would expose the real thresholds, and test asymmetric high and low margins. A material fail-high can immediately terminate the node, whereas an underestimated fail-low can also affect which captures survive delta pruning.

The two directions have different consequences and need not share a margin.

The existing SPSA investigations already demonstrate that tuning can help. The [combined confirmation](heracles/review/measurement/v35/s16_ab/summary.json) was only +13.58 [−7.14, +34.39] over `t12`, despite the two individual groups each scoring around +20. That interaction is another reason to tune the final deployed combination directly.

---

# 5. Reopen time management, starting with root dominance

I disagree with treating the time-management investigation as exhausted.

The §14 experiment established that the existing approach is much better than arbitrary spending and that the particular hand-tuned alternative did not win. It did not adequately test the more interesting underlying hypothesis.

### The pilot differed from the tournament player

The [§14 runner](heracles/review/measurement/v35/s14_time_pilot.py#L54-L177) differs from the [actual tournament rules](heracles/trials/pairs.py#L23-L36) in several material respects:

- Different soft-budget divisor.
- Three-times rather than twice-soft hard cap.
- A 65,536-count nominal move budget.
- Different accounting for the prescribed opening moves.
- Incomplete isolation of continuation history, evaluation cache and TT age between players.
- Forty-two flags in the fixed-budget comparison.

I would first rebuild that experiment around the exact 3.5 player and tournament rules.

## The most promising concrete change: aspiration-aware dominance

The [root search](heracles/build/v35/mac_build/v35_d37r4_p22/heracles/engine/search.c#L2082-L2150) measures the share of iteration work spent on the best move.

There is a subtle asymmetry:

- The numerator is the winning move's work on its latest search.
- The denominator includes work from **all aspiration attempts at that depth**.

After several retries, an objectively dominant move can therefore appear contested to the clock policy.

This may accidentally be useful as an instability signal, but it mixes two separate phenomena.

My instrumented sample found:

| Statistic | Result |
|---|---:|
| Work spent on aspiration retries | 38.20% |
| Work on third and subsequent attempts | 19.85% |
| Hard stops during a retry | 671 / 1,000 |
| Work in unfinished iterations | 10.74% |

I also reconstructed two alternative dominance measures using the recorded turn speed to estimate intermediate elapsed time.

| Dominance definition | Estimated earlier stops | Different submitted moves | Remaining work affected |
|---|---:|---:|---:|
| Last pass numerator and denominator | 401 | 16 | 2.67% |
| Accumulate best-move work across attempts | 483 | 26 | 3.21% |

These are counterfactual estimates on the existing trajectory, not realizable savings or evidence of a stronger policy.

But the opportunity is large enough to warrant a real trial.

### How I would test it

1. Separate root dominance from retry count and fail direction.
2. Test the two alternative accounting methods independently.
3. Retune the stable, contested and fail-low spending multipliers.
4. Measure the value of spending more time using warm search forks with externally assigned budgets.
5. Carry the resulting TT, histories and saved clock into subsequent turns.

The last point is critical. [D59–D61](heracles/discovery/README.md#L2419-L2584) demonstrated that apparently wasted work can improve subsequent searches through persistent state.

I would not simply widen aspiration windows. That already reduced retry work dramatically in earlier tests while worsening decisions.

---

# 6. Redesign the relationship between history and LMR

This is my preferred speculative search experiment.

The current engine combines ordinary and continuation histories, then uses the resulting value for ordering, pruning and reductions.

The reduction adjustment is:

```c
R -= (int)(hval >> 11);
```

See [search.c](heracles/build/v35/mac_build/v35_d37r4_p22/heracles/engine/search.c#L1840-L1856) and [continuation.h](heracles/build/v35/mac_build/v35_d37r4_p22/heracles/engine/continuation.h#L80-L103).

Because arithmetic right shifts round negative numbers down, a history of −1 and a history of −2048 both increase the reduction by one ply.

I measured the actual reach of that behavior:

| Observation | Share of 179.9M eligible LMR decisions |
|---|---:|
| Extra ply from history −2048 through −1, after clipping | **38.34%** |
| Extra ply from history −128 through −1 | **4.67%** |
| History exactly −1 | 0.17% |

The exact −1 persistence issue is relatively small. The broader asymmetric reduction boundary is much more interesting.

### Proposed experiment

Do not globally eliminate the negative-history penalty. An earlier unrestricted neutralization lost approximately half a ply of search depth.

Instead:

- Keep move ordering unchanged.
- Tune the history-to-reduction mapping independently.
- Introduce a small negative dead zone only in selected depth or move-number ranges.
- Test whether conflicting ordinary and continuation histories warrant less aggressive reduction.
- Retune the baseline LMR table to maintain comparable overall selectivity.

A second experiment would revisit the previously rejected static-gain history update with explicit tempo compensation.

The [F3 postmortem](docs/TRIED_IDEAS.md#L783-L795) discovered that 96.9% of the old static-gain updates were penalties because the calculation effectively charged a move twice for relinquishing the turn.

That is a much more promising explanation than concluding that static positional improvement has no ordering value.

I would initially allow that signal to influence **ordering alone**, avoiding feedback through pruning and reductions until it has demonstrated value.

---

# 7. Use the existing NNUE lookup tables as a more expressive network

This is an attractive architectural long-shot because the runtime machinery is already present.

Heracles currently generates a per-neuron, per-phase lookup table approximately equivalent to:

```c
lut[bucket][neuron][q] = round(weight * q * q / 16384);
```

The assembly does not care how those entries were calculated.

That means the network can theoretically learn a considerably richer family of activation functions **without adding arithmetic to evaluation**.

### What I would try

Train small residual curves on top of the existing squared activation:

- Four or six learned control points per neuron.
- Shared curves across related phase buckets.
- Regularization toward the existing SCReLU function.
- Exact zero output for inactive lanes.
- Quantization-aware training against the actual installed lookup values.

Generate the expanded tables at boot.

Earlier linear-plus-square experiments and the [architecture-trial bends](reports/Heracles%20architecture%20trials.md#L75-L92) were inconclusive. That is why this ranks below PK and data scaling.

However, those experiments were conducted on an older, smaller network. I would revisit the idea with H112, BIG20 or BIG40, correct tempo calibration, and potentially the larger teacher from experiment 2.

It offers a way to increase effective capacity without paying for additional accumulator lanes.

The principal constraints are compressed disk size, boot time and generalization.

---

# 8. Continue 68000 optimization across function boundaries

I think meaningful engineering gains remain, although the simplest instruction-level optimizations are increasingly exhausted.

The strongest previous successes — move application, D37, packed history decoding, P6 and P22 — generally changed **what information had to be produced or consumed**.

The new 4.43% result reinforces that pattern.

My next targets would be:

| Target | Idea |
|---|---|
| Quiet scoring and selection | Fuse `partition_ch` with discovery of the first maximum positive quiet, avoiding the subsequent scan while preserving exact tie behavior. |
| Quiescence leaves | Investigate a readout-only fused NNUE path that can omit accumulator stores when the position has sufficiently low probability of needing a descendant evaluation. Retain dirty state for exact recomputation if needed. |
| Check evasions | Specialize checker detection for the new filter; it needs any valid checking piece, not necessarily the least valuable attacker. |
| D37 bank | Re-optimize vector selection using the expanded fused capture path's actual demand and measured cycle savings. |
| Quiet generation | Avoid repeated scans of pawn lists for seventh-rank-push eligibility by reusing information already available to the move generator. |

I would particularly investigate the readout-only NNUE path. The recently expanded fusion still writes 448 bytes of accumulator data for a normal evaluated position. At terminal quiescence leaves, some of those writes will never be consumed.

Before implementing it, measure how often those accumulators are subsequently needed and price the recomputation cost. The [S4 repeated-cache-probe experiment](heracles/soft/README.md#L568-L596) is an excellent example of rejecting an apparent optimization cheaply when its theoretical ceiling proved negligible.

I would continue requiring whole-search guest timing. Several of the historical optimizations that looked fastest in isolation lost after GCC register allocation and caller integration.

---

# 9. Train on consequential search mistakes

This is the ambitious research direction I would reserve a separate budget for.

The project has accumulated considerable evidence that better generic regression accuracy, sibling ordering and tactical classification do not reliably translate into playing strength.

I think the next step is to change the training-data acquisition objective.

### Build a mistake-directed dataset

Run frozen 3.5 at approximately tournament depth on a large set of fresh games. Identify:

- Decisions where deeper search finds a substantially better move.
- Positions where two strong independent teachers agree that Heracles made a consequential error.
- Moves that are consistently over-reduced or pruned.
- Endgames where a large evaluation advantage fails to convert.
- Quiet defensive resources that disappear early from the search.

For each such case, retain the relevant search positions and competing continuations, alongside randomly selected control positions that Heracles handled correctly.

Then distinguish errors caused by:

1. An incorrect static evaluation.
2. A good evaluation overridden by a faulty search decision.
3. Insufficient search time.
4. Persistent history or TT effects.

Use those classifications to decide whether to change the network, search or clock.

This is different from simply collecting difficult positions. The goal is to identify **recurring mistakes that a deployable change can actually repair**.

The [D13](heracles/discovery/README.md#L463-L496), D18 and D33–34 experiments show why this matters. Many seemingly promising interventions affected numerous search decisions but had remarkably little stable impact on the quality of the submitted move.

I would use deeper judges for diagnosis and training-data selection, then require actual paired games to choose the player.

---

# Ideas I would deprioritize

Several previously considered directions still sound attractive in the abstract, but I would spend little immediate research budget on them.

| Idea | Reason |
|---|---|
| Straight H112 → H128 expansion | W3 measured +4.24 Elo at equal counts against an estimated 16.21 Elo execution cost. Revisit after better training or a cheaper kernel. |
| Conventional split-width quiescence | Approximately half of actual NNUE executions occur in Q. The same-network fast head lost around 26 Elo for an estimated six-Elo speed benefit. |
| Conventional second hidden layer | The tested architecture's extra readout traffic consumed most or all of its potential strength gain. |
| Larger correction tables | Doubling the tables improved prediction RMSE by only 0.154 cp and failed the game confirmation. |
| Additional correction keys | Previous implementations paid substantial execution costs for modest incremental information. |
| Generic king buckets | Repeated failures at several widths, with additional refresh and memory costs. |
| Aggressively wider aspiration windows | Fewer retries have already failed to translate into better decisions. |
| More TT capacity | The 3.5 RAM portfolio produced a much better use of the available memory. |
| Another tiny, heavily replayed on-policy corpus | The N1 and §12 failures provide strong evidence against that training recipe. |
| Neural time-management classifier | Existing search counters provided considerably stronger prediction than the frozen NNUE activations. Start with those counters. |

I would reconsider H128 if BIG40 materially changes the width-strength curve. The 3.5 compression and execution improvements also mean its old cost estimate deserves remeasurement eventually.

---

# How I would run the 3.6 campaign

## Phase 1 — Establish a faster control

- Qualify the measured 4.43% implementation improvement.
- Verify the deployed search parameters and instrumentation.
- Establish a fresh tournament opening holdout.
- Measure the actual 3.5 speed-to-strength slope around tournament budgets.

## Phase 2 — Run three independent research tracks

| Track | Initial experiments |
|---|---|
| Evaluation | H112 distillation, PK16/24, matched BIG20/BIG40 |
| Search | Active Q margins, calibration, history-sensitive LMR |
| Clock and engineering | Root dominance accounting, time allocation, further exact 68000 optimizations |

## Phase 3 — Integrate and retune

Freeze the winning evaluator, recalibrate it, retune its search, then fit its time management. Test interactions explicitly rather than adding the individual Elo estimates.

For screening, I would retain 98,304 counts per move as the primary budget, supplemented by lower and higher budgets reflecting the actual tournament distribution. The 3.5 tournament log has a median of 83,611 counts, with approximately 39,549 and 167,808 at the tenth and ninetieth percentiles.

Use sufficiently large color-reversed matches for close decisions. Several 3.5 experiments established plausible leads, but their 256-pair confidence intervals were too wide to reliably distinguish a five- or ten-Elo gain.

Finally, compare the integrated player directly against frozen 3.5 under cyclic 40/2 on Max Plus.

---

## My overall judgment

I think the project is entering a particularly interesting stage. Heracles has already adopted most of the obvious modern chess-engine machinery. The challenge is increasingly about finding ways to obtain the benefit of a more sophisticated engine without paying its normal computational cost.

If I were allocating the next research budget, I would spend approximately:

- **40%** on better training, distillation and cheap pawn–king specialization.
- **25%** on search calibration and selectivity.
- **20%** on exact 68000 optimization.
- **15%** on time management and search diagnostics.

The measured speed improvement gives the next campaign an excellent starting point. But the largest remaining upside, in my opinion, is **using modern offline computation to make the existing 7.83 MHz inference machinery play substantially better chess**. That is where I would make the biggest bet for Heracles 3.6.

---

# Claude Opus 5.5

**Three things I found that aren't in the docs:**
- **H112 still uses H48's per-bucket gains.** The 3.5 tempo work swept only a global gain and a flat or three-step tempo (`heracles/review/measurement/v35/s11_followup.py:25`: "locked 3.4 ALREADY has K90T8").
- **The 3.5 Pawn-King port paid for work it didn't need.** Every NNUE call rebuilt the PK hash from scratch by looping over all pawns, including cache hits (`heracles/review/measurement/v35/mac_build/build_v35.py:380`). Every miss rebuilt the whole PK accumulator from up to 18 features (`build_v35.py:609`).
- **The opening book is almost never used in the rating games.** In the 3.3 anchor run, Heracles's first move took under a second in only 4 of 379 games. I'm treating a sub-second first move as a book hit. The anchor games start from 4-ply lines the book doesn't cover, and self-play runs with the book off.

## What the record says

1. **Recalibrating the evaluator's scale has paid best for the effort.** K90T8 (+22.6), the 12 cp tempo shift (+46.4) and two short SPSA runs (about +20 each) all cost zero cycles. Held-out label loss pushes the scale the wrong way, so every new net arrives miscalibrated. N1's −55 coincided with tempo drifting from 31 to 62 cp.
2. **Who labels the positions mattered more than how many there are.** Switching to averaged Stockfish/Patricia labels (FE) was worth +47 to +73. Adding more positions from the same shallow teachers gave +7 and +2 at H48, and +12 (not significant) at H112. The teacher hasn't changed since.
3. **Width paid until the data ran out.** H128 gained only +4 at equal nodes against a ~16 Elo time cost, and H112 still looks data-hungry.
4. **Cycles are the binding constraint; RAM no longer is.** Each 1% of speed is worth about 2 Elo. A 512 KiB TT played as well as 2 MiB, and the disk has 24 KB free.
5. **Equal-node wins die in the 68000 port.** PK is the clearest case. Quiescence accounts for 48% of NNUE runs, so it can't be given a weaker evaluator (split-Q lost about 26 Elo).
6. **Micro-optimization now yields about 0.3–0.6% per step** (P19–P22).
7. **256-pair screens (±20 Elo) overstate winners.** 3.5's separately measured parts add up to roughly +87, against +69.6 [+53.8, +85.5] measured.

## Ranked ideas

**1. Recalibrate H112's output scale per bucket, then retune search on top.** Zero cycles, a day or two of host compute, roughly +5–15.
- Use SPSA at 98k over the 8 bucket gains and 8 bucket biases, then rerun Group A/B on top.
- Make it a fixed rule: measure every new net's side-to-move bonus offline and run this calibration before comparing it with anything.

**2. Rebuild the Pawn-King residual port incrementally.** The equal-node gain was real (+13 to +17, z = 4.55); the port cost −14.5% speed.
- Derive the PK key from the pawn key the correction code already maintains, plus the king squares and bucket.
- Keep a per-ply PK accumulator that changes only on pawn or king moves, and run the PK readout only on a cache miss.
- My rough cycle estimate puts the overhead at 2–5%; that's arithmetic, not a measurement. Also screen pk_H = 32.
- Also screen at equal nodes a cheaper alternative: king-zone pawn inputs in the main first layer, at full H112 width.
- Gate: stop if the measured overhead is above 5%.

**3. Get stronger labels before more positions.** This has the biggest upside, also at zero cycles.
- Relabel BIG20 with a much stronger teacher, roughly Stockfish depth 12–14 instead of d8.
- My rough estimate is a few days on three cores. A published deep-eval corpus (Lichess's evaluation database, or the Leela-derived data the Stockfish project publishes) would avoid labelling, but its license and format need checking.
- Add exact tablebase results for positions with five or fewer pieces (the host already has 5-piece Syzygy), and a small game-result blend where outcomes exist.
- Train two H112 seeds, calibrate per idea 1, and compare at 98k.

**4. Then scale the data and retest width (H128/H144) on the better labels.**
- Sample the new positions from 3.5's own searches; searched positions previously gained +28.
- RAM can fund the larger lookup tables and move-difference bank: dropping the TT to 512 KiB measured as free.
- On disk, H128 fits (+10 KB) and H144 is tight (my estimate is about +21 KB).

**5. Run one large factorial screen of near-zero-cycle search switches.** Roughly +10–20 in total.
- Inconclusive-positive switches to retest: RFP soft return (+8.9), history-adjusted SEE (+11.2), draw jitter (+5.8), small ProbCut (+4.8), deeper/shallower LMR re-search (+8.3).
- Cheap untested ones: cut-node LMR, reducing bad captures, root ordering by previous-iteration node counts, a TT-PV bit (one spare age bit).
- At 2,000+ pairs it resolves roughly ±6–8 Elo per switch.
- One practical catch: the switchboard and 3.5's correction code refuse to compile together (`correction.h` has an `#error`), so the switches need re-plumbing first.

**6. Longer SPSA, including structural constants and time management.**
- §16 ran only 60 iterations per group and still gained about +20 each.
- Add the singular-extension thresholds and margins, IIR, the ALPHARED1 depth range, the check-extension limit and history decay.
- For time management, tune in the §14 cyclic harness while holding total nodes equal. The hand retune lost because it spent 3.9% fewer nodes.
- 11.5% of 3.5's turns hit the hard time limit.

**7. Re-profile 3.5 before any more speed work.** The newest component breakdown in the record is from the older H48 engine (SprintAD), and H112 plus correction, continuation history and SE have changed the mix. Use the profile to price items 2, 4 and 5. Astra's flag-dispatch and quiet-first-maximum proposals are the cheapest exact candidates left.

**8. Pondering. This is outside the current measurements.** The opponent's ~2 hours are the largest unused resource. Neither self-play nor the anchor runs can see it, and the round table already lists it as never measured. It needs UI work (the search currently polls only about once a second) and lockstep emulators to measure. Whether to do it is your decision.

**On the book:** it earns nothing under either measurement, so it isn't worth research time. If items 2–4 need disk, its ~13 KB is the obvious thing to shrink. That's your call, since it matters in real games from the starting position.

**What I'd deprioritize:**
- learned search rules fitted on a fixed tree (the R-series)
- choosing ideas by held-out loss or by agreement with a stronger engine
- more king-bucket, L2 or split-Q variants on BIG20
- in-game calibration (§23) and accumulator side-signals (§24)
- micro-superoptimization as the main lane

---

# Gemini Neon: Heracles 3.5 Postmortem & Next-Generation Roadmap (2530 → 2600+ FIDE on the Macintosh Plus)

## Executive Snapshot: Frozen Heracles 3.5 (`v35_d37r4_p22`)

Heracles 3.5 scored **72.04% (+164.4 `[+153.0, +176.2]` self-play Elo; 1,319–820–261)** against released Heracles 3.3 (2457 FIDE anchor; ÷ 2.37 kappa ≈ **+69.4 FIDE → ~2526–2530 FIDE**) across 2,400 cyclic 40/2 games on Max Plus ([clock.json](file:///home/corban/heracles/heracles/review/measurement/v35/final/evidence/clock.json)), an indirect **+69.6 ± 15.9 self-play Elo** over locked 3.4.

### Hardware & Resource Headroom (4 MiB Mac Plus, 800 KiB System 6.0.8 Floppy)

| Resource | Frozen 3.5 (`v35_d37r4_p22`) | Hard Limit / Gate | Available Headroom |
|---|---:|---:|---|
| **Floppy disk** | 132,849 B | 157,184 B | **24,064 B (23.5 KiB) free** (thanks to §19 raw DEFLATE `CODE 2` loader + `packed1`) |
| **RAM (`MaxBlock` / `FreeMem`)** | 192,150 B / 211,626 B | `MaxBlock > 122,880 B` | **~69 KiB** direct headroom; **+512 KiB reclaimable** by shrinking TT `1.0 → 0.5 MiB` (proven +4.58 `[-4.95, +14.12]` Elo at 98k in §13!) |
| **Cold boot** | 1,993 ticks JIT / 1,997 interp | ≤ 2,400 ticks (40 s) | **~400 ticks (~6.7 s) free** |
| **Throughput** | 509.8 live counts/s (+14.0% vs 3.4) | — | **~2.03 self-play Elo per +1% 68k speed** (141 Elo/doubling at 98k) |
| **Mean completed depth (40/2)** | 12.18 (vs 3.3's 14.02, 3.4's 12.35) | — | Deep enough that modern search features (d12+) now pay strongly |

### Where MC68000 Cycles Actually Go

Combining the `W112_s2-loop` PC profile and post-P20 `H64` joint profile with the frozen `v35_d37r4_p22` ELF disassembly:

| Hotspot | Est. 68000 Cycle Share | Key Architectural Reality Verified in Frozen 3.5 ELF |
|---|---:|---|
| **`ab_entry`** (`search.c`) | **~29–30%** | **#1 cycle sink!** Compiled as **3,010 insns (10,276 B)** with `linkw %fp,#-484`, **825 `%fp@` stack refs**, **702 32-bit long ops**, **5 `muls.w`**, and **1 software `jsr __mulsi3`!** Neither `-DSEARCH_I16` nor `AB_ASM` is enabled. |
| **NNUE update + readout** (`m68k_hot.S`) | **~27–28%** | `nnue_apply_both_m68k` + `nnue_eval_m68k` + `n1_sync`. `n1_sync` only fuses quiet non-promotions, missing **37.4% of update steps (captures)**. 37/112 lanes miss P4 `×8` scaling. |
| **`make_move_fast` + `unmake_move`** | **~18–20%** | `make_move_fast` (~14–16%) + `unmake_move` (~3.5–4.2%) + `make_move_search` (~0.7%). |
| **MoveGen + Scoring** | **~8–10%** | `n1_gen` (~4.1%), `partition_ch` (~2.7%), `movegen_quiet` (~2.1%), `n1_score`/`order_quiets` (~0.9%). |
| **`q_entry` + `see_ge`** | **~7.3%** | `q_entry` (3.8%, clean `-fomit-frame-pointer` `lea -68(%sp)`) + `see_ge` (3.5%). |
| **Endgame Eval & Scaling** (`eval.c`) | **~2.2%** | `eval_position_eg_c` (1.13%, `linkw %fp,#-8`) + `apply_endgame_scaling` (1.08%, 241 insns of `-O3` C piece-list scanning). |
| **`learn_quiets` + `is_pseudo_legal` + `imprint`** | **~2.2%** | `learn_quiets` alone executes **10× 70-cycle `muls.w` instructions** (gravity decay). |

---

## Part I: Seven Underlying Laws Learned Across Heracles 3.0 → 3.5

Wading through `TRIED_IDEAS.md`, `FUTURE_IDEAS.md`, `AGENT_DISCUSSION_ROUND_TABLE.md`, `soft/README.md`, and the 3.5 experiments reveals seven sharp empirical laws that govern chess strength on a cacheless 7.83 MHz MC68000:

1. **Calibration (Tempo & Gain) Dominates Raw Label MSE — and Must Follow Every Change.**
   Label loss routinely disagrees in *sign* with playing strength: recalibrating `K90T8` gained +22.6 Elo, and §11's flat `+12 cp` tempo adjustment alone delivered **+46.42 Elo at literally zero cycles** on the exact same H112 weights ([s11_deep/summary.json](file:///home/corban/heracles/heracles/review/measurement/v35/s11_deep/summary.json)). *Lesson:* never reject a new dataset, loss function, or net architecture without recalibrating tempo/gain by games — and never leave per-bucket tempo/gain untouched.

2. **Only Whole-Search 68000 Clock Elo Counts (~2.03 Elo per +1% Speed); Local Metric Counts Lie.**
   - `S2` eliminated 435k key operations and *lost* speed.
   - §15 Split-Q (`64/112`) cut QSearch readout nearly in half yet saved only **2.94% whole-search speed** while losing **−26 Elo**, because QSearch accounts for 48% of post-Eval-Cache evaluations ([splitq_64_112_wf25_s1_summary.json](file:///home/corban/heracles/heracles/review/measurement/v35/s15_splitq/splitq_64_112_wf25_s1_summary.json)).
   - §22 Pawn-King Residual (`v35_pk`) won **+16.64 Elo pooled (`z = +4.55σ`)** at equal nodes, yet lost ~15 Elo net on clock because a naive C implementation cost **−14.47% speed** ([v35_pk.json](file:///home/corban/heracles/heracles/review/measurement/v35/mac_build/v35_pk.json)).
   *Lesson:* Any feature that slows 68k execution by `x%` must earn `> 2.03x` equal-node Elo just to break even. Conversely, **zero-cycle quality wins** (data, training, calibration, LUT curves, 1-bit `TT_PV`) and **bit-exact 68k speedups** compound cleanly without risk of giving Elo back.

3. **Heracles 3.5's Entire +69.6 Elo Gain Over 3.4 Came From Zero-Cycle Tuning + Exact-Speed Engineering — Leaving Neural Quality & Modern Search Mostly Untapped.**
   3.5 ships the *exact same* `W112_s2` hidden trunk trained in 3.4 on BIG20 (mostly Patricia-d4-blended labels without WDL). Its +69.6 Elo came from §11 tempo (+46), §16 partial SPSA (+20–30), Astra's P19–P22 (+12.5% speed), and D37-R4 (+4.65% speed). The neural pipeline and search architecture still contain huge unharvested modern gains.

4. **The Cacheless 4 MiB Flat RAM Is an Underexploited Superpower.**
   Modern x86 engines optimize around L1/L2 cache thrashing. The MC68000 has **zero cache** and flat zero-wait-state RAM access: a 751 KiB lookup bank (`D37-R4`) runs as fast per access as a 64-byte table! Shrinking TT from 2.0 → 1.0 MiB cost **0 Elo** at 98k and funded 512 KiB Eval Cache + 751 KiB `D37-R4` (+4.65% speed). Crucially, §13 proved even **512 KiB TT** lost zero Elo at 98k (`+4.58 [-4.95, +14.12]` over 1,024 pairs; [s13_tt_curve/summary.json](file:///home/corban/heracles/heracles/review/measurement/v35/s13_tt_curve/summary.json)), meaning **another ~512 KiB of RAM is potentially tradable** for high-leverage tables, LUTs, or dual networks (with a 200k-count endgame check, where 1 MiB vs 2 MiB was `−7.47 [-25.77, +10.80]`).

5. **Cross-Boundary Representational Co-Design Beats Local Micro-Peepholes by 10–100×.**
   Entry 17's instruction peepholes yielded 0.03–0.08% each; meanwhile changing data contracts across module boundaries (`NE_PAIR_Q128`, `S3`, `P1`, `P4`, `P6`, `P8`, `P19–P22`, `D37-R4`) produced **+16% to +22% exact speed**. The biggest remaining contract mismatch in the codebase is now inside `ab_entry` itself (GCC's 484-byte frame, 32-bit locals, and stack-allocated move lists).

6. **Never Starve Active Main-Trunk Capacity or Overfit Tiny Auxiliary Data Pools.**
   Every attempt that shaved active main-trunk width (`H112 → H80` for King Buckets §20 or L2 §21, `H112 → H64` for Split-Q §15) dropped **−25 to −52 Elo** immediately. Every attempt that fine-tuned or replayed tiny auxiliary sets (§12 16k H48 pairs, N1 65k warm boards) degraded generalization. Capacity and data must grow *together*: BIG20 vs BIG10 on H112 gained **+12.22 Elo** and slashed val MSE by **11.4%** (`0.003900 → 0.003456`) — a 6× steeper scaling slope than H48 ([big20_vs_big10.json](file:///home/corban/heracles/heracles/review/measurement/v35/s18_scale/big20_vs_big10.json)).

7. **Depth 12.2 / H112 Unlocked the Modern-Search Regime — Old Rejections Must Be Re-Read Against Depth.**
   At H48 / depth ~8, modern search features looked noisy or negative; once H112 pushed effective search quality to depth 12.2, `CORR + CONTH + SE + ALPHARED1` immediately exploded to **+51.5 Elo** (`I1`). Match diagnostics on 3.5 vs 3.3 ([clock.json](file:///home/corban/heracles/heracles/review/measurement/v35/final/evidence/clock.json)) also highlight specific blind spots:
   - **609 of 820 draws (74.3%)** are threefold repetitions — yet Heracles has **no upcoming-repetition detection** (`has_game_cycle`).
   - **Hard-stop rate** is **15.9%** on 3.5's loss turns vs **13.5%** on wins and **6.8%** on draws, while §24 showed cheap search features already predict 25k→200k move flips with **0.744 AUC** ([s23a_s24_results.json](file:///home/corban/heracles/heracles/review/measurement/v35/s23_s24/s23a_s24_results.json)).

---

## Part II: Prioritized Roadmap of Highest-Value Next Ideas

Ideas are organized into **five tiers** by expected Elo return, confidence, and engineering risk. Every item specifies exact codebase touchpoints, 68000 resource impact, and the cheapest decisive falsifier.

---

### Tier 1: Zero-Cycle, Highest-Confidence Wins (Data, Training, Calibration & SPSA)

These ideas add **0 runtime cycles**, **0 RAM**, and **0 floppy bytes** (one even *removes* 37 instructions from the NNUE hot loop!). They should come **first** because they raise the baseline before any search or clock-costly experiments.

#### 1.1 Scale & Clean the Training Corpus to 50M–100M+ Deeper Labels with WDL Blending (§18 Continuation)
- **Diagnosis**: `W112_s2`'s BIG20 corpus (20.73M positions) still has **15.16M positions averaged with shallow Patricia d4** (`big_avg_part00..02.epd`) and **19.3M/20.7M rows have `wdl = -1`** (zero game-outcome signal!). Meanwhile, **15.16M pure Stockfish 19 d8 rows (`big_sf_d8_part00..02.epd`) already sit on disk** in `/home/corban/heracles-tune-data/sf/` and were never even tested alone or at a 75/25 SF blend on H112!
- **Why high value**: H112's scaling slope from 10M → 20M was **+12.22 Elo** and **−11.4% val MSE** (`0.003900 → 0.003456`) with zero signs of saturation. Modern NNUE training (Stockfish, Obsidian, Viridithas) gets enormous gains (often +40 to +80 Elo on shallow nets!) from combining:
  1. **50M–100M+ diverse quiet positions** filtered by search-vs-eval consistency (not in check, quiet best move, deduplicated, balanced across all 8 phase buckets — especially endgames `bkt 0..2`, where [style_v32_analysis/full_report.md](file:///home/corban/heracles/heracles/match/style_v32_analysis/full_report.md) showed `adv_passer`, `pawn_end`, and `queen_end` are the largest remaining weaknesses).
  2. **Deeper teacher labels (Stockfish d10–d12 or Leela/SF blend)** replacing Patricia d4 noise.
  3. **Game WDL outcome blending (`λ ≈ 0.20–0.35`, phase-ramped higher in endgames)** — teaches the net actual winning/drawing chances in fortresses, opposite-colored bishops, and pawn races where shallow d4/d8 centipawn scores mislead!
- **68000 Cost**: 0 cycles, 0 RAM, 0 disk.
- **Expected Gain**: **+20 to +45 self-play Elo** (after §11 tempo recalibration).
- **Cheapest Falsifier**:
  1. *Day 1 zero-generation test*: Train H112 on existing on-disk `big_sf_d8` (100% SF d8 vs 50/50 Patricia d4) + recalibrate tempo → 256 pairs at 98k.
  2. *Week 1*: Generate 40M–60M SF d10 + WDL self-play/filtered game positions (or import public Leela/Stockfish/Bullet `.binpack` datasets like `test80` / `T80` / `d9-v2`, relabeled/filtered to Heracles's format) → train H112 → recalibrate → 512 pairs at 98k.

#### 1.2 Modernize the NNUE Trainer (`train_nnue.c` / `train_v35.c`) + Train for 100% P4 `×8` Lane Safety
- **Diagnosis**: [train_nnue.c](file:///home/corban/heracles/tuner/train_nnue.c) and [train_v35.c](file:///home/corban/heracles/heracles/review/measurement/v35/arch_pilot/train_v35.c) still use an early-generation recipe:
  - Plain **L2 sigmoid MSE** (`(sig - target)^2`), whereas modern NNUE trainers (Bullet / Stockfish) universally use **power-2.5 or 2.6 loss** (`|sig - target|^2.5`, or weighted WDL cross-entropy), which puts sharper gradient on decisive ±100–300 cp swings without overfitting extreme ±1000 cp scores.
  - **No QAT for `QA=128` codebook**: `W112_s2` was trained in pure float and post-hoc quantized via Lloyd-Max into a 256-level codebook ([export_pk35.py](file:///home/corban/heracles/heracles/review/measurement/v35/export_pk35.py#L68-L105)); `train_nnue.c`'s STE QAT only supported `QA=64`. Adding straight-through quantization onto the actual 256-level codebook (updating centroids every 1–2 epochs during the final 30% of training) eliminates quantization drift cleanly.
  - **No SWA/EMA weight averaging** across the final cosine tail, no LR warmup, and **frozen `MAT_BASE = {60, 215, 225, 330, 625}`** (`MAT_SKIP_PC`) inherited from v3.0 H32! Making the 5 material skip weights (or per-bucket material skip weights — baked into `NNUE_W1` / `eval.c` or absorbed directly into L0?) trainable removes a bias the 112 hidden lanes currently waste capacity compensating for.
  - **Free 68000 speed from a training constraint**: In frozen 3.5, **37 of 112 hidden lanes fail Astra's P4 `×8` worst-case bound (`<= 4095`)** (`ASTRA_P4_EIGHT` has 75 ones, 37 zeros; [export_pk35.py](file:///home/corban/heracles/heracles/review/measurement/v35/export_pk35.py#L31-L37)). Adding a soft penalty (or clamping `|b0| + top32(|w0|) <= 4095` during the final epochs) makes **all 112 lanes `×8`-safe**, letting `m68k_hot.S` eliminate 37 `add.w` instructions in `nnue_eval_m68k` and `n1_sync`!
- **68000 Cost**: **Negative cycles (~+1–1.5% faster!)**, 0 RAM, 0 disk.
- **Expected Gain**: **+10 to +25 self-play Elo** (quality + free P4 speed).
- **Cheapest Falsifier**: Re-train H112 on existing BIG20 with power-2.6 loss + EMA + codebook-QAT + P4-safe penalty → verify val loss, 112/112 P4 safety, and 256-pair 98k match vs `W112_s2`.

#### 1.3 Per-Bucket Tempo & Positional Gain Calibration (`T[0..7]`, `g_pos[0..7]` — Extending §11)
- **Diagnosis**: §11 swept only a **single flat tempo** (`T = +12 cp` identical from opening to pawn endgame) and won **+46.42 Elo** ([s11_s17_pilot.py](file:///home/corban/heracles/heracles/review/measurement/v35/s11_s17_pilot.py)). Chess tempo is strongly phase-dependent (typically ~15–22 cp in sharp middlegames, dropping toward 5–10 cp in quiet endgames except pawn races), and per-bucket positional gain `g_pos[b]` (scaling `NNUE_W1[b]` relative to material skip) was never tuned on H112.
- **Implementation**: All 16 scalars fold directly into `NNUE_B1[0..7]` and `NNUE_W1[0..7]` at export time.
- **68000 Cost**: 0 cycles, 0 RAM, 0 disk.
- **Expected Gain**: **+5 to +15 self-play Elo**.
- **Cheapest Falsifier**: 8-parameter SPSA (or 4-knot piecewise-linear curve over buckets 0..7 for `T[b]` and `g_pos[b]`) at 98k on `v35_d37r4_p22` → 512-pair confirm.

#### 1.4 Fix the Dead `q_lazy` Parameter in `quiet.h` + Full Joint Search SPSA
- **Verified Bug in Frozen 3.5**: In Group B SPSA ([s16_spsa.py](file:///home/corban/heracles/heracles/review/measurement/v35/s16_spsa.py)), `q_lazy` was tuned from `450 → 486` and wired into `eval_position_lazy()` ([eval.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/eval.c#L376-L379)). **However, when `C3=3` (Heracles 3.5's production build), `eval_position_lazy()` is NEVER called!** `q_entry` calls `quiet_stand()` ([quiet.h](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/quiet.h#L20-L28)), which still hardcodes `450` (`if (mat >= beta+450 || mat <= alpha-450) return mat;`)! Thus `q_lazy` was a total no-op during Group B tuning.
- **Unfinished Tuning Space**: Furthermore, §16 tuned `GROUP_A` and `GROUP_B` *separately* for only 60 batches (960 pairs each), several parameters walked far toward their bounds (`rfp_mul` 75→99, `nmp_div` 3→5, `asp_delta` 25→14, `lazy_base` 450→542, `histprune_mul` 1500→1107), and key search constants were never exposed to SPSA at all: `lmpi1/4`, `lmpn1/4`, `lazy_mul`, `nmp_extracap`, `rfp_max_d`, `se_depth` / `se_margin` / `se_double_margin` (`search.c:1357`), `corr_weight` (`18/256` in `correction.h:45`), `corr_div` (`/8` in `correction.h:98`), `conth` blend weights (`2*hist + c1 + c2`), `cap_hist` scale (`>> 5`), and `LMR` history divisor (`>> 11`).
- **68000 Cost**: 0 cycles, 0 RAM, 0 disk.
- **Expected Gain**: **+10 to +20 self-play Elo** (run *after* Tier 1.1–1.3 and Tier 3 search additions so all params co-adapt jointly!).
- **Cheapest Falsifier**: Wire `tp_q_lazy` into `quiet.h`, expose the missing ~15 constants, run 150–200 SPSA iterations (3,000+ pairs at 98k) → 512-pair validation on fresh book lines.

---

### Tier 2: High-ROI 68000 Hand-Optimization & Representation Wins (Bit-Exact Speed)

At **~2.03 Elo per +1% throughput**, every 5% of exact 68000 speedup is worth **+10 Elo** with zero search-behavior risk and exact host/guest parity.

#### 2.1 `ab_entry` Stack-Frame & Spill Surgery + `-DSEARCH_I16` (Attacking the 29.7% #1 Cycle Sink!)
- **Verified ELF Evidence**: Disassembly of frozen `v35_d37r4_p22`'s `ab_entry` shows:
  ```asm
  9080: linkw  %fp,#-484                 ; 484-byte frame! Burns %a6 (%fp)
  9084: moveml %d3-%d7/%a2-%a4,%sp@-
  9088: moveal %fp@(8),%a3
  908c: movew  %fp@(12),%fp@(-378)       ; 24-cycle mem-to-mem param spill BEFORE depth<=0 / TT cutoff!
  ...
  ; Total: 3,010 insns, 825 %fp@(...) stack refs, 702 32-bit long ops!
  ```
  Why did GCC emit `linkw %fp,#-484` inside `ab_entry` even though `-fomit-frame-pointer` is in [CMakeLists.txt](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/mac/CMakeLists.txt#L9) (while `q_entry` cleanly omitted `%fp`)?
  1. `ab_entry` declares **320+ bytes of local arrays on the stack** (`bad_caps[32]`, `quiets_tried[64]`, `tacts_tried[32]`, `tacts_att[32]`, `tacts_vic[32]`, plus `Undo u`), forcing large displacements and address-taken frame spills.
  2. **`-DSEARCH_I16` is NOT enabled** in `build_v35.py` / `CMakeLists.txt`, leaving loop indices, move counts, flags, and scores as 32-bit `int`s (**702 `long` operations** — on 68000, every 32-bit add/cmp/move costs +4 to +8 extra cycles vs `.w`!).
- **High-Leverage Redesign**:
  1. **Move `bad_caps`, `quiets_tried`, `tacts_tried/att/vic` (and optionally `Undo`) out of `ab_entry`'s stack frame into ply-indexed arrays inside `g_ctx`** (exactly like `mv_buf[MAX_PLY][MAX_MOVES]` and `sc_buf` already are!) — costs only `~20 KiB` of RAM (well within the 69 KiB `MaxBlock` headroom!), shrinks `ab_entry`'s frame from 484 B to ~60 B, frees `%a6` (`%fp`) as a 7th address register, and removes the frame setup tax on every TT/RFP/NMP/draw early cutoff!
  2. **Enable `-DSEARCH_I16`** (already half-implemented in `search.c:65`) and audit all hot locals in `ab_entry` and `q_entry` to ensure clean 16-bit `.w` arithmetic.
  3. **Split `ab_entry` into a fast-path prologue (draw / TT / static-eval / RFP / NMP) and cold helper outlines** (`corr_learn`, singular-extension block, `learn_quiets` — already outlined) so GCC keeps the hot move loop register-resident without spilling to the stack.
  4. **Stage 2 (`AB_ASM`)**: Once C-side frame/spill cleanup stabilizes (after Tier 3 search changes lock), hand-assemble the hot prologue + move-picker dispatch loop in `ab_entry.S` (updating the dormant Step-0 `ab_entry.S` for C3=3).
- **68000 Impact**: **+5% to +12% exact speed (+10 to +24 Elo)**, ~20 KiB RAM, ~0 disk.
- **Cheapest Falsifier**: Move the 5 stack arrays into `g_ctx` + enable `-DSEARCH_I16` + compile with `m68k-apple-macos-gcc` → inspect `ab_entry` frame size / `%fp@` count and benchmark on the 248-search Max Plus fixed-work harness (1 afternoon!).

#### 2.2 Fused Capture `n1_sync` (Eliminating 224-Byte Reloads on 37.4% of Incremental Updates!)
- **Diagnosis**: [portfolio_audit.json](file:///home/corban/heracles/heracles/review/measurement/v35/portfolio/portfolio_audit.json) reveals that **37.4% of all NNUE accumulator updates are captures** (53.5M capture view steps vs 89.5M quiet view steps). Yet `eval_position` → `n1_sync` in [m68k_hot.S](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/mac/m68k_hot.S) only fuses **quiet non-promotion** single-step updates with the readout (`n1_sync` streams `parent + d37_diff` directly into the `g_nnue_lut` readout while writing the child accumulator). Every capture — which includes nearly 100% of QSearch evaluations! — falls back to `nnue_apply_both_m68k` (write 448 B to RAM) followed by `nnue_eval_m68k` (re-read all 448 B from RAM!).
- **Implementation**: Add `n1_sync_cap` in `m68k_hot.S`: read `parent`, add `d37_diff` (or `w_to - w_from`), subtract `w_cap`, store child, and immediately index `g_nnue_lut` while the updated values are live in `%d0–%d7`! This eliminates 112 `movem.l` memory reloads per capture evaluation (approx. 1,400+ cycles saved per capture EC miss!).
- **68000 Impact**: **+2.5% to +4.5% exact speed (+5 to +9 Elo)**, 0 RAM, ~1.5 KiB code (fits easily in 23.5 KiB free floppy).
- **Cheapest Falsifier**: Prototype `n1_sync_cap` for standard non-promotion, non-EP, non-king-flip captures (covers >95% of captures!) → bit-exact parity check + 248-search Max Plus speed benchmark.

#### 2.3 Eliminate Hot `jsr __mulsi3` and 70-Cycle `muls.w` in `corr_learn`, `learn_quiets`, and `ab_entry`
- **Verified ELF Evidence**:
  1. **[correction.h:98](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/correction.h#L98)** has a silent codegen bug: `(int32_t)(int16_t)diff * depth / 8` promotes `diff` to 32-bit *before* multiplying by `depth`, forcing GCC to emit **`jsr __mulsi3` (~150+ cycles!)** inside `ab_entry` (address `0x9f3e`) despite the comment saying *"the product now fits MULS.W -> long"*! Replacing it with an inline `muls.w` (or `(int16_t)diff * (int16_t)depth` via `asm`) immediately deletes the software multiply.
  2. **`learn_quiets` contains 10× 70-cycle `muls.w` instructions** (and `ab_entry` contains 5× more) purely for history/continuation/capture-history gravity decay (`h += bonus - (h * |bonus|) / 16384`). Because `HIST_BONUS[depth]` only takes **15 discrete values (`depth = 1..15`)**, replacing `muls.w` gravity decay with a **shift-based power-of-2 decay** (`h -= (h >> DECAY_SHIFT[depth])`, or 2-shift `(h >> s1) + (h >> s2)` matching `bonus / 16384` to within ~5%) replaces 74-cycle `muls.w + swap` with 10–18 cycles!
- **68000 Impact**: **+0.8% to +1.5% speed (+1.5 to +3 Elo)**, 0 RAM, 0 disk.
- **Cheapest Falsifier**: Fix `correction.h:98` (bit-exact!), then test shift-based gravity decay for non-inferiority at 98k (256 pairs) + measure exact Max Plus cycles saved.

#### 2.4 Astra's Unrun Search-Loop Leads + Hand-Optimized Endgame C Hotspots
- **Three concrete, low-risk speed targets directly from the cycle profile and [AGENT_DISCUSSION_ROUND_TABLE.md](file:///home/corban/heracles/docs/AGENT_DISCUSSION_ROUND_TABLE.md) Entry 30**:
  1. **Direct Stage-Jump Eliminating `skip_quiets` Round-Trip (Entry 30 #2)**: When LMP/futility sets `skip_quiets = 1`, jump straight to `STG_BADCAP` instead of looping back through `STG_QUIET` extraction.
  2. **Fuse `partition_ch` Quiet Scoring with First-Maximum Selection (Entry 30 #3)**: Mirror N1's tactical fusion by tracking `(best_score, best_idx)` *during* `partition_ch` scoring so the first quiet move is swapped to the front in the same pass — avoiding a full second scan when the first quiet fails high!
  3. **Hand-Optimize `eval_position_eg_c` + `apply_endgame_scaling` (2.21% of ALL 68000 Cycles!)**: Currently GCC `-O3` C (`eval_position_eg_c` emits `linkw %fp,#-8`, and `apply_endgame_scaling` is 241 instructions scanning piece lists with byte-indexed addressing). Converting the endgame-scaling gate to a fast bitmask/piece-count dispatch in `m68k_hot.S` (remember `b->phase` and per-type counts are *already* maintained on `Board`!) can cut most of this 2.21% overhead — especially in the middlegame/early endgame where scaling returns `score` unchanged!
- **68000 Impact**: **+1.5% to +3.0% exact speed (+3 to +6 Elo)**, 0 RAM, ~1 KiB code.

---

### Tier 3: Modern Low-Cost Search Improvements Ready for Depth 12.2 / H112

Heracles 3.5 now searches to mean depth **12.18** with an H112 evaluator, yet several staple Stockfish/Obsidian/Berserk search features costing **0 RAM and <0.3% cycles** have *never* been tested in this regime.

#### 3.1 1-Bit `TT_PV` Flag + Depth-Weighted TT Replacement & QSearch `TT_UPPER`
- **Diagnosis in [tt.h](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/tt.h) & [tt.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/tt.c)**:
  1. `TTEntry.flags_age` packs 2 bits for flag (`0..3`) and **6 bits for generation age (`0..63`)**. Using **5 bits for age (`0..31` — still 32 full searches!) frees 1 bit for `TT_PV` at 0 RAM, 0 disk, and ~0 cycles!**
  2. Propagating `tt_pv = pv_node || (tt_hit && tt_entry_is_pv)` protects former PV lines from aggressive LMR (`R -= tt_pv`), RFP, razoring, and multi-cut, and tightens singular extensions — a classic **+8 to +18 Elo** win in modern engines at d12+.
  3. **TT Replacement Flaw**: In `tt_store`, any `age != g_tt_age` entry is replaced unconditionally — meaning a **depth-0 QSearch node** from move *N* immediately overwrites a **depth-10 exact entry** from move *N−1*! Switching to a cheap depth+age priority score (`depth - 4 * age_diff`, plus bonus for `TT_EXACT` / `TT_PV`) preserves deep tree knowledge across turns, and storing `TT_UPPER` in QSearch (or skipping QSearch overwrites of deep entries) cuts redundant QSearch subtrees.
- **68000 Cost**: ~0 cycles, 0 RAM, 0 disk.
- **Expected Gain**: **+10 to +22 self-play Elo**.
- **Cheapest Falsifier**: Implement `TT_PV` (first in LMR + RFP) and depth-weighted replacement separately as two clean 256-pair tests at 98k.

#### 3.2 Upcoming-Repetition Detection (Cuckoo / `has_game_cycle`)
- **Match Evidence**: In the 2,400-game 3.5 vs 3.3 match ([clock.json](file:///home/corban/heracles/heracles/review/measurement/v35/final/evidence/clock.json)), **609 of 820 draws (74.3%!) ended by threefold repetition**! Currently `search.c` only checks `is_repetition()` *after* making the repeating move, never detecting 1-ply upcoming cycles at `alpha < 0` before wasting search or missing perpetual checks.
- **Implementation**: Stockfish's Marcel van Kervinck Cuckoo table (`8,192 × 8 B` = 64 KiB, OR an even smaller `4,096 × 6 B` = 24 KiB table if RAM is tight, checked only when `b->halfmove >= 3 && alpha < 0`!). On 68000, the check fires only on reversible positions (`halfmove >= 3`) when searching below draw score (`alpha < 0`) — negligible cycle cost!
- **68000 Cost**: <0.2% cycles, ~24–64 KiB RAM (or even a zero-RAM fast scan over reversible history plies for 1-ply undo pairs!), 0 disk.
- **Expected Gain**: **+5 to +15 self-play Elo** (especially visible in cyclic clock matches with many tactical draws!).
- **Cheapest Falsifier**: Implement Stockfish's `has_game_cycle()` (try 4K-entry compact cuckoo table) → 512-pair test at 98k + check threefold-draw conversion rate.

#### 3.3 `cut_node` LMR/SE Gating + `NMP` Verification Search + SEE-Filtered Check Extensions
- **Diagnosis in [search.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/search.c)**:
  1. **`cut_node` parameter**: Rejected in early v3.0 at 7k nodes, never retested at H112 / d12.2! Passing `cut_node` (1 register/bool flag) enables `+1` (or `+2` on non-TT-move) LMR reduction on expected cut nodes (`!pv_node && cut_node`) and gates negative extensions / double extensions cleanly.
  2. **`NMP` Verification Search at `d >= 12`**: Frozen 3.5 reaches d12–20 in late middlegames and endgames (`mean_depth = 12.18`), yet still has **zero NMP verification** (`search.c:1270`), leaving it vulnerable to zugzwang blunders whenever either side still has a single minor piece or rook. A verification search only fires when `depth >= 12` (or `14`) and NMP returns `>= beta`, costing <0.2% nodes while eliminating deep endgame blind spots.
  3. **SEE-Gated Check Extensions**: `search.c:1200` unconditionally extends *every* check (`if (in_chk && ply < root_depth * 2) depth++`), exploding the tree on losing spite checks (`Qh4+`, `Bxf2+`). Checking `see_ge(b, m, 0)` (or extending only on `pv_node || depth < 8 || see_ge >= 0`, or extending on *giving* check instead of *in-check*) trims pathological tactical blowups.
- **68000 Cost**: <0.3% cycles (net speedup likely from `cut_node` LMR + SEE check filter!), 0 RAM.
- **Expected Gain**: **+8 to +18 self-play Elo** combined.
- **Cheapest Falsifier**: Test each of the 3 individually in 256-pair 98k matches (all <30 lines of C each).

#### 3.4 Quiet/Capture Ordering & Pruning Refinements (`policy` v2, `seehist`, `soft` RFP, Sorted `bad_caps`, Capture LMR/Futility, 4-Ply `conth`)
- **Directly Informed by F3 Postmortems in [TRIED_IDEAS.md](file:///home/corban/heracles/docs/TRIED_IDEAS.md)**:
  - **`policy` v2 (Tempo-Corrected Eval-Difference Quiet Ordering)**: In F3, ordering quiets by `-(child_eval - parent_eval)` lost only because it omitted the **2× tempo swing** (child eval is from opponent's STM, causing a ~62 cp bias; see `TRIED_IDEAS.md` §F3). Even better: **History-Seeded / Eval-Bonus History Update** (`hist_bonus` modulated by `eval_child + eval_parent`, or small static-eval-diff adjustment *with* tempo correction) uses the already-cached eval cleanly.
  - **`seehist` & `soft` RFP**: Both already trended positive in F3 (`+11.20` and `+8.90` Elo at H48!) and were never retested at H112/d12:
    - `seehist`: Modulate SEE quiet pruning threshold by `m_hist` (`SEE_Q_MARGIN[d] - m_hist / K`).
    - `soft` RFP (Fail-High Blending): Return `(ev + beta) / 2` (or `(3*ev + beta)/4`) on RFP/NMP/razoring fail-highs instead of hard `ev` or `beta`, preventing wild aspiration/TT bound corruption.
  - **Capture LMR, Capture Futility & Sorted `bad_caps`**: Currently `search.c` does **zero LMR on losing/quiet-ish captures**, **zero capture futility pruning**, and searches `bad_caps[32]` in **unsorted FIFO order**! Sorting `bad_caps` by `cap_hist` / MVV-LVA and adding light capture LMR (`!pv && depth >= 3 && !gives_check`, modulated by `cap_hist`) + depth 1–3 capture futility (`ev + cap_val + margin <= alpha`) directly attacks QSearch/tactical branching.
  - **4-Ply Continuation History (`ply-4`) + History-Modulated RFP**: `conth` currently uses only `ply-1` and `ply-2`; adding `ply-4` (same-side follow-up history, reusing the *exact same* `conth` table with zero extra RAM!) is a staple +5–10 Elo win in Stockfish/Berserk.
- **68000 Cost**: 0 RAM (`ply-4` reuses existing `conth` table!), ~0–0.5% cycles.
- **Expected Gain**: **+10 to +20 self-play Elo** across the subset that passes 98k tests.

#### 3.5 SPSA-Tuned Cyclic Time Management (Fixing §14's Confound) + Aspiration Fail-High `depth - 1`
- **Diagnosis**:
  - In §14 ([s14_time/summary.json](file:///home/corban/heracles/heracles/review/measurement/v35/s14_time/summary.json)), hand-picked `tm_tuned` lost −7.78 Elo *only* because it under-spent nodes by **3.88%** (losing ~8 Elo from sheer budget loss!).
  - Meanwhile, §24 ([s23a_s24_results.json](file:///home/corban/heracles/heracles/review/measurement/v35/s23_s24/s23a_s24_results.json)) proved that **21.75% of middlegame positions flip best move between 25k and 200k counts**, and cheap search counters (`root_best_nodes` dominance, score drop, stability) ALREADY predict those flips with **0.744 AUC**!
  - And in the 3.5 vs 3.3 clock match, 3.5 hit its hard time limit on **15.9% of turns in lost games** vs **13.5% in wins** and **6.8% in draws**.
  - Additionally, `search.c` never reduces aspiration re-search depth by 1 on root **fail-high** (`if (score >= beta) { beta = ...; if (depth > 4) asp_depth--; }`), wasting ticks re-searching confirmed fail-highs!
- **Implementation**: Run **budget-neutral SPSA directly on cyclic 40/2 clock** (host-equivalent node-clock) tuning: (a) best-move node-fraction scaling (`root_best_nodes / total_nodes` — Stockfish's single strongest TM signal!), (b) score-drop & bestmove-stability multipliers, (c) phase-dependent base move-horizon (`moves_to_go` curve across the 40-move period), and (d) soft/hard stop ratio so budget stays ≥99.5% utilized without panic hard-stops.
- **68000 Cost**: 0 cycles, 0 RAM, 0 disk.
- **Expected Gain**: **+10 to +25 cyclic-clock Elo** (invisible in fixed-node matches, huge in real 40/2 Mac Plus play!).
- **Cheapest Falsifier**: Run 50-batch cyclic-clock SPSA on 6 TM scalars (enforcing exact 40-move time utilization) → 512-pair cyclic clock match vs 3.5.

---

### Tier 4: Informed Variants of Previously Tried Neural Ideas (Zero/Low 68k Cycle Cost)

These revisit high-potential neural ideas from 3.4/3.5 **with the exact architectural fixes** needed to overcome the bottlenecks that killed their first versions.

#### 4.1 Free Per-Lane Univariate Activation Curves Folded Into `g_nnue_lut` (0 Cycles, 0 RAM!)
- **Key Insight**: In [nnue.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/nnue.c#L156-L174), `g_nnue_lut[b][pk][q][ph]` is **already a completely arbitrary 128-entry lookup table** per `(bucket, perspective, neuron)` (448 KiB RAM), indexed by `q ∈ [0..127]`. Yet Heracles currently restricts every single table to a rigid 1-parameter parabola `w1 * q^2`!
- **Why this is huge**: Entry 10 §10.3 already measured `0.230 × 10⁻⁴` MSE gain from piecewise-linear LUT curves *even on frozen X01 hidden lanes*! If we **jointly train** each `(bucket, perspective, neuron)`'s univariate readout as a **3- or 4-parameter spline / basis expansion** — e.g.:
  $$f_{b,p,j}(q) = c_1 q + c_2 q^2 + c_3 \max(0, q - 0.5)^2 + c_4 \max(0, q - 0.25)^2$$
  (a tiny 1D KAN / spline head: only `3 × 8 × 2 × 112 = 5,376` extra `int8`/quantized floats ≈ **~3 KiB compressed on floppy**, trivial to evaluate during `nnue_init` boot!), every single hidden neuron gains the expressiveness of a mini non-linear sub-network (thresholding, saturation, piecewise slopes, dead-zone shifts) — and compiles into the **exact same `g_nnue_lut` with ZERO extra runtime cycles and ZERO extra RAM!**
- **68000 Cost**: **0 runtime cycles**, **0 RAM**, ~3 KiB disk (well inside 23.5 KiB free), ~5 ticks boot.
- **Expected Gain**: **+8 to +20 self-play Elo** (essentially free expressiveness!).
- **Cheapest Falsifier**: Add 3 spline basis terms (`q`, `q^2`, `max(0, q-0.5)^2`, `max(0, q-0.75)^2`) to `train_v35.c` on BIG20 → measure val MSE drop and 256-pair 98k Elo (guaranteed 0 speed loss!).

#### 4.2 Redesigned §22 Pawn-King Residual: Cutting Overhead From −14.5% Down to < 2%
- **Why §22 failed in 3.5 — exact four-cause postmortem**:
  The equal-node signal of §22 (`pk_shallow`) was **undeniably real**: **+16.64 Elo pooled (`z = +4.55σ`)** across 8 pilots, and **+13.24 `[-2.14, +28.67]`** over `groupAB` on 512 fresh pairs (`val MSE 0.003456 → 0.003324`; `pk_xl` reached `0.003207`!). It lost on clock *purely* because `build_v35.py:320–715` suffered four massive, avoidable overheads totaling **−14.47% speed**:
  1. **Re-hashed all 16 pawns from scratch on every Eval Cache miss** (~310 cycles even on a PK cache HIT!), ignoring that `b->acc->pawn_key` is *already* incrementally maintained in `make_move_fast`!
  2. **Keyed PK cache by `bkt` (phase bucket)**, inflating miss rate from **14.31% → 18.55%** (22.82% in QSearch).
  3. **Evaluated PK inside QSearch**, which is 48% of post-EC evals and has the worst PK miss rate (22.82%).
  4. **Executed `pk_eval_miss` in C with up to `64 × 4 = 256` 70-cycle `muls.w` instructions!**
- **Two Clean 68000-Native Redesigns**:
  - **Design A (Ultra-Fast Cached PK — Main-Search Only + Zero-`MULS` LUT)**:
    1. Key PK cache directly from `b->acc->pawn_key ^ king_hash[wk][bk]` (**~25 cycles**, zero pawn loop!).
    2. **Drop `bkt` from cache key**: store **2 packed `int16`s (`mg_score`, `eg_score`)** per PK cache entry (`16K × 8 B` = 128 KiB, identical RAM!) and linearly interpolate `((mg * phase + eg * (24 - phase)) >> 5)` (or bucket-select from 2/4 stored values) — **phase-independent 14.3% miss rate!**
    3. **Run PK in main search ONLY** (or test main-only equal-node retention first — cuts PK calls by ~48%!).
    4. Shrink `pk_H = 16` or `24` (still captures most of the 192-feature pawn-king structure!) and replace the C `muls.w` readout with a **tiny 16–24 KiB RAM LUT** (`pk_H × 64 × 2 B`) in 68000 asm — **ZERO `muls.w` instructions!**
  - **Design B (Incremental PK Accumulator — Zero Cache, Zero Hash, Zero Misses!)**:
    Pawn and king moves are only **~20–25% of search moves**! Maintaining a tiny `pk_H = 16` or `24` `int16` accumulator (`32–48 B/ply` = ~2.5 KiB total stack!) updated *only* when `piece == PAWN || piece == KING || cap == PAWN` means **~75–80% of moves copy a pointer with ZERO update work**, and readout takes a single 16-lane LUT scan (~250 cycles vs ~3,000 for main H112) with **zero 128 KiB PK cache RAM**!
- **68000 Cost**: **−1.5% to −2.5% speed** (vs −14.47% in 3.5!), ~0–128 KiB RAM, ~4–8 KiB disk.
- **Expected Gain**: **+8 to +16 net clock Elo** (+13–17 equal-node minus ~3–5 speed cost — and potentially **+20+ equal-node** when trained on 50M+ cleaner WDL data!).
- **Cheapest Falsifier**: First test equal-node Elo of **main-search-only + `pk_H=24` + MG/EG linear readout** at 98k (256 pairs). If it retains ≥ +10 Elo, benchmark Design A vs Design B on the 248-search Max Plus speed suite!

#### 4.3 Matched-Width King Buckets (`H112 × K2/K4`) on 50M+ Data (Fixing §20's Confound)
- **Why §20 failed**: In §20 ([arch_pilot/run_p2_suite.py](file:///home/corban/heracles/heracles/review/measurement/v35/arch_pilot/run_p2_suite.py)), King Buckets cut hidden width `112 → 80` (`kb4_h80`: val MSE `0.003684`, −24.7 Elo) AND trained on only 20M noisy positions (5M per bucket!). Cutting width killed capacity faster than king bucketing helped.
- **Why `H112 × K2` (or `K4`) on 50M–100M data is completely different**:
  - **Steady-state 68000 speed cost is near ZERO!** `K2` (e.g., kings on ranks 1–2 vs 3–8, or castled-queenside vs kingside/center, after horizontal mirroring) only triggers a bucket refresh when a king crosses the boundary (~1–2% of moves!). All other moves do the *exact same* H112 incremental update and readout!
  - **Disk & RAM math**:
    - `H112 × K2` delta-encoded (`base + delta` or Rice-encoded delta rows) adds ~20–30 KiB compressed on floppy (fits if we either trim minor cold assets/code or move to delta-quantized `K2` with fewer levels for the secondary bucket).
    - `g_nnue_w0` doubles from `172 KiB → 344 KiB` (+172 KiB RAM, easily funded by shrinking TT `1.0 → 0.5 MiB` if `D37-R4` is kept bucket-0-only or shared via delta!). Wait: note that `D37-R4` is bucket-specific (`751 KiB`), so `K2` would either need `D37-R4` on the primary castled-king bucket (~80%+ of middlegame moves!) with standard `w0` diff on bucket 1, OR a slim `D37` split.
- **68000 Cost**: **~0.5–1.5% speed** (refresh + bucket-1 non-D37 misses), +172 KiB RAM (reclaimed from TT), ~20–25 KiB disk.
- **Expected Gain**: **+15 to +30 self-play Elo** (directly targets `opp_castle` and king-safety evaluation!).
- **Cheapest Falsifier**: Once the 50M+ corpus (Tier 1.1) exists, train `H112 × K2` (e.g., own-king castled/back-rank vs active/center, or own-king kingside-vs-queenside vs enemy-king same-side/opp-side — wait: **enemy-king same-wing vs opposite-wing** only refreshes on king-file flips across d/e, ~0.5% of moves, and directly solves `opp_castle`!) → equal-node 256-pair test vs plain H112 on the *same* 50M+ data.

#### 4.4 Richer Output Buckets (12–16 Phase/Queen/Opposite-Castle Buckets) + Endgame Evaluator Upgrades
- **Observation 1 (Dormant Hook Already in `nnue.c:646`!)**: [nnue.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/nnue.c#L646-L648) *already* has `#if NNUE_N_BUCKETS == 12` splitting middlegame buckets `4..7` by same-side vs opposite-side kings! With 50M+ data (so 12–16 buckets aren't data-starved), adding 4–8 extra output buckets (e.g., splitting by **queen presence** or **opposite-side castling** or **pawnless/single-rook endgames**) costs **0 runtime cycles**!
  - *RAM note*: `g_nnue_lut` is `56 KiB` per bucket (`8 × 56 KiB = 448 KiB`), so 12 buckets adds `224 KiB` RAM — completely feasible if TT is shrunk `1.0 → 0.5 MiB` (freeing 512 KiB!) or if we quantize LUT inputs to 64 levels (`q >> 3` instead of `q >> 2`) on the 4 rarest buckets (halving their LUT size!).
- **Observation 2 (Endgame Scaling Gaps in `eval.c`)**: [eval.c](file:///home/corban/.gemini/antigravity/brain/28e21118-05e0-440f-9c99-8007c2aa07da/scratch/v35_src/heracles-3.5/engine/eval.c) is still missing several high-frequency drawish endgame recognizers that shallow NNUEs chronically mis-evaluate:
  - **Wrong-colored Bishop + Rook Pawn (`KBP vs K`)** draw check (tiny ~20-line C function!).
  - **`KR vs KRB` / `KR vs KRN` / `KQ vs KRR`** drawish scale factors (~0.35–0.50 scaling when pawnless).
  - **Gradual 50-move rule decay** starting at `halfmove >= 20` (like Stockfish's `eval * (200 - halfmove) / 200`), rather than waiting until `halfmove >= 40` or pawnless!
  - **Exact Rule-of-the-Square** checking friendly-king blocking on the promotion file.
- **68000 Cost**: 0 cycles for endgame recognizers (only fire at `phase <= 6`), 0 cycles for 12-bucket output head.
- **Expected Gain**: **+5 to +15 self-play Elo** (concentrated in long endgame conversions where 3.5 currently plays 139-ply games!).

---

### Tier 5: Ambitious Long-Shots / Paradigm Shifts (The Path Toward 2600+ FIDE)

Once Tiers 1–4 are harvested (plausibly pushing Heracles toward **~2580–2610 FIDE**), breaking through the next ~50+ FIDE ceiling requires rethinking how neural networks and code run on a cacheless 68000.

#### 5.1 Sparsity-Trained Wide 68K-NNUE (`H160–H192` With Explicit Activation Sparsity + Quad/Pair Zero-Skip)
- **The Capacity Wall**: H112 → H128 gained +4.24 equal-node Elo on BIG20 vs −16.21 Elo speed tax, while H144 (even with Split-Q's training tax!) gained **+9.50 `[-12.65, +31.73]`** (`val 0.003394`). Plain dense widening hits a linear speed wall on 68000 because every extra neuron costs both update cycles and readout cycles.
- **The Breakthrough Idea**: On a 68000, a `NE_PAIR_Q128` pair readout takes **~38–44 cycles** (unpack two lanes, clamp, lookup two `g_nnue_lut` entries, accumulate). **Wait: what if both lanes (or 4 packed lanes) are `<= 0`?**
  - Testing a single 32-bit SWAR pair with `tst.l %d0` / checking sign bits of a quad takes only **~10–14 cycles** to skip ALL 2–4 clamped-zero neurons at once!
  - Modern Stockfish (SF16+) exploits ~80–85% CReLU/SCReLU sparsity in L1 via SIMD non-zero index lists. Heracles currently trains with **zero sparsity pressure**, so its lanes are ~40–50% active.
  - **Co-designed sparse 68K-NNUE**: Train `H160` or `H192` with an explicit **L1 activation penalty** (`λ * mean(clamp(acc, 0, 1))`) and **clustered/correlated pair ordering** (permute neurons post-training so pairs/quads co-activate or stay jointly dead together — maximizing joint-zero skip rate to **70–85%**!).
  - Furthermore, update cost can be held down via **delta-sparse L0 weights** (pruning tiny `|w0| <= 1` weights or using wider `H160` only with a fast branch-skip readout where active lanes ≈ 50–60, *fewer* LUT lookups than dense H112!).
- **68000 Cost**: Needs careful prototyping — update cost grows ~`H/112` unless updates also use fused/compressed representations, while readout cost stays **≤ H112**! Disk fits if sparse L0 compresses well under Rice + DEFLATE (sparsity *dramatically* improves Rice/DEFLATE compression!).
- **Expected Gain**: **+15 to +35 net Elo** if H160–H192 on 50M+ data reaches ~+25–40 equal-node Elo at <5–8% net speed cost.
- **Cheapest Falsifier**: Measure current activation sparsity of `W112_s2` on R3 warm boards, then train a sparsity-regularized `H160` on BIG20/50M → check (a) equal-node Elo vs H112, (b) pair/quad all-zero rate after co-activation clustering, and (c) compressed disk size!

#### 5.2 Dual-Network Middlegame / Endgame Split (`H112-MG` + `H112-EG`)
- **The Representation Dilemma**: A single `768 × 112` trunk must simultaneously encode Sicilian king attacks, opposite-side castling storms, bishop pairs, *and* razor-sharp `K+P` opposition, `R+P` Lucena/Philidor geometry, and `Q+P` perpetuals. [style_v32_analysis/full_report.md](file:///home/corban/heracles/heracles/match/style_v32_analysis/full_report.md) proved Heracles's biggest positional gaps are concentrated in endgames (`adv_passer`, `pawn_end`, `queen_end`).
- **The Zero-Cycle-Overhead Split**:
  - Train **two specialist H112 trunks**:
    1. **`H112-MG`** (trained heavily on `phase >= 5`, buckets `2..7`) — gets full `D37-R4` move-diff bank and 6 output buckets (`336 KiB` LUT).
    2. **`H112-EG`** (trained heavily on `phase <= 8`, buckets `0..3`, with WDL-weighted labels!) — uses **only 4–5 piece types** (or full 6 with heavily compressed queen rows), **2–3 output buckets (`112–168 KiB` LUT)**, and **does NOT need a `D37-R4` bank** because endgame positions have few pieces and low branching!
  - **Runtime switching**: Switch cleanly at a fixed phase boundary (e.g., `phase <= 4` or `phase <= 6`, refreshing the accumulator only on the single transition ply where a queen/rook trade crosses the boundary — <0.5% of search nodes!). Smooth continuity across the boundary is enforced by training both nets on an overlapping margin (`phase 4..8`) with identical target scaling and tempo calibration.
  - **Resource Check**:
    - **Runtime speed**: **~0% overhead!** Both nets run the exact same hand-tuned H112 `m68k_hot.S` kernel!
    - **RAM**: Second `g_nnue_w0` (`172 KiB`) + 3 EG buckets (`168 KiB`) minus 3 MG buckets (`−168 KiB`) = **+172 KiB RAM** — comfortably funded by shrinking TT `1.0 → 0.5 MiB` (which §13 proved costs 0 Elo at 98k and frees 512 KiB!) or `768 KiB` TT!
    - **Floppy**: A specialist `H112-EG` (or `H96-EG`) with pruned/zeroed queen rows compresses to **~20–24 KiB** under Rice + raw DEFLATE — fitting right inside the **23.5 KiB free floppy headroom** (or with a minor `pk`/code trim)!
- **Expected Gain**: **+20 to +40 self-play Elo** (effectively doubling neural capacity to **224 specialist features** at **H112 runtime speed**!).
- **Cheapest Falsifier**: Train `H112-MG` (`phase >= 4`) and `H112-EG` (`phase <= 8`, overlapping) on BIG20/50M → test switched evaluation at `phase <= 6` at equal 98k nodes (512 pairs) vs single unified H112!

#### 5.3 Root-Time / Boot-Time Dynamic 68000 Code Generation (Exploiting Zero I-Cache!)
- **The Forgotten MC68000 Superpower**: The 1987 MC68000 has **NO instruction cache and NO branch predictor**. Generating specialized 68000 machine code directly into RAM at boot — or even at the start of a root search (<1 ms!) — requires zero cache flushes and zero OS traps!
- **Concrete High-Payoff Applications**:
  1. **Boot-time unrolled `nnue_eval_m68k` / `n1_sync` per bucket**: Instead of looping or loading `g_nnue_lut_bkt[b]` offsets and checking `p4_eight` masks dynamically, emit tight straight-line 68000 code at boot specialized to the exact trained weights (baking constant `w1 == 0` dead-lane skips and exact `×8` lane shifts directly into the instruction stream!).
  2. **Root-time endgame piece-count specialization**: In deep endgames (≤ 8 pieces on board), generate a specialized tight `eval`/refresh/attack stub knowing which piece types exist on the board (e.g., skipping queen/knight/bishop loops completely in `R+P` and `K+P` endgames).
  3. **Boot-time compressed code**: Unrolling hot loops into RAM at boot *shrinks* the floppy `CODE` resource (freeing more disk space for neural weights!) while running *faster* than generic loops!
- **68000 Cost**: ~10–30 ticks boot time, ~10–25 KiB RAM, **saves** floppy bytes.
- **Expected Gain**: **+2% to +6% exact speed (+4 to +12 Elo)** + extra floppy headroom for larger nets.

#### 5.4 Compact 4-Piece Critical Endgame Bitbases on Floppy (`KPKP`, `KBPK`, `KRPK`)
- **Why this avoids 3-piece WDL's failure**: In F3, 3-piece WDL failed because `KPK` was already exact and `KQK`/`KRK` are trivial for H112. By contrast, **4-piece pawn endgames (`KPKP`, `KBPK`, `KRPK`)** are where shallow neural engines blunder draws into losses or throw away theoretical wins in 150+ ply games!
- **Feasibility**: Using symmetry (king on a1–d4 triangle / pawn on a–d files) + 1-bit WDL (won/draw) + DEFLATE compression on floppy, a `KBPK` bitbase (or exact recognizer + tiny `KPKP` / `KNPK` bitbase) takes only **~4–12 KiB on disk** and probes in ~100 cycles only when `total_pieces == 4` (zero middlegame cost!).
- **Expected Gain**: **+3 to +10 Elo** in real tournament/clock games (huge practical impact in endgame conversions).

#### 5.5 Incremental Attack / Pin Tables or 100% Move-Diff Bank (`D37-R5`) in Reclaimed RAM
- **Leveraging the 512 KiB Reclaimable TT RAM**:
  - **100% D37 Move-Diff Bank (`D37-R5`)**: Extending `D37-R4` (751 KiB, ~99% coverage) to cover remaining long bishop/rook/queen rays eliminates the rare fallback path and simplifies `nnue_apply_both_m68k`'s dispatch check.
  - **Incremental King-Pin / Check-Ray Cache on `Board`**: `in_check`, `is_pseudo_legal`, and `see_ge` currently burn **~4.5–5.5% of all 68000 cycles** scanning 0x88 rays repeatedly at the same node. Caching king pinners/blockers per ply (~32 bytes/ply in `g_ctx`) lets legal-move filtering and check detection (`gives_check`) skip redundant slider scans — potentially **+2% to +3% exact speed (+4 to +6 Elo)** AND enabling cheap **gives-check detection** for capture LMR / QSearch checks!

---

## Part III: Recommended Execution Sequence (Maximizing Compounding Elo)

Because search parameters, calibration, and clock trade-offs all couple to evaluator strength and 68k speed, **order matters**. Here is the recommended phased campaign from Heracles 3.5 (~2530 FIDE) toward **2600+ FIDE**:

| Phase | Target | Concrete Actions | Est. Self-Play Elo | Est. FIDE Gain |
|---|---|---|---:|---:|
| **Phase 1: Immediate Zero-Cycle Lift** | Data, Trainer, Calibration | 1. Quick test of on-disk `big_sf_d8` vs `big_avg`.<br>2. Modernize trainer: power-2.6 loss + EMA + codebook-QAT + **112/112 P4 `×8`-safe constraint** + trainable material skip.<br>3. Add **free spline activation curves** in `g_nnue_lut` (Tier 4.1).<br>4. Generate/ingest **50M–100M+ SF d10–12 + WDL corpus** & retrain H112.<br>5. Tune **per-bucket tempo & gain** `T[0..7], g_pos[0..7]`. | **+40 to +75** | **+17 to +32** |
| **Phase 2: Modern Depth-12 Search** | `search.c`, `tt.c`, `eval.c` | 1. Fix dead `q_lazy` in `quiet.h`.<br>2. Add 1-bit `TT_PV` + depth-weighted TT replacement.<br>3. Add upcoming-repetition detection (`has_game_cycle`).<br>4. Test `cut_node` LMR, `NMP` verification (`d>=12`), SEE-gated check ext, `ply-4 conth`, `soft` RFP, `seehist`, sorted `bad_caps`, capture LMR/futility.<br>5. Add missing `eval.c` endgame draw recognizers (`KBPK`, `KRvKRB/N`, 50-move ramp).<br>6. Run **full joint SPSA** over all ~35 search params. | **+35 to +65** | **+15 to +27** |
| **Phase 3: Bit-Exact 68k Speed Surge** | `ab_entry`, `m68k_hot.S`, `correction.h` | 1. Move `ab_entry`'s 5 local move arrays into `g_ctx` + enable `-DSEARCH_I16` + eliminate `linkw %fp,#-484` & `jsr __mulsi3`.<br>2. Implement **fused capture `n1_sync_cap`** (37.4% of updates!).<br>3. Shift-based gravity decay in `learn_quiets` / `ab_entry`.<br>4. Astra Entry 30 #2/#3 (`skip_quiets` jump + fused `partition_ch`) + fast-path `apply_endgame_scaling` in asm.<br>5. Optional: update `ab_entry.S` once search is frozen. | **+20 to +40**<br>*(+10–20% speed)* | **+8 to +17** |
| **Phase 4: Next-Gen 68k Neural Architecture** | Breaking the H112 Ceiling | Pick the highest net-clock winner among:<br>• **Dual-Net `H112-MG + H112-EG`** (0% speed cost, 224 specialist features; Tier 5.2)<br>• **Redesigned §22 PK Residual** (incremental/cached, `pk_H=16..24` zero-`MULS` LUT, main-only, <2% speed cost; Tier 4.2)<br>• **Matched-Width `H112 × K2` King Buckets** on 50M+ data (Tier 4.3)<br>• **Sparsity-Trained `H160–H192` + Zero-Skip** (Tier 5.1) | **+20 to +45** | **+8 to +19** |
| **Phase 5: Tournament Clock Polish** | Cyclic 40/2 TM | Budget-neutral **SPSA cyclic-clock TM** using `root_best_nodes` dominance (0.744 AUC signal!) + aspiration fail-high `depth - 1` + final 2,400-game Max Plus verification. | **+10 to +25** | **+4 to +11** |

> [!TIP]
> **If you only run THREE experiments this week** for maximum insight-per-hour:
> 1. **Engine / 68k Codegen (`ab_entry` surgery)**: Move `bad_caps` / `quiets_tried` / `tacts_*` out of `ab_entry`'s stack into `g_ctx`, enable `-DSEARCH_I16`, and fix `correction.h:98`'s accidental `jsr __mulsi3` — measure immediate Max Plus speedup on frozen 3.5!
> 2. **Neural / Zero-Cycle (`big_sf_d8` + Free LUT Splines + 112/112 P4 Safety)**: Train H112 on the already-on-disk `big_sf_d8` with power-2.6 loss, 4-knot spline LUT curves (`g_nnue_lut`), and the P4 `×8` constraint → zero speed loss (actually *faster*!) and immediate validation of the highest-leverage neural levers.
> 3. **Search (`TT_PV` + `has_game_cycle` + `q_lazy` fix)**: Three surgical, low-risk C edits directly targeting frozen 3.5's verified blind spots (depth-12 PV protection, 74.3% threefold-repetition draw rate, and the dead `quiet.h` threshold).
