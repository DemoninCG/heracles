# Heracles — High-Speed Headless Macintosh Plus Emulator

## Overview

**Heracles** is a two-part project. **Part 1** (the current focus) has a single objective:

> Build the **fastest possible accurate headless emulator for the Macintosh Plus (4 MB RAM)** on x86-64 Linux, designed for automated testing of Mac Plus software in Part 2.

## Chosen Approach

**Custom thin headless wrapper around an x86-64 JIT 68000 core** (with a selectable exact 68000 interpreter for verification and fallback).

Rather than optimizing an existing GUI/interpreter emulator like Mini vMac (which is bottlenecked by its C switch-based `MINEM68K` interpreter at ~50× real time on compute-bound workloads and lacks save-state support), Heracles targets a minimal, zero-GUI Mac Plus implementation with:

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

## Performance Targets & Current Status (Host: AMD Ryzen 5 4600H, Zen 2 @ 4.0 GHz)

| Milestone / Reference | Compute-Bound Speed (1 core) | Idle / Desktop Speed | Notes |
|---|---:|---:|---|
| Stock MAME `macplus` | — | ~9× | Reference oracle |
| Optimized MAME (`mame-macplus`) | — | ~20× | Reference oracle |
| Headless Mini vMac 37.03 | ~50× | ~170× | Interpreter ceiling (`MINEM68K`) |
| **Heracles Phase 0 (`--core interp`)** | **~107×** | **~123×** | Exact 68000 oracle, verified |
| **Heracles Phase 1 (`--core jit`, current)** | **~318×** | **~293×–648×** | Bit-identical to `interp`; pre-Phase-2 JIT |
| **Heracles Practical Target (Phase 2)** | **1,000×–1,500×** | **1,000×+** | A-line/SR fast paths, pinned `A7`, reg cache, per-site `RTS` |
| **Heracles Ultimate Goal** | **2,500×** | — | Theoretical single-core ceiling (~2.45 host cycles / 68k insn) |

## Quick Start

```bash
make -j4
python3 tests/bench_macplus.py --cores interp,jit --ticks 3600
```

## Documentation Index

* [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — Hardware model, CPU/JIT design, event scheduler, and headless control interface.
* [`docs/PERFORMANCE_AND_ACCURACY.md`](docs/PERFORMANCE_AND_ACCURACY.md) — Ultimate goal derivation, Tier 1 (exact) vs. Tier 2 (relaxed/calibrated) accuracy modes, and verification gates.
* [`docs/ROADMAP.md`](docs/ROADMAP.md) — Phased implementation plan from bootable exact oracle to peak JIT performance.
