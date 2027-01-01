# How I plan to look for a stronger chess player

**Aim:** discover a principle that lets a chess program play substantially better than Heracles 3.6 on an original Macintosh Plus. Boot the unmodified machine (7.8336 MHz MC68000, 4 MiB total) from one 800 KiB floppy. System 6 and the Finder are optional. Modern computers and large datasets are available for offline research. The Plus must play the entire game unaided.

**For an independent reviewer:** before reading further, write down how you would pose this problem, where you think the greatest opportunity lies, and the first observation that could change your mind. I would especially like to know which promising approach my plan might cause us to overlook.

## What I am willing to reconsider

Virtually everything about how to play, **including my own choice of research question**. The commitments are the rules of chess, the machine above and the ambition to get a large, genuine improvement in playing strength.

Heracles 3.6 gives us a demanding opponent and a record of what has worked. Its parts have been tuned together. For example, changing the scale of an evaluator can make a search discard good moves if the thresholds still assume the old scale. A long series of well-run negative experiments could therefore tell us a great deal about improving 3.6 in place while saying very little about what the Plus can ultimately do.

In particular, I am willing to reconsider:

- **What the program computes.** Does it need to assign a value to a position, rank moves, predict best defense, or explicitly represent a reason for its choice? Even the distinction between search and evaluation is optional.
- **How it organizes work.** A tree of individual moves, minimax backup, alpha–beta, a horizon measured in plies and a fresh calculation at each turn are all choices. A player could organize work around a different unit extending across alternatives or turns.
- **Where knowledge lives.** Reconsider the board representation, learned model, training targets, tables, memory allocation and division of work between offline preparation, startup and play. A replacement can reclaim the incumbent's space.
- **How we judge progress.** Node count, depth, prediction error, agreement with a stronger engine and even success against a single opponent can mislead. Each needs a reason to predict the result we care about.

That freedom goes both ways. If we can explain why an established method is hard to beat under these constraints, I will keep it. I want to identify what makes a large gain possible and how much of it survives on the machine. Novelty alone earns no credit in a match.

## Order of investigation and why

### 1. Formulate the problem independently · first pass complete

I wrote down [my initial account](formulation/README.md) before a broad external review so that we can see later which assumptions the reading changed. I had already read the repository, including earlier agents' ideas. The [five suggested directions](questions.md) are examples. They have no priority over a better question.

My current account asks which distinctions must be made before committing to a move and which can wait. It may already assume too much. For example, a player might reliably steer games toward positions it can handle cheaply. Studying only the mistakes 3.6 makes in its own games could miss that advantage entirely. I want at least one competing account that would change which games or computations we study.

