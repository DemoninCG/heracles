# Heracles 3.2 — 68K-NNUE Chess Engine for the 1987 Macintosh Plus

**Heracles 3.6 (final version):** The [released disk and source](releases/README.md) scored **87.04% (+330.9 [+316.5, +346.2] self-play Elo)** in [2,400 games at cyclic 40/2](review/measurement/v35/speed/final33/plan.md) against [released 3.3](review/measurement/method/v33/README.md), about **2,597 FIDE-equivalent** (2,457 + 330.9 / 2.37), at **890.17 68000 counts/s** (+78.2% over 3.5).

**Heracles 3.5:** The [frozen `v35_d37r4_p22` engine](review/measurement/v35/final/README.md) (H112 + §11 tempo + §16 SPSA + 1 MiB TT / 512 KiB EC / 751 KiB D37-R4 RAM portfolio + §19 DEFLATE loader + Astra P20–P22) scored **72.04% (+164.4 [+153.0, +176.2] self-play Elo)** in [2,400 games at cyclic 40/2](review/measurement/v35/final/README.md#35-vs-released-33) against [released 3.3](review/measurement/method/v33/README.md) — an indirect **+69.6 ± 15.9 Elo** over 3.4 at **509.8 live 68000 counts/s** (+14.00% faster) with **24,064 bytes free** on the 800 KiB floppy.

**Heracles 3.4:** The [locked H112 engine](review/measurement/v34/final/README.md) scored **63.31% (+94.8 self-play Elo)** in [2,400 games at cyclic 40/2](review/measurement/v34/final/README.md#34-vs-released-33) against [released 3.3](review/measurement/method/v33/README.md). [Restore the exact source](review/measurement/v34/final/README.md#restore-the-engine).

**Historical builds:** The release figures below describe archived 3.2. `engine/` and `mac/` hold Heracles 3.6 since 2026-12-25; the repaired `Bsafe` control that the trials below start from is in commit `bb20b45`. [Build and check `SprintAD`](trials/README.md), the repaired optimization reference, or read the [architecture trial results](../reports/Heracles%20architecture%20trials.md). The [discovery experiments](discovery/README.md) produced a [development disk](discovery/reproduce.md#build-the-selected-disk-in-a-new-root), `d63-D`, that saves 10.4–12.0% of fixed-work search time over `SprintAD` in Max Plus.

**Heracles 3.2** is a from-scratch C + MC68000 assembly neural-network chess engine built with [Retro68](https://github.com/autc04/Retro68) for the **1987 Macintosh Plus** (7.8336 MHz Motorola MC68000, no CPU cache, no barrel shifter, 70-cycle `MULS`, 4 MB flat RAM, 512×342 1-bit monochrome display, booting from a single 800 KB floppy disk).

Heracles uses **68K-NNUE**: a multiply-free, SWAR-32 packed accumulator architecture with interleaved pair RAM-LUT SCReLU output layers (`NE_PAIR_Q128`), Stockfish 19 + Patricia 5.1 averaged multi-teacher training, and hand-written MC68000 assembly hot kernels. Version 3.2 speeds up the search with smaller undo records, register-cached Zobrist updates, fused move application and check detection, and a tighter repetition scan. It scores **2356 FIDE** over 48 games at authentic 40/2, and the six-position 68000 benchmark rises from **582 to 598 nodes/s** with identical moves, scores, depths, and node counts.

---

## Verified Strength (True FIDE / Human Scale & Direct 68000 Matches)

### 1. Authentic MAME Dedicated Chess Computer 40/2 Gauntlet
Measured directly inside the `chessmaster` dedicated chess computer tournament harness ([rr_heracles.py](match/rr_heracles.py)) against calibrated 1985–1995 dedicated chess computers in MAME at authentic **40 moves / 2 hours (40/2)** tournament time control (symmetric non-pondering turn-by-turn play; Heracles running real MC68000 code on Max Plus `--clock-scale 0.95`, verified against cycle-accurate MAME `macplus`):

- **Heracles 3.2 Headline Rating (48 scored 40/2 games, flat prior):** **`2356 FIDE`** (`mean 2359 ± 47`, 95% CI **`2270 to 2455`**; fixed-anchor sd **`2357 ± 29`** [`2300 to 2415`]; `± 53` total sd including shared-scale uncertainty), scoring **68.8% (`33.0/48`, `32–2–14`)**, including **50.0% (`10.0/20`)** against the 14 MHz ARM2 **Mephisto Montreux (2350 FIDE)**, **77.8% (`7.0/9`)** against the 14 MHz ARM2 **Saitek RISC 2500 (2242 FIDE)**, and **66.7% (`4.0/6`)** against the 36 MHz 68030 **Mephisto Portorose 32-bit (2302 FIDE)**.
  - *Note:* `0` unclear games, clean goodness-of-fit (`chi2 = 2.2` over 8 anchor opponents; `18` MAME Mephisto promotion-spawn emulator aborts excluded as non-adjudicable).
- **Heracles 3.1 Historical Rating (48 scored 40/2 games, flat prior):** **`2402 FIDE`** (`mean 2405 ± 54`, 95% CI **`2303 to 2514`**; fixed-anchor sd **`2408 ± 31`** [`2350 to 2472`]; `± 58` total sd including shared-scale uncertainty) — **International Master strength on a 1987 7.83 MHz 68000 Mac Plus**, scoring **78.9% (`15.0/19`, `14–2–3`)** against the 14 MHz ARM2 **Mephisto Montreux (2350 FIDE)**, **75.0% (`9.0/12`)** against the 14 MHz ARM2 **Saitek RISC 2500 (2242 FIDE)**, and **61.1% (`5.5/9`)** against the 36 MHz 68030 **Mephisto Portorose 32-bit (2302 FIDE)**!
  - *Note:* `0` unclear games, `100%` board agreement, `173.2 s` mean move time across `3,076` moves, clean goodness-of-fit (`chi2 = 14.8` over 8 anchor opponents; `14` MAME Mephisto promotion-spawn emulator aborts excluded as non-adjudicable).
- **Historical comparison on the exact same 1987 Mac Plus & FIDE scale (`kappa = 2.37`):**
  - **Chessmaster 2000 (1986, Mac Plus L6 40/2):** `1784 FIDE`
  - **Heracles 1.0 (Mac Plus 40/2, 24 games):** `2165 FIDE` (`+381 FIDE` over CM2000)
  - **Heracles 2.0 (Mac Plus 40/2, 36 games):** `2294 FIDE` (`+129 FIDE` over Heracles 1.0)
  - **Heracles 3.0 (Mac Plus 40/2, 48 games):** `2334 FIDE` (`+40 FIDE` over Heracles 2.0)
  - **Heracles 3.1 (Mac Plus 40/2, 48 games):** **`2402 FIDE`** (**`+68 FIDE`** over Heracles 3.0, **`+108 FIDE`** over Heracles 2.0, **`+237 FIDE`** over Heracles 1.0, **`+618 FIDE`** over CM2000!)
  - **Heracles 3.2 (Mac Plus 40/2, 48 games):** **`2356 FIDE`** (`+22 FIDE` over Heracles 3.0; the bit-exact search speedups scored **`+16.0 ± 16.9 Elo`** over 3.1 in real-68000 self-play at `60+1s`)

### Per-Opponent Results — Heracles 3.2 (48 Scored 40/2 Games: `+32 =2 -14`, 68.8%)

| Opponent (MAME Dedicated Computer) | Hardware | Anchor FIDE | Games | W–D–L | Observed | Expected | z |
|---|---|---|---:|---:|---:|---:|---:|
| Mephisto Montreux (1995) | 14 MHz ARM2 RISC | 2350 | 20 | 10–0–10 | 10.0 | 10.6 | -0.33 |
| Mephisto Portorose (1989 WCCC) | 36 MHz 68030 | 2302 | 6 | 4–0–2 | 4.0 | 3.7 | +0.28 |
| Saitek RISC 2500 (1992) | 14 MHz ARM2 RISC | 2242 | 9 | 6–2–1 | 7.0 | 6.7 | +0.26 |
| Novag Diablo 68000 (1990) | 16 MHz 68000 | 2109 | 5 | 4–0–1 | 4.0 | 4.5 | -1.01 |
| Fidelity Designer Mach III | 16 MHz 68000 | 2071 | 5 | 5–0–0 | 5.0 | 4.7 | +0.79 |
| Mephisto Dallas 32-bit | 68020 | 2082 | 1 | 1–0–0 | 1.0 | 0.9 | +0.39 |
| Mephisto Amsterdam (1985 WCCC) | 12 MHz 68000 | 2015 | 1 | 1–0–0 | 1.0 | 0.9 | +0.30 |
| Novag Super Forte A (1988) | 6 MHz 6502 | 1983 | 1 | 1–0–0 | 1.0 | 1.0 | +0.27 |

### Per-Opponent Results — Heracles 3.1 Historical (48 Scored 40/2 Games: `+34 =5 -9`, 76.0%)

| Opponent (MAME Dedicated Computer) | Hardware | Anchor FIDE | Games | W–D–L | Observed | Expected | z |
|---|---|---|---:|---:|---:|---:|---:|
| Mephisto Montreux (1995) | 14 MHz ARM2 RISC | 2350 | 19 | 14–2–3 | 15.0 | 12.1 | +1.64 |
| Mephisto Portorose (1989 WCCC) | 36 MHz 68030 | 2302 | 9 | 5–1–3 | 5.5 | 6.5 | -0.89 |
| Saitek RISC 2500 (1992) | 14 MHz ARM2 RISC | 2242 | 12 | 8–2–2 | 9.0 | 9.8 | -0.77 |
| Mephisto Almeria 32-bit (1988) | 12 MHz 68020 | 2126 | 1 | 1–0–0 | 1.0 | 0.9 | +0.35 |
| Novag Diablo 68000 (1990) | 16 MHz 68000 | 2109 | 2 | 1–0–1 | 1.0 | 1.9 | -3.20 |
| Fidelity Designer Mach III | 16 MHz 68000 | 2071 | 3 | 3–0–0 | 3.0 | 2.8 | +0.53 |
| Mephisto Amsterdam (1985 WCCC) | 12 MHz 68000 | 2015 | 1 | 1–0–0 | 1.0 | 1.0 | +0.26 |
| Novag Super Forte B (1988) | 6 MHz 6502 | 1936 | 1 | 1–0–0 | 1.0 | 1.0 | +0.19 |

### 2. Direct Real-68000 Head-to-Head Matches (Book OFF)

Because the calibrated FIDE anchor scale compresses computer-vs-computer Elo by `kappa = 2.37` (and dedicated 14 MHz ARM2 / 36 MHz 68030 anchors search 20–50× more nodes/sec), direct real-68000 matches on identical 7.83 MHz Mac Plus hardware isolate pure engine-vs-engine Elo gains:

| Matchup | Time Control | Games | W–D–L | Score | Elo (95% CI) | LLR | 68k NPS |
|---|---|---:|:---:|---:|---|---:|---|
| **`v3.2` vs `v3.1`** (`v3.1_800k.dsk`) | `60+1s` | 1,220 | `486–304–430` | **52.3%** | **`+16.0 ± 16.9`** (paired 95% CI `+1.0 to +31.0`) | `+1.60` | `624 → 640` |
| **`v3.1` vs `FE` baseline** (`FE_800k.dsk`) | `1800+30s` | 300 | `112–123–65` | **57.8%** | **`+54.9 ± 30.4`** | `+3.87` | `504 → 500` |
| **`v3.1` vs `v3.0`** (`v3.0_800k.dsk`) | `1800+30s` | 200 | `78–74–48` | **57.5%** | **`+52.5 ± 38.6`** | `+2.27` | `502 → 496` |
| **`v3.1` vs `v3.0`** (`v3.0_800k.dsk`) | `360+6s` | 300 | `126–71–103` | **53.8%** | **`+26.7 ± 34.5`** | `+1.08` | `547 → 541` |
| **`v3.1` vs `v2.0`** (`v2.0_800k.dsk`) | `1800+30s` | 100 | `67–16–17` | **75.0%** | **`+190.8 ± 71.5`** | `+4.48` | `468 → 483` |
| `v3.0` vs `v2.0` (`v2.0_800k.dsk`) | `1800+30s` | 100 | `75–7–18` | **78.5%** | `+225.0 ± 81.3` | `+5.02` | `468 → 493` |

### 3. Heracles 2.0 → 3.0 → 3.1 → 3.2 Development Progression (Real 68000, Book OFF)

| Release | Key Milestones | Verified Real-68000 / FIDE Result |
|---|---|---|
| **v2.0** | Hand-crafted eval + MC68000 asm search/movegen (`478 NPS`) | **`2294 FIDE`** (36 games) |
| **v3.0** | **68K-NNUE `(768→48)×2→8→1`**: SWAR-32 accumulators, multiply-free RAM-LUT SCReLU, linear material skip, 256 KB Eval Cache, Canonical Huffman + LZSS + Golomb-Rice boot compression, MC68000 asm `make_move_fast`/`unmake_move`/`nnue_*`/`score_quiets_part`, 5.57M multi-depth Patricia-labelled net (`602 NPS`) | **`2334 FIDE`** (48 games; `+225.0 ± 81.3 Elo` @ `1800+30s` vs v2.0) |
| **v3.1** | 1. **`FE` Stockfish 19 + Patricia 5.1 averaged 5.57M `B8_H48` NNUE** (`-58%` quant loss via non-uniform 256-entry `QA=128` codebook, `31.51 KB` on floppy)<br>2. **Zero-cycle `NE_PAIR_Q128` Interleaved Pair RAM-LUT** (`[pair][q 0..127][lo=0, hi=2]`, pre-quadrupled `4*w` SWAR-32 accumulators keeping MC68000 signed 8-bit `d8` addressing at **0 extra cycles**)<br>3. **NPS-Optimal NMP Threat-Escape + 7th-Rank Pawn Push Exemption** (pre-DNF special-quiet extraction restoring full `skip_quiets` speed; `+24.4 [+5.8, +43.1]` isolated @ 90k nodes)<br>4. **Score-Trend Dynamic Time Management (`EXP_TMTREND`)** | **`2402 FIDE`** (48 games; **`15.0/19` vs Montreux**; `+54.9 ± 30.4 Elo` vs `FE` @ `1800+30s`, `+52.5 ± 38.6` vs `v3.0` @ `1800+30s`; `582 NPS` bench, Avg Depth @ 3s `4.67 → 4.83`) |
| **v3.2** | **Bit-exact MC68000 search efficiency:** 20-byte `Undo` (dropped dead pawn hash, bishop count, `pc_stack`), register-cached Zobrist in `make_move`, fused `make_move_search` check detection, leaner `unmake_move`, tighter repetition loop | **`2356 FIDE`** (48 games; **`598 NPS` bench** vs 3.1 `582`; **`+16.0 ± 16.9 Elo`** vs 3.1 @ `60+1s` self-play, NPS `624 → 640`) |

### Heracles 3.2 Correctness & Hardware Verification
- **Host Perft:** `11/11` passed (`16,675,186` nodes).
- **68000 Perft (`bench_68k.py`):** `3/3` passed (Startpos d3/d4 and Kiwipete d3).
- **68000 Search (`bench_68k.py`):** `6/6` positions matched 3.1 in best move, score, depth, and node count at 3 seconds per position.
- **Self-play (`sprt.py`, Book OFF):** 1,220 games at `60+1s` over 610 paired openings (`+486 =304 -430`, 52.30%, `+16.0 ± 16.9 Elo`; paired 95% CI `+1.0 to +31.0`; NPS `624 → 640`).

### Heracles 3.1 Correctness & Hardware Verification
- **Host Perft:** `11/11` passed (`16,675,186` nodes in `529 ms`, zero compiler warnings on host gcc and Retro68 m68k)
- **Real-68000 Perft:** `9/9` passed (including Kiwipete d3 `97862`, Pos3 d4 `43238`, Pos5 d3 `62379`, Pos6 d3 `89890`)
- **68000 vs x86-64 C Depth-5 Bit-Exactness:** `10/10` exact matches (identical bestmove, node count, and score across `NE_PAIR_Q128` asm vs C)
- **68000 Opening Book:** `7/7` instant `0`-node / `0`-tick hits
- **Mac Plus Memory & Floppy Budget:** `TT = 2,048 KB` (262,144 entries) + `256 KB` Eval Cache + `192 KB` `QA=128` Interleaved Pair RAM-LUT + `55 KB` L0 weights inside 4 MB RAM. The bare 800 KB System 6.0.8 image has **158,208 bytes** available for the app; the `v3.1_800k.dsk` release has **8,704 bytes** free with Heracles installed.

---

## Architecture Highlights (68000-First Design)

- **68K-NNUE Multiply-Free Neural Evaluation (`engine/nnue.c`, `engine/nnue_config.h`, `engine/nnue_data.h`, `mac/m68k_hot.S`):**
  - Architecture: `(768 → 48) × 2 → 8 phase buckets → 1` with horizontal king-mirroring (`file >= 4`), SCReLU activation, Stockfish 19 + Patricia 5.1 averaged 5.57M multi-teacher labels (`FE`), and a fixed linear material residual skip (`b->mat`) enabling zero-cost `450 cp` lazy cutoff before invoking the output layer.
  - **Pre-quadrupled SWAR-32 accumulators & Non-Uniform `QA=128` Codebook:** L0 weights use a non-uniform 256-entry `QA=128` codebook (1:1 in `[-96..+96]`, step-4 outside), cutting L0 quantization error by **58%** while unfolding at boot into pre-quadrupled `4*w` packed 16-bit SWAR-32 lanes so `ADD.L`/`SUB.L` updates 2 neurons per instruction in `nnue_apply_both_m68k`.
  - **Zero-cycle `NE_PAIR_Q128` Interleaved Pair RAM-LUT:** Because MC68000 indexed displacement `d8(An, Xn.w)` is signed 8-bit (`-128..+127`), doubling LUT rows from 128 B (`QA=64`) to 256 B (`QA=128`) would normally require an extra register or shift. Interleaving pairs as `g_nnue_lut[bucket][pair][q 0..127][lo=0, hi=2]` (512 B/pair, 192 KB total RAM) lets `lo` index `0(%a1, %d0.w)` and `hi` index `2(%a1, %d0.w)` directly from the pre-quadrupled SWAR lanes with **0 extra cycles** and bit-31 sign fast-skip!
  - **Per-perspective dirty tracking & inverse backfill:** pointer stack `NnueAcc *acc` avoids copying accumulators on unmake and skips full refreshes whenever a king doesn't cross the center mirror line.
  - **256 KB Eval Cache (`g_eval_tt`):** pure MC68000 asm `eval_position` fast path serves cache hits in ~65 cycles without spilling registers.
  - **Boot-time Floppy Compression (`tuner/export_nnue_kpk.py`, `tuner/compress_book.py`):** Canonical Huffman encoding for L0 weights (`31.51 KB` total NNUE on floppy), LZSS for the 24 KB exact KPK bitbase, and Golomb-Rice + LZSS for the 5,100-entry opening book save >135 KB on the 800 KB floppy and decode in <0.5 s at boot.
- **Board, MoveGen & MC68000 Assembly (`engine/board.c`, `engine/movegen.c`, `mac/m68k_hot.S`):**
  - `0x80` sentinel-padded 0x88 board, native 0x88 16-bit `HMove`, unity build (`engine/engine_unity.c`), and hand-written MC68000 assembly hot kernels (`is_square_attacked`, `movegen_tactical`, `find_lva`, `movegen_tactical_q`, `make_move_fast`, `unmake_move`, `nnue_apply_both_m68k`, `nnue_refresh_m68k`, `nnue_eval_m68k`, `eval_position`, `score_quiets_part_m68k`, `pick_best_move_m68k`).
- **Modern Low-Depth Search (`engine/search.c`, `engine/tt.c`):**
  - Iterative Deepening, Aspiration Windows, PVS, Staged MoveGen with pre-DNF special-quiet extraction (**NMP Threat-Escape** + **7th-Rank Pawn Push Exemption**) and in-place 3-way Dutch National Flag quiet partitioning (`>0 | ==0 | <0`), Zero-`MULS` margin LUTs, pow2 `cap_hist[16][64][8]`, QSearch tactical TT fast path + O(1) `move_gives_check()` check evasions, dynamic NMP, RFP, Razoring, LMR, Improving-aware LMP/Futility/History/Quiet SEE pruning, root node-count + **Score-Trend Dynamic Time Management (`EXP_TMTREND`)**, and **2,048 KB** 2-way bucket TT.
- **Connected GM Opening Book (`engine/book.c`, `engine/book_data.h`):**
  - **5,100-entry** Patricia-5.1 depth-13-verified connected opening tree (`Best`/`Varied`/`Off` modes, compressed on floppy and decoded to RAM at boot).
- **Classic Mac OS App (`mac/main_mac.c`, `mac/heracles.r`):**
  - 512×342 1-bit monochrome board, live Depth/Score/Nodes/NPS/Clock telemetry, `New Game`, `Move Now`, `Flip Brd`, `Time +/-` (`1/3/5/15/30s/mv`, `Game/15m`, `40/2hr` cyclic tournament clock), `Cycle Book Mode` (`Cmd-B`), `Cmd-.` abort, `Cmd-Q` exit to Finder, `+48 KB` stack, and `LMGetTicks()` zero-trap timing.

---

## Transferring to Your Real 1987 Mac Plus (via Mac LC III)

Build outputs in `heracles/build/`:
- **`heracles_boot_800k.dc42`** (819,284 bytes) — **Self-booting 800 KB minimal System 6.0.8 + Heracles 3.2** in Apple Disk Copy 4.2 format (recommended for writing on the LC III)
- **`heracles_boot_800k.dsk`** (819,200 bytes) — Raw 800 KB HFS image with the same contents
- **`Heracles.bin`** (149,248 bytes) — Standalone MacBinary II application. The bootable 3.2 image has **7,680 bytes** free with the app installed (Disk Copy 4.2 checksum `0xF296F371`).

### Steps (Linux -> 1.44 MB Floppy -> Mac LC III -> 800 KB Floppy -> Mac Plus)
1. Copy `heracles/build/heracles_boot_800k.dc42` onto a standard **1.44 MB DOS/FAT floppy** (ensure Disk Copy 4.2 is available on the LC III).
2. Insert the 1.44 MB floppy into the **Mac LC III** (with PC Exchange / Apple File Exchange) and copy `heracles_boot_800k.dc42` to the LC III's hard drive.
3. Launch **Disk Copy 4.2** on the LC III, select **Load Image File...** -> `heracles_boot_800k.dc42`, then click **Make a Copy** and insert your blank **800 KB DD floppy**.
4. Eject and insert the 800 KB floppy into your **4 MB Macintosh Plus** and power on:
   - System 6.0.8 boots automatically and auto-launches **Heracles 3.2** (`TT:2048K Bk:5100(Best)`).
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
    --base heracles/build/v3.1_800k.dsk --test heracles/build/heracles_boot_800k.dsk \
    --tc 60+1 --max-games 400 --workers 3 --no-sprt

# 5. Extend or re-fit the dedicated chess computer FIDE rating run (resumable!)
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    adaptive --variant heracles-mac-40in2 --out heracles/match/rr_runs_v32 --games 48 --workers 5 --prior 2400 180 --max-stops 100
/home/corban/chessmaster/.venv/bin/python3 -B heracles/match/rr_heracles.py \
    fit --variant heracles-mac-40in2 --out heracles/match/rr_runs_v32 --prior 2400 180
```
