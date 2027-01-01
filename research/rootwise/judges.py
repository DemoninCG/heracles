"""How far is each judge from Stockfish inside a tree, before and after captures?

    python -B research/rootwise/judges.py
"""

from concurrent.futures import ThreadPoolExecutor
import gzip
import os
import subprocess

import numpy as np

from classes import groups
from make import NET, OUT, ROOT

FILE = OUT / "judge.txt.gz"


def run(fens):
    env = dict(os.environ, ROOTWISE_JUDGE=str(ROOT / "research/envelope/models/W5a_T_3M.envnet"))
    return subprocess.run([OUT / "player.exe", NET, "settle"], input="\n".join(fens)+"\n", text=True, env=env,
                          capture_output=True, check=True, creationflags=0x4000).stdout.splitlines()


def main():
    trees = groups()
    if not FILE.exists():
        fens = [r[3] for rows in trees for r in rows]
        size = len(fens)//40+1
        with ThreadPoolExecutor(2) as pool:
            lines = [s for part in pool.map(run, [fens[i:i+size] for i in range(0, len(fens), size)]) for s in part]
        with gzip.open(FILE, "wt") as f:
            f.write("\n".join(lines)+"\n")
    # With a second judge loaded, "S settled" in this mode is that judge settled.
    with gzip.open(FILE, "rt") as f:
        h, s, hq, wq, w = np.array([line.split() for line in f], float).T
    with gzip.open(OUT / "settled.txt.gz", "rt") as f:
        sq = np.array([line.split()[3] for line in f], float)
    out, at = {}, 0
    for rows in trees:
        i = slice(at, at+len(rows))
        at += len(rows)
        black = np.array([r[3].split()[1] == "b" for r in rows])
        sign = np.where(black, -1., 1.)
        for name, a, b in (("H112, static", h, s), ("W5a threats, static", w, s),
                           ("H112, settled", hq, sq), ("W5a threats, settled", wq, sq)):
            r = (b[i]-a[i]).clip(-400, 400)
            tempo = (r[black].mean()+r[~black].mean())/2
            r = (r-tempo)*sign
            r = r-r.mean()
            out.setdefault(name, []).append([r.var(), np.median(np.abs(r))])
    for name, v in out.items():
        v = np.array(v)
        print(f"{name:22s} sd {v[:, 0].mean()**.5:6.0f} cp   median absolute error {v[:, 1].mean():5.0f} cp")


if __name__ == "__main__":
    main()
