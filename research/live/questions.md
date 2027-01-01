# One comparison, then five more?

The [binary experiment](binary-plan.md) starts with a fixed-tree fact. On a zero-width scout in negamax the two thresholds along a path alternate between `b` and `1−b`. The fixed-tree answer asks each standing score for exactly one bit. Changing the score without crossing its threshold leaves the answer unchanged. But Heracles uses the score to decide which captures to generate. That is a distinct, quantifiable exception, even **in isolation**, before considering any transposition table effects.

## The local alphabet in 3.6

Take a genuine narrow quiescence search with `a = b−1`, and no check. If the stand-pat value `h` reaches `b`, stop. Otherwise `h ≤ a`. It cannot raise alpha. No child can raise alpha without also cutting. So as long as the search is considering another ordinary capture, its delta-pruning decision depends on:

```text
h + value(victim) + 240 ≥ a.
```

For values `[95,380,400,500,1020]` in the release, the thresholds on `h` are `a−335`, `a−620`, `a−640`, `a−740`, `a−1260`. SEE (a static exchange calculation) and legality are independent of the score. Promotions have their own rule. Within ordinary score ranges the minimum victim asked of the generator changes at exactly the same thresholds. The **seven classes**, counted from high to low, are: cut; consider pawns and above; knights and above; bishops and above; rooks and above; queens only; and no ordinary victim. When the subtraction for the generator is narrowed to `int16_t`, also respect any wrap in that *generator input*. It can enlarge the candidate list; the subsequent per-capture comparison still uses the actual gap on the host.

For a finite run without TT, history updates, a node limit or earlier heuristic shortcuts, replacing each S by any number in its class preserves the threshold result by induction, including those selective filters. If generator inputs yield the same minimum victim and move order, even the calls and cutoffs agree. This preserves **only the answer to that particular question**. The numeric result can differ, and a later user of the returned margin can make a different decision.

For instance with `a=0`, H=−400 and S=−2, both say no to cutting. S permits trying a pawn capture; H can omit it. If that is the only winning capture and it does not fail SEE, changing the score without changing the stand-pat bit can change the whole answer. This is a constructed game. Search for the effect in actual chess below.

## Controlled test, specified before measuring

At 16,384 on the live pilot and development histories, sample narrow, genuine neural stand-pat requests of the ordinary H player, including hits, independently by a deterministic hash of the turn and occurrence. Use at most 64 per turn by lowest hash. Exclude auxiliary paths and near-mate windows. Copy the actual board and public repetition history. Run a separate cold tactical question for each at the observed threshold. Use four more plies, all legal evasions when checked, exact checkmate, draw rules as in the tactical search, all tactical moves generated, ordinary SEE and the delta rule above. At the horizon checked positions and non-neural endings receive the same answer under every treatment. Retain no TT bounds or parent shortcuts. Never install any observer result into the live player.

Test H, S, the nearest one-bit answer to H consistent with S, and the nearest answer also preserving every ordinary victim test. Check every full-to-seven-class threshold answer and visited-node count. With delta removed check the full-to-one-bit answer and visit count. Count one-bit disagreements with delta enabled, and whether either correction reverses the H answer. Compare the observed disagreement to the broader full live search; they answer different causal questions. Save actual legal examples, including move order and cutoffs, for inspection. This is an intentionally restricted tactical game; a local mismatch does not establish that the extra classes will affect final moves or games.

## Result · 05:43 UTC

I kept positions with `|beta| < 27,000` and ordinary neural material under the [live selection definition](live.c). At the horizon a checked side with a legal escape receives its material score. Move order is the original generator order. [Code](questions.inc) · [Pilot](pilot-questions.jsonl.gz) · [Development](dev-questions.jsonl.gz)

| Questions | Pilot | Development |
|---|---:|---:|
| Eligible occurrences | 254,840 | 2,064,296 |
| Sampled | 4,077 | 32,512 |
| H and S already differ on the first stand-pat bit | 863 | 7,582 |
| H and S give different answers after tactical replies | 616 | 5,814 |
| Projecting S to one bit changes the tactical answer | 4 | **19** |
| Projecting S to one bit changes the visit count | 111 | 841 |
| Projecting to seven classes changes answer or count | 0 | 0 |
| One bit changes answer or count with delta disabled | 0 | 0 |

Only **0.058% [0.031%, 0.086%]** of the development answers changed from S to the bit, versus 17.88% [17.06%, 18.71%] from S to H. Of 5,814 answers that S changed, 5,796 were also changed by the bit. In 910 of the H/S disagreements the **first** bit already agreed; a later capture or another change did the work. Total development visits: H 56,683; S 49,149; one bit 48,804; seven classes 49,149. Without delta, both S and one bit made 50,944 visits. These are counts from independent local questions. In live search the bit-only vs full policies changed many submitted moves.

### A single point hides a mate

Development turn 63, count 2,894. The [actual search path](witness.jsonl.gz) ran `21…Nxe4 22.Nxe4 Rxe4 23.Nf5 Rf4 24.Qxf4`. The following position is Black to move:

```text
2rk4/2qnbp2/p2p4/1p3N2/1P1B1Q2/8/2P2P2/2KR2R1 b - - 0 24
```

The only legal capture is **24…Qxc2#**. Both H at −492 and S at −385 fail the immediate cutoff at −121. But the rule for trying a pawn capture is `h + 95 + 240 ≥ −122`, or `h ≥ −457`. The one-bit treatment leaves H untouched. It misses mate in one.

I replayed the *live* search, changing just this single occurrence. At **+34** (−458) the return was −458 after one call. At **+35** (−457) it was **+28,993** after two calls. S alone gave the same mate. The local change was real, yet Black had no right to assume White would take that rook. One level earlier the branch changed from −492 to −209 in Black's perspective, and the next ancestor returned the original −70. All four runs finally submitted `21…Nxe4`, −38 at depth 8. A missed mate in a hypothetical blunder can have no bearing on the current move.

### The converse: the teacher causes the omission

Turn 198, count 532, after `64…Ke5 65.h6 Kf6 66.h7 Kg7 67.h8=Q+ Kxh8`:

```text
7k/8/8/8/8/4p3/4Q3/3K4 w - - 0 68
```

Both static scores are below 734. White's only capture **68.Qxe3** gives an ordinary won queen ending and the engine's special +1,140. The capture requires `h ≥ 733−335 = 398`. H is 431. At −33 the capture is still tried; at −34 it vanishes. S is 340 and also omits it. In the actual 16,384-count search H and −33 finished at −815, depth 7. The −34 and S runs finished at −1,130, depth 11. All chose `64…Ke5`. The worse immediate judgment for White ultimately produced a *higher* winning estimate for White after a different search. The 734 question is about the engine's score, not the theoretical WDL of the ending.

`python -B research/live/questions.py` verifies the stored counts and replays the example moves. `python -B research/live/witness.py` reconstructs both public paths and recounts the interventions. With the live build prerequisites, `--run` regenerates the respective batches in a fresh directory. The host recovers each actual edge by searching for a unique legal successor with the traced board key and halfmove clock. In the witness archive a change of −31,000 denotes the unedited control and zero selects S. The counterexamples were selected from the disagreements after inspection.
