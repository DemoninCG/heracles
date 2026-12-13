# Heracles Architecture — Thin Headless Macintosh Plus (4 MB)

## 1. Design Principles

1. **Zero GUI / OS bloat:** No SDL, no windowing, no audio mixing, no host-side screen blitting or dirty-rect tracking. The 512×342 1-bit framebuffer is simply a 21,888-byte region of guest RAM inspected on demand.
2. **Dual-core verification:** Every hardware device and memory map runs identically under both an **exact 68000 interpreter** (oracle/fallback) and the **x86-64 JIT** (default). Any JIT optimization can be toggled and differentially fuzzed against the oracle.
3. **JIT-first memory layout:** The Mac Plus 24-bit address space is flat and clean once the boot ROM overlay clears, allowing 99.9%+ of guest memory accesses to resolve with a single bounds check and x86-64 `movbe`.
4. **Event-driven scheduling:** The CPU runs uninterrupted until the next scheduled hardware event (VBL, RTC, VIA timer, or host command boundary), avoiding fixed-quantum or sub-tick slicing overhead.
5. **Instance-clean state:** All emulator state lives in an explicit struct (no hidden process-wide globals where avoidable), enabling trivial in-memory snapshots/save-states and optional multi-instance execution.

---

## 2. Target Hardware Model (Macintosh Plus, 4 MB)

### 2.1 Memory Map (24-bit, `addr & 0x00FFFFFF`)

| Address Range | Post-Overlay Mapping | Overlay=1 (Reset) | Notes |
|---|---|---|---|
| `0x000000–0x3FFFFF` | 4 MB RAM (`win0`) | ROM (`0x000000–0x01FFFF`, mirrored) | Overlay cleared by VIA Port A bit 4 (`vOverlay`) shortly after boot |
| `0x400000–0x4FFFFF` | 128 KB ROM (`win1`, mirrored every 128 KB) | 128 KB ROM | Read-only; writes ignored / trapped |
| `0x580000–0x5FFFFF` | NCR 5380 SCSI | NCR 5380 SCSI | Stubbed (or implemented if hard-disk images are needed) |
| `0x800000–0x9FFFFF` | Zilog 8530 SCC (Read) | SCC Read | Mouse quadrature status & serial registers |
| `0xA00000–0xBFFFFF` | Zilog 8530 SCC (Write) | SCC Write | Serial/interrupt control |
| `0xC00000–0xDFFFFF` | IWM (Floppy Controller) | IWM | Stubbed when using `.Sony` HLE; full GCR/IWM if raw floppies needed |
| `0xE80000–0xEFFFFF` | Rockwell 6522 VIA | 6522 VIA | Timers, VBL/1 Hz IRQs, RTC/PRAM, keyboard, overlay, video/sound buffer select |
| `0xF00000–0xF7FFFF` | Phase Read / Test | Phase Read | Minimal stub |
| `0xF80000–0xFFFFFF` | Debugger / Unmapped | — | Open bus / NMI |

**Framebuffer & Sound Buffers (in 4 MB RAM):**
* Primary screen buffer: `0x3FA700` (21,888 bytes = 512×342 / 8); alternate buffer `0x3F2700` (selected by VIA Port A bit 6 `vPage2`).
* Primary sound buffer: `0x3FFD00` (740 bytes); alternate `0x3F7D00` (selected by VIA Port A bit 3 `vSndPg2`). Audio output is silent/stubbed headlessly, while VIA/VBL timing remains intact.

### 2.2 Peripherals

1. **6522 VIA (`0xE80000`):**
   * **Interrupts (IPL 1):** 60.15 Hz VBL (`CA1`, every 130,240 CPU cycles), 1 Hz RTC (`CA2`), Timer 1 & Timer 2 underflow, Keyboard Shift Register complete (`SR`).
   * **Port A:** Overlay bit (`vOverlay`), video/sound page select, floppy head select (`SEL`), sound volume.
   * **Port B:** RTC serial clock/data/enable (`rTCClk`, `rTCData`, `rTCEnb`), mouse button (`SW`), mouse quadrature (`X2`, `Y2`), sound enable.
   * **RTC / PRAM:** 20-byte parameter RAM + 32-bit seconds counter seeded deterministically from emulated time (no host wall-clock drift).
   * **Keyboard protocol:** Mac Plus keyboard MCU command/response state machine over the VIA shift register (Inquiry, Instant, Model Number, Test, key-down/up scan codes).
2. **8530 SCC (`0x800000` / `0xA00000`):**
   * Mouse quadrature (`DCD` transitions + IPL 2 interrupt when enabled, paired with VIA Port B `X2`/`Y2`).
   * Minimal serial register model so ROM initialization and Toolbox polling succeed cleanly.
