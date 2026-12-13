# tools/m68k_jit: shared 68k basic-block x86-64 JIT (5 Dec 2026)

Plan: `docs/Plan_Shared_68k_JIT_05Dec2026.md`. This file records what was built, how it differs from the plan, and how it is tested.
Status is at the end.

## Files
* `m68k_jit.h`: the contract (state struct, flag encoding, host callbacks, IR). The host bridges and the fuzz harness compile only against this.
* `x64_emit.h`: header-only x86-64 encoder (8/16/32/64-bit forms, movbe, bt*, setcc, labels). `tests/x64_selftest.{c,py}` checks 153 encodings against objdump.
* `m68k_decode.c`: code bytes -> IR (an *extended* basic block: it continues past a Bcc along the not-taken path, ends at BRA/BSR/DBcc/JMP/JSR/RTS,
  at an instruction it does not translate (IR_FALLBACK) or after 32 instructions) and the backward flag-liveness pass.
* `m68k_emit.c`: code cache (32 MB RWX mmap: hot code / cold stubs), block dispatch and chaining, code generator, `m68k_jit_run`.
* `tests/`: `jit_coverage` (decoder coverage over an opcode histogram), `jit_smoke`, `jit_fuzz` (differential fuzzer against Musashi), `x64_selftest`.

## How a slice runs
`m68k_jit_run(j, st)` looks up (or translates) the block at `st->pc`, enters it, and the blocks chain to each other with direct `jmp rel32`
(patched when the target is translated) or through a two-level page table (`RTS`, `JMP (An)`). Control returns to C only for an untranslated
target, a fallback instruction, a stop, or the end of the slice.

