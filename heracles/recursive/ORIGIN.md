# Can a chess engine learn what a neuron is?

**2026-12-18 · original proposal, before the first synthesis pilot.** Save
this as the starting hypothesis, even if the first implementation fails.
The user's question, in their words:

> I'd really like to work out some possible way of superoptimizing the
> neural net as a whole from a set of recursive primitives, along with some
> sort of method to measure or prioritize skill gain, possibly through
> backtracing and minimizing errors like you say. I suppose that process
> is itself like training a neural net. Except the nodes are primitive
> sections? It's a very esoteric idea to consider because I'm putting the
> cart before the horse here, starting with some vibe about the sort of
> solution I want to see before figuring out if it's even feasible. Feel
> free to suggest alternatives in this vein.

The intuition precedes the method. Preserve that freedom. The actual
question is whether the *units of learning* can be little programs whose
definitions, connections, representations and costs are themselves
learnable. A bigger conventional net or a clever extra table on the
current net is only one possible outcome. The user subsequently asked to
try variations of both programmatic and AI-guided approaches.

## Why start here?

* The objective is the strongest tournament player that can actually boot
  on a stock 7.8336 MHz MC68000 Macintosh Plus, 4 MiB, one 819,200-byte
  System 6 disk. Training, discovery and verification can be extravagant
  on another computer. Charge only the compiled player at play time,
  including the search it has to give up to pay for its knowledge.
* The lesson of `NE_PAIR_Q128` is that what the numbers **mean**, how
  they're packed and what the CPU does with them can be invented together.
  Scaling, signed packed lanes, address formation, lookup layout and
  instruction selection cooperate. Optimizing one at a time could rule out
  the very solution we wanted. Can we do that with *chess knowledge*?
* [X01](../discovery/release32/README.md) delivered +46.4 relative Elo
  at 60+1 over original 3.2 by preserving the chess computation but fitting
  more of it into the clock. Only 75 of 2,005 comparable first choices
  differed. This is motivation to look for consequential decisions, not
  a conversion factor between changed moves, speed and Elo. Additional
  speed work, 40/2 with carried time and anchor measurements are deferred.
* There's little reason to believe uniform static accuracy is the right
  currency. A correction of −3 cp at +42 against beta +40 can reopen an
  investigation. Correcting a 200 cp error on an irrelevant line may do
  nothing. Reopening the line might also waste the entire budget. We
  have to observe what happens next.
