# Heracles 1.x — Improvement Plan (Post-1.0 Review)

**Audience:** an implementation agent picking up Heracles after the 1.0 release.
**Status:** review only — nothing in this plan has been implemented yet.
**Baseline:** commit `79ddc76` ("Implement Heracles 1.0 chess engine for 1987 Mac Plus (2165 FIDE)").

Heracles 1.0 is rated ~2165 FIDE (24 games at 40/2, 95% CI 2070–2269) against MAME dedicated
chess computers. A review of the engine found that the largest remaining gains come from
**fixing broken or missing pieces** rather than new research. This document lists those
findings, with evidence, in recommended implementation order.

Read `docs/HERACLES_DESIGN_PLAN.md` (original design) and `heracles/README.md` (1.0 summary)
first for background.

---

## 0. Ground Rules for the Implementing Agent

1. **Freeze a 1.0 baseline disk before changing anything:**
   `cp heracles/build/heracles_boot_800k.dsk heracles/build/v1.0_baseline_800k.dsk`
   (earlier baselines `v0.1`..`v0.6` already exist in `heracles/build/`).
2. **Correctness gate after every engine change:** `make -C heracles/engine perft` must report
   11/11 PASS, and `python3 heracles/match/bench_68k.py` must PASS its 68000 perft checks.
3. **Strength gate:** every search/eval change must be confirmed with the real-68000 SPRT runner
   (`heracles/match/sprt.py --base <old>.dsk --test <new>.dsk`). Max Plus runs at ~1,150x real
   time per core, so short-TC SPRTs are cheap. Bug fixes (Section 1) may land without SPRT if
   they are clearly correct, but still run a sanity SPRT afterwards.
4. **One change per SPRT.** Keep commits small and individually revertable.
5. **Re-measure NPS and profile** (`bench_68k.py`, `profile_68k.py`) after any change touching
   hot paths. The profiler needs `podman` (Retro68 image) for symbols.
6. Build the Mac binary with `./heracles/mac/build_mac.sh` (Retro68 via podman).

---

## 1. Baseline Measurements (taken during the review)

### 1.1 Real 68000 speed (`python3 heracles/match/bench_68k.py`)

| Test | Result |
|---|---|
| Perft (startpos d3/d4, Kiwipete d3) | all PASS, **~1,520 NPS** |
| Timed search, 3.0 s per position, 6 positions | **592 NPS average** (range 428–815), avg depth 5.17 |

Design target was 15,000–35,000 NPS; Chessmaster 2000 is quoted at ~1,500 NPS. Heracles wins
on search quality, not speed.

### 1.2 68000 hotspot profile (`python3 heracles/match/profile_68k.py`, 15 s emulated)

| % | Function | % | Function |
|---:|---|---:|---|
| 14.9 | `make_move_fast` | 5.1 | `unmake_move` |
| 14.9 | `movegen_tactical` | 4.9 | `find_lva` |
| 12.1 | `alphabeta` | 3.7 | `see_ge` |
| 9.1 | `qsearch` | 2.7 | `eval_position` |
| 8.6 | `is_square_attacked` | 2.2 | `tt_probe` |
| 7.9 | `movegen_tactical_q` | 1.5 | `in_check` |
| 5.8 | `eval_pawns_miss` | 1.4 | `movegen_quiet` |

Summary: movegen ~25%, make/unmake ~20%, attack/SEE ~19%, search bookkeeping ~21%,
**evaluation only ~9%**.

### 1.3 Search shape (host build, 60 openings from `match/openings_6ply.fen`)

| Node budget | Avg completed depth | Growth per iteration | Budget spent in discarded final iteration |
|---:|---:|---:|---:|
| 30,000 | 9.27 | 2.26x | **23%** |
| 120,000 | 11.78 | 2.22x | **25%** |

### 1.4 Other facts

- Bootable 800 KB floppy (`heracles_boot_800k.dsk`) has **21,504 bytes free**. Contents:
  System 537,898 B, Finder 109,177 B, Heracles 135,568 B.
- Heap usage is modest: TT 2 MB, pawn hash 128 KB, search context ~100 KB. At ~150k nodes per
  40/2 move, the 2 MB TT is far larger than needed, so RAM is available for new tables.

---

## 2. Priority 1 — Bugs and Cheap Fixes

### 2.1 Opening book misses every position after a double pawn push (CONFIRMED BUG)

**Evidence:**
- `make_move_fast` (`engine/board.c:786`) always sets `ep_sq` and XORs `ZOB_EP` after a double
  pawn push.
