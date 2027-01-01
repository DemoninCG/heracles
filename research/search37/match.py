"""Checks and matches for the tunable RC32+E player.

    python -B research/search37/match.py --verify                      # defaults against bigdata's archives
    python -B research/search37/match.py --speed
    python -B research/search37/match.py NAME "malus=4 lph=1" --first 0 --n 1024
    python -B research/search37/match.py --report

A setting is a list of NAME=VALUE, applied to RC32+E. `rc=0` is released 3.6.
`exe=...` picks another build, for network variants. Matches use dev.jsonl.gz
unless --book final is given, and stop at the planned number of pairs.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
from pathlib import Path
import subprocess
import time

import chess
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXE = HERE / "build/engine.exe"
DATA = HERE / "matches"


def read(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(s) for s in f]


class Engine:
    def __init__(self, cap, exe=EXE):
        self.p = subprocess.Popen([exe, str(cap)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                  creationflags=0x4000)
        assert self.p.stdout.readline().strip() == "ready"
        self.now = {}

    def ask(self, text):
        self.p.stdin.write(text+"\n")
        self.p.stdin.flush()
        out = self.p.stdout.readline()
        if not out:
            raise RuntimeError("engine died on "+text)
        return out.strip()

    def settle(self, setting, defaults):
        """Move from the present setting to another; anything not named returns to its default."""
        for k in {*self.now, *setting}:
            v = setting.get(k, defaults[k])
            if self.now.get(k, defaults[k]) != v:
                assert self.ask(f"set {k} {v}") == "ok", k
        self.now = dict(setting)

    def close(self):
        self.p.kill()


def defaults(exe=EXE):
    e = Engine(64, exe)
    d = {k: int(v) for k, v in (w.split("=") for w in e.ask("names").split())}
    e.close()
    return d


def parse(text):
    setting = dict(w.split("=") for w in text.split())
    exe = setting.pop("exe", None)
    return {k: int(v) for k, v in setting.items()}, HERE / "build" / f"{exe}.exe" if exe else EXE


FORGET = False      # --forget: both sides clear every table before each move


def game(fen, first, second):
    """The side to move is `first`. Returns its half points, the reason, and the plies."""
    board, line = chess.Board(fen), []
    first.ask("new")
    second.ask("new")
    work = [[0, 0, 0], [0, 0, 0]]
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            won = end.winner is not None and (end.winner == chess.Board(fen).turn)
            return 1 if end.winner is None else 2*won, end.termination.name, line, work
        if len(line) >= 400:
            return 1, "cap", line, work
        who = len(line) % 2
        if FORGET:
            (first, second)[who].ask("new")
        a = json.loads((first, second)[who].ask(fen+("\t"+" ".join(line) if line else "")))
        board.push_uci(a[0])
        line.append(a[0])
        for i, v in enumerate((1, a[2], a[3])):
            work[who][i] += v


def interval(scores, clusters):
    x = np.asarray(scores, float)
    _, c = np.unique(clusters, return_inverse=True)
    t = np.bincount(c, x-x.mean())
    se = math.sqrt(t @ t*len(t)/(len(t)-1))/len(x)
    return x.mean(), x.mean()-1.96*se, x.mean()+1.96*se


def elo(p):
    p = min(max(p, 1e-6), 1-1e-6)
    return 400*math.log10(p/(1-p))


def play(a, b, starts, cap_a, cap_b, workers, out):
    """a and b are (setting, exe). Appends a line per finished pair, so a stopped match can resume."""
    done = {json.loads(s)["id"] for s in out.read_text().splitlines()} if out.exists() else set()
    todo = [s for s in starts if s["id"] not in done]
    base = defaults(a[1]), defaults(b[1])
    import queue
    import threading
    jobs, lock = queue.Queue(), threading.Lock()
    for s in todo:
        jobs.put(s)

    def work():
        x, y = Engine(cap_a, a[1]), Engine(cap_b, b[1])
        x.settle(a[0], base[0])
        y.settle(b[0], base[1])
        try:
            while True:
                try:
                    s = jobs.get_nowait()
                except queue.Empty:
                    return
                g = game(s["fen"], x, y)
                h = game(s["fen"], y, x)
                row = dict(id=s["id"], cluster=s["cluster"], score=[g[0], 2-h[0]], end=[g[1], h[1]],
                           work=[[u+v for u, v in zip(g[3][0], h[3][1])], [u+v for u, v in zip(g[3][1], h[3][0])]],
                           moves=[" ".join(g[2]), " ".join(h[2])])
                with lock, out.open("a") as f:
                    f.write(json.dumps(row, separators=(",", ":"))+"\n")
        finally:
            x.close()
            y.close()
    with ThreadPoolExecutor(workers) as pool:
        for r in [pool.submit(work) for _ in range(workers)]:
            r.result()


def describe(path):
    header, *rows = read(path)
    m, lo, hi = interval([sum(r["score"])/4 for r in rows], [r["cluster"] for r in rows])
    w = Counter(s for r in rows for s in r["score"])
    d = np.array([r["work"] for r in rows], float).sum(0)
    print(f"{path.name[:-9]:16s} {header['a'] or 'RC32+E':30s} @{header['cap_a']} v {header['b'] or 'RC32+E'} @{header['cap_b']}  "
          f"+{w[2]} ={w[1]} -{w[0]}  {elo(m):+.1f} [{elo(lo):+.1f}, {elo(hi):+.1f}]  depth {d[0,1]/d[0,0]:.2f}/{d[1,1]/d[1,0]:.2f}")


def verify(EXE=EXE):
    starts = {r["id"]: r["fen"] for r in read(ROOT / "research/referee/starts.jsonl.gz")}
    checks = [("RC32E_PR976_65k", 64000, {}), ("RC32E_PR976_164k", 160000, {})]

    def one(job):
        name, cap, setting, side, exe = job
        base = defaults(exe)
        rows = read(ROOT / f"research/bigdata/matches/{name}.jsonl.gz")[1:7]
        e, n = Engine(cap, exe), 0
        e.settle(setting, base)
        for r in rows:
            for g, played in enumerate(r["games"]):
                e.ask("new")
                line = []
                for i, t in enumerate(played[2]):
                    if (i % 2 == g) == (side == 0):
                        a = json.loads(e.ask(starts[r["id"]]+("\t"+" ".join(line) if line else "")))
                        assert a[:5] == t[:5], (name, r["id"], i, a, t)
                        n += 1
                    line.append(t[0])
        e.close()
        return f"identical: {name} {'RC32+E' if side == 0 else 'released 3.6'} with {exe.name}, {n} searches"
    jobs = [(n, c, s, 0, EXE) for n, c, s in checks]
    jobs += [("RC32E_PR976_65k", 65536, {"rc": 0, "qcorr": 0}, 1, EXE)]
    if (HERE / "build/check.exe").exists():
        jobs.append(("RC32E_PR976_65k", 64000, {}, 0, HERE / "build/check.exe"))
    with ThreadPoolExecutor(4) as pool:
        for s in pool.map(one, jobs):
            print(s, flush=True)


def speed():
    from subprocess import PIPE
    starts = read(HERE / "dev.jsonl.gz")[:12]
    old = subprocess.Popen([ROOT / "research/bigdata/build/pol_ram.exe", "65536", "H+RC32+E"], stdin=PIPE, stdout=PIPE, text=True, bufsize=1)
    old.stdout.readline()
    e = Engine(65536)
    for name, p in (("bigdata's player", old), ("this one", e.p)):
        t, counts = time.monotonic(), 0
        for s in starts*2:
            p.stdin.write(s["fen"]+"\n")
            p.stdin.flush()
            counts += json.loads(p.stdout.readline())[3]
        print(f"{name}: {counts/(time.monotonic()-t)/1000:.0f}k counts/s")
        p.kill()


def main():
    global FORGET
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", nargs="?")
    p.add_argument("a", nargs="?", default="")
    p.add_argument("--against", default="")
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int)
    p.add_argument("--book", default="dev")
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=1024)
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--forget", action="store_true")
    p.add_argument("--verify", action="store_true")
    p.add_argument("--speed", action="store_true")
    p.add_argument("--report", action="store_true")
    a = p.parse_args()
    FORGET = a.forget
    if a.verify:
        return verify(parse(a.against)[1])
    if a.speed:
        return speed()
    DATA.mkdir(exist_ok=True)
    if a.report:
        for path in sorted(DATA.glob("*.jsonl.gz"), key=lambda q: q.stat().st_mtime):
            if "a" in read(path)[0]:
                describe(path)
        return
    out, part = DATA / f"{a.name}.jsonl.gz", DATA / f"{a.name}.part"
    if out.exists():
        p.error("already played")
    starts = read(HERE / f"{a.book}.jsonl.gz")[a.first:a.first+a.n]
    t = time.monotonic()
    play(parse(a.a), parse(a.against), starts, a.cap, a.other or a.cap, a.j, part)
    rows = sorted(map(json.loads, part.read_text().splitlines()), key=lambda r: r["id"])
    header = dict(a=a.a, b=a.against, cap_a=a.cap, cap_b=a.other or a.cap, book=a.book, first=a.first, n=a.n, forget=a.forget,
                  seconds=round(time.monotonic()-t))
    with gzip.open(out, "wt") as f:
        for r in [header, *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    part.unlink()
    describe(out)


if __name__ == "__main__":
    main()
