# Heracles 3.0 — 68K-NNUE Chess Engine for the 1987 Macintosh Plus

**Heracles 3.0** is a from-scratch C + MC68000 assembly neural-network chess engine built with [Retro68](https://github.com/autc04/Retro68) engineered from first principles around the hardware constraints of a stock **1987 Macintosh Plus** (7.8336 MHz Motorola MC68000, no CPU cache, no barrel shifter, 70-cycle `MULS`, 4 MB flat RAM, 512×342 1-bit monochrome display, booting from a single 800 KB floppy disk).

Rather than scaling down a traditional SIMD/AVX neural network, Heracles 3.0 introduces **68K-NNUE**: a multiply-free, SWAR-32 packed accumulator architecture with RAM-LUT SCReLU output layers, Canonical Huffman + LZSS + Golomb-Rice boot-time decompression, and hand-written MC68000 assembly hot kernels that runs **25.9% faster than Heracles 2.0's hand-crafted evaluation (`602 NPS` vs `478 NPS`)** while cutting evaluation error by **44.2%** on an unbiased depth-14 holdout.

---

## Verified Strength (True FIDE / Human Scale & Direct 68000 Matches)

### 1. Authentic MAME Dedicated Chess Computer 40/2 Gauntlet
Measured directly inside the `chessmaster` dedicated chess computer tournament harness ([rr_heracles.py](match/rr_heracles.py)) against calibrated 1985–1995 dedicated chess computers in MAME at authentic **40 moves / 2 hours (40/2)** tournament time control (symmetric non-pondering turn-by-turn play; Heracles running real MC68000 code on Max Plus `--clock-scale 0.95`, verified against cycle-accurate MAME `macplus`):

- **Heracles 3.0 Headline Rating (48 scored 40/2 games, flat prior):** **`2334 FIDE`** (`mean 2334 ± 49`, 95% CI **`2236 to 2430`**; `± 30` fixed-anchor sd; `± 55` total sd including shared-scale uncertainty) — strong **FIDE Master / IM-border strength on a 1987 7.83 MHz 68000 Mac Plus**, scoring **63.3% (`9.5/15`)** against the 14 MHz ARM2 **Mephisto Montreux (2350 FIDE)** and **62.5% (`5.0/8`)** against the 36 MHz 68030 **Mephisto Portorose 32-bit (2302 FIDE)**!
  - *Note:* `0` unclear games, `100%` board agreement, `174.7 s` mean move time. A single upset loss to `fexcelp` (`0–1`, `z = -7.42`) pulled the 48-game median down by 13 FIDE (across the remaining 47 games, the flat-prior median is **`2347 FIDE`**, 95% CI `2246 to 2441`).
- **Historical comparison on the exact same 1987 Mac Plus & FIDE scale (`kappa = 2.37`):**
  - **Chessmaster 2000 (1986, Mac Plus L6 40/2):** `1784 FIDE`
  - **Heracles 1.0 (Mac Plus 40/2, 24 games):** `2165 FIDE` (`+381 FIDE` over CM2000)
  - **Heracles 2.0 (Mac Plus 40/2, 36 games):** `2294 FIDE` (`+129 FIDE` over Heracles 1.0)
  - **Heracles 3.0 (Mac Plus 40/2, 48 games):** **`2334 FIDE`** (**`+40 FIDE`** over Heracles 2.0, **`+169 FIDE`** over Heracles 1.0, **`+550 FIDE`** over CM2000!)

### Per-Opponent Results — Heracles 3.0 (48 Scored 40/2 Games: `+32 =2 -14`, 68.8%)

| Opponent (MAME Dedicated Computer) | Hardware | Anchor FIDE | Games | W–D–L | Observed | Expected | z |
|---|---|---:|---:|:---:|---:|---:|---:|
| Mephisto Montreux (1995) | 14 MHz ARM2 RISC | 2350 | 15 | 9–1–5 | 9.5 | 7.1 | +1.46 |
| Mephisto Portorose (1989 WCCC) | 36 MHz 68030 | 2302 | 8 | 5–0–3 | 5.0 | 4.7 | +0.27 |
| Saitek RISC 2500 (1992) | 14 MHz ARM2 RISC | 2242 | 9 | 4–1–4 | 4.5 | 6.3 | -1.62 |
| Mephisto Almeria 32-bit (1988) | 12 MHz 68020 | 2126 | 1 | 1–0–0 | 1.0 | 0.9 | +0.50 |
| Novag Diablo 68000 (1990) | 16 MHz 68000 | 2109 | 3 | 3–0–0 | 3.0 | 2.7 | +0.79 |
| Mephisto Dallas (1986 WCCC) | 12 MHz 68020 | 2082 | 4 | 4–0–0 | 4.0 | 3.6 | +0.80 |
| Fidelity Designer Mach III | 16 MHz 68000 | 2071 | 4 | 3–0–1 | 3.0 | 3.7 | -1.53 |
| Mephisto Amsterdam (1985 WCCC) | 12 MHz 68000 | 2015 | 1 | 1–0–0 | 1.0 | 0.9 | +0.33 |
| Novag Super Forte A (1987) | 5 MHz 6502 | 1983 | 1 | 1–0–0 | 1.0 | 1.0 | +0.30 |
| Fidelity Par Excellence (1986) | 5 MHz 6502 | 1926 | 1 | 0–0–1 | 0.0 | 1.0 | -7.42 |
| Novag Constellation (1983) | 2 MHz 6502 | 1804 | 1 | 1–0–0 | 1.0 | 1.0 | +0.16 |

### 2. Direct Real-68000 Head-to-Head vs Frozen Heracles 2.0 (Book OFF)

Because the calibrated FIDE anchor scale compresses computer-vs-computer Elo by `kappa = 2.37` (and dedicated 14 MHz ARM2 / 36 MHz 68030 anchors search 20–50× more nodes/sec), direct real-68000 matches against frozen `v2.0_800k.dsk` measure the pure engine gain on identical 7.83 MHz Mac Plus hardware:

| Time Control | Opening Suite | Games | W–D–L | Score | Elo (95% CI) | LLR | 68k NPS (`v2.0 → v3.0`) | Avg Depth |
|---|---|---:|:---:|---:|---|---:|---|---|
| `360+6s` | `openings_6ply.fen` | 300 | `185–36–79` | **67.7%** | **`+128.3 ± 39.3`** | `+7.37` | `496 → 539` (+8.7%) | `6.93 → 7.06` |
| `360+6s` | MAME `openings.json` (4-ply) | 200 | `124–34–42` | **70.5%** | **`+151.3 ± 47.5`** | `+6.56` | `495 → 539` (+8.9%) | `6.81 → 6.95` |
| `1800+30s` | `openings_6ply.fen` | 100 | `75–7–18` | **78.5%** | **`+225.0 ± 81.3`** | `+5.02` | `468 → 493` (+5.3%) | `10.10 → 10.22` |

### 3. Heracles 2.0 → 3.0 Development Progression (Real 68000, Book OFF)

| Step | Milestone | Real-68000 Benchmark / Result |
|---|---|---|
| 1 | **68K-NNUE `(768→32)×2→8→1`**: SWAR-32 packed accumulators, multiply-free RAM-LUT SCReLU, linear material skip (`b->mat`), 256 KB Eval Cache, Canonical Huffman L0 + LZSS KPK | `+73.5 Elo` @ `360+6s` vs v2.0 |
| 2 | Pointer `NnueAcc *acc` + per-perspective lazy dirty tracking & inverse backfill | `534 NPS` (refresh cut `7.3% → 0.9%`) |
| 3 | Hand-written MC68000 asm `make_move_fast`, `unmake_move`, `nnue_apply_both_m68k`, 4× unrolled `nnue_eval_m68k` | `579 NPS` (`+21%` faster than v2.0 HCE) |
| 4 | Zero-`MULS` search margin LUTs, pow2 `cap_hist[16][64][8]`, QSearch tactical TT fast path, lazy-safe `improving`, root node-count time management | `+34.9 ± 33.9 Elo` vs Step 3 (`589 NPS`) |
| 5 | Golomb-Rice + LZSS opening book compression (`-11.1 KB`), compact L0 RAM (`-103 KB`), 2.1M mixed-depth **`H=48`** 68K-NNUE | `+43.0 Elo` over Step 4 (`H=32→H=48` + targeted d6 data) |
| 6 | Pure MC68000 asm speedups: `NE_PAIR` bit-31 sign fast-skip, register-blocked `MOVEM.L` `nnue_refresh_m68k`, in-place 3-way Dutch National Flag quiet partition (`score_quiets_part_m68k` + `pick_best_move_m68k`), pure asm `eval_position` fast path | **`602 NPS`** on `H=48` (`+12.7 Elo` vs Step 5, `100%` bit-exact) |
| 7 | **5.57M multi-depth `B8_H48` 68K-NNUE** (`1.40M d4 + 695k targeted d6 + 425k d8 [w=1.3] + 3.05M d6`, 40 epochs, `lr=0.005`, `wd=5e-5`, `scale=1.57`) | **`+34.9 ± 34.2 Elo`** vs Step 6; unbiased d14 holdout error **`136.2 → 76.0`** (`-44.2%`) |

### Correctness & Hardware Verification
- **Host Perft:** `11/11` passed (`16,675,186` nodes in `516 ms`)
- **Real-68000 Perft:** `9/9` passed (including Kiwipete d3 `97862`, Pos3 d4 `43238`, Pos5 d3 `62379`, Pos6 d3 `89890`)
- **68000 vs x86-64 C Depth-5 Bit-Exactness:** `10/10` exact matches (identical bestmove, node count, and score)
- **68000 Opening Book:** `7/7` instant `0`-node / `0`-tick hits
- **Mac Plus Memory & Floppy Budget:** `TT = 2,048 KB` (262,144 entries) + `256 KB` Eval Cache + `216 KB` RAM-LUTs + `55 KB` L0 weights inside 4 MB RAM; `Heracles` application = **`141,983 bytes`** with **`158,208 bytes` free** on the self-booting 800 KB System 6.0.8 floppy!

---

## Architecture Highlights (68000-First Design)

- **68K-NNUE Multiply-Free Neural Evaluation (`engine/nnue.c`, `engine/nnue_config.h`, `engine/nnue_data.h`, `mac/m68k_hot.S`):**
  - Architecture: `(768 → 48) × 2 → 8 phase buckets → 1` with horizontal king-mirroring (`file >= 4`), SCReLU activation, and a fixed linear material residual skip (`b->mat`) enabling zero-cost `450 cp` lazy cutoff before invoking the output layer.
  - **Pre-doubled SWAR-32 accumulators:** pairs of 16-bit hidden neurons are packed into `int32_t` lanes so `ADD.L`/`SUB.L` updates 2 neurons per instruction in `nnue_apply_both_m68k`.
  - **Zero-multiply RAM-LUT output layer:** at boot, `nnue_init()` expands the quantized output weights into `int16_t g_nnue_lut[8][96][128]` (using a tiny fraction of the Mac Plus's 4 MB RAM), replacing 70-cycle `MULS` with a single `ADDA.W` table lookup and bit-31 sign fast-skip (`NE_PAIR`).
  - **Per-perspective dirty tracking & inverse backfill:** pointer stack `NnueAcc *acc` avoids copying accumulators on unmake and skips full refreshes whenever a king doesn't cross the center mirror line.
  - **256 KB Eval Cache (`g_eval_tt`):** pure MC68000 asm `eval_position` fast path serves cache hits in ~65 cycles without spilling registers.
  - **Boot-time Floppy Compression (`tuner/export_nnue_kpk.py`, `tuner/compress_book.py`):** Canonical Huffman encoding for L0 weights, LZSS for the 24 KB exact KPK bitbase, and Golomb-Rice + LZSS for the 5,100-entry opening book save >140 KB on the 800 KB floppy and decode in <0.5 s at boot.
- **Board, MoveGen & MC68000 Assembly (`engine/board.c`, `engine/movegen.c`, `mac/m68k_hot.S`):**
  - `0x80` sentinel-padded 0x88 board, native 0x88 16-bit `HMove`, unity build (`engine/engine_unity.c`), and hand-written MC68000 assembly hot kernels (`is_square_attacked`, `movegen_tactical`, `find_lva`, `movegen_tactical_q`, `make_move_fast`, `unmake_move`, `nnue_apply_both_m68k`, `nnue_refresh_m68k`, `nnue_eval_m68k`, `eval_position`, `score_quiets_part_m68k`, `pick_best_move_m68k`).
- **Modern Low-Depth Search (`engine/search.c`, `engine/tt.c`):**
  - Iterative Deepening, Aspiration Windows, PVS, Staged MoveGen with in-place 3-way Dutch National Flag quiet partitioning (`>0 | ==0 | <0`), Zero-`MULS` margin LUTs, pow2 `cap_hist[16][64][8]`, QSearch tactical TT fast path + O(1) `move_gives_check()` check evasions, dynamic NMP, RFP, Razoring, LMR, Improving-aware LMP/Futility/History/Quiet SEE pruning, root node-count time management, and **2,048 KB** 2-way bucket TT.
- **Connected GM Opening Book (`engine/book.c`, `engine/book_data.h`):**
  - **5,100-entry** Patricia-5.1 depth-13-verified connected opening tree (`Best`/`Varied`/`Off` modes, compressed on floppy and decoded to RAM at boot).
- **Classic Mac OS App (`mac/main_mac.c`, `mac/heracles.r`):**
  - 512×342 1-bit monochrome board, live Depth/Score/Nodes/NPS/Clock telemetry, `New Game`, `Move Now`, `Flip Brd`, `Time +/-` (`1/3/5/15/30s/mv`, `Game/15m`, `40/2hr` cyclic tournament clock), `Cycle Book Mode` (`Cmd-B`), `Cmd-.` abort, `Cmd-Q` exit to Finder, `+48 KB` stack, and `LMGetTicks()` zero-trap timing.

---

## Transferring to Your Real 1987 Mac Plus (via Mac LC III)

Build outputs in `heracles/build/`:
- **`heracles_boot_800k.dc42`** (819,284 bytes) — **Self-booting 800 KB minimal System 6.0.8 + Heracles 3.0** in Apple Disk Copy 4.2 format (recommended for writing on the LC III)
- **`heracles_boot_800k.dsk`** (819,200 bytes) — Raw 800 KB HFS image (identical contents; **158.2 KB free** for Finder Desktop)
- **`Heracles.bin`** (139 KB) — Standalone MacBinary II application

### Steps (Linux -> 1.44 MB Floppy -> Mac LC III -> 800 KB Floppy -> Mac Plus)
1. Copy `heracles/build/heracles_boot_800k.dc42` onto a standard **1.44 MB DOS/FAT floppy** (ensure Disk Copy 4.2 is available on the LC III).
2. Insert the 1.44 MB floppy into the **Mac LC III** (with PC Exchange / Apple File Exchange) and copy `heracles_boot_800k.dc42` to the LC III's hard drive.
3. Launch **Disk Copy 4.2** on the LC III, select **Load Image File...** -> `heracles_boot_800k.dc42` (Disk Copy verifies the built-in checksum), then click **Make a Copy** and insert your blank **800 KB DD floppy**.
4. Eject and insert the 800 KB floppy into your **4 MB Macintosh Plus** and power on:
   - System 6.0.8 boots automatically and auto-launches **Heracles 3.0** (`TT:2048K Bk:5100(Best)`).
   - Click pieces to move, click **Move Now** (`Cmd-M`) to have Heracles play immediately, press **`Cmd-B`** to cycle Book Mode (`Best` / `Var` / `Off`), click **Time +/-** (or use the `Engine` menu) to choose `1/3/5/15/30 sec/mv`, `Game / 15 min`, or `40 / 2 hr (Tourn.)`, press **`Cmd-.`** to interrupt a search, or **`Cmd-Q`** to quit cleanly back to Finder.

---

## Building & Testing

```bash
# 1. Host x86-64 UCI build + 11-position Perft suite
make -C heracles/engine clean all perft

# 2. Cross-compile 68000 Mac Plus binary & self-booting 800 KB floppy (via Retro68 podman)
./heracles/mac/build_mac.sh
python3 heracles/mac/make_dc42.py heracles/build/heracles_boot_800k.dsk heracles/build/heracles_boot_800k.dc42

# 3. 68000 benchmark & Perft on Max Plus
python3 heracles/match/bench_68k.py heracles/build/heracles_boot_800k.dsk

# 4. Real-68000 head-to-head match (comparing two 800 KB floppy builds)
/home/corban/chessmaster/.venv/bin/python3 heracles/match/sprt.py \
    --base heracles/build/v2.0_800k.dsk --test heracles/build/heracles_boot_800k.dsk --tc 360+6 --max-games 300 --workers 10

# 5. Extend or re-fit the dedicated chess computer FIDE rating run (resumable!)
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    adaptive --variant heracles-mac-40in2 --out heracles/match/rr_runs_v3 --games 48 --workers 6 --prior 2450 200
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    fit --variant heracles-mac-40in2 --out heracles/match/rr_runs_v3
```
