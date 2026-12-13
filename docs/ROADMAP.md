# Heracles Development Roadmap (Part 1)

## Phase 0 — Bootable Exact Oracle (Interpreter + Mac Plus Hardware)
**Goal:** A clean, minimal headless Mac Plus (4 MB) that boots System/Finder deterministically using the exact 68000 interpreter.

* Implement core memory map (4 MB RAM, 128 KB ROM, VIA overlay switch).
* Implement 6522 VIA (60.15 Hz VBL, 1 Hz RTC/PRAM, T1/T2 timers, keyboard MCU protocol) and 8530 SCC (mouse quadrature, minimal serial).
* Implement event-driven scheduler and headless control loop (stepping, PEEK/POKE, keyboard/mouse injection, framebuffer PNG/raw dump).
* Implement high-level `.Sony` disk driver (ROM patch) to boot standard 400K/800K/HFS disk images.
* Implement in-memory save-state snapshot/restore and verify snapshot determinism.
* **Exit Gate:** Boots Mac Plus ROM + System to desktop deterministically; passes save-state determinism check; runs a compute-bound Mac Plus test program accurately.

## Phase 1 — MVP x86-64 JIT & Differential Fuzzing
**Goal:** Integrate an x86-64 basic-block JIT targeting the flat 4 MB RAM / 128 KB ROM windows, achieving >400×–600× real time with zero correctness regressions.

* Build/adapt the 68000 decoder, IR, backward flag-liveness pass, and x86-64 code emitter (`movbe` flat windows, direct block chaining, cold I/O & fallback stubs).
* Implement SMC invalidation for Mac OS `CODE` segment relocation (`code_dirty` page table or `mprotect` write-fault handler).
* Build standalone differential fuzzer (`jit_fuzz`) against the Phase 0 exact interpreter.
* **Exit Gate:** 0 mismatches over ≥2,000,000 random-block fuzz cases; boots Mac OS and matches Phase 0 exact oracle on test workloads.

## Phase 2 — Peak JIT Optimization Push (Target: 1,000×–1,500×+)
**Goal:** Push single-core compute-bound throughput past 1,000× real time and as close to the 2,500× ultimate goal as practical.

* Pin guest `A7` (SP) in `RBP` across slices.
* Add per-block guest register caching (`Dn`/`An` in `R8–R11`).
* Add per-site inline return-address cache for `RTS` and indirect `JMP`.
* Fast-path `0xAxxx` A-line Toolbox exception dispatch directly in JITted code.
* Eliminate unnecessary `Bcc` fallthrough flag spills; inline register-count shifts and common `MULU`/`MULS` paths.
* Profile hot guest workloads and evaluate `mprotect`-based zero-overhead SMC protection.
* **Exit Gate:** Every optimization gated behind a toggle, passes differential fuzzing with 0 mismatches, and shows verified speedup on the benchmark suite.

## Phase 3 — Accuracy Calibration, Optional Tier 2 Toggles & Hardening
**Goal:** Finalize calibration against MAME `macplus`, expose optional Tier 2 toggles, and prepare the headless API/harness for Part 2.

* Calibrate effective clock / RAM contention timing against MAME `macplus`.
* Implement optional, toggleable Tier 2 flags (relaxed slice boundaries, uncontended RAM + static clock scale, optional idle-loop fast-forwarding).
* Add optional IWM or NCR 5380 SCSI support only if required by Part 2's software.
* Document final benchmark numbers (1-core and 6-core throughput) and freeze the Part 1 interface for Part 2.
