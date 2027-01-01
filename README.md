# Heracles: Grandmaster-Strength 68K-NNUE Chess Engine for the Macintosh Plus

<p align="center">
  <img src="docs/heracles-3.6-screenshot.png" alt="Heracles 3.6 running on a Macintosh Plus (512×342 1-bit monochrome)" width="512" height="342" />
</p>

**Heracles** is a two-part project whose goal is to build the strongest possible chess engine that runs natively on a **1986/1987 Apple Macintosh Plus** (7.8336 MHz Motorola MC68000, 4 MB RAM, boots from an 800 KB floppy disk):

* **Part 1: Max Plus:** A custom high-speed headless Macintosh Plus emulator (`src/`, `third_party/`) reaching **~3,084× real time** on one core (**~16,692×** across 6 cores) to power automated 68000 testing and thousands of tournament games.
* **Part 2: Heracles (`heracles/`):** A from-scratch C + hand-written MC68000 assembly neural-network (**68K-NNUE**) chess engine built with Retro68.

The latest release, **[Heracles 3.6](heracles/releases/README.md)**, scores **87.04% (+330.9 [+316.5, +346.2] self-play Elo)** over **Heracles 3.3** across **2,400 cyclic 40/2 games** on the emulated Macintosh Plus ([match record](heracles/review/measurement/v35/speed/final33/plan.md)). In 200 timed games against engines from the CCRL 40/15 list it rates **2697 ± 20 CCRL**, which corresponds to about **2626 ± 60 on today's FIDE scale** ([method and evidence](heracles/rating/README.md)). It runs at **890.17 68000 counts/s**, fitting on a self-booting 800 KB System 6.0.8 floppy with 5,120 bytes free.

| Release | Key Milestone | FIDE today (est.) | FIDE 1986 (est.) |
|---|---|---:|---:|
| Chessmaster 2000 (1986) | Contemporary Mac Plus L6 reference | not estimated | 1934 |
| Heracles 1.0 → 2.0 | Hand-crafted eval + 68000 asm search/movegen | ~2005 → 2155 | ~2250 → 2350 |
| Heracles 3.0 → 3.2 | `(768→48)×2` 68K-NNUE, `NE_PAIR_Q128` LUT, 68000 search speedups | ~2200 → 2280 / 2225 | ~2385 → 2440 / 2400 |
| Heracles 3.3 | K90T8 readout + ALPHARED1; 361 games against vintage machines, 160 against CCRL engines (2312 ± 22) | **2366 ± 57** | 2499 ± 43 |
| Heracles 3.4 | `(768→112)×2` wide H112 NNUE, CORR/CONTH/SE (+94.8 vs 3.3) | ~2440 | ~2550 |
| Heracles 3.5 | Tempo bias, SPSA retune, 1 MiB TT + 512 KiB EC + D37-R4 bank, DEFLATE loader (+164.4 vs 3.3) | ~2495 | ~2590 |
| **Heracles 3.6 (final)** | Full 68000 asm search core (`core68k.S`), `x1` H112 net, tuned relaxed search (**890.17 counts/s**, +330.9 vs 3.3) | **2626 ± 60** | **2681 ± 48** |

