# Future Ideas — Untested & Promising Leads

**Project status · 2026-12-25 · COMPLETE (Heracles 3.6 locked).** [Heracles 3.6](../heracles/releases/README.md) is the final release: **87.04% (+330.9 [+316.5, +346.2] self-play Elo)** vs released 3.3 in [2,400 cyclic 40/2 games](../heracles/review/measurement/v35/speed/final33/plan.md) (**~2,597 FIDE-equivalent**) at **890.17 68000 counts/s** (+78.2% over 3.5). The entries below are preserved as the project's historical idea tracker.

This is the central project-wide tracker for **untested, speculative, or partially-tested
ideas** for Heracles (the 68K chess engine) and Max Plus (the Macintosh Plus emulator).
It is intentionally separate from `docs/FUTURE_EXPERIMENTS.md` (which tracks concrete Max Plus
performance experiments) so that both emulator ideas and engine ideas live in one visible place.
See [Tried Ideas](TRIED_IDEAS.md) for the record of completed trials and their outcomes.

**Parallel engine research:** [§4 — Controlled approximation: agent handoff](#4-controlled-approximation--agent-handoff).

**Heracles 3.5 campaign · 2026-12-21 · COMPLETE.** [Final release & 1,200-pair cyclic 40/2 match](../heracles/review/measurement/v35/final/README.md): **Heracles 3.5 (`v35_d37r4_p22`) scored 72.04% (+164.4 [+153.0, +176.2] self-play Elo, 1,319/820/261)** against [released 3.3](../heracles/review/measurement/method/v33/README.md) in 2,400 Max Plus games (0 flags, 0 illegal moves, all 333,720 turns matched host C replay bit-for-bit) — an indirect **+69.6 ± 15.9 Elo** over [locked 3.4](../heracles/review/measurement/v34/final/README.md) at **+14.00% higher live 68000 speed** (509.8 vs 447.2 counts/s; +13.91% on the 248-search fixed-work suite) with **24,064 bytes free** on the 800 KiB floppy. Shipped winners: **§11** (tempo bias), **§13** (1.0 MiB TT + 512 KiB EC + 751 KiB D37-R4 bank), **§16** (Group A+B SPSA), **§19** (raw DEFLATE `CODE 2` loader), integrated onto GPT-6.3 Astra's `W112_s2-loop` (`P20 + P21`) + `P22` flags. Deferred to 3.6: **§18** (40M+ corpus scaling) and **§22** (cached Pawn-King residual, which gained +13–17 Elo at equal nodes but lost −14.47% speed on 7.83 MHz 68000). Cleanly rejected: **§12, §14, §15, §17, §20, §21, §23, §24**.

Six proposals originally prioritized for 3.5:

1. [Separate positional evaluation from tempo](#11-separate-positional-evaluation-from-tempo) — **[PROMOTED → 3.5]**
2. [Train H112 on competing moves](#12-train-h112-on-competing-moves) — **[REJECTED]**
3. [Trade transposition table space for faster H112 updates](#13-trade-transposition-table-space-for-faster-h112-updates) — **[PROMOTED → 3.5]**
4. [Learn when to spend more time](#14-learn-when-to-spend-more-time) — **[REJECTED]**
5. [Test variable-width NNUE in quiescence](#15-test-variable-width-nnue-in-quiescence) — **[REJECTED]**
6. [Retune search for H112](#16-retune-search-for-h112) — **[PROMOTED → 3.5]**

Two targeted follow-ups:

7. [Vary the parent correction in the Q2 shortcut](#17-vary-the-parent-correction-in-the-q2-shortcut) — **[REJECTED]**
8. [Measure how H112 scales with training data](#18-measure-how-h112-scales-with-training-data) — **[TRIAL → 3.6 lead]**

Six architectural and capacity proposals (2026-12-21):

9. [Free 20–28 KB of floppy space via boot-time code compression and dead-code pruning](#19-free-2028-kb-of-floppy-space-via-boot-time-code-compression-and-dead-code-pruning) — **[PROMOTED → 3.5]**
10. [Factorized king buckets on 20M–40M+ positions](#20-factorized-king-buckets-on-20m40m-positions) — **[REJECTED]**
11. [Multiply-free deep NNUE (L2) via SWAR-32 packed RAM-LUTs](#21-multiply-free-deep-nnue-l2-via-swar-32-packed-ram-luts) — **[REJECTED]**
12. [Cached heavy Pawn-King residual subnetwork](#22-cached-heavy-pawn-king-residual-subnetwork) — **[TRIAL → 3.6 lead; excluded from 3.5 on 68000 clock]**
13. [Zero-per-node-cost online test-time calibration in RAM](#23-zero-per-node-cost-online-test-time-calibration-in-ram) — **[REJECTED]**
14. [Shared multi-consumer accumulator signals](#24-shared-multi-consumer-accumulator-signals) — **[REJECTED]**

**Common control for §§11–24:** [locked 3.4 H112](../heracles/review/measurement/v34/final/README.md#what-is-frozen)
(`W112_s2-loop-p1-joined`, BIG20 seed 2). Use matched training seeds and
color-reversed opening pairs. Screen search and evaluation changes at 98,304
counts per move; test time allocation under a shared clock. Measure 68000
cost and check the 4 MiB RAM and 800 KiB boot disk limits. Freeze each
challenger before fresh cyclic 40/2 games on Max Plus. Report paired 95%
intervals and test combinations directly before crediting combined gains.

**Heracles 3.4 experiments · 2026-12-20.** In suggested priority order, following
[Nicholas Carlini's Pentium Pro experiment](https://nicholas.carlini.com/writing/2026/algorithmic-improvements-chess.html):

1. [Cheaper correction history and per-color non-pawn keys](#5-cheaper-correction-history-and-per-color-non-pawn-keys)
2. [Lazy evaluation from the parent score and a tapered PST delta](#6-lazy-evaluation-from-the-parent-score-and-a-tapered-pst-delta)
3. [On-policy NNUE training at tournament depth](#7-on-policy-nnue-training-at-tournament-depth)
4. [Joint calibration of evaluation and search](#8-joint-calibration-of-evaluation-and-search)
5. [Jointly trained tapered PST residual](#9-jointly-trained-tapered-pst-residual)
6. [Direct PeSTO and NNUE blending](#10-direct-pesto-and-nnue-blending)

**3.4 trial record:** [experiments, results and replay commands](../heracles/review/measurement/v34/README.md)
· [designs and decision rules](../heracles/review/measurement/v34/plan.md).
The parent is released **3.3** (`ff127dd8` with `HERACLES_V33`).
The earlier X01 factorial effects below are reference measurements.
The [combined player](../heracles/review/measurement/v34/README.md#i1--the-combined-player)
keeps the 3.3 network and adds continuation ordering, singular extensions,
main-search correction and the parent-only Q shortcut. At equal counts it
scored 497/768/271 vs 3.3 in 768 new pairs, **+51.49 [+39.68, +63.42]**
self-play Elo. It costs 9.17% more time/count on Max Plus.
In the decisive [cyclic 40/2 match](../heracles/review/measurement/v34/README.md#r3--cyclic-402-on-max-plus)
it scored **136/271/105, +21.1 [+1.7, +40.6]** on 256 fresh pairs
against the archived 3.3 disk. No illegal moves or flags. This
[candidate](../heracles/review/measurement/v34/README.md#rebuilding-the-candidate)
is the frozen I1 control for subsequent network tests.

**Network width follow-up:** [W2](../heracles/review/measurement/w2/README.md)
ports the [W1](../heracles/review/measurement/width/README.md) H64 to this
candidate. H64 fits losslessly with a measured 6.00% time/count cost.
It [beat I1 on Max Plus](../heracles/review/measurement/w2/evidence/clock.json)
at cyclic 40/2, 158/232/122, **+24.5 [+2.7, +46.5]** on 256 reversed
pairs. H64 became the control for wider networks. With two seeds per width at 98k,
[H80 gained +23.96 Elo and H96 a further +26.00](../heracles/review/measurement/w2/README.md#games-at-matched-precision)
in their respective head-to-head comparisons. The direct H96 vs H64
estimate is +53.00 [+41.92, +64.19] against an estimated 21.09 Elo
time cost. In the [cyclic 40/2 match](../heracles/review/measurement/w2/README.md#h96-vs-h64--cyclic-402)
H96 scored **147/239/126, +14.3 [−7.4, +36.0]**. That result was
inconclusive. W3 used its paired variance to size the next clock match.

**[W3 H112 vs H96](../heracles/review/measurement/w2/extension.md#h112-strength-at-98304-counts).**
The trained H112 costs 4.89% more time/count than H96 on Max Plus
with the full TT and no move-difference bank. H112 gained **+12.39
[+1.12, +23.69]** Elo against H96 at 98k, narrowly clearing the
12 Elo threshold. The interval includes the 9.71 Elo speed cost.
Against H64 it gained +63.29 at a cost of 30.80, very close to
H96's projection after speed. This qualified H128 for testing.

**[Stop widening on BIG20](../heracles/review/measurement/w2/extension.md#where-the-extra-width-stops-paying).**
H128 fit at full precision but gained only **+4.24 [−6.62, +15.11]**
over H112, below its estimated 16.21 Elo speed cost. The projected
margins over H64 after speed were +31.91 / +32.49 / +30.42 for
H96 / H112 / H128. H112 won the W3 selection.

**[H112 won the width comparison](../heracles/review/measurement/w2/extension.md#h112-vs-h64--cyclic-402).**
At cyclic 40/2 on Max Plus it beat the unrolled H64 in 1,200 fresh
reversed pairs, **733/1,095/572, +23.3 [+13.1, +33.6]** self-play Elo.
The [locked 3.4 engine](../heracles/review/measurement/v34/final/README.md)
includes [lane rematching](../heracles/review/measurement/architecture/wide_pairs/results.md)
and [N1's optimizations](../heracles/soft/next/README.md#measured-player-results).
It searches 3.506% more counts per second at fixed work than the
original W3 H112. In the [direct test against released 3.3](../heracles/review/measurement/v34/final/README.md#34-vs-released-33)
it scored **63.31%, +94.8 [+84.1, +105.7]** self-play Elo in 1,200
fresh reversed pairs at cyclic 40/2. This is the baseline for 3.5.

**[Does the wider network need more data?](#18-measure-how-h112-scales-with-training-data)** The old H48 BIG20 vs BIG10 match
(+2.03 [−4.50, +8.56] at 100k) cannot settle this for H112. The six
[BIG20 inputs](../heracles/review/measurement/w2/evidence/models.json)
already include all three available `big_avg_part00..02.epd` shards.
At H112, compare BIG10 and BIG20 using the same two seeds and a common
held-out set. Include a matched-update control: 40 epochs on BIG10 is
roughly 20 on BIG20. This tests whether the last 10M positions helped;
to test the limit *above* BIG20, add fresh, deduplicated positions
with comparable labels. Decide by reversed 98k pairs at fixed width
and calibration. More data need not cost runtime, but recheck the
actual compressed size, bounds and guest speed before selection.

**2026-12-18 · [TRIAL] [Learning the primitives of the evaluator](../heracles/recursive/ORIGIN.md).**
Original question, rationale, discrete backward pass, conflict-driven
architecture growth, programmatic and AI-guided variants, and criteria
for testing skill on X01. [First experiments](../heracles/recursive/README.md):
backtracing found influential neural writes, but edits to a shared program
often changed different decisions from those used to train it.

**Revised priorities after [review](RECURSIVE_REVIEW.md) and
[R04–09](../heracles/recursive/control/README.md).** Keep X01 and
the backtrace. The R05 nominee missed the fresh-game threshold;
R06 showed that the short and deeper games exercise different parts
of the search. Use whole-player games for selection and defer
shared-cell training against d10.
The difference between opposite edits *does* carry sign information
when chosen by a second engine. Its advantage over a simple shrinkage
control remains unresolved. Extra search, reduced search, side-to-move
offsets and score shrinkage belong in the comparisons.

1. **Search control.** [R05 state swaps](../heracles/recursive/control/evidence/carry.json):
   for two learned reductions, bringing over **just the past** reproduced
   about 90% of the first different submissions in short games. On the
   same turns, switching just the current search rule reproduced only
   about 9%. At [16,384 counts](../heracles/recursive/control/README.md#r06--exposure-at-training-depth)
   half the pairs differed before the mover had any history. Among
   warm differences the past alone reproduced 137/253; 90 required
   both changes. [R10–12](../heracles/recursive/reply/README.md)
   separated the cold-neutral reply signal from X01's ordinary
   history. It found local cutoffs and reached actual submissions;
   using it in ordering and in reductions had interacting effects.
   The learned veto hasn't beaten the simple policy convincingly.
   [R13–14](../heracles/recursive/cost/README.md) found that even
   bounded joint ordering costs 4.65% extra at 98k on Max Plus.
   [R15–16](../heracles/recursive/state/README.md) learned a byte of
   memory for reductions. The byte and dense versions changed equally
   many X01 moves, often differently. Both fit, with no clear speed
   advantage for the byte. Preserve sharing across origins: keeping only the
   exact last winning move missed 152 of the 261 positive recoveries
   within four recent addresses. For a sparse ordering program,
   compare the **actual** new choices, misses and newly introduced
   swaps with the full scan. Keep numeric SPSA independent.
2. **Program structure.** [R07](../heracles/recursive/control/R07.md) successfully reused an
   intermediate table to improve local depth allocation, but it lost
   information for a separate risk prediction. [R08](../heracles/recursive/control/R08.md)
   jointly trained the two consumers. This recovered predictive
   information at some cost to direct action. For the next graph,
   let consumers bypass a shared symbol when a cheap raw input
   suffices. [R09](../heracles/recursive/control/README.md#r09--a-number-emerges-from-the-tables)
   recovered a numerical order among learned symbols. R10 found a
   crossing that rules out extracting a single comparison in general;
   its separately trained ordered rule could be run backwards. R12
   saved 69% of C reads at 98k, worth 1.84% of guest time on R13's
   different warmup. R15's learned state transition beat last-write
   memory at copying reductions, but matched only 49% of the dense
   table's departures from X01 and 59% of its joint ordering swaps.
   [R17–18](../heracles/recursive/depth/README.md) improved agreement
   with deeper cutoff tests by training directly under a work constraint.
   All active states asked for more depth at d3 and less at d5–6 before
   the clamp. Hit alone got 101 net corrections to joint's 117; the
   R15 state with new numbers got 130.
   [R19](../heracles/recursive/depth/README.md#what-was-missing-from-the-price)
   found that later moves more than consumed the savings on lost
   cutoffs. [R20–21](../heracles/recursive/caller/README.md) included
   blanks, replayed the whole remaining loop, changed the budget and
   compared depth curves, history and learned memory. No compelling
   evidence that the state beats cheaper signals. All 15 rules improved
   agreement on the tested move and lost agreement on its caller on
   check. [R24–25](../heracles/recursive/referee/README.md) showed
   that a deeper search can repeat the very reduction it is judging.
   Canceling just that reduction in the referee reversed the caller
   verdict for all 15 programs at +1,+2. Adding two more plies nearly
   removed this pattern and reversed the isolated move verdict. The
   raw minimum over two judges inherited one judge's optimum on every
   wiring because it offered much less room for gain.
   **Next test the direction of the resulting root change.** Freeze
   programs and vote definitions before looking. Starting from the same
   warm state, compare interventions where the judges disagree with
   matched agreement controls. Follow all changed submissions including
   third moves and price the full trajectories. Require an independent
   outcome on the rival moves; measure whether either label predicts it
   better than simple extra search or knowing the direction of the depth
   change. Budget enough examples for rare root switches and cluster
   by opening. Keep games and independent timed Mac validation decisive.
   Park extra reply state and unscaled worst-judge optimization for now.
   [R22–23](../heracles/recursive/caller/README.md#r23--who-got-to-pick-the-stopping-point)
   also found strong selection bias when one search chose the depth
   for a cost comparison. Use fixed targets with explicit treatment
   of stops. Show reciprocal estimates when a target depends on the
   observed run. Charge actual lookups in the guest and require games
   before accepting the cost of a new structure.
3. **Evaluator.** Sample both rival lines and interior boards, separate
   score calibration from new knowledge, retain perspective and bounds.
   Learn programs against differences as well as absolute values, with
   directional labels from a separate engine. Test their full deployment.
   Use teacher disagreement to request another opinion before inventing
   a feature.
4. **Parked, not disproved.** Once a cheaper objective predicts games,
   try the same shared cell on every occurrence in a restored search,
   including turns whose winning leaf did not use it. Compare single
   cells with the actual joint action of two. Do not assume additivity.
   Refit after accepted changes.

## Status legend

- **[IDEA]** — proposed, not yet tested
- **[TRIAL]** — early trials done; results mixed / promising / qualified
- **[IN PROGRESS]** — active experiment by an agent; results pending
- **[PROMOTED]** — promising enough to become a concrete implementation plan
- **[REJECTED]** — tested and did not pan out; kept for institutional memory

## How to add an idea

Append a new section using the template at the bottom of this document. Include at minimum:
hypothesis, why it might matter on the Mac Plus constraints (7.83 MHz 68000, 4 MB RAM,
800 KB floppy, ~640 NPS), what was actually measured, artifacts/scripts paths, verdict, and
the next smallest experiment that could falsify or confirm it.

---

## 1. Superoptimization

**Status:** [IDEA] — worth a bounded pilot, starting with NNUE neuron pairing.  
**Date:** 2026-12-16  
**Existing sources:** `heracles/mac/m68k_hot.S`, `heracles/engine/nnue.c`,
`heracles/engine/nnue_config.h`, `heracles/engine/search.c`.  
**Existing tools:** `heracles/match/profile_68k.py`, `heracles/match/bench_68k.py`.

### Hypothesis & assessment

Search offline for cheaper MC68000 instruction sequences **and data layouts** that preserve
the engine's decisions at fixed search depth. The Mac Plus is a favorable target: one fixed
CPU, no caches or branch predictor, relatively predictable instruction costs, and a small
set of frequently repeated kernels. Only the winning code and data need to ship. Max Plus
already provides a way to check whether a local saving survives a complete search.

The strongest opportunity may be changing what the instructions operate on. Heracles already
does this by scaling weights by four and interleaving lookup-table entries so packed activations
double as byte offsets. A search that holds data layout fixed would miss that solution.
Conversely, `SWAR_QUIET_8` already loads the previous accumulator, subtracts one feature,
adds another and stores the result in batches of eight longs. With a 16-bit bus, much of that
cost is unavoidable unless we eliminate a memory transfer. Start elsewhere.

### What was measured

**Architecture review only.** No candidates generated, cycle savings measured or equivalence
checks run. As context, `heracles/README.md` reports 582 → 598 NPS on the six-position 3.1 → 3.2
benchmark after manual search optimizations. At 598 NPS, 7.8336 MHz gives ~13,100 nominal
cycles/node before clock scaling. This is a budget for estimating impact, not an Elo forecast.

**2026-12-17 baseline for this pilot:** the [architecture trials](../reports/Heracles%20architecture%20trials.md#optimization-handoff)
froze [SprintAD and its 203 exact-work checks](../heracles/trials/README.md).
On its 56 timing searches, 2,406,719 full readouts averaged 42.62 LUT words each.
`nnue_eval_m68k` accounted for 11.69% of guest PC samples there and 7.33% on
the late-history lines. Use both workloads to measure savings; keep any
layout-training inputs separate from the checks.

### Smallest experiment: reorder the existing 48 hidden neurons

`NE_PAIR_Q128` processes 24 pairs per perspective, **48 pairs per full evaluation**. Its
branches treat the lanes differently: the packed sign bit permits an early high-lane skip,
and a negative low lane can require a borrow correction. Pairing and orientation may therefore
change execution cost even when the neural function is identical.

1. Trace the 48 signed activations for both perspectives on actual full evaluations during
   search. Count full evaluations per node: TT hits, lazy cutoffs and the eval cache mean
   that many nodes never reach this kernel. Split tuning and validation traces by game.
2. Replay every ordered neuron pair through a cycle model of the **existing** macro, including
   packing, zero, borrow and saturation cases. Sum costs over both perspectives. For each
   unordered pair retain the cheaper orientation, then solve a minimum-weight perfect matching
   on 48 vertices. This gives the cheapest 24 disjoint pairs for the sampled additive cost model.
3. Compare the chosen layout with the original on held-out traces. For example, 8 cycles saved
   per pair would save 384 cycles per full evaluation. Multiply by measured evaluations/node
   before judging the opportunity. If the held-out saving is negligible, stop before changing
   the exporter: the activation statistics may offer little room for improvement.
4. If promising, apply one permutation at export to L0 weights, biases and corresponding
   output weights in **both perspectives and all eight buckets**. Regenerate packed data and
   check arithmetic bounds and compressed size. No retraining or runtime shuffle is needed.

### If the pilot warrants further work

- **Profile first.** Rank blocks by total guest cycles and plausible removable cost. Inspect
  Retro68 output for `qsearch`, TT probes, packed move decoding and narrow arithmetic alongside
  hand-written kernels. For short move lists, setup and register saves may cost more than the
  tight `pick_best_move_m68k` scan. For `NE_PAIR_Q128`, try branch layouts and pairings together.
- **Keep synthesis local.** Enumerate short replacements or mutate a known-good sequence.
  Specify valid inputs, live registers and flags, and allowed memory accesses. Use engine facts
  such as 0x88 square ranges only where guaranteed. Reject candidates cheaply on recorded inputs;
  use exhaustive checks for small domains or bit-vector equivalence for packed arithmetic.
  Feed counterexamples back into the test set. Traces estimate cost; they do not prove correctness.
- **Budget cycles and bytes separately.** Keep alternatives that trade expected guest cycles
  against code size. Track compressed application bytes and expanded RAM separately against the
  ~150 KB application target, 800 KB floppy and 4 MB machine. Include instruction fetches,
  addressing modes and taken/untaken branches in the model. Host JIT throughput is not the metric.

### Recommended methodology

For optimizing Heracles itself, use classical superoptimization, not
[AlphaDev](https://www.nature.com/articles/s41586-023-06004-9)-style reinforcement learning.
AlphaDev trained an agent at large compute cost to improve tiny branchless sorting kernels that
run trillions of times in LLVM's standard library, partly because modern x86 latency is noisy and
hard to predict. Heracles has a handful of kernels that ship once, and the 68000's documented,
deterministic timings mean a candidate's exact cost can be computed from a table. A learned
value network would rarely repay its training cost here. (Reportedly, follow-up work found
comparable sorting results with much cheaper search; verify before citing.)

In rough order of expected payoff per hour:

1. **Profile.** Measure guest cycles per function and full evaluations per node before choosing a
   target. Search-level changes may still outweigh any kernel saving.
2. **Solve layout problems exactly where possible.** The neuron pairing above is a minimum-weight
   perfect matching: optimal in milliseconds, no heuristic search. Table grouping, field order and
   similar choices may fit small integer-programming models.
3. **Enumerate short hot sequences** (about 5–8 instructions), in the style of Massalin's original
   superoptimizer (ASPLOS 1987, on the 68020). Restrict opcodes and addressing modes, since the
   68000's addressing modes make the space explode. Score candidates with an exact cycle table,
   reject most on recorded inputs, then prove equivalence with a bit-vector solver such as Z3.
4. **Use stochastic search for longer sequences** (about 10–30 instructions), as in
   [STOKE](https://arxiv.org/abs/1211.0557): MCMC seeded from the existing code. It accepts
   temporarily worse programs, which is most of what AlphaDev's search provides, at far lower cost.
5. **Propose representation changes by hand or with an LLM.** The largest past wins (scaled
   weights, interleaved LUT rows, packed activations as byte offsets) came from these, and no
   local superoptimizer would find them. Gate each one with the checks below.

Worth borrowing from AlphaDev: score whole candidate programs on correctness plus total cost,
use test cases as a cheap filter before formal checking, and treat optimization as search over
edits (as in [§2](#2-ai-guided-superoptimization-across-functions-and-data-layouts)), but with
conventional search rather than a trained agent.

### Verification & verdict

Compare baseline and candidate evaluations against the C reference, including incremental
updates and full refreshes. Check move order and tie-breaking for search changes, run perft for
move changes, then require identical best move, score and node count at fixed depth with time
cutoffs disabled. Benchmark uninstrumented binaries on held-out openings, middlegames and endings
under identical Max Plus timing settings. Confirm material gains independently in MAME before
timed self-play. Equal-time searches may legitimately diverge if one finishes more work.

**Qualified yes.** A repeatable 3–5% whole-engine gain would justify investing in reusable
tooling; this is a proposed decision threshold, not a prediction. Keep cheap verified wins even
below it. If profiling shows little removable cost, favor representation changes over a general
superoptimizer. Training for cheaper activation patterns is a separate follow-up: it changes
the learned function and needs playing-strength tests rather than an equivalence claim.

---

## 2. AI-guided superoptimization across functions and data layouts

**Status:** [IDEA] — potential standalone research project extending [§1](#1-superoptimization).  
**Date:** 2026-12-16  
**What was measured:** Design proposal only. No model, search strategy or speedup tested.  
**Starting points:** `heracles/engine/nnue.c`, `heracles/mac/m68k_hot.S`,
`heracles/match/profile_68k.py`, `heracles/match/bench_68k.py` and historical engine revisions.

### Hypothesis: use AI for move ordering in program search

A local optimizer can miss a win when several changes must land together. Scaling an activation
alone gives the wrong lookup address; interleaving table rows alone breaks existing consumers.
Together, with the right indexing instructions, they can eliminate work on every evaluation.
Even a correct intermediate layout may be slower until its consumers are optimized.

Treat an implementation as a chess position and coordinated rewrites as moves. Can a learned
policy put promising moves near the front of the queue often enough to beat conventional search
**in the same wall-clock budget**? The policy can miss the best move. Correctness remains a hard
requirement for every accepted implementation. All guidance runs offline; only the winning code
and data count against the Mac Plus's ~150 KB application target, 4 MB RAM and 800 KB floppy.

### Design: make coordinated changes searchable

1. **Define the moves.** Start with a parameterized kernel generator. Record which producers,
   consumers and invariants depend on each representation choice. A change to accumulator scale
   must update weight/bias preparation, refresh, incremental updates, clipping and LUT indexing
   together. Generate a complete compatible variant before judging it. Keep an independent
   reference evaluator outside the rewrite system.
2. **Separate invention from selection.** A coding LLM could occasionally propose new rewrite
   families. A decision model such as [Clef-flash](https://blog.cloudflare.com/clef-decision-models)
   or [Microsoft Decision 1.1](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision)
   could rank a short list of legal choices given hot-path frequencies, memory traffic, register
   pressure, size limits and prior results. Neither model has demonstrated this skill on Heracles.
3. **Spend guidance sparingly.** Allocate a batch of local search to a layout or fusion strategy
   per decision. Let native code enumerate instructions, assign registers and estimate guest
   cycles. A model call per instruction mutation could cost more than evaluating the alternatives.
   Cache equivalent variants and reserve some exploration for low-ranked or temporarily slower
   families. Start with a diverse beam search; try population search or Monte Carlo tree search
   if promising branches routinely get pruned too early.
4. **Learn from the search.** Log the parent, transformation, verification outcome, guest cycles,
   bytes and host time, including failed and randomly explored branches. Record both immediate
   savings and the best descendant found under a fixed additional budget. The latter can teach a
   small local model to recognize a layout that enables a later win. Compare a simple tree-based
   ranker with general decision models before investing in specialized neural training.

### Smallest experiment: can guidance recover a known optimization faster?

Use a pre-interleaving NNUE revision as input and keep the later `NE_PAIR_Q128` solution out of
the prompts. Vary activation scale, LUT grouping, pointer advancement, branch order and unrolling.
Use §1's exact neuron matching where applicable. If the generator already encodes the winning
layout as an option, this tests **selection**, not independent invention of the transformation.

- **Cheap first test:** enumerate a tractable subset once and hide the costs. Replay search with
  random ordering, a hand-written 68000 cost heuristic and model guidance. Give each the same
  legal moves and reveal measured costs only for explored variants. Compare how many evaluations
  it takes to reach a known target across several seeds. If ranking adds no signal, stop here.
- **End-to-end test:** run the strongest baseline and guided search live with identical generators,
  local optimizers and verification. Compare best verified cycles at equal elapsed time, including
  inference, compilation and testing. Report model cost, candidate count, code/data bytes and
  held-out trace results. A smaller candidate count alone does not establish a speedup.
- **Transfer test:** try an unseen family such as the 3.2 `make_move_search` fusion or register-cached
  Zobrist updates. Hold out entire kernels or revisions, not just positions from the same kernel.

### Verification & verdict

When representations differ, compare decoded logical state at boundaries rather than raw bytes.
For NNUE, compare incremental updates with full refreshes and check integer scores against the
original evaluator. For move changes, check order, make/unmake restoration and hashes. Apply §1's
equivalence and whole-engine gates; distinguish proofs from differential test coverage. Measure
guest cycles on the 7.83 MHz target separately from host time spent finding the implementation.

**Worth a pilot.** Continue if guidance reliably reaches a verified target sooner or finds wins
the best unguided search misses at equal cost. If both methods recover the same wins equally fast,
keep the coordinated rewrite generator: it may be doing most of the useful work on its own.

---

## 3. Zeus — coordinated superoptimization with learned guidance

**Status:** [IDEA] — possible research side project; novelty unconfirmed, open for feedback.  
**Date:** 2026-12-16  
**What was measured:** No Zeus implementation, training runs or benchmarks yet.  
**Starting points:** [§1](#1-superoptimization), [§2](#2-ai-guided-superoptimization-across-functions-and-data-layouts),
`heracles/mac/m68k_hot.S`, `heracles/match/profile_68k.py`, `heracles/match/bench_68k.py`.

Zeus would be an offline system for finding faster, equivalent 68000 programs, including
**coordinated changes to data layouts and the code that consumes them**. The name comes from
Zeus, father of Heracles: the chess engine would be its first application and a source of real
optimization problems. Section 2 asks whether AI can guide a single search. Zeus would add a
narrower question: does experience from earlier searches make later searches cheaper, and when?

Learning from one's own search results is **not a new idea**. Expert iteration, AlphaDev and
online-tuned cost models in tensor compilers already do versions of it (see prior work below).
Zeus should be treated as a careful empirical study on a well-controlled target, not as a new
learning method. Its most distinctive parts are likely to be the coordinated rewrite generator
and the benchmark, rather than the training loop.

### What would Zeus learn?

Consider a change to the layout of a lookup table. A correct first implementation might need
extra address calculations and run slower. A subsequent change to the way the caller represents
an index might eliminate those calculations throughout a hot loop. A policy rewarded only for
immediate cycle savings may learn to avoid the first change. A policy rewarded for the best
verified result reachable within a fixed further search budget might learn when it is worth
making. This is essentially a value estimate, as in AlphaDev; the open question is whether it
helps on coordinated layout changes and transfers to unfamiliar code.

1. **Search.** A program generator supplies compatible rewrites, including coordinated changes to
   data layouts and their consumers. A policy ranks which branches deserve more search time.
   A conventional superoptimizer handles instruction selection within each branch.
2. **Measure.** Record the parent program, edit, correctness checks, guest cycles, bytes and host
   search cost. Keep failures and randomly explored branches alongside successes. Give sampled
   alternatives equal follow-up budgets so the policy's favorites do not earn better labels simply
   because they received more search time.
3. **Refine.** Retrain on comparisons between alternatives, replaying earlier examples. Compare
   policies trained on immediate savings with policies trained on downstream results, and
   progressive retraining with one-time training at matched cost. Keep correctness checks
   independent of the policy.

The policy need not be a large model. A small tree-based ranker may be enough, and a decision
model such as [Clef](https://blog.cloudflare.com/clef-decision-models) should have to beat it
to justify its cost. Results tied to one vendor's model are likely to date quickly.

### Why start with the Macintosh Plus?

The original 68000 has documented, largely data-independent instruction timings, no caches and
no branch predictor, and Max Plus can replay searches deterministically. That makes it possible
to build small rewrite spaces where **every legal variant can be measured exactly**, so a
policy's choices can be scored against the true optimum. This is harder on modern processors.
Heracles supplies hand-tuned code with real constraints: 7.83 MHz, 4 MB RAM, an 800 KB floppy
and a roughly 150 KB application. Only the selected code and data ship. Check timing against
MAME and distinguish formal equivalence proofs from differential test coverage.

The same properties are a limitation: results on a cacheless 1979 CPU may not carry over to
modern hardware, and reviewers would reasonably ask. A second, more current target (or a
cycle model such as `llvm-mca`) would be needed before claiming generality.

### Prior work

Closely related work, which any write-up must position against:

- **Superoptimization.** Massalin (ASPLOS 1987) introduced superoptimization, on the 68020.
  [STOKE](https://arxiv.org/abs/1211.0557) (Schkufza et al., ASPLOS 2013) uses MCMC search that
  already accepts temporarily worse programs; [Bunel et al. (ICLR 2017)](https://arxiv.org/abs/1611.01787)
  learned its proposal distribution.
- **Search with learned value estimates.** [AlphaDev](https://www.nature.com/articles/s41586-023-06004-9)
  (Mankowitz et al., Nature 2023) treated assembly optimization as a game, using tree search with
  a learned value network and a latency reward. It is the closest precedent for Zeus's framing.
  [Expert iteration](https://arxiv.org/abs/1705.08439) (Anthony et al., 2017) is the general
  search–train–search loop that progressive retraining would be an instance of.
- **Learned cost models in compilers.** [AutoTVM](https://arxiv.org/abs/1805.08166) (Chen et al.,
  NeurIPS 2018) retrains a cost model during tuning and studies transfer across workloads;
  [Ansor (OSDI 2020)](https://www.usenix.org/conference/osdi20/presentation/zheng) adds hierarchical
  search; TenSet (NeurIPS 2021) compares pretrained and online-trained cost models; Adams et al.
  (SIGGRAPH 2019) use beam search with a learned cost model for Halide schedules. MLGO and
  CompilerGym train policies inside production compilers.
- **Non-committal rewriting.** Equality saturation (Tate et al., POPL 2009;
  [egg](https://arxiv.org/abs/2004.03082), POPL 2021) sidesteps the "slower first, faster later"
  problem by retaining all rewrites in an e-graph. It may be the strongest baseline for
  coordinated layout changes, if those can be expressed as rewrites.
- **Language models.** [Shypula et al. (ICLR 2024)](https://arxiv.org/abs/2302.07867) adapted code
  models using simulated performance feedback; FunSearch (2023) and AlphaEvolve (2025) used LLMs
  inside evolutionary search with measured feedback.

### Possible contribution

Given the above, a progressive-training result alone would likely be read as expert iteration
applied to a niche processor. More defensible contributions, in rough order of confidence:

1. **A deterministic superoptimization benchmark.** Fully enumerable 68000 rewrite spaces with
   exact cycle costs, known optima and deliberate delayed-reward structure. This would let others
   test whether a policy recognizes promising intermediate programs, not just cheap ones.
2. **Coordinated layout-and-code search.** Most superoptimizers work on one kernel with fixed data.
   Verifiable rewrites that change a data format together with its producers and consumers, as in
   Heracles's scaled weights and interleaved LUT, appear less explored. This comes from §2's
   generator rather than from learning.
3. **A boundary result for learned guidance.** When, if ever, does progressive retraining or a
   delayed-reward signal beat strong unguided baselines at matched total cost, and how many new
   tasks are needed to repay training? A rigorous negative result would also be informative.

Realistic venue: an ML-for-systems workshop, or a systems/PL paper if the coordinated search
generalizes beyond Heracles. A literature review starting with AlphaDev, TenSet and learned
rewrite ordering for equality saturation is required before claiming novelty.

### Smallest experiment and decision criteria

Start with a small rewrite space where every legal variant can be evaluated. Include kernels
where a temporary slowdown unlocks a later gain and controls where greedy search works well.
Hide the measured costs from the policies until they explore a variant. Use the complete results
to check whether a policy recognizes promising intermediate programs or simply prefers cheap ones.

- Compare random search, a deterministic 68000 cost heuristic, STOKE-style MCMC, equality
  saturation where expressible, a small tree-based ranker, a frozen decision model, one-time
  training on a fixed dataset and progressive retraining. Use the same generator and verifier;
  match data-collection, training and inference budgets. Repeat across seeds and hold out whole
  algorithm families, including related revisions, rather than just inputs to familiar code.
- Report best verified cycles at fixed code size and search time, time to reach a common target,
  and inference and training costs. Confirm any replay advantage in live searches. Estimate how
  many new tasks would be needed to recover the upfront training cost.
- Heracles alone has only a handful of hot kernels. Held-out family tests need a larger corpus,
  mostly from outside chess, each with its own verified generator. Budget for that engineering:
  it is likely the main cost of the project, and learned guidance does not reduce it.

**Verdict:** Worth a bounded pilot, with modest expectations. Build the enumerable benchmark and
coordinated generator first; they are useful even if learning adds nothing. If learned policies
do not beat the strongest unguided baseline at matched cost on held-out families, report that and
stop, even if Zeus produces a faster Heracles binary along the way.

**Feedback sought:** Which existing work already answers the learning question? What real kernels
outside chess would make good tests of delayed rewards? Can equality saturation express
coordinated layout changes, and if so, does it make learned guidance unnecessary?

---

## 4. Controlled approximation — agent handoff

**Status:** [IDEA] — ready for an independent pilot; no candidate selected.  
**Date:** 2026-12-17  
**Starting point:** shipped Heracles 3.2, `be3baf421f195e95f06735389a8c5ca48971d24e`.

**Update after handoff:** [X01](../heracles/discovery/release32/README.md)
is the exact integration target. It scored +46.4 Elo [+33.5, +59.4] vs
3.2 at 60+1 in Max Plus. The original evidence and suggested pilot below
describe the situation at handoff. See the [coordination log](AGENT_DISCUSSION_3_2.md)
for the pilot results and the TWIC 1625–1630 exclusion.

**Your question:** Can we win more tournament points by deliberately accepting some wrong
answers *inside* the search? At roughly 600 nodes/s, insisting on a better answer in one
branch can cost us the chance to see a decisive reply elsewhere. Find out **which decisions
can afford the error, how much real time it buys, and what the engine does with that time**.

You own changes to **which questions the engine asks and which answers it trusts**. The
parallel superoptimization effort owns computing the chosen answers more cheaply while
preserving behavior at fixed work. Both start from 3.2. Both can propose changes across
search, evaluation, representation and assembly. A particularly valuable result would be
a new approximation that only pays when its producer, storage and consumer change together.

### Start here: isolate the release and reproduce it

The original research directory is `LAB=/home/corban/heracles`. **Its working files are
not 3.2**, even though `HEAD` was `be3baf4` at handoff. They include the repaired `Bsafe`
default and uncommitted research. Use your own clean worktree from the commit above.
Read this file at `$LAB/docs/FUTURE_IDEAS.md`; links here resolve in **that** tree.
The trial tools, reports and local builds won't come along in a clean checkout. Treat
`$LAB` as read-only. Keep your sources, generated files, builds and logs in your own tree.

**First check, from the root of your clean 3.2 worktree.** This compiles the release
sources against an external observer and compares every completed iteration and actual
submission with the archived ordinary and late searches. No games or new reference files.

```sh
LAB=/home/corban/heracles
PY=/home/corban/chessmaster/.venv/bin/python
T=$(mktemp -d /tmp/opencode/heracles-a.XXXXXXXX)
make -C heracles/engine perft
gcc -O3 -std=c99 -DRELEASE_PROBE -Iheracles/engine "$LAB/heracles/trials/probe.c" -o "$T/probe"
PYTHONPATH="$LAB/heracles/trials" "$PY" -B - "$T/probe" <<'PY'
import json, subprocess, sys
from reference import OUT, late_lines
s = OUT / "S"
ordinary, = json.loads((s / "reference.json").read_text())["suites"]
late = json.loads((s / "late-102400.json").read_text())
for lines, expected in [(ordinary["lines"], ordinary["host"]), (late_lines(late["rows"]), late["host"])]:
    raw = subprocess.check_output([sys.argv[1], "102400"], input="\n".join(lines)+"\n", text=True)
    assert raw.splitlines() == expected
    print("PASS", len(expected), "release traces")
PY
```

Expect **11/11 perfts and 56 + 96 traces**. These are exposed regression cases. The
[probe](../heracles/trials/probe.c) records the final move, score, completed depth and
count; an interrupted search can submit a different move from the last UCI `info` line.
The original opponent is `$LAB/heracles/build/push/S/mac.dsk`, SHA-256
`cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da`.
Use `S/manifest.json` for the corresponding source revision, UCI, emulator and ROM.

### What we know, and what is still a hypothesis

* **3.2 remains the player to beat.** In the [architecture trials](../reports/Heracles%20architecture%20trials.md#cyclic-402-selection),
  SprintAD scored 56.51% against Bsafe but 46.35% against 3.2 (192 games each).
  Against 3.2 its margin was −3.65 percentage points, paired 95% interval [−8.46, +1.17].
  Several things changed together. This does **not** establish that a bug won games.
* **Reusing answers matters.** On the [third turn of 32 late lines](TRIED_IDEAS.md#postmortem-why-the-repaired-engine-still-fell-short-of-32),
  3.2 reached 15.41 plies, Bsafe 11.53, and Bsafe bypassing only its history gate 15.59.
  [D45](../heracles/discovery/README.md#d45--which-table-reader-cost-depth) recovered
  0.81 ply on its second sample by bypassing all three readers' restrictions in a repaired
  build. Those were diagnostic controls. **Stock 3.2 already reuses these scores**; an
  experiment must offer something beyond removing a check it doesn't have.
* **Speed alone hasn't settled strength.** [D63](../heracles/discovery/README.md) saved
  10.44–12.00% of fixed-work time versus **SprintAD**, not 3.2. Those changes still need
  porting. [D51](../heracles/discovery/README.md#d51--did-y-turn-time-into-points) tested
  the earlier D49 package; the estimated increment was +5.47 pp [−5.68, +16.62].
  The 800-game speed campaign is closed. D63 has no tournament result.

**Separate internal risk from the rules of play.** [Cache collisions](../reports/Heracles%20final%20architecture%20push.md#two-different-boards-can-share-both-words-the-same-board-can-have-two-values)
and [clock-dependent scores, missed mate and promotion stalemate](../research_notes/Heracles%20final%20architecture%20push/Search%20replication.md)
are reproducible. Their effects on moves played are already in game outcomes. The Mac UI
can also announce a draw and suppress its reply on the **second** occurrence. The mailbox
referee bypasses that behavior and takes claimable draws. Keep UI fixes separate. Preserve
legal move submission, board restoration, external adjudication, clock debits, interruption,
book and mailbox operation. Never let a speculative table hit bypass move validation.

### Next smallest experiment: how much work would one risky shortcut really avoid?

**Suggested first probe, not a fixed research agenda.** In release `heracles/engine/search.c`,
`alphabeta` around lines 489–578, a shallow transposition table (TT) score can already
influence pruning. An [earlier small ProbCut](TRIED_IDEAS.md#early-and-v31-search-trials)
ran **after** other pruning and was inconclusive. Test whether acting **before evaluation**
buys anything, rather than counting every shallow hit as a saved subtree.

1. Observe unchanged 3.2 on the two suites above. One example trigger: outside the root,
   main line and check, a `TT_LOWER` entry exactly one ply short, with a non-mate score
   at least 200 centipawns above a non-mate beta. Convert the score for the current ply.
   Verify that observation alone reproduces all traces.
2. Let normal search finish. Record how often it already cut cheaply, how often the
   completed result fell below beta, and the work between probe and return. Separate
   interruptions. Count nested savings only once. Price the extra tests on **all** probes.
   If even optimistic savings don't cover the tests, park it before building a player.
3. If promising, test one switchable rule against stock and a later-placement control.
   Compare a single intervention with repeated use: a skipped branch also removes future
   table writes and ordering updates. Inspect tactical failures and the **next own turn**.
   A changed move or a deeper iteration is a lead, not a win.

Other directions: spend fewer bits on *ordering hints* than on scores that can end a search;
use a cheap partial neural readout only far from a decision boundary; use the time saved by
pruning to verify a close rival to the root move. Challenge the premise, mix mechanisms,
test the parts separately, and change direction when the evidence warrants it. Check
[past failures](TRIED_IDEAS.md#why-some-search-ports-disappointed) and
[discovery lessons](../heracles/discovery/README.md#how-to-run-the-next-discovery-round)
first. The research question is broader than TT reuse.

### How to tell if it pays

* **Before looking:** give each trial an ID (e.g. `A01`), parent, predicted gain and failure
  mode, controls, inputs, budget, stopping rule and decision criterion. Keep a branch-local
  ledger with commands, seeds, source/build hashes, raw results, failures and corrections.
  If using models, retain prompts, replies, settings and costs. For a retry, name the change
  and test it on fresh families. Archive negative results as carefully as wins.
* **Cheap diagnostics:** replay the full sequence of moves, earlier searches and stops,
  rebuilding each variant's own state. A FEN or the previous turn alone often
  [misses the cause](../heracles/discovery/README.md#d53--what-changed-the-first-different-move).
  [Fix count budgets independently](../heracles/discovery/README.md#d61--which-search-chose-the-budget)
  of either player. Log move, score, depth, counts and ticks separately. Use teacher
  engines and tablebases to examine disagreements; [teacher agreement failed as a selector](../heracles/discovery/README.md#d18--can-we-trust-child-grading-to-select-a-player).
* **On the Mac:** stock 7.8336 MHz MC68000, 4 MiB, one bootable 819,200-byte System 6 disk.
  Measure the installed image, actual cache allocations, stack/heap headroom and boot.
  3.2 has a 2 MiB TT (two 8-byte entries per bucket), 256 KiB eval cache and 7,680 bytes
  free on disk. D63's 128 KiB reservation is **not** a 3.2 entitlement. Recheck each build.
  Use the [toolchain pins](../heracles/trials/README.md#toolchain-and-machine) and a private
  `SYS6_BASE` copy per build directory ([Podman `:Z` conflict](../heracles/discovery/pilot/protocol.md)).
  Release CMake doesn't consume `HERACLES_FLAGS`; verify switches in both binaries.
  Some trial scripts assume **every name except `S`** has a 1.5 MiB TT. Adapt private
  copies to the actual layout; check for silent fallback. Time uninstrumented guest builds,
  check interpreter parity and distinguish emulator estimates from physical Plus results.
* **Playing strength:** design a new, separately budgeted screen before playing. Split
  whole opening families across exploration, validation and integration; coordinate
  exclusions across agents. Prior games are exposed. Leave the **2,000 blind decisions,
  1,500 primary pairs and 300 secondary pairs sealed**, including IDs. Use fresh starts,
  both colors, paired uncertainty by opening, W/D/L and cap sensitivity. No refilling or
  pooling old screens. Report inconclusive results as such.
* **Match protocol:** [clock and state](../heracles/trials/README.md#clock-and-match-state) ·
  [driver](../heracles/trials/pairs.py) · [referee audit](../heracles/trials/analyze.py) ·
  [stop replay](../heracles/trials/parity.py). Max Plus JIT at 0.95; fresh boot per player
  per leg, ten free prefix plies counted toward the period, book/ponder off, no node cap.
  Cyclic 40 moves/2 hours: debit dispatch through idle once, flag at exhaustion **before**
  crediting 432,000 ticks every 40 own moves, carry surplus. Illegal moves and flags lose.
  Referee `claim_draw=True`, draw after 400 further plies, no evaluation adjudication.

### Integration and communication

Keep a simple C definition of each policy, small separable patches and compile-time
switches that disappear when off. State what may differ and give a reproducible example.
Check the guest against **its own** policy reference, including short stops, special moves,
mate/draw boundaries and warm histories. Verify disabled builds against stock. Treat fixed
board offsets, TT formats, neural lane order, search calling conventions and node accounting
as shared interfaces. For example, [D49](../heracles/discovery/README.md#d49--what-did-the-one-bit-answer-save)
can still answer a different caller's capture thresholds, whereas [D56](../heracles/discovery/imprint_build.py)
assumes 12-byte entries and needs redesign even for stock 3.2.

Integrate one promising candidate early. Build **3.2, exact only, approximation only,
both**. At fixed work the first two should agree, and the last two should agree. Measure
speed within each pair: skipping a computation changes the value of making it cheaper.
At equal tournament time test whether the combination beats the individual changes and
stock on matched fresh openings. Never add the two standalone gains.

**Work independently for the first pilot.** Send a short update after the first measured
result, before committing to a shared layout change, and before reserving openings or
starting a large run. Include trial ID, revision/patch, evidence path, effect and uncertainty,
resource delta, interface assumptions and the specific question for the other agent.
No continuous polling needed initially. If closer coordination becomes useful, follow
the [earlier append-only protocol](AGENT_DISCUSSION_68K_NNUE.md) in one shared file at
`$LAB/docs/AGENT_DISCUSSION_3_2.md` (same physical path from both worktrees). Append
a dated, signed entry referencing the message answered; leave earlier entries intact.

**Verdict:** Worth a bounded pilot. A successful handoff is a reproducible decision to
keep, revise or drop a policy, with a clear account of what it cost and what it bought.
Only fresh clocked games can establish a stronger player.

---

## 5. Cheaper correction history and per-color non-pawn keys

**Status:** [TRIAL] · 2026-12-20 · Main-only correction included in the 3.4 candidate; extra non-pawn tables parked.

**Artifacts:** [F2 and package results](../heracles/review/measurement/method/README.md),
[CORR implementation](../heracles/review/measurement/method/PORTS.md),
[3.3 build and 68000 costs](../heracles/review/measurement/method/v33/README.md).

**What was measured.** Pawn + continuation correction history gained **24.0 ± 2.8
self-play Elo** as a mirror-factorial main effect at 98,304 counts on X01. The
single-feature Mac port took **11.2% more time per node**. At F1's rough price of
2 Elo per 1% of speed, that could consume most of the gain. 3.3 uses the K90T8
head and ALPHARED1 on X01; CORR was deferred. Measure its contribution again on
that baseline, since the head and correction can overlap.

**5a · Make the existing correction cheaper.** First profile pawn-key upkeep,
lookups and gravity updates separately. Only 14 key bits address the pawn table.
Try 16-bit incremental keys and verify identical indices, scores and submissions
before timing fixed work on Max Plus. Separately test applying correction only
to full evaluations, or only in main search. These change play: compare against
both full CORR and CORR off. Never learn a residual from a lazy material estimate.

**5b · Test per-color non-pawn keys.** Carlini restored non-pawn correction.
The [early Heracles key](TRIED_IDEAS.md#why-some-search-ports-disappointed)
changed on almost every piece move. A White non-pawn key survives Black's
quiet moves and vice versa. Before allocating tables, log how often a key recurs and
whether its earlier errors predict later errors **after** existing CORR. Compare
adding the new signal with replacing the continuation term at fixed RAM. Drop
it if the residual is unpredictable or the extra lookups erase the gain. Recheck
the old `PcSqEntry.pad` suggestion: 3.3 uses the destination word for list indexing.

**3.4 update.** [C1–C4](../heracles/review/measurement/v34/README.md#max-plus-cost):
full correction on 3.3 scored +7.01 [−5.10, +19.14] at 98k, 768 pairs.
The exact standalone implementation cut the guest cost from 10.66% to
4.19% more ticks/count, using padding on the *offboard twins*. Its estimated
cost still exceeds the point gain. Only adding non-pawn terms, not replacing
continuation, improved the primary warm prediction metric. The addition costs
another 6.93% over the standalone port.
It scored −3.39 [−20.50, +13.70] against fast CORR at 16k; park the
two extra tables. Main-only correction cleared the short screen's
price threshold; full-evaluation-only correction did not.
On [512 new pairs at 98k](../heracles/review/measurement/v34/evidence/D-main.json)
main-only correction gained **+21.40 [+7.06, +35.81]** vs 3.3 for
3.13% more time/count. Included in I1.

---

## 6. Lazy evaluation from the parent score and a tapered PST delta

**Status:** [TRIAL] · 2026-12-20 · Parent alone included in the 3.4 candidate.

**Artifacts:** [3.3 source and build identity](../heracles/review/measurement/method/v33/README.md),
`engine/search.c` (`q_entry`, `eval_stack`), `engine/eval.c` (`eval_position_lazy`)
in `method/m1`; [PeSTO tables](https://www.chessprogramming.org/PeSTO%27s_Evaluation_Function).
Local scratch evidence for §§6, 9–10: `/tmp/opencode/heracles-pst-UyxxvJ/`
(`probe.c`, `run.py`, `data2.txt`, `analyze.py`, `data.txt`).

**Hypothesis.** After a quiet move, the parent's NNUE score retains much of the
position's context. Can we tell when stand pat already clears beta without
running NNUE again? Try this only after the existing lazy test and cache miss.

**What was measured.** 32 cold 3.3 host searches × 2,048 counts, using the first
eligible roots after row 8,192 of `big_avg_part02.epd` (phase >6, not in check).
There were **14,306** direct, non-check, null-window quiescence visits after a
real quiet move with a valid parent static score, phase >6, non-mate beta and
a pending NNUE evaluation. Each cell is **proposed skips / disagreements**:
the estimate reached `beta + margin`, but a disagreement means the actual
NNUE stand pat was below beta.

| Estimate in child's perspective | 64 cp margin | 32 cp margin |
|---|---:|---:|
| Material | 4,981 / 423 | 6,011 / 583 |
| Full PeSTO | 3,713 / 166 | 5,836 / 397 |
| Negated parent static score | 1,585 / 0 | 2,364 / 3 |
| Negated parent + tapered positional delta | 1,697 / 0 | 2,646 / 0 |

**6a · Parent alone first.** On fresh warm histories at 98,304 counts, repeat
the observation with `−eval_stack[ply−1]`. Exclude null moves, captures,
promotions, checks, recursive qsearch and missing or lazy parent scores.
If promising, try returning beta on predicted high cutoffs only. Keep estimates
out of the evaluation cache and correction learning. Compare with unmodified
3.3: even a correct cutoff can change a fail-soft return or remove a cache write.

**6b · Price the PST against 6a.** With tables oriented for the mover, add
`PST[from] − PST[to]` to the **negated** parent score. Include the rook on
castling or exclude castles. Quiet moves preserve phase, so no running PST
is needed. Expand two 6 × 64 signed-word tables (1,536 disk bytes) into 25
phases (19,200 RAM bytes) at boot. Check rounding against the probe, which
tapered whole-board sums. Try looking up the delta only near the threshold.

**Decision.** At 64 cp the PST bought just **112 net additional opportunities**
over 6a. Charge the tests on misses as well as hits. Keep the table only if it
beats the parent-only shortcut at equal guest time. These visits cluster in 32
trees; zero observed disagreements is no guarantee. No branches were actually
skipped, and neither speed nor playing strength was measured.

**3.4 update.** [Q1/Q2](../heracles/review/measurement/v34/README.md#q1--q2--skipping-the-pending-neural-evaluation):
at 32 cp, 1,319/1,697,112 proposed warm parent cutoffs were false highs.
PST reduced this to 815/1,701,506 but both missed ten times by ≥100 cp.
Measured 68000 savings: 0.61% parent alone, 0.56% with PST. Drop the
extra table for this use. At 98k the parent alone scored **+16.30
[+0.11, +32.55]** vs 3.3 in 384 reversed pairs, narrowly passing the
screen. Included in I1.
The [Q3 replay](../heracles/review/measurement/v34/README.md#q3--why-do-so-many-submissions-change)
changed 201/640 warm moves by returning beta only on correct predictions
and 127/640 by doing so only on misses. Suppressing just the cache write
changed two moves alone but 201 with both score changes active.

**[Next: raw or corrected parent?](#17-vary-the-parent-correction-in-the-q2-shortcut)** [I1a](../heracles/review/measurement/v34/evidence/parent_audit.json)
found that 7,472 of I1's 8,545 warm false highs came from skips enabled
by correction. At the same visits, using the uncorrected score would
avoid 7,196 net errors but also skip 207,120 fewer evaluations. Compare
those two players at 98k with main correction active in both. Charge
the cost of retaining a second parent score and doing the extra NNUE
work on Max Plus. Require new games before changing the rule.

---

## 7. On-policy NNUE training at tournament depth

**Status:** [TRIAL] · 2026-12-20 · Stop the first refresh recipe; check tempo before retraining.

**Artifacts:** `/home/corban/heracles-tune/heracles/tune/README.md` (BIG10/BIG20),
[earlier current-search sampling](../reports/Heracles%20architecture%20trials.md#neural-experiment),
[teacher pipeline](../heracles/tuner/make_avg.py).

**Hypothesis.** Training on positions the current player actually visits may be
worth more than enlarging the older quiet-position pool. Keeping H48, eight
heads and the same export format adds no new evaluation operations on the Plus.

**What was measured.** Seed-matched host comparisons at 100k counts, 3,000
opening pairs each: 5.57M → 10.57M labels gained **+6.95 Elo [+0.28, +13.63]**;
10.57M → 20.74M gave **+2.03 [−4.50, +8.56]**. Earlier work sampled search
positions too. Neither comparison isolates refreshing the distribution for 3.3.

**Next smallest experiment.** Collect warm 3.3 searches near 98k counts. Mix
uniform visits with both sides of close move choices and interior positions
near pruning thresholds. Replace a fixed fraction of training rows; give the
control equally many older-distribution rows with the same teachers, depths,
weights, seeds and training steps. Hold out whole game families. Check exported
integer nets and play paired games. Refresh the sample from the winning player
only if the first refresh beats the matched control.

**3.4 update.** [N1](../heracles/review/measurement/v34/README.md#training-and-integer-checks)
replaced 65,536 of 524,288 positions in an eight-epoch FE fine-tune.
Warm check loss fell from 208.55 to 165.22. Recalibrating the two players
out of fold reduced the difference to 137.34 vs 130.76. The raw scores
ordered 62.70% of held-out sibling pairs correctly vs 60.99% for control.
At 16k the refresh **lost** to that control, −54.74 [−73.01, −36.75]
Elo. The control lost to 3.3, −27.20 [−44.72, −9.81]. Stop this recipe.
On held-out middlegame search boards the refresh valued the move at
62.32 cp, versus 35.69 for control and 31.36 for 3.3. Test calibration
separately before attributing the loss to the sampling distribution.

[N4](../heracles/review/measurement/v34/evidence/N4.json) transferred
the archived BIG10 seed 2 to 3.3. Against stock at 16k: 355/313/356,
−0.34 [−17.43, +16.75]. Time/count increased 1.60%. This transfer
missed the game screen; the earlier comparison tested a different parent.

---

## 8. Joint calibration of evaluation and search

**Status:** [TRIAL] · 2026-12-20 · [T1](../heracles/review/measurement/v34/plan.md#t1--matched-calibration-pilot) on 3.3 with exact standalone correction.

**Artifacts:** [calibration handoff](../heracles/review/measurement/descent/HANDOFF-calibration.md),
[label loss versus games](../heracles/review/measurement/architecture/headroom/README.md),
[F1/F2](../heracles/review/measurement/method/README.md).

**Hypothesis.** A different evaluator or correction changes the meaning of a
centipawn at a pruning threshold. Carlini repeatedly retuned after changing the
network. Heracles can bake gain, tempo and margins into existing heads and
lookup tables without adding hot-path arithmetic.

**What was measured.** SPSA on 29 search constants alone on X01 scored **+4.11
Elo [−1.79, +10.01]** at 100k counts. K90T8 gained **+22.6 ± 2.9** in F1 at
98k despite worsening held-out label loss. Neither tested joint tuning on 3.4.

**Next smallest experiment.** Freeze one network and feature set. Compare
unchanged settings, gain/tempo only, search only and a joint SPSA tune including
correction scale, reverse futility, razoring, null-move and lazy margins. Give
the tuning arms equal game budgets. Use 98k counts for depth-changing rules.
Require a win over the strongest separate tune on fresh openings before
crediting joint tuning; confirm the exported settings at 40/2 on Max Plus.

**3.4 update.** [Matched SPSA](../heracles/review/measurement/v34/README.md#t1--does-joint-tuning-beat-the-better-separate-tune)
gave +26.52, +31.98 and +32.67 Elo for calibration, search and joint
respectively against untuned full correction. Directly against search,
joint scored −5.43 [−22.65, +11.76]. No demonstrated joint advantage.
The frozen search tune kept K90T8 and reduced the correction multiplier
to 7/16. On 512 new 98k pairs it gained **+23.79 [+8.38, +39.29]** vs
3.3. At +5.33% time/count its estimated net gain fell short of the
best individual alternative. Retune directly on the combined player.

---

## 9. Jointly trained tapered PST residual

**Status:** [TRIAL] · 2026-12-20 · Park the two-endpoint residual.

**Artifacts:** [H32 skip-head probe](AGENT_DISCUSSION_68K_NNUE.md#L263),
[trainer](../heracles/tuner/train_nnue.c), [3.3 pilot below](#10-direct-pesto-and-nnue-blending).

**Hypothesis.** Give the H48 network a small linear path for piece placement
so it can spend more capacity on interactions. Keep the existing material
term exactly once. Learn middlegame and endgame square bonuses jointly with
the net, regularized toward zero. The trainer's existing `--psqt` uses output
buckets; it is not this two-endpoint design.

**What was measured.** The older H32 float probe scored 90.5 vs 92.3 for
fixed material and 89.3 for no skip (holdout MSE ×10⁴). In the 3.3 pilot,
fitting a scalar on PeSTO's positional terms alongside calibration reduced
error from **37.76 to 37.70**. That small difference is inconclusive; the
network was frozen and the tables were not jointly trained.

**Next smallest experiment.** Train matched H48 nets with and without the
residual, using the same seeds, data and game-based calibration budget. Check
score slopes at large material imbalances. Only port a credible fixed-node
winner. Pack both signed sums in one 32-bit accumulator. Charge make and undo
even when NNUE is skipped; taper only when the score is used. Compare against
spending the same guest cycles on ordinary network width.

**3.4 update.** [N2](../heracles/review/measurement/v34/README.md#training-and-integer-checks)
jointly trained a centered two-endpoint residual. Warm error reduction
versus matched H48: 0.28 [−0.80, 1.36] ×10⁻⁴, weighting the 16 openings
equally. The two models had very similar material slopes.
16k games: +0.68 [−16.90, +18.26] versus the matched fine-tune,
−21.06 [−38.23, −4.00] versus 3.3. No guest port warranted.

---

## 10. Direct PeSTO and NNUE blending

**Status:** [TRIAL] · 2026-12-20 · Park the ⅛ blend after deep confirmation.

**Artifacts:** [PeSTO reference](https://www.chessprogramming.org/PeSTO%27s_Evaluation_Function),
[label source and loss convention](../heracles/review/measurement/architecture/headroom/README.md),
scratch probe in §6.

**Hypothesis.** A small fixed contribution from an independent evaluation
might compensate for systematic NNUE errors. Carlini introduced PeSTO alongside
a faster network and compiler changes, then removed it. His results do not
isolate the blend.

**What was measured.** First 8,192 quiet positions from
`/home/corban/heracles-tune-data/sf/big_avg_part02.epd` (Stockfish d8 and
Patricia d4 averaged labels), first 4,096 for fitting and next 4,096 for
checking. Raw 3.3 NNUE including material, before endgame routing. Lower
sigmoid-space MSE ×10⁴ is better.

| Evaluation | Check error |
|---|---:|
| Material alone | 147.70 |
| PeSTO alone | 113.94 |
| 3.3 NNUE | 38.94 |
| ⅞ NNUE + ⅛ full PeSTO | 41.37 |
| NNUE + ⅛ PeSTO positional terms only | 38.84 |
| NNUE with fitted tempo, neural gain and material gain | 37.76 |
| Same calibration model plus fitted positional contribution | 37.70 |

**Next smallest experiment.** If revisited, compare the full blend and the
positional-only addition with a scale/tempo control on the same frozen net.
Screen by paired games at 16k counts per move, confirm at 98k, then charge
for incremental updates and interpolation on the 68000. Drop the blend if
calibration alone matches it. Label error alone cannot decide playing strength.

**3.4 update.** [N3](../heracles/review/measurement/v34/README.md#n3--pesto-or-just-a-change-of-scale)
played 512 reversed pairs per comparison at 16k. Positional-only lost
−19.02 [−35.79, −2.34] versus stock. The full blend gained +20.04
[+3.04, +37.14] versus stock and +6.11 [−11.10, +23.35] versus scaling
alone. In [512 fresh pairs at 98k](../heracles/review/measurement/v34/evidence/D-blend.json),
the same blend scored +2.04 [−12.45, +16.53] vs stock. Park this blend;
it missed the gate for an incremental Mac port.

---

## 11. Separate positional evaluation from tempo

**Status:** [PROMOTED] · 2026-12-21 · **Shipped in Heracles 3.5** (`T = +12 cp` folded into `NNUE_B1[0..7]`).

**Hypothesis.** Search may benefit from a different scale for positional
advantage and for the value of moving first. [K90T8](#8-joint-calibration-of-evaluation-and-search)
gained 22.6 Elo at 98k. In [N1](../heracles/review/measurement/v34/README.md#did-the-new-training-data-win-games),
the warm-data refresh raised mean tempo from 35.69 to 62.32 cp and lost
54.74 Elo at 16k. Other weights changed too, so N1 did not isolate tempo.

**Next smallest experiment.** Freeze H112. On warm boards without check or
en passant, switch only the mover offline. From the two mover-relative raw
scores compute White's positional advantage `P = (Ew − Eb)/2` and the mover
bonus `T = (Ew + Eb)/2`. Measure the mean of `T` by phase. First halve the
variation around each mean, holding `P` and the means fixed. Compare with
stock, one fixed bonus and separately tuned phase bonuses. Then tune
positional gain, mean tempo and the fraction of variation retained.

**Decision.** Fold the difference and sum of the two [readout weight sets](../heracles/review/measurement/descent/HANDOFF-calibration.md)
into the existing tables at export. Keep material once, check integer
rounding and bounds, and require a game gain over a simple gain/bias tune
without a second evaluation on the Plus. Separately retry the [static-gain
history rule](TRIED_IDEAS.md#quiet-move-ordering-and-pruning) with the cost
of switching turns removed, for quiet ordering alone.

**3.5 result.** [Screen](../heracles/review/measurement/v35/p1_screen/summary.json) &
[follow-up sweep](../heracles/review/measurement/v35/s11_deep/summary.json):
locked 3.4 H112's inherited K90T8 calibration left mean tempo overly inflated.
Simple bias-only lowering of mean tempo (`a10_g100_t12`: `T = +12 cp` folded
into `NNUE_B1[0..7]` with full positional gain and full dynamic tempo variation)
gained **+46.42 [+27.11, +66.01] Elo** over locked 3.4 at 98k (`149/282/81`,
256 fresh pairs) at **0 cycles, 0 RAM, and 0 disk bytes**. Flat optimum across
`T = +12..+16 cp` (`groupAB_t16_vs_AB`: −1.36 [−22.25, +19.52]). Variance
compression alone (`s11_var50_same` +8.14, `s11_var0_same` −8.82) was neutral;
lowering mean tempo delivered virtually the entire gain. Shipped in
[Heracles 3.5](../heracles/review/measurement/v35/final/README.md).

---

## 12. Train H112 on competing moves

**Status:** [REJECTED] · 2026-12-21 · Falsified in 3.5 pilot.

**Hypothesis.** Learning the score gap between plausible alternatives could
improve decisions at the same Mac evaluation cost. The [earlier contrast
trial](../reports/Heracles%20architecture%20trials.md#neural-experiment)
used 3,863 pairs and froze the input transform. [N1](#7-on-policy-nnue-training-at-tournament-depth)
improved sibling ordering from 60.99% to 62.70% yet lost games.

**Next smallest experiment.** Collect sibling pairs from warm H112 searches
at 98k: close choices, changes of principal variation, reduced moves that
earned a re-search and quiet defenses near a pruning threshold. Give both
children equal Stockfish and Patricia budgets and express both labels from
the parent's perspective. Hold out whole game families.

Train all H112 weights from scratch. Keep BIG20 absolute labels as an anchor
for pruning. Compare BIG20 alone, extra pointwise labels for the children,
and the same examples with either a ranking loss or regression on the score
gap. Match seeds, updates and calibration budgets. If gap regression helps,
try weighting gaps by the teacher's expected game-score swing.

**Decision.** Require a gain over the matched pointwise control and stock
in games before scaling up pair collection. Check tempo, compressed size
and guest speed on the exported networks; no pair comparison runs on the Mac.

**3.5 result.** [Summary](../heracles/review/measurement/v35/s12_competing/summary.json):
trained H112 from scratch on BIG20 + warm 98k sibling pairs (Stockfish+Patricia
labeled). Both variants underperformed stock H112 (`pointwise_vs_h112`: −44.35
[−65.32, −23.69]; `gap_vs_h112`: −63.12), and gap regression **lost** to the
matched pointwise control (`129/226/157`, **−19.02 [−41.17, +2.97]** across 256
98k pairs). Closed.

---

## 13. Trade transposition table space for faster H112 updates

**Status:** [PROMOTED] · 2026-12-21 · **Shipped in Heracles 3.5** (`1.0 MiB` TT + `512 KiB` Eval Cache + `751.1 KiB` `D37-R4` bank).

**Hypothesis.** RAM spent on precomputed `W[to] − W[from]` vectors might
save more time than it costs in lost transposition table (TT) hits.
[D58](../heracles/discovery/README.md#d58--what-did-the-full-table-throw-away)
found less than 0.6% recoverable middlegame work from two uses of evicted
entries. That measured the benefit of adding storage, not the price of
removing it. [H112](../heracles/review/measurement/w2/extension.md#h112-on-max-plus)
dropped the bank entirely.

**Next smallest experiment.** Play 2 MiB vs 1 MiB TT with no bank, keeping
the 256 KiB evaluation cache and full game histories. At 1 MiB, build the
[D28 bank](../heracles/discovery/README.md#d28--can-a-row-also-pay-for-its-inverse)
at boot. With the [W2 directory](../heracles/review/measurement/w2/README.md#what-changed-on-the-plus),
`3,904 × 112 × 2 + 58,736 = 933,232` bytes. Also price a partial bank
ranked by updates actually consumed, paired with a 1.5 MiB TT. Verify the
usable bucket count and charge any new indexing cost.

**Decision.** At each TT size, verify identical scores and fixed-work moves
with and without the bank. Measure startup, heap, stack, disk and whole-player
ticks. Advance only if the speedup could cover the measured capacity loss;
play the combined build against the original 2 MiB control at equal time.

**3.5 result.** [TT scaling curve](../heracles/review/measurement/v35/s13_tt_curve/summary.json) &
[RAM portfolio audit](../heracles/review/measurement/v35/portfolio/portfolio_audit.json):
over 1,024 fresh 98k pairs each, `1.5 MiB` (−0.85 [−10.60, +8.90]), `1.0 MiB`
(**+4.24 [−5.64, +14.13]**), and `512 KiB` (+4.58 [−4.95, +14.12]) TT showed
essentially zero strength loss versus `2.0 MiB` TT (and at 200k counts, `1.0 MiB`
vs `2.0 MiB` was −7.47 [−25.77, +10.80] over 256 pairs). Reinvesting the freed
1,024 KiB into a **512 KiB Eval Cache** (hit rate 23.89% → 26.97%, +0.694%
speed) plus a **751.1 KiB greedy-packed `D37-R4` move-difference bank** (3,216
vectors, `reach = {0, 2, 2, 4, 4, 3, 1}`, wired into both `nnue_apply_both_m68k`
and `n1_sync`) delivered **+4.65% bit-exact 68000 throughput** on identical 3.5
policy while leaving `MaxBlock = 192,150 B` (+63 KiB above 3.4). Shipped in
[Heracles 3.5](../heracles/review/measurement/v35/final/README.md).

---

## 14. Learn when to spend more time

**Status:** [REJECTED] · 2026-12-21 · Falsified in 3.5 pilot; stock TM confirmed strong.

**Hypothesis.** A small root-only rule could move time from easy decisions
to turns where an extra second improves expected game score. [D60](../heracles/discovery/README.md#d60--can-the-engine-spot-the-last-useful-finish)
failed to find a reliable early stop. In [D61](../heracles/discovery/README.md#d61--which-search-chose-the-budget),
removing unfinished work changed 97 of 322 **next** moves even though the
current move stayed the same.

**Next smallest experiment.** Fork warm H112 turns with their TT, histories
and clocks intact. Set budgets in advance at 25/50/75/100/150/200k counts,
using 400k as a diagnostic reference. Compare paired continuations through
at least the next engine turn, carrying forward both saved time and search
state. Estimate the game-score change per extra tick. A move change alone
has no assigned reward or penalty.

Fit a tiny tree or table using only information available at the decision:
best-move stability, score swings, aspiration failures, root work shares
and whether the opponent played the predicted reply. Run it between
iterations, retaining the hard clock limit.

**Decision.** Play complete cycles against stock, a retune of the existing
rules and a control with similar spending variation assigned independently
of position. Require a gain over the retune at the same total time; report
flags, unused time and hard stops.

**3.5 result.** [Time pilot](../heracles/review/measurement/v35/s14_time/summary.json):
full cyclic-clock node-budgeted matches (256 pairs each) confirmed stock TM
already extracts substantial real positional signal — beating fixed equal
allocation by **+80.82 [+62.23, +99.88]** (42 flags for fixed, 0 for stock) and
beating a variance-matched random spending control by **+63.12 [+45.50, +81.05]**.
Retuning stock TM (`tm_tuned_vs_stock`) scored **−5.43 [−22.06, +11.17]**
(`96/312/104`). Keep stock TM unchanged; closed for 3.5.

---

## 15. Test variable-width NNUE in quiescence

**Status:** [REJECTED] · 2026-12-21 · Falsified on trained split-Q nets (`64/112` and `80/144`).

**Hypothesis.** Give each view at each real ply two physical arrays:
`Acc_Fast` (64 lanes) and `Acc_Slow` (48). Main search uses both.
Quiescence uses only `Acc_Fast`, including recursive calls and the
principal variation. A move records one delta; a cache miss synchronizes
only the required arrays. Most deferred work disappears on unmake.

**First evidence.** In the [split-Q probe](../heracles/review/measurement/architecture/split_q/README.md),
main search later needed the slow part of only 4.35% of the fast fills
made by Q on the same live path. With width-specific evaluation cache
keys, shortening the readout alone **increased** logical update traffic
by 4.56% on the frozen H112 trees. Physically splitting the updates
reduced it by 16.54%. These are counts of vector operands.

On [Max Plus](../heracles/review/measurement/architecture/split_q/README.md#max-plus-experiment),
the physical split gained **2.94% throughput** versus **0.93%** for
readout-only, including the cost of separate cache keys. A padded H64
gave both outputs identical scores. The speed would cover only about
**6 Elo** of lost strength at the campaign's 98k screening rate.

**Next smallest experiment.** Train both outputs jointly, sharing the
first 64 lanes' lookup tables. Give the fast output its own phase biases
and train the slow lanes to improve the full prediction. Match packed
pairs within each bank. Check both integer score bounds. An ordinary
H112's first 64 lanes have no reason to make a good stand-pat score.

**Decision.** Measure the training cost by forcing full width against
ordinary H112. Then compare strict fast Q with forced full on the same
new network. Inspect stand-pat and delta-pruning disagreements, depth-zero
TT bounds and the effect on main-search correction. Q supplies many
backed-up leaf values: [W3](../heracles/review/measurement/w2/extension.md#h112-vs-h64--cyclic-402)
found +23.3 Elo for H112 over H64 **after** paying the wider network's
speed cost. Require paired games at fixed counts and then equal clocks
on the actual trained disk.

**3.5 result.** [64/112](../heracles/review/measurement/v35/s15_splitq/splitq_64_112_wf25_s1_summary.json) &
[80/144](../heracles/review/measurement/v35/s15_splitq/splitq_80_144_wf25_s1_summary.json):
jointly trained split-Q networks lost heavily whenever quiescence used the
fast head (which supplies 48.05% of post-EC NNUE evaluations). For `64/112`:
training cost −17.66, fast-vs-full −25.83 [−47.29, −4.57], direct vs H112
**−51.96 [−75.69, −28.70]**. Even `80/144` (whose forced-full H144 scored +9.50
[−12.65, +31.73] vs H112) lost −26.52 [−47.14, −6.07] fast-vs-full and
**−48.49 [−70.64, −26.73]** direct vs H112 — far exceeding the ~6 Elo Max Plus
speed refund. Closed.

---

## 16. Retune search for H112

**Status:** [PROMOTED] · 2026-12-21 · **Shipped in Heracles 3.5** (`groupA` + `groupB` SPSA).

**Hypothesis.** The wider evaluator may support different pruning margins
and reductions. [T1](../heracles/review/measurement/v34/README.md#t1--does-joint-tuning-beat-the-better-separate-tune)
ran 24 SPSA updates on 3.3 with full correction. Search tuning gained
31.98 Elo against that control; joint tuning scored −5.43 [−22.65, +11.76]
against search tuning. The [locked player](../heracles/review/measurement/v34/final/README.md#what-is-frozen)
uses H112, main-only correction, continuation ordering, singular extensions
and Q2.

**Next smallest experiment.** Freeze the network and feature set. At 98k,
compare stock with a tune of reverse futility, razoring, null-move reduction
and late-move reductions. Allow both more and less pruning. Run a longer
[SPSA tune](../heracles/review/measurement/v34/calibrate.py) than T1, giving
each competing group the same game budget.

Tune history thresholds, correction gain and update rates, quiescence
margins, and root aspiration and stability settings in separate groups.
Cross the best search settings with [§11 calibration](#11-separate-positional-evaluation-from-tempo)
and test their interaction against each separate tune.

**Decision.** Freeze rounded constants and reproduce the tuned searches.
Even with no extra instructions, changed search trees can alter ticks/count.
Keep a combined tune only if it beats the strongest separate one on fresh
openings and pays for its measured Mac cost.

**3.5 result.** [Group A](../heracles/review/measurement/v35/s16_spsa/groupA_prune_lmr_t12/confirm.json),
[Group B](../heracles/review/measurement/v35/s16_spsa/groupB_hist_corr_q_t12/confirm.json) &
[stacked AB confirmation](../heracles/review/measurement/v35/s16_ab/summary.json):
two 60-iteration SPSA groups trained on top of §11 `t12` both cleared fresh
256-pair confirmation cleanly (`groupA` pruning/LMR/LMP: **+21.74 [+3.58,
+40.03]**; `groupB` history/SEE/lazy/corr_gain=18/Q_MARGIN=31: **+19.70 [+0.42,
+39.10]**). Stacking both (`groupAB`) beat `t12` (+13.58 [−7.14, +34.39]),
`groupA` (+15.62 [−4.87, +36.21]), and `groupB` (+6.11 [−13.20, +25.46]) on
fresh lines, and hardcoded directly into `search.c`/`eval.c`/`correction.h` at
0 extra cycles/RAM/disk. Shipped in
[Heracles 3.5](../heracles/review/measurement/v35/final/README.md).

---

## 17. Vary the parent correction in the Q2 shortcut

**Status:** [REJECTED] · 2026-12-21 · Neutral on stock/t12; actively clashes with §16 Group B.

**Hypothesis.** A correction that helps main search may hurt prediction of a
quiet child's stand-pat score. In [I1a](../heracles/review/measurement/v34/evidence/parent_audit.json)
the false-high rate fell from 0.3850% to 0.0670% with the raw parent, but
the shortcut would have skipped 207,120 fewer evaluations. This was a replay
of the same visits on I1, before H112.

**Next smallest experiment.** Keep main-search correction on in every arm.
Change only the parent score read by [Q2](../heracles/review/measurement/v34/quiet.h):
raw, raw plus half the correction, or fully corrected. First use the
deployed 32 cp margin for all three, then tune each margin independently
on the same training openings. Keep eligibility, cache handling and the
return of beta fixed.

**Decision.** Play the frozen alternatives against the tuned full-correction
control and stock. Charge the extra parent storage, arithmetic and NNUE
calls on Max Plus. [Q3](../heracles/review/measurement/v34/README.md#q3--why-do-so-many-submissions-change)
showed that even correct skips changed moves; select by equal-time games.

**3.5 result.** [Screen](../heracles/review/measurement/v35/p1_screen/summary.json),
[t12 stack](../heracles/review/measurement/v35/s11_s17_stack/summary.json) &
[AB interaction](../heracles/review/measurement/v35/s16_ab/summary.json):
`q2_raw` scored +11.54 [−7.64, +30.79] on 3.4, +7.47 [−12.82, +27.81] on `t12`,
and **−17.66 [−38.20, +2.76]** on `groupAB` (clashing with Group B's retuned
`corr_gain=18` and `Q_MARGIN=31`); pooled across 768 pairs it was +0.45 Elo
while costing extra parent storage and NNUE evaluations. Closed.

---

## 18. Measure how H112 scales with training data

**Status:** [TRIAL] · 2026-12-21 · **Positive scaling signal; deferred 40M+ corpus to Heracles 3.6.**

**Hypothesis.** H112 may still benefit from distinct examples where H48
appeared to level off. At 100k counts [H48 gained +6.95 Elo from 5.57M
to 10.57M positions](#7-on-policy-nnue-training-at-tournament-depth), then
only +2.03 [−4.50, +8.56] from BIG10 to BIG20.

**Next smallest experiment.** Rebuild the [nested training sets](../heracles/review/measurement/w2/evidence/models.json)
at H112. Start with BIG10 vs BIG20, then include 5.57M to estimate the
earlier slope. Use two matched seeds, a common held-out set, fixed
calibration and equal optimizer updates. Forty epochs on BIG10 roughly
match twenty on BIG20; match actual steps to remove that difference.

**Decision.** Require a reproducible gain in paired 98k games before buying
more labels. BIG20 already contains all three `big_avg_part00..02.epd`
shards. If justified, expand to about 40M with fresh, deduplicated positions
and compare against spending the same teacher compute on deeper labels for
fewer boards. Keep H112 fixed; recheck compressed bytes, integer bounds and
guest speed because all three can change with the learned weights.

**3.5 result.** [BIG20 vs BIG10 H112](../heracles/review/measurement/v35/s18_scale/big20_vs_big10.json):
matched two-seed, matched-update comparison at 98k (256 pairs pooled across all
4 seed pairings) measured **+12.22 [−10.39, +34.93] Elo** for BIG20 over BIG10
(`148/234/130`) — roughly 6× H48's plateau slope (+2.03), indicating H112 is
still data-hungry at 20.7M positions. Deferred generating a fresh 40M+ corpus
(and deeper teacher relabeling + 3.5-era on-policy data) to the Heracles 3.6
campaign.

---

## 19. Free 20–28 KB of floppy space via boot-time code compression and dead-code pruning

**Status:** [PROMOTED] · 2026-12-21 · **Shipped in Heracles 3.5** (`24,064 B` = `23.5 KiB` free on floppy; cold boot `1,993` ticks).

**Hypothesis.** Locked 3.4 (`H112`, which already ships the 13.1 KB `Bforest` opening book) leaves one 512-byte block free on the 800 KiB System 6 boot disk, and `joint-compact` leaves zero, choking richer networks, extra tables, and faster unrolled kernels. Yet 63.0 KB of MC68000 executable code (`CODE 1` 12.9 KB + `CODE 2` 50.2 KB) sits uncompressed on disk — including pulled-in `newlib` `stdio` dead code in `CODE 1` and ~3.2 KB of static unrolled NNUE loops in `CODE 2`. Measured offline on locked 3.4's ELF, simple 4K/8K LZSS compresses `CODE 2` by 15.3–17.1 KB (deflate by 21.1 KB), and replacing static NNUE unrolled kernels with a tiny boot-time RAM code generator plus pruning unused `newlib` `stdio` recovers another ~4–7 KB — freeing ~20–28 KB on disk with zero search-time cycle penalty.

**Constraints.** Must preserve the stock 819,200-byte System 6 boot disk, full 2 MiB TT + 256 KiB eval cache, >120 KiB free heap, stack headroom, and startup within the 2,400-tick bar (or an explicitly agreed boot cap).

**Next smallest experiment.** Prototype a self-decompressing `CODE 2` loader (patching Retro68's segment load or unpacking a compressed engine payload into RAM at boot), prune unused `newlib` `stdio` hooks from `CODE 1`, and verify 11 host + 3 Mac perfts and identical 299 JIT + 51 interpreter submissions. Measure exact net installed HFS bytes recovered and cold-boot ticks. Separately, if future multi-bucket or L2 nets still need more weight space, test a gentle 7-bit / 96–128-level codebook preserving unit steps near zero (avoiding W1's coarse 5-bit step collapse) paired with W2's spatial Rice coder.

**Decision.** Adopt the lossless code-compression + dead-code bundle as 3.5 infrastructure if net installed recovery clears ≥15 KB with exact search parity and clean boot/memory checks. Gate any lossy 7-bit codebook separately at fixed width against W1's −10 Elo viability line.

**3.5 result.** [Loader & prototype](../heracles/review/measurement/v35/disk_compress/build_s19.py) &
[final build](../heracles/review/measurement/v35/mac_build/build_v35.py):
raw DEFLATE compression of `CODE 2` with a compact C boot inflater in `CODE 1`
(plus Astra's `packed1` delayed mailbox publication) recovered **24,064 bytes
(23.5 KiB)** of free HFS space on the 800 KiB System 6.0.8 boot floppy (total
installed `132,849 / 157,184 B` vs 3.4's `156,507 B` / `512 B` free) with
**0 search-time cycle cost**, 299/299 JIT + 51/51 interp bit-exact parity, and
cold boot at **1,993 ticks (JIT) / 1,997 ticks (interp)** after compiling boot
unpackers at `-O2`. Shipped in
[Heracles 3.5](../heracles/review/measurement/v35/final/README.md).

---

## 20. Factorized king buckets on 20M–40M+ positions

**Status:** [REJECTED] · 2026-12-21 · Falsified at H80 on BIG20.

**Hypothesis.** Input king buckets (`K=2`, `K=4`) failed at 1.4M–2.1M positions because they were data-starved ([TRIED_IDEAS](TRIED_IDEAS.md#network-size-features-and-quantization)), while plain single-bucket widening plateaued at `H112 → H128` (+4.24 Elo at 98k). With 20.7M positions (or 40M+ if §18 scales) and freed floppy space (§19), factorized king buckets `W[kb, pc, sq] = W_base[pc, sq] + dW[kb, pc, sq]` — or compact rank+file factorized deltas `d_rank[kb, pc, r] + d_file[kb, pc, f]` ([NNUE discussion Message 25](AGENT_DISCUSSION_68K_NNUE.md#lead-c--rankfile-factorized-k4-king-bucket-deltas-1-boychesser--2-smolcs--31-nnbot)) — expand into flat cacheless RAM at boot and cost **zero extra cycles on ~98% of moves** when the king stays in its bucket. For example, `K=4 × H=80` delivers 320 specialized hidden neurons at `H=80` speed (~5% faster than `H112`).

**Constraints.** At `H=80`, `K=4` expanded L0 takes `4 × 120 KB = 480 KB` RAM (feasible inside 4 MiB, especially alongside §13's TT sizing audit). Bucket crossings trigger a single-perspective `MOVEM.L` refresh; disk bytes depend on sparse/damped delta compression and §19 headroom.

**Next smallest experiment.** Train matched two-seed `K=2` and `K=4` factorized nets (testing both full deltas and rank+file deltas with damped delta LR, plus game-calibrated tempo/gain) at `H=64` and `H=80` on BIG20. Screen at 98,304 counts against `H112`, and log actual bucket-crossing refresh rates on warm 98k trees.

**Decision.** Port to 68000 only if a bucketed net clears `H112` on speed-adjusted 98k Elo across both seeds (charging actual refresh overhead and any TT trade-off), fits the 800 KiB disk and 4 MiB RAM limits, and beats locked 3.4 at cyclic 40/2 on Max Plus.

**3.5 result.** [Arch pilot](../heracles/review/measurement/v35/arch_pilot/):
on BIG20 at 98k with matched `t12` tempo calibration (`v2` harness), both
`kb2_opp_h80_s1` (**−35.41 [−58.05, −13.06]** vs H112) and `kb4_rf_h80_s1`
(**−27.88 [−51.17, −4.85]** vs H112) lost clearly to plain H112 even before
charging bucket-crossing refreshes (whereas H80 speed refund is only ~10 Elo).
Closed on BIG20.

---

## 21. Multiply-free deep NNUE (L2) via SWAR-32 packed RAM-LUTs

**Status:** [REJECTED] · 2026-12-21 · Dominated by plain width and §22 at equal nodes.

**Hypothesis.** Heracles's `(768 → H) × 2 → 1` readout sums independent univariate curves per lane and cannot represent nonlinear cross-perspective interactions (e.g., mutual king-attack races or asymmetric piece-coordination trade-offs). That architectural bottleneck is a plausible reason `H112 → H128` flattened. On the MC68000, instead of a single 16-bit scalar output word per L1 activation, a **32-bit SWAR RAM-LUT entry** can pack **four signed 8-bit** (or two signed 16-bit) `L1 → L2` contributions into one longword: a single `MOVE.L (An,Dn.w), D2; ADD.L D2, D4` updates 2–4 `L2` hidden accumulators simultaneously with **zero `MULS` instructions**, followed by 4–8 tiny 1D RAM-LUT lookups into the final output.

**Constraints.** Four-way 8-bit SWAR packing requires clamping/bounding partial sums to prevent lane carry (or 2×16-bit SWAR with one extra longword per 4 `L2` units), and `L2 = 4` doubles the readout LUT RAM per L1 neuron compared to scalar `H` (so `H=64 → L2=4` fits roughly the LUT RAM of `H=128`, ~384 KiB).

**Next smallest experiment.** Test the representational ceiling on host first: train matched two-seed `(768 → H) × 2 → L2(4 or 8) → 1` nets at `H=64` and `H=80` on BIG20 using quantized SWAR-compatible `L2` arithmetic and game-calibrated units. Play against `H112` at 98,304 counts and measure active-lane sparsity (including optional L1 sparsity penalty) to model exact MC68000 evaluation cycles (`H64 + L2(4)` vs `H112`).

**Decision.** Advance to an assembly port only if fixed-count 98k Elo beats `H112` (and beats matched-cycle plain width) on both seeds by more than its modeled 68000 cycle and memory price; confirm on Max Plus at cyclic 40/2.

**3.5 result.** [Arch pilot](../heracles/review/measurement/v35/arch_pilot/):
with matched `t12` calibration at 98k vs H112 (`v2`), `l2_8bip_skip_h64` scored
**−49.88 [−72.35, −27.82]**, `l2_4bip_skip_h80` scored **−10.86 [−35.03,
+13.20]**, and `l2_4bip_skip_h112` scored only **+8.14 [−13.04, +29.39]** —
far too small to cover its heavy extra readout and LUT RAM cost on the 68000.
Closed.

---

## 22. Cached heavy Pawn-King residual subnetwork

**Status:** [TRIAL] · 2026-12-21 · **Real +13–17 Elo neural win at equal nodes; excluded from 3.5 after full 68000 port lost −14.47% speed.**

**Hypothesis.** Three of Heracles's four costliest practical WDL loss categories (`adv_passer` 3.76 pp, `opp_castle` 2.63 pp, `king_center` 2.27 pp — [oracle study](../heracles/match/style_v32_analysis/full_report.md)) are governed by pawn structure and king placement, which change rarely during search. A rich residual Pawn-King subnetwork cached in a 64–128 KiB flat RAM table keyed by pawn+king hash pays its evaluation cost only on cache misses — breaking the rule that every neural lane is paid on every evaluation ([Round Table Entries 1 & 10](AGENT_DISCUSSION_ROUND_TABLE.md#L1391-L1395)).

**Constraints.** Cacheless 68000 RAM makes a 16K–32K entry pawn-king cache cheap to probe, and `I1` already maintains an incremental pawn key for `CORR` (so combining it with the two king squares adds minimal key-upkeep cost). Subnetwork weights must fit §19's disk budget.

**Next smallest experiment.** First run a zero-training census on warm 98k `H112` searches measuring pawn+king hash hit rate at 8K, 16K, and 32K entries. Stop immediately if the miss rate exceeds ~20%. Otherwise train a matched two-seed Pawn-King residual jointly with `H112` (or `H80`) on BIG20, calibrate units by games, and compare against pure width at matched amortized 68000 cycles.

**Decision.** Port to 68000 only if `(miss_rate × subnetwork_cycles + lookup_cycles)` plus RAM trade-off yields a positive projected 40/2 margin over `H112`, verified in fresh cyclic 40/2 games.

**3.5 result.** [Arch pilot](../heracles/review/measurement/v35/arch_pilot/),
[512-pair confirmation](../heracles/review/measurement/v35/final_confirm/summary.json) &
[68000 Mac build](../heracles/review/measurement/v35/mac_build/v35_pk.json):
**the neural hypothesis succeeded at equal nodes**, pooling **+16.64 Elo**
(`z = +4.55σ`) across 8 pilot runs (e.g. `pk_shallow_h112_s1`: +25.83 [+4.41,
+47.46]; `pk_deep_h112_s1`: +30.62 [+8.64, +52.84]; `pk_xl_h112_s1`: +27.88
[+7.03, +48.94]), and confirming **+13.24 [−2.14, +28.67]** on 512 fresh pairs
over `groupAB` (`pk_s1_i8_groupAB vs locked 3.4`: **+69.80 [+54.26, +85.62]**).
**However**, the full bit-exact 68000 port (`v35_pk`: biased-SWAR-16
`pk_accum_swar_m68k` + 16K×8 B STM-shared PK cache, 299/299 JIT + 51/51 interp
exact) ran at **423.58 counts/s** vs `v35_nopk`'s **495.25 counts/s**
(**−14.47% speed**, ≈ −28–30 Elo clock cost) because middlegame pawn moves
caused 12–22% runtime spend in PK cache misses (`second` 21.5%, `ordinary`
12.4%, `late` 6.3%). Excluded from 3.5; kept as a 3.6 lead only if a ≥3×
cheaper PK architecture (e.g. tiny H16–H24 or incremental pawn-only updates)
cuts miss overhead below ~4% of runtime.

---

## 23. Zero-per-node-cost online test-time calibration in RAM

**Status:** [REJECTED] · 2026-12-21 · Both §23a (root EMA) and §23b (`pawn^kings` / `32K` CORR) falsified.

**Hypothesis.** Main-search correction history (`CORR`) delivered +21.4 to +24.0 Elo at 98k because a compact 68k NNUE has systematic biases that recur across a single game, yet per-node correction lookups still cost 3.13% time/count (and extra non-pawn tables cost another 6.93%). Because 4 MiB RAM is abundant and root overhead is negligible across ~80,000 nodes/move, Heracles can accumulate `(search_score − static_eval)` residuals during a turn and fold a tiny regularized bias or low-rank readout update **once per move at the root** directly into RAM biases or active LUT rows (**0 cycles per search node**). In parallel, combining the two king squares with `CORR`'s already-maintained pawn key can test whether richer pawn+king correction beats plain pawn `CORR` with zero new Zobrist upkeep.

**Constraints.** Any online adaptation must stay strictly bounded, preserve host/guest parity and clean `ucinewgame` resets, and avoid destabilizing aspiration windows or cross-turn TT score reuse.

**Next smallest experiment.** On warm 98k `H112` game trajectories, log `(backed-up main-search score − static eval)` residuals per turn and measure offline whether a regularized ridge/EMA update from turn `t` reduces held-out error and improves sibling ranking on turn `t+1` beyond existing `CORR`. Screen both root-refreshed adaptation (0 cycles/node) and zero-extra-key pawn+king `CORR` against locked `I1` `CORR` in paired 98k host games.

**Decision.** Advance to a Mac port only if the online residual beats stock `CORR` (or matches its strength while eliminating its 3.13% runtime overhead) on fresh 98k pairs without increasing hard stops or aspiration retries, then confirm at cyclic 40/2.

**3.5 result.** [Offline §23a audit](../heracles/review/measurement/v35/s23_s24/s23a_s24_results.json) &
[512-pair §23b confirmation](../heracles/review/measurement/v35/final_confirm/summary.json):
for **§23a**, turn-to-turn residual autocorrelation after `CORR` was only
`r = 0.0488` across 2,885 turns (best fitted EMA reduced RMSE by only 0.59 cp:
112.46 → 111.87 cp; fixed EMA worsened it to 114.54 cp). For **§23b**, 512-pair
fresh confirmations over `groupAB` scored **−4.41 [−18.07, +9.23]** for `32K`
CORR and **−6.79 [−20.81, +7.22]** for `32K` CORR + `pawn^kings` (initial
256-pair screen was −2.71 [−22.74, +17.29]). Closed.

---

## 24. Shared multi-consumer accumulator signals

**Status:** [REJECTED] · 2026-12-21 · Falsified offline (zero predictive lift over cheap search counters).

**Hypothesis.** Heracles already pays to maintain and read 224 accumulator lanes per full evaluation. Extracting a cheap secondary scalar from those same lanes (e.g., predicting position volatility, tactical tension, or search-depth sensitivity) adds near-zero feature-extraction cost and can inform multiple downstream consumers: root time allocation (§14), variable-width quiescence trust margins (§15), or late-move reduction/extension modulation — directly testing [ORIGIN](../heracles/recursive/ORIGIN.md#L213-L217)'s untested multi-consumer hypothesis at 98k.

**Constraints.** Must reuse already-computed accumulator lanes without expanding incremental update cost; root-only consumption (time allocation) adds virtually zero per-node overhead, whereas interior consumption must clear its exact 68000 cycle price.

**Next smallest experiment.** On warm 98k `H112` searches, label positions with observable search-instability targets (whether the root move flips between 25k and 100k counts, or whether a reduced move fails high on re-search). Fit a tiny linear or 1D-LUT readout over frozen `H112` activations and measure out-of-sample predictive lift over cheap search-counter features alone (phase, score swing, legal-move count, best-move stability).

**Decision.** Drop if the accumulator signal adds no out-of-sample predictive lift beyond existing search counters. Otherwise wire it first into root time management (§14, zero inner-node cost) and require a win over a matched search-counter retune in fresh cyclic 40/2 games on Max Plus.

**3.5 result.** [Offline probe](../heracles/review/measurement/v35/s23_s24/s23a_s24_results.json):
across 699 warm H112 checkpoints predicting 25k→200k root move flips (21.75%
positive rate), cheap search counters achieved **AUC 0.7441** (logloss 0.4596)
versus **AUC 0.5361** (0.8086) for frozen H112 accumulator features alone;
combining them **degraded** AUC to 0.6203 (negative lift on every target:
`flip_25k_to_200k` −0.1238, `flip_50k_to_200k` −0.0384, `swing40_25k_to_200k`
−0.2178). Closed.

---

## 25. Compile the network into 68000 code at startup

**Status:** [IDEA] · 2026-12-29 · Lead for the version after 3.6. Do this in the dedicated optimization run, after the new architecture has been judged at equal counts.

**Hypothesis.** The 68000 has no instruction cache, so a program can write code into RAM at startup and run it at no penalty. Fixed weights could become straight-line instructions: no loop, no weight fetch, and nothing at all for a zero weight. Only the weights and a small generator would sit on the floppy.

**Prior record.** Proposed twice, and I found no test: [3.6 ideas mix §5.3](3_6_IDEAS_MIX.md) (guess: +2% to +6% speed) and [Round Table §20.4](AGENT_DISCUSSION_ROUND_TABLE.md), whose first step, a count of the clocks it could remove, was apparently never run. Two relatives did ship: 3.5 onward unpacks its compressed `CODE 2` into RAM at boot and runs it, and the network's lookup tables are expanded at boot.

**Estimate (textbook timings, nothing measured).** Heracles' packed tables are strong competition:

| One weight added to a running sum | Clocks |
|---|---:|
| Packed table, four 8-bit lanes per long: `ADD.L (An)+,Dn` | 3.5 |
| Packed table, two 16-bit lanes per long (3.6's accumulator) | 7 |
| Generated code, weight 1 to 8: `ADDQ.W #k,Dn` | 4 |
| Generated code, whole packed long: `ADDI.L #imm,Dn` | 16 per long, against 14 from a table |
| Generated code, zero weight | 0 |

- Dense packed rows get **slower** as code. The gain has to come from zeros.
- Jumping to a routine for each active input costs roughly 20 clocks. With 16 outputs and 75% zeros, that cancels the gain over a four-lane table.
- It should suit work that is always executed in the same order and has many zeros: a small judge's hidden layers, or lanes of 3.6's readout whose weights are zero in a given phase bucket.

**Constraints.** Generated code competes with the transposition table, the evaluation cache and the move-edge bank for RAM. The minimal disk has 318,978 heap bytes free, of which about 188,000 are safe to use ([boot study](../research/boot/README.md)). Verify under `--core interp` or the default JIT, never `--fast-smc`, which assumes code does not change.

**Next smallest experiment.** No code generation yet. Take the final network of the new architecture and count, per evaluation, the clocks that disappear if every zero weight, constant base address and loop branch is removed, less the added jumps and register reloads. Compare it with the best packed-table kernel for the same weights. If the network is still being trained, repeat with an L1 penalty priced in 68000 clocks and see how much accuracy each saved clock costs.

**Decision.** Drop it if the optimistic ceiling is under 2% of total time. At 65,536 counts, 1% of speed is worth about 3 to 4 self-play Elo ([referee study](../research/referee/)); expect less at tournament length.

---

## 26. New idea template

```markdown
## N. Title

**Status:** [IDEA]  
**Date:** YYYY-MM-DD  
**Artifacts:** paths to scripts/results  
**Hypothesis:** what would improve and why.  
**Constraints:** why it can work on 7.83 MHz 68000 / 4 MB RAM / 800 KB floppy.  
**What was measured:** method, sample size, numbers, controls.  
**Verdict:** promising / qualified / rejected, and what would falsify it.  
**Next smallest experiment:** one concrete step.  
**Caveats:** what the trial did not establish.
```

---

## Related documents

- [Heracles final architecture push](../reports/Heracles%20final%20architecture%20push.md) — strength experiments and freeze criteria before superoptimization.
- `docs/FUTURE_EXPERIMENTS.md` — concrete Max Plus performance/architecture experiments.
- `docs/ENGINE_RESEARCH_SURVEY.md` — survey of open-source engine techniques.
- `docs/HERACLES_IMPROVEMENT_PLAN.md` — prior engine improvement plan.
