"""P19. Record first blockers by physical direction in a private portable probe."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"product"))
import bundle as b
import restore_product as parent
from bundle import PLAYER, WIDE, checks, digest, fixed, gates, inventory, lab, load, read, save

OUT = b.OUT.parent/"stencil"
PROFILE = HERE.parent/"regions/evidence"/(PLAYER+"-pc.json.gz")
TRACE = "8a9a7d0a38f3f93cf24b2d315e06ad93e3c4daf90e479bf013bfeea9b7b70318"


def init():
    b.weave.guarded()
    lab.OUT = lab.disks.OUT = gates.OUT = OUT
    lab.sources = lambda p, k, dest: parent.extract(p, dest)
    lab.init()
    for p in (PLAYER, WIDE):
        folder = lab.directory(p, "control")
        folder.mkdir(exist_ok=True)
        fixed(folder/"screen.json", read(parent, p+"-checked")["panel"])


def instrument(engine):
    path = engine/"movegen.c"
    text = path.read_text()
    start = text.index("int movegen_tactical(")
    end = text.index("return (int)(out - moves);", start)
    region = text[start:end]
    pattern = r"if \(cap > 0 && \(uint8_t\)\(cap & 8\) == them_bit\) \{"
    sites = iter(("6", "2", "pt"))
    def record(m):
        pt = next(sites)
        index = "1" if pt != "pt" else "(to-from)/step"
        return (f"++p19[{pt}][d][{index}][cap < 0 ? 0 : cap == 0 ? 1 : "
                "((cap & 8) == them_bit ? 3 : 2)];\n                "+m[0])
    region, n = re.subn(pattern, record, region)
    assert n == 3
    path.write_text(text[:start]+"static unsigned p19[7][8][9][4];\n"+region+text[end:])


def observe():
    panel = read(parent, PLAYER+"-checked")["panel"]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        src, _ = parent.extract(PLAYER, root/"input")
        instrument(src/"engine")
        probe = root/"probe.c"
        shutil.copy(lab.LAB/"trials/probe.c", probe)
        lab.edit(probe, "    tt_free();", """    for (int p=2;p<=6;++p) for (int d=0;d<8;++d)
        for (int k=1;k<=8;++k) for (int c=0;c<4;++c)
            if (p19[p][d][k][c]) fprintf(stderr, "%d %d %d %d %u\\n",p,d,k,c,p19[p][d][k][c]);
    tt_free();""")
        exe = root/"measure"
        sp.run(["gcc", "-std=c99", "-O3", "-DRELEASE_PROBE", *panel["build"]["flags"],
                "-I", src/"engine", probe, "-o", exe], check=True)
        stats = {}
        for name, n, lines in lab.panel():
            r = sp.run([exe, str(n)], input="\n".join(lines)+"\n", text=True, capture_output=True, check=True)
            trace = lab.hash_rows(r.stdout.splitlines())
            assert trace == panel["suites"][name]["trace"]
            stats[name] = dict(trace=trace, rows=[list(map(int, s.split())) for s in r.stderr.splitlines()])
        return dict(probe=digest(exe), source=digest(HERE/"traffic19.py"), pc=TRACE, suites=stats)


def counts(record):
    assert digest(PROFILE) == record["pc"] == TRACE
    pc = json.loads(gzip.decompress(PROFILE.read_bytes()))
    panel = read(parent, PLAYER+"-checked")["panel"]
    assert record["source"] == digest(HERE/"traffic19.py")
    assert record["suites"].keys() == panel["suites"].keys()
    all_rows = Counter()
    for name, suite in record["suites"].items():
        old = pc["suites"][name]
        assert old["trace"] == suite["trace"] == panel["suites"][name]["trace"]
        check = Counter()
        for p, d, k, c, n in suite["rows"]:
            assert 2 <= p <= 6 and 0 <= d < (4 if p in (3, 4) else 8) and 0 <= c <= 3 and n > 0
            assert k == 1 if p in (2, 6) else 1 <= k <= 8 and c != 1 and (k < 8 or c == 0)
            all_rows[p, d, k, c] += n
            base = {6: 0x13712, 2: 0x137a2}.get(p, 0x13774)
            check[base] += k*n
            check[base+6 if p in (2, 6) else base+8] += n*(c >= 2)
            check[base+14 if p in (2, 6) else base+16] += n*(c == 3)
        for addr, n in check.items():
            key = str(addr)
            assert pc["code"][key][0] == "n1_gen" and old["counts"][key][1] == n, (name, hex(addr), n)
    return all_rows


if __name__ == "__main__":
    init()
    data = observe()
    tally = counts(data)
    print("Contact counts", {p: sum(n for (q, d, k, c), n in tally.items() if q == p) for p in range(2, 7)})
    fixed(OUT/"traffic.json", data)
    print("Trace", digest(OUT/"traffic.json"))
