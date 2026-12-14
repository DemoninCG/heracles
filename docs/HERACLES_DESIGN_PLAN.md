# Heracles — Design Plan (Strongest Chess Engine for the 1987 Macintosh Plus)

## 1. Vision & Target Hardware

**Goal:** Build **Heracles**, the strongest chess program ever created for an unmodified **1987 Macintosh Plus (4 MB RAM, MC68000 @ 7.8336 MHz, 800 KB floppy, 512×342 1-bit display)**, cross-compiled in C with **Retro68**, offline-trained on modern hardware, and iteratively validated at **~16,700× real time** using **Max Plus**.

* **Hardware budget & hidden strengths:**
  * **CPU:** MC68000 @ 7.8336 MHz (~7.4 MHz effective after video-DMA contention; calibrated via Max Plus `--fast --clock-scale 0.95`).
    * 16-bit ALU & 16-bit bus (`int16_t` is king; 64-bit bitboards are catastrophically slow).
    * `MULS.W`/`MULU.W` (~40–70 cyc) and `DIVS.W`/`DIVU.W` (~140–160 cyc) are avoided completely in hot search/eval paths.
    * **No CPU cache — flat ~4-cycle RAM latency across all 4 MB!** Unlike modern CPUs, large lookup tables and multi-megabyte hash tables pay *zero* cache-miss penalty on a real 68000.
  * **RAM (4 MB, ~3.2–3.5 MB available under System 6):**
    * **2.0 MB Transposition Table** (`262,144` × 8-byte entries — huge compared to 1987 engines designed for 128–512 KB Macs; holds ~10–30+ seconds of search with minimal overwrites).
    * **64 KB Pawn Hash Table** (`4,096` × 16-byte entries — ~95%+ hit rate, making rich pawn structure & king-shield evaluation nearly free).
    * **32 KB Eval Hash Table** (optional, tested via SPRT) + **24 KB exact KPK endgame bitbase** + **96–128 KB compressed GM opening book**.
  * **Storage (800 KB floppy via Mac LC III transfer):**
    * Target total app + resources + opening book size: **~180–300 KB**, easily fitting on a single 800 KB floppy (even bootable with a minimal System 6.0.8 System Folder if desired).
