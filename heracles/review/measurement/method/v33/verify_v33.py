"""Guest = host parity and 68000 speed for Heracles 3.3 (the exact32 299-search suites).

1. Host reference: trials/probe.c built with -DRELEASE_PROBE -DHERACLES_V33 against
   the method worktree's engine, run over exact32's suites (299 searches).
2. Guest: the 3.3 Mac disk on Max Plus (JIT, clock scale 0.95, fresh snapshot per
   position) must reproduce every move, score, depth and node count, with a 2 MB TT.
3. Speed: guest ticks and nodes per suite for 3.3 and for X01 (x01chk disk, whose
   application fork equals X01's d756cb41...; checked against X01's own host.json).

Use: python -B ../../../../recursive/caller/guard.py verify_v33.py BUILD OUT.json [PROBE FLAGS...]
     (BUILD = a heracles-method build/tune name made with -DHERACLES_V33)
"""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

WT = Path("/home/corban/heracles-method/heracles")
sys.path.insert(0, str(WT/"exact32"))
import check  # noqa: E402  (suites; adds the lab's trials to sys.path)
from reference import HeraclesMacWorker, START  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import digest, guarded  # noqa: E402

PROBE = Path("/home/corban/heracles/heracles/trials/probe.c")
X01_DISK = WT/"build/tune/x01chk/mac.dsk"


def host_traces(tmp, flags):
    exe = Path(tmp)/"probe-v33"
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", *flags, "-I", str(WT/"engine"),
            str(PROBE), "-o", str(exe)], check=True)
    runs = {}
    for suite, n, lines, _ in check.suites():
        out = sp.check_output([str(exe), str(n)], input="\n".join(lines)+"\n", text=True).splitlines()
        assert len(out) == sum(not s.startswith(("!", "+")) for s in lines)
        runs[suite] = out
    assert sum(map(len, runs.values())) == 299
    return runs, digest(exe)


def guest(disk, reference):
    w = HeraclesMacWorker(str(disk), core="jit")
    out, first = {}, None
    try:
        tt = w.tt_bytes
        for suite, n, lines, _ in check.suites():
            rows, ticks, nodes = [], 0, 0
            for line in lines:
                if line.startswith("+"):
                    w.play_move(line[1:])
                    continue
                if line != "?":
                    w.reset_snapshot()
                    w.new_game()
                    if line.startswith("!"):
                        assert line[1:] == START
                        continue
                    w.set_fen(line)
                r = w.search(0, 0, max_nodes=n)
                row = [str(r[k]) for k in ("move", "score", "depth", "nodes")]
                want = reference[suite][len(rows)].split()[-4:]
                if row != want and first is None:
                    first = (suite, len(rows), row, want)
                rows.append(row)
                ticks += int(r["ticks"])
                nodes += int(r["nodes"])
            out[suite] = dict(searches=len(rows), ticks=ticks, nodes=nodes,
                              matched=sum(a == b.split()[-4:] for a, b in zip(rows, reference[suite])))
            print(disk.parent.name, suite, out[suite], flush=True)
    finally:
        w.close()
    return tt, out, first


def main(build, dest, *flags):
    flags = list(flags) or ["-DHERACLES_V33"]
    disks = {"v33": WT/"build/tune"/build/"mac.dsk", "x01": X01_DISK}
    dest = Path(dest)
    assert not dest.exists()
    guard = guarded()
    tic = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        ref33, probe_sha = host_traces(tmp, flags)
    ref_x = check.load(WT/"exact32/evidence/host.json")["runs"]
    res = {}
    for name, ref in (("v33", ref33), ("x01", ref_x)):
        tt, suites, first = guest(disks[name], ref)
        res[name] = dict(disk_sha256=digest(disks[name]), tt_bytes=tt, suites=suites, first_mismatch=first,
                         parity=first is None and tt == 2097152)
    speed = {}
    for suite in res["v33"]["suites"]:
        a, b = res["v33"]["suites"][suite], res["x01"]["suites"][suite]
        speed[suite] = dict(v33_ticks_per_knode=round(1000*a["ticks"]/a["nodes"], 2),
                            x01_ticks_per_knode=round(1000*b["ticks"]/b["nodes"], 2),
                            cost_pct=round(100*((a["ticks"]/a["nodes"])/(b["ticks"]/b["nodes"])-1), 2))
    out = dict(flags=flags, passed=res["v33"]["parity"] and res["x01"]["parity"], guard=guard, probe_sha256=probe_sha,
               seconds=round(time.monotonic()-tic), guests=res, speed=speed)
    dest.write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(speed, indent=1))
    print("V33 GUEST PARITY PASSED" if out["passed"] else "V33 GUEST PARITY FAILED", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
