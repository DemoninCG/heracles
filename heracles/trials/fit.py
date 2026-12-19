#!/usr/bin/env python3
"""Frozen QA128 head experiment: point-only F/A and contrast-trained D/AD."""
import argparse
from collections import Counter
import ctypes as ct
import json
import math
import multiprocessing as mp
import subprocess
import numpy as np

from integer import HOME, OUT, ROW, arrays, export

BASE = (HOME / "engine/nnue_data.h").read_text()
WEIGHTS = arrays(BASE)
INIT = np.r_[WEIGHTS["NNUE_W1"], WEIGHTS["NNUE_B1"], np.zeros(3072)].astype("f")
SCALE = np.log(10) / 400
N_HEAD = 776


def sigmoid(x):
    return 1 / (1 + np.exp(-SCALE * x))


def features(fens, arm="Bcheck"):
    return np.frombuffer(subprocess.check_output([OUT / arm / "features"],
                         input=("\n".join(fens) + "\n").encode()), dtype=ROW).copy()


def prepare(refresh=None, save=True):
    labels = {tuple(x[:3]): x[3:] for x in map(json.loads, (OUT/"labels.jsonl").read_text().splitlines())}
    pool = json.loads((OUT/"sample.json").read_text())
    # Freeze the original deep sample. A later refresh must not affect
    # either the depth allowance or which training pairs survive.
    deep = {tuple(job) for job in json.loads((OUT/"rechecks-calls.json").read_text())["planned"]}
    pts = [r[-1] for r in pool["points"]]
    def good(y):
        return y[-1] in ("wdl", "logistic")
    def cp(who, d, fen):
        return labels[who, d, fen][0]
    pts = [f for f in pts if good(labels["pat", 6, f]) and good(labels["sf", 8, f])]
    visits = features(pts)
    # Fit a symmetrical, zero-anchored quantile map using only new visits.
    sf = np.array([cp("sf", 8, f) for f in pts])
    pat = np.array([cp("pat", 6, f) for f in pts])
    xs, counts = np.unique(abs(sf), return_counts=True)
    mids = counts.cumsum() - (counts + 1) / 2
    ys = np.interp(mids, np.arange(len(sf)), np.sort(abs(pat)))
    assert xs[0] == 0
    ys[0] = 0
    def mapped(v):
        return np.sign(v)*np.interp(abs(v), xs, ys)
    prob = (sigmoid(pat) + sigmoid(mapped(sf))) * .5
    visits["label"] = np.rint(np.log(prob/(1-prob)) / SCALE) * np.where(visits["side"], -1, 1)
    if refresh is None and save:
        np.save(OUT/"visits.npy", visits)
    drift = []
    for row in pool["pairs"]:
        a, b = row[-4:-2]
        if ("sf", 14, a) not in deep or ("sf", 14, b) not in deep:
            continue
        if all(good(labels["sf", d, f]) for d in (10, 14) for f in (a, b)):
            gaps = [1.57*(mapped(cp("sf", d, b))-mapped(cp("sf", d, a))) for d in (10, 14)]
            drift.append(abs(gaps[0]-gaps[1]))
    allowance = float(np.median(drift))
    if refresh is not None:
        deep = labels.keys()
    keep = []
    counts = Counter()
    for row in (pool["pairs"] if refresh is None else refresh):
        root, st, dep, va, vb, later, ka, kb = map(int, row[:8])
        a, b, la, lb = row[-4:]
        if not all(good(labels["sf", 10, f]) for f in (a,b,la,lb)):
            counts["non-cp"] += 1
            continue
        sa, sb = (-1)**ka, (-1)**kb
        gap = 1.57 * (mapped(cp("sf", 10, b)) - mapped(cp("sf", 10, a)))
        leaf_gap = sa*cp("sf", 10, la) - sb*cp("sf", 10, lb)
        if gap*leaf_gap <= 0 or abs(gap) <= allowance:
            counts["unstable"] += 1
            continue
        if all(("sf", 14, f) in deep for f in (a,b)):
            if not all(good(labels["sf", 14, f]) for f in (a,b)) or gap*(cp("sf",14,b)-cp("sf",14,a)) <= 0:
                counts["drift"] += 1
                continue
        margin = min(50, abs(gap)-allowance)
        weight = min(1, .1 + 4 * abs(labels["sf",10,a][1]-labels["sf",10,b][1]))
        if np.sign(gap)*(va - vb) < margin:
            counts["active"] += 1
        if gap*(va-vb) < 0:
            counts["reversed"] += 1
        keep.append((root, la, lb, np.sign(gap)*sa, -np.sign(gap)*sb, margin, weight, sa*va, sb*vb))
    freq = Counter(k[0] for k in keep)
    pairs = features([fen for row in keep for fen in row[1:3]],
                     "Bcheck" if refresh is None else "ADfull").reshape(-1, 2)
    np.testing.assert_array_equal(pairs["raw"], np.array([r[-2:] for r in keep]))
    target = np.array([[*row[3:6], row[6]/freq[row[0]]] for row in keep], dtype="f")
    target[:, 3] /= target[:, 3].mean()
    if refresh is None and save:
        np.savez(OUT/"contrasts.npz", pairs=pairs, target=target)
    print("visits", len(visits), "rechecks", len(drift), "allowance", allowance, "pairs",
          len(keep), "roots", len(freq), counts, flush=True)
    return pairs, target, np.array([row[0] for row in keep]), [row[1:3] for row in keep]