## Exactness (the main deviation from the plan, and why)
The plan accepted "byte-exact transcripts not required". The thin wrappers do better than that (their replies are byte-identical to MAME's), and the
JIT keeps it where it is cheap:
* **Slice end.** A block is entered only when `icount > worst-case cycles of every instruction before its last one` (`cmp r15d, S; jle tail`). Otherwise
  `m68k_jit_run` returns `M68K_JIT_TAIL` and the host's interpreter runs the rest of the slice, so every slice ends at exactly the instruction where the
  interpreter would have ended it, and interrupts (taken only between slices) arrive at the same instruction boundary. The plan checked `icount` at block
  exits, which overshoots by up to a block.
* **Bus timestamps.** The cold memory routines store `icount = r15d - pending` before calling the host, so a device write is stamped with the cycle count
  at the start of its instruction, as the interpreter's is (LED/PWM timing, `cpu_cycles()` in machine68k.cpp).
* Cycles are charged lazily: translation-time constants (`pend`) are folded into one `lea r15d,[r15-n]` per exit; dynamic extras (register-count
  shifts, Scc, DBcc, not-taken Bcc) are added where they arise.
* A device write that aborts the slice (`m_icount = 0`) ends the block at its end, not at the writing instruction (the interpreter stops right after the
  instruction). No chess68k device does this; chess68000's ACIA can (see the 68000 notes).

## Flags
EFLAGS holds N Z V C (SF ZF OF CF map one to one onto every 68k condition) from a flag-producing instruction to its consumers in the block; the
canonical copy is `st->flags` (bit 0 V, 8 C, 14 Z, 15 N) plus `st->x_flag`. A block starts with the canonical copy valid and spills EFLAGS
(`seto al; lahf; mov [flags],ax`) only when an exit, a flag-preserving instruction that clobbers EFLAGS, or a fallback needs it. Every flag producer
computes its flags after its last memory access (a store sequence clobbers EFLAGS); read-modify-write redoes the ALU operation on a copy of the old
value. `m68k_ir_liveness` removes the extra `test` after MOVE-like instructions whose flags are overwritten before any exit; a conditional branch is
an exit, so the flags before it are live.

## Memory
Up to 3 flat windows (pinned `r14`, `r13`, window 2 through the state); stores to a window check a per-4-KB-page "translated code lives here" byte
(`st->dirty`); a hit runs the cold write routine, which sets `jit_flush_req` and *poisons* icount (`-0x40000000`) so the next block entry leaves for C,
which flushes the cache. A store into the middle of the running block is therefore seen by the next block, not by the rest of the current one (the
interpreters it replaces never saw SMC at all: the CODECHECK probe found no store to an executed page in 2.5 G core writes).
`movbe` does the big-endian loads and stores; addresses outside the windows (devices, NVRAM, the 68000's odd addresses) go through the host callbacks.

## Not translated (host interpreter, one instruction at a time through `exec_fallback_1`)
RTE, TRAP*, MOVE to/from SR/CCR, ORI/ANDI/EORI to SR/CCR, MOVEC, STOP, RESET, ADDX/SUBX/NEGX, ABCD/SBCD/NBCD, DIVU/DIVS, CHK, CMPM,
MOVEP, MULS.L/DIVS.L, bit fields, BFxxx, EXTB, LINK.L, Bcc.L, any full-format 68020 extension word, line A/F, illegal opcodes. Measured on the recorded
alm32 / dallas32 / port32t streams: 99.77% / 99.81% / 99.99% of dynamic instructions translate (`tests/jit_coverage`).

## Verification (5 Dec 2026)
Differential fuzzers (`tests/jit_fuzz` 68020 against Musashi's exact interpreter, `tests/jit_fuzz68` 68000 against MINEM68K; both have `-inject` self-checks):
* 68020: 2,000,000 random-block cases in each of the modes default, `-slice` (short slices ending mid-block), `-smc`, `-dev -junk`, `-len 36`: 0 mismatches
  (registers, CCR, PC, every RAM/ROM byte, the device-access log with its icount stamps, cycles). Every instruction family is also clean alone.
  The fuzzer found four real generator bugs while it was being written (memory-form shift cycles, SMC poison in the cold-path stamp, the realloc'ed patch pool,
  CCR restore trusting undefined flag bits) and several oracle artefacts (see the header comment of jit_fuzz.cpp: PC-relative unaligned reads, split `-(An)` writes).
* 68000: no JIT instruction-semantics bug. Residual mismatches are in the MINEM oracle (a stale X flag across MOVE to SR, LINK/UNLK A7, a host SIGFPE on DIVS
  -2^31 / -1), see "known differences". `make fuzz68-patched` runs against a corrected copy of MINEM.
Recorded bridge streams, byte-identical replies to the previous default on every one (CPU seconds, same host, previous default -> JIT):
alm32 41.6 -> 7.3, dallas32 38.3 -> 5.6, port32t (a real 16-ply game, port32t v alm32) 96.1 -> 13.6, diablo68 44.8 -> 6.7, fdes2265 47.2 -> 9.0, amsterd (synthetic) 7.2 -> 0.95.
Whole recorded games (`replay_verify.py`): the 9 games of alm32 / dallas32 / port32t (60-ply cap): every move equal, 0 timing differences (4 stop at the known
`Spawn Piece 11` promotion entry, identically with THIN_CORE=exact); the 6 games of diablo68 / fdes2265 / amsterd give exactly the same moves and the same per-ply
time differences against the real-MAME records as the MINEM interpreter (MINEM's own accepted deviation), 0 differences between JIT and MINEM.
A 64 KB code cache (`JIT_TEST_HOT_KB=64`, 774,652 flushes during one alm32 stream) gives identical replies.

## Known differences from the interpreters (none seen in any recorded stream)
* A store into the middle of the *running* block's own code is seen only by the next block. The host interpreters' stores (slice tails, fallbacks) request a flush
  through `st->page_dirty` (chess68k: `CODECHK_STORE`); chess68000 runs from ROM and needs none.
* 68000 device accesses inside non-static opcodes (MOVEM, shifts, MULU/MULS) are stamped with the opcode's base cost, MINEM stamps the decode-table cost (and MOVEM
  charges per register before each access); totals at the end of the instruction and the slice ends agree. The machines only touch devices with plain MOVEs.
* The 68000 bridge keeps a 24-bit PC; MINEM keeps 32 bits (only visible after a RTS to a garbage address).
* A device write that aborts the slice ends the block at its end (no chess device does).

## Switches
`THIN_CORE=jit` is the default in both wrappers (5 Dec 2026); `THIN_CORE=fast` (chess68k: the flat interpreter), `THIN_CORE=minem` (chess68000) and
`THIN_CORE=exact` select the interpreters. `JIT_STATS=1` prints the counters, `JIT_PROF=1` a sampling profile (`JIT_PROF_HOST=1` adds host addresses),
`JIT_DUMP=<pc hex>` writes one block's code, `JIT_TEST_HOT_KB=<n>` shrinks the code cache.

## Not done (ideas, in order of expected value)
Guest registers are always in memory: a per-block register cache and a pinned A7 (plan Opt 3b); inline return-address prediction for RTS (Opt 3c);
ASL inline (it goes through the shift helper) and the 68000 decode-cost stamps. (TAS is inline and ROXL/ROXR go through the shift helper: both are translated.)
