# Heracles 1.0 — Modern Chess Engine for the 1987 Macintosh Plus

**Heracles 1.0** is a from-scratch C chess engine built with [Retro68](https://github.com/autc04/Retro68) specifically engineered to maximize chess-playing strength on a stock **1987 Macintosh Plus** (7.8336 MHz Motorola MC68000, 4 MB RAM, 512×342 1-bit monochrome display, booting from a single 800 KB floppy disk).

---

## Verified Strength (True FIDE / Human Scale)

Measured directly inside the `chessmaster` dedicated chess computer tournament harness ([rr_heracles.py](match/rr_heracles.py)) against 10 calibrated 1985–1995 dedicated chess computers in MAME at authentic **40 moves / 2 hours (40/2)** tournament time control (Heracles running real MC68000 code on Max Plus `--clock-scale 0.95`, verified within 0.7% of cycle-accurate MAME `macplus`):

- **Headline Rating (games alone, flat prior):** **`2165 FIDE`** (`mean 2167 ± 51`, 95% CI **`2070 to 2269`**; `± 56` total sd including shared-scale uncertainty)
- **Calibration fit:** `sum(z^2) = 9.7` across 10 opponents (~10 expected) — tight agreement with the FIDE scale
- **Comparison on the exact same 1987 Mac Plus & scale:**
  - **Chessmaster 2000 (1986, Mac Plus L6 40/2):** `1784 FIDE`
  - **Heracles 1.0 (Mac Plus 40/2):** **`2165 FIDE`** (**`+381 FIDE`** stronger on identical 1987 hardware!)

### Per-Opponent Results (24 Scored 40/2 Games)

| Opponent (MAME Dedicated Computer) | Hardware | Anchor FIDE | Games | Observed | Expected | z |
|---|---|---:|---:|---:|---:|---:|
| Mephisto Montreux (1995) | 14 MHz ARM2 | 2345 | 2 | 1.0 | 0.3 | +1.63 |
| Mephisto Portorose (1989 WCCC) | 36 MHz 68030 | 2301 | 1 | 0.5 | 0.2 | +0.94 |
| Saitek RISC 2500 (1992) | 14 MHz ARM2 | 2242 | 3 | 1.0 | 1.0 | +0.07 |
| Mephisto Almeria (1988 WCCC) | 12 MHz 68020 | 2127 | 2 | 1.0 | 1.2 | -0.42 |
| Novag Diablo 68000 (1990) | 16 MHz 68000 | 2109 | 6 | 4.0 | 3.8 | +0.21 |
| Mephisto Dallas (1986 WCCC) | 12 MHz 68020 | 2080 | 3 | 2.0 | 2.0 | -0.06 |
| Fidelity Designer Mach III | 16 MHz 68000 | 2071 | 3 | 1.0 | 2.1 | -1.66 |
| Novag Super Forte A | 5 MHz 6502 | 1986 | 2 | 2.0 | 1.7 | +0.76 |
| Novag Expert | 5 MHz 6502 | 1932 | 1 | 0.5 | 0.9 | -1.53 |
| Fidelity Par Excellence | 5 MHz 6502 | 1929 | 1 | 1.0 | 0.9 | +0.45 |

### Cycle-Accurate MAME `macplus` Hardware Verification

Booting `build/heracles_boot_800k.dc42` in unmodified MAME `macplus` (`-ramsize 4M`, real 128 KB Apple ROM, real Sony IWM GCR 800 KB floppy):
- Cold boot (4 MB RAM test + System 6.0.8 + auto-launch Heracles): **48.0 seconds**
- Transposition Table allocated via `NewPtr()`: **2,097,152 bytes (2,048 KB / 262,144 entries)**
- `perft(3)` on 68000: **`8902`** (exact, `334` ticks = **`1,603 NPS`**)
- Live 3-second search (book OFF): **`depth 6`**, `1,993` nodes, `189` ticks = **`634.3 NPS`** (matching Max Plus `--clock-scale 0.95` within 0.7%)
- Typical 40/2 tournament move (~150–180s): **~100,000–145,000 nodes, depth 11–13** in middlegame, **depth 14–18+** in endgame

---

## Architecture Highlights (68000-First Design)

- **Board & MoveGen (`engine/board.c`, `engine/movegen.c`):** 0x88 board, split dense non-pawn (`nplist[2][16]`) + pawn (`pwlist[2][8]`) lists, merged 16-byte `PCSQ_TBL[16][64]` updating 48-bit Zobrist + 32-bit SWAR `(mg, eg)` in a single lookup, pin-aware `make_move_fast()` skipping `is_square_attacked()` on ~82% of moves, target-first delta-filtered QSearch capture generator, zero-`memcpy` in-place `see_ge()`.
- **Modern Search (`engine/search.c`, `engine/tt.c`):** Iterative Deepening, Aspiration Windows, PVS, Staged MoveGen (`TT -> Good Tact w/ lazy SEE -> Killers/Countermove -> Quiets -> Bad Tact`), Null-Move Pruning w/ mate-threat protection, Reverse Futility Pruning, Razoring, History-modulated LMR, LMP, Futility & History Pruning, History Gravity + Malus, QSearch w/ TT move + Delta + SEE, root stability time management, and **2,048 KB** 2-way bucket Transposition Table.
- **O(1) NNUE-Distilled Tapered Evaluation (`engine/eval.c`, `engine/eval_weights.h`, `engine/kpk_data.h`):**
  - Trained via 12-thread Adam Texel tuning (`tuner/texel_tune.c`) on **494,456 positions distilled from Patricia 5.1 NNUE** (`tuner/distill_patricia.py`).
  - **SWAR 32-bit `(mg, eg)`** incremental material + PSQT, **128 KB Pawn Structure Hash Table** (8,192 entries, O(N) `min_rank`/`max_rank` miss handler for passed/isolated/doubled/connected pawns), incremental Bishop Pair, passed-pawn king proximity, **exact 24 KB KPK Win/Draw Bitbase** (`111,282` wins / `54,394` draws), and hardware `MULS.W` + `ASR.L #5` division-free tapering.
- **Opening Book (`engine/book.c`, `engine/book_data.h`):** **5,000-entry (40 KB)** Patricia-5.1 depth-9-verified GM opening book sorted by 48-bit Zobrist hash (`< 0.05 ms` binary search on 68000).
- **Classic Mac OS App (`mac/main_mac.c`):** 512×342 1-bit monochrome board with custom 16×16 piece sprites, click-to-move, live Depth/Score/Nodes/NPS telemetry, `New Game`, `Move Now`, `Flip Brd`, `Time +/-` (`1 / 3 / 5 / 15 / 30 / 60 / 180 sec/mv`), `Cmd-.` abort, `Cmd-Q` exit to Finder, `+48 KB` stack via `SetApplLimit`, and `LMGetTicks()` zero-trap timing.

---

## Transferring to Your Real 1987 Mac Plus (via Mac LC III)

Build outputs in `heracles/build/`:
- **`heracles_boot_800k.dc42`** (819,284 bytes) — **Self-booting 800 KB minimal System 6.0.8 + Heracles 1.0** in Apple Disk Copy 4.2 format (recommended for writing on the LC III)
- **`heracles_boot_800k.dsk`** (819,200 bytes) — Raw 800 KB HFS image (identical contents)
- **`Heracles.bin`** (133 KB) — Standalone MacBinary II application (if you want to copy Heracles onto an existing Mac disk)

### Steps (Linux -> 1.44 MB Floppy -> Mac LC III -> 800 KB Floppy -> Mac Plus)
1. Copy `heracles/build/heracles_boot_800k.dc42` onto a standard **1.44 MB DOS/FAT floppy** (ensure Disk Copy 4.2 is available on the LC III).
2. Insert the 1.44 MB floppy into the **Mac LC III** (with PC Exchange / Apple File Exchange) and copy `heracles_boot_800k.dc42` to the LC III's hard drive.
3. Launch **Disk Copy 4.2** on the LC III, select **Load Image File...** -> `heracles_boot_800k.dc42` (Disk Copy will verify the built-in checksum), then click **Make a Copy** and insert your blank **800 KB DD floppy**.
4. Eject and insert the 800 KB floppy into your **4 MB Macintosh Plus** and power on:
   - System 6.0.8 boots automatically and auto-launches **Heracles Chess** (`TT: 2048KB | Bk:5000`).
   - Click pieces to move, click **Move Now** (`Cmd-M`) to have Heracles play immediately, click **Time +/-** to cycle `1 / 3 / 5 / 15 / 30 / 60 / 180` sec/mv, press **`Cmd-.`** to interrupt a long search, or **`Cmd-Q`** to quit cleanly back to Finder.

---

## Building & Testing

```bash
# 1. Host x86-64 UCI build + 11-position Perft suite
make -C heracles/engine perft

# 2. Cross-compile 68000 Mac Plus binary & self-booting 800 KB floppy (via Retro68 podman)
./heracles/mac/build_mac.sh
python3 heracles/mac/make_dc42.py heracles/build/heracles_boot_800k.dsk heracles/build/heracles_boot_800k.dc42

# 3. 68000 benchmark & Perft on Max Plus
python3 heracles/match/bench_68k.py

# 4. 6-core real-68000 SPRT self-play (comparing two 800 KB floppy builds)
/home/corban/chessmaster/.venv/bin/python3 heracles/match/sprt.py \
    --base old_800k.dsk --test heracles/build/heracles_boot_800k.dsk --tc 60+1 --games 100

# 5. Extend or re-fit the dedicated chess computer FIDE rating run (resumable!)
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    adaptive --variant heracles-mac-40in2 --games 60 --workers 5
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    fit --variant heracles-mac-40in2
```
