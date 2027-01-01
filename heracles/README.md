# Heracles 3.6 — 68K-NNUE Chess Engine for the 1987 Macintosh Plus

**Heracles 3.6 (final version):** The [released disk and source](releases/README.md) scored **87.04% (+330.9 [+316.5, +346.2] self-play Elo)** in [2,400 games at cyclic 40/2](review/measurement/v35/speed/final33/plan.md) against [released 3.3](review/measurement/method/v33/README.md), and **2697 ± 20** on the CCRL 40/15 list in 200 timed games against its engines. That is about **2626 ± 60 on today's FIDE scale** ([how](rating/README.md)). It runs at **890.17 68000 counts/s** (+78.2% over 3.5) with **5,120 bytes free** on the self-booting 800 KB System 6.0.8 floppy.

**Heracles** is a from-scratch C + MC68000 assembly neural-network chess engine built with [Retro68](https://github.com/autc04/Retro68) for the **1986/1987 Macintosh Plus** (7.8336 MHz Motorola MC68000, no CPU cache, no barrel shifter, 70-cycle `MULS`, 4 MB flat RAM, 512×342 1-bit monochrome display, booting from a single 800 KB floppy disk). It also boots and runs on an emulated 4–8 MiB Macintosh II (rev B ROM); see [mac_compatibility](../research_notes/mac_compatibility/README.md).

`engine/` and `mac/` contain the locked **Heracles 3.6** source. Earlier releases (1.0 through 3.5) and match PGNs are archived in [`releases/`](releases/README.md).

---

## Strength (40 Moves / 2 Hours)

### 1. Release Progression (1987 Macintosh Plus, 40 Moves / 2 Hours)

**FIDE estimates** are given on today's scale and on that of 1986, for play with pondering. Only 3.6 can ponder (off by default); without it, take off about 35 to 45 points. ± is one standard deviation. Ratings have drifted since 1986, so the same strength has a lower number today. 3.3 and 3.6 combine up to three independent routes; 3.4 and 3.5 are placed between them by their matches; 1.0 to 3.2 rest on 24 to 48 games against vintage machines (about ±50 on the 1986 scale). No version has played FIDE-rated people. Method, checks and limits: [`rating/README.md`](rating/README.md). It replaces the `kappa = 2.37` scale used until 30 December 2026.

| Release | Key Milestones | FIDE today | FIDE 1986 | Measured |
|---|---|---:|---:|---|
| **Chessmaster 2000** (1986) | Contemporary Mac Plus L6 reference | not estimated | 1934 | 150 games against vintage machines (Chessmaster project refit) |
| **Heracles 1.0** | Initial C + 68000 search & hand-crafted eval (24 anchor games) | ~2005 | ~2250 | 24 anchor games |
| **Heracles 2.0** | Retuned HCE + 68000 asm search/movegen (`478 NPS`, 36 anchor games) | ~2155 | ~2350 | 36 anchor games |
| **Heracles 3.0** | **68K-NNUE `(768→48)×2→8→1`**: SWAR-32 accumulators, multiply-free RAM-LUT SCReLU, 256 KB Eval Cache, boot compression (`602 NPS`, 48 anchor games) | ~2200 | ~2385 | 48 anchor games (`+225.0 ± 81.3` Elo vs 2.0 @ 1800+30s) |
| **Heracles 3.1** | `FE` Stockfish 19 + Patricia 5.1 multi-teacher net, `QA=128` `NE_PAIR_Q128` RAM-LUT, NMP threat-escape + 7th-rank exemption, score-trend TM (48 anchor games) | ~2280 | ~2440 | 48 anchor games (`15.0/19` vs Montreux; `+52.5 ± 38.6` vs 3.0 @ 1800+30s) |
| **Heracles 3.2** | Bit-exact 68000 search efficiency: 20-byte `Undo`, register-cached Zobrist, fused `make_move_search` (`598 NPS`, 48 anchor games) | ~2225 | ~2400 | 48 anchor games (`+16.0 ± 16.9` vs 3.1 @ 60+1s) |
| **Heracles 3.3** | X01 exact 68000 ports + `K90T8` readout head + `ALPHARED1`; **361-game MAME anchor gauntlet** (300 played + 61 adjudicated; `83.0%` vs Montreux, `82.1%` vs Portorose) | **2366 ± 57** | 2499 ± 43 | **2312 ± 22 CCRL** in 160 games (`+48 =44 -68`); 361 anchor games |
| **Heracles 3.4** | Wide **`H112` `(768→112)×2`** NNUE (`BIG20`), lane rematching, CORR/CONTH/SE, Q2 shortcut ([record](review/measurement/v34/final/README.md)) | ~2440 | ~2550 | `63.31%`, `+94.8 [+84.1, +105.7]` vs 3.3 in 2,400 games |
| **Heracles 3.5** | Separate tempo bias, SPSA search retune, 1 MiB TT + 512 KiB EC + 751 KiB D37-R4 bank, DEFLATE `CODE 2` loader, Astra P20–P22 (`509.8` live counts/s; [record](review/measurement/v35/final/README.md)) | ~2495 | ~2590 | `72.04%`, `+164.4 [+153.0, +176.2]` vs 3.3 in 2,400 games |
| **Heracles 3.6 (final)** | Full MC68000 asm search core (`core68k.S`), sparse lane readout & cached capture/edge accelerators, `x1` Stockfish-weighted H112 net, tuned relaxed search (**890.17** suite / **901.6** live counts/s; [record](review/measurement/v35/speed/final33/plan.md)) | **2626 ± 60** | **2681 ± 48** | **2697 ± 20 CCRL** in 200 games (`+74 =72 -54`); `87.04%`, `+330.9 [+316.5, +346.2]` vs 3.3 in 2,400 games |

### 2. Heracles 3.6 Final Match & Verification Summary
- **Final 40/2 Match vs Heracles 3.3 (`2,400` games, `1,200` color-reversed pairs, book OFF, Max Plus `--clock-scale 0.95`):** `+1836 =506 -58` (**87.04%**, **+330.9 [+316.5, +346.2]** self-play Elo; White 88.3%, Black 85.8%; 0 illegal moves, 0 flags; all 312,394 moves replayed bit-for-bit in host C; live speed **901.6** vs 559.2 counts/s).
- **CCRL gauntlet (30 December 2026):** 3.6 scored `+74 =72 -54` (**55.0%**) against ten engines averaging 2659 on the CCRL 40/15 list: **2697 ± 20**. 3.3 scored `+48 =44 -68` against seven averaging 2358: **2312 ± 22**. The gap of 385 ± 30 confirms the self-play gain against unrelated opponents ([`rating/gauntlet`](rating/gauntlet/)).
- **FIDE estimate:** about 2681 ± 48 on the 1986 scale and **2626 ± 60 today** ([method](rating/README.md)).
- **Correctness & Hardware Gates (all repeated and passed after final version bump `589158e`):**
  - **299** suite searches exact on both Max Plus cores (`890.17` counts/s; `1,381,606` main ticks for `20,497,788` counts; verified again after the Mac UI/ponder polish).
  - **2,000** held-out searches + **9,673** targeted stress searches exact against host C (`probe`).
  - Every evaluation-cache write across **2,299** searches (`23,670,376` transfers) matched host C bit-for-bit.
  - **4** forced memory-allocation failure modes, **11/11** host perfts (`16,675,186` nodes), **3/3** 68000 perfts on both cores, boot (`~1,151` ticks), RAM headroom (`183.5 KB` free after window open), and floppy space (**5,120 bytes** free) all passed.
  - Verified independently on stock **MAME 0.277** and headless **Mini vMac 37.03** (Macintosh Plus 4 MiB and Macintosh II 4/8 MiB rev B; see [mac_compatibility](../research_notes/mac_compatibility/README.md)).

### 3. Historical Anchor Gauntlet Details (Heracles 3.3, 3.2, 3.1)

*This section and the tables under Historical Records use the older anchor scale (3.3 at 2,457). The results stand; the FIDE figures are superseded. On the corrected anchors, 3.3's 361 games give 2495 ± 49 on the 1986 scale.*

Heracles 3.3's anchor games (`361`: `300` completed + `61` adjudicated stops; [full report](review/measurement/method/v33/README.md)):
- **Mephisto Montreux (2350 FIDE, 14 MHz ARM2):** `132.0 / 159` (**83.0%**)
- **Mephisto Portorose (2302 FIDE, 36 MHz 68030):** `89.5 / 109` (**82.1%**)
- **Saitek RISC 2500 (2242 FIDE, 14 MHz ARM2):** `35.0 / 43` (**81.4%**)
- **All other anchors (≤ 2126 FIDE):** `48.0 / 50` (**96.0%**)

*(Earlier 48-game gauntlets for 3.2 (`2356 FIDE`, `33.0/48`) and 3.1 (`2402 FIDE`, `36.5/48`) are recorded below for historical reference.)*

---

## Architecture Highlights (Heracles 3.6, 68000-First Design)

- **68K-NNUE Multiply-Free Neural Evaluation (`engine/nnue.c`, `engine/nnue_config.h`, `engine/nnue_data_v33.h`, `engine/nnue_lanes.h`, `mac/m68k_hot.S`, `mac/nnue_readout.inc`, `mac/nnue_load.inc`):**
  - Architecture: **`(768 → 112) × 2 → 8` phase buckets → `1`** (`NNUE_H = 112`, `NNUE_QA128 = 1`) with horizontal king-mirroring (`file >= 4`), SCReLU activation, separate tempo bias, Stockfish-weighted multi-teacher `x1` training, and a fixed linear material residual skip (`b->mat`) enabling zero-cost lazy cutoffs.
  - **Pre-quadrupled SWAR-32 accumulators & Non-Uniform `QA=128` Codebook:** L0 weights use a non-uniform 256-entry `QA=128` codebook unfolding at boot into pre-quadrupled `4*w` packed 16-bit SWAR-32 lanes so `ADD.L`/`SUB.L` updates 2 neurons per instruction.
  - **Rematched Lanes & Sparse Group Readout (`mac/nnue_lanes.py`, `mac/nnue_readout.inc`):** Paired output lanes are rematched and arranged in sparse groups of 12 with dual-tile pointer stepping and silent-half skipping over interleaved RAM-LUTs (`0(%a1, %d0.w)` / `2(%a1, %d0.w)` with 0 extra cycles).
  - **512 KB Eval Cache (`g_eval_tt`, 131,072 entries)** + shared evaluation entry/replay paths and incremental edge/capture accelerators allocated from remaining 4 MB heap after the 1 MiB TT.
  - **Boot-time Floppy Compression (`mac/crt_inflate.c`, `mac/mac_rsrc.py`, `tuner/export_nnue_kpk.py`, `tuner/compress_book.py`):** Raw DEFLATE compression of the `CODE 2` resource, Canonical Huffman L0 weights, shared-row KPK bitbase, and compressed 5,100-entry opening book fit the full engine + System 6.0.8 on an 800 KB floppy with **5,120 bytes** free.
- **MC68000 Assembly Search & MoveGen (`engine/search.c`, `engine/board.c`, `engine/movegen.c`, `mac/core68k.S`, `mac/ab_entry.S`, `mac/m68k_hot.S`):**
  - `0x80` sentinel-padded 0x88 board, native 0x88 16-bit `HMove`, unity build (`engine/engine_unity.c`), and full MC68000 assembly hot search core (`core68k.S`), alpha-beta entry (`ab_entry.S`), and low-level move/NNUE/eval kernels (`m68k_hot.S`).
  - Iterative Deepening, Aspiration Windows, PVS, Staged MoveGen with pre-DNF special-quiet extraction and in-place 3-way Dutch National Flag quiet partitioning, continuation history, main-search correction history, singular extensions, parent-only QSearch shortcut (`Q_MARGIN=31`), tuned relaxed futility/pruning rules (`C3=3`), score-trend dynamic time management, and a **1,024 KB** 2-way bucket transposition table.
- **Connected GM Opening Book (`engine/book.c`, `engine/book_data.h`):**
  - **5,100-entry** verified connected opening tree (`Best`/`Var`/`Off` modes, compressed on floppy and decoded to RAM at boot).
- **Classic Mac OS App (`mac/main_mac.c`, `mac/heracles.r`):**
  - 512×342 1-bit monochrome board with native 1:1 `28×28` classic Staunton piece sprites (white interior highlights on Black pieces and 1px white halos on dark squares), crisp `7×9` `A–H`/`1–8` coordinates inside a double-line frame, live Depth/Score/Nodes/NPS/Clock telemetry, `New Game`, `Move Now`, `Flip Brd`, `Time +/-` (`1/3/5/15/30s/mv`, `Game/15m`, `40/2hr` cyclic tournament clock), `Book` (`Cmd-B`), optional **`Ponder`** (`Cmd-P`, **OFF** by default and always disabled in mailbox evaluations), `Cmd-.` abort, `Cmd-Q` exit to Finder, `+48 KB` stack, `LMGetTicks()` zero-trap timing, and RAM mailbox for automated headless testing.

---

## Transferring to Your Real 1987 Mac Plus (via Mac LC III)

Released artifacts in [`heracles/releases/3.6/`](releases/3.6/):
- **`Heracles-3.6.dc42`** (819,284 bytes) — **Self-booting 800 KB minimal System 6.0.8 + Heracles 3.6** in Apple Disk Copy 4.2 format (recommended for writing on the LC III; data checksum `0xF8E2C6F9`, **5,120 bytes** free on HFS volume)
- **`Heracles-3.6.dsk`** (819,200 bytes) — Raw 800 KB HFS image with the same contents
- **`Heracles-3.6-source.tar.gz`** — Standalone `engine/` and `mac/` source snapshot
- **`uci`** / **`probe`** — Linux x86-64 UCI engine and bit-exact replay oracle

### Steps (Linux -> 1.44 MB Floppy -> Mac LC III -> 800 KB Floppy -> Mac Plus)
1. Copy `heracles/releases/3.6/Heracles-3.6.dc42` onto a standard **1.44 MB DOS/FAT floppy** (ensure Disk Copy 4.2 is available on the LC III).
2. Insert the 1.44 MB floppy into the **Mac LC III** (with PC Exchange / Apple File Exchange) and copy `Heracles-3.6.dc42` to the LC III's hard drive.
3. Launch **Disk Copy 4.2** on the LC III, select **Load Image File...** -> `Heracles-3.6.dc42`, then click **Make a Copy** and insert your blank **800 KB DD floppy**.
4. Eject and insert the 800 KB floppy into your **4 MB Macintosh Plus** and power on:
   - System 6.0.8 boots automatically and auto-launches **Heracles 3.6**.
   - Click pieces to move, click **Move Now** (`Cmd-M`) to have Heracles play immediately, click **Book** (`Cmd-B`) to cycle Book Mode (`Best` / `Var` / `Off`), click **Ponder** (`Cmd-P`) to toggle thinking on your turn (off by default), click **Time +/-** (or use the `Engine` menu) to choose `1/3/5/15/30 sec/mv`, `Game / 15 min`, or `40 / 2 hr (Tourn.)`, press **`Cmd-.`** to interrupt a search, or **`Cmd-Q`** to quit cleanly back to Finder.

---

## Building & Testing

[Windows / PowerShell instructions](../docs/WINDOWS.md). On either platform, `make -j4 check` from the repository root checks the host engine, replay probe and Max Plus without a Macintosh ROM. For the Linux guest tests below, set `MAXPLUS_ROM` to your 128 KiB Macintosh Plus ROM or place `vMac.ROM` in the repository root.

```bash
# 1. Host x86-64 UCI build, probe and Max Plus
make -j4 host
make -C heracles/engine perft

# 2. Retro68 via Podman; optionally supply SYS6_BASE=/path/to/sys6_800k.img
make mac

# 3. 68000 benchmark & Perft on Max Plus
python3 heracles/match/bench_68k.py heracles/releases/3.6/Heracles-3.6.dsk

# 4. Real-68000 head-to-head match (comparing two 800 KB floppy builds)
python3 heracles/match/sprt.py \
    --base heracles/releases/3.5/Heracles-3.5.dsk --test heracles/releases/3.6/Heracles-3.6.dsk \
    --tc 60+1 --max-games 400 --workers 3 --no-sprt
```

---

## Historical Records (Heracles 3.1 / 3.2 Anchor & Direct Match Tables)

*FIDE figures here are on the older scale; see [`rating/README.md`](rating/README.md).* *The tables below preserve the earlier 48-game 40/2 gauntlets and direct 3.0–3.2 self-play matches for reference.*

### Per-Opponent Results — Heracles 3.2 (48 Scored 40/2 Games: `+32 =2 -14`, 68.8%, 2356 FIDE)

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

Because gaps between machines are wider than gaps against people (and dedicated 14 MHz ARM2 / 36 MHz 68030 anchors search 20–50× more nodes/sec), direct real-68000 matches on identical 7.83 MHz Mac Plus hardware isolate pure engine-vs-engine Elo gains:

| Matchup | Time Control | Games | W–D–L | Score | Elo (95% CI) | LLR | 68k NPS |
|---|---|---:|:---:|---:|---|---:|---|
| **`v3.2` vs `v3.1`** (`v3.1_800k.dsk`) | `60+1s` | 1,220 | `486–304–430` | **52.3%** | **`+16.0 ± 16.9`** (paired 95% CI `+1.0 to +31.0`) | `+1.60` | `624 → 640` |
| **`v3.1` vs `FE` baseline** (`FE_800k.dsk`) | `1800+30s` | 300 | `112–123–65` | **57.8%** | **`+54.9 ± 30.4`** | `+3.87` | `504 → 500` |
| **`v3.1` vs `v3.0`** (`v3.0_800k.dsk`) | `1800+30s` | 200 | `78–74–48` | **57.5%** | **`+52.5 ± 38.6`** | `+2.27` | `502 → 496` |
| **`v3.1` vs `v3.0`** (`v3.0_800k.dsk`) | `360+6s` | 300 | `126–71–103` | **53.8%** | **`+26.7 ± 34.5`** | `+1.08` | `547 → 541` |
| **`v3.1` vs `v2.0`** (`v2.0_800k.dsk`) | `1800+30s` | 100 | `67–16–17` | **75.0%** | **`+190.8 ± 71.5`** | `+4.48` | `468 → 483` |
| `v3.0` vs `v2.0` (`v2.0_800k.dsk`) | `1800+30s` | 100 | `75–7–18` | **78.5%** | `+225.0 ± 81.3` | `+5.02` | `468 → 493` |

*(For the post-3.2 research milestones — `SprintAD` architecture trials, discovery experiments, recursive review, and soft-boundary superoptimization — see [`trials/README.md`](trials/README.md), [`discovery/README.md`](discovery/README.md), [`soft/README.md`](soft/README.md), and [`reports/`](../reports/).)*
