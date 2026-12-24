"""Exact MC68000 cycle profile of a build on a slice of the 248-search suite.

Runs the private instrumented interpreter (build/fast35/prof/maxplus). Counts and
cycles are exact per instruction address, not samples.

  prof.py run DISK ELF OUT.json [-j N] [--step K] [--phase P]   every K-th group
  prof.py top OUT.json [N]                         cycles by function
  prof.py ann OUT.json FUNC [MINPCT]               annotated disassembly
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
from multiprocessing import Pool
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile
import time

import lab

PROF = lab.OUT / "prof/maxplus"
OBJDUMP = "/home/corban/superoptimization/.toolchain/retro68/bin/m68k-apple-macos-objdump"
SCALE = 64


def symbols(elf):
    """Functions (start, size, name). Labels without a size, as in the assembly core,
    count as routines up to the next label unless a sized function covers them."""
    sized, bare = [], []
    for line in sp.check_output(["nm", "-Sn", str(elf)], text=True).splitlines():
        f = line.split()
        if len(f) == 4 and f[2] in "tT":
            sized.append((int(f[0], 16), int(f[1], 16), f[3]))
        elif len(f) == 3 and f[1] in "tT":
            bare.append((int(f[0], 16), f[2]))
    starts = sorted(a for a, _, _ in sized)
    marks = sorted(set(starts) | {a for a, _ in bare})
    cover = sorted(sized)
    out = list(sized)
    for a, name in bare:
        k = bisect_right(starts, a) - 1
        if k >= 0 and a < cover[k][0] + cover[k][1]:
            continue
        j = bisect_right(marks, a)
        out.append((a, (marks[j] if j < len(marks) else a + 2) - a, name))
    return sorted(out)


def code_base(w, elf):
    sec = sp.check_output(["readelf", "-SW", str(elf)], text=True).splitlines()
    code, = [x.split(".code00002 ")[1].split() for x in sec if " .code00002 " in x]
    start, off, size = (int(x, 16) for x in code[1:4])
    buf = Path(elf).read_bytes()[off:off + size]
    # Prologues can repeat elsewhere and code can hold relocations: take the vote.
    votes = Counter()
    for a, n, _ in symbols(elf):
        if a >= start and n >= 200:
            r = w._cmd(f"FIND {buf[a - start:a - start + 16].hex()}").split()[1]
            if r != "NONE":
                votes[int(r, 16) - a] += 1
    (best, k), = votes.most_common(1)
    assert k >= 5 and k > sum(votes.values()) / 2, votes
    return best


class Prof(lab.HeraclesMacWorker):
    def __init__(self, disk):
        super().__init__(disk, maxplus_path=str(PROF), core="interp")

    def search(self, *a, **k):
        self._cmd("PF 1")
        r = super().search(*a, **k)
        self._cmd("PF 0")
        return r


def part(args):
    disk, elf, jobs = args
    w = Prof(disk)
    try:
        base = code_base(w, elf)
        ticks = nodes = 0
        for key, i, cap, lines, expected in jobs:
            for r in lab.drive(w, cap, lines, expected):
                ticks += r[4]
                nodes += r[3]
        fd, name = tempfile.mkstemp(dir=lab.OUT)
        os.close(fd)
        w._cmd(f"PF DUMP {name}")
        rows = [x.split() for x in Path(name).read_text().splitlines()]
        os.unlink(name)
        return ticks, nodes, [(int(a, 16) - base if int(a, 16) < 0x400000 else -1, int(n), int(c)) for a, n, c in rows]
    finally:
        w.close()


def run(disk, elf, out, workers, step, phase):
    t0 = time.time()
    jobs = [g for i, g in enumerate(lab.groups(lab.MAIN)) if i % step == phase]
    jobs.sort(key=lambda g: -g[2] * len(g[4]))
    res = Pool(workers).map(part, [(disk, elf, jobs[k::workers]) for k in range(workers)])
    cnt, cyc = defaultdict(int), defaultdict(int)
    for _, _, rows in res:
        for a, n, c in rows:
            cnt[a] += n
            cyc[a] += c
    d = dict(elf=str(Path(elf).resolve()), ticks=sum(r[0] for r in res), nodes=sum(r[1] for r in res),
             cnt={f"{a:x}": n for a, n in cnt.items()}, cyc={f"{a:x}": c // SCALE for a, c in cyc.items()})
    Path(out).write_text(json.dumps(d))
    tot = sum(d["cyc"].values())
    print(f"{len(jobs)} groups, {d['nodes']:,} nodes, {d['ticks']:,} ticks; {tot / d['nodes']:.0f} cycles/node "
          f"(ticks imply {d['ticks'] * lab.CYCLES_PER_TICK / d['nodes']:.0f}) [{time.time() - t0:.0f}s]")


def load(f):
    d = json.loads(Path(f).read_text())
    return d, {int(a, 16): n for a, n in d["cnt"].items()}, {int(a, 16): c for a, c in d["cyc"].items()}


def by_function(d, cnt, cyc):
    syms = symbols(d["elf"])
    starts = [s[0] for s in syms]
    tot, ent, ins = defaultdict(int), defaultdict(int), defaultdict(int)
    for a, c in cyc.items():
        k = bisect_right(starts, a) - 1
        name = "?"
        if a < 0 or a > 0x100000:
            name = "ROM/OS"
        elif k >= 0 and a < syms[k][0] + max(syms[k][1], 2):
            name = syms[k][2]
        tot[name] += c
        ins[name] += cnt[a]
        if k >= 0 and a == syms[k][0]:
            ent[name] = cnt[a]
    return tot, ent, ins


def top(f, n=40):
    d, cnt, cyc = load(f)
    tot, ent, ins = by_function(d, cnt, cyc)
    T = sum(tot.values())
    print(f"{T / d['nodes']:.0f} cycles/node over {d['nodes']:,} nodes")
    acc = 0
    for name, c in sorted(tot.items(), key=lambda x: -x[1])[:n]:
        acc += c
        e = ent[name]
        print(f"{100 * c / T:6.2f}% {100 * acc / T:6.1f}  {c / d['nodes']:8.1f} cyc/node  "
              f"{e / d['nodes']:7.3f} calls/node {c / e if e else 0:8.1f} cyc/call  {name}")


def ann(f, func, minpct=0.0):
    d, cnt, cyc = load(f)
    T = sum(cyc.values())
    s, = [x for x in symbols(d["elf"]) if x[2] == func]
    text = sp.check_output([OBJDUMP, "-d", "--no-show-raw-insn", "-m68000", f"--start-address={s[0]}",
                            f"--stop-address={s[0] + s[1]}", d["elf"]], text=True)
    for line in text.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\t(.*)", line)
        if not m:
            continue
        a = int(m[1], 16)
        c, n = cyc.get(a, 0), cnt.get(a, 0)
        if 100 * c / T >= minpct:
            print(f"{a:6x} {n / d['nodes']:8.4f} {100 * c / T:6.3f}%  {m[2]}")


def callers(f, func):
    """Where a function is entered from, by static branch and call sites."""
    d, cnt, cyc = load(f)
    syms = symbols(d["elf"])
    addr = {x[0] for x in syms if x[2] == func}
    if not addr:    # local or untyped labels
        addr = {int(l.split()[0], 16) for l in sp.check_output(["nm", d["elf"]], text=True).splitlines() if l.split()[-1] == func}
    text = sp.check_output([OBJDUMP, "-d", "--no-show-raw-insn", "-m68000", d["elf"]], text=True)
    where, rows = "?", []
    for line in text.splitlines():
        m = re.match(r"[0-9a-f]+ <(.+)>:", line)
        if m:
            where = m[1]
        m = re.match(r"\s*([0-9a-f]+):\t(\S+)\s.*?([0-9a-f]+)\)? <", line)
        if m and int(m[3], 16) in addr:
            a = int(m[1], 16)
            rows.append((cnt.get(a, 0), a, m[2], where))
    for n, a, op, w in sorted(rows, reverse=True)[:25]:
        print(f"{n / d['nodes']:9.5f} /node  {a:6x} {op:6s} in {w}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    for x in ("disk", "elf", "out"):
        r.add_argument(x)
    r.add_argument("-j", type=int, default=10)
    r.add_argument("--step", type=int, default=12)
    r.add_argument("--phase", type=int, default=0)
    t = sub.add_parser("top")
    t.add_argument("out")
    t.add_argument("n", nargs="?", type=int, default=40)
    n = sub.add_parser("ann")
    n.add_argument("out")
    n.add_argument("func")
    n.add_argument("minpct", nargs="?", type=float, default=0.0)
    c = sub.add_parser("callers")
    c.add_argument("out")
    c.add_argument("func")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.disk, a.elf, a.out, a.j, a.step, a.phase)
    elif a.cmd == "top":
        top(a.out, a.n)
    elif a.cmd == "callers":
        callers(a.out, a.func)
    else:
        ann(a.out, a.func, a.minpct)
