# Chess from first principles on the Macintosh Plus

**If you had never seen a chess engine, what would you ask a 7.83 MHz computer to work out before playing a move?**

Your aim is to discover a principle that makes substantially stronger chess possible on the original Mac Plus. Heracles 3.6 is a formidable opponent and a reproducible control. Every architectural choice is open. A new theory of how to choose a move belongs here even if its first implementation plays badly.

**For an independent review, start with the [research plan and its rationale](methodology.md).** It sets out what is fixed, which assumptions I would reconsider, and what evidence would change the direction of the investigation.

## Start by explaining a bottleneck

**Give a fresh researcher the observation and the constraints. Leave the proposed fix out of the question.** Try this prompt on a position where time is scarce:

> What decision is difficult here, and why? Which facts must any player discover to make it well? Which costs follow from chess, which from the machine, and which arise only because of how we describe the problem?
>
> Give two explanations that predict different behavior. Find the smallest change to the position or the budget that separates them. Now imagine the most expensive operation were free. What would still be hard?

Take a first pass in your own terms before reading the suggested designs. Question whether a player needs a tree, a score for a position, or even a notion of depth. Low throughput in nodes per second (NPS) describes **one algorithm on this machine**. How else could you measure progress toward a good decision?

### A real puzzle to try

In [release case `ordinary/31`](../heracles/review/measurement/v35/speed/results/suites-x1.json), Black is to move:

```text
r1b2rk1/ppq1npbp/2n1p1p1/2ppP3/2P2B2/3P1NP1/PP2QPBP/RN3RK1 b - - 2 10
```

Heracles prefers `…h6` through seven completed iterations (15,441 counts), then `…b6` at the eighth (32,923). **What did the extra work buy?** The trace establishes only that the preference changed. How would you decide whether that change mattered, and how little work could establish it? Replay with `position fen <FEN>` and `go depth 9` in the [host UCI engine](../docs/WINDOWS.md).

