# Performance Budget, Ultimate Goal & Accuracy Tiers

## 1. Host Machine Profile

* **CPU:** AMD Ryzen 5 4600H (Zen 2, 6 cores / 12 threads, 4.0 GHz max boost)
* **Caches:** 32 KiB L1i + 32 KiB L1d per core, 512 KiB L2 per core, 8 MiB L3 shared
* **Key ISA features:** `movbe` (single-uop big-endian load/store), `bmi1`/`bmi2`, `popcnt`, 16 GPRs

## 2. Ultimate Goal Derivation

A real Macintosh Plus runs an MC68000 at **7.8336 MHz** (7,833,600 cycles/s). Typical compute-bound 68000 code averages **~12 cycles/instruction** (**~0.653 MIPS**; ~0.52 MIPS in RAM-contended Toolbox code, ~0.78 MIPS in tight register loops).

| Execution Rate (Guest MIPS) | Host Cycles / 68k Insn (@ 4.0 GHz) | Mac Plus Speed (at 12 cyc/insn) | Tier / Reference |
|---:|---:|---:|---|
| ~33 MIPS | ~120 | ~50× | Headless Mini vMac (`MINEM68K`, compute-bound) |
| ~540 MIPS | ~7.4 | ~825× | Pre-Phase-2 `tools/m68k_jit` baseline (scaled from `amsterd`) |
| ~850 MIPS | ~4.7 | ~1,300× | Pre-Phase-2 `tools/m68k_jit` peak (`dallas32` rate) |
| **~1,000 MIPS** | **~4.0** | **~1,530×** | **Max Plus Practical Target (Phase 2 JIT)** |
| **~1,630 MIPS** | **~2.45** | **~2,500×** | **Max Plus Ultimate Goal (Realistic Peak Ceiling)** |
| ~2,000–2,600 MIPS | ~1.5–2.0 | ~3,000×–4,000× | Pure-ALU theoretical ceiling (zero I/O or trap overhead) |

* **Ultimate Goal (1 core, compute-bound):** **2,500× real time** (~1.63 G guest insn/s).
* **Practical Target (1 core, compute-bound):** **1,000×–1,500× real time**.
* **Multi-core throughput (6 independent instances):** **~5,000×–8,000× aggregate real time** on this 6-core CPU.

---

## 3. Accuracy Tiers: Tier 1 (Strict) vs. Tier 2 (Relaxed / Calibrated)

Drawing from the lessons of the Chessmaster thin-wrapper project, Max Plus separates **exact verification accuracy (Tier 1)** from **optional relaxed-timing / HLE optimizations (Tier 2)** via explicit switches.

### Tier 1 — Exact / Reference Mode (Default for Bring-Up & Verification)
* Exact MC68000 instruction semantics and cycle tables.
* Exact slice-end boundaries (tail-exiting to the interpreter for the final instructions of a slice so interrupts fire on the exact instruction boundary).
* Exact device I/O cycle timestamps.
* Full SMC safety and 68000 address/exception behavior.
* **Purpose:** Guarantees deterministic, verifiable behavior against the exact interpreter oracle and MAME's `macplus` driver.

### Tier 2 — Relaxed / Statistically Calibrated Mode (Optional Speed Push)
Deviating from bit-exact emulator parity unlocks meaningful additional performance—estimated at **+30%–60% on pure compute-bound 68000 code** (and far more on I/O- or UI-heavy workloads):

| Tier 2 Relaxation | What It Changes | Estimated Compute Gain | Trade-Off / Risk |
|---|---|---:|---|
| **1. Uncontended RAM + Static Clock Scale** | Omits per-access scanline video-DMA wait states on RAM loads/stores; models average contention via a calibrated cycle multiplier (or fixed cycles/tick). | **+15%–30%** | Micro-timing differs from real bus-cycle interleaving; macro speed stays within ~1% once calibrated. |
| **2. Relaxed Slice Boundaries** | Replaces `cmp r15d, S; jle tail` with `test r15d, r15d; jle exit`, eliminating interpreter tail exits. | **+5%–15%** (higher if VIA timers fire rapidly) | Interrupts may fire up to 1 basic block (~50–150 cycles, <0.1% of a VBL frame) late. |
| **3. Omit Odd-Address Error Checks** | Assumes guest software does not rely on 68000 Address Error exceptions for odd word/long accesses. | **+5%–10%** | Unsafe only for software that intentionally triggers Address Errors (rare in Mac OS apps). |
| **4. Static Average Block Cycles** | Drops dynamic cycle deltas on variable-cost instructions (`MULU`/`MULS`, shifts, `DBcc`, not-taken `Bcc`). | **+5%–10%** | Small per-instruction timing drift; calibrated at macro level. |
| **5. High-Level `.Sony` Disk Driver** | Replaces low-level IWM GCR floppy emulation with ROM-patched direct image reads/writes. | **10×–100× on disk I/O** (0% on pure compute) | Disk load timing is instantaneous; won't run copy-protected raw GCR floppies. |
| **6. Idle-Loop / Toolbox HLE** | Fast-forwards `WaitNextEvent` idle loops to next VBL/event, or natively accelerates hot A-line traps (`BlockMove`, QuickDraw `BitBlt`). | **Workload-dependent** (0% on pure compute; **2×–10×+** on UI/idle-heavy software) | Alters exact cycle timing of accelerated Toolbox calls; must be gated per trap. |

**Policy:** Every Tier 2 optimization must be **independently toggleable** (CLI/env flag) and validated against Tier 1 on representative workloads before being enabled.

---

## 4. Verification & Benchmarking Gates

1. **Instruction / JIT Fuzzing Gate:** Differential fuzzing of random 68000 instruction blocks (single-insn, multi-insn, branches, loops, SMC, device I/O, short slices) against the exact interpreter — **0 mismatches** across millions of cases.
2. **OS Boot & Compatibility Gate:** Clean deterministic boot of Mac Plus 128 KB ROM + System/Finder to desktop, verified via framebuffer hash and keyboard/mouse interaction.
3. **Save-State Determinism Gate:** Boot → snapshot → run N ticks vs. restore snapshot → run N ticks produces bit-identical RAM, CPU, VIA/SCC, and framebuffer state.
4. **Reference Parity Gate (vs. MAME `macplus`):** Compare emulated timing and behavior on a standard Mac Plus compute workload against MAME (and Mini vMac as secondary check), verifying calibrated effective speed ratio within `1.00 ± 0.02`.
5. **Speed Benchmark Suite:** Measure user+sys CPU seconds and real-time multiplier on both an idle desktop workload and a sustained compute-bound Mac Plus workload (single-core and 6-core parallel).