- `tuner/build_book.py` generates FENs with python-chess `board.fen()`, which (default
  `en_passant="legal"`) only writes the EP square when a legal EP capture exists. Those FENs are
  hashed by `heracles_uci bookhash` → keys **without** EP.
- Result: the in-game hash after 1.e4 is `EC6C726C`, the book key is `C301AE14`. The book never
  answers 1.e4, 1.d4, 1.e4 c5, 1.e4 e5, 1.d4 d5 2.c4, etc. From the start position the book
  plays exactly **one** move (1.d4) and then misses.

**Fix (recommended):** adopt the Stockfish convention — only set `ep_sq` (and hash it) when an
enemy pawn stands adjacent to the double-pushed pawn and could capture. Apply the same rule
in `board_set_fen` so FEN input and played moves hash identically regardless of how the FEN
writes the EP field. This also improves TT transposition hits. Then **regenerate the book keys**
(see 2.2). Verify with: start position → play 1.e4 → `book_probe` hits.

Note `is_pseudo_legal`, `movegen_*` and perft all read `ep_sq`; perft must still pass 11/11
after the change (positions where EP is legal are unaffected).

### 2.2 Opening book needs a rebuild, not just re-keying

Even with the EP mismatch simulated away, the book is shallow: self-play from the start position
gives `1.d4 Nf6 2.e3` (3 plies); 1.d4 lines exit after 2 plies; the 6-ply test suite averages
1.6 further book plies. Causes in `tuner/build_book.py`:

- One move per position, chosen by **Patricia at depth 9**; that move often leads to a position
  not in the book (the book is not a connected tree). Depth-9 picks are also weak (e.g. 2.e3).
- Positions only up to ply 14, top-5,000 by ECO-line frequency.
- Single move per position → fully deterministic play (exploitable by humans on a real Mac).

**Recommended rebuild:**
1. Build a connected tree: from the root, for Heracles' side store the chosen move(s); for the
   opponent side expand all reasonably common replies (from a large master/Lichess game DB, not
   only named ECO lines). Continue to ~16–20 plies on main lines.
2. Verify/choose moves with Patricia at much higher depth (≥ 20) or multi-PV, rejecting moves
   that lose > ~30 cp versus best.
3. Store several moves per position with weights; add Tournament (best only) vs Varied
   (weighted random) modes as in the design plan §2.4.
4. Shrink entries if useful (e.g. 32-bit key + 16-bit move = 6 bytes; key collisions are
   guarded by `is_pseudo_legal` + legality check in `book_probe`).
5. Make room on disk: trim the 538 KB System file (remove fonts, sounds, keyboard layouts, DAs)
   and/or ship the book in a `'BOOK'` resource or on a second data floppy. 30–60k positions
   is a realistic target.
6. Add a regression test: from the start position and after 1.e4 / 1.d4 / 1.c4 / 1.Nf3, assert
   the book continues for ≥ N plies.

### 2.3 Quiescence search ignores check

`qsearch` (`engine/search.c:168`) always stands pat. When a capture gives check, the resulting
qsearch node evaluates statically instead of searching evasions, so mates and lost pieces
inside capture sequences are missed. **Fix:** at the top of `qsearch`, if the side to move is in
check, skip stand-pat and search all legal evasions (`movegen_all`), returning a mate score if
none are legal. Optionally (SPRT) add quiet checking moves at the first qsearch ply.

### 2.4 Endgame evaluation errors

- **KNN vs K evaluates as +5.6 pawns** (`8/8/4k3/8/8/8/2N1NK2/8 w`: +564). The engine will steer
  into this dead draw. `is_insufficient_material` (`search.c:118`) and the eval have no
  KNNK rule.
- **KBN vs K (+591) has no mating technique** (no corner-driving term); the search will likely
  fail to mate within 50 moves.
- Add a small endgame-recognizer layer (only invoked when total material is low, so it costs
  nothing in the middlegame): KNNK → draw, KBNK → drive to bishop-colored corner, generic
  mop-up (lone king to edge, kings close) for KQK/KRK, plus scaling rules in Section 4.

### 2.5 The shipped Mac app has no real clock, and wastes ~25% of its think time

`engine_think_and_play` (`mac/main_mac.c:376`) sets `soft_ticks == hard_ticks == g_think_secs*60`.
Because `search_go` discards incomplete iterations, the final ~25% of every think is thrown
away, and there is no tournament/game clock at all. The 2165 rating was measured with the
Python harness's allocator (`match/rr_heracles.py:_alloc_ticks`), which the shipped app does
not have. **Fix:** move clock management into the engine (Section 3) and add clock-based levels
to the Mac UI (40/2, 40/1, game in N minutes, plus the existing fixed-seconds modes).

### 2.6 Minor: qsearch exact entries can overwrite deeper TT data