Mac Plus, 40 moves in 2 hours, for play with pondering; only 3.6 can ponder (off by default), and without it the figures are about 35 to 45 points lower. ± is one standard deviation. FIDE ratings have drifted since 1986, the year of the Mac Plus and Chessmaster 2000, so the same strength has a lower number today. No version has played FIDE-rated people; the figures are converted from games against machines and from move quality. Until 30 December 2026 this table used an older scale (3.3 at 2,457, 3.6 at 2,597); [why it changed](heracles/rating/README.md#why-the-old-method-was-replaced).

* **Ready-to-boot disk images & source archives:** [`heracles/releases/`](heracles/releases/README.md) (`Heracles-3.6.dsk`, `Heracles-3.6.dc42`, `Heracles-3.6-source.tar.gz`, Linux `uci`)
* **New architecture research:** [Chess from first principles on the Macintosh Plus](research/README.md) · [Play against Heracles 3.6 Simple](research/simple/README.md)
* **Windows builds and experiments:** [PowerShell setup, tests, self-play and Retro68](docs/WINDOWS.md)
* **Engine details, Mac Plus transfer & build instructions:** [`heracles/README.md`](heracles/README.md)
* **Macintosh Plus & Macintosh II emulator verification:** [`research_notes/mac_compatibility/README.md`](research_notes/mac_compatibility/README.md)

---

## Max Plus (High-Speed Headless Macintosh Plus Emulator)

### Overview

**Max Plus** is a custom thin headless wrapper around an x86-64 JIT 68000 core (with a selectable exact 68000 interpreter for verification and fallback). It was designed to be the fastest headless Macintosh Plus ever built, to support rapid testing of Heracles.

Rather than optimizing an existing GUI/interpreter emulator like Mini vMac (which is bottlenecked by its C switch-based `MINEM68K` interpreter at ~50× real time on compute-bound workloads and lacks save-state support), Max Plus targets a minimal, zero-GUI Mac Plus implementation with:

* Flat memory windows mapped directly to the Mac Plus 24-bit address space (4 MB RAM + 128 KB ROM) using native x86-64 `movbe`.
* An event-driven hardware scheduler (waking only on actual VBL/RTC/VIA timer events rather than fixed sub-ticks).
* An optimizing x86-64 JIT (informed by prior 68k JIT work in `/home/corban/chessmaster/tools/m68k_jit/`), including Mac-specific fast paths such as `0xAxxx` A-line Toolbox traps.
* First-class headless testing primitives, including deterministic stepping and sub-millisecond in-memory save-states.

## Target Hardware

* **Model:** Apple Macintosh Plus (1986)
* **CPU:** Motorola MC68000 @ **7.8336 MHz** (24-bit address bus)
* **RAM:** **4 MB** (`0x000000–0x3FFFFF`)
* **ROM:** **128 KB** Mac Plus ROM (`0x400000–0x41FFFF`, overlaid at `0x000000` at reset)
* **Peripherals:** 6522 VIA (VBL, 1 Hz clock, T1/T2 timers, RTC/PRAM, keyboard), 8530 SCC (mouse quadrature, serial), 512×342 1-bit monochrome framebuffer, disk storage (`.Sony` high-level driver initially; IWM/SCSI if required), audio stubbed headlessly.

## Performance Results (Host: AMD Ryzen 5 4600H, Zen 2 @ 4.0 GHz)

| Milestone / Reference | Compute-Bound Speed (CM2000 L12) | Idle / Desktop Speed | Accuracy / Parity |
|---|---:|---:|---|
| Stock MAME `macplus` | ~6–7× | ~9× | Hardware reference oracle |
| Headless Mini vMac 37.03 | ~50–84× | ~170× | Interpreter ceiling (`MINEM68K`) |
| **Max Plus Phase 0 (`--core interp`)** | **~110×** | **~130×** | Exact 68000 oracle (`MINEM68K`) |
| **Max Plus Tier 1 (`--core jit`, default)** | **~2,214×** (1 core) | **~2,254×** (1 core) | **100% bit-identical** to `interp`; 1M+ fuzzer cases, 0 bugs |
| **Max Plus Tier 2 (`--core jit --fast`)** | **~3,084×** (1 core) | **~10,171×** (1 core) | **100% (20/20)** CM2000 move agreement vs Tier 1; bit-identical 54k-tick CRCs |
| **Max Plus Tier 2 (6 cores parallel, `--fast`)** | **~16,692×** aggregate | **~47,519×** aggregate | All 6 workers identical CRCs (3 hrs emulated in 0.68s wall) |

*(With `--fast --clock-scale 0.95`, Max Plus calibrates within **1.4%** of real-hardware MAME `macplus` think times (`0.986×` ratio) and achieves **18/20 (90%)** full-line Chessmaster 2000 move agreement vs MAME: higher than Mini vMac's 13/20: while running ~450× faster than MAME.)*

## Quick Start

From the repository root, `make -j4 host` builds Max Plus, the Heracles 3.6 UCI engine and the 1 MiB replay probe. `make -j4 check` also runs the host tests with Python 3, including the interpreter/JIT comparison on a synthetic ROM and all 11,972 recorded C searches. These checks work on x86-64 Linux and [native Windows with MinGW-w64](docs/WINDOWS.md).

The optional Chessmaster benchmarks below require a 128 KiB Macintosh Plus ROM (`MAXPLUS_ROM`) and a Chessmaster 2000 System 6 disk (`CM2000_DISK`). You can also put the files in the repository root as `vMac.ROM` and `game.dc42`.

```bash
make -j4

# Tier 1 (exact to --core interp):
python3 tests/bench_macplus.py --cores interp,jit --ticks 3600

# Tier 2 (--fast: ~3,080x compute / ~10,170x idle):
python3 tests/bench_macplus.py --cores jit --ticks 54000 --extra-args="--fast"

# Chessmaster 2000 move agreement & timing harness (vs Tier 1, Mini vMac, or MAME):
python3 tests/check_cm2000_accuracy.py --extra "fast:--fast"
```

### Optional Tier 2 Flags (Strict Tier 1 Is Default)
- `--relax-slice`: Check `icount <= 0` instead of per-block worst-case slack; eliminates all `MINEM68K` slice-end tail exits and enables macro-fused self-loop backedges.
- `--no-align-check`: Omit 68000 odd-address checks on flat RAM/ROM and hoist word/long `EA_D8IX` loads.
- `--fast-smc`: Omit inline RAM-store `dirty[]` probes (code invalidation handled via `.Sony` + OS trap hooks); shrinks hot code cache ~8× (~200 KB).
- `--idle-skip`: Streak-aware fast-forwarding of Mac OS `GetNextEvent`/`WaitNextEvent` idle loops (~10,000× idle while preserving VBL ticks, cursor blink, and instant input wakeup).
- `--hle`: Native `_BlockMove` (`0xA02E`/`0xA22E`) Toolbox acceleration with selective SMC invalidation.
- `--static-cycles`: Opt-in static average cycle costs for variable-cost `MUL`/`SHIFT`/`BIT`/`SCC` (excluded from `--fast` to preserve exact search timing).
- `--clock-scale <F>`: Scale effective CPU cycles/tick (e.g. `0.95` to match MAME `macplus` video-DMA contention).
- `--fast`: Preset enabling `--relax-slice --no-align-check --fast-smc --idle-skip --hle`.

## Documentation & Reports Index

### Engine & Releases
* [`heracles/README.md`](heracles/README.md): Heracles 3.6 architecture, strength progression, real Mac Plus transfer, and build/test commands.
* [`heracles/releases/README.md`](heracles/releases/README.md): Released disk images (1.0–3.6), source archives, checksums, and build provenance.
* [`research_notes/mac_compatibility/README.md`](research_notes/mac_compatibility/README.md): Boot, mouse play, and engine checks on MAME and Mini vMac (Macintosh Plus & II).

### Research Reports
* [`reports/Heracles final architecture push.md`](reports/Heracles%20final%20architecture%20push.md): Architecture evaluation and headroom study.
* [`reports/Heracles architecture trials.md`](reports/Heracles%20architecture%20trials.md): Controlled architecture trial results.
* [`reports/Superoptimizing Heracles for tournament play.md`](reports/Superoptimizing%20Heracles%20for%20tournament%20play.md): Coupled superoptimization agenda.
* [`reports/Superoptimization after Heracles 3.5.md`](reports/Superoptimization%20after%20Heracles%203.5.md): Where superoptimization still helps after 3.5.
* [`reports/Heracles on the Pentium Pro.md`](reports/Heracles%20on%20the%20Pentium%20Pro.md): Scaling estimate for Heracles 3.6 on a Pentium Pro.
* [`reports/Carlini against humans in 1996.md`](reports/Carlini%20against%20humans%20in%201996.md): Historical rating-scale comparison.

### Max Plus & Project Records
* [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): Max Plus hardware model, CPU/JIT design, event scheduler, and headless control interface.
* [`docs/PERFORMANCE_AND_ACCURACY.md`](docs/PERFORMANCE_AND_ACCURACY.md): Max Plus ultimate goal derivation, Tier 1 (exact) vs. Tier 2 (relaxed/calibrated) accuracy modes, and verification gates.
* [`docs/ROADMAP.md`](docs/ROADMAP.md): Phased Max Plus implementation plan from bootable exact oracle to peak JIT performance.
* [`docs/FUTURE_EXPERIMENTS.md`](docs/FUTURE_EXPERIMENTS.md): Ideas for potential future Max Plus performance and architecture experiments.
* [`docs/FUTURE_IDEAS.md`](docs/FUTURE_IDEAS.md): Historical tracker of project-wide ideas (closed at Heracles 3.6).
* [`docs/TRIED_IDEAS.md`](docs/TRIED_IDEAS.md): Experiment record for Heracles and Max Plus, including failures and inconclusive results.
* [`docs/ARCHIVED_BRANCHES.md`](docs/ARCHIVED_BRANCHES.md): Summary of findings from the archived research branches (`approx/v3.2`, `method/m1`, `review/search-ideas`).
