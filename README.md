# Heracles — Part 1: Max Plus (High-Speed Headless Macintosh Plus Emulator)

## Overview

**Heracles** is a two-part project. **Part 1** (**Max Plus**) has a single objective:

> Build **Max Plus**, the **fastest possible accurate headless emulator for the Macintosh Plus (4 MB RAM)** on x86-64 Linux, designed to power automated Mac Plus software workflows in Part 2 (**Heracles**).

## Chosen Approach

**Custom thin headless wrapper around an x86-64 JIT 68000 core** (with a selectable exact 68000 interpreter for verification and fallback).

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

*(With `--fast --clock-scale 0.95`, Max Plus calibrates within **1.4%** of real-hardware MAME `macplus` think times (`0.986×` ratio) and achieves **18/20 (90%)** full-line Chessmaster 2000 move agreement vs MAME — higher than Mini vMac's 13/20 — while running ~450× faster than MAME.)*

## Quick Start

```bash
make -j4

# Tier 1 (exact, 100% bit-identical to --core interp):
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

## Documentation Index

* [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Hardware model, CPU/JIT design, event scheduler, and headless control interface.
* [`docs/PERFORMANCE_AND_ACCURACY.md`](docs/PERFORMANCE_AND_ACCURACY.md) — Ultimate goal derivation, Tier 1 (exact) vs. Tier 2 (relaxed/calibrated) accuracy modes, and verification gates.
* [`docs/ROADMAP.md`](docs/ROADMAP.md) — Phased implementation plan from bootable exact oracle to peak JIT performance.
* [`docs/FUTURE_EXPERIMENTS.md`](docs/FUTURE_EXPERIMENTS.md) — Ideas for potential future Max Plus performance and architecture experiments.
* [`docs/FUTURE_IDEAS.md`](docs/FUTURE_IDEAS.md) — Tracker for promising project-wide ideas.
* [`docs/TRIED_IDEAS.md`](docs/TRIED_IDEAS.md) — Experiment record for Heracles and Max Plus, including failures and inconclusive results.
