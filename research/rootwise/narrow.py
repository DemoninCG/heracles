"""Can a few lanes, chosen for one root, stand in for all 224 in its tree?

Choose lanes and fit the compensation on the first half of a search, against
H's own score (no teacher). Report the error on the second half. The control
chooses one fixed set of lanes for every root from the separate fit histories.

    python -B research/rootwise/narrow.py
"""

import json

import numpy as np

from locality import HERE, addends, load, ridge, roots
from collect import fields
from model import original


def terms(rows, table):
    a, b = addends(rows, fields(rows), table)
    return np.concatenate([a, b], 1)


def main():
    _, table = original()
    # Fixed choice: largest mean within-tree variance over 512 other roots.
    data = load("fit")
    total = np.zeros(224)
    for first, end in roots(data)[:4096:8]:
        total += terms(np.array(data[first:end]), table).var(0)
    fixed = np.argsort(total)[::-1]

    data = load("measure")
    sizes = (16, 24, 32, 48, 64, 80, 96, 128)
    out = {(how, k): [] for how in ("root", "fixed") for k in sizes}
    live = {k: [] for k in sizes}
    whole, teacher = [], []
    for first, end in roots(data):
        rows = np.array(data[first:end])
        x = fields(rows)
        node = x["node"].astype(int) & 0xffff
        early, late = np.flatnonzero(node < 8192), np.flatnonzero(node >= 8192)
        if len(early) < 100 or len(late) < 100:
            continue
        t = terms(rows, table)
        full = t.sum(1)
        sign = 1.-2*x["side"]
        order = np.argsort(t[early].var(0))[::-1]
        c = np.stack([np.ones(len(rows)), sign], 1)*4
        for how, rank in (("root", order), ("fixed", fixed)):
            for k in sizes:
                lanes = rank[:k]
                part = t[:, lanes].sum(1)
                q = rows["q"][:, lanes].astype(np.float32)/127*4
                phi = np.concatenate([q-q[early].mean(0), c], 1)
                w = ridge(phi[early], (full-part)[early], 3.)
                e = (full-part-phi @ w)[late]
                out[how, k].append((e**2).mean())
                if how == "root":
                    live[k].append((rows["q"][:, lanes] > 0).sum(1).mean())
        whole.append(full[late].var())
        r = (x["s"].astype(float)-x["h"]).clip(-400, 400)[late]
        teacher.append((r**2).mean())
    print(f"{len(whole)} roots. RMS neural score within a tree {np.mean(whole)**.5:.0f} cp; "
          f"RMS distance from the teacher {np.mean(teacher)**.5:.0f} cp")
    print("lanes   chosen per root: mean RMS error (90th percentile root)   one fixed set   on per position")
    result = {}
    for k in sizes:
        a, b = np.sqrt(out["root", k]), np.sqrt(out["fixed", k])
        print(f"{k:5d}   {np.sqrt(np.mean(a**2)):6.1f} ({np.percentile(a, 90):5.1f})   "
              f"{np.sqrt(np.mean(b**2)):6.1f} ({np.percentile(b, 90):5.1f})   {np.mean(live[k]):5.1f}")
        result[k] = [float(np.sqrt(np.mean(a**2))), float(np.sqrt(np.mean(b**2))), float(np.mean(live[k]))]
    (HERE/"narrow.json").write_text(json.dumps(result)+"\n")


if __name__ == "__main__":
    main()
