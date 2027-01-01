"""Replicate audit/'s correction-history result on starts it never used.

Uses that study's own executable and player settings unchanged (HH_CORR=3
against HH_CORR=0). Only the starts, sample size and clustering are new.

    python -B research/rootwise/replicate.py --cap 98304 --n 200 -j 6
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
import subprocess
import sys
import time

from make import HERE, ROOT
from match import elo, interval, starts

sys.path.append(str(ROOT / "research/audit"))
from corr_probe import EXE, play_game  # noqa: E402


def engine(mode):
    p = subprocess.Popen([EXE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                         bufsize=1, env=dict(os.environ, HH_CORR=str(mode)), creationflags=0x4000)
    p.stdin.write("isready\n")
    p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass
    return p


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--cap", type=int, default=98304)
    a.add_argument("--n", type=int, default=200)
    a.add_argument("--first", type=int, default=0)
    a.add_argument("-j", type=int, default=6)
    a = a.parse_args()
    out = HERE / "matches" / f"corrhist-{a.cap}-{a.first}.json.gz"
    assert not out.exists()
    book = starts("screen")[a.first:a.first+a.n]

    def work(k):
        x, y = engine(3), engine(0)
        done = [(i, play_game((x, y), a.cap, book[i][0]), 1-play_game((y, x), a.cap, book[i][0]))
                for i in range(k, len(book), a.j)]
        for p in (x, y):
            p.stdin.write("quit\n")
            p.stdin.flush()
        return done

    t = time.monotonic()
    with ThreadPoolExecutor(a.j) as pool:
        rows = sorted(r for part in pool.map(work, range(a.j)) for r in part)
    with gzip.open(out, "wt") as f:
        json.dump(dict(cap=a.cap, first=a.first, rows=rows), f)
    m, lo, hi = interval([(r[1]+r[2])/2 for r in rows], [book[r[0]][1] for r in rows])
    g = [x for r in rows for x in r[1:]]
    print(f"correction history @{a.cap}: +{g.count(1.0)} ={g.count(.5)} -{g.count(0.0)}  {100*m:.2f}% [{100*lo:.2f}, {100*hi:.2f}]  "
          f"{elo(m):+.1f} [{elo(lo):+.1f}, {elo(hi):+.1f}]  {time.monotonic()-t:.0f}s")


if __name__ == "__main__":
    main()
