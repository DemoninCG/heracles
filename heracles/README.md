# Heracles 2.0 — Modern Chess Engine for the 1987 Macintosh Plus

**Heracles 2.0** is a from-scratch C + MC68000 assembly chess engine built with [Retro68](https://github.com/autc04/Retro68) engineered to push chess-playing strength as far as possible on a stock **1987 Macintosh Plus** (7.8336 MHz Motorola MC68000, 4 MB RAM, 512×342 1-bit monochrome display, booting from a single 800 KB floppy disk).

---

## Verified Strength (True FIDE / Human Scale)

Measured directly inside the `chessmaster` dedicated chess computer tournament harness ([rr_heracles.py](match/rr_heracles.py)) against calibrated 1985–1995 dedicated chess computers in MAME at authentic **40 moves / 2 hours (40/2)** tournament time control (Heracles running real MC68000 code on Max Plus `--clock-scale 0.95`, verified against cycle-accurate MAME `macplus`):

- **Heracles 2.0 Headline Rating (36 scored 40/2 games, flat prior):** **`2294 FIDE`** (`mean 2296 ± 48`, 95% CI **`2204 to 2393`**; `± 53` total sd including shared-scale uncertainty) — **FIDE Master strength on a 1987 7.83 MHz 68000 Mac Plus!**
- **Calibration fit:** `sum(z^2) = 9.3` across 7 opponents (~7 expected) — textbook fit to the FIDE anchor scale, `0` unclear games, `100%` board agreement, `174.6 s` mean move time.
- **Historical comparison on the exact same 1987 Mac Plus & FIDE scale:**
  - **Chessmaster 2000 (1986, Mac Plus L6 40/2):** `1784 FIDE`
  - **Heracles 1.0 (Mac Plus 40/2, 24 games):** `2165 FIDE` (`+381 FIDE` over CM2000)
  - **Heracles 2.0 (Mac Plus 40/2, 36 games):** **`2294 FIDE`** (**`+129 FIDE`** over Heracles 1.0, **`+510 FIDE`** over CM2000!)

### Per-Opponent Results — Heracles 2.0 (36 Scored 40/2 Games: `+22 =4 -10`, 66.7%)

| Opponent (MAME Dedicated Computer) | Hardware | Anchor FIDE | Games | W–D–L | Observed | Expected | z |
|---|---|---:|---:|:---:|---:|---:|---:|
| Mephisto Montreux (1995) | 14 MHz ARM2 RISC | 2350 | 7 | 5–0–2 | 5.0 | 2.7 | +2.19 |
| Mephisto Portorose (1989 WCCC) | 36 MHz 68030 | 2302 | 5 | 1–1–3 | 1.5 | 2.4 | -0.94 |
| Saitek RISC 2500 (1992) | 14 MHz ARM2 RISC | 2242 | 8 | 4–1–3 | 4.5 | 5.0 | -0.42 |
| Novag Diablo 68000 (1990) | 16 MHz 68000 | 2109 | 8 | 5–1–2 | 5.5 | 6.8 | -1.58 |
| Mephisto Dallas (1986 WCCC) | 12 MHz 68020 | 2082 | 3 | 2–1–0 | 2.5 | 2.6 | -0.26 |
| Fidelity Designer Mach III | 16 MHz 68000 | 2071 | 3 | 3–0–0 | 3.0 | 2.6 | +0.80 |
| Mephisto Amsterdam (1985 WCCC) | 12 MHz 68000 | 2015 | 2 | 2–0–0 | 2.0 | 1.8 | +0.52 |

### Head-to-Head Progression (Heracles 1.0 → 2.0 on Real 68000, Book OFF)

| Step | Milestone | Real-68000 SPRT Result |
|---|---|---|
| 1 | Bug fixes (EP hashing, TT depth guard, pawnless endgame recognizer) | `+3.5 Elo` sanity (`+36 =29 -35`), fixed 100% of book EP misses |
| 2 | 68000 core acceleration (0x88 `HMove`, sentinel board, 16B `PcSqEntry`, 4 m68k asm kernels, unity build) | `+20.3 Elo` vs v1.0 (`+13.4%` real-game NPS) |
| 3 | O(1) `move_gives_check()` QSearch check evasions + modern predictive time management | `+43.7 ± 41.4 Elo` vs Step 2 |
| 4 | Search heuristics (clear `killers[ply+1]`, improving LMP, dynamic NMP, 9 KB Capture History, quiet SEE pruning) | `+36.6 ± 41.0 Elo` vs Step 3 |
| 5 | 1.40M Patricia-5.1 d4 retune, precomputed 3-file Pawn-Hash King Safety, m68k asm `eval_nonpawns_m68k`, multiply-free Lazy Eval, OCB/Rule-of-Square scaling | `+30.2 ± 35.4 Elo` @ `360+6s` vs Step 4 (`+65.9 Elo` @ 40/2 depth) |
| 6 | 5,100-entry (35.7 KB, 7B split-array) Patricia-5.1 depth-13 connected GM book (`Best`/`Varied`/`Off`, native 0x88 `HMove`) | 9–13 continuous book plies across all major openings |
| 7 | In-engine `search_alloc_time()` + Mac UI presets (`1/3/5/15/30s`, `G/15m`, `40/2hr`, `Cycle Book Mode`) | Fixed 28% fixed-time underspend |
| **Total** | **Heracles 2.0 vs Heracles 1.0 (book OFF, 200 games @ `360+6s`)** | **`+92.5 ± 44.2 Elo` (`+105 =42 -53`, LLR `+3.65`)** |

### Cycle-Accurate MAME `macplus` Hardware Verification

Booting `build/heracles_boot_800k.dc42` in unmodified MAME `macplus` (`-ramsize 4M -noautosave`, real 128 KB Apple ROM, real Sony IWM GCR 800 KB floppy):
- Cold boot (4 MB RAM test + System 6.0.8 + auto-launch Heracles 2.0): **~50 seconds**
- Transposition Table allocated via `NewPtr()`: **2,097,152 bytes (2,048 KB / 262,144 entries)**
- `perft(3)` on 68000: **`8902`** (exact, **`1,711 NPS`**); `perft(4)`: **`197281`** (`1,706 NPS`); `Kiwipete d3`: **`97862`** (`1,692 NPS`)
- Real-68000 bit-exactness: `0/50` mismatches between host x86-64 C and MC68000 assembly kernels

---

## Architecture Highlights (68000-First Design)

- **Board, MoveGen & MC68000 Assembly (`engine/board.c`, `engine/movegen.c`, `mac/m68k_hot.S`):**
  - `0x80` sentinel-padded 0x88 board eliminating offboard bitmask tests in slider/knight/king/pawn loops.
  - Native 0x88 16-bit `HMove` packing `from88` + `to88` directly with 4 flag bits in `{3, 7, 11, 15}` (bit 15 = capture).
  - Power-of-2 16-byte `PcSqEntry` table updating 48-bit Zobrist + 32-bit SWAR `(mg, eg)` in one shift-indexed lookup.
  - Unity build (`engine/engine_unity.c`) + **5 hand-written MC68000 assembly hot kernels** (`is_square_attacked`, `movegen_tactical`, `find_lva`, `movegen_tactical_q`, `eval_nonpawns_m68k`).
- **Modern Search (`engine/search.c`, `engine/tt.c`):**
  - Iterative Deepening, Aspiration Windows, PVS, Staged MoveGen (`TT -> Good Tact w/ Capture History + lazy SEE -> Killers/Countermove -> Quiets -> Bad Tact`), Dynamic division-free NMP, RFP, Razoring, History-modulated LMR, Improving-aware LMP, Futility, History & Quiet SEE pruning, O(1) `move_gives_check()` QSearch check evasions, predictive/fail-low/stability time management, in-engine `search_alloc_time()`, and **2,048 KB** 2-way bucket TT.
- **NNUE-Distilled Tapered Evaluation (`engine/eval.c`, `engine/eval_weights.h`, `engine/kpk_data.h`):**
  - Retuned via 12-thread Adam Texel tuning (`tuner/texel_tune.c`) on **1,403,357 positions distilled from Patricia 5.1 NNUE at depth 4** (`val MSE = 0.009806`).
  - **SWAR 32-bit `(mg, eg)`** incremental material + PSQT, **128 KB Pawn Structure Hash Table** (4,096 × 32-byte entries precomputing 3-file MG King Shield / Open File / Enemy Pawn Storm in `kshield[2][8]`), Bishop Pair, best passed-pawn king proximity, **MC68000 asm non-pawn eval** (Rook open/semi-open/7th, Knight/Bishop outposts, pawn threats, `DIST88_4` king tropism) guarded by **multiply-free Lazy Eval**, **exact 24 KB KPK Win/Draw Bitbase**, pawnless endgame recognizer (`KNNK=0`, `KBNK` corner mop-up, `KQK`/`KRK`), and Opposite-Colored Bishop / Rule-of-the-Square endgame scaling.
- **Connected GM Opening Book (`engine/book.c`, `engine/book_data.h`):**
  - **5,100-entry (35.7 KB)** Patricia-5.1 depth-13-verified connected opening tree in a 7-byte split-array format (`BOOK_HASH`, `BOOK_MOVE`, `BOOK_META` = 36-bit hash + 4-bit weight + native 0x88 `HMove`), supporting `Best` (tournament), `Varied` (weighted PRNG seeded from `LMGetTicks()`), and `Off` modes.
- **Classic Mac OS App (`mac/main_mac.c`, `mac/heracles.r`):**
  - 512×342 1-bit monochrome board, live Depth/Score/Nodes/NPS/Clock telemetry, `New Game`, `Move Now`, `Flip Brd`, `Time +/-` (`1/3/5/15/30s/mv`, `Game/15m`, `40/2hr` cyclic tournament clock), `Cycle Book Mode` (`Cmd-B`), `Cmd-.` abort, `Cmd-Q` exit to Finder, `+48 KB` stack, and `LMGetTicks()` zero-trap timing.

---

## Transferring to Your Real 1987 Mac Plus (via Mac LC III)

Build outputs in `heracles/build/`:
- **`heracles_boot_800k.dc42`** (819,284 bytes) — **Self-booting 800 KB minimal System 6.0.8 + Heracles 2.0** in Apple Disk Copy 4.2 format (recommended for writing on the LC III)
- **`heracles_boot_800k.dsk`** (819,200 bytes) — Raw 800 KB HFS image (identical contents; ~10.3 KB free for Finder Desktop)
- **`Heracles.bin`** (145 KB) — Standalone MacBinary II application

### Steps (Linux -> 1.44 MB Floppy -> Mac LC III -> 800 KB Floppy -> Mac Plus)
1. Copy `heracles/build/heracles_boot_800k.dc42` onto a standard **1.44 MB DOS/FAT floppy** (ensure Disk Copy 4.2 is available on the LC III).
2. Insert the 1.44 MB floppy into the **Mac LC III** (with PC Exchange / Apple File Exchange) and copy `heracles_boot_800k.dc42` to the LC III's hard drive.
3. Launch **Disk Copy 4.2** on the LC III, select **Load Image File...** -> `heracles_boot_800k.dc42` (Disk Copy verifies the built-in checksum), then click **Make a Copy** and insert your blank **800 KB DD floppy**.
4. Eject and insert the 800 KB floppy into your **4 MB Macintosh Plus** and power on:
   - System 6.0.8 boots automatically and auto-launches **Heracles 2.0** (`TT:2048K Bk:5100(Best)`).
   - Click pieces to move, click **Move Now** (`Cmd-M`) to have Heracles play immediately, press **`Cmd-B`** to cycle Book Mode (`Best` / `Var` / `Off`), click **Time +/-** (or use the `Engine` menu) to choose `1/3/5/15/30 sec/mv`, `Game / 15 min`, or `40 / 2 hr (Tourn.)`, press **`Cmd-.`** to interrupt a search, or **`Cmd-Q`** to quit cleanly back to Finder.

---

## Building & Testing

```bash
# 1. Host x86-64 UCI build + 11-position Perft suite
make -C heracles/engine perft

# 2. Cross-compile 68000 Mac Plus binary & self-booting 800 KB floppy (via Retro68 podman)
./heracles/mac/build_mac.sh
python3 heracles/mac/make_dc42.py heracles/build/heracles_boot_800k.dsk heracles/build/heracles_boot_800k.dc42

# 3. 68000 benchmark & Perft on Max Plus
python3 heracles/match/bench_68k.py heracles/build/heracles_boot_800k.dsk

# 4. 6-core real-68000 SPRT self-play (comparing two 800 KB floppy builds)
/home/corban/chessmaster/.venv/bin/python3 heracles/match/sprt.py \
    --base heracles/build/v1.0_800k.dsk --test heracles/build/heracles_boot_800k.dsk --tc 360+6 --max-games 200

# 5. Extend or re-fit the dedicated chess computer FIDE rating run (resumable!)
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    adaptive --variant heracles-mac-40in2 --out heracles/match/rr_runs_v2 --games 60 --workers 5
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    fit --variant heracles-mac-40in2 --out heracles/match/rr_runs_v2
```
