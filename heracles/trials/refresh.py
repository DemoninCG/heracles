#!/usr/bin/env python3
"""Check the four frozen heads on new frontiers sampled under AD."""
import argparse
import json
import random

import numpy as np

from campaign import records, deck
from fit import prepare
from grade import interval
from integer import arrays, lut, OUT
from judge import label, ledger


def evaluate(pairs, target, roots, leaves):
    scores = {}
    train = deck("train")
    clusters = [train[r]["cluster"] for r in roots]
    for name in ("Bcheck", "Ffull", "Afull", "Dfull", "ADfull"):
        a = arrays((OUT/name/"heracles/engine/nnue_data.h").read_text())
        k = pairs["bucket"]
        terms = lut(a)[k[:,:,None], np.arange(96), pairs["q"]]
        values = pairs["mat"] + ((a["NNUE_B1"][k] + terms.sum(-1)) >> 4)
        if name == "ADfull":
            np.testing.assert_array_equal(values, pairs["raw"])
        g = (values*target[:,:2]).sum(1)
        loss = np.maximum(0, target[:,2]-g)**2 * target[:,3]/2500
        scores[name] = loss
        print(name, "loss", round(loss.mean(),6), "reversed", (g < 0).sum(),
              "tied", (g == 0).sum(), "active", (g < target[:,2]).sum())
    for name in ("Bcheck", "Ffull", "Afull", "Dfull"):
        delta = 1000*(scores["ADfull"]-scores[name])
        print("AD minus",name,"loss ×1000",round(delta.mean(),3), interval(delta, clusters))
    np.savez(OUT/"refresh.npz", roots=roots, target=target, pairs=pairs, leaves=leaves, **scores)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    rows = list(records(OUT/"ADfull/train-1600-2000-102400.tsv"))
    assert [r["R"][0] for r in rows] == list(range(1600,2000))
    pairs = [[r["R"][0], *d] for r in rows for d in r["D"]]
    old = json.loads((OUT/"sample.json").read_text())["pairs"]
    assert len(old) + len(pairs) <= 8000
    keys = {tuple(fen.split()[:2]) for p in old for fen in p[-4:]}
    fresh = [p for p in pairs if not any(tuple(f.split()[:2]) in keys for f in p[-4:])]
    print("mined", len(pairs), "no old child/leaf", len(fresh))
    label([("sf",10,f) for row in fresh for f in row[-4:]], args.workers, "refresh", 4*len(fresh))
    data = ledger()
    rng = random.Random(321217)
    shuffled = fresh.copy()
    rng.shuffle(shuffled)
    disputed, ordinary = [], []
    for row in shuffled:
        ca, cb = [data["sf",10,pos][0] for pos in row[-4:-2]]
        (disputed if (cb-ca)*(int(row[3])-int(row[4])) < 0 else ordinary).append(row)
    sample = disputed[:239] + ordinary[:239]
    label([("sf",14,f) for row in sample for f in row[-4:-2]], args.workers, "refresh-deep", 956)
    evaluate(*prepare(fresh))
