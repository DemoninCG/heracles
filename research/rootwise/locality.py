"""How much of the evaluator's error belongs to one search tree?

Reads the readout study's sampled neural writes (H112 activations of both
views, H, Stockfish static S, search order) and fits a correction for ONE root
from positions met early in its own search. Scores it on positions met later.
Nothing here plays chess. It measures opportunity only.

    python -B research/rootwise/locality.py
"""

import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "readout"))
from collect import TYPE, fields, groups, score  # noqa: E402
from model import OUT as READOUT, original  # noqa: E402

CLIP = 400


def load(split):
    return np.memmap(READOUT / f"{split}.dat", dtype=TYPE, mode="r")


def roots(data):
    ident = data["fields"][:, 0]
    edge = np.r_[0, 1 + np.flatnonzero(ident[1:] != ident[:-1]), len(ident)]
    return list(zip(edge, edge[1:]))


def contributions(rows, table):
    """The 224 addends of the shipped readout in cp, us then them."""
    head = groups(fields(rows))
    lane = np.arange(112)
    us = table[(2*head)[:, None], lane, rows["q"][:, :112]]
    them = table[(2*head+1)[:, None], lane, rows["q"][:, 112:]]
    side = rows["fields"][:, 6]
    # Stored views are White, Black. Swap to us, them.
    q = np.concatenate([rows["q"][:, :112], rows["q"][:, 112:]], 1)
    del us, them
    u = np.where(side[:, None] == 0, q[:, :112], q[:, 112:])
    t = np.where(side[:, None] == 0, q[:, 112:], q[:, :112])
    a = table[(2*head)[:, None], lane, u]
    b = table[(2*head+1)[:, None], lane, t]
    return u, t, a/16, b/16


def ridge(x, y, lam):
    # Dual form: rows are fewer than, or comparable to, columns.
    k = x @ x.T
    k[np.diag_indices_from(k)] += lam
    return x.T @ np.linalg.solve(k, y)


def main():
    _, table = original()
    data = load("measure")
    spans = roots(data)
    # Check the view order against the shipped score before using it.
    probe = data[:2000]
    u, t, a, b = contributions(probe, table)
    bias, _ = original()
    x = fields(probe)
    direct = ((16*(a.sum(1)+b.sum(1))).round().astype(int) + bias[groups(x)] >> 4) + x["material"]
    order = "white/black" if np.array_equal(direct, x["h"]) else None
    if order is None:
        # q may already be us/them
        q = probe["q"]
        lane = np.arange(112)
        head = groups(x)
        s = (table[(2*head)[:, None], lane, q[:, :112]].sum(1)
             + table[(2*head+1)[:, None], lane, q[:, 112:]].sum(1) + bias[head] >> 4) + x["material"]
        assert np.array_equal(s, x["h"]), "unknown activation order"
        order = "us/them"
    print("activation order:", order, "| roots", len(spans), "| rows", len(data))

    labels = (0, 25, 50, 100, 200, 400)
    lams = (30., 100., 300., 1000.)
    models = ("offset", "readout")
    out = {(m, n, l): [] for m in models for n in labels for l in lams}
    base, live, share = [], [], []
    for first, end in spans:
        rows = np.array(data[first:end])
        x = fields(rows)
        keep = np.abs(x["s"].astype(int)-x["h"]) < 2000
        rows, x = rows[keep], {k: v[keep] for k, v in x.items()}
        node = x["node"].astype(np.int64) & 0xffff
        early = np.flatnonzero(node < 8192)
        late = np.flatnonzero(node >= 8192)
        if len(early) < 100 or len(late) < 100:
            continue
        r = (x["s"].astype(float)-x["h"]).clip(-CLIP, CLIP)
        sign = 1.-2*x["side"]
        q = rows["q"].astype(np.float32)/127
        if order == "white/black":
            us = np.where(x["side"][:, None] == 0, q[:, :112], q[:, 112:])
            th = np.where(x["side"][:, None] == 0, q[:, 112:], q[:, :112])
        else:
            us, th = q[:, :112], q[:, 112:]
        # Two constants: who stands better (White oriented) and the tempo.
        c = np.stack([sign, np.ones_like(sign)], 1)
        phi = np.concatenate([us, th], 1)
        phi -= phi[early].mean(0)
        phi = np.concatenate([phi*4, c*4], 1)
        # What the search can feel: remove the White-oriented mean of the test set.
        def within(e):
            w = e*sign[late]
            return float(((w-w.mean())**2).mean())
        base.append(within(r[late]))
        rng = np.random.default_rng(int(x["id"][0]))
        order_early = rng.permutation(early)
        for n in labels:
            if n > len(early):
                pick = early
            else:
                pick = order_early[:n]
            for l in lams:
                for m, f in (("offset", c*4), ("readout", phi)):
                    p = f[late] @ ridge(f[pick], r[pick], l) if n else 0*r[late]
                    out[m, n, l].append(within(r[late]-p))
        on = rows["q"] > 0
        live.append([on.mean()*224, (on.mean(0) > 0).sum(), (on.mean(0) > .01).sum(),
                     (on.mean(0) > .05).sum(), (on.mean(0) > .25).sum()])
        # Variation of each lane's contribution inside this tree.
        _, _, a, b = contributions(rows, table) if order == "white/black" else (0, 0, *addends(rows, x, table))
        v = np.sort(np.concatenate([a, b], 1).var(0))[::-1]
        share.append(np.cumsum(v)[[15, 31, 47, 63, 95, 127]]/max(v.sum(), 1e-9))
    base = np.array(base)
    print(f"roots used {len(base)}; within-tree mean squared S-H on later positions {base.mean():.0f} cp^2")
    result = dict(base=float(base.mean()), roots=len(base))
    for m in models:
        for n in labels[1:]:
            best = min(lams, key=lambda l: np.mean(out[m, n, l]))
            e = np.array(out[m, n, best])
            d = 1-e.mean()/base.mean()
            boot = np.random.default_rng(1).integers(len(e), size=(2000, len(e)))
            ci = np.percentile(1-e[boot].mean(1)/base[boot].mean(1), [2.5, 97.5])
            print(f"  {m:8s} labels {n:4d} ridge {best:6.0f}: error {e.mean():7.0f}  "
                  f"removed {100*d:5.1f}% [{100*ci[0]:.1f}, {100*ci[1]:.1f}]")
            result[f"{m}-{n}"] = [float(e.mean()), float(d), *map(float, ci)]
    live = np.array(live)
    print("lanes on per position %.1f; ever on in tree %.1f; >1%% %.1f; >5%% %.1f; >25%% %.1f of 224" % tuple(live.mean(0)))
    print("share of within-tree lane variance in the top 16/32/48/64/96/128 lanes:",
          np.round(np.mean(share, 0), 3))
    result["lanes"] = live.mean(0).tolist()
    result["variance"] = np.mean(share, 0).tolist()
    (HERE / "locality.json").write_text(json.dumps(result, indent=1)+"\n")


def addends(rows, x, table):
    head = groups(x)
    lane = np.arange(112)
    a = table[(2*head)[:, None], lane, rows["q"][:, :112]]/16
    b = table[(2*head+1)[:, None], lane, rows["q"][:, 112:]]/16
    return a, b


if __name__ == "__main__":
    main()