In [D48–49](../heracles/discovery/README.md#d48--what-can-the-caller-tell-apart), earlier agents asked what the code using an exchange calculation could actually distinguish. Five callers needed just one bit. The resulting redesign cut the ordinary suite from 659,896 to 632,681 guest ticks. What distinctions matter to the player at the board?

## What fits on the machine?

**Rule from 27 December 2026: boot an unmodified Macintosh Plus from one 800 KiB floppy and play the entire game on that machine.** A minimal runtime or a self-contained game is allowed. System 6 and the Finder are optional. The shipping 3.6 disk remains the control.

| Constraint | What it means for a new design |
|---|---|
| 7.8336 MHz MC68000, 16-bit data bus, no CPU cache or barrel shifter | Count instruction fetches and data transfers. Try building the algorithm around operations this processor does cheaply. |
| 4 MiB RAM total | Include the runtime, display, stack, tables and any temporary space for loading or expansion. Recheck strength when reallocating memory from the transposition table. |
| One bootable 800 KiB floppy | The [ROM-only build](boot/README.md#current-research-baseline) leaves **677 KiB free on disk**. Available memory with all accelerators is considerably tighter. Include loader, runtime, interface, engine and data. |

For scale, [3.6 measures 890.17 counts/s](../heracles/releases/3.6/engine.json): roughly 2,670 counts in three seconds or 160,000 at the nominal 180 seconds per move in 40/2. Modern machines can help discover algorithms, train models and generate tables offline. Everything needed to **play** must run on the Plus.

The [evaluation investigation](evaluation/README.md) examines the reviewer's Stockfish swaps and asks which parts of a teacher's knowledge are worth storing, retrieving or calculating selectively.

**[First original study: which judgments change the move?](continuations/README.md)** A single score change recovers a better move by rewarding a bad continuation. The study separates move discovery from judgment, tests a rule for choosing where to spend more computation, and checks the conclusions against other engines.

**[Second study: when will the search use a judgment?](live/README.md)** The range of the scores along a path gives an exact measure of influence on a fixed game. Experiments in selective play examine the price of finding those paths in time, whether a later cache reader benefits, and what preparation survives an opponent's reply.

**[Third study: can the Mac learn from these uses?](readout/README.md)** Loading a full table of learned curves costs 56 additional resident bytes on the minimal disk. The old scores reproduced all 299 timing cases exactly. The next question is what to put there.

**[Fourth study: what does the missing table entry tell us?](revisit/README.md)** If the machine has an evaluation but no tabled search result, a tactical leaf may have become a decision inside a deeper search. A working 68000 prototype computes a second learned judgment of attacks and defenses at this point. The separate [one-bit study](live/questions.md) finds a position where the right threshold answer still hides a mate in one.

**[Matched tactical questions](verdicts/README.md)** compare unsearched and searched labels, Stockfish–Patricia blends, independent referees and the fitted models on two branches facing the same numerical question. **[Counterfactual training](threshold/README.md)** asks whether a stand-pat correction can matter once the captures are considered. The [guest referee](clock/plan.md) checks legal play, clock use and independent replays of whole games.

**[Learning after captures](settled/README.md)** follows each position to the stop responsible for its value. A discrete solver tests a change to the [input weights](lanes/README.md) on both boards in a comparison and from both viewpoints simultaneously. The [visibility study](visibility/README.md) derives exact additive encodings of blocked sliding attacks and lower bounds on the number of states needed to represent them.

**[One evaluator or a choice?](choice/README.md)** compares constant and conditional spending on the positions actually reached in games. The [value of an observation](threshold/information-plan.md) measures how much the second calculation can add once the cheaper first one is already allowed to use everything the selector knows. [Consistent answers](choice/monotone.md) gives an exact criterion for deciding when a second evaluation can be skipped.

**Status after the 27 December review:** The branches that patched or routed around frozen H112 ([readout](readout/README.md), [revisit](revisit/README.md), [threshold](threshold/README.md), [settled](settled/README.md), [choice](choice/README.md), [early](early/README.md)) are **closed**. The three fast diagnostics and the conventional ROM-floppy baseline are now **complete**:
- **[Search-gap audit & online adaptive evaluation](audit/README.md)** (Diagnostic 2): Stockfish 19's `+132.9 Elo` clean search advantage over 3.6 at 32k uses **3% fewer NNUE misses**, and **86% (`+113.8 Elo`)** comes from its 5-table residual correction history applied in both main search and `quiescence()`. Porting that 5-table residual corrhist + qsearch correction directly into Heracles 3.6's own search (`HH-5tbl-main+q`, 0 floppy bytes, ~256–320 KiB RAM) scored **+40.1 Elo** at 32k and grew to **+59.6 Elo [+25.9, +94.6]** on fresh openings at 98,304 counts.
- **[98k depth transfer of threat features](revisit/README.md#98k-depth-transfer-diagnostic-diagnostic-3--completed)** (Diagnostic 3): At measured 68000 speed at 98k, the 16k ranking completely inverted — always-on `every:Risk` dropped to **−19.0 Elo**, `qwrite:Guard` washed out to **+4.1 Elo**, while narrow window-gated `Band48` (`|H − β| ≤ 48`, 6% slowdown) grew unpriced (`+46.4 Elo`) and stayed positive priced (**+24.5 Elo [−3.0, +52.2]**).
- **[Conventional ROM-floppy evaluator baseline](envelope/README.md)** (Diagnostic 1 + `M0`–`M5` / `W0`–`W5`): All 8 conventional NNUE upgrades (`H224`, `KB4P`, `KB8`, sparse 3-bit `L2`, `visibility/` L0 threats, and combinations) fit inside the 737 KiB floppy / 4 MiB RAM envelope, yet unconditional every-miss scaling hit the 68000 compute wall (`−35` to `−195 Elo` priced for wider/king-bucket/L2 models; the best conventional model `W5a_T_3M` held `+43.7 Elo` equal at 65k but broke even at **`+0.0 Elo`** once priced for its modeled 14% clock cost).

Active research now moves to **Track B: genuinely novel 68000-native architectures** built around these findings (e.g., slow floppy teacher seeding fast O(1) RAM adaptive tables, RAM-rich online per-search feature adaptation, and boundary-gated two-tier evaluation). See [methodology.md](methodology.md).

**Update, later on 28 December.** An independent review ran 37 further matches: [How far does a judgment reach?](rootwise/README.md) It changes the Track B priorities. Seeding descendants or per-root tables from a slow teacher failed even with Stockfish as the teacher (−51 and −5 Elo). Correction history replicated at +26 [+4, +48] on 200 new pairs, against +59.6 on the first 100. The threat network's gain at equal counts was +6 [−17, +29] on 256 pairs. A judge at main nodes appears to need an error near 60 cp, about half of today's, to be worth much. Training on unfiltered search-tree positions cost about 90 Elo. The leading candidates are now quiet tree positions for training, and a large, slow evaluator.

**Update, 29 December.** [Which direction next?](referee/README.md) reviews [bigdata's recommendations](bigdata/FRONTIERS.md) with 30 matches on 512 unused starts. `RAM1C` repeated at +56 [+42, +72] and held at 163,840 counts, but 10% extra time erased nearly all of it. The policy's +80 to +130 target is not supported. 25% more speed was worth +80 at 65k. New lead: 3.6's errors are shared by sibling moves (correlation 0.78), so a player can price a family of quiet moves with one judgment and never evaluate the children. That scored +33 [+14, +52] at 163,840 counts with 27% fewer network evaluations. Its 68000 cost is unmeasured.

**Independent audit, 29 December.** [What can a single reply tell us about twenty moves?](independent/README.md) recounts the earlier work, tests one teacher query per family in 768 new host games, and measures how often one opposing capture works across the quiet moves. The [evidence audit](independent/AUDIT.md) corrects the timing, training, memory and equivalence claims. No gain over 3.6 at equal Mac time has been established for these candidates.

## After your first conjecture

* **For the first literature review:** [What must the Macintosh Plus calculate?](../reports/Stronger%20chess%20on%20the%20Macintosh%20Plus.md) examines what a stronger teacher contributes, when extra calculation pays and how a different move can simplify later play.
* **For inspiration:** [how recent mathematical breakthroughs happened](mathematics.md), especially the agents who proved a limit on their own approach and found a way past it. [Five optional directions](questions.md) give examples of how to turn a theory into a first test.
* **For prior work:** check the [earlier discussions](../docs/AGENT_DISCUSSION_ROUND_TABLE.md), [trials](../docs/TRIED_IDEAS.md) and [archived branches](../docs/ARCHIVED_BRANCHES.md). Identify the nearest attempt and which assumption you changed.
* **For a first match:** [Heracles 3.6 Simple](simple/README.md) is a readable opponent for fixed-work games on Windows and Linux. Run `make simple`, then give the match runner your UCI executable. A slow prototype can use its full budget on every move. If it counts work differently, vary its allowance and find where the match becomes competitive.
* **For evidence:** a proof on a restricted game, a counterexample or a measured upper bound on the opportunity can save months. The [Max Plus mailbox](../heracles/match/mac_driver.py) gives guest timings. The 3.6 replay suites check the control. For a strength claim, freeze the players, use fresh color-reversed opening pairs at equal Mac time, and report uncertainty by pair. See the [cyclic 40 moves / 2 hours protocol](../heracles/review/measurement/v35/speed/final33/plan.md).

## Leave a result someone can build on

Keep the release intact. Give each investigation its own directory here. Put the **unexplained observation and smallest reproducer first** so the next researcher can form an independent view. Then give your assumptions, closest prior work, evidence and next question. Label what you proved, measured and guessed. Include the revision, commands, seeds and budget for experiments. A failed prototype rules out exactly what it tested. Save the position that broke it.