3. **Storage:**
   * **Phase 0/1 default (Fast & Clean):** ROM-patched high-level `.Sony` disk driver (400K/800K/arbitrary disk images backed directly by host memory/files, zero floppy rotational latency).
   * **Optional Exact Storage:** Low-level IWM (GCR floppy) and/or NCR 5380 SCSI if Part 2 requires copy-protected floppies or SCSI hard-disk images.

---

## 3. CPU Execution Architecture

### 3.1 Exact 68000 Interpreter (Oracle & Fallback)
* Clean, self-contained MC68000 interpreter with exact 68000 instruction semantics and cycle tables.
* Serves three roles:
  1. **Boot & bring-up oracle** before the JIT is enabled.
  2. **Cold fallback (`exec_fallback_1`)** for rare/privileged/complex instructions (`STOP`, `RESET`, `DIVU`/`DIVS`, BCD, `MOVEP`, full exception handling, etc.).
  3. **Differential fuzzing oracle** for verifying every JIT instruction and optimization.

### 3.2 x86-64 Basic-Block / Extended-Block JIT
Building on the architecture proven in `/home/corban/chessmaster/tools/m68k_jit/`:

* **Host register allocation (Zen 2 / x86-64):**
  * `RBX`: Pointer to `cpu_state_t` (pinned).
  * `R15d`: Remaining slice cycle counter `icount` (pinned; static block cycles folded lazily).
  * `R14`: `ram_base` (`win0`, 4 MB RAM, pinned).
  * `R13`: `rom_base` (`win1`, 128 KB ROM, pinned).
  * `RBP`: Guest `A7` (active stack pointer, pinned across slice; synced on mode switches/exceptions).
  * `R8–R11`: Per-block guest register cache for hot `Dn`/`An` registers.
* **Memory fast path:**
  * Inline `win0` (RAM) and `win1` (ROM, read-only) bounds checks with x86-64 `movbe` (1 uop on Zen 2 for 16-bit and 32-bit big-endian loads/stores).
  * Out-of-window addresses (VIA/SCC/IWM/SCSI) call cold C I/O stubs with accurate cycle timestamps.
* **Flag optimization:**
  * 68000 `N/Z/V/C` map 1-to-1 onto x86-64 `SF/ZF/OF/CF`.
  * Intra-block backward flag-liveness analysis eliminates dead flag materialization and fuses `ALU/CMP/TST + Bcc` into a single native `jcc`.
* **Control flow & Mac-specific fast paths:**
  * Direct branch chaining (`jmp rel32` patched in place).
  * Per-site inline return-address cache for `RTS` (eliminating shared indirect-branch BTB mispredictions).
  * **Fast `0xAxxx` A-line trap dispatch:** Because Mac OS Toolbox calls use `0xAxxx` unimplemented-instruction exceptions constantly, inline the common supervisor/user A-line exception entry (push SR & PC, switch to SSP if in user mode, jump directly to vector `0x28`) rather than bouncing to the C fallback.
* **Self-modifying code (SMC) safety:**
  * Required on Mac Plus because Mac OS dynamically loads, relocates, and purges `CODE` segments in RAM.
  * Either per-4KB-page `code_dirty` checks on RAM writes or OS-level `mprotect(PROT_READ)` write-fault invalidation on translated code pages (zero per-store overhead when code pages are not written).

---

## 4. Event-Driven Scheduler

* **Master clock:** 7,833,600 Hz (130,240 cycles per 60.14742 Hz VBL tick).
* **Event queue:** Small fixed-size sorted/min-next-cycle list of active hardware events:
  * Next VBL tick (`130,240` cycles)
  * Next 1 Hz RTC tick (`7,833,600` cycles)
  * VIA Timer 1 / Timer 2 expiration (only when armed)
  * Keyboard shift-register completion (only when a byte transfer is in flight)
  * Host `RUN` slice end
* The CPU executes a single contiguous JIT slice up to `min(next_event_cycle) - current_cycle`. When no VIA timers are active, a single JIT slice spans an entire 130,240-cycle VBL frame with zero scheduler round-trips.

---

## 5. Headless Control & Testing Interface

Designed for deterministic, low-overhead automation (usable both as a standalone CLI/pipe daemon and as an embeddable C library):

* **Deterministic execution:** Emulated time advances *only* on explicit step commands (`RUN <ticks|cycles>`). Real-time wall clock is never leaked into guest state.
* **Instant in-memory save-states:** Snapshot and restore complete machine state (~4 MB RAM + CPU/VIA/SCC/scheduler structs) in **<1 ms** in memory (plus optional on-disk serialization), allowing test suites to boot Mac OS once and reset cleanly between test cases.
* **Inspection & I/O:**
  * `PEEK` / `POKE` / `DUMP` guest RAM & ROM, plus memory watchpoints.
  * Raw framebuffer readback or on-demand PNG snapshot from guest RAM (`0x3FA700`).
  * Keyboard scan-code injection and mouse delta/button injection.
  * Disk image mount/unmount/swap.