`qsearch` stores `TT_EXACT` at depth 0 (`search.c:257`); `tt_store` only protects deeper
entries against shallower **non-exact** stores (`tt.c`). A depth-0 exact store can therefore
replace a deep exact entry for the same position. Protect by depth regardless of flag (keep the
deeper entry unless it is from an older age).

---

## 3. Priority 2 — Time Management and Pondering (est. +40–80 Elo, rough)

All in `search_go` (`engine/search.c:619`) plus the callers.

1. **Don't start doomed iterations.** With ~2.2x growth per iteration, stop if elapsed time is
   past ~45–50% of the soft target, rather than only when elapsed ≥ soft.
2. **Use partial iterations.** If the current iteration has fully searched a new root best move
   whose score beats the previous iteration's, return it instead of discarding the iteration
   (`if (g_ctx.stopped && d > 1) break;` currently drops everything).
3. **Fail-low extension.** If the root fails low during an iteration (aspiration fail-low or a
   score drop), extend toward the hard limit instead of playing the old move.
4. **In-engine clock allocator.** Port `_alloc_ticks` logic into the engine (moves-to-go,
   remaining time, increment) so the Mac UI and the harness share one implementation; have the
   harness pass remaining time instead of precomputed soft/hard ticks.
5. **Check time more often:** `check_time` polls every 256 nodes (~0.4 s at 600 NPS). Every 64
   nodes is still negligible cost (the Ticks low-memory read is nearly free); keep the
   `EventAvail`-style UI poll less frequent if it is expensive.
6. **Pondering** (design plan §2.3, not implemented). Think on the opponent's time using the
   predicted reply (`res.ponder_move` already exists). On a real Mac Plus versus a human this is
   ~+50% effective thinking time. For the rating harness, run Heracles' emulator during the
   opponent's turn (emulated time proportional to the opponent's think time) and deliver the
   opponent move as ponder-hit/miss. Many of the MAME anchors (Mephisto etc.) ponder, so 1.0
   was likely handicapped here.

---

## 4. Priority 3 — Evaluation (largest remaining gap, est. +100–200 Elo, rough)

### 4.1 Current state

`eval_position` (`engine/eval.c:280`) = material + PSQT (SWAR) + pawn structure (doubled,
isolated, phalanx, supported, passed) + best-passer king distance/blocked + bishop pair +
tempo + crude "no pawns → halve score below 400" + KPK bitbase.

In `engine/eval_weights.h` these are **zero and not referenced anywhere in `eval.c`**:
`W_ROOK_OPEN`, `W_ROOK_SEMIOPEN`, `W_ROOK_7TH`, `W_QUEEN_OPEN`, `W_KNIGHT_OUTPOST`,
`W_BISHOP_OUTPOST`, `W_KING_SHIELD_1`, `W_KING_SHIELD_2`, `W_KING_OPEN_FILE`, and the whole
`W_KING_TROPISM` table. There is **no mobility, no king safety, no threat term**.
`eval_position_lazy` is a stub that is never called.

Because eval is only ~9% of node time, even doubling its cost loses < 10% NPS.

### 4.2 Terms to add (each SPRT-gated, in roughly this order)

1. **King safety:** pawn shield / storm (cacheable in the pawn hash keyed with king file
   bucket), open/semi-open files near the king, attacker-weight count on the king zone feeding
   a tuned non-linear lookup table (design plan §2.2.4).
2. **Rook/queen files:** open / semi-open file (file masks already in `PawnEntry.fmask`), rook
   on 7th.
3. **Mobility:** per-piece safe-square counts via tuned lookup tables. This is the most
   expensive term on a 68000 (ray walking); consider computing it only when the cheap eval is
   within a margin of [alpha, beta] (revive `eval_position_lazy`), or an eval cache keyed by
   the full hash (RAM is available).
4. **Threats:** pawn attacks on pieces, hanging pieces, minor attacked by rook/queen.
5. **Outposts** for knights/bishops (pawn-hash-friendly).
6. **Passed pawns:** free path to promotion, unstoppable passer (rule of the square) in pawn
   endings, king distance for all passers rather than only the most advanced.
7. **Endgame scaling:** opposite-colored bishops, rook-pawn + wrong bishop, KR vs KB/KN, KQ vs KR,
   replacing the blanket "no pawns → halve" rule.

### 4.3 Retune with more and better data

- `tuner/texel_tune.c` / `tuner/distill_patricia.py` use < 1.5M positions labelled by Patricia
  at **depth 1**. Move to **5–10M** positions, label at a higher depth (or blend eval with game
  result), and tune all new terms jointly.
