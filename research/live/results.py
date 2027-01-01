"""Recount policy differences on matched histories with cluster uncertainty."""

import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from positions import HERE, read
from grade import plays


def ci(x, group):
    value = np.asarray(x, dtype=float)
    center = value.mean()
    _, cluster = np.unique(group, return_inverse=True)
    direct = np.bincount(cluster, value-center)
    k = len(direct)
    se = np.sqrt(direct @ direct * k/(k-1)) / len(x)
    return center, center-1.96*se, center+1.96*se


def fmt(values, cluster):
    avg, lo, hi = ci(values, cluster)
    return f"{avg:+.3f} [{lo:+.3f},{hi:+.3f}]"


def vote(diff, threshold):
    thresholded = np.where(abs(diff) >= threshold, np.sign(diff), 0)
    return ((thresholded > 0).sum(axis=1) >= 2).astype(int) - ((thresholded < 0).sum(axis=1) >= 2)


def measure(groups, scores, a, b, sensitivity=False):
    """a versus b. One row per turn irrespective of the number of nominees."""
    sf = np.asarray([(v[x]["S"][4]-v[y]["S"][4])/20 for v, x, y in zip(scores, a, b, strict=True)])
    diff = np.asarray([[v[x][k][0]-v[y][k][0] for k in "PRV"]
                       for v, x, y in zip(scores, a, b, strict=True)])
    panel = vote(diff, 20)
    changes = sum(x != y for x, y in zip(a, b, strict=True))
    print(f"{changes:4} | {sum(sf>0):3}/{sum(sf<0):3} {fmt(sf,groups):26} | "
          f"{sum(panel>0):3}/{sum(panel<0):3} {fmt(panel*100,groups)}")
    if sensitivity:
        large = np.argsort(-abs(sf))[:5]
        print("   biggest absolute SF swings", [(int(i), float(sf[i])) for i in large],
              "without those five", round(np.delete(sf, large).mean(), 4))
        print("   net preference 0 and 50 cp", *(fmt(100*vote(diff, t), groups) for t in (0, 50)))
        print("   per judge, ignoring differences below 20 cp",
              np.sign(np.where(abs(diff) >= 20, diff, 0)).sum(axis=0).tolist())
    return sf, panel


def compare(cases, batches, grades, contrasts, details=()):
    policies = {}
    n = len(cases)
    scores = [{} for _ in cases]
    for batch in batches:
        assert len(batch) == n
        for name in batch[0]:
            if name in ("id", "meta", "audit", "done", "stops"):
                continue
            labels = [r[name][0] for r in batch]
            assert policies.get(name, labels) == labels
            policies[name] = labels
        assert all(a["id"] == b["id"] for a, b in zip(cases, batch))
    for batch in grades:
        for i, (case, row) in enumerate(zip(cases, batch, strict=True)):
            assert case["id"] == row["id"]
            for m, v in row["scores"].items():
                assert scores[i].get(m, v) == v
                scores[i][m] = v
    groups = np.array([c["cluster"] for c in cases])
    print(n, "turns,", len(set(groups)), "clusters,", sum(map(len, scores)), "distinct children")
    print("treatment vs control       changes | SF better/worse, pp per turn | panel better/worse, net per 100")
    for a, b in contrasts:
        print(f"{a:15} {b:13}", end="")
        measure(groups, scores, policies[a], policies[b], (a, b) in details)


def comparisons(kind, rows):
    cols = list(rows[0])
    if kind == "trace":
        main = [("twice", "H"), ("S", "H"), ("range8r", "twice"), ("range8r", "duo8r"),
                ("range8r", "random8r"), ("range64f", "duo64f"), ("range64f", "random64f")]
        main += [(k, "H" if k.endswith("r") else "twice") for k in cols if k[-2:] in ("8r","8f","4r","4f")]
        return main, {("S","H"), ("twice","H"), ("range8r","H"), ("range64f","twice")}
    if kind == "active":
        main = [("twice","H"), ("all","H"), ("main","H"), ("q","H"), ("q","main"),
                ("both64","window64"), ("both64","two64"), ("both64","timing64"),
                ("both64","twice")]
        main += [(k, "H") for k in cols if k.endswith(("8","64","256","c24")) and not k.startswith("zero")]
        return main, {("both64","H"), ("all","H"), ("main","H"), ("q","H")}
    if kind == "audit":
        return [(k, "H") for k in cols if k.endswith(("Teach", "Plus", "Minus"))], set()
    raise ValueError(kind)


def report(split, kind, cap):
    cases = read(HERE / f"{split}.jsonl.gz")
    tag = f"{split}-{kind}-{cap}"
    groups = [read(HERE / f"{tag}.jsonl.gz")]
    scores = [read(HERE / f"{tag}-grades.jsonl.gz")]
    if kind == "audit":
        groups.append(read(HERE / f"{split}-trace-{cap}.jsonl.gz"))
        scores.append(read(HERE / f"{split}-trace-{cap}-grades.jsonl.gz"))
    for data, g in zip(groups, scores):
        assert all(plays(d) == sorted(v["scores"]) for d,v in zip(data,g,strict=True))
    contrasts, detail = comparisons(kind, groups[0])
    compare(cases, groups, scores, contrasts, detail)
    for name in "SRVP":
        entries = [entry[name] for r in scores[0] for entry in r["scores"].values()]
        print(name, "queries incl terminals", len(entries), "depths", dict(Counter(e[1] for e in entries)),
              "mean nodes", round(np.mean([e[2] for e in entries])))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=("trace","active","audit"))
    p.add_argument("--split", default="dev")
    p.add_argument("--cap", type=int, default=16384)
    a = p.parse_args()
    report(a.split, a.kind, a.cap)
