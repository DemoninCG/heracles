"""Compare evaluation-cache write order, node number, byte offset and data.

With the lab Python and -B:
  writes.py --record -j 6                 # reference x36_egoff on interpreter
  writes.py ../astra-capture-final -j 6    # check an existing unmodified disk
  writes.py ../astra-capture-final --sample  # quick paired check, no saved data
Add --heldout to use the 2,000-search suite. No changes to emulator sources
outside a temporary copy. Each run replays the stores into a second buffer
and verifies it against actual RAM. A 68000 long is two big-endian words.
"""

import argparse
from contextlib import closing
import hashlib
import json
from multiprocessing import Pool
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
import zlib

from check import HERE, FAST, lab, replace
from cache import cache_layout

OWNER = FAST.parents[2]
REF = FAST.parent / "v36/x36_egoff"
DISK = "dc4d78434984f79950ce8d53a5def7ea638d78a7a91df81013101ceed3d3c95f"
EVENT = struct.Struct("=III")


def instrument(tree, jobs):
    for d in ("src", "third_party/minem", "third_party/m68k_jit"):
        shutil.copytree(OWNER / d, tree / d)
    shutil.copyfile(OWNER / "Makefile", tree / "Makefile")
    interp = tree / "third_party/minem/src/MINEM68K.c"
    source = interp.read_text()
    for call, ptr, val, width, count in (
        ("*m = b;", "m", "b", 1, 2),
        ("do_put_mem_word(m, w);", "m", "w", 2, 2),
        ("do_put_mem_word(m, l >> 16);", "m", "l >> 16", 2, 1),
        ("do_put_mem_word(m2, l);", "m2", "l", 2, 1),
        ("do_put_mem_long(m, l);", "m", "l", 4, 2),
    ):
        if source.count(call) != count:
            raise ValueError(f"Unexpected number of interpreter stores: {call}")
        source = source.replace(call, f"tr_put({ptr}, {val}, {width}); {call}")
    interp.write_text(source)
    replace(interp, '#include "MINEM68K.h"', '#include "MINEM68K.h"\n'
            f'#define TRACE_DIR {json.dumps(str(tree))}\n' + (HERE / "trace.h").read_text())
    with (tree / "src/macplus.c").open("a") as f:
        f.write("\nuint8_t *tr_ram(macplus_t *m) { return m->ram; }\n")
    replace(tree / "src/main.c", '        if (strcmp(cmd, "QUIT") == 0) {', '''
        if (strcmp(cmd, "TRACE") == 0) {
            extern uint8_t *tr_ram(macplus_t *);
            extern int tr_begin(uint8_t *, unsigned, unsigned, unsigned);
            unsigned cache, nodes, phase;
            int ok = sscanf(line, "%*s %x %x %x", &cache, &nodes, &phase) == 3 &&
                     tr_begin(tr_ram(m), cache, nodes, phase);
            puts(ok ? "@@ OK" : "@@ ERR"); fflush(stdout);
        } else if (strcmp(cmd, "TRACEEND") == 0) {
            extern int tr_end(void);
            printf("@@ %d\\n", tr_end()); fflush(stdout);
        } else if (strcmp(cmd, "QUIT") == 0) {''')
    subprocess.run(["make", "-s", "-j", str(jobs)], cwd=tree, check=True)


def offsets(directory):
    elf = directory / "mac.elf"
    if not elf.exists():
        elf = directory / "heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {}
    for row in subprocess.check_output(["nm", "-Sn", elf], text=True).splitlines():
        fields = row.split()
        if len(fields) == 4:
            symbols[fields[3]] = int(fields[0], 16)
    mb = symbols["g_mailbox"]
    # Both SearchCtx layouts start with a 32-byte SearchLimits, start_ticks
    # and nodes. The accelerated core puts pulse just after its Board.
    pulse = symbols["pulse_phase"] if "pulse_phase" in symbols else symbols["core_area"] + 3528
    return cache_layout(directory)[0], symbols["g_ctx"] + 36 - mb, pulse - mb