- Visible overfitting in current weights: `W_PAWN_SUPPORTED[6] = S(275,-62)`, `W_PAWN_DOUBLED`
  has a positive mg component (`+10`), and `W_PAWN_PASSED` is negative mg on ranks 3–4. Expect
  these to normalize with more data; consider L2 regularization toward sensible priors.
- The tuner must model the eval exactly as the engine computes it (including any scaling
  rules added in 4.2.7).

---

## 5. Priority 4 — Search Heuristics (each SPRT-gated)

All in `engine/search.c`. RAM is not a constraint (see 1.4).

1. **Continuation history** (1-ply and 2-ply follow-up, indexed `[piece][to][piece][to]`,
   `int16_t`; `[6 types][64]x[6][64]` ≈ 295 KB per table) used for quiet ordering, LMR and
   pruning. Typically one of the largest search gains.
2. **Capture history** (`[piece][to][captured type]`) to refine MVV-LVA ordering.
3. **Quiet-move SEE pruning** at low depth (skip quiets with `see_ge(m, -k*depth)` false).
4. **Improving-aware LMP/futility** (currently `3 + d*d` regardless of `improving`).
5. **Null-move reduction:** test `R = 3 + depth/3 + min((eval-beta)/200, 3)` against the current
   `R = 2..4` (`search.c:371`).
6. **Singular extensions** at depth ≥ ~8 (engine reaches 11–13 at 40/2); requires TT depth/flag
   checks already present.
7. **Root move ordering** by previous-iteration subtree node counts.
8. Clear `killers[ply+1]` on node entry; consider storing static eval in TT if eval becomes
   expensive after Section 4.

---

## 6. Priority 5 — Raw 68000 Speed (est. 2–3x possible, ~+70–110 Elo, rough)

Work continuously alongside the above; re-profile after each step.

1. **Unity build or LTO.** Compile all engine `.c` files as one translation unit (or `-flto`)
   so `make_move_fast`, `in_check`/`is_square_attacked`, `eval_position`, `tt_probe` inline
   into `alphabeta`/`qsearch`. The m68k ABI passes all arguments on the stack, so call
   overhead is significant.
2. **Kill byte zero-extension.** GCC 16 output for `is_square_attacked` is full of
   `andil #255` / `moveq #0; moveb` sequences from `uint8_t` locals and indexes. Use `int16_t`
   / `uint16_t` for hot locals and parameters, and word-indexed addressing.
3. **Move encoding:** pack moves as two 0x88 square bytes, storing the 4 flag bits in the
   always-zero bits 3 and 7 of each square. This removes the `SQ88_TBL` lookups and 6-bit
   shifts (68000 shifts cost 6+2n cycles) from every make/unmake/movegen.
4. **Hand-written 68000 assembly** for the top hotspots (design plan Phase 4, not yet started):
   `movegen_tactical`, `make_move_fast`/`unmake_move`, `is_square_attacked`, `find_lva`.
5. Try `-O2` vs `-O3` and selected `-fno-*` flags; measure with `bench_68k.py`, not on the host.

---

## 7. Measurement and Validation

- 24 anchor games give ±51 Elo standard error. After a batch of improvements, extend the anchor
  gauntlet (`rr_heracles.py adaptive ... --games 60+`) before claiming a new rating.
- Use the SPRT runner for every individual change. Suggested bounds: [0, 5] Elo for search/eval
  changes, and a non-regression test ([-5, 0]) for speed-only or refactoring changes.
- Keep the review's quick checks as regression tests in the repo, e.g. as `heracles_uci`
  subcommands:
  - book continuation after 1.e4 / 1.d4 / 1.c4 / 1.Nf3 (Section 2.1/2.2),
  - eval color symmetry on mirrored FENs (currently symmetric within ±1 cp of SWAR rounding),
  - KNNK = draw, KBNK mates within N moves from a set of starting positions,
  - "budget spent in discarded final iteration" under a node budget (Section 3).

---

## 8. Recommended Order of Work

1. Freeze `v1.0_baseline_800k.dsk`.
2. EP hashing fix + book rebuild (2.1, 2.2).
3. Qsearch check handling, KNNK/KBNK/mop-up, TT replacement fix (2.3, 2.4, 2.6).
4. Time management in-engine + Mac clock UI (2.5, 3.1–3.5), then pondering (3.6).
5. Evaluation terms + retune with larger data (Section 4).
6. Search heuristics (Section 5).
7. Speed work throughout (Section 6), starting with the unity build and type cleanup.
8. Re-run the anchor gauntlet and update `heracles/README.md`.

Elo estimates in this document are rough judgments from typical engine-development results,
not measurements. The SPRT runner is the authority.
