# Max Plus — Future Performance & Architecture Experiments

> For project-wide proposals, see [Future Ideas](FUTURE_IDEAS.md).
> For past trials and their outcomes, see [Tried Ideas](TRIED_IDEAS.md).

This document captures concrete, profile-grounded ideas for pushing **Max Plus** (the thin headless Macintosh Plus 4 MB emulator built in Part 1 for **Heracles**) even further beyond its current verified baseline (**~2,214× compute / ~2,254× idle** at strict Tier 1; **~3,084× compute / ~10,171× idle** single-core and **~16,692× compute / ~47,519× idle** across 6 cores with `--fast`).

---

## 1. Pushing Pure Compute Beyond 3,084× → 4,000×+ (JIT Codegen)

At `3,084×` real time on 4.0 GHz Zen 2, Max Plus averages **<2.0 host cycles per 68000 instruction**, with ~85% of time in translated blocks (`hot_used ≈ 202 KB`), <1% in cold paths/stubs, and ~14% in host C / VBL callbacks. The top remaining JIT levers are:

1. **Global `A5` Pinning (Mac OS ABI Optimization)**
   - Classic Mac OS 68000 apps treat `A5` ("A5 World") as a virtually constant global/jump-table pointer across the entire process lifetime.
   - Pinning `A5` in a dedicated host register across blocks (just like `A7` in `RBP`), or carrying `A5` live across direct branch edges, eliminates per-block `A5` preloads and allows `A5` entry-guard checks to be hoisted once per slice (invalidated only if an instruction writes `A5`).

2. **`r14`-Pre-Biased Hoisted Pointers for `EA_D8IX` Table Lookups**
   - Hot loops like Chessmaster's `00022a80` (~15% of total compute) execute repeated `(An, Dm.W)` indexed loads (`A1`, `A2`, `A3`).
   - Currently each lookup does `movsx edx, r_idx; lea esi, [r_base + rdx]; movsx dst, byte [r14 + rsi]` (3 insns, 2-step address chain).
   - Pre-computing `r_host_ptr = r14 + An` once at loop entry collapses each lookup to `movsx edx, r_idx; movsx dst, byte [r_host_ptr + rdx]` (2 insns, 1 address uop).

3. **Loop-Carried Scalar Promotion (Eliminating Store-to-Load Forwarding Stalls)**
   - In `00022a80`, `-3938(A5)` is decremented, stored to RAM, and immediately reloaded on the next iteration — hitting Zen 2's ~4–5 cycle store-to-load forwarding latency every trip.
   - Promoting a loop-invariant `d16(An)` slot into a host register across self-loop iterations (when no potentially aliasing store exists in the loop body) and writing back on loop exit removes both the memory traffic and forwarding stall.

4. **Eliminating 16-Bit Partial-Register Dependencies on Zen 2**
   - 68000 C compilers emit heavy `.W` (16-bit) arithmetic (`MOVE.B -> EXT.W -> CMP.W`). On x86-64, 16-bit writes (`movsx r8w, byte [...]`) preserve bits `31..16`, creating false dependencies on prior values and adding `0x66` operand-size prefixes.
   - Adding a lightweight upper-16-bit liveness pass so `.W` instructions whose upper word is dead emit clean 32-bit `movsx r8d` / `cmp r8d` operations avoids false stalls and shrinks encoding size.

5. **Superblock / Trace Compilation Across Hot Calls & Branches**
   - `00021c8a -> 00022a6c -> 00022a80` accounts for >20% of Chessmaster compute, crossing multiple block boundaries with repeated prologue/epilogue RC flushes and entry guards.
   - Extending leaf `BSR`/`JSR` inlining to 1-branch / multi-level hot callees and chaining hot taken `Bcc` traces would eliminate cross-block register-cache reloads and redundant guards.

6. **Inline Remaining Cold Math/String Opcodes (`DIVU.W`, `DIVS.W`, `CMPM`)**
   - `CMPM.L (A0)+,(A1)+` and `DIVS.W` are the top non-trap fallbacks during compute. Small win on Chessmaster (~0.5%), larger win on division- or string-heavy Mac Plus applications.

