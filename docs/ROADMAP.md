# Heracles Development Roadmap (Part 1)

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

## Phase 2 — Peak JIT Optimization Push (NEXT — Target: 1,000×–1,500×+)
**Goal:** Push single-core compute-bound throughput past 1,000× real time and as close to the 2,500× ultimate goal as practical, keeping 100% Tier 1 parity with `--core interp`.

Measured bottlenecks from `JIT_STATS=2` and `JIT_PROF=1` (in priority order):

1. **Fast-path Mac OS `0xAxxx` A-line traps + `SR` ops + `RTE` (99.3% of all fallbacks!):**
   * Profiling showed **~904k A-line traps** (`0xAxxx`, 77%), **~265k SR ops** (`40E7 MOVE.W SR,-(A7)`, `007C ORI.W #imm,SR`, `46DF MOVE.W (A7)+,SR`, 22%), and **~10k `RTE`** (`4E73`) causing ~195k JIT stops/C round-trips.
   * Since Mac Plus OS runs in Supervisor mode (`S=1, T=0`), inline Supervisor `0xAxxx` exception entry (push PC/SR, jump to vector `0x28`, charge 34 cycles), `MOVE.W SR,-(A7)`, `ORI.W #imm,SR`, `MOVE.W (A7)+,SR` (exiting to C only if an interrupt becomes unmasked), and format-0 `RTE` directly in `m68k_emit.c`.
2. **Eliminate hot non-code false-sharing on `dirty16` (causes ~7M–10M cold write calls on idle/low-mem):**
   * On `IDLE`, a hot Mac OS variable shares a 16-byte line with a translated instruction, dropping idle speed from `446×` → `293×` even without flushing.
   * Fix: either use a 2-byte/4-byte inline code bitmap (`code_bmp` tested directly, or split hot low-mem / check why `code_bmp` is hit on `IDLE`), or inline the `code_bmp` bit test in `Lsmc` without calling `cb_wr` on false hits!
3. **Pin guest `A7` (SP) in `RBP` across slices:**
   * `RBP` is already saved/restored in `enter`/`exit_common` and unused; pinning `A7` eliminates memory traffic on every `JSR`/`BSR`/`RTS`/`LINK`/`UNLK`/`PEA`/`MOVEM -(A7)` and A-line stack frame push.
4. **Per-block guest register cache (`Dn`/`An` in `R8–R10`):**
   * Keep the 1–2 hottest guest registers in host registers within each basic block.
5. **Per-site `RTS` inline dispatch / 1-entry return-address cache:**
   * Give each `RTS` site its own `jmp [rcx + rdx*8]` (or predicted target) to eliminate shared `j->dispatch` BTB mispredictions.
6. **Per-block `entry_slack`:**
   * Replace global `entry_slack = 162` (worst-case `DIVS (xxx).L`) with the actual decode cost of the block's static exit target(s) to cut `tail_exits` (~20k–40k) to near zero.
7. **Eliminate unnecessary `Bcc` fallthrough flag spills + inline register-count shifts (`LSL`/`LSR`/`ASR` `Dm, Dn`) and common `MULU`/`MULS` paths.**
8. **Run `third_party/m68k_jit/tests/` differential fuzzer (`jit_fuzz68`)** after each JIT change to verify 0 semantic regressions alongside `tests/bench_macplus.py`.

## Phase 3 — Accuracy Calibration, Optional Tier 2 Toggles & Hardening
**Goal:** Finalize calibration against MAME `macplus`, expose optional Tier 2 toggles, and prepare the headless API/harness for Part 2.

* Calibrate effective clock / RAM contention timing against MAME `macplus`.
* Implement optional, toggleable Tier 2 flags (relaxed slice boundaries, uncontended RAM + static clock scale, optional idle-loop fast-forwarding).
* Add optional IWM or NCR 5380 SCSI support only if required by Part 2's software.
* Document final benchmark numbers (1-core and 6-core throughput) and freeze the Part 1 interface for Part 2.
