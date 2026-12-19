#!/usr/bin/env python3
"""Sample JIT guest PCs during the exact timing and late reference searches.

Use the linked ELF's function *extents*. Local assembler labels are not
procedures; other CODE resources need not share this segment's relocation.
Samples identify hot regions, not instruction timings or removable cycles.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from reference import GOLDEN, OUT, HeraclesMacWorker, digest, guest_check, late_lines
from mac_driver import MB_CMD_SEARCH, MB_ST_READY


def address_map(mac, elf):
    sections = subprocess.check_output(["readelf", "-SW", elf], text=True).splitlines()
    code, = [s.split(".code00002 ")[1].split() for s in sections if " .code00002 " in s]
    start, offset, length = (int(x, 16) for x in code[1:4])
    buf = elf.read_bytes()[offset:offset+length]
    functions = []
    bases = set()
    for line in subprocess.check_output(["nm", "-Sn", elf], text=True).splitlines():
        fields = line.split()
        if len(fields) != 4 or fields[2] not in ("T","t"):
            continue
        pc, size = (int(x,16) for x in fields[:2])
        if not start <= pc < start+length:
            continue
        name = fields[3]
        functions.append((pc, size, name))
        if name in ("is_square_attacked", "alphabeta", "nnue_eval_m68k", "make_move_fast"):
            signature = buf[pc-start:pc-start+12]
            reply = mac._cmd(f"FIND {signature.hex()}").split()[1]
            if reply != "NONE":
                bases.add(int(reply, 16)-pc)
    base, = bases
    mapping = {}
    verified = 0
    for pc, size, name in functions:
        if size >= 12 and mac._peek_bytes(pc+base, 12) == buf[pc-start:pc-start+12]:
            verified += 1
        for addr in range(pc+base, pc+base+size, 2):
            assert addr not in mapping, name
            mapping[addr] = name
    assert verified >= 10, "Check guest code relocation"
    return mapping


class Sampler(HeraclesMacWorker):
    def _run_mb_cmd(self, cmd_id, max_wait_ticks=36000):
        if cmd_id != MB_CMD_SEARCH:
            return super()._run_mb_cmd(cmd_id, max_wait_ticks)
        self._poke_bytes(self.mb_addr+0x0c, struct.pack(">II", cmd_id, MB_ST_READY))
        reply = self._cmd(f"PROFWAIT {self.mb_addr+0x0c:X} 0 {max_wait_ticks} {self.output}")
        assert reply.startswith("@@ OK"), reply
        with self.output.open("rb") as f:
            counts = Counter(int(s, 16) for s in f)
        assert sum(counts.values()) == 8*int(reply.split()[2])
        self.pcs.update(counts)
        return 0.0  # Profiling is never used to measure host execution speed.


def sample(name, arm):
    src = OUT/name
    elf = src/"heracles/build/cmake/Heracles.code.bin.gdb"
    disk = src/"mac.dsk"
    info = json.loads((GOLDEN/"builds.json").read_text())[arm]
    assert digest(GOLDEN/f"{arm}.json") == info["reference"]
    assert digest(GOLDEN/"late.json") == info["late"]
    timing = json.loads((GOLDEN/f"{arm}.json").read_text())["suites"][0]
    late = json.loads((GOLDEN/"late.json").read_text())
    lines = late_lines([s.split() for s in late["moves"]])
    results = dict(disk=digest(disk), elf=digest(elf), reference=arm)
    for suite, commands, trace in [("timing", timing["lines"], timing["host"]),
                                   ("late", lines, late[arm]["host"])]:
        with tempfile.TemporaryDirectory() as tmp:
            mac = Sampler(str(disk))
            mac.output = Path(tmp)/"pc"
            mac.pcs = Counter()
            try:
                mapping = address_map(mac, elf)
            except Exception:
                mac.close()
                raise
            guest_check(name, commands, 102400, trace, mac)
        counts = Counter()
        for pc,n in mac.pcs.items():
            counts[mapping.get(pc, "[ROM]" if pc >= 0x400000 else "[other]")] += n
        total = sum(counts.values())
        results[suite] = dict(samples=total, functions=dict(counts.most_common()))
        print(name, suite, total, "samples",
              {k:round(100*n/total,2) for k,n in counts.most_common(20)}, flush=True)
    (src/"pcmix.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name")
    ap.add_argument("--against")
    args = ap.parse_args()
    sample(args.name, args.against or args.name)