class Traced(lab.HeraclesMacWorker):
    def __init__(self, tree, disk):
        super().__init__(str(disk / "mac.dsk"), maxplus_path=str(tree / "maxplus"), core="interp")
        assert self.tt_bytes == 1048576
        self.cache, self.count, self.phase = [self.mb_addr + a for a in offsets(disk)]
        self.path = tree / f"{self.proc.pid}.bin"
        self.traces = []

    def search(self, *args, **kwargs):
        if self._cmd(f"TRACE {self.cache:X} {self.count:X} {self.phase:X}") != "@@ OK":
            raise RuntimeError("Could not start trace")
        answer = super().search(*args, **kwargs)
        n = int(self._cmd("TRACEEND").split()[1])
        data = self.path.read_bytes()
        if n < 0 or len(data) != EVENT.size * n:
            raise AssertionError("Traced writes do not reconstruct guest RAM")
        nodes = int.from_bytes(self._peek_bytes(self.count, 4), "big")
        nodes += 64 - self._peek_bytes(self.phase, 1)[0]
        if answer["nodes"] > 1 and nodes != answer["nodes"]:
            raise AssertionError(("bad node counter", nodes, answer))
        self.traces.append(data)
        return answer


def runpart(task):
    tree, disk, base, groups, record = task
    searches = writes = nodes = ticks = 0
    with closing(Traced(tree, disk)) as worker:
        for key, group, cap, lines, expected in groups:
            worker.traces.clear()
            rows = lab.drive(worker, cap, lines, expected)
            assert len(rows) == len(worker.traces)
            for i, (row, trace) in enumerate(zip(rows, worker.traces)):
                path = base / f"{key}-{group}-{i}.z"
                if record:
                    path.write_bytes(zlib.compress(trace, 1))
                else:
                    ref = zlib.decompress(path.read_bytes())
                    if ref != trace:
                        ix = next((i for i, (a, b) in enumerate(zip(ref, trace)) if a != b),
                                  min(len(trace), len(ref))) // EVENT.size
                        def window(data):
                            return list(EVENT.iter_unpack(data[max(0, ix-2)*EVENT.size:(ix+3)*EVENT.size]))
                        raise AssertionError((path.name, ix, "node,offset,value", window(ref), window(trace)))
                searches += 1
                writes += len(trace) // EVENT.size
                nodes += row[3]
                ticks += row[4]
    return searches, writes, nodes, ticks


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("build", nargs="?", type=Path)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--heldout", action="store_true")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("-j", type=int, choices=range(1, 7), default=6)
    args = parser.parse_args()
    if not __debug__ or bool(args.build) == args.record or args.record and args.sample:
        parser.error("Enable assertions and specify either --record or a build directory")
    assert hashlib.sha256((REF / "mac.dsk").read_bytes()).hexdigest() == DISK
    if args.heldout:
        suites = json.loads((HERE.parent / "astra-heldout/suites.json").read_text())
        lab.suites = lambda: suites
    keys = [s["key"] for s in lab.suites()]
    groups = lab.groups(keys)
    groups.sort(key=lambda g: -len(g[4])*g[2])
    if args.sample:
        groups = [next(g for g in groups if g[0] == key) for key in keys]
    meta = {"reference": DISK, "groups": hashlib.sha256(json.dumps(groups).encode()).hexdigest(),
            "format": EVENT.format, "version": 1}
    j = args.j
    start = time.monotonic()
    with TemporaryDirectory(prefix="trace-", dir=HERE) as tmp:
        tree = Path(tmp)
        base = tree if args.sample else HERE / ("writes-heldout" if args.heldout else "writes-original")
        marker = base / "manifest.json"
        instrument(tree, j)
        for record in ([True, False] if args.sample else [args.record]):
            if record:
                disk = REF
                base.mkdir(exist_ok=True)
                marker.unlink(missing_ok=True)
            else:
                if not marker.exists() or json.loads(marker.read_text()) != meta:
                    parser.error("Missing or stale reference: run --record for this suite first")
                disk = args.build.resolve()
            jobs = [(tree, disk, base, groups[i::j], record) for i in range(j)]
            with Pool(j) as pool:
                counts = pool.map(runpart, jobs)
            searches, writes, nodes, ticks = map(sum, zip(*counts))
            assert searches == sum(len(g[4]) for g in groups) and writes > 0
            if record:
                marker.write_text(json.dumps(meta, indent=2) + "\n")
            print(f"{disk.name}: {searches:,} exact, {nodes:,} nodes, {ticks:,} ticks, "
                  f"{writes:,} cache transfers {'recorded' if record else 'identical (node, offset, value, order)'} "
                  f"[{time.monotonic()-start:.1f}s wall]", flush=True)


if __name__ == "__main__":
    main()
