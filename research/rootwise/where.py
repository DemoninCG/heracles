"""Same network shapes, different training positions: does the error inside a
search tree fall when the network is taught where the search actually asks?

    python -B research/rootwise/where.py --collect     # fit histories -> tree positions
    python -B research/rootwise/where.py --train       # fine-tune 3.6's own weights
    python -B research/rootwise/where.py               # error inside unseen (dev) trees
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
import subprocess

import numpy as np

from classes import BUCKET, POINTS, WEIGHT, board, groups
from make import NET, OUT, ROOT

ENVELOPE = ROOT / "research/envelope"
TREES = OUT / "trees.bin"
ROW = np.dtype([("sq", "u1", 32), ("pc", "u1", 32), ("nf", "u1"), ("stm", "u1"), ("wk", "u1"), ("bk", "u1"),
                ("phase", "u1"), ("bkt", "u1"), ("src", "u1"), ("split", "u1"), ("mat", "<i2"), ("sf", "<i2"),
                ("h", "<i2"), ("psqt", "<i2"), ("pos", "<i2"), ("pad", "<i2")])
RUNS = {        # name: (features, data files)
    "tree-H112": ("plain", ["trees"]), "both-H112": ("plain", ["trees", "games"]),
    "tree-threats": ("plain+t", ["trees"]), "both-threats": ("plain+t", ["trees", "games"]),
}

CONTROLS = {"games-H112": ENVELOPE/"models/W0_static.envnet", "games-threats": ENVELOPE/"models/W5a_T_3M.envnet"}


def collect(part):
    k, rows = part
    text = "".join(f"new\n{r['fen']}\n" for r in rows)
    out = subprocess.run([OUT / "player.exe", NET, "32768", "dump:600"], input=text, text=True, capture_output=True,
                         check=True, creationflags=0x4000).stdout
    seen, made = set(), []
    root = -1
    for line in out.splitlines():
        if line[0] == "r":
            root += 1
            continue
        if line[0] == "[" or root < 1:
            continue
        _, h, s, fen = line.split("\t")
        if fen in seen or abs(int(s)) > 3000:
            continue
        seen.add(fen)
        cells = board(fen)
        at = np.flatnonzero(cells < 12)
        r = np.zeros((), ROW)
        r["sq"][:len(at)], r["pc"][:len(at)] = at, cells[at]
        count = np.bincount(cells, minlength=13)[:12]
        phase = int(count @ np.tile(WEIGHT, 2))
        black = fen.split()[1] == "b"
        sign = -1 if black else 1
        r["nf"], r["stm"], r["wk"], r["bk"] = len(at), black, (cells == 5).argmax(), (cells == 11).argmax()
        r["phase"], r["bkt"], r["src"] = min(phase, 24), BUCKET[min(phase, 24)], 2
        r["split"] = rows[root-1]["id"] % 20 == 0
        r["mat"], r["sf"], r["h"] = (count[:6]-count[6:]) @ POINTS, sign*int(s), sign*int(h)
        made.append(r)
    return np.array(made, ROW)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--collect", action="store_true")
    p.add_argument("--train", action="store_true")
    p.add_argument("-j", type=int, default=2)
    a = p.parse_args()
    if a.collect:
        with gzip.open(ROOT / "research/readout/data/fit.jsonl.gz", "rt") as f:
            rows = [json.loads(s) for s in f]
        parts = [(k, rows[k:k+64]) for k in range(0, len(rows), 64)]
        with ThreadPoolExecutor(a.j) as pool:
            data = np.concatenate(list(pool.map(collect, parts)))
        data.tofile(TREES)
        # The Mac network's own score must agree with the training record's.
        print(len(data), "tree positions; validation share", data["split"].mean().round(3), "; phase", data["phase"].mean().round(1))
        games = np.fromfile(ENVELOPE / "data/env_data.bin", ROW)
        np.concatenate([data, games]).tofile(OUT / "trees+games.bin")
        return
    if a.train:
        for name, (feat, files) in RUNS.items():
            data = OUT / ("+".join(files)+".bin")
            log = subprocess.run([ENVELOPE/"build/train_env.exe", "--data", data, "--init", ENVELOPE/"models/x1_check.envnet",
                                  "--save", OUT/f"{name}.envnet", "--feat", feat, "--head", "linear", "--H", "112",
                                  "--epochs", "8", "--batch", "8192", "--avg", "3", "--lr", "0.0008", "--lrmin", "0.00002",
                                  "--wd", "0.0005", "--wd-delta", "0.005", "--sparse", "0.5e-6", "--threads", "3", "--seed", "7"],
                                 text=True, capture_output=True, check=True, creationflags=0x4000).stdout
            print(name, next(x for x in log.splitlines() if x.startswith("FINAL")), flush=True)
        # Match 3.6's positional spread and tempo by phase, on the same held-out tree
        # boards for every network. The game-trained controls get identical treatment.
        for name, source in [(n, OUT/f"{n}.envnet") for n in RUNS]+list(CONTROLS.items()):
            out = subprocess.run([ENVELOPE/"build/check_tempo.exe", TREES, source, OUT/f"{name}.envnet"],
                                 text=True, capture_output=True, check=True).stdout
            print(name, *[line.split()[-2:] for line in out.splitlines()[2:10]], flush=True)
        return
    trees = groups()
    fens = [r[3] for rows in trees for r in rows]
    with gzip.open(OUT / "settled.txt.gz", "rt") as f:
        h, s, hq, sq = np.array([line.split() for line in f], float).T
    judged = {"H112 as shipped": (h, hq)}
    models = [(n, OUT/f"{n}.envnet") for n in [*CONTROLS, *RUNS]]
    for name, path in models:
        cache = OUT / f"judged-{path.stem}.npy"
        if not cache.exists():
            def run(part):
                out = subprocess.run([OUT/"player.exe", NET, "settle"], input="\n".join(part)+"\n", text=True, check=True,
                                     capture_output=True, env=dict(os.environ, ROOTWISE_JUDGE=str(path)),
                                     creationflags=0x4000).stdout
                return np.array([x.split() for x in out.splitlines()], float)
            size = len(fens)//40+1
            with ThreadPoolExecutor(a.j) as pool:
                got = np.concatenate(list(pool.map(run, [fens[i:i+size] for i in range(0, len(fens), size)])))
            assert np.array_equal(got[:, 0], h)
            np.save(cache, got[:, [4, 3]])
        judged[name] = np.load(cache).T
    print("error against Stockfish inside unseen trees; each judge gets its own slope and tempo")
    print("judge                    static sd   after captures sd   same-mover pairs in Stockfish's order: static, after captures")
    for name, (x, xq) in judged.items():
        cols = []
        order = []
        for v, t in ((x, s), (xq, sq)):
            at, num, den, res, good = 0, 0., 0., [], []
            parts = []
            for rows in trees:
                i = slice(at, at+len(rows))
                at += len(rows)
                black = np.array([r[3].split()[1] == "b" for r in rows])
                sign = np.where(black, -1., 1.)
                b, y = (np.clip(z[i], -1500, 1500) for z in (v, t))
                for z in (b, y):
                    z -= (z[black].mean()+z[~black].mean())/2
                b, y = b*sign, y*sign
                b, y = b-b.mean(), y-y.mean()
                num += b @ y
                den += b @ b
                parts.append((b, y, black))
            slope = num/den
            rng = np.random.default_rng(3)
            for b, y, black in parts:
                e = (y-slope*b).clip(-400, 400)
                res.append((e**2).mean())
                j, k = rng.integers(len(b), size=(2, 1500))
                ok = (black[j] == black[k]) & (np.abs(y[j]-y[k]) >= 20)
                good.append(np.mean((b[j]-b[k])[ok]*(y[j]-y[k])[ok] > 0))
            cols.append(np.mean(res)**.5)
            order.append(100*np.mean(good))
        print(f"{name:22s} {cols[0]:10.1f} {cols[1]:15.1f} {order[0]:32.1f}% {order[1]:10.1f}%")


if __name__ == "__main__":
    main()