* The [old architecture trials](../../reports/Heracles%20architecture%20trials.md#neural-experiment)
  improved AD training contrast loss 0.12378 → 0.11682 but only took
  reversals from 126 to 125. A [pairwise LUT and cross-perspective
  product](../../docs/TRIED_IDEAS.md#network-size-features-and-quantization)
  already lost on one static test. [D13/D18, D53 and D59–61](../discovery/README.md)
  warn that teacher rankings can flip with depth, a cold FEN can lose the
  cause, and unfinished work can change the *next* turn. Do better than
  picking an interesting feature and hoping lower MSE transfers to chess.

## A network made of programs

Start with a typed, finite graph. Terminals can be piece/square events,
side-relative views, existing learned projections, phase, or cheap facts
already available to the caller. Internal nodes can be `PROJECT` (sum a
learned contribution over pieces), `ADD`, `DIFF`, `CLIP`, `LOOKUP`,
`JOIN` (two-input table), `SELECT` (conditional computation), or `SHARE`
(reuse). Each has input and output ranges, a mathematical definition,
parameters if any, a representation, update/invalidation rules and one
or more implementations with cost. For example:

```text
A = PROJECT(board, wA)          B = PROJECT(board, wB)
C = JOIN(CLIP(A), CLIP(B))     D = PROJECT(board, wD)
E = JOIN(C, CLIP(D))           score = ADD(E, ...)
```

The key step is **closure**: promote a useful composition such as C into
the vocabulary. It can have a name, a tested implementation, parameter
slots and multiple consumers. Future proposals can reuse, specialize,
inline or replace it. Extract repeated fragments even from promising
*intermediate* programs, then measure whether they help solve other
problems. Record both their expansion and the cost of sharing. A shorter
description needn't be a cheaper binary. Recursion in the **construction**
language needn't cost the Plus a single recursive call. Emit a bounded
acyclic schedule, tables and incremental updates.

One attractive unit on this machine is an 8×8 table combining two
three-bit symbols. With byte outputs that's 64 bytes; with three-bit
outputs the next such node can consume it. It can express thresholds,
conjunctions, compensation, or a code with no human name. Include the
cost of producing both symbols, clipping, indexing, reads and any
dependent loads. Multiplication is expensive; lookups aren't free.

The language should eventually express the existing FE evaluator
(48 projections in two mirrored views, QA128, eight heads, material)
as a starting program. Grow, refit, split, rewire, fuse, factor, share,
delete and replace **any** part, including the projections and the entire
network. A residual graft onto frozen FE is a controlled first test of
credit assignment, not the definition of the project. Permit coordinated
steps where neither half works alone. Keep a no-edit control and compare
to spending the same resources on ordinary training.

## Two backward passes

**1. Lost opportunity → search → requirements on evidence.** Start with
a decision and the game history it grew out of. Identify a credible
alternative and price the possible gain, uncertainty and cost of being
wrong. Look for the earliest place at which useful evidence was absent,
misvalued, dropped, or received too late. Trace both rivals, including
the opponent's best defenses. Record bounds, parity, retries, pruning,
TT and evaluation-cache producers, and partial-iteration salvage.
An upper bound is not an exact score; a TT return is not necessarily a
new neural evaluation. A principal variation alone is not causality.

The [quiet defense](../discovery/release32/quiet-defense.pgn) motivated
this distinction. The g6 pawn covers f7; `...Rf6` can attack it before
White doubles rooks. After `...f4 Reh1 fxg3 Rh8#` the capture was optional.
We do **not** know from that example whether Heracles missed `Reh1`,
misjudged a resulting position, or discarded a promising `...Rf6` line.
These imply different repairs. The historical FEN cannot recover that
warm search. Collect new cases with the missing evidence.

Ask for requirements such as “fall below this cutoff”, “order these two
leaves the other way”, “keep this reply alive”, or “retain this evidence
until the next turn”. Try small signed changes, opposing changes,
matched irrelevant sites, joint changes, and more search as controls.
Restore the same warm state and **independently fixed** budget for
each intervention. Rerun the real search including all new branches.
Count repairs, new errors, third moves, unchanged moves and downstream
effects. The smallest successful change in a tested grid is a witness,
not proof of a unique cause, monotonicity, generalization or optimality.
An inaccessible mistake may call for ordering or search, not evaluation.

**2. Evidence → evaluator → primitives.** Give a discrete node a vector of
counterfactual losses, one per possible output. For example
`[12,10,8,6,3,0,1,9]` prefers 5, tolerates 6, and says how bad other codes
would be. For `Y=T[A,B]` with B fixed and this the only path from A,

```text
loss_A[i] = loss_Y[T[i,B]]
T_new[a,b] = argmin_k sum(loss_Y_example[k] for examples at address (a,b))
```

An arbitrary 8×8 table of three-bit outputs has 8⁶⁴ configurations.
With fixed addresses, fixed downstream context and additive per-example
loss, accumulating and comparing 64×8 costs solves that block exactly.
Regularize sparse cells toward the incumbent and define ties and unseen
cells. No derivative through lookup, clipping or a conditional is needed.
This is **local** exactness. If two paths reconverge, recompute them
jointly. If changing a cell changes multiple leaves of one comparison,
other cells' inputs, the search, or cache traffic, the independent
minima may be wrong. Re-evaluate the whole candidate, refresh examples
on its new distribution and keep an undo path.

**Conflict as a request for invention.** Say a code 5 for an advanced
pawn needs +30 cp when dangerous and −25 when harmless. The same table
entry can't do both. Estimate the loss of sharing one choice versus
allowing separate choices; this gives an optimistic ceiling on the value
of distinguishing those cases in the frozen sample. Find the cheapest
available signal that realizes some of that gain on unseen games. Try
another projection, king proximity, rook access, an interaction, or a
previously invented subprogram. Check noise, teacher disagreements and
hidden search context before adding capacity. Merge codes whose uses
agree; remove modules that no longer earn their keep.

## How to search, and how to tell if it worked

1. **Construct by error.** Fit the current program, locate expensive
   unresolved conflicts, synthesize separators and refit affected blocks.
   Rank by recurring opportunity, probability of a useful repair, expected
   game-point swing, collateral losses and execution cost. Estimate on
   held-out histories. Don't double-count correlated leaves as many wins.
2. **Evolve programs.** Try subtree replacement, recombination, deletion
   and joint mutations. Fit numerical parameters separately. Keep diverse
   cost/quality tradeoffs and occasional temporary regressions to find
   cooperating edits. Test singles, combinations and their interaction
   where meaningful. Admit genuine dependencies.
3. **Learn, then compress.** Allow an expensive teacher or unrestricted
   graph to discover useful distinctions offline. Distill decisions,
   ordering or internal codes into cheap primitives. Contrast giving
   chess concepts up front with discovering them from lower-level signals.
4. **Compare proposal mechanisms.** Deterministic enumeration and fitting,
   generative proposals via the user's OpenAI account, decision-model
   prioritization including Gemini Decision 2, and hybrids. Separate
   inventing the menu from choosing from it. Use matched information
   and budgets, preserve prompts, outputs, failures, seeds and rejected
   proposals. Measure which method finds useful *implemented* candidates
   per budget; no assumed winner. Related leads: semantic backpropagation
   in genetic programming, discrete LUT networks, constructive networks,
   [library learning and coordinated synthesis](../../research_notes/Superoptimizing%20Heracles%20for%20tournament%20play/coupled.md).
5. **Three currencies.** Cheap counterfactual loss guides exploration.
   Measure actual repairs **and regressions** through warm search on
   other openings, including ordinary decisions. Ultimately use paired
   equal-time games on the target, reversed colors, opening-cluster
   uncertainty, fresh validation after adaptive selection. Teachers,
   static accuracy, counts, depth and even a spectacular one-off repair
   are diagnostics. They cannot award Elo. Keep the sealed tests sealed.

The physical contract includes reversible make/unmake, mirror crossings,
captures, promotions and castling, cache keys and invalidation, arithmetic
bounds, legal moves, game administration, packed disk size, boot workspace,
heap, stack and full caches. Measure linked guest code and whole games.
Keep exact transformations independently checkable and behavior-changing
changes removable. Preserve X01 as a control.

## What would change our minds?

First establish whether live errors admit **recurring, learnable**
requirements at all. If even targeted interventions rarely change useful
decisions, look upstream for missing lines. If interventions work but
requirements conflict on all cheap observations, test a richer input or
different place to use it. If training succeeds but fresh searches fail,
investigate selection, feedback and overfitting. If fresh searches improve
but games lose, price the work and test the proxy. Don't silently move
the goalposts to a metric that happened to improve.

The far end of the idea is one heterogeneous learned chess program: a
danger signal might contribute to the score, order a move, prevent a
reduction or pay for another reply. Let the optimizer discover **where**
a computation belongs and whether several uses can share it. A negative
result on fitting an extra pairwise term says little about that question.
