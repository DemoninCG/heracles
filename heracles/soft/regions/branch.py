"""Timing sensitivity only. Change five taken Bcc.s costs in a private copy."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

from observe import HERE, OUT, PLAYER, ROOT, WIDE, base, digest, guarded, lab, load, save
from arena import gates
import delta

TABLE = "third_party/minem/src/cycle_table.h"
ZERO = (0x6216, 0x6286, 0x62b0, 0x6e20, 0x6e92)
PANELS = {
    PLAYER: ("paths/P2-local", "regions/P6-thread", "regions/P6-small", "regions/P6-edges",
             "tiles/P4-late", "tiles/P4-mixed", "contracts/P3-RB1", "contracts/P3-RC2"),
    WIDE: ("paths/P2-local", "paths/P2-dual", "tiles/P4-lean-flat", "tiles/P4-lean-late",
           "tiles/P4-lean-mixed", "regions/P6-lean-thread")
}


def correction(text):
    arrays = {m[1]: m for m in re.finditer(r"(CM_\w+)\[65536\] = \{([^}]+)\}", text)}
    family, primary, alternate = [list(map(int, re.findall(r"\d+", arrays[k][2])))
                                  for k in ("CM_FAM", "CM_BASE", "CM_ALT")]
    assert len(family) == len(primary) == len(alternate) == 65536
    even = range(0x6200, 0x7000, 2)
    assert tuple(i for i in even if not primary[i]) == ZERO
    assert all(family[i] == 2 and primary[i] in (0, 10) and
               alternate[i] == (8 if i % 256 else 12) for i in even)
    start = arrays["CM_BASE"].start(2)
    values = list(re.finditer(r"\d+", arrays["CM_BASE"][2]))
    for op in reversed(ZERO):
        v = values[op]
        assert v[0] == "0"
        text = text[:start+v.start()]+"10"+text[start+v.end():]
    return text


def audit(path):
    r = delta.unpack(path)
    assert r["metadata"]["inputs"][TABLE] == digest(ROOT/TABLE)
    counts = {}
    for s, row in r["suites"].items():
        missing, occurrences = Counter(), Counter()
        for pc, (op, n, c) in row["counts"].items():
            if 0x6200 <= op < 0x7000:
                assert op % 2 == 0
                if op in ZERO:
                    assert 0 <= c <= 8*n and c % 8 == 0
                    missing[r["code"][pc][0]] += n-c//8
                    occurrences[hex(op)] += n
                else:
                    lo, hi = (8, 10) if op % 256 else (10, 12)
                    assert lo*n <= c <= hi*n and c % 2 == 0, (pc, op, n, c)
        clocks = 10*sum(missing.values())
        counts[s] = dict(missing=missing, executions=occurrences, clocks=clocks)
    return dict(counts=counts, total=sum(r["clocks"] for r in counts.values()), profile=digest(path))


def budget(root):
    correction((ROOT/TABLE).read_text())
    observed = {k: audit(root/(k+"-pc.json.gz")) for k in (PLAYER, PLAYER+"-thread", WIDE)}
    assert observed[PLAYER]["counts"] == observed[PLAYER+"-thread"]["counts"]
    return dict(table=digest(ROOT/TABLE), opcodes=list(ZERO), observed=observed)


def build(tmp):
    for name in ("src", "third_party/minem", "third_party/m68k_jit"):
        shutil.copytree(ROOT/name, tmp/name)
    shutil.copyfile(ROOT/"Makefile", tmp/"Makefile")
    sources = {str(p.relative_to(tmp)): digest(p) for p in sorted(tmp.rglob("*")) if p.is_file()}
    assert sources == delta.unpack(OUT/(PLAYER+"-pc.json.gz"))["metadata"]["inputs"]
    header = tmp/TABLE
    header.write_text(correction(header.read_text()))
    sp.run(["make", "-s", "-j1"], cwd=tmp, check=True)
    return dict(executable=digest(tmp/"maxplus"), corrected=digest(header), original=sources[TABLE])


def price(exe, p, token):
    project, name = token.split("/")
    d = OUT.parent/project/(p+"-p1-"+name)
    panel = load(d/"screen.json")
    assert digest(d/"mac.dsk") == panel["build"]["disk"] and digest(d/"probe") == panel["host"]
    assert panel["maxplus"] == base(p)[1]["maxplus"]
    results = {}
    with closing(lab.bench.guest.HeraclesMacWorker(str(d/"mac.dsk"), maxplus_path=str(exe),
                                                  core="jit")) as worker:
        assert worker.tt_bytes == 2097152
        for s, n, lines in lab.panel():
            rows = lab.bench.trace(d/"probe", n, lines)
            assert lab.hash_rows(rows) == panel["suites"][s]["trace"] == base(p)[1]["suites"][s]["trace"]
            lab.bench.guest.REF[s] = rows
            results[s] = dict(panel["suites"][s], ticks=lab.bench.guest.drive(worker, s, n, lines))
    ticks = sum(r["ticks"] for r in results.values())
    return dict(disk=panel["build"]["disk"], stock=dict(ticks=panel["ticks"], suites=panel["suites"]),
                corrected=dict(ticks=ticks, suites=results))


def compare(results):
    out = {}
    for p, data in results.items():
        assert set(data) == set(PANELS[p])
        pairs = {}
        for k, a in data.items():
            for j, b in data.items():
                if j == k:
                    continue
                changes = [[a[f]["ticks"] < b[f]["ticks"], gates.wins(a[f], b[f])]
                           for f in ("stock", "corrected")]
                if changes[0] != changes[1]:
                    pairs[k+" vs "+j] = changes
        out[p] = pairs
    return out


if __name__ == "__main__":
    guarded()
    assert len(sys.argv) == 1
    lab.disks.inputs()
    counts = budget(OUT)
    print(counts, flush=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src = Path(tmp)
        meta = build(src)
        results = {}
        for p, keys in PANELS.items():
            results[p] = {}
            for key in keys:
                dest = OUT/(p+"-"+key.split("/")[1]+"-branch.json")
                if not dest.exists():
                    save(dest, dict(meta=meta, data=price(src/"maxplus", p, key)))
                r = load(dest)
                assert r["meta"] == meta
                a = results[p][key] = r["data"]
                print(p, key, a["stock"]["ticks"], a["corrected"]["ticks"], flush=True)
        changes = compare(results)
        print("Changes to (faster, gate)", changes)
        record = dict(meta=meta, budget=counts, results=results, changes=changes)
        if not (OUT/"branch.json").exists():
            save(OUT/"branch.json", record)
        assert load(OUT/"branch.json") == record
