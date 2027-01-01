#!/usr/bin/env python3
"""Cycle-accurate 68000 PC sampling profiler for Heracles via Max Plus."""

import bisect
import collections
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
from mac_driver import HeraclesMacWorker, MB_CMD_SEARCH, MB_ST_READY

DISK = os.path.abspath(os.path.join(os.path.dirname(__file__), "../build/heracles_boot_800k.dsk"))
ELF  = os.path.abspath(os.path.join(os.path.dirname(__file__), "../build/cmake/Heracles.code.bin.gdb"))
RUNTIME = os.environ.get("CONTAINER_ENGINE") or ("docker" if os.name == "nt" else "podman")
MOUNT = f"{os.path.dirname(ELF)}:/b:ro" + ("" if os.name == "nt" else ",Z")

FENS = [
    "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 8",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
]


def load_symbols():
    out = subprocess.check_output(
        [RUNTIME, "run", "--rm", "-v", MOUNT,
         "ghcr.io/autc04/retro68", "m68k-apple-macos-nm", "-n", "/b/Heracles.code.bin.gdb"],
        text=True,
    )
    syms = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] in ("T", "t"):
            syms.append((int(parts[0], 16), parts[2]))
    syms.sort()
    return syms


def get_func_bytes(func_name):
    out = subprocess.check_output(
        [RUNTIME, "run", "--rm", "-v", MOUNT,
         "ghcr.io/autc04/retro68", "bash", "-c",
         f"m68k-apple-macos-objdump -d /b/Heracles.code.bin.gdb | awk '/<{func_name}>:/,/^$/' | head -n 6"],
        text=True,
    )
    hx = []
    addr = None
    for line in out.splitlines():
        if f"<{func_name}>:" in line:
            addr = int(line.split()[0], 16)
        elif "\t" in line:
            parts = line.split("\t")
            if len(parts) >= 2:
                bstr = parts[1].strip().replace(" ", "")
                hx.append(bstr)
    return addr, "".join(hx)[:24].upper()


def main():
    syms = load_symbols()
    addrs = [s[0] for s in syms]
    elf_addr, pat = get_func_bytes("is_square_attacked")
    print(f"Anchor is_square_attacked ELF=0x{elf_addr:X}, pattern={pat}")

    w = HeraclesMacWorker(DISK)
    r = w._cmd(f"FIND {pat}")
    ram_addr = int(r.split()[1], 16)
    base = ram_addr - elf_addr
    print(f"Loaded .text base in Mac Plus RAM = 0x{base:06X} (anchor @ 0x{ram_addr:06X})")

    counts = collections.Counter()
    total = 0
    for idx, fen in enumerate(FENS):
        w.new_game()
        w.set_fen(fen)
        args = struct.pack(">IIII", 0, 300, 300, 0) # 5.0s Mac Plus search per pos
        w._poke_bytes(w.mb_addr + 0x14, args)
        w._poke_bytes(w.mb_addr + 0x10, struct.pack(">I", MB_ST_READY))
        w._poke_bytes(w.mb_addr + 0x0C, struct.pack(">I", MB_CMD_SEARCH))
        with tempfile.TemporaryDirectory() as tmp:
            pf = os.path.join(tmp, f"heracles_prof_{idx}.txt")
            resp = w._cmd(f"PROFWAIT {w.mb_addr + 0x0C:X} 00000000 1200 {pf}")
            assert resp.startswith("@@ OK"), resp
            with open(pf) as f:
                lines = f.readlines()
            for ln in lines:
                pc = int(ln.strip(), 16)
                rel = pc - base
                if 0 <= rel < 0x30000:
                    pos = bisect.bisect_right(addrs, rel) - 1
                    name = syms[pos][1] if pos >= 0 else "unknown"
                elif pc >= 0x400000:
                    name = "[Mac ROM]"
                else:
                    name = "[System/Other]"
                counts[name] += 1
                total += 1

    w.close()
    print(f"\n=== 68000 HOTSPOT PROFILE ({total} samples across 15s emulated search) ===")
    for name, c in counts.most_common(25):
        print(f"  {100.0 * c / total:5.1f}%  ({c:4d})  {name}")


if __name__ == "__main__":
    main()