**Update after independent review, 27 December.** The [new boot rule](boot/README.md) makes it possible to store considerably more knowledge. The [reviewer's experiments and follow-up](evaluation/README.md) give me a reason to prioritize evaluation: the same search with a stronger evaluator still won at one eighth the count budget. I also put less weight on my initial suspicion that simply finding the exceptional reply is the dominant difficulty. Naming a strong reply had little measured advantage over naming another reply in the reviewer's test. How the engine judges the continuation deserves equal scrutiny.

**Update after independent review, 27 December (late evening).** Ten consecutive studies after [formulation](formulation/README.md) (`live`, `readout`, `revisit`, `verdicts`, `threshold`, `lanes`, `settled`, `choice`, `clock`, `early`) stayed coupled to Heracles 3.6's frozen `(768 → 112)×2` architecture and `core68k.S` loop. Together they established three decisive negative results: (1) selective two-evaluator routing loses badly to coherent use of a stronger evaluator everywhere (`S16-always` 63.28% vs `S-lazy64` 46.09% and `S16-near` 51.56%) due to cross-branch interference and broad signal spread; (2) micro-patching frozen H112 (`readout`, `settled`, `threshold`, `early`) yields ~0 Elo; and (3) single-turn SF/panel move grading is severely distorted by search fragility (±1 cp noise scores +0.50 pp) and is retired as a selection metric. Meanwhile, [floppy](../floppy/README.md) freed **693 KiB on disk** and ~1.5–2.5 MiB of reallocatable RAM, while [visibility](visibility/README.md) proved exact O(1) incremental additive sliding-ray codes.

**Revised research guardrails (effective 27 December 2026):**
- **No binary patching of 3.6 (`core68k.S`) or frozen-H112 tinkering.** Keep released 3.6 strictly as a frozen opponent. Prototype new architectures in clean host C (branching from [Simple](simple/README.md) or standalone) before touching 68000 assembly.
- **Price against the iso-strength curve, not 3.6's 890 counts/s.** A coherent evaluator that costs 2×–4× more clocks per node can still win hugely in real time if its equal-count gain far exceeds ~140–180 Elo per doubling.
- **Require ≥ 64k–98k confirmation before porting**, and strictly preserve `second` and `confirm` openings (`screen` has been heavily exposed).
- **Establish the conventional ROM-floppy baseline first** (what known modern techniques—king buckets at full width, sparse SWAR-register L1→L2→L3, threat/visibility inputs, modern deep SF19 data, and verified search upgrades—earn inside 693 KiB disk / 4 MiB RAM), so any genuinely novel architecture is judged against *that* baseline as well as 3.6.

### 2. Review foundational work broadly · first pass complete

<a name="2-review-foundational-work-broadly--next"></a>**27 December 2026.** The [first literature review](../reports/Stronger%20chess%20on%20the%20Macintosh%20Plus.md) brings together chess and other games, decision theory, planning and control, human expertise and the offline construction of small programs. I found useful limits for particular decisions. The minimum computation for strong chess remains open.

**Revised question:** For a specified distribution of starts and colors, how little time per 40 moves would a player that fits the Plus need to reach a given expected score against released 3.6 at its full clock? At equal time, how far can it exceed 50%? Include the cost of finding alternatives and recognizing exceptions, the clock and knowledge left after the move, and the positions the player chooses to enter.

I would first ask whether the stronger evaluator still helps when both players judge the same continuations after resolving immediate tactics. If Heracles judges the teacher's lines well, prioritize discovering those lines and knowing when to stop. Then ask which improvements are predictable before paying for them, how extra storage could help with little extra work, and whether choosing a different move can avoid a difficult calculation altogether. These are competing explanations to develop in stage 3. The review selects no architecture.

### 3. Develop original, competing explanations before choosing an architecture

**First study, 27 December 2026:** [Which judgments change the move?](continuations/README.md) compares two evaluators on identical legal continuations and separates the choice of lines from the judgment of their endpoints. The study also tests [which scores to revisit](continuations/selection.md) and [whether the player can follow through](continuations/answers.md). A better judgment helped on the same lines, but partial substitution sometimes broke choices both full evaluators agreed on. Check the proposed move and its continuation separately. Keep label sources distinct from the engines used to judge a choice, and retain unresolved comparisons.

Try to derive what work is necessary under explicit assumptions, then try to evade the cost by dropping an assumption. Construct the smallest legal example that separates rival explanations. Seek both a case where the proposed principle should help greatly and one where it should fail. Check whether the opportunity is common or consequential enough in ordinary games to warrant pursuing.

Return to [surprising Heracles results](formulation/diagnosis.md) throughout. First check the comparison, sampling uncertainty and selection effects. Then separate implementation cost and interactions with the rest of the player from explanations that might apply to any player.

For example, in [N1](../heracles/review/measurement/v34/README.md#L399-L443) an evaluator reduced prediction error by 21% on one test and lost its match against the control. Does it rank the same alternatives less reliably at critical moments? Or does the loss emerge when its scores control which alternatives the engine ever sees? Comparing those two conditions could distinguish the explanations. A useful theory should predict a difference we have yet to observe.

### 4. Test the principle, then the player

Start with the cheapest test that could overturn the explanation: a counterexample, an exact small game, a controlled replay or a deliberately generous estimate of the possible gain. A weak first implementation warrants diagnosis. Record what actually failed and what evidence would justify another attempt. If the idea needs several parts to work together, test them together as well as separately.

For a plausible design, measure the cost of recognizing when to use it, including uneventful turns, errors, memory traffic, startup, peak RAM and disk footprint. [Fixed-work games](simple/README.md) can tell us how cheap its operations would have to be. Measure those costs on the emulated Plus and test across budgets; earlier effects have changed sign with thinking time.

For a strength claim, freeze the players, test plan and stopping rule before confirmation. Use fresh color-reversed opening pairs against released 3.6 at equal Mac time, initially [cyclic 40 moves in two hours](../heracles/review/measurement/v35/speed/final33/plan.md), and report game points and uncertainty by pair. Check transfer to other opponents before claiming general strength. The project's estimate of about 2,597 FIDE-equivalent for 3.6 has additional calibration uncertainty.

## What would make me change course?

If an attractive explanation works only on selected puzzles, look for its failure in ordinary play. If free access to the proposed knowledge buys little, check whether the player can use it before dismissing its value. If a bound rules out a whole family of designs, identify exactly which assumption carries the bound. If the review exposes a better way to frame the problem or organize the investigation, revise this plan and preserve the reason for the change.

The most useful criticism would identify an assumption I have quietly treated as compulsory, show how it could exclude a stronger player, and suggest an observation that would distinguish the two views.

## Baseline results and Track B direction (28 December 2026)

Diagnostics 1–3 and the conventional ROM-floppy baseline ([audit/README.md](audit/README.md), [revisit/README.md](revisit/README.md), [envelope/README.md](envelope/README.md)) established four durable benchmarks:

1. **Major banked-candidate result — RAM online search-time adaptation:** Porting Stockfish 19's 5-table residual correction history (`pawn`, `minor`, `nonPawnW`, `nonPawnB`, `cont2+4`) applied consistently in both main search and `quiescence()` directly into Heracles 3.6's search (`HH-5tbl-main+q`) scored **+40.1 Elo [+5.4, +75.6]** at 32k and grew to **+59.6 Elo [+25.9, +94.6]** on fresh openings at 98,304 counts (0 floppy bytes, ~256–320 KiB RAM, ~1–2% estimated 68000 cost), while TT-stored `staticEval` eliminated 96.5% of `g_eval_tt` hits (potentially reclaiming the 512 KiB eval cache). Even if Track B does not supersede it, this result alone warrants a future Heracles version once 68000-timed with incremental keys and confirmed on reserved books.
2. **Conventional static NNUE ceiling (~0 Elo priced):** Unconditional every-leaf NNUE expansion (`H224`, `KB4P`, `KB8`, sparse 3-bit `L2`, and L0 `visibility/` threats) fits inside the 737 KiB floppy / 4 MiB RAM envelope, yet hit the 68000 compute wall (~2.5–2.8 Elo per 1% slowdown): wider/king-bucket/L2 models scored **−35 to −195 Elo** priced, and the strongest static model (`W5a_T_3M`, `+43.7 Elo` equal at 65k) broke even at **`+0.0 Elo`** priced.
3. **Preserved non-NNUE floppy fallbacks (0% middlegame speed cost):** If novel Track B architectures do not consume the freed 737 KiB floppy space, **compressed 4-piece endgame WDL bitbases** (`KRPk`, `KQKR`, `KPPK`, `KNPK`, `KBPK`, etc.) and a **large compressed opening book** remain clean, zero-middlegame-overhead options to revisit before a release.
4. **Track B priority — genuinely novel compute-amortized / memory-rich 68000 architectures:** Because the 68000 is compute-starved yet memory-rich (4 MiB RAM + 737 KiB disk relative to ~0.6 MIPS), Track B prioritizes architectures that *avoid unconditional per-leaf compute*:
   - **Slow Floppy Teacher → Fast O(1) RAM Student:** Run a heavy 500–650 KiB evaluator on `<1–2%` of high-depth/PV interior nodes (~5–8% total time) to compute `Teacher − Fast` and seed O(1) RAM structural tables inherited by all descendant leaves.
   - **RAM-Rich Online Per-Search Feature Adaptation:** Push beyond 5 scalar hash tables (capturing the remaining ~54 Elo of Stockfish's `+113.8 Elo` corrhist gap and beyond) via online per-search feature/weight adaptation in 1–2 MiB of RAM.
   - **High-Hit-Rate Cached Sub-Evaluators:** Deep nonlinear pawn+king structure or material-imbalance evaluators cached in dedicated 256–512 KiB RAM hash tables (~98–99% hit rate → <1% CPU cost).
   - **Boundary-Gated Two-Tier Evaluation:** Trigger a rich threat/tactical evaluator (`W5a_T_3M`-class) only inside the narrow `|eval − β| ≤ band` cutoff/qsearch window (~2–3% amortized cost, extending `Band48`'s `+24.5 Elo` priced 98k result).

### Revision after independent review (28 December 2026)

[The review](rootwise/README.md) tested the four Track B items above, or the assumption under each. All games are on the host, mostly 128 pairs at 16,384 counts.

| Item | Evidence | Standing |
|---|---|---|
| Slow teacher, fast student | Errors correlate at 0.53 one move apart and vanish by four. Stockfish at depth ≥4, inherited: −51 [−87, −15]. Per-root readout taught by Stockfish: −5 [−42, +31]. | Drop in this form |
| Online adaptation in RAM | Correction history +26 [+4, +48] on new starts, about +36 pooled, before its 68000 cost. Learned per-root readouts gained nothing. | Time correction history. Do not extend it yet |
| Cached structural evaluators | Boards sharing pawns and kings but differing on five or more squares share almost no error (correlation 0.04). | Low priority |
| Boundary-gated second evaluator | Not retested. The affordable threat network gained nothing used everywhere or at main nodes. | Needs a much better second evaluator |

**New bar.** Before building, ask how accurate the design can be inside search trees. Stockfish with 60 cp of added noise at main nodes was worth +168 Elo, with 120 cp −35. Shipped H112 is at 118 to 132 cp and the best network tried at 99 to 104. No offline measure tried so far reliably predicts games, so a low error is necessary evidence and never sufficient.

**New order.** (1) Train on quiet search-tree positions. (2) Prototype a large, slow evaluator, up to about 59,000 clocks per call. (3) Repeat the main-node judge with half inheritance at 65,536 counts or more, priced. (4) Time correction history on the 68000.