def point_targets(rows):
    p = sigmoid(rows["label"].astype(float))
    r = rows["result"]
    p = np.where(r < 0, p, p*.88 + .06*r)
    return np.where(rows["side"], 1-p, p).astype("f")


class Kernel:
    def __init__(self):
        self.lib = ct.CDLL(str(OUT / "head.so"))
        ptr = np.ctypeslib.ndpointer(flags="C_CONTIGUOUS")
        self.lib.expand.argtypes, self.lib.expand.restype = [ptr], None
        for f in (self.lib.point, self.lib.contrast):
            f.argtypes, f.restype = [ptr, ptr, ct.c_int, ptr], ct.c_double

    def grad(self, rows, y, contrast=False):
        g = np.zeros_like(INIT)
        f = self.lib.contrast if contrast else self.lib.point
        return f(rows, y, len(rows), g), g


def regularize(d):
    # Penalize kinks in the residual and disagreement across adjacent phases.
    a = np.pad(d.reshape(8,96,4), ((0,0),(0,0),(1,1)))
    h = np.array([1,1,2,2,2], dtype="f")
    slope = np.diff(a, axis=2)/h
    kink = np.diff(slope, axis=2)
    grad = np.zeros_like(slope)
    grad[:,:,1:] += kink
    grad[:,:,:-1] -= kink
    grad = -np.diff(grad/h, axis=2)
    phase = np.diff(a[:,:,1:-1], axis=0)
    grad[1:] += .5*phase
    grad[:-1] -= .5*phase
    return (grad.ravel()+.15*d) * 2e-10


def fit(task):
    name, seed, full, epochs = task
    k = Kernel()
    rng = np.random.default_rng(seed)
    data = np.load(OUT/"contrasts.npz")
    pairs, target = data["pairs"], data["target"]
    legacy = np.memmap(OUT/"anchors.raw", dtype=ROW, mode="r")
    # Reserve 30k rows even at full scale. FE already saw the original
    # corpus, so this is a drift check, never an independent strength test.
    n = len(legacy) - 30000 if full else 500000
    add = np.load(OUT/"visits.npy") if name != "Legacy" else legacy[:0]
    # Fixed draw and validation slice; seeds affect order only.
    order = np.random.default_rng(321217).permutation(len(legacy))
    test = legacy[order[-30000:]]
    train = np.concatenate((legacy[order[:n-len(add)]], add))
    labels, val = point_targets(train), point_targets(test)
    model = INIT.copy()
    k.lib.expand(model)
    l0, pg = k.grad(train[:50000], labels[:50000])
    before, dg = k.grad(pairs, target, True)
    lam = .1*np.linalg.norm(pg[:N_HEAD])/np.linalg.norm(dg[:N_HEAD])
    if "D" not in name:
        lam = 0
    bent = "A" in name
    m, v, step = np.zeros_like(model), np.zeros_like(model), 0
    lr = np.where(np.arange(len(model)) < N_HEAD, 3.0, .30 if bent else 0.).astype("f")
    if full:
        lr *= .3
    loss = []
    batch = 8192 if not full else 16384
    blocks = math.ceil(n/batch)
    initial = k.grad(test, val)[0]
    for epoch in range(epochs):
        eta = .10 + .90*math.cos(math.pi * epoch / (2*epochs))**2
        idx = rng.permutation(n)
        pi = rng.permutation(len(pairs))
        for i, (x, y) in enumerate(zip(np.array_split(idx, blocks), np.array_split(pi, blocks))):
            k.lib.expand(model)
            _, grad = k.grad(train[x], labels[x])
            if lam and len(y):
                grad += lam*k.grad(pairs[y], target[y], True)[1]
            if bent:
                grad[N_HEAD:] += regularize(model[N_HEAD:])
            step += 1
            m = .9*m + .1*grad
            v = .999*v + .001*grad*grad
            model -= lr*eta*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-13)
            np.clip(model[:N_HEAD], -30000, 30000, out=model[:N_HEAD])
            np.clip(model[N_HEAD:], -127, 127, out=model[N_HEAD:])
        k.lib.expand(model)
        loss.append([k.grad(test, val)[0], k.grad(pairs, target, True)[0]])
    path = OUT / (name + ("full" if full else str(seed)))
    path.with_suffix(".h").write_text(export(BASE, model[:768], model[768:776], model[776:] if bent else None))
    path.with_suffix(".json").write_text(json.dumps(dict(name=name, seed=seed, n=n, batch=batch,
        lam=float(lam), start=[initial,before], losses=loss, step=step)))
    print(path.name, "point", round(initial,7), round(loss[-1][0],7), "pair", round(before,4),
          round(loss[-1][1],4), "lambda", lam, "max bend", np.max(abs(model[N_HEAD:])), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("arms", nargs="*", default=["F","A","D","AD"])
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    subprocess.run(["gcc", "-O3", "-march=native", "-fPIC", "-shared", HOME/"trials/head.c",
                    "-lm", "-o", OUT/"head.so"], check=True)
    if args.prepare:
        prepare()
    jobs = [(name, seed, args.full, 40 if args.full else 10) for name in args.arms
            for seed in ([1] if args.full or name == "Legacy" else [1, 2])]
    with mp.Pool(min(len(jobs), args.workers)) as pool:
        pool.map(fit, jobs)
