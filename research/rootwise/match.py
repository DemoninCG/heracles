"""Color-reversed games of a policy against unmodified 3.6 decision rules.

    python -B research/rootwise/match.py T200 T:200:100:0.7 --cap 16384 --n 256 -j 4
    python -B research/rootwise/match.py --report
    python -B research/rootwise/match.py --versus I1g05 I1g0     # paired, common starts

Starts are the live study's exposed `screen` set unless --fens names another
file, so arms can be compared start by start with its published matches.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
import os
from pathlib import Path
import subprocess
import time

import chess
import numpy as np

from make import EXE, HERE, NET, ROOT

BELOW_NORMAL = 0x4000
DATA = HERE / "matches"


os.environ.setdefault("ROOTWISE_JUDGE", str(ROOT / "research/envelope/models/W5a_T_3M.envnet"))


def engine(policy, cap):
    p = subprocess.Popen([EXE, NET, str(cap), policy], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, creationflags=BELOW_NORMAL)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, text):
    p.stdin.write(text+"\n")
    p.stdin.flush()
    answer = p.stdout.readline()
    if not answer:
        raise RuntimeError("engine died on " + text)
    return answer.strip()


def play(fen, players, white):
    """players[0] is the challenger. Returns half points for it, reason, turns."""
    board, line, turns = chess.Board(fen), [], []
    first = board.turn
    for p in players:
        assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == white
            return [1 if end.winner is None else 2*int(mine), end.termination.name, turns]
        if len(line) >= 400:
            return [1, "cap", turns]
        who = 0 if (board.turn == first) == white else 1
        answer = json.loads(ask(players[who], fen+"\t"+" ".join(line)))
        board.push_uci(answer[0])       # raises on an illegal move
        line.append(answer[0])
        turns.append(answer)


def interval(scores, clusters):
    x = np.asarray(scores, float)
    _, c = np.unique(clusters, return_inverse=True)
    t = np.bincount(c, x-x.mean())
    k = len(t)
    se = math.sqrt(t @ t*k/(k-1))/len(x) if k > 1 else float("nan")
    return x.mean(), x.mean()-1.96*se, x.mean()+1.96*se


def elo(p):
    return 400*math.log10(max(p, 1e-6)/max(1-p, 1e-6))


def starts(name):
    if name == "screen" or name == "second":
        with gzip.open(ROOT / f"research/live/matches/{name}.jsonl.gz", "rt") as f:
            rows = [json.loads(s) for s in f]
        return [(r["fen"], str(r["cluster"])) for r in rows]
    lines = [s.strip() for s in Path(name).read_text().splitlines() if s.strip()]
    return [(s, str(i)) for i, s in enumerate(lines)]


def describe(path):
    with gzip.open(path, "rt") as f:
        header, *rows = [json.loads(s) for s in f]
    book = starts(header["book"])
    pairs = [sum(g[0] for g in r["games"])/4 for r in rows]
    games = [g for r in rows for g in r["games"]]
    m, lo, hi = interval(pairs, [book[r["id"]][1] for r in rows])
    w = Counter(g[0] for g in games)
    mine = [t for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]]
    other = [t for r in rows for k, g in enumerate(r["games"]) for t in g[2][1-k::2]]
    a, b = (np.array([t[2:] for t in s], float).mean(0) for s in (mine, other))
    print(f"{path.name[:-9]:24s} {header['a']:>20s}@{header['cap']} v {header['b']}@{header['other']}  "
          f"+{w[2]} ={w[1]} -{w[0]}  {100*m:.2f}% [{100*lo:.2f}, {100*hi:.2f}]  "
          f"{elo(m):+.1f} [{elo(lo):+.1f}, {elo(hi):+.1f}]  depth {a[0]:.2f}/{b[0]:.2f} "
          f"labels {a[2]:.0f} rms change {a[3]:.0f}")


def versus(a, b):
    """Difference in score against the same opponent, paired by start."""
    got = []
    for name in (a, b):
        with gzip.open(DATA / f"{name}.jsonl.gz", "rt") as f:
            header, *rows = [json.loads(s) for s in f]
        got.append((header, {r["id"]: sum(g[0] for g in r["games"])/4 for r in rows}))
    (h, x), (k, y) = got
    assert h["book"] == k["book"] and h["other"] == k["other"]
    ids = sorted(x.keys() & y.keys())
    book = starts(h["book"])
    m, lo, hi = interval([x[i]-y[i] for i in ids], [book[i][1] for i in ids])
    print(f"{a} - {b}: {100*m:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}] percentage points on {len(ids)} common starts")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", nargs="?")
    p.add_argument("policy", nargs="?")
    p.add_argument("--against", default="H")
    p.add_argument("--cap", type=int, default=16384)
    p.add_argument("--other", type=int)
    p.add_argument("--fens", default="screen")
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=4)
    p.add_argument("--report", action="store_true")
    p.add_argument("--versus", nargs=2, metavar=("A", "B"))
    a = p.parse_args()
    if a.versus:
        versus(*a.versus)
        return
    if a.report:
        for path in sorted(DATA.glob("*.jsonl.gz")):
            describe(path)
        return
    DATA.mkdir(exist_ok=True)
    out = DATA / f"{a.name}.jsonl.gz"
    if out.exists():
        p.error("already played")
    book = starts(a.fens)
    jobs = list(range(a.first, min(a.first+a.n, len(book))))
    other = a.other or a.cap

    def work(k):
        mine, theirs = engine(a.policy, a.cap), engine(a.against, other)
        done = []
        for i in jobs[k::a.j]:
            done.append(dict(id=i, games=[play(book[i][0], (mine, theirs), c) for c in (True, False)]))
        for q in (mine, theirs):
            q.stdin.write("quit\n")
            q.stdin.flush()
        return done

    begin = time.monotonic()
    with ThreadPoolExecutor(a.j) as pool:
        rows = sorted((r for part in pool.map(work, range(a.j)) for r in part), key=lambda r: r["id"])
    header = dict(a=a.policy, b=a.against, cap=a.cap, other=other, book=a.fens,
                  seconds=round(time.monotonic()-begin))
    with gzip.open(out, "wt") as f:
        for r in [header, *rows]:
            f.write(json.dumps(r, separators=(",", ":"))+"\n")
    describe(out)


if __name__ == "__main__":
    main()
