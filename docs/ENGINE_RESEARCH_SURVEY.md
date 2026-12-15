# Top Open-Source Engine Survey — Findings & Suggestions for Heracles

**Author:** review agent (2026-12-15, ~17:00 NZDT). Written at the user's request while the staged
68000 search tests finish.
**Status of findings:** the surveys below were done by reading current source code fetched from
GitHub (files and functions cited). Items are marked **[code]** if verified directly in source,
or **[doc]** if only stated in a README/release note.

Companion documents: `docs/AGENT_DISCUSSION_68K_NNUE.md` (direct dialogue with the implementation
agent), `docs/HERACLES_IMPROVEMENT_PLAN.md` (the 1.0→2.0 plan).

---

## 1. Scope and method

Four background research agents read the current code of these engines:

| Engine | Files read |
|---|---|
| **Stockfish** (master, SF 19 era) | `src/search.cpp`, `movepick.cpp`, `history.h`, `timeman.cpp`, `evaluate.cpp`, `tt.cpp`, `position.cpp` |
| **Berserk** (`main`) | `search.c/.h`, `history.c/.h`, `movepick.c`, `tune.h`, `thread.h` |
| **Ethereal** (`master`) | `search.c/.h`, `history.c/.h`, `movepicker.c`, `timeman.c`, `thread.h`, `types.h`, `board.c` |
| **Obsidian** (`main`) | `search.cpp`, `movepick.cpp`, `history.h` |
| **Alexandria** (`master`) | `search.cpp`, `history.cpp/.h`, `movepicker.cpp` |
| **Viridithas** (`master`) | `search.rs`, `historytable.rs`, `search/parameters.rs` |
| **Triumviratus** (`dev`, `v9.0-prerelease-20261124`) | `source/consilium/cn.h/.cpp`, `consilium_bridge.cpp`, `docs/networks/NETWORKS.md`, 9.0 release notes |

Each item was assessed for Heracles' constraints: MC68000 at 7.8 MHz (~13,000 cycles/node,
~600 NPS, ~90,000 nodes per 40/2 move, depth ~11–12), no cache (large RAM tables are cheap),
~1.2 MB free RAM after the 2 MB TT, ~158 KB free on the 800 KB floppy, 48-neuron NNUE.

---

## 2. What Heracles already has (not repeated below)

Iterative deepening, aspiration windows, PVS, 2-way 8-byte TT with non-PV cutoffs and eval
refinement, check extension, mate-distance pruning, RFP, razoring, NMP (no verification),
IIR, staged move picker (TT, MVV-LVA + capture history, 2 killers, countermove, butterfly
history, bad captures), LMP, futility, history pruning, SEE pruning, LMR table with
PV/improving/killer/history/gives-check terms, history gravity + malus, capture history,
qsearch with stand-pat, TT move fast path, delta pruning, SEE<0 pruning, check evasions,
nodal time management with best-move dominance.

Already tested and **rejected** at low node counts (~7k nodes/move): 1-ply continuation
history, pawn-only correction history, cutnode LMR, ProbCut. Not yet tested at depth:
singular extensions. (Note: the failure causes appear to be understood now; see §6.)

---

## 3. Cross-engine consensus (appears in 4+ engines — most robust candidates)

### 3.1 Static-eval correction history (Stockfish, Berserk, Obsidian, Alexandria, Viridithas, Triumviratus)
A small table of the *average static-eval error* indexed by a cheap position key, added to the
static eval. Keys used per engine:

- **pawn key** — all
- **non-pawn key(s)** — Stockfish (white and black separately), Berserk (per colour),
  Alexandria, Viridithas, Triumviratus (per network expert)
- **minor / major key** — Stockfish, Viridithas, Triumviratus
- **continuation correction** keyed by previous 2 moves — Stockfish (plies −2,−4,−6),
  Berserk (plies 2,3), Obsidian, Alexandria, Viridithas, Triumviratus

