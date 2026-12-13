# Max Plus Development Roadmap (Part 1 of Heracles)

## Phase 0 — Bootable Exact Oracle (DONE)
**Status:** Complete and verified (`0e2961f`). Boots real Mac Plus 128 KB ROM (`vMac.ROM`) into System 6 + Chessmaster 2000 deterministically.

* Implemented 4 MB RAM / 128 KB ROM memory map with VIA overlay switch (`src/macplus.c`).
* Implemented 6522 VIA (`src/via.c`), RTC/256-byte XPRAM (`src/rtc.c`), M0110 keyboard MCU (`src/kbd.c`), minimal 8530 SCC (`src/scc.c`), IWM boot-init stub, and high-level `.Sony` disk driver supporting raw `.dsk` and DiskCopy 4.2 `.dc42` images (`src/sony.c`).
* Implemented event-driven scheduler, headless `--ctl` protocol, PBM framebuffer snapshots, and **instant in-memory save-states** (`SAVE`/`LOAD` restore in **~0.36–0.60 ms**, bit-identical determinism verified).
* **Measured:** `~107×` compute-bound (Chessmaster 2000 Level 12 deep search), `~123×` idle.

## Phase 1 — MVP x86-64 JIT & Parity Gate (DONE)
**Status:** Complete and verified. Bit-identical framebuffers against `--core interp` on both 60s idle (`6D040E5B`) and 60s sustained compute-bound search (`02F676EB`).

* Integrated `third_party/m68k_jit/` targeting flat 4 MB RAM (`win[0]`) + 128 KB ROM (`win[1]`).
* Upgraded SMC tracking from 4 KB pages to 16-byte lines (`dirty16` with sound `[from-3, to)` marking) + exact 2-byte-word bitmap filter (`code_bmp`), cutting `smc_flushes` from `332` to `3` and lifting compute-bound speed from `238×` → **`318×`** (**6.4× faster than headless Mini vMac**).

## Phase 2 — Peak Tier 1 Exact JIT Optimization Push (DONE)
**Status:** Complete and verified (`9cba540`, further improved in Tier 2 commit). Reached **`2,254×` IDLE / `2,214×` COMPUTE** (1 core, 100% bit-identical to `--core interp` across 3,600t/18,000t/54,000t, **1,000,000+ differential fuzzer cases with 0 JIT bugs**, and `JIT_TEST_HOT_KB=64` cache-thrash verified).

* Inlined 68000 Supervisor `0xAxxx` A-line traps, `SR`/`CCR` ops (256-byte `ah_to_nzc` LUT), and format-0 `RTE`.
* Pinned `A7` in `RBP`, 5–7 slot per-block register cache (`R8–R11, R13`, plus `R12`/`RBP` in eligible blocks), RC-preserving bulk `MOVEM`, dead entry-load elision, and 1-level 24-bit flat jump table.
* Contiguous 4 MB RAM + 128 KB ROM allocation for single-check unified reads, direct `movsx`/`movbe` loads into cached regs, and direct VIA MMIO fast path.
* Entry-guard hoisting for loop-invariant & multi-access `An` (including `LEA d16(An), Am` aliases) and `A7` stack frames (including `LINK`) with dedicated `j->slow` fallback region keeping `j->hot` dense in L1i.
* Hot self-loop backedges, intra-block diamond merges, leaf `BSR`/`JSR` inlining with proven-stack `RTS` elision, `MOVE+EXT` (2- and 3-insn) fusion, `BTST #imm + BEQ/BNE` fusion with deferred `MOVE` flags, and `M68K_JIT_MAXINSN = 64`.
* L1d-resident 2-level SMC (`dirty` + inline `code_bmp`), `.Sony` selective invalidation, per-block `cyc_decode` slack, and residual tail filter.

## Phase 3 — Tier 2 Optional Speed Push, Calibration & Hardening (DONE)
**Status:** Complete and verified. Smashed the **`2,500×` Ultimate Goal** — reaching **`3,084×` COMPUTE / `10,171×` IDLE** on 1 core (<2.0 host cycles / 68k insn!) and **`16,692×` COMPUTE / `47,519×` IDLE** across 6 parallel workers.

* Independently toggleable Tier 2 flags (`--relax-slice`, `--no-align-check`, `--fast-smc`, `--idle-skip`, `--hle`, `--static-cycles`, `--clock-scale <F>`, and `--fast` preset), keeping strict Tier 1 exact mode as default.
* **Accuracy verification (`tests/check_cm2000_accuracy.py`, 20-ply Chessmaster 2000 suite):**
  * `--fast` vs Tier 1: **20/20 (100.0%)** move agreement, `1.000` think-time ratio, bit-identical 54,000t IDLE (`6D040E5B`) & COMPUTE (`D5849E47`) CRCs.
  * `--fast --clock-scale 0.95` vs real-hardware **MAME `macplus`**: **18/20 (90.0%)** full-line move agreement (only 2 diffs are a pure move-order transposition reaching the same board) and `0.986×` think-time ratio (within 1.4% of MAME; closer to MAME than Mini vMac's 13/20 & `1.243×`).
* Ready for Part 2 automated Mac Plus software testing.