* **Strength & speed targets on real Mac Plus hardware:**
  * **Search speed:** **~15,000–35,000 NPS** (10×–20× faster than Chessmaster 2000's ~1,500 NPS).
  * **Playing strength:** **~2,150–2,350+ Elo** (Candidate Master to FIDE Master strength on a 1987 Mac Plus — **+600–800 Elo** above era software like Chessmaster 2000).

---

## 2. MC68000-Native Engine Architecture

### 2.1 Board Representation: `0x88` Mailbox + Piece Lists
Bitboards require 64-bit emulation on MC68000. Instead, Heracles uses a classic **`0x88` 128-byte board** paired with compact **per-color piece lists** (max 16 pieces/side, king pinned at index 0):
* **O(1) off-board test:** `(sq & 0x88) == 0` (single `andi`/`tst` on 68000).
* **O(1) attack/check detection:** Precomputed 256-byte `DELTA_TABLE[sq_diff + 128]` gives exact attack flags (pawn/knight/bishop/rook/queen/king) and ray step direction in **one byte load** — zero loops for non-aligned sliders!
* **Direct piece-list iteration:** Move generation and evaluation iterate only over live pieces (average ~12–20 instead of 64 squares), keeping the active piece pointer in an `An` register.
* **Compact `uint16_t` move encoding:** `from (6) | to (6) | flags (4)` (quiet, capture, ep, castle, 4 promotions). Fits in a single 68000 word (`MOVE.W`), keeping move lists, TT entries, killer tables, and undo stacks half the size and twice as fast.
* **Incremental state updated in `make_move()` / `unmake_move()`:**
  * 32-bit Zobrist hash (or 48-bit: 32-bit index+lock + 16-bit verify) — **two 16-bit/32-bit XORs**, zero 64-bit ops!
  * 32-bit Pawn Zobrist key (updated only on pawn moves/captures/promotions).
  * **SWAR Tapered PSQT accumulator (`int32_t`):** Packs `eg` (high 16 bits) and `mg` (low 16 bits) into one `int32_t`, so a single 6-cycle 68000 `ADD.L` / `SUB.L` updates *both* middlegame and endgame piece-square scores simultaneously!
  * Incremental game phase counter (`0..24`, N/B=1, R=2, Q=4).

### 2.2 Evaluation: Offline Texel-Tuned Tapered HCE (Zero Floating Point, Zero `MUL`)
All weights are trained offline on our modern workstation (Adam / L-BFGS on millions of quiet labeled positions) and quantized to `int16_t` C arrays compiled into Heracles:
1. **Incremental MG/EG Material + PSQT** (SWAR `int32_t`, updated in `make_move`).
2. **Pawn Structure (cached in 64 KB Pawn Hash Table):**
   * Doubled, isolated, backward, and connected/phalanx pawns.
   * Passed pawns by rank (MG/EG) + free-path / king-proximity terms (evaluated outside pawn hash using live king squares).
   * King pawn shield & enemy pawn storm (cached per king/pawn configuration).
3. **Piece Mobility & Activity (table-driven):**
   * Bishop pair, knight outposts, rook on open/semi-open file & 7th rank, bad bishop / trapped rook.
   * Safe mobility counts mapped directly through Texel-tuned lookup arrays `mob_mg[pt][cnt]` / `mob_eg[pt][cnt]`.
4. **King Safety (non-linear LUT, zero multiplies):**
   * Count attacks on the 8-square king ring weighted by attacker type (`N=2, B=2, R=3, Q=5`), indexing directly into a pre-trained quadratic `king_danger[weight]` lookup table.
5. **Threats & Tempo:**
   * Pawn attacks on minor/major pieces, hanging piece bonus, side-to-move tempo.
6. **Phase Blending without Division:**
   * Phase `p` in `0..24` (or `0..32` using a power-of-2 phase scale `N/B=1, R=2, Q=5` → `max = 32`!) so blending `((mg * p) + (eg * (32 - p))) >> 5` uses a **bit shift (`ASR.L #5`) instead of a 150-cycle `DIVS`**, and small 5-bit multiplies can even use a compact LUT or fast shift-add!
7. **Endgame Knowledge & Exact 24 KB KPK Bitbase:**
   * Precomputed offline exact win/draw table for all King+Pawn vs King positions (24 KB).
   * Mop-up evaluation (pushing lone king to corner/edge, KBNK corner bonus), opposite-colored bishop drawish scaling, insufficient material draws.
8. **Lazy Eval Cutoff:**
   * Skip mobility/king-safety when `|psqt_score| > beta + lazy_margin` (typically saves 30–40% of eval time on tactical nodes; SPRT-verified).

*(Optional Future Bake-Off: Once the SPRT pipeline is live, we can also experimentally benchmark an ultra-tiny quantized 16–32 neuron Piece-Square residual network vs. pure HCE on Max Plus to test the exact 68000 NPS-vs-accuracy frontier.)*

### 2.3 Search: Modern Stockfish-Lineage Alpha-Beta
Tailored specifically for 68000 cycle economics (every single feature gated by real 68000 SPRT on Max Plus!):
* **Iterative Deepening + Aspiration Windows** (`±25 cp`, widening on fail-high/low).
* **Principal Variation Search (PVS)** with **2.0 MB Transposition Table** (8-byte packed entries: `key16`, `move16`, `score16`, `depth8`, `flags_age8`; 2-way bucket replacement: depth-preferred + always-replace).
* **Move Ordering (staged generation — never sort all moves when hash/killer cuts off!):**
  1. TT Hash Move (checked before generating moves!)
  2. Good Captures (MVV-LVA + lightweight SEE for equal/losing captures)
  3. Killer Moves (2 slots/ply) + Countermove Heuristic (`counter[prev_piece][prev_to]`)
  4. Quiet Moves scored by History Heuristic (`history[side][from][to]` with gravity aging)
  5. Bad Captures (SEE < 0)
* **Selective Pruning & Extensions (each individually SPRT-tested on Max Plus):**
  * **Quiescence Search:** Captures + promotions (+ checks at ply 0), MVV-LVA, SEE pruning (`SEE < 0` skipped), Delta Pruning.
  * **Check Extensions** (1 ply when giving check / in check).
  * **Null-Move Pruning (NMP):** Adaptive `R = 2 + depth/4` (disabled in pawn-only endgames to avoid zugzwang).
  * **Reverse Futility Pruning (RFP / Static Null Move):** Prune quiet low-depth nodes well above `beta`.
  * **Futility Pruning & Late Move Pruning (LMP):** Skip hopeless late quiet moves at shallow depths.
  * **Late Move Reductions (LMR):** Precomputed 2D `LMR_TABLE[depth][move_idx]` (zero `log()` at runtime!).
  * **Internal Iterative Reductions (IIR):** Reduce depth by 1 when no TT move is found at high depth.
* **Time Management & Pondering:**
  * Uses Mac OS `Ticks` (`$016A`, 60.15 Hz — zero-cost direct low-mem read, checked every 1,024 nodes!).
  * Soft/hard time bounds (stop early on obvious single replies or stable best move; extend on fail-low at root).
  * Optional **Pondering** (think on human's time while waiting for UI input, polling `EventAvail` every ~2,048 nodes so the Mac Plus UI stays crisp and responsive!).

### 2.4 Opening Book (96–128 KB Compressed GM Book)
* Built offline from Lichess / Master games filtered by Stockfish (clean, sound repertoire covering major openings for both sides).
* Packed into a sorted array of 8-byte entries (`uint32_t key32; uint16_t move16; uint8_t weight; uint8_t flags`) stored in a Mac `'BOOK'` resource → **12,000–16,000 positions in 96–128 KB**, O(log N) binary search in microseconds.
* Configurable book modes: **Tournament** (strongest lines), **Varied** (weighted variety), or **Off**.

---

## 3. Dual-Target Codebase & Mac Plus GUI

```text
heracles/
├── engine/               # Portable C99 68000-optimized chess core (zero Mac/OS deps)
│   ├── types.h           # int16_t/uint16_t types, 0x88 macros, SWAR score macros
│   ├── board.c / .h      # Board state, piece lists, Zobrist, make/unmake, attack test
│   ├── movegen.c         # Staged pseudo-legal & capture/check generators
│   ├── eval.c            # Tapered HCE, pawn hash, king safety, KPK lookup
│   ├── eval_tables.h     # Auto-generated int16_t weights from offline Texel tuner
│   ├── kpk.c / kpk_data.h# 24 KB precomputed exact KPK endgame bitbase
│   ├── tt.c              # 2 MB 2-way bucket transposition table
│   ├── search.c          # PVS, QSearch, NMP, LMR, RFP, FP, LMP, SEE, time mgmt
│   ├── book.c / book_data.h
│   └── uci.c             # Host x86-64 UCI frontend (fast perft/unit tests/debugging)
├── mac/                  # Retro68 Classic Macintosh Plus application
│   ├── main_mac.c        # Mac Toolbox event loop, menus, dialogs, time controls, mailbox hook
│   ├── ui_board.c        # Crisp 512x342 1-bit monochrome board, piece bitmaps, drag/click/type
│   ├── heracles.r        # Rez resources (menus, dialogs, custom 1-bit chess icons/pieces, 'BOOK')
│   └── CMakeLists.txt    # Retro68 build -> Heracles.bin (MacBinary) + Heracles.dsk (800 KB HFS)
├── tuner/                # Host x86-64 multithreaded offline training & data tools
│   ├── texel_tune.c      # 12-thread Adam Texel tuner -> emits eval_tables.h
│   ├── gen_kpk.c         # Exact retrograde KPK bitbase generator -> emits kpk_data.h
│   └── build_book.py     # GM/Lichess PGN -> Stockfish-filtered 96-128 KB book
└── match/                # Automated ultra-fast testing on Max Plus
    ├── sprt.py           # 6-core Max Plus SPRT self-play runner (LLR, Elo, LOS)
    └── bench_68k.py      # Real 68000 NPS, perft, tactical WAC/STS suite on Max Plus
```

### 3.1 Classic Mac Plus GUI (Real 1987 Hardware Polish)
* Clean **System 6** native monochrome UI fitting the 512×342 screen:
  * **Left (288×288):** Crisp 36×36 px squares with high-contrast hand-crafted 1-bit Staunton piece bitmaps, rank/file coordinates, last-move highlight, click-to-move + keyboard algebraic input (`e2e4`), and smooth move highlight.
  * **Right (224×342):** Side-to-move & clocks, live thinking status (depth, score in pawns, NPS, principal variation!), scrollable algebraic move list, and quick status bar.
  * **Menus:** File (New Game, Save/Load Game, Quit), Game (Play White/Black, Force Move, Undo/Redo, Flip Board, Pondering On/Off, Book Mode), Level (Fixed Time, Tournament Clocks, Fixed Depth, Infinite Analysis).
  * **Clean floppy delivery:** Retro68 outputs both `Heracles.bin` (MacBinary II for easy copy onto a 1.44 MB floppy → Mac LC III → 800 KB floppy) and `Heracles.dsk` (directly bootable/mountable in Max Plus!).

### 3.2 Zero-Overhead Headless Mailbox for Max Plus SPRT (`~16,700×` Self-Play!)
To run **thousands of real 68000 games** rapidly without GUI click/OCR overhead:
* The Mac Plus app reserves a small 256-byte **RAM Mailbox struct** with magic header `"HRC1MAIL"` (located once at boot by Max Plus via `PEEK` scan, or at a fixed handle).
* When `match/sprt.py` runs a match on Max Plus (using `--fast --clock-scale 0.95`, MAME-calibrated):
  1. Boots `Heracles_A.dsk` and `Heracles_B.dsk` once (~0.1s) and snapshots each (`SAVE 0`).
  2. For each game: restores snapshot (`LOAD 0`, <0.5 ms), writes opening FEN + clock/increment (in 60.15 Hz ticks) + `CMD_GO` into the mailbox via `POKE`.
  3. Runs Max Plus until the engine sets `STATUS_DONE` and writes `bestmove`, `score`, `depth`, `nodes`, and `pv` into the mailbox.
* **Throughput math:** At `~16,700×` aggregate across 6 cores, a **10s + 0.1s** real-Mac-Plus-time game (~25s total emulated time) takes **~1.5 ms average wall time per game across 6 cores** (~200–600 games/minute depending on opening setup & IPC!) — making **rigorous SPRT (+5 Elo detection) on real 68000 binaries practically instantaneous!**

---

## 4. Phased Implementation Plan

| Phase | Milestone | Key Deliverables & Verification Gate |
|---|---|---|
| **Phase 0** | **Toolchain & Foundation** | Install/verify **Retro68** (`m68k-apple-macos-gcc`, `Rez`, `.dsk`/`.bin` build). Build a minimal "Hello Mac Plus" Retro68 app that boots and runs cleanly in **Max Plus** (and verify `.bin` MacBinary output for LC III transfer). |
| **Phase 1** | **Engine Core v0.1 (Correctness & Baseline 68k NPS)** | Implement `0x88` board, piece lists, staged movegen, Zobrist, basic PVS + QSearch + 2 MB TT + minimal PSQT. Verify **100% Perft** (host + 68000), build the **Max Plus mailbox & 6-core SPRT runner**, and measure baseline real 68000 NPS + beat Chessmaster 2000. |
| **Phase 2** | **Modern Search Stack (SPRT-Gated on Max Plus)** | Incrementally add & SPRT-verify on real 68000 timing: 2-way TT, MVV-LVA + SEE, killers/countermove/history, NMP, RFP, LMR, futility/LMP, check extensions, aspiration windows, IIR, time management. Target: **+400–600 Elo** over v0.1. |
| **Phase 3** | **Offline Texel-Tuned Tapered HCE & Endgames** | Build multithreaded host **Texel tuner** + 24 KB **KPK bitbase**. Iteratively add & tune SWAR PSQT, 64 KB Pawn Hash (passed/connected/isolated/shield), mobility, non-linear king safety LUT, threats, endgame scaling — verifying every term's **net 68000 Elo** (accuracy vs. 68000 NPS!) via Max Plus SPRT. |
| **Phase 4** | **68000 Micro-Optimization & Assembly Hotspots** | Profile Heracles on Max Plus (`JIT_PROF=1` + 68k cycle profiler!), tune GCC `-m68000 -O3` codegen, eliminate every accidental 32-bit multiply/divide/register spill, and hand-optimize the top 2–3 hotspots (`is_square_attacked`, `make_move`, `eval`) in tight 68k C / inline asm. |
| **Phase 5** | **Opening Book, Polish Classic Mac UI & Anchor Rating** | Build the 96–128 KB GM `'BOOK'` resource, craft the 512×342 1-bit monochrome Mac Toolbox GUI (playable on real 1987 Mac Plus!), verify pondering & floppy transfer bundle (`Heracles.bin` + `Heracles.dsk`), and measure Heracles's calibrated Elo against the **`chessmaster` anchor gauntlet**! |

---

## 5. Key Design Decisions to Align On Before Phase 0

1. **Retro68 installation:** Do we build Retro68 from source (or install a prebuilt Linux binary / Docker image) on this machine?
2. **System 6 compatibility target:** Should the 800 KB floppy output be an **application-only disk** (copy onto your System 6 boot floppy/HD via the LC III) or also include a **self-booting System 6.0.8 + Heracles** 800 KB image?
3. **Training data source for Texel tuning:** We can either use a public quiet labeled chess dataset (e.g., Zurichess / Lichess quiet positions) or generate our own millions of quiet positions scored by Stockfish/Demolito locally on this machine.
4. **GUI extras:** Any specific classic Mac features you'd love on your real 1987 Mac Plus (e.g., sound/beep on move, thinking-lines display, ASCII/algebraic notation, human-vs-human analysis mode, adjustable Elo/skill levels so friends can actually beat it too!)?
