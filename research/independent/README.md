# What can a single reply tell us about twenty moves?

29 December 2026 · [Audit of the research so far](AUDIT.md) · [Reproduction](#reproduction)

```text
r2q1rk1/p2bppb1/1p3npp/6Q1/2P5/2N1BNP1/PPn1PPBP/3R1RK1 w - - 0 1
```

White to move. The first family in `referee/build/full0.bin` contains 26 quiet moves classified as safe. After `Bc1`, Stockfish 19's static score is **+152** for White; after `Qf4` it is **+99**. Let Black play just one particular reply if available, then resolve exchanges. The scores become **−410 and +99**. The reply is `…hxg5`. It survives 23 of the 26 moves. “Safe” tests the moving piece on its destination. White's queen was already hanging.

**My primary bet is to evaluate the board once, identify the opponent's most consequential reply, then find which moves change that reply.** Start with one reply and a cheap ordering rule. Make the expensive unit of work an objection that applies to several alternatives. The current family engine has to build a detailed list before it can answer a question that often depends on just a few of its entries.

For the next release I would first time a cheaper, behavior-preserving implementation of RAM1C, the expanded continuation and correction histories. I would also test a fast integer evaluator. The evidence for [Direction A](../bigdata/FAMILY_AND_DIRECTIONS.md) falls short of a +90 to +130 Elo forecast. **No new player in this study has been timed on a Plus.**

## 1. What the family score actually represents

Orient scores to the player about to move. Let `S` be a static teacher expressed in centipawns for the player whose turn it is; `Bᵖ` is the same placement with the turn reversed and en passant cleared. The pass is a counterfactual input, never a legal choice. For each safe, nonchecking, ordinary quiet `m`:

```text
Y(m) = −S(B after m) = P + d(m)
P    = −S(Bᵖ)
d(m) = S(Bᵖ) − S(B after m).
```

This identity needs no fitted network. What matters is whether the average displacement `d` is small, whether *one* evaluator can predict it and the outliers, and what the player uses each part for. The ordinary parent compares boards with **different** players to move. A pass compares the same material, same turn and usually almost the same threats. This suggests an experiment before training anything.

I rebuilt all 216,557 parent placements and evaluated both turns. All H parent scores matched the archive. The rows omit castling rights, en passant and halfmove clock; rebuilding SF19 parents with those cleared moved scores by 5.34 cp RMS. The target is the mean of the original safe quiet children. I used the previous study's `|mean|, |H parent| < 1000` mask, fitted an intercept and slope on shard 0 (71,229 rows) and evaluated on shards 1–2 (143,023). These are development data with repeated roots and prior calibration exposure; see [provenance](AUDIT.md#training-export-and-holdouts).

| Predictor of family mean | Raw RMS error | With affine fit | Fitted, `abs(H) < 150` |
|---|---:|---:|---:|
| H parent | 162.7 | 123.0 | 102.9 |
| H pass | 139.6 | 117.8 | 94.5 |
| F7 parent | 158.3 | 114.7 | 93.4 |
| F7 pass | 146.5 | 112.7 | 90.4 |
| H and F7, both turns | — | 104.7 | 84.9 |
| Joint H36 + T3, exported C++ | 109.7 | 80.3 | 70.6 |
| J10 M4, exported C++ | 107.2 | 76.7 | 66.8 |
| SF19 parent | 130.6 | 89.8 | 59.4 |
| **SF19 pass** | **31.3** | **28.7** | **23.7** |
| SF19 both turns | — | 28.5 | 23.5 |

The C++ judges use the archived legal list and explicit exchange labels where requested. Their exported outputs are deliberately on H's scale; the difference between columns is important. The simple rule `P−8` gave **30.35 cp RMS over all 216,557 rows**, with no slope fit. Its error on the test mask ranged from 21.4 cp in the highest phase bucket to 57.0 in the pawn bucket. Just swapping H or F7's turn is a weak intervention. The teacher has learned something about playing second that the smaller evaluators largely lack.

I also reproduced the [sibling decomposition](../referee/family.py) on its own different mask: 214,151 families, 4,182,216 children; 115.37 cp shared, 60.90 within, correlation 0.782. Refit the slope **within** families and H leaves 57.47 cp, sparse delta 53.70, both 52.05 (descriptive fits). Correlation of 0.782 describes residual variance on this population. It gives no percentage of decisions or Elo attributable to the level.

## 2. Play the conjecture against 3.6

I changed a private copy of the [referee family player](../referee/familyplay.py). One SF19 call supplies a level before looking at any child with the teacher. The original exchange, legality and check tests, history, ordering, futility, inheritance and 3.6 evaluation elsewhere remain in place. The first comparison used `P−8` with `delta16` vs the same number for every plain move. After seeing that comparison I added the ordinary parent and a cheap learned table. Both shifts are rounded empirical offsets. The ordinary query retains the real clock and turn; the pass uses Heracles' null-move state.

**Host pilot only:** 16,384 counts/move on each side, 64 reused referee openings (IDs 0–63, 56 clusters), both colors, 128 games per arm. Six new arms, 768 games. These small samples test large effects. Calls are free in this experiment. SF19's 98.5 MB network cannot run in this boot envelope.

| Source of level and move differences | W / D / L | Score | Match Elo [95%] | SF calls/turn |
|---|---:|---:|---:|---:|
| [Pass −8, delta16](pass.jsonl.gz) | 91 / 28 / 9 | 82.03% | +264 [203,343] | 1,020 |
| [Pass −8, no differences](flat.jsonl.gz) | 68 / 37 / 23 | 67.58% | +128 [74,188] | 1,039 |
| [Parent −95, delta16](ordinary.jsonl.gz) | 86 / 33 / 9 | 80.08% | +242 [192,302] | 1,018 |
| [Pass −8, 24 KiB table](lookup.jsonl.gz) | 75 / 37 / 16 | 73.05% | +173 [119,237] | 1,005 |
| [Pass on H scale, delta16](pass-H.jsonl.gz) | 81 / 41 / 6 | 79.30% | +233 [183,294] | 1,009 |
| [Frozen judge on teacher scale, delta16](frozen-S.jsonl.gz) | 43 / 37 / 48 | 48.05% | −14 [−59,31] | 0 |
| Referee SF19, up to six children, same 64 starts | 94 / 21 / 13 | 81.64% | +259 [201,333] | — |
| Referee H parent, delta16, same starts | 48 / 44 / 36 | 54.69% | +33 [−19,86] | 0 |
| Referee frozen judge, delta16, same starts | 46 / 45 / 37 | 53.52% | +24 [−16,65] | 0 |

**The strongest challenge to my own idea:** despite the difference in fitted family error (89.8 vs 28.7 cp), the pass arm gained only **+1.95 [−5.44,+9.35] percentage points** over the ordinary teacher. The six-child comparison was +0.39 [−7.96,+8.74]. These intervals allow meaningful differences. One teacher call per nonempty family was sufficient for a large effect in these games; its best orientation remains open. I would stop ranking architectures by error against the quiet mean.

**What did hurt:** dropping all differences cost 14.45 [4.43,24.48] points. I trained a [single signed byte per piece/from/to](moves.bin), mirrored by side and king file, using clipped within-family deviations on the referee's training rows. That cost 8.98 [1.22,16.75] points vs delta16. These tests retain expensive classification and use a very strong level, so they neither time a Mac design nor establish the corresponding losses under J10. They do give a reason to keep contextual differences. The shared scalar cancels in the ordering of two ordinary moves; even perfect knowledge of it cannot decide which one to try.

**Last control: could the new scale alone be doing it?** I crossed the scales after seeing the first four results. Match the H child mean and spread with `0.776 P + 14.5`; conversely move the frozen H-calibrated judge toward the teacher with `1.25 J − 30`. These are rounded moment matches from shard 0, applied just to the level. Putting the pass on H's scale cost 2.73 [−4.24,+9.71] points. It still beat the frozen judge by 25.78 [17.98,33.58] points on that scale. Putting the frozen judge on the teacher scale changed its result by −5.47 [−13.95,+3.01] points. The large difference survives this particular calibration challenge.

My interpretation is that the player cares about a subset of differences between lines, especially across quiet and tactical alternatives, much more than the average centipawn error captures. A second explanation is that *where errors recur* matters more than their size. To separate them, keep the marginal score adjustments fixed, permute them among boards matched on phase, H, depth and window, and compare coherent per-position assignment with fresh assignment per occurrence. Measure the damage to repeated comparisons and the eventual game score. Never treat a successful offline permutation test as a rating estimate.

## 3. A second thing the children share

The **identity** of a strong reply can stay the same even when its value changes. I ran two restricted games on every eighth archived family: **27,070 families, 524,783 quiet children**. Many observations come from the same root. For every candidate, the opponent can stand or make any legal nonchecking, nonpromoting capture passing `see_ge(0)`, the static exchange test. Both sides have the same options thereafter up to one or four capture plies. SF19 evaluates the stops. This deliberately omits checks, quiet defenses, promotions, losses that pay back later and real search pruning. The same restrictions apply on the hypothetical pass.

**Test:** solve the pass position once. Keep its best opposing capture `r` if better than stand. At each child compare standing to allowing only `r` when eligible, resolving **all** subsequent allowed replies. Compare this with solving every allowed first reply. The shared calculation here discovers the reply; its continuation is revalued separately in each child. The score of the pass line alone is insufficient.

| Diagnostic | One capture | Four capture plies |
|---|---:|---:|
| Children where all replies lower stand by ≥100 cp | 125,066 | 90,733 |
| Of those, shared reply attains the full minimum | 94,988 | 69,051 |
| Children still overestimated by ≥100 after the shared test | 26,322 | 19,771 |
| Mean loss from picking the best teacher stand-pat move | 36.49 cp | 23.75 cp |
| Mean loss from picking after testing the shared reply | 19.56 cp | 10.92 cp |

At four plies the pass lost ≥100 in 4,229 families (15.6%). There the same reply reached the full minimum in **63,325/67,937 = 93.2%** of severe child losses. The other families still contained **22,796** severe losses. Looking only at threatened positions would conceal an important failure mode.

**Can we find it cheaply?** As a follow-up I used the highest victim type among eligible pass captures passing `see_ge(80)`, with no teacher for selection. Add 100 cp for moving the victim or, separately, subtract 100 if the same capture remains eligible. No fitted coefficients. The latter still uses a child exchange and legality test. Score against the four-ply reference; average the loss from the best available move, one vote per family, ties in archived history order.

| Ranker | All families | 9,487 with a detected threat | No detected threat |
|---|---:|---:|---:|
| History's first safe quiet | 94.24 | 164.85 | 56.15 |
| H child | 91.59 | 163.38 | 52.85 |
| `delta16_sp` | 59.44 | 77.24 | 49.83 |
| Delta + move the victim | 55.44 | 65.85 | 49.83 |
| Delta + capture remains eligible | 53.98 | 61.66 | 49.83 |
| Delta + H's one-capture loss if eligible | 54.51 | 60.48 | 51.29 |

The `see_ge(80)` rule flagged 4,120 of the 4,229 large pass losses and picked the same capture as the four-ply teacher in 3,755. It flagged 9,487 families in total, so it is a broad screen. Much of the cheap improvement comes from identifying the threatened piece. The difference between 55.44 and 53.98 cp sets a demanding comparison for computing masks. This test offers no evidence of a gain over 3.6 with its own tactical search enabled. It also shares the exchange filter between prediction and reference. Replicate with checks, unfiltered captures and an independent judge before trusting it.

**Keep the failures.** In `1r4k1/p2q2pp/8/4pp2/P2p3P/6PQ/5P2/3R3K b - - 0 1` (row 170024), the pass has no useful capture. `…f4` opens the h3–d7 diagonal to `Qxd7`; static +499 becomes −704. In row 160, the apparent 1,371 cp collapse after `Qa8-c6` shrinks dramatically after exchanges (+743 → −628 → +505). In `8/8/p7/P3p2p/1P4kP/4P1P1/3pK3/8 w - - 0 1` (row 188336), pass scores +340, `Kd1` +291 and `Kf1` −437. The pass approximation needs special care near promotion.

## 4. A different organization for search

For a fixed local game let `v(m,r)` be our backed-up score after our move `m` and their reply `r`. For any nonempty subset of legal replies `Rₘ` inspected so far,

```text
V(m) = min over all r of v(m,r)  ≤  U(m) = min over Rₘ of v(m,r).
```

One verified reply worth at most the incumbent's lower bound eliminates a candidate from **strict** contention. A bad guess about a reply can waste work; it need never eliminate a move. The observation suggests computing a column of objections across the moves that still matter, then deciding whether another column or a deeper answer is worth more. The inequality requires actual values or sound bounds in the same game. Predicted scores, passes, stand pat outside the restricted game and selective search results have no such guarantee.

### The more ambitious version: evaluate the exceptions exactly

Suppose we are designing the representation from scratch. Choose a sum of small nonlinear tables. Each has an additive integer index `zⱼ` made from local facts (for example, [blocked line codes](../visibility/README.md)). Support can be fixed by construction. A quiet move changes the indices by `a`, a reply by `b`. When the changes compose, the exact two-move score is

```text
E(m,r) = E(m,∅) + E(∅,r) − E(∅,∅)
       + Σⱼ [ fⱼ(zⱼ+aⱼ+bⱼ) − fⱼ(zⱼ+aⱼ) − fⱼ(zⱼ+bⱼ) + fⱼ(zⱼ) ].
```

All four corners must use **one** viewpoint, phase, feature frame and output head. The empty action is a reference, with no claim to legality. Group captures by resulting phase; rebuild or fall back for noncomposing moves, king-frame changes, history and special rules. Each bracket is identically zero if either increment is zero. This is exact for arbitrary tables, including discontinuous blockers. The [Taylor trial](../bigdata/probe_taylor_delta.py) used a local gradient; the finite difference retains the interaction itself.

This gives a concrete alternative to evaluating each pair separately. For each table keep a bit mask of quiets that change its index. OR the masks touched by a reply to get candidates needing a correction. For the other legal candidates in the group, the reply contributes the **same additive change**. Visit replies from worst to best for us: the first eligible, noninteracting reply for each row supplies its minimum over those replies. Compare separately against interacting replies, exceptions and stand. The number of joint table calculations is bounded by `Σⱼ (#moves touching j) × (#replies touching j)` within a group. Charge for the masks, legality, sorting and single-action scores as well. Dense NNUE lanes make this bound unattractive.

**Train for the cost of the cross-products.** A frequently changing factor can be cheap if almost no opposing reply touches it. Penalize the measured products on actual reached families, alongside the loss of selecting a bad move after replies. Permit a dense positional component computed once, then a sparse term that locates tactical exceptions. This is a hypothesis about the error a compact representation can tolerate. The identity proves arithmetic reuse for the model; it does not prove the model plays good chess.

**A check against wishful thinking.** I evaluated all four SF19 corners on the 157,533 quiet/reply pairs where the one-ply pass capture remained eligible. I gave SF the same player to move at every corner, with its native material and phase handling. Reusing the capture score unchanged missed by 79.9 cp RMS. Adding the quiet's effect measured without the capture still missed by **71.3 cp**; median absolute error 27, 99th percentile 280. Simply calling two moves interacting whenever any endpoints share a rank, file or diagonal marks 78% of these pairs, and even the other 22% have 53.6 cp RMS interaction. A viable factorization must learn which interactions to encode and detect new threats. This is a serious obstacle to a geometric shortcut.

### My order of experiments

1. **Try searching a common reply before pricing the whole list.** The nearest ideas are [the original mask question](../questions.md), [threat moves after a failed null search](../../docs/AGENT_DISCUSSION_68K_NNUE.md#L1090), and [visibility](../visibility/README.md). At the first quiet list that matters, reuse an available reply from a pass, earlier sibling or failed search. Represent up to 32 candidates in a longword; split longer lists. Mark victim escapes, interpositions, changed defenders, opened lines to a more valuable victim and king moves. Use these masks for ordering and to decide **where to verify**. Try the common reply first on surviving children. Keep normal search for exceptions. Start without speculative cutoffs. Compare with just trying the previous sibling's reply first, and with the one-victim bonus. Count *checks avoided*, new reply searches, and net guest ticks including building masks. Stop the mask branch if it cannot beat both simple controls. The ambitious version carries a set of candidates through more than one common response, splitting on changed dependencies.
2. **Train the base and the family together around the two turns.** One compact representation should answer ordinary stand pat, the opponent-to-move baseline, and a small number of contextual move differences. Teach both turns on the same placements, plus differences after captures and exceptions where a new reply appears. Oversample depth one, which is absent from the family files. Keep positions that match the *previous* best or threshold; preserve independent ordinary game and quiet labels. Compare to a matched-size single head on the same data. Measure whether margins between quiet candidates, previous tactical candidates and draw survive through exchanges. Require wins in games; the oracle controls warn that minimizing the mean alone is insufficient.
3. **Make the hardware work serve both questions.** For an additive two-view pair readout, the opposite turn simply exchanges the view coefficients. At boot pack the ordinary and reversed contribution for each pair into one longword. Add packed values, correct the signed low-word borrow once per bounded subtotal and separate the two answers. At H64 there are **64 pairs across both views**; 8 phases × 64 pairs × 64 entries × 4 bytes = 128 KiB. This doubles the word table, shares indexing and costs an extra bus transfer on an active contribution. Prove subtotal and accumulator bounds, include the 64 KiB Q2D table, and measure against a word-only version with a second pass on demand. Keep a cached parent when cheaper. A successful design can obtain a family estimate without rebuilding a full board graph.
4. **Build a conventional challenger alongside the research prototypes.** Use the [exact 8 KiB index tables](AUDIT.md#memory-hashes-and-score-consistency) for RAM1C and time the complete update/read/learning loop. Try H64/H80 only with integer-aware training and whole-search timing. At a 40% network share, reaching 0.80× total requires halving network time with all other work unchanged. Reprice refreshes, castle/king mirror changes, edge-table losses and redraws. If the faster integer base loses its handicapped match, retain H and test the search idea independently.

### Decisions on A–D

* **A (speed):** valuable feasibility test. The specific 0.78–0.85× and strength forecast are unverified. The earlier faster-cap trials of F2 and F3 were near even. I would buy an end-to-end integer timing before another large training run.
* **B (families):** highest upside, with the question changed to “what stays true across the moves that will actually matter?” Try a single board judgment with a cheap prior and sparse corrections. The trace and flat control argue against paying to score every generated move or discarding all contextual differences. Use the measured cost/strength frontier, without a universal 12k ceiling.
* **C (ensembling):** run the crossed experiment, with matched judge shapes, identical move differences, material and score conventions, a no-family control for each base, and an independent second seed of the **same** base. Exchange judge inputs separately from the capture/Q evaluator. Measure the interaction on paired points. A crossed advantage alone can reflect calibration, correlated errors or data; independent seeds help distinguish these. To isolate three-bit loss, compare nested integer precisions on the same examples, then retrain with matched budgets. The existing evidence cannot identify a single cause.
* **D (memory and tables):** time RAM1C first. Test file and RAM usage on a real build. Treat endgames, books and quiet priors as separate opportunities with separate first-use populations. No additive assumption.

**Deciding experiment.** Freeze the cheap victim, one-reply and shared-readout variants before playing. First use exposed 65k starts at equal counts and at two handicaps bracketing measured cost; reject attractive 16k-only rankings. Repeat the winner at 164k with RAM and memory held fixed. A claim of strength needs fresh, paired 40/2 guest games against released 3.6. If the common-reply advantage vanishes as soon as checking replies are included, prioritize the two-turn evaluator and the fast base. If neither beats a simple timed RAM player, ship neither.

## Reproduction

Working tree based on `4f792d212e14bdd734703b420164682a8594305a`, with pre-existing local research. Windows, Python 3.13.3, NumPy, python-chess, PyTorch for checkpoint inspection, GCC/G++ 15.1. Run from the repository root:

```powershell
python -B research/independent/ledger.py --replay
python -B research/independent/passgame.py --verify
python -B research/independent/probe.py
python -B research/independent/replies.py
python -B research/independent/packing.py
python -B research/independent/integrity.py
python -B research/independent/traffic.py
```

`ledger.py --all` prints earlier results. `--replay` checks the 36 most recent prior archives. `passgame.py --verify` checked all 768 new games and compared 1,638 opponent turns from the first two pairs per arm against Simple's independent `--trace` output (moves, scores, depths, counts). `probe.py` and `replies.py` accept `--reuse` after the first run. Sampling is deterministic, no random seeds in the new probes. The new matches use three workers and a fixed stop of 64 pairs per arm. The original start draw seed was 20261229.

The saved games can be recounted without training. To regenerate, in a separate copy with the new `.jsonl.gz` outputs absent, run `passgame.py --play`, then `--controls` and `--scale`. This uses the local generated host C and object files from [referee](../referee/README.md#reproduce), [bigdata](../bigdata/FAMILY_AND_DIRECTIONS.md#9-file--reproducibility-index) and [continuations](../continuations/reproduce.md). The probes also need `full0..2.bin`, `nodes0..5.bin`, `board_threats.dll`, envelope training positions, model files and SF19 weights. A clean Git checkout alone lacks these inputs. No disk, released code, prior training file or prior match was changed.

SHA-256 prefixes of key local inputs: referee starts `825ab36088d1131f`; `full0..2` `37ff9003845472b0`, `bd60c6e5b98d59c8`, `6dcb5d982d7ece27`; generated `family.c` `f3d20e6823f52d30`; delta16 `6bfff6f47213ff01`, sparse `9274ef16665377a6`; SF19 `1a298aa575a08543`; J10 `fc3b4647d8b186f8`; Joint H36 T3 `a8e0ab876b2c9ad0`; F7 `716817b54f8211da`. I also checked the release and minimal disk digests.
