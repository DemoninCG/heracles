"""USCF <-> FIDE by year from pairs.csv (match.py): Chess Life annual lists against the FIDE list of the same January."""
import csv, sys
import numpy as np
from equate import boot, fit, usmap

FLOOR = {1998: 2000}


def pairs(path="pairs_86_91.csv", prov=False):
    out = []
    for r in csv.DictReader(open(path)):
        if r["status"] == "ok" and (prov or r["provisional"] == "0"):
            out.append((int(r["year"]), r["name"], int(r["fide"]), int(r["uscf"]), r["title"]))
    return out


if __name__ == "__main__":
    P = pairs(); at = (2100, 2200, 2300, 2400, 2500, 2600)
    print("USCF minus FIDE at true FIDE strength", at)
    for y in sorted({p[0] for p in P}):
        q = [p for p in P if p[0] == y]; f, u = (np.array([p[k] for p in q], float) for k in (2, 3)); fl = FLOOR.get(y, 2200)
        k = f >= fl; d0 = (u - f)[k]; w = np.abs(d0 - np.median(d0)) < 300
        t, d, e, _ = boot(f[k][w], u[k][w], fl, 100, at)
        print(y, f"n {k.sum()} (dropped {(~w).sum()}), mean {d0[w].mean():+.0f} median {np.median(d0):+.0f} sd {d0[w].std():.0f} |", " ".join(f"{a:+.0f}+-{b:.0f}" for a, b in zip(d, e)))
