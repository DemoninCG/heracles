# Future Ideas — Untested & Promising Leads

This is the central project-wide tracker for **untested, speculative, or partially-tested
ideas** for Heracles (the 68K chess engine) and Max Plus (the Macintosh Plus emulator).
It is intentionally separate from `docs/FUTURE_EXPERIMENTS.md` (which tracks concrete Max Plus
performance experiments) so that both emulator ideas and engine ideas live in one visible place.
See [Tried Ideas](TRIED_IDEAS.md) for the record of completed trials and their outcomes.

**Parallel engine research:** [§4 — Controlled approximation: agent handoff](#4-controlled-approximation--agent-handoff).

**Heracles 3.4 experiments · 2026-12-20.** In suggested priority order, following
[Nicholas Carlini's Pentium Pro experiment](https://nicholas.carlini.com/writing/2026/algorithmic-improvements-chess.html):

1. [Cheaper correction history and per-color non-pawn keys](#5-cheaper-correction-history-and-per-color-non-pawn-keys)
2. [Lazy evaluation from the parent score and a tapered PST delta](#6-lazy-evaluation-from-the-parent-score-and-a-tapered-pst-delta)
3. [On-policy NNUE training at tournament depth](#7-on-policy-nnue-training-at-tournament-depth)
4. [Joint calibration of evaluation and search](#8-joint-calibration-of-evaluation-and-search)
5. [Jointly trained tapered PST residual](#9-jointly-trained-tapered-pst-residual)
6. [Direct PeSTO and NNUE blending](#10-direct-pesto-and-nnue-blending)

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

**Status:** [TRIAL] · 2026-12-20 · High priority.  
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

---

## 6. Lazy evaluation from the parent score and a tapered PST delta

**Status:** [TRIAL] · 2026-12-20 · Promising fixed-tree probe.  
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

---

## 7. On-policy NNUE training at tournament depth

**Status:** [IDEA] · 2026-12-20 · High priority.  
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

---

## 8. Joint calibration of evaluation and search

**Status:** [IDEA] · 2026-12-20 · Run once the candidate 3.4 features are fixed.  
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

---

## 9. Jointly trained tapered PST residual

**Status:** [IDEA] · 2026-12-20 · Secondary evaluation experiment.  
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

---

## 10. Direct PeSTO and NNUE blending

**Status:** [TRIAL] · 2026-12-20 · Low priority; cheap control for §9.  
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

---

## 11. New idea template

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