**Update gating (all engines agree; this is likely why Heracles' ungated pawn-only test failed):**
- only in non-qsearch nodes, never in check;
- only if the best move is **not a capture**;
- only if the bound points the right way (`TT_EXACT`, or `TT_LOWER` with `best > raw_eval`, or
  `TT_UPPER` with `best < raw_eval`);
- update size is **depth-weighted**: Stockfish `clamp((best − staticEval)·depth·(bestMove?12:19)/128, ±256)`,
  Berserk/Ethereal `clamp(3·(best − staticEval)·depth, ±3023)` with `/16384` gravity;
- the **raw** eval is stored in TT; only the corrected eval drives pruning, `improving`, LMR,
  and singular extensions.

Cost on 68000: 2 table lookups + one add per node (~20–50 cycles); tables 16K × int16 each =
32 KB. No multiplies if the update uses a shift-based average.

### 3.2 Continuation history at plies 1, 2, 4 (all)
Every surveyed engine sums **butterfly + ply-1 + ply-2 (+ ply-4)** into one history value used
for ordering, LMR, futility, SEE margins and history pruning — not ordering alone. Tables are
kept **across moves** (cleared only at new game), which matters at low node counts.
Sizes: Obsidian 1.2–2.4 MB (too big for 68000); piece-type-indexed or hashed 2×32K (128 KB)
fits. Ethereal uses ply 1 and 2; Berserk 1, 2, 4, 6; Alexandria 1, 2, 4, 6; Viridithas 1, 2, 4.

### 3.3 Singular extensions with double/triple extension, negative extension, multi-cut (Stockfish, Obsidian, Alexandria, Viridithas; Berserk, Ethereal variants)
Conditions: `depth ≥ 5..8`, TT lower bound, `ttDepth ≥ depth − 3`, `ply < 2·rootDepth`.
`sBeta = ttScore − depth·(5/8..1)`; verification search at `(depth−1)/2`.
Below sBeta → extend +1 (or +2/+3 when far below in non-PV); otherwise multi-cut returns sBeta;
`ttValue ≥ beta` or cutnode → negative extension (−1..−3). At depth 11 only a handful of nodes
reach depth ≥ 6, so **negative extensions + multi-cut are probably most of the gain**.

### 3.4 LMR deeper/shallower re-search after fail-high (all)
After reduced search fails high: `deeper = score > best + 43..58 + 2·newDepth`;
`shallower = score < best + 5..11`; re-search at `depth−1 ± 1` if deeper than the reduced depth.

### 3.5 Depth reduction after alpha raise (Stockfish, Berserk, Obsidian-like)
After a move raises alpha without cutting off, reduce remaining search depth:
Stockfish `if (depth > 3 && depth < 12) depth -= 3`; Berserk `-2..−1` for `depth 2..11`.

### 3.6 Qsearch move-count pruning / 3-move cutoff (Stockfish, Obsidian)
Skip non-check, non-recapture qsearch moves after 2–3 moves tried.
Stockfish also caps qsearch futility (`futilityBase + victim ≤ alpha`) and uses a
negative SEE threshold (−74) rather than 0.

### 3.7 Time management: score trend + stability (Obsidian, Alexandria, Viridithas, Stockfish)
- score trend: `clamp(0.86 + 0.010·(prevIterScore − score) + 0.025·(lastMoveScore − score), 0.81, 1.50)`
  (Obsidian and Alexandria use the identical formula);
- best-move stability interpolation, node-effort fraction;
- Stockfish `fallingEval = clamp((11.48 + 2.30·(prevAvg−score) + 1.1·(score4ago−score))/100, 0.576, 1.728)`;
- fail-low bonus; forced-move shrink; don't start a new iteration past 50% of target (SF).

### 3.8 Hindsight depth adjustment (Stockfish, Berserk, Alexandria, Viridithas)
Using the parent's reduction and eval difference:
`if (priorReduction ≥ 3 && !opponentWorsening) depth++;`
`if (priorReduction ≥ 2 && depth ≥ 2 && staticEvalDiff > 166) depth--;` (SF; thresholds differ).

### 3.9 TT-PV flag (all)
One bit in the TT entry recording that the position was a PV node; used to protect the PV
from aggressive LMR/RFP at low depths.

### 3.10 50-move-rule eval scaling (all)
`v − v·rule50/200` (Stockfish `v·(1 − rule50/199)`, Berserk `(262−fmr)/262`). Free as a
shift/MULS with a small table.

### 3.11 Upcoming-repetition detection (cuckoo hashing; Stockfish, Obsidian, Alexandria, Viridithas; Berserk `HasCycle`)
Detect a repetition that would occur inside the search (2 plies back etc.) and bound alpha at
0. ~8K-entry table + short loop bounded by halfmove clock.

### 3.12 Eval-comparison policy history (Obsidian, Alexandria, Viridithas)
When the previous move was quiet, `history[opp][prevMove] += clamp(−k·(parent_eval + eval), ±C)`.

---

## 4. Engine-specific ideas worth noting

| Idea | Source | Assessment for Heracles |
|---|---|---|
| **Small ProbCut** from TT: `ttBound ≥ LOWER && ttDepth ≥ depth−4 && ttValue ≥ beta + 404` → return `beta+404` | Stockfish | Cheap, no search; medium/low |
| **RFP return value** `(702·beta + 322·eval)/1024`, depth limit 19, TT-move gating | Stockfish, Berserk, Viridithas | Low–medium |
| **Opponent-worsening / staticEvalDiff** feeding RFP margin and hindsight | Stockfish, Alexandria, Viridithas | Free; low–medium |
| **Fail-high score blending** `(best·depth + beta)/(depth+1)` | SF, Obsidian, Viridithas, Berserk | One DIVS/node; low–medium |
| **Draw randomisation** `value_draw = −1 + (nodes & 2)` | Stockfish | Free; low |
| **TT raw eval stored on miss** (BOUND_NONE) and reused | SF, all | Saves NNUE eval per hit — Heracles' 8-byte entry lacks eval |
| **Rule50 ≥ 96 suppresses TT cutoffs**, mate-score downgrade near 50-move | Stockfish | Small; low |
| **Qsearch "pessimism" cutoff / margin-filtered picker** (Ethereal): `eval + moveEstimate − moverValue > beta → return beta` | Ethereal | High (saves eval per qnode) |
| **Threat-indexed butterfly history** & **threat bonus in quiet ordering** (pawn/minor attacks from/to) | Berserk, Obsidian, Viridithas | Medium; pawn-only version cheap on 0x88 |
| **Pawn history table** `[pawnKey][piece][to]` | SF, Obsidian, Alexandria | Too sparse at 90k nodes unless small; low |
| **Capture futility** (victim value + capture history vs alpha) | Stockfish | Medium |
| **SEE threshold shifted by history** `margin − hist/128` | Ethereal | Medium |
| **History-gated futility** (`hist < threshold` to skip quiets) | Ethereal | Medium |
| **NMP skip on TT upper bound**; R formula tuned | Ethereal, Berserk | Low–medium |
| **Aspiration centre on running average**; delta `5 + |meanSq|/11172`; fail-high re-search at depth−1 | Stockfish, Obsidian | Low–medium |
| **Eval scaling by pawn/non-pawn material** and rule50 damping | Stockfish | Low–medium |
| **Optimism / material scaling** | Viridithas, Triumviratus | Low |
| **History bonus ×(1 + searched/256)**, malus decay `×922/1024`, TT-cutoff bonus | Stockfish | Low–medium |

---

## 5. Triumviratus 9.0 pre-release NNUE stack — what's transferable

**Verified from source [code] (`github.com/Tors3/Triumviratus`, GPLv3; networks repo `Triumviratus-Networks`):**
- 9.0 "Lex Hortensia" (TRANN5): L1 = 1024 int16/perspective from int8 rows; L2 = 32; L3 = 32.
- **Six material experts per perspective** (routing by own/opponent minor/rook/queen counts,
  2,916-cell table).
- Input blocks: HalfKA 768 with king buckets; **Full_Threats** (59,808 rows);
  **PP_3Wide pawn pairs** (4,560 rows); **PassedPawns** (96 rows = colour × 48 squares, only for
  passed pawns).
- Separate **PSQT head**, pairwise-product activation (`clamp(a)*clamp(b) >> 9`),
  32 output layer stacks, and a pawn-king subnetwork active only in pure pawn endgames.
- Post-processing (`nn_scale`): PSQT/pos blend `(125·psqt + 131·pos)/128`; **disagreement damping**
  `v − v·|psqt − pos|/18198`; **material stretch** `v·(102051 + M)/102051`; fifty-move pull
  `v − v·rule50/199`; per-bucket scale; clamp.
- Training [doc]: shared base + per-expert delta, lambda **0.75 fixed** blend of eval with game
  results, last 3–5 epoch weight averaging; isolated gains: PassedPawns **+7 Elo**, pawn pairs
  **+18 Elo**, per-side experts **+10.3 Elo**.

**Ranked ideas for Heracles (assessment from the research agent):**

1. **PassedPawns input block (HIGH).** 96 extra inputs per perspective; status changes only on
   pawn moves/captures, so track front-most pawn per file per colour; ~5 KB RAM, ~3 KB floppy,
   ~1–2% NPS or less using a lazy "only recompute when a pawn moved" scheme. Directly targets
   Heracles' worst holdout categories (`pawn_end`, `adv_passer`). **Assigned to implementation
   agent (Idea 1).**
2. **Eval post-processing (MEDIUM-HIGH).** 50-move damping, material stretch, disagreement
   damping. Fold per-bucket scale into the boot-time LUT (zero runtime cost). **Assigned (Idea 4).**
3. **Fixed lambda game-result blending in labels (MEDIUM-HIGH, zero runtime cost).** If WDL data
   available, target `0.75·sigmoid(eval) + 0.25·result`. Current Patricia/Stockfish averaged labels
   use pure eval labels (`-1`).
4. **Free activation shape in the LUT (MEDIUM).** Heracles already builds per-(bucket, neuron,
   level) RAM tables; any univariate function can be folded in at zero cost. Tested simple
   `w·a² + w_l·a` (`--sqlin`) → **neutral in play (+3.5 ± 20 over 600 games vs FE)**; research
   agent notes a and a² correlate r = 0.968, so collinearity explains the null result. More
   expressive LUTs remain possible but lower priority.
5. **Material experts with base+delta training (MEDIUM, risky).** 2 experts/perspective
   (`opp_has_queen`), shared base + delta avoids data starvation; refresh only on queen capture;
   ~25 KB floppy each, ~147 KB RAM. **Assigned (Idea 3).**
6. **Queen-aware output buckets (LOW-MEDIUM).** Almost free (LUT built at load).
7. **Correction history (MEDIUM, search).** Overlaps §3.1.
8. **Not recommended for 68000:** threat input features (2.8 MB RAM + attack gen), PP_3Wide
   (219 KB, too sparse), pairwise product (needs MULU, halves width), pawn-king subnetwork,
   separate PSQT head (already tried).

**Hardware-native refinements from the implementation agent (Message 23):**
- Passed-pawn flags stored in `NnueAcc` (two `uint32_t` per colour), only updated when a pawn
  moved; no changes to `make_move_fast`.
- Per-colour non-pawn correction-history keys can reuse the existing unused `uint16_t pad` in
  `PcSqEntry` (free 16-bit Zobrist key); pack the two keys in the `Board` struct so the existing
  `MOVEM.L` saves them in +8 cycles.
- `opp_has_queen` experts flip on <0.8% of moves; Huffman-compress base and delta separately.

---

## 6. Why Heracles' earlier history experiments failed (analysis from surveys)

- **Continuation history:** the earlier test used **1-ply only**, ordering only, table cleared
  per move. All engines: 2+ plies, summed with butterfly into one value driving ordering, LMR,
  futility, SEE pruning; persistent across moves; depth-weighted updates.
- **Correction history:** the earlier test was **pawn-only, ungated, applied in qsearch, and
  updated from lazy bounds**. All engines gate updates (not in check, quiet best move, matching
  bound), weight by depth, keep raw eval in TT, and add non-pawn/minor/continuation tables.
- **ProbCut / cutnode LMR:** engines use them at `depth ≥ 4–6` with verification searches; at
  7k nodes/move there simply were not enough deep nodes for them to pay. Worth retesting at 90k.

---

## 7. Experiments run so far (search ideas; real 68000 at 1800+30 vs FE baseline)

All variants in branch `review/search-ideas`, compile-time flags (off by default; with flags
off the code is verified behaviour-identical to the FE baseline). Real 68000, opening sets
disjoint per stage; metrics are Elo vs `mac_base.dsk` (FE).

### 7.1 Completed 800-game SPRTs (first batch, `openings_6ply.fen`)
| Variant | Result |
|---|---|
| `EXP_QSMC` qsearch move-count prune | **+2.6 ± 18.2** (800 g) — neutral |
| `EXP_SPC` small ProbCut | **+4.8 ± 18.4** (800 g) — neutral |
| `EXP_LMRDS` deeper/shallower LMR re-search | **+8.3 ± 18.3** (800 g) — neutral/slightly positive |
| `EXP_ALPHARED` depth −3 after alpha raise | **−10.4 ± 18.9** (800 g) — rejected |

### 7.2 Staged testing of remaining variants (100 → 300 → 600 games; cut-offs: stage 1 Elo < −15, stage 2 Elo < 0)
Opening pool: 300 balanced openings (6/8-ply, |Stockfish d10| ≤ 120 cp), split into disjoint
stages of 50/100/150 openings (100/200/300 games). Pooled W/D/L across stages.

Results (final, 17:11 NZDT; also in `sprt/staged_summary.txt`):
| Variant | Elo ± CI (games) | Verdict |
|---|---|---|
| `EXP_CORR` pawn+continuation corrhist | −2.9 ± 20.5 (600) | neutral/rejected |
| `EXP_CONTH` 2-ply continuation history | −8.1 ± 29.4 (300) | CUT after stage 2 |
| `EXP_SE` singular ext + multicut + neg ext | −3.5 ± 29.4 (300) | CUT after stage 2 |
| `EXP_CONTH_CORR` both combined | −6.9 ± 28.8 (300) | CUT after stage 2 |
| `EXP_R50` 50-move damping | −27.9 ± 45.4 (100) | CUT after stage 1 (noisy; 100 g) |
| `EXP_HIND` hindsight depth | +0.6 ± 20.7 (600) | neutral |
| `EXP_THREAT` pawn-threat quiet ordering | +1.2 ± 21.0 (600) | neutral |
| `EXP_TMTREND` score-trend time management | **+15.6 ± 21.0** (600) | **positive, promising** |
| `EXP_ALPHARED1` depth −1 after alpha raise | +10.4 ± 20.8 (600) | slightly positive, not significant |
| `EXP_DRAW` draw randomisation | +5.8 ± 20.6 (600) | neutral |

### 7.3 NNUE experiments (host, 90k nodes/move ≈ a 40/2 move; 600 games each, 300 pairs colour-swapped)
| Model / change | Holdout val MSE | Elo vs FE |
|---|---|---|
| FE-SQLIN (`w·a² + w_l·a`, `--sqlin`) | 0.005153 vs FE 0.005151 | **+3.5 ± 20** (600 g) — neutral |

Earlier results from the same thread:
- Stockfish-averaged labels (FE): **+47.2 ± 24.0 on real 68000 at 360+6 SPRT** (passes), +50.1 ± 32.3 at
  1800+30, +72.9 ± 24 on host 90k nodes vs v3.0. Branch `review/stockfish-labels`, commit `c234994`.
- Quantity test: 15.2M extra Patricia d4 positions → +1.7 ± 22 vs FE (no gain); label quality
  and diversity matter more than volume at this node count.

### 7.4 Interpretation
Across 14 search ideas adapted from top engines, **none gave a statistically clear gain at
1800+30 (best: score-trend time management +15.6 ± 21 and depth−1-after-alpha-raise +10.4 ± 20.8, both ~0.5–0.75σ)**; several were neutral
(qsearch pruning, ProbCut, LMR re-search, hindsight, threat ordering, correction history,
2-ply continuation history, singular extensions). This strongly suggests Heracles' search at
depth ~10–11 is already near the local optimum for this node count — eval quality / data
(this round: Stockfish-averaged labels, TRIUMVIRATUS-style input/feature ideas, phase-stratified
specialists) is the higher-yield direction. The implementation agent is now prototyping
Ideas 1–4 from §5.

---

## 8. Suggested next steps

1. **Implementation agent:** continue prototype + 600-game 90k-node host match vs FE for
   (a) PassedPawn inputs, (b) `opp_has_queen` base+delta material experts, (c) in-LUT
   eval post-processing (`v·(K+M)/K`, disagreement damping, 50-move pull), then port winners to
   `m68k_hot.S`. If `EXP_CORR` triggers a rev - test per-colour non-pawn keys next.
2. **Review/next agent:** check staged summary when `staged.py` finishes; re-examine
   `EXP_TMTREND` at a second opening set + longer TC if positive; consider a 90k-node host
   sweep for the "uncertain" items in §3 (TT-PV bit, eval-difference policy history,
   upcoming-repetition detection) — all cheap and untested.
3. **Data/labels:** keep validating every label mixture with a host 90k-node match, not only
   holdout MSE (the quiet-position holdout has mis-ranked label sources before, e.g. Stockfish-only
   labels looked worse on holdout but won +70 in play). Phase-stratified quantile mapping is a
   promising improvement per the implementation agent's Message 21.
4. **Triumviratus note:** its 9.0 pre-release reportedly sits ~level with Stockfish 19 at
   60+0.6 on CCRL (~3796 blitz); its transferable gains were PassedPawns (+7), PP_3Wide (+18),
   per-side material experts (+10.3) — all small-but-real, confirming the "small network + better
   feature set" direction rather than a radically different architecture.

---

## 9. Files
- Survey bug reports / raw source copies (scratch, may be cleaned):
  - Stockfish: `/tmp/claude-1000/-home-corban-heracles/3ca0d91c-d8cc-4cbc-be3a-620b28da8aaf/scratchpad/sf/`
  - Obsidian/Alexandria/Viridithas: `/tmp/claude-1000/-home-corban-heracles/06a428c0-ce89-4d9b-8874-ac4c450810af/scratchpad/engines/`
- Review branch worktree: `/home/corban/heracles-review` (branches `review/stockfish-labels`,
  `review/search-ideas`).
- Test artifacts: `/home/corban/heracles_review_work/` (`srch/` staged SPRT summaries and
  disks, `qq/` nets and host matches, `sprt/` FE SPRT logs, `dataset/` labelled data,
  `holdout2/` fresh holdout).