---

## 2. Cutting the ~14% Host / VBL / MMIO Overhead

7. **Direct JIT-Side VBL Interrupt Entry (Bypassing `MINEM68K`)**
   - Currently every 60.15 Hz VBL exits `m68k_jit_run`, copies 16 regs + PC + CCR back into `MINEM68K`, takes the Level-1 IRQ in C, and immediately re-enters `jit_hook_fn`.
   - Handling standard IPL-1/2 exception entry directly on `m68k_jit_state_t` (pushing `SR`/`PC`, updating `sr_hi` intmask, jumping to vector `0x64`/`0x68`) eliminates ~200k+ register-copy round-trips per 30 emulated minutes.

8. **Fast-Path Non-Timer VIA MMIO (`cb_rd8`/`cb_wr8`)**
   - Reads/writes to VIA `IFR`, `IER`, Port A, and Port B do not depend on `macplus_now_cycles()`. Skipping `jb_enter()`/`jb_leave()` (and `CM_jit_must_look()` when `ipl_byte` didn't change) on non-timer VIA registers removes most of the overhead on ~700k VIA callbacks per 30 minutes.

9. **Optional Coalesced VBL Mode (Tier 2 `--batch-vbl N`)**
   - For compute-heavy workloads that only poll `Ticks` (`$016A`) coarsely, firing VBL interrupts every `N` ticks (e.g. `N = 2..4`, advancing `Ticks` accordingly) could reclaim ~8–10% of compute wall time (~`3,300×–3,500×`), trading sub-frame VBL granularity.

---

## 3. Pushing Idle Speed from 10,000× → 100,000×–500,000×+

10. **Multi-Tick Idle Fast-Forwarding (`--idle-skip-multi`)**
    - Current `--idle-skip` runs the VBL ISR + 1 `GetNextEvent` on *every* 1/60s tick (~9 µs/tick → `10,171×`).
    - When `idle_streak >= 4`, `EventQueue.qHead == 0`, no host input is pending, and no VIA T1/T2 or keyboard timers are armed, advancing `total_cycles` directly across `K` ticks (updating `Ticks` `$016A` and RTC `Time` `$020C`, waking the guest CPU every ~15–30 ticks for cursor blink/clock redraws or immediately on host input) could reach **`100,000×–500,000×+`** idle throughput.

---

## 4. Accuracy, Tier 1 Speed & Part 2 Integration Ideas

11. **Hybrid `mprotect(PROT_READ)` SMC for Faster Strict Tier 1**
    - Protecting pure-code 4 KB RAM pages with `mprotect(PROT_READ)` and falling back to inline `dirty[]` probes only on mixed code+data pages (e.g. low-mem page 0) could bring strict **Tier 1** close to `--fast-smc` speeds (`~2,500×`) with zero loss of SMC soundness.

12. **PGO + LTO Build (`-flto`, `-fprofile-generate`/`-fprofile-use`)**
    - Easy 2–5% uplift on JIT compilation, scheduler, and MMIO paths with zero code complexity.

13. **Exact Mac Plus Video-DMA Contention Model (Optional `--macplus-dma`)**
    - Instead of a global `--clock-scale 0.95` approximation, model scanline active-window RAM wait states directly (or weight RAM-access cycles vs ROM/register cycles) if Part 2 ever needs tighter cycle alignment with real Mac Plus hardware across diverse workloads.

14. **Thread-Safe In-Process Library (`libmaxplus`) for Heracles (Part 2)**
    - Currently `MINEM68K` uses process-global `V_regs`, so multi-core scaling runs separate OS processes (`16,692×` across 6 processes).
    - Encapsulating `MINEM68K`'s `V_regs` into an explicit per-instance struct would enable true in-process multi-threading, zero-IPC control, and instant copy-on-write / shared-memory snapshots inside Heracles.
