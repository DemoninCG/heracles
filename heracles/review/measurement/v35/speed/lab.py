"""Exact-speed lab for Heracles 3.5/3.6: suites, parallel guest runs and builds.

Each group restores the boot snapshot and starts a new game. Compare moves,
scores, depths and node counts exactly. Guest timing can vary by one tick on
repeated runs (observed for 3.6 second/29 on both Linux and Windows).

  lab.py bench DISK [--suite main|panel|special|all] [--core jit|interp] [-j N]
"""
import argparse
import json
import os
from multiprocessing import Process, Queue
from pathlib import Path
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[3]
OUT = LAB / "build/fast35"
sys.path.insert(0, str(LAB / "match"))
from mac_driver import HeraclesMacWorker  # noqa: E402

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MAIN = ("ordinary", "late", "second")
SPECIAL = ("special-64", "special-1024", "special-16384")
BASE_CPS = 499.59               # frozen 3.5, full 248-search JIT suite (2,456,697 ticks)
CYCLES_PER_TICK = 123728        # 130,240 x clock scale 0.95


def suites():
    # $SUITES: results of another reference player (relaxed experiments)
    default = OUT / "suites.json"
    if not default.exists():
        default = HERE / "results/suites-x1.json"
    return json.loads(Path(os.environ.get("SUITES", default)).read_text(encoding="utf-8"))


def groups(keys):
    """Independent (suite, group number, node cap, lines, expected rows)."""
    out = []
    for s in suites():
        if s["key"] not in keys:
            continue
        cur, pos = None, 0
        parts = []
        for line in s["lines"]:
            if line[0] not in "+?":
                cur = []
                parts.append(cur)
            cur.append(line)
        for i, lines in enumerate(parts):
            n = sum(x[0] not in "+!" for x in lines)
            out.append((s["key"], i, s["nodes"], lines, s["expected"][pos:pos + n]))
            pos += n
        assert pos == len(s["expected"])
    return out


def drive(w, cap, lines, expected):
    rows = []
    for line in lines:
        if line[0] == "+":
            w.play_move(line[1:])
            continue
        if line[0] != "?":
            w.reset_snapshot()
            w.new_game()
            if line[0] == "!":
                assert line[1:] == START
                continue
            w.set_fen(line)
        r = w.search(0, 0, max_nodes=cap)
        row = [r[k] for k in ("move", "score", "depth", "nodes", "ticks")]
        want = expected[len(rows)].split()[-4:]
        if list(map(str, row[:4])) != want:
            raise AssertionError(f"MISMATCH {lines[0][:80]} search {len(rows)}: {row[:4]} != {want}")
        rows.append(row)
    assert len(rows) == len(expected)
    return rows


def _worker(disk, core, jobs, done):
    w = None
    try:
        w = HeraclesMacWorker(str(disk), core=core)
        while (job := jobs.get()) is not None:
            key, i, cap, lines, expected = job
            done.put((key, i, drive(w, cap, lines, expected), None))
    except Exception as e:  # reported by the parent, which stops the run
        done.put((None, None, None, f"{type(e).__name__}: {e}"))
    finally:
        if w:
            w.close()


def run(disk, keys=MAIN, core="jit", workers=2, pick=None):
    # A full JIT pass takes about 8 s, so a minute without a result means a hung guest.
    stall = 60 if core == "jit" else 900
    todo = groups(keys)
    if pick:
        todo = [g for g in todo if pick(g)]
    # Long groups first keeps the tail short.
    todo.sort(key=lambda g: -g[2] * len(g[4]))
    jobs, done = Queue(), Queue()
    jobs.cancel_join_thread()       # after an error nobody empties it: do not wait at exit
    for g in todo:
        jobs.put(g)
    procs = [Process(target=_worker, args=(disk, core, jobs, done), daemon=True) for _ in range(workers)]
    for _ in procs:
        jobs.put(None)
    for p in procs:
        p.start()
    out = {}
    try:
        for _ in todo:
            key, i, rows, err = done.get(timeout=stall)
            if err:
                raise RuntimeError(err)
            out[key, i] = rows
    finally:
        for p in procs:
            if p.exitcode is None and len(out) < len(todo):
                p.terminate()
        for p in procs:
            p.join(timeout=10)
    return {k: out[k] for k in sorted(out)}


def summary(rows):
    s = {}
    for (key, _), rs in rows.items():
        r = s.setdefault(key, dict(searches=0, nodes=0, ticks=0))
        r["searches"] += len(rs)
        r["nodes"] += sum(x[3] for x in rs)
        r["ticks"] += sum(x[4] for x in rs)
    t = dict(searches=sum(r["searches"] for r in s.values()), nodes=sum(r["nodes"] for r in s.values()),
             ticks=sum(r["ticks"] for r in s.values()))
    t["cps"] = round(t["nodes"] * 60 / t["ticks"], 2)
    return s, t


def boot_ticks(disk, core="jit"):
    w = HeraclesMacWorker(str(disk), core=core)
    try:
        return struct.unpack(">I", w._peek_bytes(0x016A, 4))[0], w.tt_bytes
    finally:
        w.close()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench")
    b.add_argument("disk")
    b.add_argument("--suite", default="main", choices=("main", "special", "all"))
    b.add_argument("--core", default="jit")
    b.add_argument("-j", type=int, default=10)
    b.add_argument("--json")
    a = ap.parse_args()
    keys = dict(main=MAIN, special=SPECIAL, all=MAIN + SPECIAL)[a.suite]
    t0 = time.time()
    rows = run(Path(a.disk), keys, a.core, a.j)
    s, t = summary(rows)
    for k, r in s.items():
        print(f"  {k:14s} {r['searches']:3d} exact  nodes {r['nodes']:>10,}  ticks {r['ticks']:>9,}")
    print(f"TOTAL {t['searches']} searches exact, {t['ticks']:,} ticks [{time.time() - t0:.0f}s wall]")
    if a.suite != "special" and a.core == "jit":
        n, k = (sum(s[x][f] for x in MAIN) for f in ("nodes", "ticks"))
        print(f"MAIN {k:,} ticks, {n * 60 / k:.2f} counts/s ({100 * (n * 60 / k / BASE_CPS - 1):+.2f}% vs 3.5), "
              f"{k * CYCLES_PER_TICK / n:.0f} cycles/node")
    if a.json:
        Path(a.json).write_text(json.dumps(dict(suites=s, total=t, rows={f"{k}/{i}": r for (k, i), r in rows.items()})) + "\n")


if __name__ == "__main__":
    main()
