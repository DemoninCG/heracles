"""Which kind of root-specific change explains the teacher best?

Collect evaluated boards from 32,768-count searches, then fit each class on
positions met before count 16,384 and test on those met after it. The question
is what a compiler running once per move should be allowed to rewrite.

    python -B research/rootwise/classes.py --collect
    python -B research/rootwise/classes.py
"""

import argparse
import gzip
import json
import subprocess

import numpy as np

from locality import CLIP, HERE, ridge
from make import NET, OUT, ROOT
from model import ENGINE, nnue_lanes, original

FILE = OUT / "boards.txt.gz"
PIECE = {c: i for i, c in enumerate("PNBRQKpnbrqk")}
BUCKET = np.array([0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7])
POINTS = np.array([94, 338, 353, 518, 981, 0])
WEIGHT = np.array([0, 1, 1, 2, 4, 0])


def collect(n):
    with gzip.open(ROOT / "research/live/dev.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f][:n]
    text = "".join(f"new\n{fen}\n" for fen in fens)
    out = subprocess.run([OUT / "player.exe", NET, "32768", "dump:1000"], input=text, text=True,
                         capture_output=True, check=True, creationflags=0x4000).stdout
    with gzip.open(FILE, "wt") as f:
        f.write(out)


def board(fen):
    """64 codes, a1 first; 12 is empty."""
    cells = np.full(64, 12, np.int8)
    for r, row in enumerate(fen.split()[0].split("/")):
        c = 0
        for ch in row:
            if ch.isdigit():
                c += int(ch)
            else:
                cells[8*(7-r)+c] = PIECE[ch]
                c += 1
    return cells


def groups():
    rows, out = [], []
    with gzip.open(FILE, "rt") as f:
        for line in f:
            if line[0] in "r[":
                if rows:
                    out.append(rows)
                rows = []
                continue
            node, h, s, fen = line.rstrip("\n").split("\t")
            rows.append((int(node), int(h), int(s), fen))
    return out


def view(cells, black, net):
    """Sums of the input layer from one player's side, and that view's board."""
    b = cells.copy()
    if black:
        b = b[:, np.arange(64) ^ 56]
        b = np.where(b < 12, (b+6) % 12, 12)
    king = (b == 5).argmax(1)
    flip = (king & 7) >= 4
    b[flip] = b[flip][:, np.arange(64) ^ 7]
    w = np.concatenate([net.w0, np.zeros((1, 64, 112), net.w0.dtype)])
    return b, net.b0 + w[b, np.arange(64)].sum(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--collect", action="store_true")
    p.add_argument("--n", type=int, default=160)
    a = p.parse_args()
    if a.collect:
        collect(a.n)
        return
    net = nnue_lanes.Network(ENGINE / "nnue_data_v33.h")
    bias, table = original()
    names = ("H", "tempo", "readout", "squares", "squares + readout", "hidden sums", "pairs of pieces")
    err = {k: [] for k in names}
    same = {k: [] for k in names}
    diff = []
    for rows in groups():
        node = np.array([r[0] for r in rows])
        early, late = np.flatnonzero(node < 16384), np.flatnonzero(node >= 16384)
        if len(early) < 200 or len(late) < 200:
            continue
        early = np.random.default_rng(len(rows)).permutation(early)[:400]
        h, s = (np.array([r[k] for r in rows], float) for k in (1, 2))
        cells = np.stack([board(r[3]) for r in rows])
        black = np.array([r[3].split()[1] == "b" for r in rows])
        sign = np.where(black, -1., 1.)
        (_, zw), (_, zb) = view(cells, False, net), view(cells, True, net)
        us, th = np.where(black[:, None], zb, zw), np.where(black[:, None], zw, zb)
        q = np.concatenate([us, th], 1).clip(0, 127).astype(np.float32)
        count = np.stack([(cells == k).sum(1) for k in range(13)], 1)
        head = BUCKET[(count[:, :12] @ np.tile(WEIGHT, 2)).clip(0, 24)]
        lane = np.arange(112)
        total = (table[(2*head)[:, None], lane, q[:, :112].astype(int)].sum(1)
                 + table[(2*head+1)[:, None], lane, q[:, 112:].astype(int)].sum(1) + bias[head]) >> 4
        mat = (count[:, :6]-count[:, 6:12]) @ POINTS * sign
        assert np.mean(total+mat == h) > .97, "the reconstruction must agree with the engine"
        diff.append(np.mean((cells != board(rows[0][3])).sum(1)))
        r = (s-h).clip(-CLIP, CLIP)
        c = np.stack([sign, np.ones_like(sign)], 1).astype(np.float32)*4
        # White-oriented occupancy, multiplied by the mover's sign.
        occ = (cells[:, :, None] == np.arange(12)).reshape(len(rows), -1).astype(np.float32)
        squares = (occ-occ[early].mean(0))*sign[:, None]
        z = np.concatenate([us, th], 1).astype(np.float32)/127*4
        used = np.flatnonzero((occ[early].mean(0) > .02) & (occ[early].mean(0) < .98))
        i, j = np.triu_indices(len(used), 1)
        pairs = occ[:, used][:, i]*occ[:, used][:, j]
        pairs = pairs[:, (pairs[early].mean(0) > .04)]
        pairs = (pairs-pairs[early].mean(0))*sign[:, None]
        lanes = q/127*4
        lanes = lanes-lanes[early].mean(0)
        design = {"tempo": (c, 300.), "readout": (np.hstack([lanes, c]), 100.),
                  "squares": (np.hstack([2*squares, c]), 60.),
                  "squares + readout": (np.hstack([2*squares, lanes, c]), 100.),
                  "hidden sums": (np.hstack([z-z[early].mean(0), c]), 100.),
                  "pairs of pieces": (np.hstack([2*squares, pairs, c]), 200.)}
        rng = np.random.default_rng(5)
        i, j = rng.choice(late, 800), rng.choice(late, 800)
        ok = (sign[i] == sign[j]) & (np.abs(s[i]-s[j]) >= 20)
        i, j = i[ok], j[ok]
        for k in names:
            d = 0*h if k == "H" else design[k][0] @ ridge(design[k][0][early].astype(float), r[early], design[k][1])
            e = ((r-d)*sign)[late]
            err[k].append(((e-e.mean())**2).mean())
            g = ((h+d)[i]-(h+d)[j])*(s[i]-s[j])
            same[k].append(np.mean((g > 0)+.5*(g == 0)))
    base = np.array(err["H"])
    print(f"{len(base)} roots, 400 lessons each; {np.mean(diff):.1f} squares differ from the first sampled board on average")
    print("class of change       later error (removed)      same-mover pairs ordered like the teacher")
    for k in names:
        e, d = np.array(err[k]), np.array(same[k])-np.array(same["H"])
        print(f"{k:20s} {e.mean():7.0f} ({100*(1-e.mean()/base.mean()):+5.1f}%)   {100*np.mean(same[k]):6.2f}%"
              f" ({100*d.mean():+.2f} +- {196*d.std()/len(d)**.5:.2f})")


if __name__ == "__main__":
    main()
